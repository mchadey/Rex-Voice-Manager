"""Server-wide Event Guard observations. Only project known fields."""
from datetime import timezone
from ipaddress import ip_address
from fastapi import APIRouter, Depends, HTTPException, Query

from . import connectors
from .auth import audit
from .db import engine
from .pbx import admin
from .pbx_registry import get_row

router = APIRouter(prefix="/api/security-logs")
RULES = {"sip-auth-ip": "SIP source IP", "sip-auth-fail": "SIP authentication failure"}
ACTIONS = {"block": "Blocked", "blocked": "Blocked",
           "unblock": "Unblocked", "unblocked": "Unblocked"}


def normalize(row):
    address, scope = None, "Unknown"
    try:
        value = (row["source"] or "").strip()
        if "%" not in value:
            ip = ip_address(value)
            ip = getattr(ip, "ipv4_mapped", None) or ip
            address = str(ip)
            scope = "Public" if ip.is_global and not ip.is_multicast else "Non-public"
    except ValueError:
        pass
    return {
        "time": row["log_date"].astimezone(timezone.utc).isoformat(),
        "source": address, "scope": scope,
        "action": ACTIONS.get((row["status"] or "").strip().lower(), "Unknown"),
        "rule": RULES.get((row["rule"] or "").strip().lower(), "Unknown"),
    }


@router.get("/{sid}")
def report(sid: int, hours: int = Query(0, ge=0), user=Depends(admin)):
    if hours not in (0, 1, 24, 168):
        raise HTTPException(422, "Unsupported time range")
    with engine.begin() as conn:
        row = get_row(conn, sid)
        audit(conn, f"security_logs_requested:{sid}", user["username"])
    rows = connectors.security_logs(row, hours)
    if hours == 0:
        return {"events": [normalize(r) for r in rows], "truncated": False}
    return {"events": [normalize(r) for r in rows[:2000]], "truncated": len(rows) > 2000}
