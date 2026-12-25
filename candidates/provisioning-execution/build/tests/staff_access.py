assert req("/api/users",200)=={"users":[{"id":1,"username":"ci_admin","role":"admin","active":True,"mfa_enabled":True,"assignments":0}],"next":None}
req("/api/users?after=-1",422)
sql("""INSERT INTO rex_users(username,password_hash,role,active)
       SELECT 'staff_' || n,'never-return','operator',false FROM generate_series(1,50) n""")
sql(f"""INSERT INTO rex_directory_grants SELECT id,1,'{a}'::uuid FROM rex_users WHERE username='staff_1'""")
page=req("/api/users",200)
assert len(page["users"])==50 and "never-return" not in str(page)
assert next(u for u in page["users"] if u["username"]=="staff_1")["assignments"]==1
last=req("/api/users?after="+str(page["next"]),200)
assert len(last["users"])==1 and last["next"] is None and last["users"][0]["id"]>page["next"]
assert sql("SELECT count(*) FROM rex_auth_audit WHERE event='staff_access_review'").scalar() >= 3
staff_id = next(u["id"] for u in page["users"] if u["username"]=="staff_1")
url = f"/api/users/{staff_id}/assignments"
record=req(url,200)
assert record["account_blocks"]==["Account disabled","MFA not enrolled"]
assert record["grants"]==[{"server":"fixture","enabled":False,"domain_uuid":a}]
assert req("/api/users/1/assignments",200)["account_blocks"]==["Operator role required"]
req("/api/users/9999/assignments",404)
req(url+"?offset=-1",422)
sql("INSERT INTO rex_auth_audit(event) VALUES ('assignment_review:never-return')")
history=req("/api/users/reviews",200)
assert len(history["events"])>=5 and "never-return" not in str(history)
assert any(event["account_id"]==str(staff_id) for event in history["events"])
assert req("/api/users/reviews?before="+str(history["events"][-1]["id"]),200)["events"]==[]
print("PASS assignment blockers, audit projection, history cursor")
sql("DELETE FROM rex_users WHERE username LIKE 'staff_%' AND password_hash='never-return'")
print("PASS staff access pagination, field projection, audit and assignment totals")
