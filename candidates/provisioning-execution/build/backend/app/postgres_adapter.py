"""Internal PostgreSQL adapter. No generic SQL endpoint is exposed."""
import os, tempfile
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from cryptography.fernet import InvalidToken
from fastapi import HTTPException
from .pbx_registry import cipher
from .routing import resolve


def connection_credentials(row):
    """Use the enrolled writer account for reads, preserving legacy fallback."""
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

@contextmanager
def connection(row):
    if not row["enabled"]:
        raise HTTPException(409,"Server is disabled")
    if row["host"] not in {x.strip() for x in os.getenv("RVM_PBX_ALLOWED_IPS","").split(",")}:
        raise HTTPException(403,"PBX endpoint is not approved")
    try:
        username, password = connection_credentials(row)
        with tempfile.NamedTemporaryFile(mode="w",suffix=".pem") as cert:
            cert.write(row["certificate"].strip()+"\n")
            cert.flush()
            with psycopg.connect(host=row["host"],port=5432,dbname="fusionpbx",
                user=username,password=password,sslmode="verify-full",
                sslrootcert=cert.name,connect_timeout=5,
                options="-c default_transaction_read_only=on -c statement_timeout=5000 -c idle_in_transaction_session_timeout=30000",
                application_name="rex-pbx-discovery",row_factory=dict_row) as conn:
                conn.isolation_level=psycopg.IsolationLevel.REPEATABLE_READ
                with conn.cursor() as cur:
                    cur.execute("SELECT current_setting('transaction_read_only') AS ro, ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()")
                    check=cur.fetchone()
                    if not check or check["ro"]!="on" or not check["ssl"]:
                        raise HTTPException(503,"Unsafe PBX connection")
                yield conn
    except psycopg.errors.InsufficientPrivilege:
        raise HTTPException(503, "PBX connector lacks the required SELECT permission")
    except (psycopg.Error,InvalidToken,OSError,ValueError):
        raise HTTPException(503,"PBX discovery unavailable; check server connection and permissions")


CUSTOMERS_BASE="""SELECT d.domain_uuid,d.domain_parent_uuid,d.domain_name,d.domain_description,d.domain_enabled,
(SELECT count(e.extension_uuid) FROM public.v_extensions e WHERE e.domain_uuid=d.domain_uuid) AS extension_count
FROM public.v_domains d"""

def customers(row,domain=None):
    with connection(row) as conn:
        with conn.cursor() as cur:
            if domain is None:
                cur.execute(CUSTOMERS_BASE+" ORDER BY d.domain_name,d.domain_uuid LIMIT 5001")
            else:
                cur.execute(CUSTOMERS_BASE+" WHERE d.domain_uuid=%s",(domain,))
            records=cur.fetchall()
    return [dict(record,server_id=row["id"],server_name=row["name"]) for record in records]

EXTENSIONS_BASE="""SELECT e.extension_uuid,e.domain_uuid,e.extension,e.number_alias,
e.directory_first_name,e.directory_last_name,e.description,e.enabled,
e.effective_caller_id_name,e.effective_caller_id_number,
e.outbound_caller_id_name,e.outbound_caller_id_number,
d.domain_name,d.domain_description
FROM public.v_extensions e JOIN public.v_domains d ON d.domain_uuid=e.domain_uuid"""

def extensions(row,domain=None,extension=None):
    conditions=[]
    params=[]
    if domain is not None:
        conditions.append("e.domain_uuid=%s")
        params.append(domain)
    if extension is not None:
        conditions.append("e.extension_uuid=%s")
        params.append(extension)
    sql=EXTENSIONS_BASE+(" WHERE "+" AND ".join(conditions) if conditions else "")
    with connection(row) as conn:
        with conn.cursor() as cur:
            cur.execute(sql+" ORDER BY d.domain_name,e.extension,e.extension_uuid LIMIT 10001",params)
            records=cur.fetchall()
    return [dict(record,server_id=row["id"],server_name=row["name"]) for record in records]

def extension_forwarding(row,domain,extension):
    """Read bounded forwarding and Follow Me settings for one tenant extension."""
    with connection(row) as conn, conn.cursor() as cur:
        cur.execute("""SELECT extension_uuid,domain_uuid,extension,enabled,
            forward_all_enabled,forward_all_destination,
            forward_busy_enabled,forward_busy_destination,
            forward_no_answer_enabled,forward_no_answer_destination,
            forward_user_not_registered_enabled,forward_user_not_registered_destination,
            follow_me_uuid,follow_me_enabled
            FROM public.v_extensions WHERE domain_uuid=%s AND extension_uuid=%s LIMIT 2""",
            (domain,extension))
        matches=cur.fetchall()
        if not matches:
            raise HTTPException(404,"Extension not found in this customer")
        if len(matches)>1:
            raise HTTPException(409,"Extension reference is ambiguous")
        rowdata=matches[0]
        follow_id=rowdata["follow_me_uuid"]
        follow=None
        if follow_id:
            cur.execute("""SELECT follow_me_uuid,follow_me_enabled,follow_me_ignore_busy
                FROM public.v_follow_me WHERE domain_uuid=%s AND follow_me_uuid=%s LIMIT 2""",
                (domain,follow_id))
            profiles=cur.fetchall()
            if len(profiles)>1:
                raise HTTPException(409,"Follow Me profile is ambiguous")
            profile=profiles[0] if profiles else None
            cur.execute("""SELECT follow_me_destination_uuid,follow_me_destination,
                follow_me_delay,follow_me_timeout,follow_me_order
                FROM public.v_follow_me_destinations
                WHERE domain_uuid=%s AND follow_me_uuid=%s
                ORDER BY follow_me_order NULLS LAST,follow_me_destination_uuid LIMIT 101""",
                (domain,follow_id))
            destinations=cur.fetchall()
            follow={"enabled":rowdata["follow_me_enabled"],
                "profile_enabled":profile["follow_me_enabled"] if profile else None,
                "ignore_busy":profile["follow_me_ignore_busy"] if profile else None,
                "incomplete":profile is None,"truncated":len(destinations)>100,
                "destinations":[dict(d) for d in destinations[:100]]}
    forwarding={"all":{"enabled":rowdata["forward_all_enabled"],"destination":rowdata["forward_all_destination"]},
        "busy":{"enabled":rowdata["forward_busy_enabled"],"destination":rowdata["forward_busy_destination"]},
        "no_answer":{"enabled":rowdata["forward_no_answer_enabled"],"destination":rowdata["forward_no_answer_destination"]},
        "not_registered":{"enabled":rowdata["forward_user_not_registered_enabled"],"destination":rowdata["forward_user_not_registered_destination"]}}
    return {"extension_uuid":str(rowdata["extension_uuid"]),"domain_uuid":str(rowdata["domain_uuid"]),
        "extension":rowdata["extension"],"enabled":rowdata["enabled"],
        "forwarding":forwarding,"follow_me":follow}

def voicemails(row,domain):
    """Read mailbox configuration metadata only; never fetch credentials or messages."""
    with connection(row) as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM public.v_domains WHERE domain_uuid=%s LIMIT 1",(domain,))
        if not cur.fetchone():
            raise HTTPException(404,"Customer not found")
        cur.execute("""SELECT voicemail_uuid,domain_uuid,voicemail_id,
            voicemail_description,voicemail_enabled,greeting_id
            FROM public.v_voicemails WHERE domain_uuid=%s
            ORDER BY voicemail_id,voicemail_uuid LIMIT 1001""",(domain,))
        rows=cur.fetchall()
    if len(rows)>1000:
        raise HTTPException(409,"Mailbox inventory exceeds discovery limit")
    return {"voicemails":[dict(r) for r in rows],"truncated":False}

RING_GROUPS_BASE="""SELECT r.domain_uuid,r.ring_group_uuid,r.ring_group_name,r.ring_group_extension,
r.ring_group_strategy,r.ring_group_enabled,r.ring_group_description,r.dialplan_uuid,
r.ring_group_call_timeout,r.ring_group_timeout_app,r.ring_group_timeout_data,
r.ring_group_forward_enabled,r.ring_group_forward_destination,
r.ring_group_caller_id_name,r.ring_group_caller_id_number,
r.ring_group_call_screen_enabled,r.ring_group_call_forward_enabled,r.ring_group_follow_me_enabled,
(SELECT count(m.ring_group_destination_uuid) FROM public.v_ring_group_destinations m
WHERE m.domain_uuid=r.domain_uuid AND m.ring_group_uuid=r.ring_group_uuid) AS member_count
FROM public.v_ring_groups r WHERE r.domain_uuid=%s"""

def ring_groups(row,domain,group=None):
    with connection(row) as conn:
        with conn.cursor() as cur:
            cur.execute(RING_GROUPS_BASE+(" AND r.ring_group_uuid=%s" if group else "")+
                " ORDER BY r.ring_group_name,r.ring_group_uuid LIMIT 5001",
                (domain,group) if group else (domain,))
            records=cur.fetchall()
            if group:
                if not records:
                    raise HTTPException(404,"Ring group not found in this customer")
                cur.execute("""SELECT m.ring_group_destination_uuid,m.destination_number,
                    m.destination_delay,m.destination_timeout,m.destination_enabled,
                    m.destination_prompt,m.destination_description,
                    (SELECT CASE WHEN count(e.extension_uuid)=1 THEN min(e.extension_uuid::text) END
                     FROM public.v_extensions e WHERE e.domain_uuid=m.domain_uuid
                     AND e.extension=m.destination_number) AS matched_extension_uuid
                    FROM public.v_ring_group_destinations m
                    WHERE m.domain_uuid=%s AND m.ring_group_uuid=%s
                    ORDER BY m.destination_delay NULLS LAST,m.destination_number,m.ring_group_destination_uuid
                    LIMIT 5001""",(domain,group))
                members=cur.fetchall()
                records[0]["members"]=members[:5000]
                records[0]["members_truncated"]=len(members)>5000
    return records

def ivrs(row,domain):
    with connection(row) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT domain_name FROM public.v_domains WHERE domain_uuid=%s",(domain,))
            d=cur.fetchone()
            if not d: raise HTTPException(404,"Customer not found")
            cur.execute("""SELECT ivr_menu_uuid,ivr_menu_name,ivr_menu_extension,ivr_menu_parent_uuid,
            dialplan_uuid,ivr_menu_language,ivr_menu_dialect,ivr_menu_voice,ivr_menu_greet_long,
            ivr_menu_greet_short,ivr_menu_invalid_sound,ivr_menu_exit_sound,ivr_menu_timeout,
            ivr_menu_exit_app,ivr_menu_exit_data,ivr_menu_inter_digit_timeout,ivr_menu_max_failures,
            ivr_menu_max_timeouts,ivr_menu_digit_len,ivr_menu_direct_dial,ivr_menu_ringback,
            ivr_menu_cid_prefix,ivr_menu_context,ivr_menu_enabled,ivr_menu_description
            FROM public.v_ivr_menus WHERE domain_uuid=%s ORDER BY ivr_menu_name,ivr_menu_uuid LIMIT 1001""",(domain,))
            menus=cur.fetchall()
            if len(menus)>1000: raise HTTPException(409,"IVR inventory exceeds discovery limit")
            nodes=[dict(kind="ivr",id=str(m["ivr_menu_uuid"]),name=m["ivr_menu_name"],number=m["ivr_menu_extension"],enabled=m["ivr_menu_enabled"]) for m in menus]
            for kind,sql in [
                ("extension","SELECT extension_uuid AS id,extension AS number,description AS name,enabled FROM public.v_extensions WHERE domain_uuid=%s LIMIT 10001"),
                ("ring_group","SELECT ring_group_uuid AS id,ring_group_extension AS number,ring_group_name AS name,ring_group_enabled AS enabled FROM public.v_ring_groups WHERE domain_uuid=%s LIMIT 10001"),
                ("voicemail","SELECT voicemail_uuid AS id,voicemail_id AS number,voicemail_description AS name,voicemail_enabled AS enabled FROM public.v_voicemails WHERE domain_uuid=%s LIMIT 10001")]:
                cur.execute(sql,(domain,))
                records=cur.fetchall()
                if len(records)>10000: raise HTTPException(409,"Destination inventory exceeds discovery limit")
                nodes.extend(dict(n,kind=kind,id=str(n["id"])) for n in records)
            cur.execute("""SELECT o.ivr_menu_option_uuid,o.ivr_menu_uuid,o.ivr_menu_option_digits,
            o.ivr_menu_option_action,o.ivr_menu_option_param,o.ivr_menu_option_order,
            o.ivr_menu_option_description,o.ivr_menu_option_enabled
            FROM public.v_ivr_menu_options o JOIN public.v_ivr_menus m
            ON m.domain_uuid=o.domain_uuid AND m.ivr_menu_uuid=o.ivr_menu_uuid
            WHERE o.domain_uuid=%s ORDER BY o.ivr_menu_option_order NULLS LAST,o.ivr_menu_option_uuid LIMIT 12001""",(domain,))
            options=cur.fetchall()
            if len(options)>12000: raise HTTPException(409,"IVR option inventory exceeds discovery limit")
    by_id={str(m["ivr_menu_uuid"]):m for m in menus}
    for m in menus:
        m["options"]=[]
        m["exit_route"]=resolve(m["ivr_menu_exit_app"],m.pop("ivr_menu_exit_data"),d["domain_name"],nodes)
    for o in options:
        o["route"]=resolve(o["ivr_menu_option_action"],o.pop("ivr_menu_option_param"),d["domain_name"],nodes)
        by_id[str(o["ivr_menu_uuid"])]["options"].append(o)
    # Reachability detects configured cycles, not runtime call behavior.
    graph={k:[o["route"]["target"] for o in m["options"] if o["ivr_menu_option_enabled"] is not False and o["route"]["kind"]=="ivr"] for k,m in by_id.items()}
    for k,m in by_id.items():
        seen=set()
        stack=list(graph[k])
        while stack:
            target=stack.pop()
            if target in seen: continue
            seen.add(target)
            stack.extend(graph.get(target,[]))
        m["return_path"]=k in seen
    return {"menus":menus}

def gateways(row,domain=None):
    from .gateway_safety import safe_proxy
    with connection(row) as conn:
        with conn.cursor() as cur:
            if domain is not None:
                cur.execute("SELECT domain_uuid FROM public.v_domains WHERE domain_uuid=%s",(domain,))
                if not cur.fetchone():
                    raise HTTPException(404,"Customer not found")
            cur.execute("""SELECT g.gateway_uuid,g.domain_uuid,g.gateway,g.proxy,g.register,
                g.enabled,g.description,g.register_transport,g.profile,g.expire_seconds,
                g.retry_seconds,g.channels,g.register_proxy,g.outbound_proxy,d.domain_name
                FROM public.v_gateways g LEFT JOIN public.v_domains d ON d.domain_uuid=g.domain_uuid"""
                +(" WHERE g.domain_uuid=%s" if domain is not None else "")
                +" ORDER BY g.gateway,g.gateway_uuid LIMIT 5001",(domain,) if domain is not None else ())
            records=cur.fetchall()
    for g in records:
        for field in ("proxy","register_proxy","outbound_proxy"):
            g[field]=safe_proxy(g[field])
        g["server_id"]=row["id"]
        g["server_name"]=row["name"]
    return {"gateways":records[:5000],"truncated":len(records)>5000}


def security_logs(row, hours):
    with connection(row) as conn:
        if hours == 0:
            return conn.execute("""
            SELECT log_date, left(ip_address::text, 64) AS source,
                   left(log_status, 32) AS status, left(filter, 32) AS rule
            FROM public.v_event_guard_logs
            WHERE log_date <= now()
            ORDER BY log_date DESC, event_guard_log_uuid DESC
        """).fetchall()
        return conn.execute("""
            SELECT log_date, left(ip_address::text, 64) AS source,
                   left(log_status, 32) AS status, left(filter, 32) AS rule
            FROM public.v_event_guard_logs
            WHERE log_date BETWEEN now() - %s * interval '1 hour' AND now()
            ORDER BY log_date DESC, event_guard_log_uuid DESC LIMIT 2001
        """, (hours,)).fetchall()


def inbound_destinations(row, domain=None):
    limit = 5000
    scope = " AND dest.domain_uuid = %s" if domain is not None else ""
    params = (domain, limit + 1) if domain is not None else (limit + 1,)
    with connection(row) as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT dest.destination_uuid, dest.domain_uuid, dest.dialplan_uuid, dom.domain_name,
                   dest.destination_number AS number, dest.destination_enabled AS enabled,
                   CASE WHEN dest.destination_number IS NULL OR btrim(dest.destination_number) = ''
                        THEN false ELSE count(*) OVER (
                            PARTITION BY dest.domain_uuid, dest.destination_number
                        ) > 1 END AS duplicate,
                   CASE WHEN plan.dialplan_uuid IS NULL THEN 'unknown'
                        WHEN plan.domain_uuid IS DISTINCT FROM dest.domain_uuid THEN 'cross_domain'
                        ELSE 'linked' END AS dialplan_status
            FROM public.v_destinations AS dest
            LEFT JOIN public.v_domains AS dom ON dom.domain_uuid = dest.domain_uuid
            LEFT JOIN public.v_dialplans AS plan ON plan.dialplan_uuid = dest.dialplan_uuid
            WHERE dest.destination_type = 'inbound'""" + scope + """
            ORDER BY dest.destination_number, dest.destination_uuid LIMIT %s
        """, params)
        records = cur.fetchall()
    return {
        "destinations": [dict(record, server_id=row["id"], server_name=row["name"])
                         for record in records[:limit]],
        "truncated": len(records) > limit,
    }


def dialplans(row, domain):
    """Return typed dialplans and explicit schedule evidence for one tenant."""
    with connection(row) as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT domain_uuid, dialplan_uuid, dialplan_context,
                   dialplan_name, dialplan_number, dialplan_destination,
                   dialplan_order, dialplan_enabled, dialplan_description
            FROM public.v_dialplans
            WHERE domain_uuid=%s
            ORDER BY dialplan_order NULLS LAST, dialplan_name, dialplan_uuid
            LIMIT 5001
        """, (domain,))
        records = cur.fetchall()
        if len(records) > 5000:
            raise HTTPException(409, "Dialplan inventory exceeds discovery limit")
        cur.execute("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema='public'
              AND table_name IN ('v_time_conditions','v_time_condition',
                                 'v_schedules','v_schedule')
            ORDER BY table_name
        """)
        schedule_relations = [r["table_name"] for r in cur.fetchall()]
    return {
        "dialplans": [dict(record, server_id=row["id"], server_name=row["name"])
                      for record in records],
        "truncated": False,
        "schedule_evidence": {
            "available": bool(schedule_relations),
            "relations": schedule_relations,
            "reason": None if schedule_relations else
                "No native time-condition or schedule relation is exposed by this PBX reader grant.",
        },
    }


DEVICE_RELATION = "v_devices"
DEVICE_FIELDS = (
    "device_uuid", "domain_uuid", "device_address", "device_user",
    "device_enabled", "device_description", "device_label", "device_type",
    "device_mac_address", "device_vendor", "device_model", "device_profile",
    "extension_uuid",
)


def _safe_relation_columns(conn, relation, allowed):
    rows = conn.execute("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema='public' AND table_name=%s
        ORDER BY ordinal_position
    """, (relation,)).fetchall()
    present = {row["column_name"] for row in rows}
    return [field for field in allowed if field in present]


def devices(row, domain):
    """Return non-secret device metadata when FusionPBX exposes v_devices."""
    with connection(row) as conn:
        fields = _safe_relation_columns(conn, DEVICE_RELATION, DEVICE_FIELDS)
        if "device_uuid" not in fields or "domain_uuid" not in fields:
            return {
                "available": False, "relation": None, "devices": [],
                "reason": "No safe native device inventory is exposed by this PBX reader grant.",
            }
        projection = ", ".join(f'"{field}"' for field in fields)
        records = conn.execute(
            f'SELECT {projection} FROM public."{DEVICE_RELATION}" '
            'WHERE "domain_uuid"=%s ORDER BY "device_address" NULLS LAST, "device_uuid" LIMIT 1001',
            (domain,),
        ).fetchall()
    if len(records) > 1000:
        raise HTTPException(409, "Device inventory exceeds discovery limit")
    normalized = []
    for record in records:
        item = {field: record.get(field) for field in fields}
        item.update(server_id=row["id"], server_name=row["name"])
        normalized.append(item)
    return {
        "available": True, "relation": DEVICE_RELATION, "devices": normalized,
        "fields": fields, "truncated": False,
        "redacted": ["device_password", "password", "sip_password"],
    }


EMERGENCY_RELATIONS = (
    "v_emergency_routes", "v_emergency_route", "v_e911_routes", "v_e911_route",
)


def emergency_routes(row, domain):
    """Report safe native emergency-route evidence without guessing a schema."""
    with connection(row) as conn:
        rows = conn.execute("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema='public' AND table_name = ANY(%s)
            ORDER BY table_name
        """, (list(EMERGENCY_RELATIONS),)).fetchall()
    relations = [record["table_name"] for record in rows]
    return {
        "available": bool(relations), "relations": relations, "routes": [],
        "reason": None if relations else
            "No native emergency-route or E911 relation is exposed by this PBX reader grant.",
    }


SCHEDULE_RELATIONS = (
    "v_time_conditions", "v_time_condition", "v_schedules", "v_schedule",
)
HOLIDAY_RELATIONS = (
    "v_holidays", "v_holiday", "v_time_condition_holidays", "v_time_condition_holiday",
)
SCHEDULE_FIELDS = (
    "time_condition_uuid", "schedule_uuid", "domain_uuid", "time_condition_name",
    "schedule_name", "time_condition_extension", "time_condition_enabled",
    "schedule_enabled", "time_condition_description", "schedule_description",
    "dialplan_uuid", "time_condition_order", "schedule_order", "time_condition_type",
    "time_condition_match", "time_condition_action", "time_condition_action_sub",
    "time_condition_alternate", "time_condition_alternate_sub", "schedule_start",
    "schedule_end", "schedule_day", "schedule_days", "schedule_timezone",
)


def schedules(row, domain):
    """Return typed native schedule rows only when a known view exposes them."""
    with connection(row) as conn:
        relations = []
        records = []
        for relation in SCHEDULE_RELATIONS:
            fields = _safe_relation_columns(conn, relation, SCHEDULE_FIELDS)
            if "domain_uuid" not in fields:
                continue
            projection = ", ".join(f'"{field}"' for field in fields)
            rows = conn.execute(
                f'SELECT {projection} FROM public."{relation}" '
                'WHERE "domain_uuid"=%s LIMIT 1001', (domain,)
            ).fetchall()
            if len(rows) > 1000:
                raise HTTPException(409, "Schedule inventory exceeds discovery limit")
            relations.append(relation)
            records.extend({"relation": relation, **dict(record)} for record in rows)
        holiday_relations = []
        holiday_records = []
        for relation in HOLIDAY_RELATIONS:
            fields = _safe_relation_columns(conn, relation, (
                "holiday_uuid", "holiday_name", "holiday_date", "holiday_enabled",
                "domain_uuid", "time_condition_uuid", "schedule_uuid", "description",
            ))
            if "domain_uuid" not in fields:
                continue
            projection = ", ".join(f'"{field}"' for field in fields)
            rows = conn.execute(
                f'SELECT {projection} FROM public."{relation}" '
                'WHERE "domain_uuid"=%s LIMIT 1001', (domain,)
            ).fetchall()
            if len(rows) > 1000:
                raise HTTPException(409, "Holiday inventory exceeds discovery limit")
            holiday_relations.append(relation)
            holiday_records.extend({"relation": relation, **dict(record)} for record in rows)
    return {
        "available": bool(relations), "relations": relations, "schedules": records,
        "holiday_evidence": {"available": bool(holiday_relations), "relations": holiday_relations,
                             "holidays": holiday_records,
                             "reason": None if holiday_relations else
                             "No native holiday relation is exposed by this PBX reader grant."},
        "truncated": False,
        "reason": None if relations else
            "No native time-condition or schedule relation is exposed by this PBX reader grant.",
    }
