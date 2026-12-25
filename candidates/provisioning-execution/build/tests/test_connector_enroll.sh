#!/usr/bin/env bash
set -euo pipefail
umask 077

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$ROOT/scripts/rvm-connector-enroll.sh"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/rvm-connector-test.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT HUP INT TERM

bundle="$TMP/connector.bundle"
output="$($SCRIPT \
    --pbx-address 10.0.0.9 \
    --ssh-user root \
    --manager-url http://10.0.0.78:6050 \
    --tenant-domains voip.rexcore.ca,pbx.rexcore.ca \
    --bundle-output "$bundle" \
    --no-copy)"

test -s "$bundle"
test "$(stat -c '%a' "$bundle")" = 600
printf '%s\n' "$output" | grep -F "target: 10.0.0.9" >/dev/null
printf '%s\n' "$output" | grep -F "copy: skipped (--no-copy)" >/dev/null

manifest="$TMP/manifest.json"
tar -xOzf "$bundle" manifest.json > "$manifest"
python3 - "$manifest" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as fh:
    data = json.load(fh)
assert data["pbx_address"] == "10.0.0.9"
assert data["manager_url"] == "http://10.0.0.78:6050"
assert data["deployment_mode"] == "self-hosted"
assert data["tenant_domains"] == ["voip.rexcore.ca", "pbx.rexcore.ca"]
assert "provisioning" in data["capabilities"]
assert "password" not in data
PY
tar -tzf "$bundle" | grep -Fx "provision.sh" >/dev/null
mkdir -p "$TMP/extracted"
tar -xzf "$bundle" -C "$TMP/extracted"
bash "$TMP/extracted/provision.sh" --manifest "$TMP/extracted/manifest.json" --dry-run \
    | grep -F "dry-run: would create role rvm_connector in database fusionpbx" >/dev/null

saas_bundle="$TMP/saas.bundle"
$SCRIPT \
    --pbx-address pbx.example.test \
    --mode saas \
    --tenant-id tenant-42 \
    --manager-url https://rvm.example.test \
    --bundle-output "$saas_bundle" \
    --no-copy >/dev/null
tar -xOzf "$saas_bundle" manifest.json | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["deployment_mode"] == "saas"; assert d["saas_tenant_id"] == "tenant-42"'

dry_output="$($SCRIPT \
    --pbx-address 10.0.0.9 \
    --manager-url http://10.0.0.78:6050 \
    --tenant-domains voip.rexcore.ca \
    --bundle-output "$TMP/provision.bundle" \
    --provision \
    --register \
    --server-id 1 \
    --manager-token test-enrollment-token \
    --allow-insecure-http \
    --dry-run)"
printf '%s\n' "$dry_output" | grep -F "dry-run: extract bundle and run provision.sh as root" >/dev/null
printf '%s\n' "$dry_output" | grep -F "dry-run: POST http://10.0.0.78:6050/api/pbx/servers/1/connector/enroll (token and password withheld)" >/dev/null
if printf '%s\n' "$dry_output" | grep -E 'test-enrollment-token|RVM_CONNECTOR_DB_PASSWORD' >/dev/null; then
    echo "enrollment secret leaked in dry-run output" >&2
    exit 1
fi
tar -tzf "$TMP/provision.bundle" | grep -Fx "credentials.env" >/dev/null
credentials="$TMP/credentials.env"
tar -xOzf "$TMP/provision.bundle" credentials.env > "$credentials"
test "$(stat -c '%a' "$credentials")" = 600
grep -Fx 'RVM_CONNECTOR_DB_USER=rvm_connector' "$credentials" >/dev/null
grep -Eq '^RVM_CONNECTOR_DB_PASSWORD=[a-f0-9]{64}$' "$credentials"
mkdir -p "$TMP/provision-extracted"
tar -xzf "$TMP/provision.bundle" -C "$TMP/provision-extracted"
bash "$TMP/provision-extracted/provision.sh" \
    --manifest "$TMP/provision-extracted/manifest.json" --dry-run \
    | grep -F "dry-run: would create role rvm_connector in database fusionpbx" >/dev/null

if $SCRIPT --pbx-address 10.0.0.9 --tenant-domains voip.rexcore.ca --register --server-id 1 --no-copy >/dev/null 2>&1; then
    echo "--register accepted without --provision or rejected --no-copy" >&2
    exit 1
fi
if $SCRIPT --pbx-address 10.0.0.9 --manager-url http://10.0.0.78:6050 \
    --tenant-domains voip.rexcore.ca --provision --register --server-id 1 \
    --manager-token test-enrollment-token --dry-run >/dev/null 2>&1; then
    echo "HTTP registration was accepted without explicit development override" >&2
    exit 1
fi
by_host_output="$($SCRIPT \
    --pbx-address 10.0.0.9 \
    --manager-url https://rvm.example.test \
    --tenant-domains voip.rexcore.ca \
    --bundle-output "$TMP/by-host.bundle" \
    --provision --register --manager-token test-enrollment-token --dry-run)"
printf '%s\n' "$by_host_output" | grep -F "dry-run: POST https://rvm.example.test/api/pbx/servers/connector/enroll (match by PBX address; token and password withheld)" >/dev/null

if $SCRIPT --pbx-address '10.0.0.9;touch /tmp/rvm-bad' --no-copy >/dev/null 2>&1; then
    echo "unsafe PBX address was accepted" >&2
    exit 1
fi

echo "connector enrollment bundle tests passed"
