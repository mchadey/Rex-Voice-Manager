#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
envfile="${RVM_ENV_FILE:-/etc/rex-voice-manager/rvm.env}"
dest="${RVM_BACKUP_DIR:-/var/backups/rex-voice-manager}"
mkdir -p "$dest"
tmp=$(mktemp "$dest/.rex-XXXXXXXX")
trap 'rm -f "$tmp"' EXIT
docker compose --env-file "$envfile" exec -T db pg_dump -U rex -d rex -Fc > "$tmp"
test -s "$tmp"
docker compose --env-file "$envfile" exec -T db pg_restore -l < "$tmp" >/dev/null
final="$dest/rex-$(date -u +%Y%m%dT%H%M%SZ)-${tmp##*-}.dump"
mv "$tmp" "$final"
sha256sum "$final" > "$final.sha256"
printf 'Validated archive: %s\n' "$final"
