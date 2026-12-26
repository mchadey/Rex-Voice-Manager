"""Audited PBX review workflow with durable, single-attempt write execution."""
import json
import re
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from .auth import audit, guard
from .db import engine
from .pbx import admin
from . import connectors, writer_adapter, native_activation
from .pbx_registry import get_row

router = APIRouter(prefix="/api/change-requests")
SECRET_KEY = re.compile(r"(?:password|secret|token|private.?key|credential)", re.I)
ALLOWED_ACTIONS = {
    "device.update", "extension.update", "gateway.update", "ivr.update",
    "ring_group.update", "schedule.publish", "emergency_route.update",
    "voicemail.update",
}
EXECUTABLE_ACTIONS = {f"{kind}.{operation}" for kind in writer_adapter.OBJECTS
                      for operation in ("create", "update")} | {"domain.create"}
ALLOWED_ACTIONS |= EXECUTABLE_ACTIONS


class ChangeRequestCreate(BaseModel):
    server_id: int = Field(ge=1)
    domain_uuid: UUID | None = None
    action: str = Field(min_length=1, max_length=64)
    reason: str = Field(min_length=8, max_length=500)
    payload: dict[str, Any] = Field(default_factory=dict)


class Decision(BaseModel):
    note: str = Field(default="", max_length=500)


def _contains_secret(value: Any) -> bool:
    if isinstance(value, dict):
        return any(SECRET_KEY.search(str(key)) or _contains_secret(item)
                   for key, item in value.items())
    if isinstance(value, list):
        return any(_contains_secret(item) for item in value)
    return False


@router.get("/capabilities", dependencies=[Depends(admin)])
def capabilities():
    return {"objects": [{"name": kind, "id_field": spec["id"],
                         "required": list(spec["required"]),
                         "fields": sorted(spec["fields"] - writer_adapter.SECRET_FIELDS),
                         "operations": ["create", "update"]}
                        for kind, spec in writer_adapter.OBJECTS.items()] + [
                            {"name": "domain", "id_field": "domain_uuid",
                             "required": ["domain_name"],
                             "fields": ["domain_name", "domain_description", "domain_enabled"],
                             "operations": ["create"]}],
            "activation_available": native_activation.enabled(),
            "activation_objects": list(native_activation.OBJECTS) if native_activation.enabled() else []}


@router.get("", dependencies=[Depends(admin)])
def listing(status: str | None = Query(None, pattern="^(pending|approved|rejected|cancelled)$"),
            limit: int = Query(100, ge=1, le=500)):
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT id,server_id,domain_uuid,requested_by,action,reason,payload,status,
                   decided_by,decision_note,created_at,decided_at,server_revision,
                   COALESCE((SELECT state FROM rex_native_activations n WHERE n.request_id=rex_change_requests.id),
                            (SELECT state FROM rex_provisioning_executions e WHERE e.request_id=rex_change_requests.id)) AS execution_state
            FROM rex_change_requests
            WHERE (CAST(:status AS text) IS NULL OR status=:status)
            ORDER BY created_at DESC,id DESC LIMIT :limit
        """), {"status": status, "limit": limit}).mappings().all()
    return {"requests": [dict(row) for row in rows], "count": len(rows)}


@router.post("", dependencies=[Depends(guard)])
def create(data: ChangeRequestCreate, user=Depends(admin)):
    if data.action not in ALLOWED_ACTIONS:
        raise HTTPException(422, "Unsupported PBX change action")
    if _contains_secret(data.payload):
        raise HTTPException(422, "Secrets must never be included in a change request")
    if data.action == "domain.create":
        if data.domain_uuid is not None:
            raise HTTPException(422, "A new domain must not specify an existing tenant UUID")
        if (set(data.payload) - {"domain_name", "domain_description", "domain_enabled"}
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,63}", str(data.payload.get("domain_name", "")))):
            raise HTTPException(422, "Invalid domain payload")
        if "domain_enabled" in data.payload and not isinstance(data.payload["domain_enabled"], bool):
            raise HTTPException(422, "domain_enabled must be a boolean")
    elif data.domain_uuid is None:
        raise HTTPException(422, "Tenant domain UUID is required")
    elif data.action in EXECUTABLE_ACTIONS:
        kind, operation = data.action.split(".")
        values = writer_adapter._clean_payload(kind, data.payload, operation)
        if operation == "update":
            try:
                UUID(str(data.payload.get(writer_adapter.OBJECTS[kind]["id"])))
            except ValueError as error:
                raise HTTPException(422, "A valid object UUID is required for update") from error
            if not values:
                raise HTTPException(422, "At least one field is required for update")
    try:
        payload_json = json.dumps(data.payload, separators=(",", ":"))
    except (TypeError, ValueError) as error:
        raise HTTPException(422, "Change request payload must be JSON") from error
    if len(payload_json.encode()) > 65536:
        raise HTTPException(422, "Change request payload exceeds 64 KiB")
    with engine.begin() as conn:
        server = conn.execute(text(
            "SELECT revision FROM rex_pbx_servers WHERE id=:sid AND enabled FOR SHARE"
        ), {"sid": data.server_id}).scalar_one_or_none()
        if server is None:
            raise HTTPException(409, "PBX server is disabled or unavailable")
        row = conn.execute(text("""
            INSERT INTO rex_change_requests
                (server_id,domain_uuid,requested_by,action,reason,payload,server_revision)
            VALUES (:sid,:domain,:user,:action,:reason,CAST(:payload AS jsonb),:revision)
            RETURNING id,server_id,domain_uuid,requested_by,action,reason,payload,status,
                      decided_by,decision_note,created_at,decided_at
        """), {"sid": data.server_id, "domain": str(data.domain_uuid) if data.domain_uuid else None,
                "user": user["username"], "action": data.action,
                "reason": data.reason, "payload": payload_json, "revision": server}).mappings().one()
        audit(conn, f"change_request_created:{row['id']}", user["username"])
    return dict(row)


def _decide(request_id: int, decision: str, note: str, user):
    with engine.begin() as conn:
        row = conn.execute(text("""
            UPDATE rex_change_requests
            SET status=:status,decided_by=:user,decision_note=:note,decided_at=now()
            WHERE id=:id AND status='pending'
            RETURNING id,server_id,domain_uuid,requested_by,action,reason,payload,status,
                      decided_by,decision_note,created_at,decided_at
        """), {"id": request_id, "status": decision, "user": user["username"],
                "note": note}).mappings().first()
        if row is None:
            exists = conn.execute(text("SELECT 1 FROM rex_change_requests WHERE id=:id"),
                                  {"id": request_id}).scalar()
            raise HTTPException(404 if not exists else 409,
                                "Change request is unavailable or no longer pending")
        audit(conn, f"change_request_{decision}:{request_id}", user["username"])
    return dict(row)


@router.post("/{request_id}/approve", dependencies=[Depends(guard)])
def approve(request_id: int, data: Decision | None = None, user=Depends(admin)):
    return _decide(request_id, "approved", data.note if data else "", user)


@router.post("/{request_id}/reject", dependencies=[Depends(guard)])
def reject(request_id: int, data: Decision | None = None, user=Depends(admin)):
    return _decide(request_id, "rejected", data.note if data else "", user)


@router.get("/{request_id}/execution", dependencies=[Depends(admin)])
def execution_status(request_id: int):
    with engine.connect() as conn:
        result = conn.execute(text("SELECT * FROM rex_provisioning_executions WHERE request_id=:id"),
                              {"id": request_id}).mappings().first()
    if result is None:
        raise HTTPException(404, "No execution recorded")
    return dict(result)


@router.post("/{request_id}/execute", dependencies=[Depends(guard)])
def execute(request_id: int, user=Depends(admin)):
    # Commit the claim BEFORE contacting the PBX. A crash must never make a
    # possibly committed remote operation eligible for automatic replay.
    with engine.begin() as conn:
        request = conn.execute(text("SELECT * FROM rex_change_requests WHERE id=:id FOR UPDATE"),
                               {"id": request_id}).mappings().first()
        if request is None:
            raise HTTPException(404, "Change request not found")
        previous = conn.execute(text("SELECT * FROM rex_provisioning_executions WHERE request_id=:id"),
                                {"id": request_id}).mappings().first()
        if previous:
            return dict(previous)
        if request["status"] != "approved":
            raise HTTPException(409, "Approve the change request before executing it")
        if request["action"] not in EXECUTABLE_ACTIONS:
            raise HTTPException(409, "This action has no verified writer implementation")
        row = get_row(conn, request["server_id"])
        if request["server_revision"] is None or request["server_revision"] != row["revision"]:
            raise HTTPException(409, "Server configuration changed; submit a new request for review")
        if (not row["enabled"] or not row.get("connector_enabled")
                or "provisioning" not in (row.get("connector_capabilities") or [])):
            raise HTTPException(409, "PBX provisioning connector is not enabled")
        conn.execute(text("""INSERT INTO rex_provisioning_executions
            (request_id,executed_by,state) VALUES (:id,:user,'running')"""),
            {"id": request_id, "user": user["username"]})
        audit(conn, f"provisioning_started:{request_id}", user["username"])
    try:
        if request["action"] == "domain.create":
            result = connectors.create_domain(row, request["payload"])
        else:
            kind, operation = request["action"].split(".")
            result = connectors.provision(row, request["domain_uuid"], kind, operation, request["payload"])
        state = "pending_activation"
    except Exception:
        # Do not persist exception messages: drivers can include credentials or
        # payloads. A lost connection during COMMIT has an uncertain outcome.
        result = {"message": "Verify the PBX outcome before making another request; automatic retry is disabled."}
        state = "outcome_unknown"
    with engine.begin() as conn:
        conn.execute(text("""UPDATE rex_provisioning_executions
            SET state=:state,result=CAST(:result AS jsonb),finished_at=now()
            WHERE request_id=:id"""), {"id": request_id, "state": state,
                                       "result": json.dumps(result)})
        audit(conn, f"provisioning_{state}:{request_id}", user["username"])
    return execution_status(request_id)


@router.get("/{request_id}/activation", dependencies=[Depends(admin)])
def activation_status(request_id: int):
    with engine.connect() as conn:
        result = conn.execute(text("SELECT * FROM rex_native_activations WHERE request_id=:id"),
                              {"id": request_id}).mappings().first()
    if result is None:
        raise HTTPException(404, "No activation recorded")
    return dict(result)


@router.post("/{request_id}/activate", dependencies=[Depends(guard)])
def activate_request(request_id: int, user=Depends(admin)):
    with engine.begin() as conn:
        request = conn.execute(text("SELECT * FROM rex_change_requests WHERE id=:id FOR UPDATE"),
                               {"id": request_id}).mappings().first()
        if request is None:
            raise HTTPException(404, "Change request not found")
        previous = conn.execute(text("SELECT * FROM rex_native_activations WHERE request_id=:id"),
                                {"id": request_id}).mappings().first()
        if previous:
            return dict(previous)
        written = conn.execute(text("SELECT * FROM rex_provisioning_executions WHERE request_id=:id"),
                               {"id": request_id}).mappings().first()
        kind = request["action"].split(".")[0]
        if (request["status"] != "approved" or not written or written["state"] != "pending_activation"
                or kind not in native_activation.OBJECTS):
            raise HTTPException(409, "This request is not eligible for native activation")
        row = get_row(conn, request["server_id"])
        if row["revision"] != request["server_revision"]:
            raise HTTPException(409, "Server configuration changed; inspect the saved PBX change")
        native_activation.configuration(row)
        try:
            identifier = UUID(str((written["result"] or {}).get("id")))
        except (ValueError, TypeError):
            raise HTTPException(409, "Saved PBX object identifier is unavailable; inspect the write outcome")
        activation_id = uuid4()
        conn.execute(text("""INSERT INTO rex_native_activations
            (request_id,activation_id,executed_by,state) VALUES (:id,:activation,:user,'running')"""),
            {"id": request_id, "activation": activation_id, "user": user["username"]})
        audit(conn, f"native_activation_started:{request_id}", user["username"])
    try:
        result = connectors._run_writer(row, lambda _: native_activation.activate(
            row, activation_id, kind, request["domain_uuid"], identifier))
        state = "runtime_refresh_completed"
    except Exception:
        result = {"message": "Native activation outcome is unverified; inspect before retrying."}
        state = "outcome_unknown"
    with engine.begin() as conn:
        conn.execute(text("""UPDATE rex_native_activations SET state=:state,
            result=CAST(:result AS jsonb),finished_at=now() WHERE request_id=:id"""),
            {"id": request_id, "state": state, "result": json.dumps(result)})
        audit(conn, f"native_activation_{state}:{request_id}", user["username"])
    return activation_status(request_id)
