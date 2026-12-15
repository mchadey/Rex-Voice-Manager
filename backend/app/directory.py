"""Read-only staff directory. Only explicit server/domain pairs are eligible."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text

from . import connectors
from .auth import current
from .db import engine
from .pbx_registry import get_row

router = APIRouter(prefix="/api/directory")
GRANTS = """SELECT g.server_id, g.domain_uuid FROM rex_directory_grants g
    JOIN rex_users u ON u.id=g.user_id
    JOIN rex_mfa m ON m.user_id=u.id
    JOIN rex_pbx_servers s ON s.id=g.server_id
    WHERE u.id=:uid AND u.active AND u.role='operator' AND s.enabled"""


def operator(user=Depends(current)):
    if user["role"] != "operator" or not user["mfa_enabled"]:
        raise HTTPException(403, "Enrolled operator required")
    return user["id"]


def authorized(conn, uid, sid, domain):
    query = text(GRANTS + " AND g.server_id=:sid AND g.domain_uuid=:domain")
    if not conn.execute(query, dict(uid=uid, sid=sid, domain=domain)).first():
        raise HTTPException(404, "Directory unavailable")


@router.get("")
def available(uid=Depends(operator)):
    with engine.connect() as conn:
        return [dict(row) for row in conn.execute(
            text(GRANTS + " ORDER BY g.server_id,g.domain_uuid"), {"uid":uid}
        ).mappings()]


@router.get("/{sid}/{domain}")
def directory(sid:int, domain:UUID, uid=Depends(operator)):
    with engine.connect() as conn:
        authorized(conn, uid, sid, domain)
        row = get_row(conn, sid)
    records = connectors.extensions(row, domain)
    if any(r["domain_uuid"] != domain or r["server_id"] != sid for r in records):
        raise HTTPException(503, "Directory unavailable")
    with engine.connect() as conn:
        authorized(conn, uid, sid, domain)
    return {"domain": records[0]["domain_name"] if records else None,
            "entries": [{"extension":r["extension"], "first":r["directory_first_name"],
                         "last":r["directory_last_name"]} for r in records[:10000]
                        if r["enabled"] is True], "truncated":len(records)>10000}
