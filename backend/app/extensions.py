"""Read-only extension inventory; explicit safe column projection."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from .pbx import admin
from .customers import connection
from .pbx_registry import get_row
from .db import engine

router=APIRouter(prefix="/api/extensions",dependencies=[Depends(admin)])
BASE="""SELECT e.extension_uuid,e.domain_uuid,e.extension,e.number_alias,
e.directory_first_name,e.directory_last_name,e.description,e.enabled,
e.effective_caller_id_name,e.effective_caller_id_number,
e.outbound_caller_id_name,e.outbound_caller_id_number,
d.domain_name,d.domain_description
FROM public.v_extensions e JOIN public.v_domains d ON d.domain_uuid=e.domain_uuid"""

def discover(sid,domain=None,extension=None):
    with engine.connect() as db:
        row=get_row(db,sid)
    conditions=[]
    params=[]
    if domain is not None:
        conditions.append("e.domain_uuid=%s")
        params.append(domain)
    if extension is not None:
        conditions.append("e.extension_uuid=%s")
        params.append(extension)
    sql=BASE+(" WHERE "+" AND ".join(conditions) if conditions else "")
    with connection(row) as conn:
        with conn.cursor() as cur:
            cur.execute(sql+" ORDER BY d.domain_name,e.extension,e.extension_uuid LIMIT 10001",params)
            records=cur.fetchall()
    with engine.connect() as db:
        latest=get_row(db,sid)
    if not latest["enabled"] or latest["revision"]!=row["revision"]:
        raise HTTPException(409,"Server configuration changed; refresh")
    return [dict(record,server_id=sid,server_name=row["name"]) for record in records]

@router.get("/servers/{sid}")
def listing(sid:int,domain:UUID|None=None):
    records=discover(sid,domain)
    return {"extensions":records[:10000],"truncated":len(records)>10000}

@router.get("/servers/{sid}/{domain}/{extension}")
def detail(sid:int,domain:UUID,extension:UUID):
    records=discover(sid,domain,extension)
    if not records:
        raise HTTPException(404,"Extension not found in this customer")
    return records[0]
