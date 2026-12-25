from app import calls
from uuid import UUID
from decimal import Decimal
import json,urllib.request,urllib.error
base=req.__globals__["base"]
client=req.__globals__["client"]
assert calls.optional_uuid("")==None
assert calls.optional_uuid("00000000-0000-0000-0000-000000000001")==UUID("00000000-0000-0000-0000-000000000001")
assert calls.safe_duration(Decimal("12.0"))==12
for value in (Decimal("1.5"),-1,True):
 try: calls.safe_duration(value)
 except ValueError: pass
 else: raise AssertionError("Duration must be integral and nonnegative")
calls.connection=fixture_connection
def put(path,status,data):
 request=urllib.request.Request(base+path,data=json.dumps(data).encode(),
    headers={"Origin":base,"Content-Type":"application/json"},method="PUT")
 try: response=client.open(request,timeout=15)
 except urllib.error.HTTPError as exc: response=exc
 with response:
  assert response.code==status,(path,response.code,status,response.read())
  body=json.loads(response.read())
 print("PASS",path,status)
 return body
path="/api/calls/1/"
req(path+a,404)
req(path+a+"/summary",404)
sql("UPDATE rex_pbx_servers SET enabled=true")
sql("""CREATE TABLE v_xml_cdr(xml_cdr_uuid uuid,domain_uuid uuid,start_stamp timestamptz,
 update_date timestamptz,insert_date timestamptz,direction text,answer_stamp timestamptz,
 end_stamp timestamptz,missed_call boolean,duration numeric,billsec numeric,
 hangup_cause text,bridge_uuid text,originating_leg_uuid uuid,
 destination_number text,caller_id_number text,
 caller_destination text,
 record_path text,record_name text)""")
source_url=path+a+"/source"
enrollment={"start_at":"2026-12-10T00:00:00Z","timezone":"America/Toronto"}
req(source_url,422,{**enrollment,"timezone":"Not/A_Zone"})
req(source_url,403,enrollment,origin="http://invalid.example")
req(source_url,201,enrollment)
req(source_url,409,enrollment)
sources=req("/api/calls/sources",200)
assert len(sources)==1 and sources[0]["enabled"] is False
req(source_url,405)
req(path+"00000000-0000-0000-0000-000000000003/source",404,enrollment)
req(source_url,422,{**enrollment,"start_at":"2099-12-20T00:00:00Z"})
put(source_url,200,{"enabled":True,"timezone":"America/Toronto"})
put(source_url,200,{"enabled":True,"timezone":"America/Toronto"})
with fixture_connection({"host":"192.0.2.1"}) as src:
 assert calls.route_directory(src,UUID(a))["201"]=="staff"
sql("""INSERT INTO v_xml_cdr(xml_cdr_uuid,domain_uuid,start_stamp,direction,missed_call,duration)
 SELECT md5(n::text)::uuid,d.domain_uuid,now()-interval '1 hour','inbound',n%2=0,30
 FROM v_domains d CROSS JOIN generate_series(1,501) n""")
sql(f"""UPDATE v_xml_cdr SET destination_number='301',answer_stamp=now()-interval '59 minutes',
 bridge_uuid=md5('2')::uuid WHERE domain_uuid='{a}' AND xml_cdr_uuid=md5('1')::uuid""")
sql(f"""UPDATE v_xml_cdr SET record_path='/var/lib/freeswitch/recordings/pbx.rexcore.ca/archive/2026/Dec/17',
 record_name='00000000-0000-0000-0000-000000000001.mp3',billsec=30,end_stamp=now()-interval '59 minutes',
 hangup_cause='NORMAL_CLEARING' WHERE domain_uuid='{a}' AND xml_cdr_uuid=md5('1')::uuid""")
sql(f"""UPDATE v_xml_cdr SET destination_number='101',answer_stamp=now()-interval '59 minutes',
 direction='local',originating_leg_uuid=md5('1')::uuid
 WHERE domain_uuid='{a}' AND xml_cdr_uuid=md5('2')::uuid""")
sql(f"""UPDATE v_xml_cdr SET destination_number='301',answer_stamp=now()-interval '59 minutes'
 WHERE domain_uuid='{a}' AND xml_cdr_uuid=md5('3')::uuid""")
sql(f"""UPDATE v_xml_cdr SET destination_number='101'
 WHERE domain_uuid='{a}' AND xml_cdr_uuid=md5('4')::uuid""")
assert calls.collect_batch(1,UUID(b)) is None
assert calls.collect_batch(1,UUID(a))==500
assert req(path+a,200)["through"] is None
assert calls.collect_batch(1,UUID(a))==1
summary=req(path+a+"/summary",200)
assert summary["incoming"]==500 and summary["staff_answered"]==1
assert summary["ivr_exit"]==1 and summary["unattended"]==1 and summary["unknown"]==497
assert sum(map(sum,summary["heatmap"]))==500
assert "leg_id" not in str(summary) and "never-return" not in str(summary)
assert req(path+a+"/summary?days=0",200)["incoming"]==500
assert req(path+a+"/summary?days=0&from_date=2026-12-10T00%3A00%3A00Z&to_date=2099-01-01T00%3A00%3A00Z",200)["incoming"]==500
req(path+a+"/summary?days=99",422)
result=req(path+a,200)
assert result["totals"]["legs"]==501 and result["totals"]["missed"]==250
assert len(result["entries"])==50 and result["more"]
assert "never-return" not in str(result) and "leg_id" in str(result)
assert result["entries"][0]["recording_referenced"] in (True, False)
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
assert req(path+a,200)["totals"]["legs"]==501
assert calls.collect_batch(1,UUID(a)) is None
put(source_url,200,{"enabled":True,"timezone":"America/Toronto"})
restarted=req("/api/calls/sources",200)
assert restarted[0]["revision_current"] is True and restarted[0]["last_success"] is None
sql("UPDATE rex_pbx_servers SET enabled=false")
from app import collect_calls
assert collect_calls.run_once()=={"sources":0,"legs_processed":0}
print("PASS tenant call-leg archive, tied timestamps, replay, updates, paging, revision pin")
