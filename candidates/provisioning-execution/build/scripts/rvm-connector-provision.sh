#!/usr/bin/env bash
set -euo pipefail

# PBX-side receiver for an RVM enrollment bundle.
# It creates the narrowly scoped database identity and local connector
# configuration. It does not grant superuser/role-creation privileges, change
# PostgreSQL network policy, or reload FreeSWITCH.

umask 077
readonly DB_NAME="fusionpbx"
readonly DB_ROLE="rvm_connector"
readonly CONFIG_DIR="/etc/rvm-connector"
readonly CONFIG_FILE="/etc/rvm-connector/connector.env"

die() {
    printf 'error: %s\n' "$*" >&2
    exit 1
}

usage() {
    cat <<'EOF'
Usage:
  rvm-connector-provision.sh --manifest PATH [--dry-run]

Run as root on the FusionPBX host after extracting an RVM connector bundle.
The command creates the scoped rvm_connector PostgreSQL role and writes the
root-only connector environment file. If credentials.env is present beside the
manifest, its generated secret is used so the bundle can register the same
credential with RVM. It never creates a superuser, grants DELETE/TRUNCATE, or
changes PostgreSQL network policy.
EOF
}

manifest=""
dry_run=0
while (($#)); do
    case "$1" in
        --manifest) [[ $# -ge 2 ]] || die "--manifest requires a path"; manifest="$2"; shift 2 ;;
        --dry-run) dry_run=1; shift ;;
        --help|-h) usage; exit 0 ;;
        *) die "unknown option: $1" ;;
    esac
done

[[ -n "$manifest" ]] || die "--manifest is required"
[[ -f "$manifest" ]] || die "manifest not found: $manifest"
command -v python3 >/dev/null 2>&1 || die "python3 is required"
if ((dry_run == 0)); then
    [[ "$(id -u)" -eq 0 ]] || die "run as root on the PBX host"
    command -v runuser >/dev/null 2>&1 || die "runuser is required"
    command -v psql >/dev/null 2>&1 || die "psql is required"
fi

manifest_values="$(python3 - "$manifest" <<'PY'
import json
import re
import shlex
import sys

with open(sys.argv[1], encoding="utf-8") as fh:
    data = json.load(fh)

if data.get("receiver") != "rvm-connector":
    raise SystemExit("invalid connector receiver")
if data.get("bundle_version") != "1":
    raise SystemExit("unsupported connector bundle version")
if data.get("deployment_mode") not in {"self-hosted", "saas"}:
    raise SystemExit("invalid deployment mode")

host = str(data.get("pbx_address", ""))
if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", host):
    raise SystemExit("invalid PBX address in manifest")
manager = str(data.get("manager_url", ""))
if not re.fullmatch(r"https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~:/?#\[\]@!$&()*+,;=%-]*)?", manager):
    raise SystemExit("invalid manager URL in manifest")
domains = data.get("tenant_domains", [])
if not isinstance(domains, list) or any(not isinstance(x, str) for x in domains):
    raise SystemExit("invalid tenant domain list in manifest")
if any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,63}", x) for x in domains):
    raise SystemExit("invalid tenant domain in manifest")
if not domains:
    raise SystemExit("at least one tenant domain is required for provisioning")
tenant = data.get("saas_tenant_id") or ""
if tenant and not re.fullmatch(r"[A-Za-z0-9._-]+", tenant):
    raise SystemExit("invalid SaaS tenant ID in manifest")

print("RVM_PBX_ADDRESS=" + shlex.quote(host))
print("RVM_MANAGER_URL=" + shlex.quote(manager))
print("RVM_CONNECTOR_MODE=" + shlex.quote(str(data["deployment_mode"])))
print("RVM_TENANT_DOMAINS=" + shlex.quote(",".join(domains)))
print("RVM_SAAS_TENANT_ID=" + shlex.quote(tenant))
PY
)" || die "manifest validation failed"
eval "$manifest_values"
export RVM_PBX_ADDRESS RVM_MANAGER_URL RVM_CONNECTOR_MODE RVM_TENANT_DOMAINS RVM_SAAS_TENANT_ID

connector_user="$DB_ROLE"
connector_password=""
credentials_file="$(dirname -- "$manifest")/credentials.env"
if [[ -f "$credentials_file" ]]; then
    mode="$(stat -c '%a' "$credentials_file" 2>/dev/null || true)"
    [[ "$mode" == "600" || "$mode" == "400" ]] || die "credentials.env must be mode 600 or 400"
    credential_values="$(python3 - "$credentials_file" <<'PY'
import re
import shlex
import sys

values = {}
with open(sys.argv[1], encoding="utf-8") as fh:
    for raw in fh:
        line = raw.rstrip("\n")
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator or key not in {"RVM_CONNECTOR_DB_USER", "RVM_CONNECTOR_DB_PASSWORD"} or key in values:
            raise SystemExit("invalid credentials.env")
        values[key] = value
if values.get("RVM_CONNECTOR_DB_USER") != "rvm_connector":
    raise SystemExit("credentials.env must use rvm_connector")
password = values.get("RVM_CONNECTOR_DB_PASSWORD", "")
if not re.fullmatch(r"[a-f0-9]{64}", password):
    raise SystemExit("credentials.env contains an invalid connector secret")
print("connector_user=" + shlex.quote(values["RVM_CONNECTOR_DB_USER"]))
print("connector_password=" + shlex.quote(password))
PY
)" || die "credentials.env validation failed"
    eval "$credential_values"
fi

if ((dry_run == 1)); then
    printf 'dry-run: would create role %s in database %s\n' "$DB_ROLE" "$DB_NAME"
    printf 'dry-run: would grant connector object access; tenant allowlist remains enforced by the connector\n'
    printf 'dry-run: would write %s\n' "$CONFIG_FILE"
    if python3 -c 'import json,sys; sys.exit(0 if "native_activation" in json.load(open(sys.argv[1])) else 1)' "$manifest"; then
        python3 "$(dirname -- "$manifest")/native-install.py" --manifest "$manifest" --source "$(dirname -- "$manifest")/native" --check
    fi
    exit 0
fi

runuser -u postgres -- psql -XAt -d "$DB_NAME" -c 'SELECT 1' >/dev/null \
    || die "cannot connect to local PostgreSQL database $DB_NAME as postgres"

if python3 -c 'import json,sys; sys.exit(0 if "native_activation" in json.load(open(sys.argv[1])) else 1)' "$manifest"; then
    python3 "$(dirname -- "$manifest")/native-install.py" --manifest "$manifest" --source "$(dirname -- "$manifest")/native"
fi

if [[ -z "$connector_password" ]]; then
    connector_password="$(openssl rand -hex 32 2>/dev/null || od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"
    [[ "$connector_password" =~ ^[a-f0-9]{64}$ ]] || die "failed to generate connector password"
fi

runuser -u postgres -- psql -X -v ON_ERROR_STOP=1 -d "$DB_NAME" \
    -v connector_user="$connector_user" \
    -v connector_password="$connector_password" \
    <<'SQL'
SELECT CASE WHEN EXISTS (SELECT 1 FROM pg_roles WHERE rolname=:'connector_user')
    THEN format('ALTER ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT PASSWORD %L', :'connector_user', :'connector_password')
    ELSE format('CREATE ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT PASSWORD %L', :'connector_user', :'connector_password')
END \gexec
ALTER ROLE rvm_connector SET statement_timeout='30000';
ALTER ROLE rvm_connector SET lock_timeout='5000';
GRANT CONNECT ON DATABASE fusionpbx TO rvm_connector;
GRANT USAGE ON SCHEMA public TO rvm_connector;
REVOKE CREATE ON SCHEMA public FROM rvm_connector;

DO $grant$
DECLARE
    relation_name text;
    selected_columns text;
BEGIN
    FOREACH relation_name IN ARRAY ARRAY['v_domains','v_domain_settings','v_extensions','v_follow_me','v_follow_me_destinations','v_voicemails','v_voicemail_options','v_ring_groups','v_ring_group_destinations','v_ivr_menus','v_ivr_menu_options','v_dialplans','v_dialplan_details','v_destinations','v_gateways','v_devices','v_xml_cdr','v_event_guard_logs','v_time_conditions','v_time_condition','v_time_condition_times','v_time_condition_ranges','v_schedules','v_schedule','v_holidays','v_holiday','v_time_condition_holidays','v_time_condition_holiday','v_emergency_routes','v_emergency_route','v_e911_routes','v_e911_route'] LOOP
        IF to_regclass(format('public.%I', relation_name)) IS NOT NULL THEN
            EXECUTE format('REVOKE ALL ON TABLE public.%I FROM rvm_connector', relation_name);
            SELECT string_agg(format('%I', column_name), ',') INTO selected_columns
              FROM information_schema.columns
             WHERE table_schema='public' AND table_name=relation_name
               AND column_name !~* '(password|secret|token|private|credential)';
            IF selected_columns IS NOT NULL THEN
                EXECUTE format('GRANT SELECT (%s) ON TABLE public.%I TO rvm_connector', selected_columns, relation_name);
            END IF;
        END IF;
    END LOOP;
    FOREACH relation_name IN ARRAY ARRAY['v_extensions','v_voicemails','v_ring_groups','v_ring_group_destinations','v_ivr_menus','v_ivr_menu_options','v_dialplans','v_destinations','v_gateways'] LOOP
        IF to_regclass(format('public.%I', relation_name)) IS NOT NULL THEN
            EXECUTE format('GRANT INSERT, UPDATE ON TABLE public.%I TO rvm_connector', relation_name);
        END IF;
    END LOOP;
    IF to_regclass('public.v_domains') IS NOT NULL THEN
        EXECUTE 'GRANT INSERT ON TABLE public.v_domains TO rvm_connector';
    END IF;
END
$grant$;
REVOKE DELETE, TRUNCATE, REFERENCES, TRIGGER ON ALL TABLES IN SCHEMA public FROM rvm_connector;
SQL

install -d -o root -g root -m 700 "$CONFIG_DIR"
umask 077
cat > "$CONFIG_FILE" <<EOF
RVM_PBX_ADDRESS=$RVM_PBX_ADDRESS
RVM_MANAGER_URL=$RVM_MANAGER_URL
RVM_CONNECTOR_MODE=$RVM_CONNECTOR_MODE
RVM_TENANT_DOMAINS=$RVM_TENANT_DOMAINS
RVM_SAAS_TENANT_ID=$RVM_SAAS_TENANT_ID
RVM_CONNECTOR_DB_NAME=$DB_NAME
RVM_CONNECTOR_DB_USER=$connector_user
RVM_CONNECTOR_DB_PASSWORD=$connector_password
RVM_CONNECTOR_PROVISIONING_ENABLED=1
EOF
chmod 600 "$CONFIG_FILE"

install -d -o root -g root -m 700 "$CONFIG_DIR/enrollment"
python3 - "$CONFIG_DIR/enrollment/installed.json" <<'PY'
import json
import os
import sys

data = {
    "status": "provisioned",
    "database": "fusionpbx",
    "role": "rvm_connector",
    "manager_url": os.environ["RVM_MANAGER_URL"],
    "pbx_address": os.environ["RVM_PBX_ADDRESS"],
    "deployment_mode": os.environ["RVM_CONNECTOR_MODE"],
    "tenant_domains": [x for x in os.environ["RVM_TENANT_DOMAINS"].split(",") if x],
    "provisioning_enabled": True,
}
with open(sys.argv[1], "w", encoding="utf-8") as fh:
    json.dump(data, fh, indent=2, sort_keys=True)
    fh.write("\n")
PY
chmod 600 "$CONFIG_DIR/enrollment/installed.json"
printf 'provisioned: role=%s database=%s config=%s\n' "$DB_ROLE" "$DB_NAME" "$CONFIG_FILE"
printf 'next: register the connector with RVM (or use enroll --register) and run its TLS/health verification\n'
