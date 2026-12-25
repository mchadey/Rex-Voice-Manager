"""Tenant-scoped recording inventory; audio remains available from call details."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text

from .auth import audit
from .db import engine
from .pbx import admin

router = APIRouter(prefix="/api/recordings")


@router.get("")
def inventory(after: int = Query(0, ge=0), user=Depends(admin)):
    with engine.begin() as conn:
        rows = conn.execute(text("""
            SELECT l.server_id, p.name AS server_name, l.domain_uuid,
                   count(*) AS recordings, min(l.started) AS first_recording,
                   max(l.started) AS latest_recording,
                   coalesce(sum(l.duration), 0) AS total_seconds
            FROM rex_call_legs l JOIN rex_pbx_servers p ON p.id=l.server_id
            WHERE p.enabled AND l.recording_referenced IS TRUE
              AND l.server_id > :after
            GROUP BY l.server_id,p.name,l.domain_uuid
            ORDER BY l.server_id,l.domain_uuid
            LIMIT 101
        """), {"after": after}).mappings().all()
        audit(conn, "recording_inventory", user["username"])
    return {"recordings": [dict(row) for row in rows[:100]],
            "next": rows[100]["server_id"] if len(rows) > 100 else None}
