# RVM implementation checkpoint · 2026-12-15

Project: Rex Voice Manager. Private repository:
`mchadey/Rex-Voice-Manager`. Active remote branch:
`feature/rvm-consolidation-20261215`, created from verified upstream
`a060cc889955a96ceb76c5466caefd516924cb99`. First pushed candidate
commit: `e8ef4095a1d50240db650f424806e5c2e2021e59`.
Latest pushed source milestone: `b59dbb924d21dbd89719277bbc93fbda2562f854`
(`feat: add MFA protected tenant call source enrollment`). GitHub Actions
Foundation regression run `49691010482` is in progress.

The Codex Central candidate is an extracted source tree at
`/home/codex/Documents/Codex/2026-12-13/i-want-us-to-proceed-with/build`;
it has no local `.git`. GitHub connector writes used a new feature branch and
verified a full tree match. The upstream phase 2 feature branch was not moved.

## Verified candidate

- Backend migrations through 0007, tenant-opt-in bounded CDR collection,
  call-leg linkage, conservative route classification, tenant-scoped call
  history and call-summary API. Synthetic PostgreSQL tests cover 501 legs,
  replay, tenant and role boundaries, heat map, grant/rollback and an isolated
  dump restore. `bash verify-build.sh` passed on Codex Central.
- React frontend includes tenant selection, call flow, inbound destinations,
  routing audit, business-hours drafts and Call summary. TypeScript/Vite build
  and synthetic Chromium checks passed.
- Test FusionPBX VM123 has a successful, narrowly scoped no-login
  `rvm_call_reader` grant inherited by `rvm_reader`. The collector remains
  disabled. Confirmed CDR source types: `bridge_uuid text`,
  `duration numeric`; the collector validates both.
- A disabled-by-default systemd service/timer template is staged for a
  five-minute bounded collection pass. It is not installed or enabled on CT125.

## Deployment and access

CT125 at `10.0.0.78` serves the private development UI at
`http://10.0.0.78:6050/`. The Call summary tab is visible, but the running
backend still has migrations only through 0003, so live summary data is
unavailable. The source-only 0007 backend package is staged on CT125 with
SHA-256 `282983f9b2a3a3eba0e5c0dc70de69f0468e8cdb6a875701d867316c7bbd1f4a`;
it is not active. The web publisher is authorized only for the page.

## Current task and blockers

Continue RVM Stage B/C integration in the feature branch with synthetic
fixtures. For live call data, verify a CT125 recovery point and isolated
restore, provide a separately scoped backend release path, validate the
test-PBX connector through the running API, and enroll only the test tenant.
CT125 has no listed backup and no HTTPS listener. Use the direct HTTP preview
only with synthetic/test data; do not send production credentials or customer
information through it. Production deployment retains TLS, MFA, backup and
security gates. Do not switch production traffic or alter production PBX.

## Recovery

The live page can be rolled back on CT125 with
`sudo -n /usr/local/sbin/rvm-publish rollback`. The API candidate can be
discarded because migrations 0004–0007 are not live. The test PBX grant can
be removed using the staged `disable-test-call-reader.sql` through its root
administrator; it revokes only the new role membership.

Next exact task: complete a scoped backend publisher and recovery validation
for CT125, then activate the test-tenant collector and verify the 6050 report.

## Tenant source enrollment milestone · 2026-12-15

Implemented an admin MFA protected source registry API in the isolated backend:
list enrolled sources, enroll a tenant in a paused state with an explicit
evidence start and IANA timezone, validate the configured PBX tenant and
reader schema, pause/resume collection, and advance source revision safely.
The Customers call-summary view now includes matching enrollment and pause
controls. A missing live endpoint is shown as unavailable. The test tenant is
not enrolled and collection remains disabled.

Verification passed: `bash verify-build.sh` (including synthetic schema,
tenant, authorization, enrollment lifecycle and dump-restore checks),
TypeScript/Vite builds for the isolated frontend and 6050 release, and
`bash delivery/release.sh`. The 6050 release published successfully; live
page SHA-256 is `023244876c983d778dcdf3b81b0d793af694cf206a5c3bbcdc62aee715714a18`.
The synthetic browser suite verified the source API 404 state, summary
unavailable state, responsive layout and heatmap fixture. Live sign-in screen
and private routes were checked without submitting credentials.

Current blockers are unchanged: the live backend remains at migrations
0001–0003; CT125 has no verified backup/isolated restore, trusted private TLS,
or separately scoped backend deployment path. No backend, database, collector,
PBX, or production changes were made. Next task: continue isolated Stage C
integration and document a narrowly scoped, rollback-capable backend release
design. Do not activate call collection until the recovery and transport gates
are satisfied.

## CT125 blocker recheck · 2026-12-15

Pinned SSH confirms CT125 `RexVoiceManager` is running with 70 GiB free on its
79 GiB root filesystem. Its only application listener is `10.0.0.78:6050`;
SSH is on 22. Proxmox audit confirms no CT125 backup on either `local` or
`Proxmox_Nas`. Current availability is 40.5 GB on local and 499.7 GB on the
NAS. The Codex token has audit permissions only: no `VM.Backup` or
`Datastore.AllocateSpace` at either location. On CT125, `hadey-stage` can run
only the web page publisher and its rollback; Docker requires a password.

The existing preview certificate is for `10.0.0.117`, and the inspected
deployment contains no CA signing key. It cannot provide a trusted certificate
for `10.0.0.78`. Do not copy its private leaf key or disable TLS checks. The
remaining owner action is a Proxmox administrator performing a verified
CT125 backup and isolated restore, plus an authorized private certificate
issuer for the RVM IP and root installation of a narrowly scoped, rollbackable
backend publisher. Until then, use 6050 for synthetic previews only; keep the
call source disabled. Continue isolated code and documentation work.

## Read-only lab connectivity preflight · 2026-12-16

Added `delivery/connect-rvm-lab.sh` for the Codex Central host. It uses the
existing Ed25519 identity and pinned SSH host keys to check CT125 and test PBX
VM123. It checks the 6050 health endpoint directly from Codex Central and on
CT125's LAN-bound listener, confirms 6051 is unused, checks TCP reachability
from CT125 to VM123 PostgreSQL, and checks that VM123 PostgreSQL accepts local
connections. It does not log in to RVM, read CDR rows, use PBX credentials, or
perform remote writes.

Verification passed on Codex Central: `bash -n delivery/connect-rvm-lab.sh`
and `bash delivery/connect-rvm-lab.sh`; both direct and CT125-originated RVM
health checks returned 200, CT125 reached `10.0.0.9:5432`, and VM123 reported
PostgreSQL accepting connections. This confirms network and service
reachability only. It does not verify TLS peer
identity, RVM's stored PBX credentials, the runtime reader grant, or an
application-level PBX read.

## CT125 Docker access enabled · 2026-12-16

The owner added `hadey-stage` to CT125's `docker` group. A fresh pinned SSH
session confirmed the group is active and showed the RVM web, API, and database
containers running; API and database healthchecks were healthy. This enables
Docker-based development work on CT125. It does not provide Proxmox backup
rights or a trusted certificate. No image was rebuilt, no service restarted,
no migration ran, and collection remains disabled pending recovery and TLS.

## Recovery/TLS recheck after Docker grant · 2026-12-16

The Proxmox read-only audit still lists no CT125 backup on `local` or
`Proxmox_Nas` and no restored guest. CT125 still listens on 6050 and SSH only;
HTTPS has not been enabled. Docker group membership did not change the
separate Proxmox backup permissions or provide a trusted certificate. Keep the
live backend at migration 0003; do not deploy the staged 0007 API package or
enable call collection until a Proxmox admin backup/isolated restore and a
trusted `10.0.0.78` certificate are verified.

## PBX adapter security regression coverage · 2026-12-17

Added focused tests for the PostgreSQL PBX adapter. They assert exact host
allowlisting, `sslmode=verify-full`, the supplied CA certificate, read-only
transaction settings, repeatable-read isolation, and rejection of plaintext,
non-read-only, and TLS-verification-failure sessions without insecure retry.
Integrated these tests into `verify-build.sh`.

Verification passed: `bash verify-build.sh`, including all four adapter tests,
the tenant call-source lifecycle and authorization suite, 501 synthetic CDR
legs, column-grant rollback, and isolated database dump/restore. No real PBX
CDR rows were queried. No CT125 deployment, migration, or collection change
occurred. Live backup/restore and trusted HTTPS gates remain open.

## Routing audit navigation · 2026-12-17

Added tenant routing-audit actions that open the corresponding Inbound
Destinations, Ring Groups, or IVRs view with the reported number/name in its
search field. Existing PBX-server and tenant scope is preserved. Validation
passed for both source and prepared 6050 frontend builds and the synthetic
6050 browser suite, including all three shortcuts and 320–1440 px layouts.
This milestone was not deployed. Continue the remaining isolated frontend
integration; defer investigation of live IVR read/connectivity as requested.

## Business-hours draft route references · 2026-12-17

The local business-hours draft can now select inbound destinations returned
for the exact PBX server and tenant. The export includes selected destination
UUIDs and numbers as planning references. The UI explicitly says it does not
inspect existing schedule conditions or change PBX routing. TypeScript/Vite
builds for both frontends, prepared bundle generation, and the 6050 browser
suite passed, including tenant-scoped synthetic destinations and JSON export.
This change was not deployed; IVR connectivity remains deferred.

## RVM completion pass · 2026-12-21

- Project: Rex Voice Manager; development preview: `http://10.0.0.78:6050/`;
  port 6051 remains unused. The source tree in this workspace is an extracted
  candidate and has no local Git metadata, so no local or pushed SHA is
  available from this worktree.
- Backend migrations are live through `0009`. Migration 0009 adds the
  normalized `recording_path` column and the API serves tenant-scoped playback
  only from the read-only `rex_recordings` volume. A CT125 snapshot was made
  before migration and rollback image tags were retained.
- The two enabled test-PBX tenants have 1,031 archived legs; 248 have verified
  recording references and all 248 now resolve to a file through the API
  container. The bounded collector returned `sources=2, legs_processed=0` on
  the final verification pass because the archive was current. The systemd
  timer is enabled and active on its five-minute schedule.
- Call history and summary accept `All archived history` (`days=0`) plus
  explicit From/To date-time filters. The summary renders the dense 7-by-24
  local-time heat map. Call details include direction/status icons, duration,
  billable seconds, normalized hangup cause, route, and recording playback.
- Recordings, sanitized Audit Logs, Users/access review, and the local Help
  Center are available as administrator modules. The global Extensions item is
  absent; extensions remain customer-scoped.
- Development MFA is explicitly deferred with `RVM_MFA_ENFORCED=0` only in
  the CT125 override. The backend defaults to enforcement when that variable
  is absent or enabled; the MFA enrollment implementation remains for release
  hardening. The development sign-in form contains only username and password.
- The test PBX exposes no native time-condition table/view in the granted
  schema. Call Flows therefore shows the verified inbound-destination -> time
  condition review node -> IVR/extension chain and labels the time-condition
  evidence as unavailable rather than fabricating schedule data.
- Verification: `bash verify-build.sh` passed through migration 0009,
  tenant isolation, all-history/date windows, recording metadata, module
  routes, Event Guard inception queries, TLS/read-only adapter checks, and an
  isolated dump/restore. `npm run build -- --outDir /tmp/rvm-frontend-dist`
  passed TypeScript/Vite. CT125 readiness is `{"status":"ready","database":"connected"}`;
  unauthenticated call-source access remains 401; served markers for all
  history, heat map, and Recordings are present and the authenticator prompt is
  absent.
- Remaining release gates: verify a Proxmox backup/isolated restore through an
  authorized administrator, configure trusted HTTPS, confirm the PBX grant for
  the expanded CDR columns on every production connector, run tenant-security
  review, and commit/push this extracted source into the authoritative private
  repository. No production FusionPBX, firewall, routing, or customer-facing
  traffic was changed.

## Roadmap correction · PBX Manager parity

The call archive milestone above is not completion of P3. The authoritative
execution plan requires full consolidation of HT-PBX Manager and VoIP-Audit.
RVM currently provides the VoIP-Audit archive slice and read-only PBX discovery;
PBX Manager provisioning, devices, native schedules/holidays, emergency routes,
customer/internal PDF exports, voice management, billing/messaging, and the
separate customer portal remain incomplete. See `RVM-CONSOLIDATION-ROADMAP.md`
and `RVM-FEATURE-PARITY.md`. The next unblocked milestone is typed read-only
dialplan/schedule inventory, followed by device and emergency-route discovery;
unrestricted PBX writes are not permitted before the change-approval design.

## Connector enrollment bundle · 2026-12-22

Added `scripts/rvm-connector-enroll.sh` as the first one-step onboarding
primitive. It asks for or accepts a PBX address, creates a mode-600 bundle with
the manager URL, self-hosted/SaaS deployment mode, tenant scope, and required
RVM capabilities, then copies it with SCP to
`/etc/rvm-connector/enrollment/connector.bundle` and verifies the remote
SHA-256. With `--provision`, the bundle extracts and runs the PBX-side
`provision.sh` receiver, which creates the non-superuser `rvm_connector` role,
allowlisted object grants, and root-only connector environment. `--no-copy` and
`--dry-run` support safe local validation. The `tests/test_connector_enroll.sh`
coverage passed for self-hosted, SaaS, receiver extraction, path validation,
permissions, and unsafe-address rejection.

The receiver is an account/configuration bootstrap, not the final RVM writer
transport: it still needs the RVM-side credential registration, TLS/pg_hba
configuration, recording-path setup, and approved writer adapter before a
provisioning request can change a live PBX. No PBX, database, firewall, or
production change was made by this milestone.

## Typed PBX Manager dialplan inventory · 2026-12-21

- Added the tenant-scoped read-only `/api/dialplans/servers/{sid}/{domain}`
  contract. It returns stable `v_dialplans` fields, links inbound destinations
  to their actual `dialplan_uuid`, and reports `schedule_evidence` separately.
- Call Flows now renders the verified inbound -> time-condition evidence ->
  dialplan -> IVR/extension chain. It never treats a missing schedule relation
  as an inferred business-hours result.
- The test PBX response explicitly reports no native time-condition or schedule
  relation. The route is therefore honest about the remaining schema blocker.
- `bash verify-build.sh` passed with the new endpoint's 401/403 checks; the
  TypeScript/Vite build passed; CT125:6050 was rebuilt from the staged parity
  source and verified healthy. Served markers include `Dialplan`, `All archived
  history`, and `Recordings`.
- Next unblocked Stage 2 work: typed device inventory, emergency-route evidence,
  and customer/internal export contracts. Full PBX Manager parity, provisioning,
  voice, billing/messaging, portal, and Hadey Connect stages remain open.

## Typed device, emergency-route and export contracts · 2026-12-21

- Added tenant-scoped read-only device inventory at
  `/api/devices/servers/{sid}/{domain}`. The adapter uses an allowlisted
  `v_devices` projection and never returns SIP passwords or arbitrary columns;
  absent views/grants return an explicit unavailable response.
- Added tenant-scoped emergency-route evidence at
  `/api/emergency-routes/servers/{sid}/{domain}`. Only fixed native E911 view
  names are considered; RVM does not infer emergency routing from ordinary
  dialplans.
- Added `/api/exports/servers/{sid}/{domain}` in JSON and CSV formats. Customer
  exports omit internal gateway/device/emergency sections; internal exports
  retain those safe, redacted sections. Both are tenant-scoped and audited.
- Added Devices, Emergency routes and customer/internal CSV actions to the
  customer workspace. The test PBX currently reports no native device or
  emergency relation, so those screens show a verified unavailable state.
- Verification: frontend TypeScript/Vite build passed; `bash verify-build.sh`
  passed all auth, tenant isolation, secret-redaction, export, migration and
  dump/restore checks. CT125:6050 was rebuilt in place without tearing down the
  project stack; readiness reports `{"status":"ready","database":"connected"}`.
  Live route guards return 401 when unauthenticated, the web container is
  mapped to `0.0.0.0:6050`, and the served bundle contains the new tabs/actions.
- Next milestone slice: native schedule/holiday adapter and PDF/export layout;
  broader and unreviewed PBX provisioning remains behind change approval and
  rollback.

## Native schedule evidence · 2026-12-21

- Added `/api/schedules/servers/{sid}/{domain}` with a fixed allowlist of
  FusionPBX time-condition/schedule view names and safe columns. It returns
  tenant-scoped rows only when the PBX exposes a known relation; otherwise the
  response is explicit and empty rather than inferred.
- Business hours now checks native schedule evidence before presenting its
  local draft planner. The test PBX has no such relation, so it reports the
  verified schema gap while retaining the safe planning draft.
- The schedule endpoint is deployed on CT125:6050, returns 401 unauthenticated,
  and readiness remains connected. Full verification and the frontend build
  passed after this deployment.
- Remaining Stage 2 work is holiday/native schedule detail where available and
  PDF/export presentation. PBX provisioning, voice, billing/messaging, portal,
  and Hadey Connect remain later roadmap stages.

## Export presentation and PBX change-request gate · 2026-12-21

- Inventory exports now support a print-friendly HTML report with a
  **Print / Save as PDF** action, in addition to the existing redacted JSON and
  CSV formats. Customer exports continue to omit internal-only sections.
- Migration `0010` adds the tenant-scoped `rex_change_requests` table. Admins
  can record, approve, or reject allowlisted PBX actions with a reason and
  non-secret JSON payload. Every transition is audited; approval records intent
  only and does not execute a PBX write.
- Added the administrator Change requests page to create and review pending
  requests. Secrets are rejected recursively and payloads are capped at 64 KiB.
- Verification: frontend build and `bash verify-build.sh` passed, including the
  migration-0010 dump/restore and approval-workflow checks. CT125:6050 is live
  with migration head `0010`, API readiness connected, route guards returning
  401 unauthenticated, and the web port still published on `0.0.0.0:6050`.
- Remaining work: native binary PDF generation where supported,
  then reviewed provisioning adapters. Voice, billing/messaging, customer
  portal, Hadey Connect, and production hardening remain later stages.

## Codex runtime launch note · 2026-12-21

- The requested invocation was syntax-validated without starting a second
  shared session: `codex --sandbox workspace-write --ask-for-approval on-request
  -c approvals_reviewer=auto_review`.
- This active session was not restarted, so its existing runtime policy is
  unchanged. Use the command above when starting the next session; the modern
  CLI also exposes `--approve-for-me` for automatic approval review. No daemon
  restart was performed while another session was active.

## Application-side connector writer · 2026-12-22

- Added migration `0011_connector_writer` for encrypted writer credentials,
  tenant scope, capabilities, status and last verification time on each PBX
  server.
- Added the token-only `POST /api/pbx/servers/{id}/connector/enroll` endpoint
  and administrator connector registration/test endpoints. The enrollment
  route is deliberately outside the browser-session dependency and accepts
  only the fixed `rvm_connector` account.
- Once enrolled, discovery and provisioning use the same `rvm_connector`
  database account; the pre-existing `rvm_reader` is only a compatibility
  fallback for servers that have not yet completed bundle enrollment.
- Added an allowlisted writer adapter and `/api/provisioning` contracts for
  tenant-scoped create/update of extensions, voicemail, ring groups, IVRs,
  dialplans, destinations, gateways, and approved domain creation. It uses
  TLS `verify-full`, explicit read/write transaction settings, timeouts,
  revision checks, audit records, payload limits, and no delete/arbitrary SQL
  path.
- Extended the one-step bundle with `--register`, optional `--server-id`/PBX
  address matching, and protected manager-token handling. The generated
  mode-600 `credentials.env` lets the
  PBX receiver and RVM store the same random connector secret; the secret and
  enrollment token are not printed. HTTP registration requires an explicit
  `--allow-insecure-http` development override.
- PBX Servers now displays connector scope/status and can run the writer health
  test. `docs/pbx-connector-provisioning.md` records the API, bundle and
  remaining host-level TLS/pg_hba gates.

Verification after this milestone: `bash -n` and ShellCheck passed for the
enrollment/receiver/test scripts; `bash tests/test_connector_enroll.sh` passed,
including credentials-file validation and secret-redaction assertions; Python
AST/bytecode syntax checks passed for the changed backend and migration; and
`npm run build -- --outDir /tmp/rvm-frontend-dist` passed TypeScript/Vite.
No PBX, database, CT125, or production deployment was performed from this
source-only workspace.

## Remote provisioning readiness correction

The writer is implemented source, not verified full provisioning. Fixed a
domain-creation route collision using a UUID path converter, removed Origin
checks from authenticated GET endpoints, and gave INSERT/UPDATE probe results
distinct aliases. Updated the integration suite and restore assertion to 0011.
`bash verify-build.sh` passed against disposable PostgreSQL, including five
adapter tests, authentication/tenant regressions and synthetic dump/restore.
Live writer operations, FusionPBX-generated configuration, runtime activation,
approval execution and complete provisioning forms remain unverified/incomplete.
No deployment occurred. This extracted worktree still has no Git metadata;
local and remote SHA for these changes are unavailable. Next: exercise each
writer operation against isolated FusionPBX fixtures, then connect reviewed
approval execution and runtime activation before remote-server acceptance.

## Test PBX readiness access check

Configured pinned SSH preflight passed: CT125 readiness HTTP 200, port 6050
published, CT125 reaches VM123 PostgreSQL, and VM123 identity is rvm.
Initial VM123 source inspection was blocked. The subsequent scoped sudo grant
allowed review of extension_edit.php and the database/cache classes. Extension
creation includes voicemail handling, optional provisioning generation and
directory-cache invalidation; direct database writes alone are insufficient.
Privileged activation testing is not yet verified.
Receiver validation now checks Python exit status before evaluating parsed
values, and exports installation metadata before writing the completion marker.
Shell syntax, ShellCheck and connector bundle tests passed. No live writes or
deployment occurred. Full remote provisioning acceptance remains open.

## Provisioning write consistency checkpoint — 2026-12-23

Partial updates no longer require create-only fields. Writes validate related
object UUIDs within the selected tenant and validate extension user_context
against that tenant in the write transaction. The connector registry row is
locked and its revision/enabled state checked before invoking a remote write,
preventing a stale configuration from being detected only after a PBX commit.
This is not distributed transaction or retry-idempotency support.

Verification: `bash verify-build.sh` exited 0; eight adapter/write-guard tests,
application regression checks, migration 0011 and isolated synthetic database
dump/restore passed. No live PBX writes or deployment were performed.

Worktree: `/home/codex/Documents/Codex/2026-12-13/i-want-us-to-proceed-with/build`.
Branch, local SHA and pushed SHA remain unavailable in this extracted tree
without Git metadata. Development URL remains `http://10.0.0.78:6050`; this
checkpoint does not assert a fresh live deployment or health check.
Next milestone: native FusionPBX activation with reviewed approval execution,
isolated writer integration tests and complete provisioning forms. Full remote
PBX acceptance remains incomplete; do not advertise production readiness.

## Provisioning SQL acceptance milestone — 2026-12-23

Fixed IVR and ring-group creation: generated primary keys were incorrectly
treated as foreign references that must already exist. Reference validation
now skips the current object's primary key. Duplicate-key errors now preserve
HTTP 409 through the writer connection wrapper instead of becoming generic 503.

Added `tests/writer_integration.py` to `verify-build.sh`: real PostgreSQL SQL
create/update paths for all nine supported object types, rejection of updates
against another tenant (including when both tenants are allowed), invalid
references, mismatched extension context and empty updates. Synthetic PBX
tables are rolled back before the existing integration fixtures are loaded.
These simplified tables validate SQL behavior, not installed FusionPBX schema
compatibility, native configuration generation or telephone operation.

Final `bash verify-build.sh` exited 0: nine adapter unit tests, the new writer
integration checks, existing application regressions, migration 0011 and
isolated dump/restore passed. Pinned SSH verified test PBX identity `rvm` and
the scoped extension source read grant. No live writes or deployment occurred.
Branch/local SHA/remote SHA: unavailable; both workspace and build directory
lack Git metadata. URL remains `http://10.0.0.78:6050` (not redeployed or
health-verified in this milestone). Pending: approval execution, native
activation, provisioning forms and real PBX acceptance. Next action: implement
reviewed execution with durable outcome tracking before integrating activation.

## Reviewed provisioning execution — 2026-12-25

Implemented migration 0012, server-revision pinning, approval-required execution
of immutable stored requests, durable pre-write execution claims and recorded
outcomes. Concurrent/repeated clicks never replay a claimed write. The old
direct provisioning endpoints now return 202/pending requests instead of
bypassing approval. Unsupported legacy review actions cannot execute. Secret
payload fields remain rejected, and exceptions are not persisted in results.

The later `build/rvm-frontend-next` source now uses `Provisioning.tsx` from the
Change Requests menu: server/customer selection, generated field forms,
exact payload review, approve/reject/execute and explicit pending-activation
or uncertain-outcome states. No older frontend tree was deployed over it.

Verified: TypeScript/Vite build; synthetic Chromium workflows at 390 and 1280
pixels, tenant filtering and zero page overflow; `bash verify-build.sh` exit 0
with nine unit tests, real SQL for nine object types, concurrent/repeated
execution tests, unknown outcomes, stale revisions, direct-write bypass
prevention, capability contract, migration 0012 and synthetic dump/restore.
No live database changes, activation, or application deployment occurred.

Native activation is blocked on test-host source access. Pinned SSH confirms
hadey-stage can read only the extension editor and database/cache classes via
sudo; remaining native source files are not readable. Staged a syntax- and
ShellCheck-validated exact-file read grant at
`/home/hadey-stage/enable-native-source-review-20261225.sh` on VM123 (10.0.0.9,
hostname rvm). Local/remote SHA256:
`ed87583c128e1459e1902d1364ee790163550961ad979447d8260102bc11ad7c`.
The administrator must execute this installer as root; it grants only named
PHP source reads, not runtime commands, DB writes or unrestricted sudo.

Project: RVM. Local tree: this workspace's `build` (no Git metadata).
Private preservation branch: `feature/provisioning-execution-20261225`.
Parent: `9c48816de64b33b64453722cab3bb8c88e79e620`. Tested source preserved via
the authenticated GitHub connector at pushed commit
`61be2eb59e2607ea1fa4971cf980f87054dd948d`, under
`candidates/provisioning-execution/`. Reviewed GitHub comparison: 110 added
candidate files only; existing repository application files unchanged. The
feature branch was advanced with an expected-head check and no force push.
Local Git commit: unavailable (extracted tree). Preview URL:
`http://10.0.0.78:6050`, unchanged and not freshly health-verified here.
Next: inspect native handlers after source grant; implement and test native
activation, credential handling and full object behavior against an isolated
PBX restore, then promote with recovery verification. Full provisioning and
production readiness remain incomplete.

## Native activation app/service milestone — 2026-12-26

The exact-file source-read grant is now verified working on VM123. The prior
source-access blocker is resolved. Reviewed native handlers informed a bounded
IVR-option and ring-group-member activation implementation; other objects
still require native generation and credential handling.

Added pure PHP activation planning, a file-cache/native event binding, a
durable host journal and a CLI host entry point. Added migration 0013, strict
pinned SSH transport, approved-request activation endpoints and capability-
gated UI controls. A PostgreSQL null-parameter typing error in unfiltered
change-request listing was exposed by the new tests and fixed.

Passed: three isolated PHP suites on the test host (no native bootstrap),
application SQL/HTTP regression suite including concurrent/repeated activation,
SSH transport scope and key checks, migration 0013 synthetic dump/restore,
TypeScript/Vite build and synthetic browser workflows at 390px/1280px.
API image `rvm-native-activation:20261226` built successfully with openssh-client;
image manifest `f560a992e9f0a6a05fbf0d3bfbe8e45aac9f2449efd3ba89c7b29b8c6ce51743`.

Workspace: `/home/codex/Documents/Codex/2026-12-13/i-want-us-to-proceed-with`.
Local Git SHA: unavailable (extracted workspace, no Git metadata).
Preservation branch: `feature/provisioning-execution-20261225`, candidate path
`candidates/provisioning-execution/`. Previous verified remote SHA:
`960df5ddeb4a489af1acfc8fdb6d2c0cc7f5e2c4`; new SHA recorded after push.
Changed scope: connector PHP, activation API/migration, provisioning frontend,
targeted tests, API Dockerfile and these documents.
Deployment: not deployed; CT125 URL remains `http://10.0.0.78:6050`, not
health-verified in this milestone. No live PBX database or runtime changes.
Next: implement the scoped installer/bundle and enrollment, then isolated
native/telephone acceptance with a verified recovery point. See
`NATIVE-ACTIVATION.md` for configuration, limitations and remaining work.

## Native installer and enrollment payload — 2026-12-26

Full provisioning remains the highest-priority RVM deliverable. Added the
scoped native installer and bundled it through enrollment public-key/source-IP
options. The private key never enters the bundle. Native configuration starts
disabled pending acceptance; existing active configurations and key changes
are refused rather than silently overwritten.

Verified shell syntax, ShellCheck, bundle content and invalid source rejection.
Built and ran `rvm-native-install-test:20261226` without network access: real
user creation, exact sudoers validation, repeat installation, root escalation
denial, extra-argument denial, forced-command rejection and disabled bootstrap
checks all passed. No test PBX/CT125 installation or runtime change occurred.
Manager key creation/mounting, pinned host enrollment, remaining native object
handlers/credentials, isolated restore and live telephone acceptance remain.
