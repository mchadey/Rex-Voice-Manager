# Security Logs staging checkpoint · 2026-12-13

Workspace prototype based on a060cc8. No production or guest deployment. The master execution monitoring MVP gate remains open. Preserve the pinned baseline until the changes can be reviewed against the current full checkout.

## Report

Administrators select an enabled server. GET /api/security-logs/{sid}?hours=24 accepts 1, 24 or 168 hours. It records a request in rex_auth_audit, applies the existing connector checks and returns up to 2,000 newest events. Counts, source rankings and filters operate on that sample. Times are UTC. Only known action and rule names and parsed addresses are displayed. No user agents, extension numbers or raw log lines are returned.

[Event Guard documentation](https://docs.fusionpbx.com/en/latest/status/event_guard.html) and [schema](https://github.com/fusionpbx/fusionpbx/blob/master/app/event_guard/app_config.php) inform the staging contract. Verify installed version, timestamp type, rules and status vocabulary before rollout. Block and unblock actions are historical observations. They give neither the individual attempt count nor the current firewall state. Public addresses may belong to legitimate clients. Correlating individual failures requires a separately approved registration event feed. The report is server-wide and must stay restricted to platform administrators.

## Verification and dependencies

Run bash verify-security.sh from the parent workspace. It streams the modified application into the isolated pinned backend and uses the existing migrations. The fixture replaces remote transport with a read-only PostgreSQL transaction on synthetic tables. 40 HTTP checks passed including two-domain discovery, wrong-domain extension refusal, report permissions, unknown values, normalization, time windows, and truncation. The frontend passed TypeScript and Vite build in rvm-web:security-logs-test. Browser interactions and live TLS remain untested.

Proxmox read-only status confirmed VM 123 on pve4 and LXC 125 on pve1 running. VM agent interface lookup returned HTTP 500 and no configured agent or ipconfig0 was reported. LXC 125 reported 10.0.0.78. Verify roles, credentials reference, endpoint identity and CA before enrollment. Verify the existing restricted reader can select only the necessary fields including log_date, event_guard_log_uuid, ip_address, filter and log_status. Do not broaden permissions automatically.

Remaining release gates include live staging checks, MFA, tenant authorization beyond administrator filters, provisioning and call flow workflows, reporting and recording controls, monitoring, recovery verification and explicit production approval.

## Recovery

No guest, production, firewall or persistent DB change. No backup needed for synthetic fixtures. Containers auto-remove. Discard the isolated workspace changes and test image to revert. Before any data-changing deployment require a verified backup and isolated restore. Withdraw report access and revert to the previous application build if server identity, scope, availability or report correctness fails validation.
