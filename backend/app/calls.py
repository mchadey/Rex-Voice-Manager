"""RVM call-leg archive. No caller identifiers, audio paths or public import endpoint."""
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text

from .auth import audit
from .db import engine
from .pbx_registry import get_row
from .postgres_adapter import connection
from .users import reviewer
from .call_summary import correlate, summarize

router=APIRouter(prefix="/api/calls")
SOURCE="""SELECT s.* FROM rex_call_sources s JOIN rex_pbx_servers p ON p.id=s.server_id
 WHERE s.server_id=:sid AND s.domain_uuid=:domain AND p.enabled AND s.enabled
 AND p.revision=s.revision"""
CHANGE="greatest(update_date,insert_date,start_stamp)"
BATCH=500
UPSERT=text("""INSERT INTO rex_call_legs
 (server_id,domain_uuid,leg_id,started,changed,direction,answered,missed,duration,
  bridge_uuid,originating_leg_uuid,route)
 VALUES(:sid,:domain,:leg,:started,:changed,:direction,:answered,:missed,:duration,
  :bridge_uuid,:originating_leg_uuid,:route)
 ON CONFLICT(server_id,domain_uuid,leg_id) DO UPDATE SET
 started=excluded.started,changed=excluded.changed,direction=excluded.direction,
 answered=excluded.answered,missed=excluded.missed,duration=excluded.duration,
 bridge_uuid=excluded.bridge_uuid,originating_leg_uuid=excluded.originating_leg_uuid,
 route=excluded.route
 WHERE excluded.changed>=rex_call_legs.changed""")

def optional_uuid(value):
    if value is None or value=="":
        return None
    try:
        return UUID(str(value))
    except (ValueError,TypeError,AttributeError) as error:
        raise ValueError("Invalid call-leg link UUID") from error

def safe_duration(value):
    if value is None:
        return 0
    if isinstance(value,bool) or not isinstance(value,(int,Decimal)) or value<0 or value!=int(value):
        raise ValueError("Invalid call duration")
    return int(value)

def route_directory(src,domain):
    """Use only unambiguous, enabled tenant route numbers as evidence."""
    ivrs=src.execute("""SELECT ivr_menu_extension AS number FROM public.v_ivr_menus
        WHERE domain_uuid=%s AND ivr_menu_enabled=true LIMIT 10001""",(domain,)).fetchall()
    staff=src.execute("""SELECT extension AS number FROM public.v_extensions
        WHERE domain_uuid=%s AND enabled=true LIMIT 10001""",(domain,)).fetchall()
    if len(ivrs)>10000 or len(staff)>10000:
        raise ValueError("Route directory too large")
    categories={}
    for category,records in (("ivr",ivrs),("staff",staff)):
        for record in records:
            number=str(record["number"] or "").strip()
            if number:
                categories.setdefault(number,set()).add(category)
    return {number:next(iter(kinds)) for number,kinds in categories.items() if len(kinds)==1}

def collect_batch(sid:int,domain:UUID):
    """One bounded transaction per explicitly enabled and revision-pinned source."""
    key={"sid":sid,"domain":domain}
    with engine.begin() as db:
        state=db.execute(text(SOURCE+" FOR UPDATE OF s SKIP LOCKED"),key).mappings().first()
        if not state:
            return None
        server=get_row(db,sid)
        with connection(server) as src:
            if src.execute("SHOW transaction_read_only").fetchone()["transaction_read_only"]!="on":
                raise ValueError("Read-only connection required")
            end=state["window_end"] or src.execute(
                "SELECT now()-interval '2 minutes' AS cutoff").fetchone()["cutoff"]
            if end<state["start_at"]:
                return None
            start=max(state["start_at"],(state["last_success"] or state["start_at"])-timedelta(hours=24))
            if state["last_success"] and end<state["last_success"]:
                raise ValueError("Source clock moved backwards")
            routes=route_directory(src,domain)
            rows=src.execute(f"""SELECT xml_cdr_uuid,domain_uuid,start_stamp,direction,
                answer_stamp IS NOT NULL AS answered, missed_call, duration,
                bridge_uuid,originating_leg_uuid,destination_number,{CHANGE} AS changed
              FROM public.v_xml_cdr WHERE domain_uuid=%s AND start_stamp>=%s AND
              {CHANGE} BETWEEN %s AND %s AND (%s::timestamptz IS NULL OR
              ({CHANGE},xml_cdr_uuid)>(%s,%s)) ORDER BY changed,xml_cdr_uuid LIMIT %s""",
              (domain,state["start_at"],start,end,state["cursor_at"],state["cursor_at"],state["cursor_id"],BATCH)).fetchall()
        if not db.execute(text(SOURCE+" FOR SHARE OF p"),key).first():
            raise ValueError("Source changed during collection")
        data=[]
        for row in rows:
            if row["domain_uuid"]!=domain or row["start_stamp"].tzinfo is None:
                raise ValueError("Invalid call scope or timezone")
            direction=str(row["direction"] or "").lower().strip()
            if direction not in {"inbound","outbound","local"}:
                direction="unknown"
            if type(row["missed_call"]) not in (bool,type(None)):
                raise ValueError("Unexpected missed call type")
            data.append(dict(key,leg=row["xml_cdr_uuid"],started=row["start_stamp"],
                        changed=row["changed"],direction=direction,answered=row["answered"],
                        missed=row["missed_call"],duration=safe_duration(row["duration"]),
                        bridge_uuid=optional_uuid(row["bridge_uuid"]),
                        originating_leg_uuid=optional_uuid(row["originating_leg_uuid"]),
                        route=routes.get(str(row["destination_number"] or "").strip(),"unknown")))
        if data:
            db.execute(UPSERT,data)
        if len(data)==BATCH:
            db.execute(text("""UPDATE rex_call_sources SET window_end=:cutoff,cursor_at=:changed,
                cursor_id=:leg WHERE server_id=:sid AND domain_uuid=:domain"""),dict(data[-1],cutoff=end))
        else:
            db.execute(text("""UPDATE rex_call_sources SET window_end=NULL,cursor_at=NULL,
                cursor_id=NULL,last_success=:cutoff WHERE server_id=:sid AND domain_uuid=:domain"""),
                dict(key,cutoff=end))
        return len(data)

@router.get("/{sid}/{domain}/summary")
def summary(sid:int,domain:UUID,days:int=Query(7),user=Depends(reviewer)):
    if days not in (1,7,30):
        raise HTTPException(422,"Choose 1, 7 or 30 days")
    key={"sid":sid,"domain":domain}
    with engine.begin() as db:
        source=db.execute(text(SOURCE+" FOR SHARE OF s,p"),key).mappings().first()
        if not source:
            raise HTTPException(404,"Call archive unavailable")
        audit(db,f"call_summary:{sid}:{domain}",user["username"])
        end=source["last_success"]
        if not end or source["window_end"] is not None:
            raise HTTPException(409,"Collection window incomplete")
        start=max(source["start_at"],source["summary_start_at"],end-timedelta(days=days))
        if start>end:
            raise HTTPException(409,"Summary collection has not reached its start")
        params=dict(key,start=start,end=end)
        rows=db.execute(text("""SELECT leg_id,started,direction,answered,bridge_uuid,
            originating_leg_uuid,route FROM rex_call_legs
            WHERE server_id=:sid AND domain_uuid=:domain AND started BETWEEN :start AND :end
            ORDER BY started,leg_id LIMIT 100001"""),params).mappings().all()
        if len(rows)>100000:
            raise HTTPException(409,"Summary window exceeds safe row limit")
        result=summarize(correlate(rows),source["timezone"])
        return {"since":start,"through":end,**result}

@router.get("/{sid}/{domain}")
def history(sid:int,domain:UUID,days:int=Query(7),missed_only:bool=False,
            offset:int=Query(0,ge=0,le=1000000),user=Depends(reviewer)):
    if days not in (1,7,30):
        raise HTTPException(422,"Choose 1, 7 or 30 days")
    key={"sid":sid,"domain":domain}
    with engine.begin() as db:
        source=db.execute(text(SOURCE+" FOR SHARE OF s,p"),key).mappings().first()
        if not source:
            raise HTTPException(404,"Call archive unavailable")
        end=source["last_success"]
        audit(db,f"call_review:{sid}:{domain}",user["username"])
        if not end or source["window_end"] is not None:
            return {"through":None,"entries":[],"more":False}
        scope=""" FROM rex_call_legs WHERE server_id=:sid AND domain_uuid=:domain
                  AND started BETWEEN :start AND :end"""
        params=dict(key,start=max(source["start_at"],end-timedelta(days=days)),end=end,offset=offset)
        totals=db.execute(text("""SELECT count(*) AS legs,count(*) FILTER(WHERE answered) AS answered,
                 count(*) FILTER(WHERE missed IS TRUE) AS missed,
                 count(*) FILTER(WHERE missed IS NULL) AS unclassified"""+scope),params).mappings().one()
        if missed_only:
            scope+=" AND missed IS TRUE"
        rows=db.execute(text("SELECT started,direction,duration,answered,missed"+scope+
            " ORDER BY started DESC,leg_id DESC LIMIT 51 OFFSET :offset"),params).mappings().all()
        return {"through":end,"since":params["start"],"totals":dict(totals),
                "entries":[dict(r) for r in rows[:50]],"more":len(rows)>50}
