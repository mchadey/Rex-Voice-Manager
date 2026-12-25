# PBX connector provisioning contract

The application-side connector is a single, allowlisted `rvm_connector`
account. After enrollment, the read adapter uses that account in an explicitly
read-only transaction and the writer uses it only for typed create/update
operations. Existing installations can temporarily fall back to their legacy
`rvm_reader` until the bundle is registered.

## Enrollment

The bundle command creates the PBX role, copies the bundle, verifies its
checksum, and can register the same credential with RVM:

```bash
RVM_CONNECTOR_ENROLLMENT_TOKEN='use-a-protected-secret' \
bash scripts/rvm-connector-enroll.sh \
  --pbx-address 10.0.0.9 \
  --manager-url https://rvm.example.internal \
  --tenant-domains voip.rexcore.ca \
  --provision --register
```

The token is sent in an HTTP header from a mode-600 temporary curl config. The
generated database password is held in a mode-600 `credentials.env` inside the
bundle, is not placed in `manifest.json`, and is never printed. The manager
stores it encrypted with `RVM_PBX_ENCRYPTION_KEY`; it does not store the
enrollment token. For the CT125 HTTP preview only, pass
`--allow-insecure-http` with synthetic/test credentials.

The token-only endpoints are:

`POST /api/pbx/servers/{server_id}/connector/enroll` (explicit server) and
`POST /api/pbx/servers/connector/enroll` (match by `pbx_address`).

with header `X-RVM-Connector-Token` and JSON fields `username` (must be
`rvm_connector`), `password`, `pbx_address`, `tenant_domains`, and
`capabilities`. The manager verifies that `pbx_address` matches the selected
server record. It has no
browser-session dependency and is not exposed through the normal admin router.

## Provisioning API

After migrations 0011 and 0012, administrators use:

- `GET /api/provisioning/servers/{server_id}` for connector status and scope.
- `POST /api/provisioning/servers/{server_id}/{domain_uuid}` with
  `{object, operation, reason, payload}` for an allowlisted `create` or
  `update` of extensions, voicemail, ring groups, IVRs, dialplans, destinations,
  or gateways. This returns HTTP 202 with a pending change request, not a PBX
  write result.
- `POST /api/provisioning/servers/{server_id}/domains` to create a domain that
  is already present in the connector tenant scope. This also queues a request.

Review and execution endpoints:

- `GET /api/change-requests/capabilities` returns supported object fields;
  credential fields are deliberately excluded.
- `POST /api/change-requests/{id}/approve` records approval.
- `POST /api/change-requests/{id}/execute` executes the stored approved payload.
- `GET /api/change-requests/{id}/execution` reads the durable outcome.

Requests pin the server revision when created. Old unpinned requests and
requests whose server settings changed must be resubmitted for review.
Execution claims are committed before contacting the PBX. Concurrent and
repeated execution calls return the existing record without replaying writes.
Successful database writes remain `pending_activation`; native activation is
not implemented. An uncertain error becomes `outcome_unknown`, and an
interrupted worker can leave `running`. Both require inspection before any new
request; neither is automatically retried. These are not distributed transactions.
Secret changes cannot be submitted through this plaintext review workflow.

Every request is administrator-authenticated, audited, bounded to 64 KiB, and
re-checks the PBX server revision. The writer uses TLS `verify-full`, turns
transaction read-only off only for this dedicated connection, sets statement
and lock timeouts, and rejects arbitrary SQL, deletes, secret reads, unknown
fields, and domains outside the registered scope. Database errors normally roll
back; loss of connectivity during commit can leave the outcome uncertain.

The PostgreSQL receiver grants object-level `INSERT, UPDATE` on known
FusionPBX projections. FusionPBX installations can differ in whether a
projection is writable; the current connector probe verifies extension grants
only, not operational readiness of every object. PostgreSQL row-level tenant isolation is not inferred from
the database role: the application repeats the domain allowlist check for every
write.

## Remaining infrastructure gates

The bundle does not modify `pg_hba.conf`, firewall rules, certificates, or
FreeSWITCH runtime state. Those changes require a separately reviewed,
rollback-capable host procedure. Run the connector test after installing a
trusted CA and approved network rule; do not send production secrets over the
CT125 HTTP preview.
