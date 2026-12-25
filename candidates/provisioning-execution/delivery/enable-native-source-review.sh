#!/bin/bash
# Test PBX only. Grants reading exact application source files, not execution.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo 'Run as root on the test PBX.' >&2; exit 1; }
[[ $(hostname -s) == rvm ]] || { echo 'Expected test PBX hostname rvm.' >&2; exit 1; }
id hadey-stage >/dev/null
command -v visudo >/dev/null
base=/var/www/fusionpbx
files=(
 app/extensions/resources/classes/extension.php
 app/provision/resources/classes/provision.php
 app/ivr_menus/ivr_menu_edit.php
 app/ring_groups/ring_group_edit.php
 app/gateways/gateway_edit.php
 app/destinations/destination_edit.php
 app/dialplans/dialplan_edit.php
 app/voicemails/voicemail_edit.php
 resources/require.php
 resources/classes/event_socket.php
)
tmp=$(mktemp /etc/sudoers.d/.rvm-native-source-review.XXXXXX)
trap 'rm -f "$tmp"' EXIT
printf '# Read-only native provisioning source review for RVM test integration.\n' > "$tmp"
for relative in "${files[@]}"; do
 file="$base/$relative"
 if [[ -f "$file" && ! -L "$file" ]]; then
  printf 'hadey-stage ALL=(root) NOPASSWD: /usr/bin/cat %s\n' "$file" >> "$tmp"
 else
  printf 'Unavailable source file: %s\n' "$relative"
 fi
done
chmod 0440 "$tmp"
visudo -cf "$tmp"
if [[ -e /etc/sudoers.d/rvm-native-source-review ]]; then
 cp -p /etc/sudoers.d/rvm-native-source-review "/root/rvm-native-source-review.$(date +%Y%m%d%H%M%S).backup"
fi
install -o root -g root -m 0440 "$tmp" /etc/sudoers.d/rvm-native-source-review
echo 'Installed exact-file source read permissions. No PBX database or runtime change.'
