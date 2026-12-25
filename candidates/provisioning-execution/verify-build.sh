#!/bin/bash
set -euo pipefail
source_dir="$PWD/build"
docker_local() { sudo -n docker --host=unix:///var/run/docker.sock "$@"; }
limits=(--pull never --rm --read-only --cap-drop ALL --security-opt no-new-privileges --memory 384m --cpus 1 --pids-limit 80 --tmpfs /tmp:size=32m)
export POSTGRES_PASSWORD=$(openssl rand -hex 24)
db=$(docker_local run -d "${limits[@]}" --network none --user 999:999 \
 --tmpfs /var/lib/postgresql/data:uid=999,gid=999,mode=0700,size=144m \
 --tmpfs /var/run/postgresql:uid=999,gid=999,mode=0700 \
 -e POSTGRES_USER=rex -e POSTGRES_PASSWORD="$POSTGRES_PASSWORD" postgres:17-bookworm)
trap 'docker_local stop -t 5 "$db" >/dev/null' EXIT
for i in {1..25}; do
 if docker_local exec "$db" pg_isready -h 127.0.0.1 -U rex -q; then break; fi
 sleep 1
done
{ echo "import base64"; echo "suite = base64.b64decode('$(base64 -w0 "$source_dir/tests/auth_integration.py")')"; echo "import os,sys,tarfile,io"
echo "tarfile.open(fileobj=io.BytesIO(base64.b64decode('$(tar -C "$source_dir/backend" -czf - app migrations | base64 -w0)'))).extractall('/tmp',filter='data')"
echo "sys.path.insert(0,'/tmp')"
echo "fixture_sql = base64.b64decode('$(base64 -w0 "$source_dir/tests/pbx_fixture.sql")').decode()"
echo "call_suite = base64.b64decode('$(base64 -w0 "$source_dir/tests/call_integration.py")')"
echo "staff_suite = base64.b64decode('$(base64 -w0 "$source_dir/tests/staff_access.py")')"
echo "directory_suite = base64.b64decode('$(base64 -w0 "$source_dir/tests/directory_integration.py")')"
echo "mfa_suite = base64.b64decode('$(base64 -w0 "$source_dir/tests/mfa_integration.py")')"
echo "security = base64.b64decode('$(base64 -w0 "$source_dir/tests/security_integration.py")')"
echo "adapter_suite = base64.b64decode('$(base64 -w0 "$source_dir/tests/test_postgres_adapter.py")')"
echo "writer_suite = base64.b64decode('$(base64 -w0 "$source_dir/tests/writer_integration.py")')"
echo "execution_suite = base64.b64decode('$(base64 -w0 "$source_dir/tests/provisioning_execution.py")')"
cat <<'PY'
import runpy, threading, time, uvicorn
from sqlalchemy import create_engine, text
from alembic import command, config
from app import db
db.engine = create_engine(db.engine.url.set(host="127.0.0.1"))
assert db.__file__.startswith("/tmp/")
cfg = config.Config("alembic.ini")
cfg.set_main_option("script_location", "/tmp/migrations")
command.upgrade(cfg, "head")
server = uvicorn.Server(uvicorn.Config("app.main:app", host="127.0.0.1", port=6050, log_level="warning"))
threading.Thread(target=server.run, daemon=True).start()
for _ in range(100):
    if server.started:
        break
    time.sleep(.1)
assert server.started
ctx = {}
exec(compile(suite, "auth_integration.py", "exec"), ctx)
req = ctx["req"]
req("/api/health/ready", 200)
req("/api/users",401)
req("/api/calls/1/00000000-0000-0000-0000-000000000001",401)
req("/api/calls/1/00000000-0000-0000-0000-000000000001/summary",401)
req("/api/calls/sources",401)
req("/api/users/1/assignments",401)
req("/api/users/reviews",401)
req("/api/pbx/servers", 401)
req("/api/security-logs/1",401)
req("/api/inbound-destinations/servers/1",401)
req("/api/dialplans/servers/1/00000000-0000-0000-0000-000000000001",401)
req("/api/devices/servers/1/00000000-0000-0000-0000-000000000001",401)
req("/api/emergency-routes/servers/1/00000000-0000-0000-0000-000000000001",401)
req("/api/schedules/servers/1/00000000-0000-0000-0000-000000000001",401)
req("/api/exports/servers/1/00000000-0000-0000-0000-000000000001",401)
req("/api/change-requests",401)
adapter_tests = {"__name__":"test_postgres_adapter"}
exec(compile(adapter_suite, "test_postgres_adapter.py", "exec"), adapter_tests)
adapter_tests["run"]()
writer_tests = {"__name__":"writer_integration"}
exec(compile(writer_suite, "writer_integration.py", "exec"), writer_tests)
writer_tests["run"]()
def sql(statement):
    with db.engine.begin() as conn:
        return conn.execute(text(statement))
assert sql("SELECT version_num FROM alembic_version").scalar_one() == "0012"
sql("UPDATE rex_auth_audit SET created_at=now()-interval '6 minutes' WHERE event='login_failed'")
req("/api/auth/login", 200, ctx["creds"])
assert req("/api/pbx/servers", 200) == []
exec(compile(security, "security_integration.py", "exec"))
exec(compile(execution_suite, "provisioning_execution.py", "exec"))
req("/api/directory",403)
req("/api/users",200)
req("/api/calls/1/00000000-0000-0000-0000-000000000001",404)
req("/api/calls/sources",200)
req("/api/calls/1/00000000-0000-0000-0000-000000000001/summary",404)
req("/api/users/1/assignments",200)
req("/api/users/reviews",200)
exec(compile(mfa_suite, "mfa_integration.py", "exec"))
exec(compile(call_suite,"call_integration.py","exec"))
exec(compile(staff_suite,"staff_access.py","exec"))
recordings = req("/api/recordings",200)
assert "recordings" in recordings and "never-return" not in str(recordings)
audit_log = req("/api/audit-logs",200)
assert "events" in audit_log and "CI-only-password" not in str(audit_log)
print("PASS recording inventory and sanitized audit-log modules")
sql("UPDATE rex_users SET role='operator' WHERE username='ci_admin'")
req("/api/users",403)
req("/api/calls/1/00000000-0000-0000-0000-000000000001",403)
req("/api/calls/sources",403)
req("/api/users/1/assignments",403)
req("/api/users/reviews",403)
req("/api/pbx/servers", 403)
req("/api/security-logs/1",403)
req("/api/inbound-destinations/servers/1",403)
req("/api/dialplans/servers/1/00000000-0000-0000-0000-000000000001",403)
req("/api/devices/servers/1/00000000-0000-0000-0000-000000000001",403)
req("/api/emergency-routes/servers/1/00000000-0000-0000-0000-000000000001",403)
req("/api/schedules/servers/1/00000000-0000-0000-0000-000000000001",403)
req("/api/exports/servers/1/00000000-0000-0000-0000-000000000001",403)
req("/api/change-requests",403)
exec(compile(directory_suite, "directory_integration.py", "exec"))
sql("UPDATE rex_users SET active=false WHERE username='ci_admin'")
req("/api/auth/me", 401)
assert sql("SELECT count(*) FROM rex_auth_audit WHERE event='login'").scalar_one() > 0
print("PASS migration 0012, registry permissions, deferred MFA and disabled session/audit")
PY
} | docker_local run -i "${limits[@]}" --network "container:$db" --user 10001 \
 -e POSTGRES_PASSWORD="$POSTGRES_PASSWORD" -e RVM_SETUP_TOKEN="$(openssl rand -hex 24)" \
 -e RVM_DISPOSABLE_TEST=yes rvm:staging-pinned-a060cc8 python -B -

# Validate the exact test-PBX column grant against the disposable fixture.
docker_local exec "$db" psql -X -v ON_ERROR_STOP=1 -U rex -c 'CREATE ROLE rvm_reader'
docker_local exec -i "$db" psql -X -v ON_ERROR_STOP=1 -U rex < delivery/enable-test-call-reader.sql
docker_local exec "$db" psql -XAt -v ON_ERROR_STOP=1 -U rex -c \
  "SELECT has_column_privilege('rvm_reader','public.v_ring_groups','ring_group_extension','SELECT'),
          has_column_privilege('rvm_reader','public.v_extensions','forward_all_destination','SELECT'),
          has_column_privilege('rvm_reader','public.v_follow_me_destinations','follow_me_destination','SELECT'),
          has_column_privilege('rvm_reader','public.v_voicemails','greeting_id','SELECT'),
          has_column_privilege('rvm_reader','public.v_xml_cdr','bridge_uuid','SELECT'),
          has_column_privilege('rvm_reader','public.v_xml_cdr','record_path','SELECT'),
          has_column_privilege('rvm_reader','public.v_xml_cdr','record_name','SELECT'),
          has_column_privilege('rvm_reader','public.v_xml_cdr','caller_id_number','SELECT'),
          has_column_privilege('rvm_reader','public.v_voicemails','voicemail_password','SELECT')" | grep -Fx 't|t|t|t|t|t|t|t|f'
docker_local exec -i "$db" psql -X -v ON_ERROR_STOP=1 -U rex < delivery/disable-test-call-reader.sql
docker_local exec "$db" psql -XAt -v ON_ERROR_STOP=1 -U rex -c \
  "SELECT has_column_privilege('rvm_reader','public.v_xml_cdr','bridge_uuid','SELECT'),
          has_column_privilege('rvm_reader','public.v_xml_cdr','record_path','SELECT'),
          has_column_privilege('rvm_reader','public.v_follow_me_destinations','follow_me_destination','SELECT'),
          has_column_privilege('rvm_reader','public.v_voicemails','greeting_id','SELECT')" | grep -Fx 'f|f|f|f'

# Restore only this run's synthetic database inside the disposable namespace.
docker_local exec "$db" createdb -U rex rex_restore_test
docker_local exec "$db" pg_dump -U rex -Fc rex |
  docker_local exec -i "$db" pg_restore --exit-on-error -U rex -d rex_restore_test
docker_local exec "$db" psql -XAt -v ON_ERROR_STOP=1 -U rex -d rex_restore_test -c \
   "SELECT version_num, (SELECT count(*) FROM rex_mfa), (SELECT count(*) FROM rex_directory_grants),
   (SELECT count(*) FROM rex_auth_audit WHERE event='mfa_enabled')  , (SELECT count(*) FROM rex_call_legs) FROM alembic_version" |
   grep -Fx '0012|1|0|1|501'
echo 'PASS isolated synthetic dump and restore'
