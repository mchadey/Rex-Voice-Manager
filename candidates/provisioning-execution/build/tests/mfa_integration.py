from app import mfa
from cryptography.fernet import Fernet
import base64, os, time
assert mfa.digits(base64.b32encode(b"12345678901234567890").decode(), 1) == "287082"
enroll = "/api/auth/mfa/enroll"
login = "/api/auth/login"
password = {"password": ctx["creds"]["password"]}
invalid = req(enroll,422,{**password,"code":"private-example"})
assert invalid == {"detail":"Check the sign-in fields"}
req(enroll, 403, password, origin="https://invalid.example")
req(enroll, 400, {"password":"wrong"})
req(enroll, 403, password, origin="http://invalid.example")
req(enroll, 503, password)
os.environ["RVM_MFA_KEY"] = Fernet.generate_key().decode()
ticket = req(enroll, 200, password)
seed = ticket["seed"]
step = int(time.time())//30
code = mfa.digits(seed, step)
confirm = {**password, "ticket":ticket["ticket"], "code":code}
req(enroll, 400, {**confirm, "ticket":"broken"})
req(enroll, 400, {**confirm, "code":"wrong"})
recovery = req(enroll, 200, confirm)["recovery"]
assert req("/api/auth/me",200)["mfa_enabled"]
assert sql("SELECT count(*) FROM rex_sessions").scalar()==1
stored = str(sql("SELECT * FROM rex_mfa").first())
assert seed not in stored and recovery not in stored
req(enroll,409,password)
req("/api/auth/logout",200,{})
req(login,401,ctx["creds"])
req(login,401,{**ctx["creds"],"code":code})
req(login,401,{**ctx["creds"],"code":"wrong"})
next_code = mfa.digits(seed,step+1)
req(login,200,{**ctx["creds"],"code":next_code})
req("/api/auth/logout",200,{})
req(login,401,{**ctx["creds"],"code":next_code})
req(login,200,{**ctx["creds"],"code":recovery})
req(login,401,{**ctx["creds"],"code":recovery})
assert sql("SELECT count(*) FROM rex_auth_audit WHERE event='mfa_recovery'").scalar()==1
print("PASS MFA enrollment, replay, encrypted storage and single-use recovery")
