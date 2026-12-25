# Reviewed provisioning candidate

This preserves the tested Codex Central source without replacing the older application at the repository root. It is not a deployment or a claim of complete PBX provisioning.

Implemented: migration 0012, revision-pinned change review, durable single-attempt execution, no direct-write approval bypass, explicit uncertain/pending-activation outcomes, and structured provisioning forms.

Validation on Codex Central: `bash verify-build.sh` passed with disposable PostgreSQL 17, nine adapter tests, nine writer SQL object types, concurrent and repeated execution, unknown outcomes, revision changes, application regressions, and migration/restore checks. `cd build/rvm-frontend-next && npm run build` passed. `node testing/provisioning.cjs` passed at 390 and 1280 pixels using synthetic API responses.

The backend harness uses the existing local image `rvm:staging-pinned-a060cc8`, Docker, and sudo configured on Codex Central. The browser harness requires Playwright and the documented local Chromium path. These are not portable CI prerequisites yet. No live PBX writes, production changes or application deployment occurred.

Native configuration generation/cache activation, protected SIP/voicemail credential workflows, full native PBX object semantics, and acceptance against an isolated PBX restore remain incomplete. The application explicitly reports activation pending after a database write. Do not promote to production.

Native source read access is blocked on VM123. An exact-file source-read grant installer is in delivery/enable-native-source-review.sh and staged at /home/hadey-stage/enable-native-source-review-20261225.sh on the test PBX. It does not grant runtime commands or unrestricted sudo.

See build/docs/IMPLEMENTATION-STATUS.md and build/docs/pbx-connector-provisioning.md. Preview URL remains http://10.0.0.78:6050; this candidate has not changed it.
