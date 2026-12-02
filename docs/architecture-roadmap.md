# RVM architecture and release gates

RVM is one standalone product combining PBX Manager and VoIP Audit. Hadey Connect remains a separate client; voice traffic must not depend on RVM. No production PBX changes during development.

## Phase 2E.2A
Operation-level connector contract with PostgreSQL adapter; preserve existing API shapes, tenant predicates, limits and admin authorization. Reject unsupported transports; no generic SQL or remote command endpoint. Existing registry remains PostgreSQL-only. No new privileges or migration. Future adapters must implement the same operations and validated response schemas.

## Roadmap
- 2E.3–2E.8: continue gateway, DID, schedule, dialplan, forwarding, voicemail and unified inventory discovery using the contract.
- 2E.9: versioned HTTPS and outbound agent enrollment, scoped credentials, mutual TLS, revocation, replay protection, SSRF prevention, capability negotiation and compatibility tests.
- 2F/2G: live monitoring, multi-server isolation and integration acceptance. Logical cluster identity separate from physical node identity before reporting ingestion.
- 3–5: provisioning, visual flows and automation. Embedded audit ingestion, CDR deduplication by cluster and stable call-leg identity, tenant-scoped reports, recordings and supervisor access. Customer-facing PDF exports must omit internal routing identifiers; internal edition retains them.
- 6: advanced security, HA-ready app replicas, shared sessions, durable jobs, fencing, independent PBX failover controller integration and monitoring. No automatic promotion without proven fencing. Hadey Connect must retain independent SIP service.
- 7: signed installer, automated least-privilege onboarding, signed upgrades, compatible migrations, rollback, encrypted backups and disaster recovery drills.
- 8: public HTTPS deployment; remote connections require verified TLS before public use regardless of phase.

## Security gates
Explicit authorization and tenant isolation, bounded inputs and outputs, parameterized queries, secret redaction, least privilege, dependency and image scanning, regression and negative tests, backup restoration and release review. Critical unresolved findings block release. No guarantee of zero vulnerabilities or downtime. HA and installer are not yet implemented.

## Upstream reference
HT-PBX-Manager feature/ui-modernization head e3dec8321c5f00597c1c9336d88062a8815fa36b: latest visible commit summaries concern customer/internal PDF editions and landscape export regression tests. Defer implementation to visual flows/reporting; no connector-specific change identified in the five latest summaries. Full diff review remains required before adopting export code.
