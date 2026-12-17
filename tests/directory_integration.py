root = "/api/directory"
sql("UPDATE rex_pbx_servers SET enabled=true")
assert req(root,200)==[]
req(root+"/1/"+a,404)
sql(f"""INSERT INTO rex_directory_grants SELECT id,1,'{a}'::uuid FROM rex_users
    WHERE username='ci_admin'""")
assert req(root,200)==[{"server_id":1,"domain_uuid":a}]
req(root+"/1/"+b,404)
req(root+"/2/"+a,404)
req("/api/extensions/servers/1?domain="+a,403)
req(f"/api/extensions/servers/1/{a}/{extension_id}/forwarding",403)
req(f"/api/voicemails/servers/1/{a}",403)
data = req(root+"/1/"+a,200)
assert data == {"domain":"alpha.invalid","truncated":False,
                "entries":[{"extension":"101","first":None,"last":None}]}
sql("UPDATE rex_pbx_servers SET enabled=false")
req(root+"/1/"+a,404)
sql("UPDATE rex_pbx_servers SET enabled=true")
sql("DELETE FROM rex_directory_grants")
req(root+"/1/"+a,404)
assert req(root,200)==[]
print("PASS directory grants, projection, disabled server, cross-domain and revocation")
