"""Destructive-to-test-state checks. Run ONLY on the disposable CI stack."""
import os,json,urllib.request,urllib.error,http.cookiejar
assert os.environ.get("RVM_DISPOSABLE_TEST")=="yes"
base="http://127.0.0.1:6050"
jar=http.cookiejar.CookieJar()
client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
def req(path,status,data=None,origin=base):
    headers={"Origin":origin}
    if data is not None: headers["Content-Type"]="application/json"
    request=urllib.request.Request(base+path,data=None if data is None else json.dumps(data).encode(),headers=headers)
    try: response=client.open(request,timeout=15)
    except urllib.error.HTTPError as exc: response=exc
    with response:
        assert response.code==status,(path,response.code,status)
        body=json.loads(response.read())
    print("PASS",path,status)
    return body
assert req("/api/auth/status",200)["setup_required"]
creds={"username":"ci_admin","password":"CI-only-password-123"}
setup={**creds,"setup_token":os.environ["RVM_SETUP_TOKEN"]}
req("/api/auth/setup",403,{**setup,"setup_token":"wrong"})
req("/api/auth/setup",403,setup,origin="http://invalid.example")
req("/api/auth/setup",422,{**setup,"password":"short"})
req("/api/auth/setup",200,setup)
assert not req("/api/auth/status",200)["setup_required"]
assert req("/api/auth/me",200)["role"]=="admin"
req("/api/info",200)
req("/api/auth/setup",409,setup)
req("/api/auth/logout",200,{})
req("/api/auth/me",401)
req("/api/auth/login",200,creds)
req("/api/auth/logout",200,{})
for _ in range(5): req("/api/auth/login",401,{**creds,"password":"wrong"})
req("/api/auth/login",429,creds)
