"""RVM call-leg archive with tenant-scoped details and safe recording replay."""
import mimetypes
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path, PurePosixPath
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from .auth import audit
from .db import engine
from .pbx_registry import get_row
from .postgres_adapter import connection
from .users import reviewer
from .pbx import admin
from .call_summary import correlate, summarize
from .auth import guard

router=APIRouter(prefix="/api/calls")

def call_reviewer(user=Depends(admin)):
    if os.getenv("RVM_REQUIRE_MFA_FOR_CALLS", "0").lower() in {"1", "true", "yes"} and not user["mfa_enabled"]:
        raise HTTPException(403, "Administrator access with MFA is required.")
    return user
SOURCE="""SELECT s.* FROM rex_call_sources s JOIN rex_pbx_servers p ON p.id=s.server_id
 WHERE s.server_id=:sid AND s.domain_uuid=:domain AND p.enabled AND s.enabled
 AND p.revision=s.revision"""
ARCHIVE_SOURCE="""SELECT s.* FROM rex_call_sources s JOIN rex_pbx_servers p ON p.id=s.server_id
 WHERE s.server_id=:sid AND s.domain_uuid=:domain AND p.enabled"""
CHANGE="greatest(update_date,insert_date,start_stamp)"
BATCH=500
CDR_TYPES={
    "xml_cdr_uuid": {"uuid"}, "domain_uuid": {"uuid"},
    "start_stamp": {"timestamp with time zone"},
    "update_date": {"timestamp with time zone"},
    "insert_date": {"timestamp with time zone"},
    "direction": {"text", "character varying"},
    "answer_stamp": {"timestamp with time zone"}, "missed_call": {"boolean"},
    "end_stamp": {"timestamp with time zone"},
    "duration": {"smallint", "integer", "bigint", "numeric"},
    "caller_id_number": {"text", "character varying"},
    "caller_destination": {"text", "character varying"},
    "billsec": {"smallint", "integer", "bigint", "numeric"},
    "hangup_cause": {"text", "character varying"},
    "record_path": {"text", "character varying"},
    "record_name": {"text", "character varying"},
    "bridge_uuid": {"text", "character varying", "uuid"},
    "originating_leg_uuid": {"text", "character varying", "uuid"},
    "destination_number": {"text", "character varying"},
}
UPSERT=text("""INSERT INTO rex_call_legs
 (server_id,domain_uuid,leg_id,started,changed,direction,answered,missed,duration,
  bridge_uuid,originating_leg_uuid,route,caller_number,destination_number,dialed_number,billsec,ended,hangup_cause,recording_referenced,recording_path)
 VALUES(:sid,:domain,:leg,:started,:changed,:direction,:answered,:missed,:duration,
  :bridge_uuid,:originating_leg_uuid,:route,:caller_number,:destination_number,:dialed_number,:billsec,:ended,:hangup_cause,:recording_referenced,:recording_path)
 ON CONFLICT(server_id,domain_uuid,leg_id) DO UPDATE SET
 started=excluded.started,changed=excluded.changed,direction=excluded.direction,
 answered=excluded.answered,missed=excluded.missed,duration=excluded.duration,
 bridge_uuid=excluded.bridge_uuid,originating_leg_uuid=excluded.originating_leg_uuid,
 route=excluded.route,caller_number=excluded.caller_number,destination_number=excluded.destination_number,
 dialed_number=excluded.dialed_number,billsec=excluded.billsec,ended=excluded.ended,
 hangup_cause=excluded.hangup_cause,recording_referenced=excluded.recording_referenced,
 recording_path=excluded.recording_path
 WHERE excluded.changed>=rex_call_legs.changed""")

class Enrollment(BaseModel):
    start_at:datetime
    timezone:str=Field(min_length=1,max_length=64)

class SourceState(BaseModel):
    enabled:bool
    timezone:str=Field(min_length=1,max_length=64)
    start_at:datetime|None=None

def checked_zone(name):
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError,ValueError) as error:
        raise HTTPException(422,"Use a valid IANA time zone") from error

def verify_source(sid:int,domain:UUID):
    """Verify enabled test-PBX scope, TLS reader access, schema and tenant metadata."""
    with engine.connect() as db:
        server=get_row(db,sid)
    if not server["enabled"] or server["revision"] is None:
        raise HTTPException(409,"Enable and test the PBX connection first")
    with connection(server) as src:
        tenant=src.execute("SELECT 1 FROM public.v_domains WHERE domain_uuid=%s LIMIT 1",
                           (domain,)).fetchone()
        columns=src.execute("""SELECT column_name,data_type
            FROM information_schema.columns WHERE table_schema='public'
            AND table_name='v_xml_cdr'""").fetchall()
        src.execute("SELECT domain_uuid,extension,enabled FROM public.v_extensions LIMIT 0")
        src.execute("SELECT domain_uuid,ivr_menu_extension,ivr_menu_enabled FROM public.v_ivr_menus LIMIT 0")
        src.execute("SELECT domain_uuid,ring_group_extension,ring_group_enabled FROM public.v_ring_groups LIMIT 0")
    if not tenant:
        raise HTTPException(404,"Tenant not found on this PBX")
    actual={r["column_name"]:r["data_type"] for r in columns}
    invalid=[name for name,allowed in CDR_TYPES.items() if actual.get(name) not in allowed]
    if invalid:
        raise HTTPException(409,"CDR schema incompatible; inspect reader grants and column types")
    return server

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


def recording_reference(record_path, record_name):
    """Return a normalized path below the configured recording root.

    FusionPBX reports an absolute FreeSWITCH directory and a single filename.
    The archive stores only the path below the standard FreeSWITCH recording
    root; it never stores a caller-controlled absolute path or a path with
    traversal components.
    """
    if record_path is None or record_name is None:
        return None
    raw_path, raw_name = str(record_path).strip(), str(record_name).strip()
    if not raw_path or not raw_name:
        return None
    root = PurePosixPath("/var/lib/freeswitch/recordings")
    directory, filename = PurePosixPath(raw_path), PurePosixPath(raw_name)
    if not directory.is_absolute() or filename.is_absolute() or len(filename.parts) != 1:
        return None
    try:
        relative = directory.relative_to(root) / filename.name
    except ValueError:
        return None
    if not relative.parts or any(part in {"", ".", ".."} for part in relative.parts):
        return None
    return relative.as_posix()


def report_window(source, days, from_date, to_date, include_summary_start=False):
    """Resolve a bounded UTC window without imposing a 30-day archive cap."""
    if days not in (0, 1, 7, 30, 90, 365, 730):
        raise HTTPException(422, "Choose all archived history or a supported report period")
    end = source["last_success"]
    if not end or source["window_end"] is not None:
        raise HTTPException(409, "Collection window incomplete")
    start = max(source["start_at"], source["summary_start_at"] if include_summary_start else source["start_at"])
    if days:
        start = max(start, end - timedelta(days=days))
    if from_date is not None:
        if from_date.tzinfo is None or from_date.utcoffset() is None:
            raise HTTPException(422, "From date must include a timezone")
        start = max(start, from_date.astimezone(timezone.utc))
    if to_date is not None:
        if to_date.tzinfo is None or to_date.utcoffset() is None:
            raise HTTPException(422, "To date must include a timezone")
        end = min(end, to_date.astimezone(timezone.utc))
    if start > end:
        raise HTTPException(422, "From date must be before the To date")
    return start, end


def recording_file(relative):
    """Resolve an archived recording to an allowlisted file below RVM_RECORDING_ROOT."""
    root = Path(os.getenv("RVM_RECORDING_ROOT", "/media/recordings")).resolve()
    path = PurePosixPath(str(relative))
    if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in path.parts):
        return None
    aliases = {}
    for mapping in os.getenv("RVM_RECORDING_DOMAIN_MAP", "").split(","):
        if "=" in mapping:
            source, target = (part.strip() for part in mapping.split("=", 1))
            if source and target and "/" not in source and "/" not in target:
                aliases[source] = target
    candidates = [root.joinpath(*path.parts)]
    if path.parts[0] in aliases:
        candidates.insert(0, root / aliases[path.parts[0]] / Path(*path.parts[1:]))
    # FusionPBX clones can report a source directory name that differs from
    # the archive volume's tenant directory.  Search only the immediate
    # tenant directories and accept a match only when it is unambiguous.
    # This keeps playback tenant-scoped without trusting the PBX path.
    if len(path.parts) > 1 and root.is_dir():
        try:
            for tenant_dir in root.iterdir():
                if tenant_dir.is_dir() and tenant_dir.name != path.parts[0]:
                    candidates.append(tenant_dir.joinpath(*path.parts[1:]))
        except OSError:
            pass
    matches = []
    for candidate in candidates:
        try:
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(root)
        except (FileNotFoundError, OSError, ValueError):
            continue
        if resolved.is_file():
            if resolved not in matches:
                matches.append(resolved)
    return matches[0] if len(matches) == 1 else None

def route_directory(src,domain):
    """Use only unambiguous, enabled tenant route numbers as evidence."""
    ivrs=src.execute("""SELECT ivr_menu_extension AS number FROM public.v_ivr_menus
        WHERE domain_uuid=%s AND ivr_menu_enabled=true LIMIT 10001""",(domain,)).fetchall()
    staff=src.execute("""SELECT extension AS number FROM public.v_extensions
        WHERE domain_uuid=%s AND enabled=true LIMIT 10001""",(domain,)).fetchall()
    ring_groups=src.execute("""SELECT ring_group_extension AS number
        FROM public.v_ring_groups WHERE domain_uuid=%s AND ring_group_enabled=true
        LIMIT 10001""",(domain,)).fetchall()
    if len(ivrs)>10000 or len(staff)>10000 or len(ring_groups)>10000:
        raise ValueError("Route directory too large")
    categories={}
    for category,records in (("ivr",ivrs),("staff",staff+ring_groups)):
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
                caller_id_number AS caller_number,caller_destination AS dialed_number,
                billsec,end_stamp AS ended,hangup_cause,
                record_path,record_name,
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
            recording_path=recording_reference(row["record_path"], row["record_name"])
            data.append(dict(key,leg=row["xml_cdr_uuid"],started=row["start_stamp"],
                        changed=row["changed"],direction=direction,answered=row["answered"],
                        missed=row["missed_call"],duration=safe_duration(row["duration"]),
                        **{name:row[name] for name in ("caller_number","destination_number","dialed_number",
                           "billsec","ended","hangup_cause")},
                        recording_referenced=recording_path is not None,
                        recording_path=recording_path,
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

@router.get("/sources")
def sources(user=Depends(call_reviewer)):
    with engine.begin() as db:
        rows=db.execute(text("""SELECT s.server_id,s.domain_uuid,s.revision,s.enabled,
            s.start_at,s.timezone,s.last_success,(s.window_end IS NOT NULL) AS collecting,
            p.enabled AS server_enabled,(p.revision=s.revision) AS revision_current
            FROM rex_call_sources s JOIN rex_pbx_servers p ON p.id=s.server_id
            ORDER BY s.server_id,s.domain_uuid""")).mappings().all()
        audit(db,f"call_sources_listed:{user['username']}",user["username"])
        return [dict(r) for r in rows]

@router.post("/{sid}/{domain}/source",status_code=201,dependencies=[Depends(guard)])
def enroll(sid:int,domain:UUID,data:Enrollment,user=Depends(call_reviewer)):
    if data.start_at.tzinfo is None or data.start_at.utcoffset() is None:
        raise HTTPException(422,"Collection start must include a timezone")
    start=data.start_at.astimezone(timezone.utc)
    if start>datetime.now(timezone.utc):
        raise HTTPException(422,"Collection start cannot be in the future")
    checked_zone(data.timezone)
    server=verify_source(sid,domain)
    key={"sid":sid,"domain":domain,"revision":server["revision"],"start":start,"zone":data.timezone}
    with engine.begin() as db:
        inserted=db.execute(text("""INSERT INTO rex_call_sources
            (server_id,domain_uuid,revision,enabled,start_at,summary_start_at,timezone)
            VALUES(:sid,:domain,:revision,false,:start,:start,:zone)
            ON CONFLICT(server_id,domain_uuid) DO NOTHING RETURNING server_id"""),key).first()
        if not inserted:
            raise HTTPException(409,"Call source already enrolled; update its state")
        audit(db,f"call_source_enrolled:{sid}:{domain}",user["username"])
    return {"status":"enrolled","enabled":False,"timezone":data.timezone,"start_at":start}

@router.put("/{sid}/{domain}/source",dependencies=[Depends(guard)])
def source_state(sid:int,domain:UUID,data:SourceState,user=Depends(call_reviewer)):
    checked_zone(data.timezone)
    if data.start_at is not None and (data.start_at.tzinfo is None or data.start_at>datetime.now(timezone.utc)):
        raise HTTPException(422,"Collection start must include a timezone and cannot be in the future")
    if data.enabled:
        server=verify_source(sid,domain)
    else:
        with engine.connect() as db:
            server=get_row(db,sid)
    with engine.begin() as db:
        source=db.execute(text("""SELECT revision,enabled FROM rex_call_sources
            WHERE server_id=:sid AND domain_uuid=:domain FOR UPDATE"""),
            {"sid":sid,"domain":domain}).mappings().first()
        if not source:
            raise HTTPException(404,"Enroll the call source first")
        changed_revision=data.enabled and server["revision"]!=source["revision"]
        rewind=data.start_at is not None
        db.execute(text("""UPDATE rex_call_sources SET enabled=:enabled,timezone=:zone,
            start_at=CASE WHEN :rewind THEN :start ELSE start_at END,
            summary_start_at=CASE WHEN :rewind THEN :start ELSE summary_start_at END,
            revision=:revision,cursor_at=CASE WHEN :changed THEN NULL ELSE cursor_at END,
            cursor_id=CASE WHEN :changed THEN NULL ELSE cursor_id END,
            window_end=CASE WHEN :changed OR :rewind THEN NULL ELSE window_end END,
            last_success=CASE WHEN :changed OR :rewind THEN NULL ELSE last_success END
            WHERE server_id=:sid AND domain_uuid=:domain"""),
            {"sid":sid,"domain":domain,"enabled":data.enabled,"zone":data.timezone,
             "revision":server["revision"] if data.enabled else source["revision"],
             "changed":changed_revision,"rewind":rewind,"start":data.start_at.astimezone(timezone.utc) if rewind else None})
        audit(db,f"call_source_{'enabled' if data.enabled else 'disabled'}:{sid}:{domain}",user["username"])
    return {"status":"enabled" if data.enabled else "disabled","enabled":data.enabled,
            "timezone":data.timezone}

@router.get("/{sid}/{domain}/summary")
def summary(sid:int,domain:UUID,days:int=Query(7),from_date:datetime|None=Query(None),
            to_date:datetime|None=Query(None),user=Depends(call_reviewer)):
    key={"sid":sid,"domain":domain}
    with engine.begin() as db:
        source=db.execute(text(ARCHIVE_SOURCE+" FOR SHARE OF s,p"),key).mappings().first()
        if not source:
            raise HTTPException(404,"Call archive unavailable")
        audit(db,f"call_summary:{sid}:{domain}",user["username"])
        start,end=report_window(source,days,from_date,to_date,include_summary_start=True)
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
            from_date:datetime|None=Query(None),to_date:datetime|None=Query(None),
            offset:int=Query(0,ge=0,le=1000000),user=Depends(call_reviewer)):
    key={"sid":sid,"domain":domain}
    with engine.begin() as db:
        source=db.execute(text(ARCHIVE_SOURCE+" FOR SHARE OF s,p"),key).mappings().first()
        if not source:
            raise HTTPException(404,"Call archive unavailable")
        audit(db,f"call_review:{sid}:{domain}",user["username"])
        try:
            start,end=report_window(source,days,from_date,to_date)
        except HTTPException as exc:
            if exc.status_code == 409:
                return {"through":None,"entries":[],"more":False}
            raise
        scope=""" FROM rex_call_legs WHERE server_id=:sid AND domain_uuid=:domain
                  AND started BETWEEN :start AND :end"""
        params=dict(key,start=start,end=end,offset=offset)
        totals=db.execute(text("""SELECT count(*) AS legs,count(*) FILTER(WHERE answered) AS answered,
                 count(*) FILTER(WHERE missed IS TRUE) AS missed,
                 count(*) FILTER(WHERE missed IS NULL) AS unclassified"""+scope),params).mappings().one()
        if missed_only:
            scope+=" AND missed IS TRUE"
        rows=db.execute(text("""SELECT leg_id,started,direction,duration,answered,missed,route,
            caller_number,destination_number,dialed_number,billsec,ended,hangup_cause,
            recording_referenced"""+scope+
            " ORDER BY started DESC,leg_id DESC LIMIT 51 OFFSET :offset"),params).mappings().all()
        return {"through":end,"since":params["start"],"totals":dict(totals),
                "entries":[dict(r) for r in rows[:50]],"more":len(rows)>50}


@router.get("/{sid}/{domain}/{leg_id}/recording")
def recording(sid:int,domain:UUID,leg_id:UUID,user=Depends(call_reviewer)):
    """Stream only a recording path previously archived for this tenant and leg."""
    key={"sid":sid,"domain":domain,"leg":leg_id}
    with engine.begin() as db:
        source=db.execute(text(ARCHIVE_SOURCE),{"sid":sid,"domain":domain}).mappings().first()
        if not source:
            raise HTTPException(404,"Call archive unavailable")
        row=db.execute(text("""SELECT recording_referenced,recording_path
            FROM rex_call_legs WHERE server_id=:sid AND domain_uuid=:domain AND leg_id=:leg"""),key).mappings().first()
        audit(db,f"call_recording:{sid}:{domain}:{leg_id}",user["username"])
    if not row or not row["recording_referenced"] or not row["recording_path"]:
        raise HTTPException(404,"No recording is archived for this call leg")
    path=recording_file(row["recording_path"])
    if path is None:
        raise HTTPException(404,"Archived audio is not mounted on this development host")
    media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return FileResponse(path,media_type=media_type,filename=path.name)
