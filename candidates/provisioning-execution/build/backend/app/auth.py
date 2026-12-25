import os, secrets, hashlib, hmac
from fastapi import APIRouter, HTTPException, Request, Response, Depends
from pydantic import BaseModel, Field
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from sqlalchemy import text
from .db import engine
from . import mfa

router=APIRouter(prefix="/api/auth")
ph=PasswordHasher()
dummy=ph.hash(secrets.token_hex(32))
cookie="rex_session"
origin=os.environ.get("RVM_ORIGIN","http://127.0.0.1:6050")
secure=origin.startswith("https://")

def mfa_enforced():
    """Keep MFA architecture active while allowing an explicit dev deferral."""
    return os.getenv("RVM_MFA_ENFORCED", "1").lower() in {"1", "true", "yes"}
class Credentials(BaseModel):
    username: str=Field(min_length=3,max_length=64,pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str=Field(min_length=1,max_length=128)
class Login(Credentials):
    code: str = Field(default="", max_length=32)
class Setup(Credentials):
    setup_token: str=Field(max_length=256)

def guard(request: Request):
    if request.headers.get("origin") != origin:
        raise HTTPException(403,"Invalid request origin")
def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()
def audit(conn,event,username=None):
    conn.execute(text("INSERT INTO rex_auth_audit(event,username) VALUES (:e,:u)"),{"e":event,"u":username})
def issue(conn,response,user_id):
    token=secrets.token_urlsafe(32)
    conn.execute(text("INSERT INTO rex_sessions(token_hash,user_id) VALUES (:t,:u)"),{"t":digest(token),"u":user_id})
    response.set_cookie(cookie,token,httponly=True,secure=secure,samesite="strict",path="/",max_age=43200)
def current(request: Request):
    token=request.cookies.get(cookie,"")
    if not token or len(token)>128:
        raise HTTPException(401,"Sign in required")
    with engine.begin() as conn:
        row=conn.execute(text("""UPDATE rex_sessions s SET last_seen=now() FROM rex_users u WHERE s.token_hash=:t AND s.user_id=u.id AND u.active AND s.last_seen>now()-interval '15 minutes' AND s.created_at>now()-interval '12 hours' RETURNING u.id,u.username,u.role, EXISTS(SELECT 1 FROM rex_mfa WHERE user_id=u.id) AS mfa_enabled"""),{"t":digest(token)}).mappings().first()
        if not row: raise HTTPException(401,"Session expired")
        return dict(row)
@router.get("/status")
def status():
    with engine.connect() as conn:
        return {"setup_required":not conn.execute(text("SELECT EXISTS(SELECT 1 FROM rex_users)")).scalar()}
@router.post("/setup",dependencies=[Depends(guard)])
def setup(data:Setup,response:Response):
    expected=os.environ.get("RVM_SETUP_TOKEN","")
    if not expected or not hmac.compare_digest(data.setup_token.encode(),expected.encode()):
        raise HTTPException(403,"Invalid setup token")
    if len(data.password)<12: raise HTTPException(422,"Password must contain at least 12 characters")
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(81001)"))
        if conn.execute(text("SELECT EXISTS(SELECT 1 FROM rex_users)")).scalar():
            raise HTTPException(409,"Setup already completed")
        uid=conn.execute(text("INSERT INTO rex_users(username,password_hash,role) VALUES (:u,:p,'admin') RETURNING id"),{"u":data.username.lower(),"p":ph.hash(data.password)}).scalar_one()
        audit(conn,"setup",data.username.lower())
        issue(conn,response,uid)
    return {"status":"ok"}
@router.post("/login",dependencies=[Depends(guard)])
def login(data:Login,response:Response):
    username=data.username.lower()
    ok=False
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(81002)"))
        count=conn.execute(text("SELECT count(*) FROM rex_auth_audit WHERE event='login_failed' AND created_at>now()-interval '5 minutes'")).scalar()
        per=conn.execute(text("SELECT count(*) FROM rex_auth_audit WHERE event='login_failed' AND username=:u AND created_at>now()-interval '5 minutes'"),{"u":username}).scalar()
        if count>=30 or per>=5: raise HTTPException(429,"Too many attempts; retry in five minutes")
        row=conn.execute(text("SELECT * FROM rex_users WHERE username=:u FOR UPDATE"),{"u":username}).mappings().first()
        try: valid=ph.verify(row["password_hash"] if row else dummy,data.password)
        except VerificationError: valid=False
        mfa_ok = mfa.verify(conn, row["id"], data.code.strip()) if mfa_enforced() else True
        ok=bool(row and row["active"] and valid and mfa_ok)
        audit(conn,"login" if ok else "login_failed",username)
        if ok:
            conn.execute(text("DELETE FROM rex_sessions WHERE created_at<now()-interval '12 hours' OR last_seen<now()-interval '15 minutes'"))
            issue(conn,response,row["id"])
    if not ok: raise HTTPException(401,"Invalid credentials")
    return {"status":"ok"}
@router.get("/me")
def me(user=Depends(current)):
    return user
@router.post("/logout",dependencies=[Depends(guard)])
def logout(request:Request,response:Response):
    with engine.begin() as conn:
        token=request.cookies.get(cookie,"")
        row=conn.execute(text("DELETE FROM rex_sessions WHERE token_hash=:t RETURNING user_id"),{"t":digest(token)}).first()
        if row:
            username=conn.execute(text("SELECT username FROM rex_users WHERE id=:u"),{"u":row[0]}).scalar()
            audit(conn,"logout",username)
    response.delete_cookie(cookie,path="/",secure=secure,httponly=True,samesite="strict")
    return {"status":"ok"}


class Enrollment(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    ticket: str = Field(default="", max_length=512)
    code: str = Field(default="", max_length=6)


@router.post("/mfa/enroll", dependencies=[Depends(guard)])
def enroll(data: Enrollment, request: Request, response: Response, user=Depends(current)):
    if not secure and origin != "http://127.0.0.1:6050":
        raise HTTPException(403, "HTTPS required for enrollment")
    uid, name = user["id"], user["username"]
    session = digest(request.cookies[cookie])
    with engine.begin() as conn:
        password_hash = conn.execute(text(
            "SELECT password_hash FROM rex_users WHERE id=:id AND active FOR UPDATE"
        ), {"id":uid}).scalar()
        if not password_hash or not conn.execute(text(
            "SELECT 1 FROM rex_sessions WHERE user_id=:id AND token_hash=:t"
        ), {"id":uid, "t":session}).scalar():
            raise HTTPException(401, "Session expired")
        if conn.execute(text("SELECT 1 FROM rex_mfa WHERE user_id=:id"), {"id":uid}).scalar():
            raise HTTPException(409, "Already enrolled")
        failures = conn.execute(text("""SELECT count(*) FROM rex_auth_audit
            WHERE username=:u AND event='mfa_failed' AND created_at>now()-interval '5 minutes'"""),
            {"u":name}).scalar()
        if failures >= 5:
            raise HTTPException(429, "Retry in five minutes")
        try:
            valid = ph.verify(password_hash, data.password)
        except VerificationError:
            valid = False
        if valid and not data.ticket:
            audit(conn, "mfa_started", name)
            return mfa.start(session)
        recovery = mfa.confirm(conn, uid, session, data.ticket, data.code) if valid else None
        if recovery:
            conn.execute(text("DELETE FROM rex_sessions WHERE user_id=:id"), {"id":uid})
            issue(conn, response, uid)
            audit(conn, "mfa_enabled", name)
            return {"recovery": recovery}
        audit(conn, "mfa_failed", name)
    raise HTTPException(400, "Check password and code or restart enrollment")
