"""Authenticated customers discovery through the connector contract."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from .db import engine
from .pbx import admin
from .pbx_registry import get_row
from . import connectors
router=APIRouter(prefix="/api/customers",dependencies=[Depends(admin)])
def discover(row,domain=None):
    return connectors.customers(row,domain)

@router.get("/servers")
def servers():
    with engine.connect() as db:
        return [dict(r) for r in db.execute(text("SELECT id,name,enabled FROM rex_pbx_servers ORDER BY name,id")).mappings()]

@router.get("/servers/{sid}")
def customers(sid:int):
    with engine.connect() as db:
        row=get_row(db,sid)
    records=discover(row)
    return {"customers":records[:5000],"truncated":len(records)>5000}

@router.get("/servers/{sid}/{domain}")
def detail(sid:int,domain:UUID):
    with engine.connect() as db:
        row=get_row(db,sid)
    records=discover(row,domain)
    if not records:
        raise HTTPException(404,"Customer not found on this server")
    return records[0]
