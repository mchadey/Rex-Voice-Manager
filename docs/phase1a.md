# Phase 1A deployment

Development only. No authentication or PBX connectivity yet. Restrict access to trusted management clients. Do not expose to the internet.

Create /etc/rex-voice-manager/rvm.env with mode 600 and POSTGRES_PASSWORD (random hex), RVM_BIND_IP and RVM_PORT. Use docker compose --env-file /etc/rex-voice-manager/rvm.env up -d --build. Check docker compose ps -a, migration logs and /api/health/ready. The migration container should exit successfully. Never use down -v unless intentionally deleting data.

The official logo asset and full branding are pending Phase 1C. Dependency lockfile, CI and security review remain pending.
