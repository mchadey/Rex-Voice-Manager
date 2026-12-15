# RVM implementation checkpoint · 2026-12-15

Project: Rex Voice Manager. Private repository:
`mchadey/Rex-Voice-Manager`. Active remote branch:
`feature/rvm-consolidation-20261215`, created from verified upstream
`a060cc889955a96ceb76c5466caefd516924cb99`. First pushed candidate
commit: `e8ef4095a1d50240db650f424806e5c2e2021e59`.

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
