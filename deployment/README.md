# Bounded call collector schedule

`rvm-call-collector.service` runs one bounded pass inside the RVM API
container. `rvm-call-collector.timer` triggers it every five minutes. These
files are templates only and are not installed or enabled on CT125.

Before installation, verify a CT125 recovery point and isolated restore,
the running API migration head 0007, the exact root-owned RVM environment
file and Compose project, the test-PBX TLS reader and source schema, and
that only the approved test tenant is enrolled. Keep sensitive CDR data off
the current HTTP development origin. Validate the service manually before
enabling its timer. Inspect its sanitized pass counts and the tenant summary
API after a complete collection window.

Install using a separately authorized CT125 root deployment procedure.
The existing `rvm-publish` helper is for the web page and cannot install
systemd units, run migrations or access Docker for this purpose. To stop
collection, disable and stop the timer, then disable its source enrollment.
Retain the archived database and verified backup during rollback; do not
drop call tables. The service runs no source when all sources are disabled.
