# Foundation operations
Development baseline only. Use the dedicated RVM host, not a FusionPBX host.
## Deploy
Keep /etc/rex-voice-manager/rvm.env mode 600, outside Git. Set RVM_ORIGIN to the exact browser origin. Bind only to trusted interfaces. Install the approved logo at frontend/public/rex-logo.png before building. Run git pull --ff-only, docker compose --env-file /etc/rex-voice-manager/rvm.env config --quiet, then up -d --build. Check ps -a: migrate exits 0, db and api healthy, web running. Never use down -v on the real stack.
## Verify
Run RVM_TEST_URL=http://127.0.0.1:6050 python3 tests/smoke.py (substitute the configured bind address). This does not create users or change records. The CI auth test is ONLY for a fresh disposable stack, never the deployed instance. GitHub Actions builds the stack, tests authentication and restores a dump to a separate database.
## Backup
Run bash scripts/backup.sh. Archive listing and SHA256 are checked/recorded; listing alone is not proof of recoverability. Store encrypted copies off-host. Separately protect the environment file and logo. Keep backups according to your retention policy.
## Recovery rehearsal
Select a verified dump and run sha256sum -c against its sidecar. On the RVM host create a uniquely named empty database (e.g. rex_restore_rehearsal) with createdb -U rex using docker compose exec -T db. Restore with pg_restore -U rex -d rex_restore_rehearsal --exit-on-error via stdin. Check alembic_version, rex_users counts and rex_settings. Do not point the live API at this database. Remove only the rehearsal database after confirming its name. For real recovery stop application traffic, preserve the damaged database, restore into a separate instance and validate before switching. Restored sessions should be revoked before reopening service.
## Security boundaries
HTTP is for trusted development LAN only. HTTPS, MFA, recovery workflow, full RBAC, audit retention, secret rotation and independent security review are pending. Login throttling is global and per username; denial of service is possible. Frontend idle timer is preliminary. No PBX connection is configured. Never connect production PBX systems during foundation tests.
## Dependencies
Direct dependencies are version pinned. Transitive lockfiles and image digest pinning remain pending; current builds are not fully reproducible. Generate and review lockfiles in a controlled build environment before release.
