"""Live read-only customer discovery, scoped to a registered server."""
import os, tempfile
from uuid import UUID
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from cryptography.fernet import InvalidToken
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from .db import engine
from .pbx import admin
from .pbx_registry import cipher, get_row

router=APIRouter(prefix="/api/customers",dependencies=[Depends(admin)])

@contextmanager
def connection(row):
    if not row["enabled"]:
        raise HTTPException(409,"Server is disabled")
    if row["host"] not in {x.strip() for x in os.getenv("RVM_PBX_ALLOWED_IPS","").split(",")}:
        raise HTTPException(403,"PBX endpoint is not approved")
    try:
        password=cipher().decrypt(row["password_cipher"].encode()).decode()
        with tempfile.NamedTemporaryFile(mode="w",suffix=".pem") as cert:
            cert.write(row["certificate"].strip()+"\n")
            cert.flush()
            with psycopg.connect(host=row["host"],port=5432,dbname="fusionpbx",
                user="rvm_reader",password=password,sslmode="verify-full",
                sslrootcert=cert.name,connect_timeout=5,
                options="-c default_transaction_read_only=on -c statement_timeout=5000",
                application_name="rex-customer-discovery",row_factory=dict_row) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT current_setting('transaction_read_only') AS ro, ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()")
                    check=cur.fetchone()
                    if not check or check["ro"]!="on" or not check["ssl"]:
                        raise HTTPException(503,"Unsafe PBX connection")
                yield conn
    except (psycopg.Error,InvalidToken,OSError,ValueError):
        raise HTTPException(503,"Customer discovery unavailable; check server connection and permissions")

BASE="""SELECT d.domain_uuid,d.domain_parent_uuid,d.domain_name,d.domain_description,d.domain_enabled,
(SELECT count(e.extension_uuid) FROM public.v_extensions e WHERE e.domain_uuid=d.domain_uuid) AS extension_count
FROM public.v_domains d"""

def discover(row,domain=None):
    with connection(row) as conn:
        with conn.cursor() as cur:
            if domain is None:
                cur.execute(BASE+" ORDER BY d.domain_name,d.domain_uuid LIMIT 5001")
            else:
                cur.execute(BASE+" WHERE d.domain_uuid=%s",(domain,))
            records=cur.fetchall()
    with engine.connect() as db:
        latest=get_row(db,row["id"])
    if not latest["enabled"] or latest["revision"]!=row["revision"]:
        raise HTTPException(409,"Server configuration changed; refresh")
    return [dict(record,server_id=row["id"],server_name=row["name"]) for record in records]

@router.get("/servers")
def servers():
    with engine.connect() as db:
        return [dict(r) for r in db.execute(text("SELECT id,name,enabled FROM rex_pbx_servers ORDER BY name,id")).mappings()]

@router.get("/servers/{sid}")
def customers(sid:int):
    with engine.connect() as db:
        row=get_row(db,sid)
    records=discover(row)
    return {"customers":records[:5000],"truncated":len(records)>5000}

@router.get("/servers/{sid}/{domain}")
def detail(sid:int,domain:UUID):
    with engine.connect() as db:
        row=get_row(db,sid)
    records=discover(row,domain)
    if not records:
        raise HTTPException(404,"Customer not found on this server")
    return records[0]
