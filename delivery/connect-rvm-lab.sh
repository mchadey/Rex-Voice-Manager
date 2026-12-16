#!/usr/bin/env bash
# Read-only connectivity preflight for Codex Central -> CT125 and test PBX VM123.
# Does not log in to RVM, read CDR rows, deploy code, or change either guest.
set -Eeuo pipefail

readonly RVM_HOST="10.0.0.78"
readonly PBX_HOST="10.0.0.9"
readonly RVM_PORT="6050"
readonly PBX_PORT="5432"
readonly SSH_IDENTITY="${CODEX_SSH_IDENTITY:-$HOME/.ssh/id_ed25519_codex}"
readonly SSH_ROOT="/opt/hadey/operations/deployment"
readonly RVM_KNOWN_HOSTS="$SSH_ROOT/rvm_lxc125/known_hosts"
readonly PBX_KNOWN_HOSTS="$SSH_ROOT/rvm_vm123/known_hosts"

for file in "$SSH_IDENTITY" "$RVM_KNOWN_HOSTS" "$PBX_KNOWN_HOSTS"; do
  if [[ ! -r "$file" ]]; then
    printf 'FAIL required pinned SSH file is unreadable: %s\n' "$file" >&2
    exit 2
  fi
done

ssh_pinned() {
  local host="$1" known_hosts="$2" command="$3"
  ssh -F /dev/null \
    -o "UserKnownHostsFile=$known_hosts" \
    -o StrictHostKeyChecking=yes \
    -o BatchMode=yes \
    -o ConnectTimeout=5 \
    -o IdentitiesOnly=yes \
    -i "$SSH_IDENTITY" \
    "hadey-stage@$host" "$command"
}

printf 'Codex Central: %s\n' "$(hostname)"
python3 -B -c 'import urllib.request; u="http://10.0.0.78:6050/api/health/ready"; r=urllib.request.urlopen(u,timeout=5); print("Codex Central -> RVM health HTTP",r.status); assert r.status==200'
printf '\n== CT125 RVM preview and PBX network path ==\n'
ssh_pinned "$RVM_HOST" "$RVM_KNOWN_HOSTS" \
  "set -eu; test \"\$(hostname)\" = RexVoiceManager; test -n \"\$(ss -H -lnt 'sport = :$RVM_PORT')\"; test -z \"\$(ss -H -lnt 'sport = :6051')\"; python3 -B -c 'import urllib.request; u=\"http://$RVM_HOST:$RVM_PORT/api/health/ready\"; r=urllib.request.urlopen(u,timeout=5); print(\"RVM health HTTP\",r.status); assert r.status==200'; python3 -B -c 'import socket; s=socket.create_connection((\"$PBX_HOST\",$PBX_PORT),timeout=5); s.close(); print(\"Test PBX TCP $PBX_HOST:$PBX_PORT reachable from CT125\")'; printf 'CT125 hostname: '; hostname; printf 'CT125 user: '; id -un; ss -H -lnt 'sport = :$RVM_PORT'"

printf '\n== Test PBX VM123 ==\n'
ssh_pinned "$PBX_HOST" "$PBX_KNOWN_HOSTS" \
  "set -eu; test \"\$(hostname)\" = rvm; printf 'PBX hostname: '; hostname; printf 'SSH user: '; id -un; pg_isready -h 127.0.0.1 -p $PBX_PORT -d fusionpbx"

printf '\nPASS pinned SSH, Codex Central and CT125 6050 health, 6051 unused, and CT125-to-test-PBX TCP reachability.\n'
printf 'This does not validate PBX TLS identity, database credentials, schema grants, or call data.\n'
