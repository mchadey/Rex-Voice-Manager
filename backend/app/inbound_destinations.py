"""Admin-only inbound DID configuration inventory."""
from uuid import UUID

from fastapi import APIRouter, Depends

from . import connectors
from .db import engine
from .pbx import admin
from .pbx_registry import get_row

router = APIRouter(prefix="/api/inbound-destinations", dependencies=[Depends(admin)])


@router.get("/servers/{sid}")
def listing(sid: int, domain: UUID | None = None):
    with engine.connect() as db:
        row = get_row(db, sid)
    return connectors.inbound_destinations(row, domain)
