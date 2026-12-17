# RVM implementation checkpoint · 2026-12-15

Project: Rex Voice Manager. Private repository:
`mchadey/Rex-Voice-Manager`. Active remote branch:
`feature/rvm-consolidation-20261215`, created from verified upstream
`a060cc889955a96ceb76c5466caefd516924cb99`. First pushed candidate
commit: `e8ef4095a1d50240db650f424806e5c2e2021e59`.
Latest pushed branch head: `6c9872ee81317f01e5adb095eff9b9a594948d22`
(`docs: record IVR audit evidence limits`). Voicemail source milestone:
`dfc1937b9faf02daf68bc86e22ad1021e119dd66`. GitHub Actions run
`50047729960` for that milestone passed; run `50052212248` for the IVR
outcome wording change passed.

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


## Call history release integration · 2026-12-17

Wired the MFA-gated, tenant-scoped Call history view into the isolated 6050
release source and regenerated its self-contained local HTML bundle. This is a
prepared release artifact only; it has not been published to CT125. The existing
backend returns 404 for the archive endpoint, and the UI reports that the
archive is unavailable for the selected tenant/PBX configuration.

Verification passed: `npm run build` and `node bundle.mjs` in
`release6050`, followed by `node testing/6050.cjs`. The synthetic browser run
passed responsive layout, tenant scoping, summary/heat-map, and MFA-gated
archive unavailable-state checks. No deployment or live data access occurred.

Current next task: complete the isolated call archive API-to-UI contract with
synthetic fixtures and retain the live backup, TLS, and backend release gates
before any CT125 deployment. The tested 6050 bundle remains local until a
separately authorized release window.


## CT125 backup archive confirmed by owner · 2026-12-17

The owner supplied a Proxmox screenshot of the Recent backups list showing
`vzdump-lxc-125-2026_12_17-04_27_17.tar.zst` on `Proxmox_Nas`, size 1.89 GiB.
This confirms the archive is present in the Proxmox UI. The configured
read-only Proxmox API token lists only ISO/template content on pve1's storages,
so API enumeration cannot independently inspect backup content with its current
permissions. No restore drill has been verified. Before a data-changing
backend deployment, restore the archive to an isolated, unused guest ID and
validate it without attaching production traffic. CT125 still has only SSH and
HTTP 6050 listeners; no HTTPS listener was found. No application, database,
PBX, or guest configuration was changed.


## Call archive pagination acceptance · 2026-12-17

Extended the synthetic 6050 browser coverage to page through a populated
call-history result. It verifies next/previous offsets, the page indicator,
end-of-results behavior, and preservation of the missed-only filter across
pages. `node testing/6050.cjs` passed with the full tenant scoping, summary,
responsive layout, and call-history checks. No live service or PBX was changed.


## Ring-group call-summary route evidence · 2026-12-17

Extended the bounded tenant route directory to include enabled ring-group
extensions as staff routes. This prevents calls routed through an enabled ring
group from being classified as unknown solely because their first destination
is the group extension. Synthetic integration coverage verifies the ring-group
route is resolved for the fixture tenant. `bash verify-build.sh` passed,
including the 501-leg archive, tenant boundaries, grants/rollback and isolated
dump/restore. No PBX CDR rows were read and no live service was changed.


## Ring-group call-summary access gate · 2026-12-17

Call collection route evidence now includes enabled ring-group extensions and
source enrollment verifies the reader can access the exact ring-group columns
used by that query. The repo now contains the narrow test-PBX reader grant and
role-membership rollback scripts. The grant adds only `domain_uuid`,
`ring_group_extension`, and `ring_group_enabled` on `v_ring_groups`; it grants
no write privilege and reads no CDR data.

Verification passed: `bash verify-build.sh`, including the 501-leg synthetic
archive/summary suite, schema and tenant checks, strict TLS/read-only adapter
tests, positive/negative grant assertions, rollback, and isolated database
dump/restore. No PBX CDR rows or live grants were accessed. The reader grant
has not been applied to VM123.


## Read-only forwarding and Follow Me integration · 2026-12-17

Inspected only PostgreSQL catalog metadata for the configured test PBX
VM123 over the RVM adapter's TLS-verified, read-only connection. Confirmed
native `v_extensions`, `v_follow_me`, and `v_follow_me_destinations` fields
and current SELECT privileges; no extension, call, mailbox, or customer rows
were read.

Implemented admin-only, tenant-scoped forwarding inspection at
`/api/extensions/servers/{sid}/{domain}/{extension}/forwarding` and added the
extension-detail UI. The response includes four forward conditions plus
ordered Follow Me destinations, capped at 100. It omits extension passwords,
dial strings, prompts, voicemail data and media. Added a minimal, no-login
reader grant and rollback script; it is staged only and has not been applied to
VM123.

Verification passed: `npm run build` for the isolated frontend and prepared
6050 release, `node bundle.mjs`, `node testing/6050.cjs`, and
`bash verify-build.sh`. Coverage includes synthetic tenant scope, ordering,
secret projection, operator denial, role grant/rollback, 501 call legs, and
isolated dump/restore. Nothing was deployed; no PBX grants or data were changed.


## Voicemail mailbox metadata milestone · 2026-12-17

Added an administrator-only tenant-scoped API at
`/api/voicemails/servers/{sid}/{domain}` and a tenant Voicemail tab. The
view lists mailbox ID, description, enabled state and greeting ID only. It does
not request PINs, message records, audio, transcripts or greeting payloads.
The reader grant script requests only the metadata columns and is staged; it
has not been applied to VM123. No mailbox rows were read from the live PBX.

Verification on Codex Central passed: `bash verify-build.sh`, the isolated
frontend build, the prepared 6050 bundle build and `node testing/6050.cjs`.
Synthetic tests cover tenant isolation, secret exclusion, access denial and
voicemail tab presentation. The feature is pushed on
`feature/rvm-consolidation-20261215` at `dfc1937b9faf02daf68bc86e22ad1021e119dd66`.
GitHub Actions Foundation regression run `50047729960` was still in progress
at checkpoint time. No deployment occurred.

Current next gate: review the workflow result, then continue isolated
PBX Manager/VoIP Audit integration. CT125's owner-confirmed Proxmox backup
archive is `vzdump-lxc-125-2026_12_17-04_27_17.tar.zst` on
`Proxmox_Nas` (1.89 GiB); isolated restore is still unverified. CT125 still
has no HTTPS listener or trusted private certificate, so keep the current
6050 preview on synthetic/test data and do not deploy the backend or enable
call collection. The owner supplied evidence of archive presence; the
read-only Proxmox API token cannot enumerate backup content.


## VoIP Audit outcome wording accuracy · 2026-12-17

The call-summary card previously said “Ended in IVR,” which overstated CDR
evidence: an answered IVR leg without a staff answer does not reveal what the
caller did in the menu, how long they waited, or whether another unclassified
route was attempted. The isolated UI now labels this “IVR answered · no staff
answer” and states the limitation. The JSON contract remains unchanged for
compatibility. This is not a confirmed stuck-in-IVR count; menu/session events
or reliable dwell-time evidence are needed for that classification.

Verification passed: Vite/TypeScript builds for both isolated frontends,
regenerated prepared 6050 bundle, and `node testing/6050.cjs` including an
assertion for the new label and caveat. No CT125 publish, PBX query, reader
grant, or call collection change occurred. Voicemail and call-summary features
remain feature-branch work. Workflow `50047729960` for code commit
`dfc1937b9faf02daf68bc86e22ad1021e119dd66` subsequently completed successfully.
The label change is on `feature/rvm-consolidation-20261215`; the documentation
checkpoint update will record the final branch head. Next isolated task:
inspect allowed PBX catalog metadata for a reliable IVR interaction/event
source before claiming a “stuck in IVR” metric. Keep CT125 unchanged.


## Test PBX IVR event-source metadata review · 2026-12-17

Used the configured RVM test-PBX connector to inspect only PostgreSQL
catalog metadata on VM123 (10.0.0.9), with TLS peer verification and a
read-only transaction. No CDR, IVR interaction, customer, mailbox, or other
application rows were selected. Among public relations matching IVR/menu/event/
call/CDR names, the catalog exposed only `v_ivr_menu_options`,
`v_ivr_menus`, and `v_xml_cdr`. IVR options contain configured digits and
actions, not caller selections. The schema exposes call timestamps and leg
link identifiers, but no IVR session, keypress, timeout event, or dwell-time
relation/columns in the public schema.

Conclusion: the current test-PBX CDR source cannot support a verified
“stuck in IVR” metric. The UI retains the precise “IVR answered · no staff
answer” bucket and its limitation. No PBX logging/configuration was changed,
no reader grant was added, and no call collection was enabled. The latest
call-summary wording code is on the feature branch; local builds and 6050
browser checks passed, and GitHub regression run `50052212248` passed. The
current documentation checkpoint run `50052464229` also passed.

Next task: identify an approved test-only FreeSWITCH event capture source and
correlation design, then request the minimum test-PBX configuration permission
if required. In parallel, continue read-only PBX inventory integration. CT125
remains unchanged; its recovery restore and trusted HTTPS gate still block any
backend deployment.


## Test PBX event-socket reachability check · 2026-12-17

From CT125's RVM API container, a TCP connect-and-close probe to the test PBX
VM123 at `10.0.0.9:8021` returned `connect_ex=11` (not reachable). No Event
Socket authentication, commands, or reads were attempted. This result does not
distinguish a closed listener from a network ACL. No firewall or PBX setting
was changed.

To implement real-time IVR interaction evidence, an authorized VM123 PBX
administrator must first provide an isolated test-only event source reachable
from an approved collector, with event-only credentials and a protected
transport. Prefer a local PBX-side subscriber that forwards minimized,
tenant-scoped event fields over verified TLS; do not expose an unauthenticated
or plaintext ESL listener to the LAN. The collector must correlate event IDs
to tenant-scoped CDR legs and discard caller identifiers and media. Until that
exists, keep the UI's conservative CDR label and do not report a stuck-in-IVR
count. CT125 remains unchanged.


## 2E.7 customer business hierarchy · 2026-12-17

The customer workspace now resolves `domain_parent_uuid` into readable,
PBX-scoped business breadcrumbs. Hierarchy names are included in search and
shown in customer details. Missing parents, cycles, and paths deeper than 32
levels are reported safely; parent identity never crosses PBX server scope.
No customer data was queried live; the browser checks use synthetic fixtures.

Verification passed: TypeScript/Vite builds for the integration and prepared
6050 frontends, prepared bundle generation, and `node testing/6050.cjs`. The
browser suite checks nested hierarchy, parent-name search, business-parent
detail, missing-parent and cyclic-parent behavior. Source commit:
`24e33a3ad57b0d899e7c2d9444cb74b393e90383`; regression-test commit:
`4bb3954f8a06e3c867d2b64b66fb055e2a9e76f6`. No preview deployment or PBX
change occurred. Continue the remaining read-only 2E.7 workspace/navigation
review; CT125 recovery restore and TLS/backend-publisher gates still block
deployment. IVR event-source work remains deferred as requested.


## 2E.5/6 Canadian holiday closure presets · 2026-12-17

Expanded the local business-hours draft with optional Ontario public-holiday
and federal general-holiday calendars. Dates are calculated for a selected
year, duplicate dates are skipped, and added closures remain part of the
exportable draft. The jurisdiction starts unselected. The UI states that
substitute days and tenant-specific dates are not inferred. Ontario and federal
official source links are included; other provinces/territories can still use
manual closure dates. No schedule write API, PBX change or migration was added.

Verification passed: Vite/TypeScript builds for both integration and prepared
6050 frontends, prepared bundle generation, and `node testing/6050.cjs`. Browser
coverage checks Ontario 2027 Family Day, Ontario's Sunday Canada Day adjustment
in 2029, federal Truth and Reconciliation Day, draft export, deduplication,
closure override and existing overnight/overlap behavior. Source change:
`0bce954cb40fa826835cd5e59b222acdf86213a2`; browser test:
`c2094ae1fe941a6276e62c51f64a3f3b2afcdfd2`. No deployment occurred.
Continue with routing navigation and schedule relationship review; IVR event
capture remains deferred. CT125 backup restore and trusted HTTPS/backend
publisher remain deployment blockers.


## 2E.7 routing-audit navigation · 2026-12-17

Added read-only actions on customer routing-audit findings to open tenant-scoped Inbound Destinations, Ring Groups, or IVRs with the reported number or item name prefilled in search. PBX server and customer domain remain scoped. Both frontend TypeScript/Vite builds and the 6050 synthetic browser suite passed, including the three navigation paths and 320–1440 px responsive layouts. No live PBX or CT125 action was performed; this milestone was not deployed. Next: continue the isolated workspace and schedule relationship review. Live IVR access troubleshooting remains deferred at the owner’s request.


## 2E.5/6 business-hours draft route references · 2026-12-17

The hours draft can include selected inbound destination UUIDs and numbers as planning references. Destination discovery is limited to the exact selected PBX server and tenant; a mismatched response is rejected. The interface states that it does not inspect existing schedule conditions or change routing. Both TypeScript/Vite builds, prepared bundle generation, and the 6050 browser suite passed, including tenant-scope rejection and export validation. No live PBX or CT125 operation was performed. Continue the isolated implementation; IVR connectivity troubleshooting remains deferred at the owner’s request.


### Checkpoint synchronization · 2026-12-17

The business-hours draft route-reference source updates were pushed across commits `e8f58da215aa93bcb98e6b9e3f269212acff2cb1` through `c8403f62fb92b0ae4f9e8e39edc82631fa4f90be`; the synthetic browser regression was pushed as `2140d580016c16212faff50c2fb6c91b3a239779`. README and roadmap-reference updates were also pushed. GitHub Foundation regression run `50122450257` completed successfully. The integration and prepared 6050 builds, bundle generation, and `node testing/6050.cjs` passed. No CT125 deployment or live PBX query occurred.
