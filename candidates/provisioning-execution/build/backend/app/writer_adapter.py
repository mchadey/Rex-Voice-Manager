"""Allowlisted, tenant-scoped FusionPBX writer adapter.

The read adapter remains unchanged. This module is only selected by the
explicit provisioning routes after a connector writer has been registered and
tested. There is no generic SQL or delete operation here.
"""
import os
import tempfile
from contextlib import contextmanager
from uuid import UUID, uuid4

import psycopg
from cryptography.fernet import InvalidToken
from fastapi import HTTPException
from psycopg import sql
from psycopg.rows import dict_row

from .pbx_registry import cipher


OBJECTS = {
    "extension": {
        "table": "v_extensions", "id": "extension_uuid",
        "required": ("extension",),
        "fields": {
            "extension", "number_alias", "directory_first_name", "directory_last_name",
            "description", "enabled", "effective_caller_id_name", "effective_caller_id_number",
            "outbound_caller_id_name", "outbound_caller_id_number", "user_context",
            "directory_visible", "password", "forward_all_enabled", "forward_all_destination",
            "forward_busy_enabled", "forward_busy_destination", "forward_no_answer_enabled",
            "forward_no_answer_destination", "forward_user_not_registered_enabled",
            "forward_user_not_registered_destination",
        },
    },
    "voicemail": {
        "table": "v_voicemails", "id": "voicemail_uuid",
        "required": ("voicemail_id",),
        "fields": {"voicemail_id", "voicemail_description", "voicemail_enabled", "greeting_id",
                    "voicemail_password", "voicemail_mail_to", "voicemail_file"},
    },
    "ring_group": {
        "table": "v_ring_groups", "id": "ring_group_uuid",
        "required": ("ring_group_name",),
        "fields": {"ring_group_name", "ring_group_extension", "ring_group_strategy",
                    "ring_group_enabled", "ring_group_description", "dialplan_uuid",
                    "ring_group_call_timeout", "ring_group_timeout_app", "ring_group_timeout_data",
                    "ring_group_forward_enabled", "ring_group_forward_destination",
                    "ring_group_caller_id_name", "ring_group_caller_id_number",
                    "ring_group_call_screen_enabled", "ring_group_call_forward_enabled",
                    "ring_group_follow_me_enabled"},
    },
    "ring_group_destination": {
        "table": "v_ring_group_destinations", "id": "ring_group_destination_uuid",
        "required": ("ring_group_uuid", "destination_number"),
        "fields": {"ring_group_uuid", "destination_number", "destination_delay",
                    "destination_timeout", "destination_enabled", "destination_prompt",
                    "destination_description"},
    },
    "ivr": {
        "table": "v_ivr_menus", "id": "ivr_menu_uuid",
        "required": ("ivr_menu_name",),
        "fields": {"ivr_menu_name", "ivr_menu_extension", "ivr_menu_parent_uuid",
                    "dialplan_uuid", "ivr_menu_language", "ivr_menu_dialect", "ivr_menu_voice",
                    "ivr_menu_greet_long", "ivr_menu_greet_short", "ivr_menu_invalid_sound",
                    "ivr_menu_exit_sound", "ivr_menu_timeout", "ivr_menu_exit_app",
                    "ivr_menu_exit_data", "ivr_menu_inter_digit_timeout", "ivr_menu_max_failures",
                    "ivr_menu_max_timeouts", "ivr_menu_digit_len", "ivr_menu_direct_dial",
                    "ivr_menu_ringback", "ivr_menu_cid_prefix", "ivr_menu_context",
                    "ivr_menu_enabled", "ivr_menu_description"},
    },
    "ivr_option": {
        "table": "v_ivr_menu_options", "id": "ivr_menu_option_uuid",
        "required": ("ivr_menu_uuid", "ivr_menu_option_digits"),
        "fields": {"ivr_menu_uuid", "ivr_menu_option_digits", "ivr_menu_option_action",
                    "ivr_menu_option_param", "ivr_menu_option_order", "ivr_menu_option_description",
                    "ivr_menu_option_enabled"},
    },
    "dialplan": {
        "table": "v_dialplans", "id": "dialplan_uuid",
        "required": ("dialplan_name",),
        "fields": {"dialplan_context", "dialplan_name", "dialplan_number",
                    "dialplan_destination", "dialplan_order", "dialplan_enabled",
                    "dialplan_description"},
    },
    "destination": {
        "table": "v_destinations", "id": "destination_uuid",
        "required": ("destination_number",),
        "fields": {"destination_number", "destination_enabled", "dialplan_uuid",
                    "destination_type", "description"},
    },
    "gateway": {
        "table": "v_gateways", "id": "gateway_uuid",
        "required": ("gateway",),
        "fields": {"gateway", "proxy", "register", "enabled", "description",
                    "register_transport", "profile", "expire_seconds", "retry_seconds",
                    "channels", "register_proxy", "outbound_proxy", "password"},
    },
}
SECRET_FIELDS = {"password", "voicemail_password"}


def _writer_password(row):
    if not row.get("connector_enabled") or not row.get("connector_password_cipher"):
        raise HTTPException(409, "PBX provisioning connector is not registered")
    try:
        return cipher().decrypt(row["connector_password_cipher"].encode()).decode()
    except (InvalidToken, AttributeError):
        raise HTTPException(503, "Stored PBX connector credentials cannot be decrypted")


@contextmanager
def connection(row):
    if not row["enabled"]:
        raise HTTPException(409, "Server is disabled")
    allowed={x.strip() for x in os.getenv("RVM_PBX_ALLOWED_IPS", "").split(",") if x.strip()}
    if row["host"] not in allowed:
        raise HTTPException(403, "PBX endpoint is not approved")
    certificate = row.get("certificate")
    if not certificate:
        raise HTTPException(409, "PBX connector certificate is not configured")
    password=_writer_password(row)
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".pem") as cert:
            cert.write(certificate.strip()+"\n")
            cert.flush()
            with psycopg.connect(host=row["host"], port=5432, dbname="fusionpbx",
                user=row.get("connector_username") or "rvm_connector", password=password,
                sslmode="verify-full", sslrootcert=cert.name, connect_timeout=5,
                options="-c default_transaction_read_only=off -c statement_timeout=30000 -c lock_timeout=5000",
                application_name="rex-voice-manager-provisioning", row_factory=dict_row) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT current_setting('transaction_read_only') AS ro, ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()")
                    check=cur.fetchone()
                    if not check or check["ro"] != "off" or not check["ssl"]:
                        raise HTTPException(503, "Unsafe PBX writer connection")
                yield conn
    except HTTPException:
        raise
    except psycopg.errors.UniqueViolation as error:
        raise HTTPException(409, "PBX object already exists") from error
    except psycopg.errors.InsufficientPrivilege as error:
        raise HTTPException(503, "PBX connector lacks the required provisioning grant") from error
    except (psycopg.Error, OSError, ValueError) as error:
        raise HTTPException(503, "PBX provisioning connector unavailable; check TLS and permissions") from error


def _tenant_domain(conn, row, domain: UUID):
    with conn.cursor() as cur:
        cur.execute("SELECT domain_name FROM public.v_domains WHERE domain_uuid=%s LIMIT 1", (domain,))
        found=cur.fetchone()
    if not found:
        raise HTTPException(404, "Customer domain not found on PBX")
    allowed={str(item).strip().lower() for item in (row.get("connector_tenants") or [])}
    if not allowed or str(found["domain_name"]).lower() not in allowed:
        raise HTTPException(403, "Connector is not authorized for this tenant")
    return str(found["domain_name"])


def _clean_payload(kind, payload, operation="create"):
    spec=OBJECTS.get(kind)
    if not spec:
        raise HTTPException(422, "Unsupported provisioning object")
    unknown=set(payload)-spec["fields"]-{spec["id"]}
    if unknown:
        raise HTTPException(422, "Unsupported fields: "+", ".join(sorted(unknown)))
    for required in spec["required"] if operation == "create" else ():
        if not payload.get(required):
            raise HTTPException(422, f"{required} is required")
    return {key:value for key,value in payload.items() if key in spec["fields"]}


def _write(row, domain: UUID, kind: str, operation: str, payload: dict):
    if operation not in {"create", "update"}:
        raise HTTPException(422, "Only create and update provisioning operations are supported")
    spec=OBJECTS.get(kind)
    if not spec:
        raise HTTPException(422, "Unsupported provisioning object")
    values=_clean_payload(kind, payload, operation)
    identifier=payload.get(spec["id"])
    if operation == "update":
        if not identifier:
            raise HTTPException(422, f"{spec['id']} is required for update")
        try:
            identifier=UUID(str(identifier))
        except ValueError as error:
            raise HTTPException(422, f"Invalid {spec['id']}") from error
    else:
        identifier=uuid4()
        values[spec["id"]]=identifier
    values["domain_uuid"]=domain
    columns=list(values)
    table=sql.Identifier("public", spec["table"])
    try:
        with connection(row) as conn, conn.cursor() as cur:
            domain_name = _tenant_domain(conn, row, domain)
            references = {
                "dialplan_uuid": ("v_dialplans", "dialplan_uuid"),
                "ring_group_uuid": ("v_ring_groups", "ring_group_uuid"),
                "ivr_menu_uuid": ("v_ivr_menus", "ivr_menu_uuid"),
                "ivr_menu_parent_uuid": ("v_ivr_menus", "ivr_menu_uuid"),
            }
            for field, (relation, primary_key) in references.items():
                if field == spec["id"] or field not in values or values[field] is None:
                    continue
                try:
                    reference = UUID(str(values[field]))
                except ValueError as error:
                    raise HTTPException(422, f"Invalid {field}") from error
                cur.execute(sql.SQL("SELECT 1 FROM {} WHERE domain_uuid=%s AND {}=%s").format(
                    sql.Identifier("public", relation), sql.Identifier(primary_key)),
                    (domain, reference))
                if not cur.fetchone():
                    raise HTTPException(422, f"{field} does not reference an object in this tenant")
            if kind == "extension":
                if "user_context" in values and values["user_context"] != domain_name:
                    raise HTTPException(422, "Extension context must match its tenant")
                if operation == "create":
                    values.setdefault("user_context", domain_name)
                    values.setdefault("enabled", True)
                    columns = list(values)
            if operation == "create":
                statement=sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    table, sql.SQL(", ").join(map(sql.Identifier, columns)),
                    sql.SQL(", ").join(sql.Placeholder() for _ in columns))
                cur.execute(statement, [values[column] for column in columns])
                changed=True
            else:
                updates={key:value for key,value in values.items() if key not in {"domain_uuid", spec["id"]}}
                if not updates:
                    raise HTTPException(422, "At least one field is required for update")
                statement=sql.SQL("UPDATE {} SET {} WHERE domain_uuid=%s AND {}=%s").format(
                    table, sql.SQL(", ").join(sql.SQL("{}=%s").format(sql.Identifier(key)) for key in updates),
                    sql.Identifier(spec["id"]))
                cur.execute(statement, [*updates.values(), domain, identifier])
                changed=cur.rowcount == 1
                if not changed:
                    raise HTTPException(404, "PBX object not found in this tenant")
    except HTTPException:
        raise
    except psycopg.errors.UniqueViolation as error:
        raise HTTPException(409, "PBX object already exists") from error
    except psycopg.errors.UndefinedTable as error:
        raise HTTPException(503, f"PBX schema does not expose {spec['table']}") from error
    except psycopg.errors.InsufficientPrivilege as error:
        raise HTTPException(503, "PBX connector lacks the required provisioning grant") from error
    except psycopg.Error as error:
        raise HTTPException(503, "PBX provisioning failed; transaction rolled back") from error
    return {"object":kind, "operation":operation, "id":str(identifier),
            "domain_uuid":str(domain), "changed":changed,
            "runtime_reload_required":True,
            "changed_fields":[key for key in values if key not in SECRET_FIELDS and key != "domain_uuid"]}


def provision(row, domain: UUID, kind: str, operation: str, payload: dict):
    return _write(row, domain, kind, operation, payload)


def create_domain(row, payload: dict):
    name=str(payload.get("domain_name", "")).strip().lower()
    if not name or name not in {str(item).strip().lower() for item in (row.get("connector_tenants") or [])}:
        raise HTTPException(403, "Domain must be listed in the connector tenant scope")
    description=payload.get("domain_description")
    if description is not None and not isinstance(description, str):
        raise HTTPException(422, "domain_description must be text")
    domain_id=uuid4()
    values={"domain_uuid":domain_id,"domain_name":name,"domain_enabled":bool(payload.get("domain_enabled", True))}
    if description is not None:
        values["domain_description"]=description
    try:
        with connection(row) as conn, conn.cursor() as cur:
            cur.execute(sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                sql.Identifier("public", "v_domains"),
                sql.SQL(", ").join(map(sql.Identifier, values)),
                sql.SQL(", ").join(sql.Placeholder() for _ in values)), list(values.values()))
    except psycopg.errors.UniqueViolation as error:
        raise HTTPException(409, "PBX domain already exists") from error
    except psycopg.Error as error:
        raise HTTPException(503, "PBX domain provisioning failed; transaction rolled back") from error
    return {"object":"domain", "operation":"create", "id":str(domain_id),
            "domain_name":name, "runtime_reload_required":True}


def probe(row):
    with connection(row) as conn, conn.cursor() as cur:
        cur.execute("""SELECT current_user,current_database(),current_setting('transaction_read_only'),
            (SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()) AS ssl""")
        identity=cur.fetchone()
        cur.execute("SELECT has_table_privilege(current_user,'public.v_extensions','INSERT') AS can_insert, has_table_privilege(current_user,'public.v_extensions','UPDATE') AS can_update")
        grants=cur.fetchone()
    if not identity or identity["transaction_read_only"] != "off" or not identity["ssl"] or not all(grants.values()):
        raise HTTPException(503, "PBX connector writer verification failed")
    return {"status":"connected", "username":identity["current_user"],
            "database":identity["current_database"], "read_only":False,
            "tls":True, "provisioning":True}
