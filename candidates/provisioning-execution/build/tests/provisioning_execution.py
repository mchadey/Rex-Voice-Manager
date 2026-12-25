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
sql("UPDATE rex_pbx_servers SET enabled=false,connector_enabled=false,connector_capabilities='[]'::jsonb WHERE id=1")
print("PASS approval execution, concurrent/repeated clicks, uncertain outcomes, revision pin and direct-write bypass prevention")
