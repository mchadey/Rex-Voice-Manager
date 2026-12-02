"""Authenticated ivrs discovery through the connector contract."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from .db import engine
from .pbx import admin
from .pbx_registry import get_row
from . import connectors
router=APIRouter(prefix="/api/ivrs",dependencies=[Depends(admin)])
@router.get("/servers/{sid}/{domain}")
def listing(sid:int,domain:UUID):
    with engine.connect() as db:
        row=get_row(db,sid)
    return connectors.ivrs(row,domain)
