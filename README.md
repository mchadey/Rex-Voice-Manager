# Rex Voice Manager

Standalone voice infrastructure management application.

## Development scope

Dedicated application LXC: 10.0.0.78. Dedicated FusionPBX test server: 10.0.0.9. Other PBX systems are out of scope. No PBX connectivity or writes in Phase 1.

## Phase 1 acceptance criteria

- Docker Compose with independent PostgreSQL and application health checks.
- Secure first administrator setup, password hashing, session management and authenticated dashboard.
- React/TypeScript frontend and FastAPI backend with database migrations.
- Official supplied Rex logo, responsive navigation, light and dark themes.
- No default credentials, committed secrets or publicly exposed database.
- Automated tests and installation documentation.

## Current development status · 2026-12-15

The tested isolated candidate includes the PBX registry and discovery UI,
inbound routing inspection, MFA enrollment and staff review, a tenant-opt-in
call-leg archive, and a tenant call-summary API. The API migrations reach 0007.
The summary correlates linked CDR legs and separates answered extensions,
IVR answered without a staff answer, unattended routes and unknown outcomes.
CDR data alone cannot establish that a caller was stuck in the IVR. Synthetic database and
browser checks pass. The candidate backend is not deployed on CT125.

The private staging UI is available at http://10.0.0.78:6050/ on the trusted
LAN or approved VPN. It displays the Call summary tab, but the live backend
does not yet serve call metrics. CT125 currently runs the 0003 backend and its
web publisher can update only the page. The test PBX at 10.0.0.9 has the
dedicated read-only call-reader grant. Call collection remains disabled.
Extension details now include read-only call-forwarding and Follow Me inspection. The isolated UI has synthetic browser coverage. It selects only the verified routing fields; mailbox secrets and message/greeting payloads are not returned.
The tenant Voicemail tab now lists mailbox ID, description, enabled state and greeting ID in the isolated candidate. PINs, messages, audio, transcripts and greeting payloads are excluded. Customer discovery also shows PBX-scoped business hierarchy breadcrumbs from the domain parent links. The local business-hours draft offers reviewed Ontario and federal holiday date presets; substitute days are not inferred. These additions are not deployed; the voicemail reader grant remains staged.

The Call summary page also includes the isolated tenant-enrollment workflow,
which requires administrator MFA and starts collection paused. The live 0003
backend does not expose the enrollment API, so this control reports as
unavailable. Do not treat the isolated API as live or submit credentials over
the HTTP preview.

See [CLAUDE.md](CLAUDE.md) for development conventions and the Codex Central
`/opt/hadey/infrastructure/docs/DEVELOPMENT-EXECUTION-POLICY.md` for the owner
policy. The assigned staging port is recorded in Codex Central's
`PORT-REGISTRY.md`.
The [implementation checkpoint](docs/IMPLEMENTATION-STATUS.md) records the
current feature branch, validation, live preview and blockers.

Build the frontend with `cd frontend && npm ci && npm run build`. The isolated
backend and migration checks are run from the Codex Central integration
workspace with `bash verify-build.sh`; they use a disposable PostgreSQL 17
database and synthetic CDRs. Do not import customer CDRs into that workspace.

Promotion requires a verified CT125 recovery point and isolated restore, a
scoped backend deployment path, and tenant source validation. Sensitive call
data must not be exposed over the current development HTTP origin. Roll back
the 6050 page using the scoped `rvm-publish rollback` command on CT125; the
candidate backend can be discarded because it has not been deployed.


Customer routing-audit findings open the matching tenant-scoped inbound, ring-group, or IVR list with the audited item prefilled in search. This navigation is read-only and does not change PBX configuration.


Business-hours exports can include selected inbound destination references for review planning. The schedule and route association remain a local draft; the app does not read native time conditions or write PBX configuration.
