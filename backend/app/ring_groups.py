"""Authenticated ring_groups discovery through the connector contract."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from .db import engine
from .pbx import admin
from .pbx_registry import get_row
from . import connectors
router=APIRouter(prefix="/api/ring-groups",dependencies=[Depends(admin)])
def discover(sid,domain,group=None):
    with engine.connect() as db:
        row=get_row(db,sid)
    return connectors.ring_groups(row,domain,group)

@router.get("/servers/{sid}/{domain}")
def listing(sid:int,domain:UUID):
    records=discover(sid,domain)
    return {"groups":records[:5000],"truncated":len(records)>5000}
@router.get("/servers/{sid}/{domain}/{group}")
def detail(sid:int,domain:UUID,group:UUID):
    return discover(sid,domain,group)[0]
