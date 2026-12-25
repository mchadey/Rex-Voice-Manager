"""Tenant-scoped native schedule/time-condition evidence."""
from uuid import UUID

from fastapi import APIRouter, Depends

from . import connectors
from .db import engine
from .pbx import admin
from .pbx_registry import get_row

router = APIRouter(prefix="/api/schedules", dependencies=[Depends(admin)])


@router.get("/servers/{sid}/{domain}")
def listing(sid: int, domain: UUID):
    with engine.connect() as db:
        row = get_row(db, sid)
    return connectors.schedules(row, domain)
