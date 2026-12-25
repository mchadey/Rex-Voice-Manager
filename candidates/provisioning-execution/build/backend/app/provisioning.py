"""Audited, allowlisted PBX provisioning through the registered connector."""
import json
import re
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from .auth import audit, guard
from .db import engine
from .pbx import admin
from .pbx_registry import get_row
from . import connectors
from .change_requests import ChangeRequestCreate, create


router = APIRouter(prefix="/api/provisioning", dependencies=[Depends(admin)])
SECRET_KEY = re.compile(r"(?:password|secret|token|private.?key|credential)", re.I)


class ProvisionRequest(BaseModel):
    object: str = Field(pattern=r"^[a-z_]{3,40}$")
    operation: Literal["create", "update"]
    reason: str = Field(min_length=8, max_length=500)
    payload: dict[str, Any] = Field(default_factory=dict)


class DomainProvisionRequest(BaseModel):
    reason: str = Field(min_length=8, max_length=500)
    domain_name: str = Field(min_length=3, max_length=253, pattern=r"^[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,63}$")
    domain_description: str | None = Field(default=None, max_length=500)
    domain_enabled: bool = True


def _redact(value: Any):
    if isinstance(value, dict):
        return {key: ("[redacted]" if SECRET_KEY.search(str(key)) else _redact(item))
                for key, item in value.items()}
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value


def _server(sid: int):
    with engine.connect() as conn:
        row=get_row(conn,sid)
    if not row["enabled"]:
        raise HTTPException(409, "Server is disabled")
    if not row.get("connector_enabled") or "provisioning" not in (row.get("connector_capabilities") or []):
        raise HTTPException(409, "PBX provisioning connector is not enabled")
    return row


@router.get("/servers/{sid}")
def connector_status(sid: int):
    row=_server(sid)
    return {
        "server_id": sid,
        "status": row.get("connector_status"),
        "username": row.get("connector_username"),
        "tenant_domains": row.get("connector_tenants") or [],
        "capabilities": row.get("connector_capabilities") or [],
        "last_checked": row.get("connector_last_checked"),
    }


@router.post("/servers/{sid}/{domain:uuid}", dependencies=[Depends(guard)], status_code=202)
def provision_object(sid: int, domain: UUID, data: ProvisionRequest, user=Depends(admin)):
    _server(sid)
    return create(ChangeRequestCreate(server_id=sid, domain_uuid=domain,
        action=f"{data.object}.{data.operation}", reason=data.reason, payload=data.payload), user)


@router.post("/servers/{sid}/domains", dependencies=[Depends(guard)], status_code=202)
def provision_domain(sid: int, data: DomainProvisionRequest, user=Depends(admin)):
    _server(sid)
    return create(ChangeRequestCreate(server_id=sid, action="domain.create", reason=data.reason, payload={
        "domain_name":data.domain_name,
        "domain_description":data.domain_description,
        "domain_enabled":data.domain_enabled,
    }), user)
