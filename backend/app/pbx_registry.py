import os, ipaddress
from cryptography.fernet import Fernet, InvalidToken
from cryptography import x509
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from .auth import guard, audit
from .db import engine
from .pbx import admin, Probe, probe

router=APIRouter(prefix="/api/pbx/servers",dependencies=[Depends(admin)])
fields="id,name,host,enabled,status,tls,postgresql,last_checked,last_success,certificate_expires,revision"

class ServerInput(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    host:str=Field(max_length=45)
    password:SecretStr|None=None
    certificate:str|None=Field(default=None,max_length=16384)
    enabled:bool=True

def cipher():
    try:
        return Fernet(os.environ.get("RVM_PBX_ENCRYPTION_KEY","").encode())
    except ValueError:
        raise HTTPException(503,"PBX encryption key is not configured")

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

@router.get("")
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
            conn.execute(text("UPDATE rex_pbx_servers SET name=:name,host=:host,password_cipher=:password_cipher,certificate=:certificate,certificate_expires=:certificate_expires,enabled=:enabled,status='untested',tls=NULL,postgresql=NULL,last_checked=NULL,last_success=NULL,revision=revision+1 WHERE id=:id"),dict(values,id=sid))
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
    try:
        password=cipher().decrypt(row["password_cipher"].encode()).decode()
    except InvalidToken:
        raise HTTPException(503,"Stored credentials cannot be decrypted")
    failure=None
    try:
        result=probe(Probe(host=row["host"],password=SecretStr(password),certificate=row["certificate"]),user)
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
