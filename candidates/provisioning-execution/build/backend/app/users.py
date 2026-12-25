"""Read-only staff access inventory. Never serialize account or MFA rows."""
import os
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from .auth import audit
from .db import engine
from .pbx import admin

router = APIRouter(prefix="/api/users")


def reviewer(user=Depends(admin)):
    if os.getenv("RVM_REQUIRE_MFA_FOR_USERS", "0").lower() in {"1", "true", "yes"} and not user["mfa_enabled"]:
        raise HTTPException(403, "Set up an authenticator in Settings to review accounts.")
    return user


@router.get("")
def accounts(after: int = Query(0, ge=0, le=9223372036854775807), user=Depends(reviewer)):
    with engine.begin() as conn:
        rows = conn.execute(text("""
            SELECT u.id, u.username, u.role, u.active, m.user_id IS NOT NULL AS mfa_enabled,
                   (SELECT count(*) FROM rex_directory_grants g
                    WHERE g.user_id = u.id) AS assignments
            FROM rex_users u LEFT JOIN rex_mfa m ON m.user_id=u.id
            WHERE u.id > :after ORDER BY u.id LIMIT 51
        """), {"after": after}).mappings().all()
        audit(conn, "staff_access_review", user["username"])
    return {"users": [dict(row) for row in rows[:50]],
            "next": rows[49]["id"] if len(rows)>50 else None}


@router.get("/{uid}/assignments")
def assignments(uid: int, offset: int = Query(0, ge=0, le=2147483647), user=Depends(reviewer)):
    if not 0 < uid < 2**63:
        raise HTTPException(404, "Account unavailable")
    with engine.begin() as conn:
        account = conn.execute(text("""
            SELECT u.username,u.active,u.role,m.user_id IS NOT NULL AS enrolled
            FROM rex_users u LEFT JOIN rex_mfa m ON u.id=m.user_id WHERE u.id=:uid
        """), {"uid": uid}).mappings().first()
        if not account:
            raise HTTPException(404, "Account unavailable")
        grants = conn.execute(text("""
            SELECT s.name AS server, s.enabled, g.domain_uuid
            FROM rex_directory_grants g JOIN rex_pbx_servers s ON s.id=g.server_id
            WHERE g.user_id=:uid ORDER BY g.server_id,g.domain_uuid LIMIT 51 OFFSET :offset
        """), {"uid": uid, "offset": offset}).mappings().all()
        reasons = []
        if not account["active"]:
            reasons.append("Account disabled")
        if account["role"] != "operator":
            reasons.append("Operator role required")
        if not account["enrolled"]:
            reasons.append("MFA not enrolled")
        audit(conn, f"assignment_review:{uid}", user["username"])
        return {"username":account["username"], "account_blocks":reasons,
                "grants":[dict(r) for r in grants[:50]], "more":len(grants)>50}


@router.get("/reviews")
def reviews(before: int = Query(9223372036854775807, gt=0, le=9223372036854775807),
            user=Depends(reviewer)):
    with engine.begin() as conn:
        rows = conn.execute(text("""
            SELECT id,created_at,username,
                   CASE WHEN event='staff_access_review' THEN 'Staff list'
                        WHEN event='review_history' THEN 'Review history'
                        ELSE 'Directory assignments' END AS action,
                   CASE WHEN event LIKE 'assignment_review:%' THEN split_part(event,':',2) END AS account_id
            FROM rex_auth_audit
            WHERE id < :before AND (event IN ('staff_access_review','review_history')
                OR event ~ '^assignment_review:[0-9]{1,19}$')
            ORDER BY id DESC LIMIT 51
        """), {"before":before}).mappings().all()
        audit(conn, "review_history", user["username"])
        return {"events":[dict(r) for r in rows[:50]],
                "next":rows[49]["id"] if len(rows)>50 else None}
