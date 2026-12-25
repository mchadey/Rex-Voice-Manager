"""Authenticated, read-only voicemail mailbox metadata discovery."""
from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy import text
from .auth import audit
from .db import engine
from .pbx import admin
from .pbx_registry import get_row
from . import connectors

router=APIRouter(prefix="/api/voicemails",dependencies=[Depends(admin)])

@router.get("/servers/{sid}/{domain}")
def listing(sid:int,domain:UUID,user=Depends(admin)):
    with engine.connect() as db:
        row=get_row(db,sid)
    result=connectors.voicemails(row,domain)
    with engine.begin() as db:
        audit(db,f"voicemail_inventory_read:{sid}",user["username"])
    return {**result,"server_id":sid,"server_name":row["name"],"domain_uuid":str(domain)}
