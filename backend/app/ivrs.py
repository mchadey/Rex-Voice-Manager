"""Read-only IVR inventory and routing relationships."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from .pbx import admin
from .customers import connection
from .pbx_registry import get_row
from .db import engine
from .routing import resolve
router=APIRouter(prefix="/api/ivrs",dependencies=[Depends(admin)])
@router.get("/servers/{sid}/{domain}")
def listing(sid:int,domain:UUID):
    with engine.connect() as db:
        row=get_row(db,sid)
    with connection(row) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT domain_name FROM public.v_domains WHERE domain_uuid=%s",(domain,))
            d=cur.fetchone()
            if not d: raise HTTPException(404,"Customer not found")
            cur.execute("""SELECT ivr_menu_uuid,ivr_menu_name,ivr_menu_extension,ivr_menu_parent_uuid,
            dialplan_uuid,ivr_menu_language,ivr_menu_dialect,ivr_menu_voice,ivr_menu_greet_long,
            ivr_menu_greet_short,ivr_menu_invalid_sound,ivr_menu_exit_sound,ivr_menu_timeout,
            ivr_menu_exit_app,ivr_menu_exit_data,ivr_menu_inter_digit_timeout,ivr_menu_max_failures,
            ivr_menu_max_timeouts,ivr_menu_digit_len,ivr_menu_direct_dial,ivr_menu_ringback,
            ivr_menu_cid_prefix,ivr_menu_context,ivr_menu_enabled,ivr_menu_description
            FROM public.v_ivr_menus WHERE domain_uuid=%s ORDER BY ivr_menu_name,ivr_menu_uuid LIMIT 1001""",(domain,))
            menus=cur.fetchall()
            if len(menus)>1000: raise HTTPException(409,"IVR inventory exceeds discovery limit")
            nodes=[dict(kind="ivr",id=str(m["ivr_menu_uuid"]),name=m["ivr_menu_name"],number=m["ivr_menu_extension"],enabled=m["ivr_menu_enabled"]) for m in menus]
            for kind,sql in [
                ("extension","SELECT extension_uuid AS id,extension AS number,description AS name,enabled FROM public.v_extensions WHERE domain_uuid=%s LIMIT 10001"),
                ("ring_group","SELECT ring_group_uuid AS id,ring_group_extension AS number,ring_group_name AS name,ring_group_enabled AS enabled FROM public.v_ring_groups WHERE domain_uuid=%s LIMIT 10001"),
                ("voicemail","SELECT voicemail_uuid AS id,voicemail_id AS number,voicemail_description AS name,voicemail_enabled AS enabled FROM public.v_voicemails WHERE domain_uuid=%s LIMIT 10001")]:
                cur.execute(sql,(domain,))
                records=cur.fetchall()
                if len(records)>10000: raise HTTPException(409,"Destination inventory exceeds discovery limit")
                nodes.extend(dict(n,kind=kind,id=str(n["id"])) for n in records)
            cur.execute("""SELECT o.ivr_menu_option_uuid,o.ivr_menu_uuid,o.ivr_menu_option_digits,
            o.ivr_menu_option_action,o.ivr_menu_option_param,o.ivr_menu_option_order,
            o.ivr_menu_option_description,o.ivr_menu_option_enabled
            FROM public.v_ivr_menu_options o JOIN public.v_ivr_menus m
            ON m.domain_uuid=o.domain_uuid AND m.ivr_menu_uuid=o.ivr_menu_uuid
            WHERE o.domain_uuid=%s ORDER BY o.ivr_menu_option_order NULLS LAST,o.ivr_menu_option_uuid LIMIT 12001""",(domain,))
            options=cur.fetchall()
            if len(options)>12000: raise HTTPException(409,"IVR option inventory exceeds discovery limit")
    with engine.connect() as db:
        latest=get_row(db,sid)
    if not latest["enabled"] or latest["revision"]!=row["revision"]:
        raise HTTPException(409,"Server configuration changed; refresh")
    by_id={str(m["ivr_menu_uuid"]):m for m in menus}
    for m in menus:
        m["options"]=[]
        m["exit_route"]=resolve(m["ivr_menu_exit_app"],m.pop("ivr_menu_exit_data"),d["domain_name"],nodes)
    for o in options:
        o["route"]=resolve(o["ivr_menu_option_action"],o.pop("ivr_menu_option_param"),d["domain_name"],nodes)
        by_id[str(o["ivr_menu_uuid"])]["options"].append(o)
    # Reachability detects configured cycles, not runtime call behavior.
    graph={k:[o["route"]["target"] for o in m["options"] if o["ivr_menu_option_enabled"] is not False and o["route"]["kind"]=="ivr"] for k,m in by_id.items()}
    for k,m in by_id.items():
        seen=set()
        stack=list(graph[k])
        while stack:
            target=stack.pop()
            if target in seen: continue
            seen.add(target)
            stack.extend(graph.get(target,[]))
        m["return_path"]=k in seen
    return {"menus":menus}
