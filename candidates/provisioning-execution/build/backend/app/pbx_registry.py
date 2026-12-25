import os, ipaddress, re, json, hmac
from cryptography.fernet import Fernet, InvalidToken
from cryptography import x509
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from .auth import guard, audit
from .db import engine
from .pbx import admin, Probe, probe

# Keep the token-authenticated enrollment route on this router without a
# session dependency. Every other route declares the administrator guard
# explicitly below; the enrollment token is the only credential accepted by
# the bundle bootstrap path.
router=APIRouter(prefix="/api/pbx/servers")
fields="""id,name,host,enabled,status,tls,postgresql,last_checked,last_success,
certificate_expires,revision,connector_username,connector_enabled,connector_status,
connector_tenants,connector_capabilities,connector_last_checked"""

class ServerInput(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    host:str=Field(max_length=45)
    password:SecretStr|None=None
    certificate:str|None=Field(default=None,max_length=16384)
    enabled:bool=True


class ConnectorInput(BaseModel):
    username: str = Field(default="rvm_connector", pattern=r"^[a-zA-Z0-9_]+$", max_length=63)
    password: SecretStr
    pbx_address: str | None = Field(default=None, max_length=45)
    tenant_domains: list[str] = Field(default_factory=list, max_length=500)
    capabilities: list[str] = Field(default_factory=lambda: [
        "pbx_discovery", "cdr_archive", "recording_archive",
        "routing_audit", "provisioning"
    ], max_length=50)

def cipher():
    try:
        return Fernet(os.environ.get("RVM_PBX_ENCRYPTION_KEY","").encode())
    except ValueError:
        raise HTTPException(503,"PBX encryption key is not configured")


def connection_credentials(row):
    """Return the enrolled connector account, or the legacy reader.

    Existing installations can continue discovery with their pre-enrollment
    reader until the bundle registers ``rvm_connector``. Once enrolled, all
    application reads use that same account in a read-only transaction while
    the writer uses it only for explicitly allowlisted mutations.
    """
    if row.get("connector_enabled") and row.get("connector_password_cipher"):
        username = row.get("connector_username") or "rvm_connector"
        encrypted = row["connector_password_cipher"]
    else:
        username = "rvm_reader"
        encrypted = row.get("password_cipher")
    if not encrypted:
        raise HTTPException(503, "PBX connector credentials are not configured")
    try:
        password = cipher().decrypt(encrypted.encode()).decode()
    except (InvalidToken, AttributeError):
        raise HTTPException(503, "Stored PBX connector credentials cannot be decrypted")
    return username, password

def get_row(conn, sid):
    row=conn.execute(text("SELECT * FROM rex_pbx_servers WHERE id=:id"),{"id":sid}).mappings().first()
    if not row:
        raise HTTPException(404,"Server not found")
    return dict(row)

def prepare(data, old=None):
    try:
        host=str(ipaddress.ip_address(data.host))
    except ValueError:
        raise HTTPException(422,"Enter an approved IP address")
    if host not in {x.strip() for x in os.getenv("RVM_PBX_ALLOWED_IPS","").split(",")}:
        raise HTTPException(403,"PBX endpoint is not approved")
    name=data.name.strip()
    if not name:
        raise HTTPException(422,"Server name required")
    cert=data.certificate if data.certificate else (old or {}).get("certificate")
    password=data.password.get_secret_value() if data.password else ""
    if not cert or (not password and not old):
        raise HTTPException(422,"Password and certificate required")
    if old and host!=old["host"] and (not password or not data.certificate):
        raise HTTPException(422,"Changing host requires new credentials and certificate")
    try:
        parsed=x509.load_pem_x509_certificate(cert.encode())
        expiry=parsed.not_valid_after_utc
    except ValueError:
        raise HTTPException(422,"Invalid PEM certificate")
    key=cipher()
    encrypted=key.encrypt(password.encode()).decode() if password else old["password_cipher"]
    return dict(name=name,host=host,password_cipher=encrypted,certificate=cert,certificate_expires=expiry,enabled=data.enabled)


def prepare_connector(data):
    if data.username != "rvm_connector":
        raise HTTPException(422, "The connector account must be rvm_connector")
    domains=[]
    for domain in data.tenant_domains:
        value=domain.strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*\.[a-z]{2,63}", value):
            raise HTTPException(422, "Tenant domains must be valid DNS names")
        if value not in domains:
            domains.append(value)
    capabilities=[]
    allowed={"pbx_discovery", "cdr_archive", "recording_archive", "routing_audit", "provisioning"}
    for capability in data.capabilities:
        if capability not in allowed:
            raise HTTPException(422, "Unsupported connector capability")
        if capability not in capabilities:
            capabilities.append(capability)
    if "provisioning" in capabilities and not domains:
        raise HTTPException(422, "Provisioning requires at least one tenant domain")
    return {
        "username": data.username,
        "password_cipher": cipher().encrypt(data.password.get_secret_value().encode()).decode(),
        "tenants": domains,
        "capabilities": capabilities,
    }


def validate_enrollment_target(row, data):
    if not data.pbx_address:
        return
    try:
        target = str(ipaddress.ip_address(data.pbx_address))
    except ValueError:
        raise HTTPException(422, "Invalid PBX address in connector enrollment")
    if target != row["host"]:
        raise HTTPException(409, "Connector bundle PBX address does not match this server")

@router.get("", dependencies=[Depends(admin)])
def listing():
    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(text("SELECT "+fields+" FROM rex_pbx_servers ORDER BY name,id")).mappings()]

@router.post("",dependencies=[Depends(guard)],status_code=201)
def create(data:ServerInput,user=Depends(admin)):
    values=prepare(data)
    try:
        with engine.begin() as conn:
            sid=conn.execute(text("INSERT INTO rex_pbx_servers(name,host,password_cipher,certificate,certificate_expires,enabled) VALUES (:name,:host,:password_cipher,:certificate,:certificate_expires,:enabled) RETURNING id"),values).scalar_one()
            audit(conn,"pbx_server_created:"+str(sid),user["username"])
    except IntegrityError:
        raise HTTPException(409,"Server address already registered")
    return {"id":sid}

@router.put("/{sid}",dependencies=[Depends(guard)])
def edit(sid:int,data:ServerInput,user=Depends(admin)):
    try:
        with engine.begin() as conn:
            conn.execute(text("SELECT id FROM rex_pbx_servers WHERE id=:id FOR UPDATE"),{"id":sid})
            old=get_row(conn,sid)
            values=prepare(data,old)
            connector_reset = old["host"] != values["host"] or old["certificate"] != values["certificate"]
            reset_sql = ",connector_enabled=false,connector_status='not_configured',connector_password_cipher=NULL,connector_tenants='[]'::jsonb,connector_capabilities='[]'::jsonb,connector_last_checked=NULL" if connector_reset else ""
            conn.execute(text("UPDATE rex_pbx_servers SET name=:name,host=:host,password_cipher=:password_cipher,certificate=:certificate,certificate_expires=:certificate_expires,enabled=:enabled,status='untested',tls=NULL,postgresql=NULL,last_checked=NULL,last_success=NULL,revision=revision+1"+reset_sql+" WHERE id=:id"),dict(values,id=sid))
            audit(conn,"pbx_server_updated:"+str(sid),user["username"])
    except IntegrityError:
        raise HTTPException(409,"Server address already registered")
    return {"status":"saved"}

@router.post("/{sid}/test",dependencies=[Depends(guard)])
def test(sid:int,user=Depends(admin)):
    with engine.connect() as conn:
        row=get_row(conn,sid)
    if not row["enabled"]:
        raise HTTPException(409,"Server is disabled")
    username, password = connection_credentials(row)
    failure=None
    try:
        result=probe(Probe(host=row["host"],username=username,password=SecretStr(password),certificate=row["certificate"]),user)
    except HTTPException as exc:
        failure=exc
        result={}
    with engine.begin() as conn:
        updated=conn.execute(text("UPDATE rex_pbx_servers SET status=:status,tls=:tls,postgresql=:pg,last_checked=now(),last_success=CASE WHEN :ok THEN now() ELSE last_success END WHERE id=:id AND revision=:rev AND enabled"),dict(status="unavailable" if failure else "connected",tls=result.get("tls"),pg=result.get("postgresql"),ok=failure is None,id=sid,rev=row["revision"]))
        if updated.rowcount!=1:
            raise HTTPException(409,"Server changed during test; retry")
        audit(conn,("pbx_server_test_failed:" if failure else "pbx_server_test_success:")+str(sid),user["username"])
    if failure:
        raise failure
    return result


@router.post("/{sid}/connector", dependencies=[Depends(guard)])
def register_connector(sid: int, data: ConnectorInput, user=Depends(admin)):
    values=prepare_connector(data)
    with engine.begin() as conn:
        row=get_row(conn,sid)
        if not row["enabled"]:
            raise HTTPException(409, "Server is disabled")
        validate_enrollment_target(row, data)
        conn.execute(text("""UPDATE rex_pbx_servers
            SET connector_username=:username,
                connector_password_cipher=:password_cipher,
                connector_enabled=true,
                connector_status='not_tested',
                connector_tenants=CAST(:tenants AS jsonb),
                connector_capabilities=CAST(:capabilities AS jsonb),
                connector_last_checked=NULL,
                revision=revision+1
            WHERE id=:id"""), {
                "id": sid,
                "username": values["username"],
                "password_cipher": values["password_cipher"],
                "tenants": json.dumps(values["tenants"]),
                "capabilities": json.dumps(values["capabilities"]),
            })
        audit(conn, "pbx_connector_registered:"+str(sid), user["username"])
    return {"status":"saved", "server_id":sid, "username":values["username"],
            "tenant_domains":values["tenants"], "capabilities":values["capabilities"]}


@router.post("/{sid}/connector/test", dependencies=[Depends(guard)])
def test_connector(sid: int, user=Depends(admin)):
    from .writer_adapter import probe as writer_probe
    with engine.connect() as conn:
        row=get_row(conn,sid)
    if not row["enabled"] or not row.get("connector_enabled"):
        raise HTTPException(409, "Connector provisioning is not enabled")
    failure=None
    try:
        result=writer_probe(row)
    except HTTPException as exc:
        failure=exc
        result={}
    with engine.begin() as conn:
        conn.execute(text("""UPDATE rex_pbx_servers
            SET connector_status=:status,connector_last_checked=now()
            WHERE id=:id AND revision=:revision"""), {
                "status":"unavailable" if failure else "connected",
                "id":sid,"revision":row["revision"]})
        audit(conn, ("pbx_connector_test_failed:" if failure else "pbx_connector_test_success:")+str(sid), user["username"])
    if failure:
        raise failure
    return result


@router.post("/connector/enroll")
def enroll_connector_by_host(data: ConnectorInput, request: Request):
    if not data.pbx_address:
        raise HTTPException(422, "pbx_address is required when server_id is omitted")
    try:
        host = str(ipaddress.ip_address(data.pbx_address))
    except ValueError:
        raise HTTPException(422, "Invalid PBX address in connector enrollment")
    with engine.connect() as conn:
        sid = conn.execute(text("SELECT id FROM rex_pbx_servers WHERE host=:host AND enabled"), {"host": host}).scalar_one_or_none()
    if sid is None:
        raise HTTPException(404, "No enabled PBX server matches the connector address")
    return enroll_connector(sid, data, request)


@router.post("/{sid}/connector/enroll")
def enroll_connector(sid: int, data: ConnectorInput, request: Request):
    expected=os.environ.get("RVM_CONNECTOR_ENROLLMENT_TOKEN", "")
    supplied=request.headers.get("x-rvm-connector-token", "")
    if not expected:
        raise HTTPException(503, "Connector enrollment is not configured")
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(403, "Invalid connector enrollment token")
    values=prepare_connector(data)
    with engine.begin() as conn:
        row=get_row(conn,sid)
        if not row["enabled"]:
            raise HTTPException(409, "Server is disabled")
        validate_enrollment_target(row, data)
        conn.execute(text("""UPDATE rex_pbx_servers
            SET connector_username=:username,
                connector_password_cipher=:password_cipher,
                connector_enabled=true,
                connector_status='not_tested',
                connector_tenants=CAST(:tenants AS jsonb),
                connector_capabilities=CAST(:capabilities AS jsonb),
                connector_last_checked=NULL,
                revision=revision+1
            WHERE id=:id"""), {
                "id": sid,
                "username": values["username"],
                "password_cipher": values["password_cipher"],
                "tenants": json.dumps(values["tenants"]),
                "capabilities": json.dumps(values["capabilities"]),
            })
        audit(conn, "pbx_connector_enrolled:"+str(sid), "connector-enrollment")
    return {"status":"enrolled", "server_id":sid, "username":values["username"],
            "tenant_domains":values["tenants"], "capabilities":values["capabilities"]}
