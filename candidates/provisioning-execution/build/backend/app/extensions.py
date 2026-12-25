"""Authenticated extensions discovery through the connector contract."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from .db import engine
from .auth import audit
from .pbx import admin
from .pbx_registry import get_row
from . import connectors
router=APIRouter(prefix="/api/extensions",dependencies=[Depends(admin)])
def discover(sid,domain=None,extension=None):
    with engine.connect() as db:
        row=get_row(db,sid)
    return connectors.extensions(row,domain,extension)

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

@router.get("/servers/{sid}/{domain}/{extension}/forwarding")
def forwarding(sid:int,domain:UUID,extension:UUID,user=Depends(admin)):
    with engine.connect() as db:
        row=get_row(db,sid)
    result=connectors.extension_forwarding(row,domain,extension)
    with engine.begin() as db:
        audit(db,f"extension_forwarding_read:{sid}",user["username"])
    return result
