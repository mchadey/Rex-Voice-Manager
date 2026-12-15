from app import calls
from uuid import UUID
from decimal import Decimal
assert calls.optional_uuid("")==None
assert calls.optional_uuid("00000000-0000-0000-0000-000000000001")==UUID("00000000-0000-0000-0000-000000000001")
assert calls.safe_duration(Decimal("12.0"))==12
for value in (Decimal("1.5"),-1,True):
 try: calls.safe_duration(value)
 except ValueError: pass
 else: raise AssertionError("Duration must be integral and nonnegative")
calls.connection=fixture_connection
path="/api/calls/1/"
req(path+a,404)
req(path+a+"/summary",404)
sql("UPDATE rex_pbx_servers SET enabled=true")
sql("""CREATE TABLE v_xml_cdr(xml_cdr_uuid uuid,domain_uuid uuid,start_stamp timestamptz,
 update_date timestamptz,insert_date timestamptz,direction text,answer_stamp timestamptz,
 missed_call boolean,duration numeric,bridge_uuid text,originating_leg_uuid uuid,
 destination_number text,caller_id_number text DEFAULT 'never-return')""")
sql("""INSERT INTO v_xml_cdr(xml_cdr_uuid,domain_uuid,start_stamp,direction,missed_call,duration)
 SELECT md5(n::text)::uuid,d.domain_uuid,now()-interval '1 hour','inbound',n%2=0,30
 FROM v_domains d CROSS JOIN generate_series(1,501) n""")
sql(f"""UPDATE v_xml_cdr SET destination_number='301',answer_stamp=now()-interval '59 minutes',
 bridge_uuid=md5('2')::uuid WHERE domain_uuid='{a}' AND xml_cdr_uuid=md5('1')::uuid""")
sql(f"""UPDATE v_xml_cdr SET destination_number='101',answer_stamp=now()-interval '59 minutes',
 direction='local',originating_leg_uuid=md5('1')::uuid
 WHERE domain_uuid='{a}' AND xml_cdr_uuid=md5('2')::uuid""")
sql(f"""UPDATE v_xml_cdr SET destination_number='301',answer_stamp=now()-interval '59 minutes'
 WHERE domain_uuid='{a}' AND xml_cdr_uuid=md5('3')::uuid""")
sql(f"""UPDATE v_xml_cdr SET destination_number='101'
 WHERE domain_uuid='{a}' AND xml_cdr_uuid=md5('4')::uuid""")
sql(f"""INSERT INTO rex_call_sources(server_id,domain_uuid,revision,start_at,summary_start_at,enabled)
 SELECT 1,'{a}',revision,now()-interval '3 days',now()-interval '3 days',true
 FROM rex_pbx_servers WHERE id=1""")
assert calls.collect_batch(1,UUID(b)) is None
assert calls.collect_batch(1,UUID(a))==500
assert req(path+a,200)["through"] is None
assert calls.collect_batch(1,UUID(a))==1
summary=req(path+a+"/summary",200)
assert summary["incoming"]==500 and summary["staff_answered"]==1
assert summary["ivr_exit"]==1 and summary["unattended"]==1 and summary["unknown"]==497
assert sum(map(sum,summary["heatmap"]))==500
assert "leg_id" not in str(summary) and "never-return" not in str(summary)
req(path+a+"/summary?days=99",422)
result=req(path+a,200)
assert result["totals"]["legs"]==501 and result["totals"]["missed"]==250
assert len(result["entries"])==50 and result["more"]
assert "never-return" not in str(result) and "leg_id" not in str(result)
assert len(req(path+a+"?missed_only=true&offset=200",200)["entries"])==50
req(path+b,404)
req(path+a+"?days=99",422)
sql(f"UPDATE v_xml_cdr SET missed_call=false,update_date=now()-interval '5 minutes' WHERE domain_uuid='{a}'")
assert calls.collect_batch(1,UUID(a))==500
assert req(path+a,200)["through"] is None
assert calls.collect_batch(1,UUID(a))==1
assert req(path+a,200)["totals"]["missed"]==0
assert sql("SELECT count(*) FROM rex_call_legs").scalar()==501
sql("UPDATE rex_pbx_servers SET revision=revision+1")
req(path+a,404)
assert calls.collect_batch(1,UUID(a)) is None
sql("UPDATE rex_pbx_servers SET enabled=false")
from app import collect_calls
assert collect_calls.run_once()=={"sources":0,"legs_processed":0}
print("PASS tenant call-leg archive, tied timestamps, replay, updates, paging, revision pin")
