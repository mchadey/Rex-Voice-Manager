#!/usr/bin/env bash
set -euo pipefail

# Create an RVM connector enrollment bundle, copy it to a PBX, and optionally
# run the PBX-side provisioning receiver and register the generated credential
# with RVM. The receiver is deliberately allowlisted: it creates one
# non-superuser role and a root-only environment; it does not change PostgreSQL
# network policy or reload FreeSWITCH.

umask 077

readonly VERSION="1"
readonly DEFAULT_REMOTE_PATH="/etc/rvm-connector/enrollment/connector.bundle"
readonly DEFAULT_MANAGER_URL="http://10.0.0.78:6050"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly SCRIPT_DIR

die() {
    printf 'error: %s\n' "$*" >&2
    exit 1
}

usage() {
    cat <<'EOF'
Usage:
  rvm-connector-enroll.sh [options]

The PBX address is requested interactively when --pbx-address is omitted.

Options:
  --pbx-address HOST       PBX IPv4 address or DNS name
  --ssh-user USER          SSH user used for transfer (default: root)
  --ssh-port PORT          SSH port (default: 22)
  --manager-url URL        RVM URL (default: http://10.0.0.78:6050)
  --mode MODE              self-hosted or saas (default: self-hosted)
  --tenant-domains CSV     Approved tenant domains, comma-separated
  --tenant-id ID           SaaS tenant/account identifier
  --activation-public-key PATH  Manager Ed25519 public key (private key stays on manager)
  --activation-source IP   Exact manager/VPN egress IP permitted for native SSH
  --bundle-output PATH     Local bundle path
  --remote-path PATH       Remote bundle path (default: /etc/rvm-connector/enrollment/connector.bundle)
  --provision              Run the PBX-side provisioning receiver after copying
  --register               Register the generated connector with RVM after provisioning
  --server-id ID           Optional RVM PBX server id (otherwise match PBX address)
  --manager-token TOKEN    Enrollment token (prefer RVM_CONNECTOR_ENROLLMENT_TOKEN)
  --allow-insecure-http    Permit connector registration over HTTP for an isolated dev LAN
  --no-copy                Generate and verify locally; do not use SSH/SCP
  --dry-run                Print the transfer actions without executing them
  --help                   Show this help

Environment alternatives:
  RVM_PBX_ADDRESS, RVM_PBX_SSH_USER, RVM_PBX_SSH_PORT, RVM_MANAGER_URL,
  RVM_CONNECTOR_MODE, RVM_TENANT_DOMAINS, RVM_SAAS_TENANT_ID,
  RVM_CONNECTOR_BUNDLE, RVM_CONNECTOR_SERVER_ID, RVM_CONNECTOR_ENROLLMENT_TOKEN,
  RVM_ALLOW_INSECURE_HTTP
EOF
}

is_valid_host() {
    [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ ]] || return 1
    [[ "$1" != *..* && "$1" != -* && "$1" != *- ]] || return 1
}

is_valid_port() {
    [[ "$1" =~ ^[0-9]+$ ]] || return 1
    ((10#$1 >= 1 && 10#$1 <= 65535))
}

is_valid_path() {
    [[ "$1" == /* && "$1" != *"'"* && "$1" != *$'\n'* && "$1" != *$'\r'* ]]
}

is_valid_url() {
    [[ "$1" =~ ^https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~:/?#\[\]@!\$&\(\)\*\+,;=%-]*)?$ ]]
}

is_valid_domain() {
    [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,63}$ ]]
}

pbx_address="${RVM_PBX_ADDRESS:-}"
ssh_user="${RVM_PBX_SSH_USER:-root}"
ssh_port="${RVM_PBX_SSH_PORT:-22}"
manager_url="${RVM_MANAGER_URL:-$DEFAULT_MANAGER_URL}"
connector_mode="${RVM_CONNECTOR_MODE:-self-hosted}"
tenant_domains="${RVM_TENANT_DOMAINS:-}"
saas_tenant_id="${RVM_SAAS_TENANT_ID:-}"
bundle_output="${RVM_CONNECTOR_BUNDLE:-}"
remote_path="$DEFAULT_REMOTE_PATH"
provision_now=0
register_now=0
server_id="${RVM_CONNECTOR_SERVER_ID:-}"
manager_token="${RVM_CONNECTOR_ENROLLMENT_TOKEN:-}"
allow_insecure_http="${RVM_ALLOW_INSECURE_HTTP:-0}"
no_copy=0
dry_run=0
activation_key=""
activation_source=""

while (($#)); do
    case "$1" in
        --pbx-address) [[ $# -ge 2 ]] || die "--pbx-address requires a value"; pbx_address="$2"; shift 2 ;;
        --ssh-user) [[ $# -ge 2 ]] || die "--ssh-user requires a value"; ssh_user="$2"; shift 2 ;;
        --ssh-port) [[ $# -ge 2 ]] || die "--ssh-port requires a value"; ssh_port="$2"; shift 2 ;;
        --manager-url) [[ $# -ge 2 ]] || die "--manager-url requires a value"; manager_url="$2"; shift 2 ;;
        --mode) [[ $# -ge 2 ]] || die "--mode requires a value"; connector_mode="$2"; shift 2 ;;
        --tenant-domains) [[ $# -ge 2 ]] || die "--tenant-domains requires a value"; tenant_domains="$2"; shift 2 ;;
        --tenant-id) [[ $# -ge 2 ]] || die "--tenant-id requires a value"; saas_tenant_id="$2"; shift 2 ;;
        --activation-public-key) [[ $# -ge 2 ]] || die "--activation-public-key requires a path"; activation_key="$2"; shift 2 ;;
        --activation-source) [[ $# -ge 2 ]] || die "--activation-source requires an IP"; activation_source="$2"; shift 2 ;;
        --bundle-output) [[ $# -ge 2 ]] || die "--bundle-output requires a value"; bundle_output="$2"; shift 2 ;;
        --remote-path) [[ $# -ge 2 ]] || die "--remote-path requires a value"; remote_path="$2"; shift 2 ;;
        --provision) provision_now=1; shift ;;
        --register) register_now=1; shift ;;
        --server-id) [[ $# -ge 2 ]] || die "--server-id requires a value"; server_id="$2"; shift 2 ;;
        --manager-token) [[ $# -ge 2 ]] || die "--manager-token requires a value"; manager_token="$2"; shift 2 ;;
        --allow-insecure-http) allow_insecure_http=1; shift ;;
        --no-copy) no_copy=1; shift ;;
        --dry-run) dry_run=1; shift ;;
        --help|-h) usage; exit 0 ;;
        *) die "unknown option: $1" ;;
    esac
done

if [[ -z "$pbx_address" && -t 0 ]]; then
    read -r -p "PBX address (IPv4 or DNS name): " pbx_address
fi
[[ -n "$pbx_address" ]] || die "PBX address is required (use --pbx-address or RVM_PBX_ADDRESS)"
is_valid_host "$pbx_address" || die "invalid PBX address: $pbx_address"
is_valid_port "$ssh_port" || die "invalid SSH port: $ssh_port"
is_valid_url "$manager_url" || die "invalid manager URL: $manager_url"
[[ "$connector_mode" == "self-hosted" || "$connector_mode" == "saas" ]] || die "mode must be self-hosted or saas"
is_valid_path "$remote_path" || die "remote path must be absolute and shell-safe"
[[ -f "$SCRIPT_DIR/rvm-connector-provision.sh" ]] || die "missing receiver: $SCRIPT_DIR/rvm-connector-provision.sh"
if ((provision_now == 1 && no_copy == 1)); then
    die "--provision requires SCP; remove --no-copy"
fi
if ((register_now == 1 && provision_now == 0)); then
    die "--register requires --provision so the PBX role and RVM credential match"
fi
if ((register_now == 1 && no_copy == 1)); then
    die "--register requires SCP; remove --no-copy"
fi
if [[ -n "$server_id" && ! "$server_id" =~ ^[1-9][0-9]*$ ]]; then
    die "--server-id must be a positive integer"
fi
if ((register_now == 1)); then
    [[ -n "$manager_token" ]] || die "set RVM_CONNECTOR_ENROLLMENT_TOKEN or use --manager-token with --register"
    [[ "$manager_token" != *$'\n'* && "$manager_token" != *$'\r'* ]] || die "the enrollment token cannot contain a newline"
    if [[ "$manager_url" == http://* && "$allow_insecure_http" != 1 ]]; then
        die "connector registration requires HTTPS; use --allow-insecure-http only on an isolated development LAN"
    fi
fi

if [[ "$connector_mode" == "saas" && -z "$saas_tenant_id" ]]; then
    if [[ -t 0 ]]; then
        read -r -p "SaaS tenant/account ID: " saas_tenant_id
    fi
    [[ -n "$saas_tenant_id" ]] || die "--tenant-id is required in SaaS mode"
fi
if [[ -n "$saas_tenant_id" && ! "$saas_tenant_id" =~ ^[A-Za-z0-9._-]+$ ]]; then
    die "invalid SaaS tenant ID"
fi

if [[ -n "$tenant_domains" ]]; then
    IFS=',' read -r -a domains <<< "$tenant_domains"
    ((${#domains[@]} > 0)) || die "tenant domain list is empty"
    for domain in "${domains[@]}"; do
        is_valid_domain "$domain" || die "invalid tenant domain: $domain"
    done
fi
if ((provision_now == 1)) && [[ -z "$tenant_domains" ]]; then
    die "--tenant-domains is required when provisioning is enabled"
fi

if [[ -z "$bundle_output" ]]; then
    bundle_output="$(pwd)/rvm-connector-${pbx_address//[^A-Za-z0-9_.-]/_}.bundle"
fi
is_valid_path "$bundle_output" || die "bundle output must be an absolute path"
mkdir -p "$(dirname "$bundle_output")"

command -v tar >/dev/null 2>&1 || die "tar is required"
command -v sha256sum >/dev/null 2>&1 || die "sha256sum is required"
command -v python3 >/dev/null 2>&1 || die "python3 is required to create the manifest"
if ((no_copy == 0 && dry_run == 0)); then
    command -v scp >/dev/null 2>&1 || die "scp is required (or use --no-copy)"
    command -v ssh >/dev/null 2>&1 || die "ssh is required (or use --no-copy)"
fi
if ((register_now == 1 && dry_run == 0)); then
    command -v curl >/dev/null 2>&1 || die "curl is required for manager registration"
fi

workdir="$(mktemp -d "${TMPDIR:-/tmp}/rvm-connector-enroll.XXXXXX")"
cleanup() { rm -rf "$workdir"; }
trap cleanup EXIT HUP INT TERM

connector_password=""
if ((provision_now == 1 || register_now == 1)); then
    connector_password="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
    [[ "$connector_password" =~ ^[a-f0-9]{64}$ ]] || die "failed to generate connector password"
    printf 'RVM_CONNECTOR_DB_USER=rvm_connector\nRVM_CONNECTOR_DB_PASSWORD=%s\n' \
        "$connector_password" > "$workdir/credentials.env"
    chmod 600 "$workdir/credentials.env"
fi

export RVM_BUNDLE_VERSION="$VERSION"
RVM_BUNDLE_CREATED_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
export RVM_BUNDLE_CREATED_AT
export RVM_BUNDLE_PBX_ADDRESS="$pbx_address"
export RVM_BUNDLE_MANAGER_URL="$manager_url"
export RVM_BUNDLE_MODE="$connector_mode"
export RVM_BUNDLE_TENANT_DOMAINS="$tenant_domains"
export RVM_BUNDLE_SAAS_TENANT_ID="$saas_tenant_id"
export RVM_BUNDLE_REMOTE_PATH="$remote_path"
python3 - "$workdir/manifest.json" <<'PY'
import json
import os
import sys

domains = [item for item in os.environ["RVM_BUNDLE_TENANT_DOMAINS"].split(",") if item]
manifest = {
    "bundle_version": os.environ["RVM_BUNDLE_VERSION"],
    "created_at": os.environ["RVM_BUNDLE_CREATED_AT"],
    "pbx_address": os.environ["RVM_BUNDLE_PBX_ADDRESS"],
    "manager_url": os.environ["RVM_BUNDLE_MANAGER_URL"],
    "deployment_mode": os.environ["RVM_BUNDLE_MODE"],
    "tenant_domains": domains,
    "saas_tenant_id": os.environ["RVM_BUNDLE_SAAS_TENANT_ID"] or None,
    "remote_path": os.environ["RVM_BUNDLE_REMOTE_PATH"],
    "connector_username": "rvm_connector",
    "capabilities": [
        "pbx_discovery",
        "cdr_archive",
        "recording_archive",
        "routing_audit",
        "provisioning",
    ],
    "receiver": "rvm-connector",
}
with open(sys.argv[1], "w", encoding="utf-8") as fh:
    json.dump(manifest, fh, indent=2, sort_keys=True)
    fh.write("\n")
PY

cat > "$workdir/README.txt" <<'EOF'
RVM connector enrollment bundle

This bundle contains a configuration manifest and the PBX-side provisioning
receiver. The receiver must be run as root on the PBX. It creates the restricted
rvm_connector PostgreSQL role and root-only connector environment, but does not
grant PostgreSQL superuser privileges or change PostgreSQL network policy. When
provisioning is requested, credentials.env is a mode-600, one-time transport of
the generated connector secret; it is never included in manifest.json or printed.
EOF

install -m 0750 "$SCRIPT_DIR/rvm-connector-provision.sh" "$workdir/provision.sh"
bundle_files=(manifest.json README.txt provision.sh)
if [[ -n "$activation_key" || -n "$activation_source" ]]; then
    [[ -f "$activation_key" && -n "$activation_source" ]] || die "native activation requires a public key file and source IP"
    install -m 0750 "$SCRIPT_DIR/rvm-native-install.py" "$workdir/native-install.py"
    install -d -m 0750 "$workdir/native"
    for native_file in NativeActivation.php FusionPbxRuntime.php ActivationService.php activate.php; do
        install -m 0644 "$SCRIPT_DIR/../connector/$native_file" "$workdir/native/$native_file"
    done
    python3 - "$workdir/manifest.json" "$activation_key" "$activation_source" <<'PY'
import json, pathlib, sys
path = pathlib.Path(sys.argv[1])
data = json.loads(path.read_text())
parts = pathlib.Path(sys.argv[2]).read_text().split()
if len(parts) < 2 or parts[0] != 'ssh-ed25519':
    raise SystemExit('Expected an Ed25519 public key, not a private key')
data['native_activation'] = {'public_key': ' '.join(parts[:2]), 'source_ip': sys.argv[3]}
path.write_text(json.dumps(data, indent=2) + '\n')
PY
    python3 "$workdir/native-install.py" --manifest "$workdir/manifest.json" --source "$workdir/native" --check
    bundle_files+=(native-install.py native)
fi
if [[ -f "$workdir/credentials.env" ]]; then
    bundle_files+=(credentials.env)
fi
tar -czf "$bundle_output" -C "$workdir" "${bundle_files[@]}"
chmod 600 "$bundle_output"
local_sha="$(sha256sum "$bundle_output" | awk '{print $1}')"

register_with_manager() {
    local enroll_url
    if [[ -n "$server_id" ]]; then
        enroll_url="${manager_url%/}/api/pbx/servers/${server_id}/connector/enroll"
    else
        enroll_url="${manager_url%/}/api/pbx/servers/connector/enroll"
    fi
    export RVM_ENROLL_URL="$enroll_url"
    export RVM_ENROLL_PASSWORD="$connector_password"
    export RVM_ENROLL_DOMAINS="$tenant_domains"
    export RVM_ENROLL_PBX_ADDRESS="$pbx_address"
    python3 - "$workdir/enroll.json" <<'PY'
import json
import os
import sys

with open(sys.argv[1], "w", encoding="utf-8") as fh:
    json.dump({
        "username": "rvm_connector",
        "password": os.environ["RVM_ENROLL_PASSWORD"],
        "pbx_address": os.environ["RVM_ENROLL_PBX_ADDRESS"],
        "tenant_domains": [x for x in os.environ["RVM_ENROLL_DOMAINS"].split(",") if x],
        "capabilities": [
            "pbx_discovery", "cdr_archive", "recording_archive",
            "routing_audit", "provisioning",
        ],
    }, fh, separators=(",", ":"))
    fh.write("\n")
PY
    chmod 600 "$workdir/enroll.json"
    export RVM_ENROLL_TOKEN="$manager_token"
    export RVM_ENROLL_BODY="$workdir/enroll.json"
    python3 - "$workdir/enroll.curl.conf" <<'PY'
import os
import sys

def quote(value):
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "").replace("\r", "") + '"'

with open(sys.argv[1], "w", encoding="utf-8") as fh:
    fh.write("url = " + quote(os.environ["RVM_ENROLL_URL"]) + "\n")
    fh.write("request = POST\n")
    fh.write("header = \"Content-Type: application/json\"\n")
    fh.write("header = " + quote("X-RVM-Connector-Token: " + os.environ["RVM_ENROLL_TOKEN"]) + "\n")
    fh.write("data-binary = " + quote("@" + os.environ["RVM_ENROLL_BODY"]) + "\n")
    fh.write("fail\nshow-error\nsilent\nmax-time = 15\n")
PY
    chmod 600 "$workdir/enroll.curl.conf"
    if ! curl --config "$workdir/enroll.curl.conf" --output "$workdir/enroll-response.json"; then
        die "RVM connector enrollment failed; PBX provisioning completed but the manager was not updated"
    fi
    python3 - "$workdir/enroll-response.json" <<'PY'
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as fh:
        data = json.load(fh)
except (OSError, ValueError) as exc:
    raise SystemExit("manager returned an invalid enrollment response") from exc
if data.get("status") != "enrolled":
    raise SystemExit("manager did not confirm connector enrollment")
PY
    printf 'manager: connector enrolled on server %s\n' "$server_id"
}

printf 'bundle: %s\n' "$bundle_output"
printf 'sha256: %s\n' "$local_sha"
printf 'target: %s\n' "$pbx_address"
printf 'remote path: %s\n' "$remote_path"

if ((no_copy == 1 || dry_run == 1)); then
    if ((dry_run == 1)); then
        printf 'dry-run: scp -P %s %s %s@%s:/tmp/rvm-connector.bundle\n' "$ssh_port" "$bundle_output" "$ssh_user" "$pbx_address"
        printf 'dry-run: install bundle at %s\n' "$remote_path"
        if ((provision_now == 1)); then
            printf 'dry-run: extract bundle and run provision.sh as root\n'
        fi
        if ((register_now == 1)); then
            if [[ -n "$server_id" ]]; then
                printf 'dry-run: POST %s/api/pbx/servers/%s/connector/enroll (token and password withheld)\n' "${manager_url%/}" "$server_id"
            else
                printf 'dry-run: POST %s/api/pbx/servers/connector/enroll (match by PBX address; token and password withheld)\n' "${manager_url%/}"
            fi
        fi
    else
        printf 'copy: skipped (--no-copy)\n'
    fi
    exit 0
fi

remote_tmp="/tmp/rvm-connector.bundle.$$"
scp -P "$ssh_port" "$bundle_output" "$ssh_user@$pbx_address:$remote_tmp"
ssh -p "$ssh_port" "$ssh_user@$pbx_address" \
    "if [ \"\$(id -u)\" -eq 0 ]; then installer=; else installer='sudo -n'; fi; \$installer install -d -m 700 /etc/rvm-connector/enrollment; \$installer install -o root -g root -m 600 '$remote_tmp' '$remote_path'; rm -f '$remote_tmp'"
if ((provision_now == 1)); then
    ssh -p "$ssh_port" "$ssh_user@$pbx_address" \
        "if [ \"\$(id -u)\" -eq 0 ]; then installer=; else installer='sudo -n'; fi; \$installer install -d -o root -g root -m 700 /etc/rvm-connector/enrollment/current; \$installer tar -xzf '$remote_path' -C /etc/rvm-connector/enrollment/current; \$installer chmod 750 /etc/rvm-connector/enrollment/current/provision.sh; \$installer /bin/bash /etc/rvm-connector/enrollment/current/provision.sh --manifest /etc/rvm-connector/enrollment/current/manifest.json"
fi
remote_sha="$(ssh -p "$ssh_port" "$ssh_user@$pbx_address" "sha256sum '$remote_path' | awk '{print \$1}'")"
[[ "$remote_sha" == "$local_sha" ]] || die "remote checksum mismatch: local $local_sha, remote $remote_sha"
printf 'copied: %s\n' "$remote_path"
printf 'verified: %s\n' "$remote_sha"
if ((provision_now == 1)); then
    printf 'provisioning: PBX receiver completed\n'
fi
if ((register_now == 1)); then
    register_with_manager
fi
