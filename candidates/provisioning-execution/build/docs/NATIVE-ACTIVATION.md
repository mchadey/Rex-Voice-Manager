# Native activation candidate

This is an undeployed, opt-in candidate. Database writes and native runtime
refresh have separate durable records. A refresh is not telephone acceptance.

Supported: IVR options and ring-group members whose parent already has a
tenant-scoped generated native dialplan. The host validates tenant membership,
parent chains, context and route presence before any cache or runtime effect.
Only the native file cache is supported. Other cache backends fail closed.
Ring-group refresh uses the fixed native reloadxml operation; this is a shared
runtime effect and requires isolated PBX acceptance before release.

## Application connection

Migration 0013 adds `rex_native_activations`. The API exposes
`POST /api/change-requests/{id}/activate` and the corresponding GET activation
status. Only an approved request with a recorded successful write is eligible.
Server revision checks and the registry lock remain in force. Unknown or
interrupted outcomes are never automatically dispatched again.

Activation remains disabled unless `RVM_NATIVE_ACTIVATION_ENABLED=1`.
`RVM_PBX_ALLOWED_IPS` must include the exact server IP. Mount a per-server
private key at `/run/secrets/rvm-activation-{server_id}` readable by the API
user only, plus pinned `/run/secrets/rvm-activation-known_hosts`. No secrets
belong in this repository. SSH host verification has no insecure fallback.

## Host installation — implemented, not installed on a PBX

`scripts/rvm-native-install.py` deploys the PHP files outside the web root with
root ownership, provide root-owned `/etc/rvm-connector/native.json` containing
an explicit `enabled` boolean and `tenant_domains` list, and create a protected
`/var/lib/rvm-connector/activations` journal owned by the runtime identity.
The transport expects the `rvm_connector` SSH identity with a forced command
for `rvm-activate`, forwarding/PTY disabled, and a source-address restriction.
The host entry point must run under the native application identity through
one exact root-owned launcher, not unrestricted sudo or a general PHP command.
The enrollment bundle now accepts `--activation-public-key PATH` and
`--activation-source IP`, includes the native payload and invokes its installer
through the receiver. Only the public key enters the bundle. SaaS deployments
must specify their fixed manager/VPN egress IP; this does not configure public
network exposure. Automatic manager-side key creation/mounting and pinned host
key enrollment remain pending.

The installer validates PHP syntax and the sudoers fragment, installs one
exact no-argument launcher, rejects scope/key changes on repeat installation,
and creates a disabled configuration. It does not restart services or run
native operations. Installation must not be mistaken for verified provisioning.

`activate.php` bootstraps FusionPBX only after persisting the attempt. The
synthetic tests never invoke that bootstrap. A prior running record becomes
outcome_unknown rather than replaying. Per-tenant locks serialize activations.
Journal retention and host backups must preserve these records.

## Validation and remaining acceptance

PHP synthetic suites cover tenant isolation, parent cycles, invalid keys,
cache readback, fixed runtime command, journal replay and sanitized errors.
The application suite covers migration 0013, review gates, concurrent requests,
strict SSH options, response scope, key permissions and synthetic restore.
Browser tests cover activation controls at 390px and 1280px.

Before any live enablement: finish manager-side enrollment, verify a current
recovery point and isolated PBX restore, exercise real native handlers and
telephone acceptance, then verify CT125 deployment and rollback. Extension
and voicemail credentials, parent IVR/ring-group XML, destinations, dialplans,
gateway semantics and other native provisioning behavior remain incomplete.
This candidate must not be marketed or deployed as full provisioning.
