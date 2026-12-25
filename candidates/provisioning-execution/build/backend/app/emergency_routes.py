"""Tenant-scoped emergency-route capability evidence."""
from uuid import UUID

from fastapi import APIRouter, Depends

from . import connectors
from .db import engine
from .pbx import admin
from .pbx_registry import get_row

router = APIRouter(prefix="/api/emergency-routes", dependencies=[Depends(admin)])


@router.get("/servers/{sid}/{domain}")
def listing(sid: int, domain: UUID):
    with engine.connect() as db:
        row = get_row(db, sid)
    return connectors.emergency_routes(row, domain)
