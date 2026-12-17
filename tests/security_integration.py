"""Executed by verify-security.sh in the disposable PostgreSQL namespace."""
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from app import postgres_adapter

@contextmanager
def fixture_connection(row):
    assert row["host"] == "192.0.2.1"
    with psycopg.connect(host="127.0.0.1", user="rex", dbname="rex",
                         password=db.engine.url.password, row_factory=dict_row,
                         options="-c default_transaction_read_only=on") as conn:
        yield conn

sql("""INSERT INTO rex_pbx_servers (name,host,password_cipher,certificate,certificate_expires)
    VALUES ('fixture','192.0.2.1','unused','unused',now())""")
sql("""CREATE TABLE v_event_guard_logs(event_guard_log_uuid serial, log_date timestamptz,
    ip_address text, log_status text, filter text, extension text DEFAULT 'private')""")
sql("""INSERT INTO v_event_guard_logs(log_date,ip_address,log_status,filter) VALUES
    (now(),'::ffff:8.8.8.8',' BLOCKED ','sip-auth-fail'),
    (now(),'8.8.8.8','block','sip-auth-ip'),
    (now(),'fd00::1','unblocked','sip-auth-ip'),
    (now(),'malformed','private','private'),
    (now()-interval '2 days','192.0.2.1','blocked','sip-auth-ip'),
    (now()+interval '1 day','192.0.2.1','blocked','sip-auth-ip')""")
url = "/api/security-logs/1"
req(url+"?hours=2",422)
req(url,403)  # endpoint outside the allowlist
postgres_adapter.connection = fixture_connection
data = req(url,200)
assert not data["truncated"] and "private" not in str(data)
unknown, local, first, second = data["events"]
assert unknown["source"] is None and unknown["action"] == unknown["rule"] == "Unknown"
assert local["scope"] == "Non-public" and local["action"] == "Unblocked"
assert first["source"] == second["source"] == "8.8.8.8"
assert first["scope"] == "Public" and first["action"] == second["action"] == "Blocked"
assert len(req(url+"?hours=168",200)["events"]) == 5
sql("INSERT INTO v_event_guard_logs(log_date) SELECT now() FROM generate_series(1,2001)")
large = req(url,200)
assert large["truncated"] and len(large["events"]) == 2000
sql(fixture_sql)
alpha,beta = req("/api/customers/servers/1",200)["customers"]
a,b = alpha["domain_uuid"],beta["domain_uuid"]
dest = "/api/inbound-destinations/servers/1"
req(dest+"?domain=invalid",422)
all_rows = req(dest,200)
assert not all_rows["truncated"] and len(all_rows["destinations"]) == 4
assert "never-return" not in str(all_rows)
alpha_rows = req(dest+"?domain="+a,200)["destinations"]
beta_rows = req(dest+"?domain="+b,200)["destinations"]
assert len(alpha_rows)==3 and all(d["domain_uuid"]==a for d in alpha_rows)
assert {d["dialplan_status"] for d in alpha_rows}=={"linked","cross_domain","unknown"}
assert all(d["duplicate"] == (d["number"]=="100") for d in alpha_rows)
assert len(beta_rows)==1 and beta_rows[0]["domain_uuid"]==b and not beta_rows[0]["duplicate"]
print("PASS inbound scope, duplicates, routing, field projection and outbound exclusion")
follow_id="00000000-0000-0000-0000-000000000901"
sql(f"""UPDATE v_extensions SET forward_all_enabled=true,forward_all_destination='200',
    forward_no_answer_enabled=true,forward_no_answer_destination='201',
    follow_me_uuid='{follow_id}',follow_me_enabled=true WHERE domain_uuid='{a}'""")
sql(f"INSERT INTO v_follow_me VALUES ('{a}','{follow_id}',true,true,'never-return')")
sql(f"""INSERT INTO v_follow_me_destinations VALUES
    ('{a}','{follow_id}','00000000-0000-0000-0000-000000000911','202',10,20,2,'private'),
    ('{a}','{follow_id}','00000000-0000-0000-0000-000000000912','203',0,15,1,'private')""")
extension_id=sql(f"SELECT extension_uuid FROM v_extensions WHERE domain_uuid='{a}'").scalar_one()
forward=req(f"/api/extensions/servers/1/{a}/{extension_id}/forwarding",200)
assert forward["forwarding"]["all"]=={"enabled":True,"destination":"200"}
assert forward["forwarding"]["no_answer"]=={"enabled":True,"destination":"201"}
assert [d["follow_me_destination"] for d in forward["follow_me"]["destinations"]]==["203","202"]
assert forward["follow_me"]["ignore_busy"] is True and not forward["follow_me"]["incomplete"]
assert "never-return" not in str(forward) and "private" not in str(forward)
req(f"/api/extensions/servers/1/{b}/{extension_id}/forwarding",404)
print("PASS tenant-scoped forwarding and Follow Me discovery with secret projection")
mailboxes=req(f"/api/voicemails/servers/1/{a}",200)
assert len(mailboxes["voicemails"])==1 and mailboxes["voicemails"][0]["voicemail_id"]=="500"
assert mailboxes["voicemails"][0]["greeting_id"]==1
assert all(m["domain_uuid"]==a for m in mailboxes["voicemails"])
assert "never-return" not in str(mailboxes)
other_mailboxes=req(f"/api/voicemails/servers/1/{b}",200)
assert len(other_mailboxes["voicemails"])==1 and all(m["domain_uuid"]==b for m in other_mailboxes["voicemails"])
print("PASS tenant-scoped voicemail metadata without mailbox secret projection")
for route in [f"extensions/servers/1?domain={a}",f"gateways/servers/1?domain={a}",
              f"ring-groups/servers/1/{a}", f"ivrs/servers/1/{a}"]:
    result = req("/api/"+route,200)
    assert "alpha.invalid" in str(result) and "beta.invalid" not in str(result)
    assert "never-return" not in str(result)
extension = req("/api/extensions/servers/1?domain="+b,200)["extensions"][0]
req(f"/api/extensions/servers/1/{a}/"+extension["extension_uuid"],404)
sql("UPDATE rex_pbx_servers SET enabled=false")
req(dest,409)
req(url,409)
assert sql("SELECT count(*) FROM rex_auth_audit WHERE event='security_logs_requested:1'").scalar_one() == 5
