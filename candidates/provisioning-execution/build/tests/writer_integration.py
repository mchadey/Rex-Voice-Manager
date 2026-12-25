"""Exercise real writer SQL in disposable, rolled-back synthetic PBX tables."""
from contextlib import contextmanager
from unittest.mock import patch
from uuid import UUID, uuid4

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from fastapi import HTTPException
from app import writer_adapter as writer
from app import db


def run():
    url = db.engine.url
    conn = psycopg.connect(host=url.host, port=url.port or 5432,
                           dbname=url.database, user=url.username,
                           password=url.password, row_factory=dict_row)
    tenant, other = uuid4(), uuid4()
    row = {"connector_tenants": ["synthetic.example"]}

    @contextmanager
    def connection(_row):
        with conn.transaction():
            yield conn

    def rejected(status, operation):
        try:
            operation()
        except HTTPException as error:
            assert error.status_code == status, error.detail
        else:
            raise AssertionError("Unsafe write was accepted")

    try:
        conn.execute("CREATE TABLE public.v_domains (domain_uuid uuid PRIMARY KEY, domain_name text UNIQUE, domain_enabled boolean, domain_description text)")
        conn.execute("INSERT INTO public.v_domains VALUES (%s,'synthetic.example',true,NULL),(%s,'other.example',true,NULL)", (tenant, other))
        for spec in writer.OBJECTS.values():
            columns = [sql.SQL("{} uuid PRIMARY KEY").format(sql.Identifier(spec["id"])),
                       sql.SQL("domain_uuid uuid NOT NULL")]
            columns += [sql.SQL("{} text").format(sql.Identifier(field))
                        for field in sorted(spec["fields"])]
            conn.execute(sql.SQL("CREATE TABLE public.{} ({})").format(
                sql.Identifier(spec["table"]), sql.SQL(",").join(columns)))
        with patch.object(writer, "connection", connection):
            created = {}
            for kind, spec in writer.OBJECTS.items():
                payload = {field: "synthetic" for field in spec["required"]}
                if kind == "ring_group_destination":
                    payload["ring_group_uuid"] = created["ring_group"]
                if kind == "ivr_option":
                    payload["ivr_menu_uuid"] = created["ivr"]
                result = writer.provision(row, tenant, kind, "create", payload)
                identifier = result["id"]
                created[kind] = identifier
                assert result["changed"] and result["runtime_reload_required"]
                field = next(field for field in spec["required"] if not field.endswith("_uuid"))
                update = {spec["id"]: identifier, field: "updated"}
                writer.provision(row, tenant, kind, "update", update)
                found = conn.execute(sql.SQL("SELECT {} FROM public.{} WHERE {}=%s").format(
                    sql.Identifier(field), sql.Identifier(spec["table"]),
                    sql.Identifier(spec["id"])), (UUID(identifier),)).fetchone()
                assert found[field] == "updated", kind
                rejected(403, lambda: writer.provision(row, other, kind, "update", update))
                both = {"connector_tenants": ["synthetic.example", "other.example"]}
                rejected(404, lambda: writer.provision(both, other, kind, "update", update))
            rejected(422, lambda: writer.provision(row, tenant, "extension", "create",
                                                   {"extension": "9000", "user_context": "other.example"}))
            rejected(422, lambda: writer.provision(row, tenant, "ivr_option", "create",
                                                   {"ivr_menu_uuid": str(uuid4()), "ivr_menu_option_digits": "1"}))
            rejected(422, lambda: writer.provision(row, tenant, "extension", "update",
                                                   {"extension_uuid": created["extension"]}))
        print("PASS nine provisioning object create/update SQL paths, tenant isolation and reference rejection")
    finally:
        conn.rollback()
        conn.close()
