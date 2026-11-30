"""Tenant-scoped ring group inventory."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from .pbx import admin
from .customers import connection
from .pbx_registry import get_row
from .db import engine
router=APIRouter(prefix="/api/ring-groups",dependencies=[Depends(admin)])
BASE="""SELECT r.domain_uuid,r.ring_group_uuid,r.ring_group_name,r.ring_group_extension,
r.ring_group_strategy,r.ring_group_enabled,r.ring_group_description,r.dialplan_uuid,
r.ring_group_call_timeout,r.ring_group_timeout_app,r.ring_group_timeout_data,
r.ring_group_forward_enabled,r.ring_group_forward_destination,
r.ring_group_caller_id_name,r.ring_group_caller_id_number,
r.ring_group_call_screen_enabled,r.ring_group_call_forward_enabled,r.ring_group_follow_me_enabled,
(SELECT count(m.ring_group_destination_uuid) FROM public.v_ring_group_destinations m
WHERE m.domain_uuid=r.domain_uuid AND m.ring_group_uuid=r.ring_group_uuid) AS member_count
FROM public.v_ring_groups r WHERE r.domain_uuid=%s"""
def discover(sid,domain,group=None):
    with engine.connect() as db:
        row=get_row(db,sid)
    with connection(row) as conn:
        with conn.cursor() as cur:
            cur.execute(BASE+(" AND r.ring_group_uuid=%s" if group else "")+
                " ORDER BY r.ring_group_name,r.ring_group_uuid LIMIT 5001",
                (domain,group) if group else (domain,))
            records=cur.fetchall()
            if group:
                if not records:
                    raise HTTPException(404,"Ring group not found in this customer")
                cur.execute("""SELECT m.ring_group_destination_uuid,m.destination_number,
                    m.destination_delay,m.destination_timeout,m.destination_enabled,
                    m.destination_prompt,m.destination_description,
                    (SELECT CASE WHEN count(e.extension_uuid)=1 THEN min(e.extension_uuid::text) END
                     FROM public.v_extensions e WHERE e.domain_uuid=m.domain_uuid
                     AND e.extension=m.destination_number) AS matched_extension_uuid
                    FROM public.v_ring_group_destinations m
                    WHERE m.domain_uuid=%s AND m.ring_group_uuid=%s
                    ORDER BY m.destination_delay NULLS LAST,m.destination_number,m.ring_group_destination_uuid
                    LIMIT 5001""",(domain,group))
                members=cur.fetchall()
                records[0]["members"]=members[:5000]
                records[0]["members_truncated"]=len(members)>5000
    with engine.connect() as db:
        latest=get_row(db,sid)
    if not latest["enabled"] or latest["revision"]!=row["revision"]:
        raise HTTPException(409,"Server configuration changed; refresh")
    return records
@router.get("/servers/{sid}/{domain}")
def listing(sid:int,domain:UUID):
    records=discover(sid,domain)
    return {"groups":records[:5000],"truncated":len(records)>5000}
@router.get("/servers/{sid}/{domain}/{group}")
def detail(sid:int,domain:UUID,group:UUID):
    return discover(sid,domain,group)[0]
