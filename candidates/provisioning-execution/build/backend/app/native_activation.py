"""Fixed SSH forced-command transport; native activation is off by default."""
import ipaddress
import json
import os
from pathlib import Path
import subprocess
from uuid import UUID

from fastapi import HTTPException

OBJECTS = ("ivr_option", "ring_group_destination")
SECRET_ROOT = Path("/run/secrets")

def enabled():
    return os.getenv("RVM_NATIVE_ACTIVATION_ENABLED") == "1"

def configuration(row):
    if not enabled():
        raise HTTPException(409, "Native activation transport is not enabled")
    try:
        host = str(ipaddress.ip_address(row["host"]))
    except ValueError:
        raise HTTPException(409, "Native activation requires an approved PBX IP address")
    allowed = {item.strip() for item in os.getenv("RVM_PBX_ALLOWED_IPS", "").split(",") if item.strip()}
    if host not in allowed or not row["enabled"] or not row.get("connector_enabled"):
        raise HTTPException(409, "PBX native activation is not authorized")
    sid = int(row["id"])
    if sid < 1:
        raise HTTPException(409, "Invalid activation server")
    key = SECRET_ROOT / f"rvm-activation-{sid}"
    known = SECRET_ROOT / "rvm-activation-known_hosts"
    if not key.is_file() or not known.is_file() or key.stat().st_mode & 0o077:
        raise HTTPException(409, "Protected activation key and pinned host keys are required")
    return host, key, known

def activate(row, request_id, kind, domain, identifier):
    if kind not in OBJECTS:
        raise HTTPException(409, "Native activation is not implemented for this object")
    host, key, known = configuration(row)
    payload = {"request_id": str(UUID(str(request_id))), "object": kind,
               "domain_uuid": str(UUID(str(domain))), "object_uuid": str(UUID(str(identifier)))}
    command = ["/usr/bin/ssh", "-F", "/dev/null", "-T", "-o", "BatchMode=yes",
               "-o", "StrictHostKeyChecking=yes", "-o", "IdentitiesOnly=yes",
               "-o", "ConnectTimeout=5", "-o", "ClearAllForwardings=yes",
               "-o", f"UserKnownHostsFile={known}", "-i", str(key),
               f"rvm_connector@{host}", "rvm-activate"]
    result = subprocess.run(command, input=json.dumps(payload).encode(), capture_output=True,
                            timeout=45, check=False, env={"PATH": "/usr/bin:/bin"})
    if result.returncode or len(result.stdout) > 8192:
        raise RuntimeError("Native activation outcome is unverified")
    response = json.loads(result.stdout)
    if (response.get("request_id") != payload["request_id"]
            or response.get("state") != "runtime_refresh_completed"):
        raise RuntimeError("Native activation outcome is unverified")
    actual = response.get("result", {})
    if any(actual.get(key) != payload[key] for key in ("object", "domain_uuid", "object_uuid")):
        raise RuntimeError("Native activation scope mismatch")
    return {"state": "runtime_refresh_completed", "call_acceptance_verified": False}
