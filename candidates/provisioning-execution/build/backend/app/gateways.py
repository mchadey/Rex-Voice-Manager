"""Admin-only gateway configuration inventory."""
from uuid import UUID
from fastapi import APIRouter, Depends
from .pbx import admin
from .db import engine
from .pbx_registry import get_row
from . import connectors
router=APIRouter(prefix="/api/gateways",dependencies=[Depends(admin)])

@router.get("/servers/{sid}")
def listing(sid:int,domain:UUID|None=None):
    with engine.connect() as db:
        row=get_row(db,sid)
    return connectors.gateways(row,domain)
