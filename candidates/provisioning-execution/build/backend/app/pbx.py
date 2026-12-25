"""Phase 2A: administrator-only, explicitly allowlisted read-only connectivity."""
import os, ipaddress, ssl, tempfile
import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, SecretStr
from .auth import current, guard, audit
from .db import engine

router = APIRouter(prefix="/api/pbx")

def admin(user=Depends(current)):
    if user["role"] != "admin":
        raise HTTPException(403, "Administrator required")
    return user

class Probe(BaseModel):
    host: str
    port: int = Field(default=5432, ge=1, le=65535)
    database: str = Field(default="fusionpbx", pattern=r"^[a-zA-Z0-9_]+$", max_length=63)
    username: str = Field(default="rvm_reader", pattern=r"^[a-zA-Z0-9_]+$", max_length=63)
    password: SecretStr
    certificate: str = Field(min_length=1, max_length=16384)

@router.post("/probe", dependencies=[Depends(guard)])
def probe(data: Probe, user=Depends(admin)):
    try:
        host = str(ipaddress.ip_address(data.host))
    except ValueError:
        raise HTTPException(422, "An approved IP address is required")
    allowed = {x.strip() for x in os.getenv("RVM_PBX_ALLOWED_IPS", "").split(",")}
    if host not in allowed or data.port != 5432:
        raise HTTPException(403, "PBX endpoint is not approved")
    if data.username not in {"rvm_reader", "rvm_connector"} or data.database != "fusionpbx":
        raise HTTPException(422, "Use the dedicated connector account and database")
    try:
        ssl.PEM_cert_to_DER_cert(data.certificate.strip())
        with tempfile.NamedTemporaryFile(mode="w", suffix=".pem") as cert:
            cert.write(data.certificate.strip()+"\n")
            cert.flush()
            with psycopg.connect(host=host, port=data.port, dbname=data.database,
                user=data.username, password=data.password.get_secret_value(),
                sslmode="verify-full", sslrootcert=cert.name, connect_timeout=5,
                options="-c default_transaction_read_only=on -c statement_timeout=5000",
                application_name="rex-voice-manager") as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT current_user, current_database(), current_setting('transaction_read_only'), version()")
                    identity = cur.fetchone()
                    cur.execute("SELECT ssl, version FROM pg_stat_ssl WHERE pid=pg_backend_pid()")
                    tls = cur.fetchone()
                    if identity[2] != "on" or not tls or not tls[0]:
                        raise ValueError("Unsafe connection")
                    cur.execute("SELECT domain_uuid, domain_name FROM public.v_domains LIMIT 0")
                    cur.execute("SELECT extension_uuid, extension FROM public.v_extensions LIMIT 0")
                    cur.execute("SELECT has_column_privilege(current_user,'public.v_extensions','password','SELECT'), has_column_privilege(current_user,'public.v_gateways','password','SELECT')")
                    if any(cur.fetchone()):
                        raise ValueError("Excessive privileges")
        result = {"status":"connected","database":identity[1],"username":identity[0],"read_only":True,"tls":tls[1],"postgresql":identity[3]}
    except (psycopg.Error, ValueError, OSError):
        with engine.begin() as db:
            audit(db,"pbx_probe_failed",user["username"])
        raise HTTPException(422,"PBX verification failed; check credentials, certificate, network and permissions")
    with engine.begin() as db:
        audit(db,"pbx_probe_success",user["username"])
    return result
