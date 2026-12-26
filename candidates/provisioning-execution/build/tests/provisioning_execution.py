"""Disposable HTTP and durable provisioning claim regression tests."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch
from app import connectors
from app.change_requests import execute

capabilities = req("/api/change-requests/capabilities", 200)
assert len(capabilities["objects"]) == 10 and not capabilities["activation_available"]
assert all("password" not in field for item in capabilities["objects"] for field in item["fields"])

sql("UPDATE rex_pbx_servers SET enabled=true,connector_enabled=true,connector_capabilities='[\"provisioning\"]'::jsonb WHERE id=1")

def request_change():
    return req("/api/change-requests", 200, {
        "server_id": 1, "domain_uuid": a, "action": "extension.create",
        "reason": "Synthetic isolated execution test", "payload": {"extension": "99001"}})

with patch.object(connectors, "provision") as write:
    change = request_change()
    path = f"/api/change-requests/{change['id']}"
    req(path + "/execute", 409, {})
    write.assert_not_called()
    req(path + "/approve", 200, {})
    entered, release = Event(), Event()
    def remote(*args):
        entered.set()
        assert release.wait(10), "Test did not release the simulated PBX write"
        return {"changed": True, "runtime_reload_required": True}
    write.side_effect = remote
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(execute, change["id"], {"username": "ci_admin"})
        try:
            assert entered.wait(10)
            assert req(path + "/execute", 200, {})["state"] == "running"
        finally:
            release.set()
        assert pending.result(timeout=10)["state"] == "pending_activation"
    assert req(path + "/execute", 200, {})["state"] == "pending_activation"
    assert req(path + "/execution", 200)["result"]["changed"]
    assert write.call_count == 1
    failed = request_change()
    req(f"/api/change-requests/{failed['id']}/approve", 200, {})
    write.side_effect = RuntimeError("private-driver-data-must-not-leak")
    result = req(f"/api/change-requests/{failed['id']}/execute", 200, {})
    assert result["state"] == "outcome_unknown"
    assert "private-driver" not in str(result)
    req(f"/api/change-requests/{failed['id']}/execute", 200, {})
    assert write.call_count == 2
    stale = request_change()
    req(f"/api/change-requests/{stale['id']}/approve", 200, {})
    sql("UPDATE rex_pbx_servers SET revision=revision+1 WHERE id=1")
    req(f"/api/change-requests/{stale['id']}/execute", 409, {})
    assert write.call_count == 2
    queued = req(f"/api/provisioning/servers/1/{a}", 202, {
        "object": "extension", "operation": "create", "reason": "Reviewed legacy endpoint test",
        "payload": {"extension": "99002"}})
    assert queued["status"] == "pending"
    assert write.call_count == 2
    req(f"/api/provisioning/servers/1/{a}", 422, {
        "object": "extension", "operation": "create", "reason": "Reject exposed credentials",
        "payload": {"extension": "99003", "password": "must-not-store"}})
with patch.object(connectors, "create_domain") as write:
    queued = req("/api/provisioning/servers/1/domains", 202, {
        "reason": "Create isolated synthetic domain", "domain_name": "synthetic.example"})
    assert queued["status"] == "pending" and queued["domain_uuid"] is None
    write.assert_not_called()
from app import native_activation
from app.change_requests import activate_request
from uuid import uuid4

def activation_change():
    change = req("/api/change-requests", 200, {
        "server_id": 1, "domain_uuid": a, "action": "ivr_option.create",
        "reason": "Synthetic native activation test", "payload": {
            "ivr_menu_uuid": str(uuid4()), "ivr_menu_option_digits": "1"}})
    path = f"/api/change-requests/{change['id']}"
    req(path + "/approve", 200, {})
    with patch.object(connectors, "provision", return_value={"id": str(uuid4()), "changed": True}):
        req(path + "/execute", 200, {})
    return change, path

change, path = activation_change()
req(path + "/activate", 409, {})  # Disabled transport must not create a claim.
req(path + "/activation", 404)
with patch.object(native_activation, "configuration"), patch.object(native_activation, "activate") as refresh:
    entered, release = Event(), Event()
    def runtime(*args):
        entered.set()
        assert release.wait(10)
        return {"state": "runtime_refresh_completed", "call_acceptance_verified": False}
    refresh.side_effect = runtime
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(activate_request, change["id"], {"username": "ci_admin"})
        try:
            assert entered.wait(10)
            assert req(path + "/activate", 200, {})["state"] == "running"
        finally:
            release.set()
        assert pending.result(timeout=10)["state"] == "runtime_refresh_completed"
    assert req(path + "/activate", 200, {})["state"] == "runtime_refresh_completed"
    assert refresh.call_count == 1
    failed, failed_path = activation_change()
    refresh.side_effect = RuntimeError("private-native-error")
    outcome = req(failed_path + "/activate", 200, {})
    assert outcome["state"] == "outcome_unknown" and "private-native" not in str(outcome)
    req(failed_path + "/activate", 200, {})
    assert refresh.call_count == 2
    listed = req("/api/change-requests", 200)["requests"]
    assert next(r for r in listed if r["id"] == change["id"])["execution_state"] == "runtime_refresh_completed"
print("PASS native activation disabled gate, durable claim, concurrent/repeated dispatch and sanitized uncertainty")
import os
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from fastapi import HTTPException
with tempfile.TemporaryDirectory() as temporary:
    secrets = Path(temporary)
    key = secrets / "rvm-activation-1"
    key.write_text("synthetic-key-not-used")
    key.chmod(0o600)
    (secrets / "rvm-activation-known_hosts").write_text("synthetic-pinned-host-not-used")
    row = {"host": "192.0.2.1", "id": 1, "enabled": True, "connector_enabled": True}
    identity, domain, identifier = (str(uuid4()) for _ in range(3))
    response = {"request_id": identity, "state": "runtime_refresh_completed", "result": {
        "object": "ivr_option", "domain_uuid": domain, "object_uuid": identifier}}
    with patch.dict(os.environ, {"RVM_NATIVE_ACTIVATION_ENABLED": "1", "RVM_PBX_ALLOWED_IPS": "192.0.2.1"}), patch.object(native_activation, "SECRET_ROOT", secrets), patch.object(native_activation.subprocess, "run") as ssh:
        ssh.return_value = SimpleNamespace(returncode=0, stdout=json.dumps(response).encode())
        assert native_activation.activate(row, identity, "ivr_option", domain, identifier)["state"] == "runtime_refresh_completed"
        args, kwargs = ssh.call_args
        assert "StrictHostKeyChecking=yes" in args[0] and args[0][-1] == "rvm-activate"
        assert not kwargs.get("shell") and kwargs["timeout"] == 45
        assert json.loads(kwargs["input"])["object_uuid"] == identifier
        response["result"]["domain_uuid"] = str(uuid4())
        ssh.return_value.stdout = json.dumps(response).encode()
        try:
            native_activation.activate(row, identity, "ivr_option", domain, identifier)
            raise AssertionError("Foreign response accepted")
        except RuntimeError:
            pass
        key.chmod(0o644)
        try:
            native_activation.configuration(row)
            raise AssertionError("Unprotected key accepted")
        except HTTPException as error:
            assert error.status_code == 409
print("PASS native SSH strict pinning, fixed command, scope response and key permissions")
sql("UPDATE rex_pbx_servers SET enabled=false,connector_enabled=false,connector_capabilities='[]'::jsonb WHERE id=1")
print("PASS approval execution, concurrent/repeated clicks, uncertain outcomes, revision pin and direct-write bypass prevention")
