"""Sanitized application audit events for administrators."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text

from .auth import audit
from .db import engine
from .pbx import admin

router = APIRouter(prefix="/api/audit-logs")


@router.get("")
def events(before: int = Query(9223372036854775807, gt=0, le=9223372036854775807),
           user=Depends(admin)):
    with engine.begin() as conn:
        rows = conn.execute(text("""
            SELECT id, created_at, username, event
            FROM rex_auth_audit
            WHERE id < :before
            ORDER BY id DESC
            LIMIT 101
        """), {"before": before}).mappings().all()
        audit(conn, "audit_log_view", user["username"])
    return {"events": [dict(row) for row in rows[:100]],
            "next": rows[100]["id"] if len(rows) > 100 else None}
