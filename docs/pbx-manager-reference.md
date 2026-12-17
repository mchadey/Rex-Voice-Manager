# Standalone PBX Manager reference

HT-PBX-Manager is a living functional reference, not a runtime dependency. Before each RVM phase, inspect current upstream branches and relevant diffs, record reviewed commit SHAs, classify changes as adopt/adapt/defer/reject, and add regression coverage. Never modify the reference repository or production PBX systems as part of RVM work. Preserve RVM's separate architecture, credentials, branding, database and deployment. Uncommitted local changes require user-provided diffs or a pushed branch.

## Baseline review (2026-11-30)

Commit-history review only; implementation parity and runtime behavior not verified.

- feature/ui-modernization: c251b60a16ed6ecebe9574565e56bf989fa5222b
- feature/tenant-management: 8d54a069d6117d869e7825aec14a547a31980910
- feature/demo-live-provisioning and feature/unified-customer-portal: a349a69ee359c3e9b39b0357e052fd52e1c55383
- feature/pbx-connector-onboarding: 9e253799d009c505515f3cf0dd90da2a5e543436

## Roadmap additions

- 2D follow-up: read-only extension forwarding and Follow Me discovery; inspect native schema and grants first.
- 2E.2: review typed routing references, consolidated IVR editors, nested menus and destination validation before implementation.
- 2E.5/6: native Canadian holiday presets, protected schedule rules, native ordering and routing relationships.
- 2E.7: business-name hierarchy, customer workspace and routing navigation. Retain disabled-domain visibility in RVM unless a deliberate product decision changes it.
- 2G: regression tests, tenant isolation and connector privilege/firewall review.
- 3: validated Excel/JSON draft import, leading zeros, bounded uploads, forwarding and Follow Me conflict validation, revision checks, voicemail delivery, approved native greeting registration/recovery, scoped writer/editor and preflight.
- 4: separate member branches in call-flow diagrams.
- 6/7: connector onboarding dry-run, rollback and firewall safeguards.

All Phase 2 discovery remains read-only. Do not introduce write access early merely to match upstream. Existing accepted functionality must be regression-tested after adaptations. Review actual code and native schema before implementing each item; commit messages alone are not sufficient evidence of correctness.

## Phase 2E.2 review

Reviewed upstream c251b60 branch head and diffs 62214725 (combined editors), 808b7470 (route labels and tests), fe632e2f (typed draft references). Adapted combined read-only detail, tenant-local typed route resolution, repeat and voicemail distinction, regression tests. Raw arbitrary route parameters withheld from API. No write functionality imported. Native populated-data compatibility remains pending.


## 2E.6A read-only forwarding and Follow Me · 2026-12-17

Inspected public PostgreSQL catalog metadata on test PBX VM123 through the
configured TLS-verified, read-only adapter. Verified native extension
forwarding columns and the `v_follow_me` / `v_follow_me_destinations` views;
no extension or destination rows were read. Adapted a tenant-scoped detail
endpoint and extension UI using only forwarding flags/destinations and ordered
Follow Me destination metadata. Passwords, dial strings, prompts, voicemail
content and greeting payloads are excluded. The least-privilege test reader
SQL is staged but has not been applied. Synthetic integration and browser
coverage passed.


## 2E.6C VoIP Audit outcome evidence · 2026-12-17

The tenant call-summary UI uses the term “IVR answered · no staff answer” for
an answered IVR leg without an answered staff leg in the archived CDRs. It does
not claim that the caller was stuck: CDR data contains no IVR key presses or
reliable menu dwell time. A stuck-in-IVR metric needs a validated event or
session source and tenant-safe correlation before implementation. Preserve the
existing API field during this UI-only wording correction.


## Test PBX IVR event-source check · 2026-12-17

A TLS-verified read-only catalog inspection of test PBX VM123 found native
IVR menu/options configuration and CDR leg metadata, but no public IVR session
or caller-input event relation. Configured menu digits are not evidence of the
caller’s selection. Do not classify a call as stuck in a menu from CDRs alone;
a separate, test-only event source and validated call/tenant correlation are
required. No PBX configuration was changed.


## Event-socket access gate · 2026-12-17

A connect-and-close probe from CT125 to test PBX VM123 `10.0.0.9:8021` was
not reachable (`connect_ex=11`); listener state versus ACL is not known. No
PBX or firewall change was made. Any future test event source must use an
approved, event-only scope and protected transport. A PBX-local subscriber
forwarding minimized event fields over verified TLS is preferred to exposing
ESL on the LAN. No “stuck in IVR” count until event/tenant/CDR correlation is
validated.


## 2E.7 customer hierarchy review · 2026-12-17

Adapted the native `domain_parent_uuid` relation as read-only, PBX-scoped
business breadcrumbs in the customer workspace. Parent names participate in
search. Missing parents, cycles and excessive depth are bounded and visible.
Synthetic browser regression coverage passed; no live tenant data was queried.


## 2E.5/6 schedule holiday draft presets · 2026-12-17

Added optional Ontario and federal holiday date suggestions to the local
business-hours draft. The jurisdiction is explicit, the dates are reviewable,
and substitute days are not inferred. No native schedule writes or PBX changes
were introduced. References: [Ontario public holidays](https://www.ontario.ca/document/your-guide-employment-standards-act-0/public-holidays)
and [federal general holidays](https://www.canada.ca/en/services/jobs/workplace/federal-labour-standards/vacations-holidays.html).


RVM adapts the 2E.5/6 schedule relationship as an explicit draft association: the operator may select inbound destinations for the schedule export. This does not assert a current PBX association and does not inspect or change native time conditions. Preserve this boundary until a separately reviewed read-only native schedule adapter exists.
