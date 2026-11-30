"""Read-only deployment smoke checks; standard library only."""
import os, json, urllib.request, urllib.error
base=os.environ.get("RVM_TEST_URL","http://127.0.0.1:6050").rstrip("/")
def check(path, expected):
    try:
        with urllib.request.urlopen(base+path,timeout=10) as res:
            status=res.status
            body=res.read()
            headers=res.headers
    except urllib.error.HTTPError as res:
        status=res.code
        body=res.read()
        headers=res.headers
    assert status==expected,(path,status,expected)
    if path.startswith("/api/"):
        assert headers.get("Cache-Control")=="no-store",path
    print("PASS",path,status)
    return body
check("/",200)
assert json.loads(check("/api/health/live",200))["status"]=="ok"
assert json.loads(check("/api/health/ready",200))["database"]=="connected"
assert isinstance(json.loads(check("/api/auth/status",200))["setup_required"],bool)
check("/api/auth/me",401)
check("/api/info",401)
