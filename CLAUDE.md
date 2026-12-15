# CLAUDE.md — Rex Voice Manager (RVM)

Developer and coding-agent handoff. Verified against development branch at `20c1224a8d44c8cd01203a77b169c112f4e02b1b` and project conversation through 2026-12-03. Update this document when scope, commands or acceptance status changes. Repository code and verified native schemas take precedence over stale documentation.

## 1. Project overview & goals

RVM is an independent, commercially distributable multi-tenant FusionPBX management product combining **PBX Manager and embedded VoIP Audit**. It is not a wrapper around two separately deployed applications. Goals: discover and administer PBX environments, provision customers, visualize call flows, collect/deduplicate CDRs, manage recordings and reporting, and provide tenant-scoped supervisor dashboards. Hadey Connect is a separate communications client; voice traffic must continue independently of RVM.

Support standalone and eventually HA deployments, remote PBX connectivity through verified HTTPS and outbound agents, automated installation/onboarding, signed upgrades and disaster recovery. Keep the current build on track; defer actual failover infrastructure to its scheduled phase. No claim of zero vulnerabilities or guaranteed uptime.

Reference project: `mchadey/HT-PBX-Manager` is a living functional reference only. Review latest relevant branches and actual diffs before each phase; record SHAs and adopt/adapt/defer/reject decisions in `docs/pbx-manager-reference.md`. Never modify that repo as part of RVM work. VoIP Audit is to be embedded, not required as an external service.

## 2. Tech stack & dependencies

- Backend: Python 3.12 slim, FastAPI 0.115.12, Uvicorn 0.34.2, SQLAlchemy 2.0.40, Alembic 1.15.2, psycopg[binary] 3.2.6, argon2-cffi 23.1.0, cryptography 46.0.5. Pydantic is used through FastAPI.
- Frontend: Node 22 build image, React/react-dom 19.1.0, TypeScript 5.8.3, Vite 6.3.5, lucide-react 0.468.0, Open Sans and Plus Jakarta Sans fontsource 5.2.5; React type packages 19.1.2. Nginx stable-alpine serves SPA and proxies API.
- Local application database: PostgreSQL 17 (postgres:17-trixie), database/user rex, named volume rex_db. Separate remote FusionPBX database, PostgreSQL 18.6 on test host (user-reported), FreeSWITCH 1.10.13-dev, PHP 8.2.33, Debian 13.
- Docker Compose; test host reports Docker 29.10.1 and Compose 5.8.1. GitHub Actions foundation workflow. Python unittest/standard-library smoke tests. No frontend test framework or npm lockfile currently tracked.

## 3. Architecture & directory structure

```
compose.yaml                         db, migrate, api, web
.env.example                         partial environment template
backend/
  Dockerfile, requirements.txt, alembic.ini
  app/
    main.py                          FastAPI routers, health, info, no-store
    db.py                            local SQLAlchemy engine
    auth.py                          setup/login/session/origin guard/audit
    pbx.py                           admin dependency and connectivity probe
    pbx_registry.py                  encrypted credentials, server revisions
    connectors.py                    operation-level connector contract
    postgres_adapter.py              bounded read-only native discovery
    customers.py, extensions.py      authenticated inventory routes
    ring_groups.py, ivrs.py          authenticated tenant-scoped routes
    gateways.py                      gateway inventory route
    routing.py                       typed destination resolution
    gateway_safety.py                proxy address redaction
  migrations/versions/              0001_settings, 0002_auth, 0003_pbx_servers
frontend/
  Dockerfile, nginx.conf, index.html, package.json, tsconfig.json
  src/
    main.tsx, style.css              app shell, auth, navigation, themes
    PbxServers.tsx, Customers.tsx, Extensions.tsx
    RingGroups.tsx, IVRs.tsx, Gateways.tsx
  public/                            local deployment logo/favicon (not tracked)
scripts/backup.sh
tests/                              smoke.py, auth_integration.py,
                                    test_routing.py, test_connectors.py,
                                    test_gateway_safety.py
docs/                               architecture-roadmap.md,
                                    pbx-manager-reference.md, phase1a/b/d.md
.github/workflows/foundation.yml
```

Browser -> Nginx :8080 (host :6050 by default) -> FastAPI :8000 -> local DB and approved remote PBX. Migration service runs alembic upgrade head before API. DB and API have no published host ports. API container runs as non-root UID 10001.

Discovery routers authenticate admin, load registry row, call explicit connector operation, then recheck enabled/revision. PostgreSQL adapter uses verified TLS, dedicated reader, repeatable-read snapshot, bounded queries and parameterized tenant predicates. Registry probe remains PostgreSQL-specific. Do not expose arbitrary SQL or commands. Future transports must implement validated operation schemas; no HTTPS agent exists yet.

Identity currently uses server ID + domain UUID and native resource UUID. Future cluster ID must distinguish logical PBX from physical nodes before CDR ingestion; replicated tenants/CDRs must not be double-counted. Preserve call-leg identity. HA controller independent of RVM, fencing before promotion, no automatic failback without resync.

## 4. Environment & build commands

Active development branch: `feature/phase2-pbx-integration`. Work on that branch unless explicitly directed otherwise; do not merge main or force push. Dedicated app LXC `10.0.0.78`, checkout `/opt/rex-voice-manager`; test FusionPBX `10.0.0.9`. **Never access or change PBXs 10.0.0.6 or 10.0.0.7.** Verify hostname and IP before executing any host commands. No direct server access assumed.

Deployment environment file: `/etc/rex-voice-manager/rvm.env` (root-restricted mode 600). No actual secrets belong in Git, this file, logs, screenshots or chat.

| Variable | Requirement |
|---|---|
| POSTGRES_PASSWORD | Required local DB secret |
| RVM_SETUP_TOKEN | Required initial admin setup secret |
| RVM_ORIGIN | Required exact browser origin; test http://10.0.0.78:6050 |
| RVM_PBX_ENCRYPTION_KEY | Required for registry use; Fernet key, preserve securely across upgrades/restores |
| RVM_PBX_ALLOWED_IPS | Required for PBX access; comma-separated approved IPs; test only 10.0.0.9 |
| RVM_BIND_IP | Optional, default 127.0.0.1; test deployment 10.0.0.78 |
| RVM_PORT | Optional, default 6050 |
| RVM_ENV_FILE | Optional backup script override |
| RVM_BACKUP_DIR | Optional, default /var/backups/rex-voice-manager |
| RVM_TEST_URL | Optional smoke-test base URL |
| RVM_DISPOSABLE_TEST | Set yes only in disposable auth integration environment |
| COMPOSE_PROJECT_NAME | Optional Compose isolation; CI uses rex-ci |

.env.example currently omits the two PBX variables; compose.yaml is authoritative. Remote DB account is rvm_reader, database fusionpbx, port 5432; password and trusted certificate supplied through registry, not env. Do not regenerate encryption key casually. Public HTTPS deferred until final deployment, but never expose current HTTP test UI publicly or send production credentials over it. Remote connector TLS is mandatory before internet use.

On RVM LXC only:
```bash
hostname
hostname -I
cd /opt/rex-voice-manager
git status --short
git pull --ff-only origin feature/phase2-pbx-integration
bash scripts/backup.sh
docker compose --env-file /etc/rex-voice-manager/rvm.env config --quiet
docker compose --env-file /etc/rex-voice-manager/rvm.env up -d --build
docker compose --env-file /etc/rex-voice-manager/rvm.env ps -a
docker compose --env-file /etc/rex-voice-manager/rvm.env logs --tail=50 api
RVM_TEST_URL=http://10.0.0.78:6050 python3 tests/smoke.py
python3 tests/test_routing.py -v
python3 tests/test_gateway_safety.py -v
docker compose --env-file /etc/rex-voice-manager/rvm.env run --rm --no-deps \
  -v "$PWD/tests/test_connectors.py:/tmp/test_connectors.py:ro" \
  -e PYTHONPATH=/app api python /tmp/test_connectors.py -v
```
Frontend build: from frontend, npm install then npm run build (tsc --noEmit && vite build). Do not run destructive cleanup on deployed checkout. Never docker compose down -v outside explicitly disposable CI. If nginx retains stale API IP after recreation, inspect and restart web if needed. Backup script creates restricted pg_dump archive, checks listing and SHA256; does not encrypt archive or back up encryption key. Keep key and recovery materials separately protected; test restoration.

## 5. Coding conventions & rules

- Security is a release gate every phase. Fail closed; no broad grants, insecure TLS fallback, arbitrary SQL/ESL/remote command APIs, public PostgreSQL or credential logging. Inspect native schema first; request only explicit column SELECT grants. No Phase 2 PBX writes. Never execute discovered dialplan content.
- All inventory endpoints use admin dependency today; future tenant roles require server-side authorization and negative isolation tests, not UI filtering. Parameterize SQL, use explicit projections, tenant UUID predicates and composite identities. Preserve unknown/ambiguous/cross-domain states; never guess routing or live status. Keep disabled records visible where appropriate. Bound results, expose truncation and partial failure, reject stale registry revisions.
- Keep API contracts stable; new discovery belongs in connector operations and adapter, not direct DB access from routes. Future API/agent enrollment needs mTLS, revocation, replay protection, SSRF defenses and typed response validation. No new transport enabled until implemented and tested.
- Auth: Argon2 password hashing, hashed session tokens, HttpOnly/SameSite strict cookies (Secure only with HTTPS origin), exact Origin checks for mutations, 15-minute idle/12-hour absolute expiry, login throttling. Preserve no-store API headers. Do not claim MFA or full RBAC is implemented.
- Use Python modules and FastAPI routers consistent with existing style; React functional components, TypeScript types, existing CSS variables and responsive layouts. Use generation guards for asynchronous inventory refresh; handle 401 and errors, distinguish unavailable from empty, do not render raw HTML. No unnecessary dependencies.
- Official Rex logo and favicon are local untracked deployment assets at frontend/public/rex-logo.png and rex-favicon.png. Do not replace, delete or git clean them. Preserve light/dark/system, default light login, responsive sidebar. Brand navy #05214B, blue #078CF0, cyan #16B9F3, slate #40536B, light #F5F7FA, dark #0B1220; Plus Jakarta Sans headings/Open Sans body.
- Review current files before edits, small focused commits, regression and negative tests, disclose unverified runtime behavior. No production deployment without explicit approval. Backup before rebuild. Avoid claiming tests ran when only code was inspected.
- Future provisioning: dry run, approval, revision/conflict checks, scoped writer, audit, rollback; validate bounded XLSX/JSON imports and preserve leading zeros. Customer PDF edition hides internal IVR/time-condition/ring-group numbers; internal edition retains them; landscape export and regression tests.

## 6. Current status & recent changes

Version 0.1.0-alpha; /api/info phase 2E.3; migration head 0003. README still describes initial charter and is stale. User-reported acceptance: Phase 1 foundation complete; 2A secure connector, 2B registry, 2C customers, 2D extensions, 2E.1 ring groups, 2E.2 IVRs, 2E.2A connector abstraction, 2E.3 gateways complete. **419/419 cumulative reported acceptance checks**, including 41 in 2E.2A and 60 in 2E.3. These are user-reported checklist results, not independent security certification.

Recent commits:
- 456e6a9: phase 2E.2A marker; operation-level connector abstraction and repeatable-read discovery, six connector tests.
- faafac7: architecture roadmap, embedded audit and deferred HA.
- dc13049 / 096007a / ec31c7c / 90090a5 / a95c4dc: proxy sanitizer, gateway adapter/contract/router and phase marker.
- cba789d / de145e4 / 4513ec1: gateway workspace, sidebar and customer tab.
- 20c1224: ten proxy safety tests, latest implementation commit at inspection.

Gateway reader has 14 explicit columns after user-confirmed grants; password, username, auth_username, contact_params and write access denied. Gateway config status is not live registration. Unassigned does not imply shared. Provider identification and shared routing relationships pending. Current tests: routing 10, connector 6, gateway safety 10, all reported passed. CI currently runs foundation smoke/auth/backup restore, not these three newer suites. CI restore assertion is hardcoded to migration 0003.

Known gaps: multi-server acceptance outstanding; IVR cycle detection covers configured menu options, not all automatic exit/parent paths; greeting audio verification pending. Proxy redaction cannot guarantee free-text descriptions contain no secrets. FastAPI validation error secret redaction, frontend idle timer behavior, broader firewall exclusivity (existing VPN rule), dependency/image scanning, encrypted backups, full tenant RBAC and CI expansion need review. No live gateway monitoring, CDR ingestion, remote agent, installer or HA implemented. No public exposure yet.

## 7. Immediate next steps

### 2026-12-15 verified addendum

The historical phase 2E.4 notes below describe the upstream branch at its
last GitHub commit. The isolated candidate now implements inbound destination
inspection, tenant routing audit, local business-hours drafts and the 0007
call-summary archive API. The 6050 UI includes the Call summary tab, while the
running CT125 backend remains at 0003. No live CDR collector or migration was
enabled. Test PBX `rvm_reader` now inherits a narrow CDR column grant through
the no-login `rvm_call_reader` role. The confirmed source types are
`bridge_uuid text` and `duration numeric`; the collector validates them.

Apply the owner policy at
`/opt/hadey/infrastructure/docs/DEVELOPMENT-EXECUTION-POLICY.md` and the
assigned port at `/opt/hadey/infrastructure/docs/PORT-REGISTRY.md`. Direct
private HTTP is allowed for isolated synthetic development, while production
HTTPS and sensitive-data transport controls remain intact. Commit and push
tested candidate changes to a separate feature branch; do not overwrite the
upstream phase 2 branch. The current Codex Central integration workspace is
an extracted source tree without `.git`; verify remote branch and file SHAs
before publishing. Keep `node_modules`, `dist`, credentials and customer data
out of Git.

The next gated RVM deployment needs a CT125 backup with isolated restore and
a separately scoped backend publisher. The browser publisher cannot install
API modules or run migrations. Continue unblocked Stage B and C development
in the isolated candidate while these runtime permissions are resolved.

### Historical phase 2 handoff

**Phase 2E.4 — Inbound destinations and DID discovery.** User has accepted 2E.3. Await read-only native schema inspection output from test PBX 10.0.0.9 for v_destinations, v_dialplans, v_dialplan_details, related time-condition tables, current reader permissions and counts. Do not guess column names or grant broad access. No 2E.4 code committed yet.

After schema verification: inspect latest HT-PBX-Manager relevant diffs (last reviewed summaries head e3dec8321c5f00597c1c9336d88062a8815fa36b), implement explicit minimal grants and bounded connector operation, admin route, multi-server DID inventory and customer tab. Resolve native routing to extension/ring group/IVR/voicemail and time condition only when verified; flag unknown/ambiguous/cross-domain and duplicate DIDs within appropriate scope. No raw dialplan scripts or execution. Add regression/security tests, deploy only to test environment, request acceptance before advancing.

Remaining sequence:
- 2E.5 business hours/holidays; 2E.6 dialplan relationships; 2E.6A forwarding/Follow Me; 2E.6B voicemail/greetings; 2E.7 unified workspace; 2E.8 security/integration; 2E.9 HTTPS/outbound connector.
- 2F live monitoring; 2G multi-server acceptance and logical cluster identity.
- 3 provisioning; 4 visual call flows; 5 automation and embedded VoIP Audit (CDR deduplication, recordings, tenant supervisor reporting).
- 6 advanced security, app HA and independent PBX failover integration; 7 installer, signed upgrades/rollback, commercial readiness and DR; 8 final HTTPS deployment.

Keep roadmap details in docs/architecture-roadmap.md. Do not divert current discovery work into implementing failover. Preserve all previously accepted functionality.
