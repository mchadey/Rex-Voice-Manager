"""RFC 6238, six digits, SHA-1, 30-second steps."""
import base64
import hashlib
import hmac
import os
import secrets
import time

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from sqlalchemy import text


def cipher():
    try:
        return Fernet(os.environ["RVM_MFA_KEY"].encode())
    except (KeyError, ValueError, TypeError):
        raise HTTPException(503, "Authenticator service unavailable") from None


def digits(seed, step):
    mac = hmac.digest(base64.b32decode(seed), step.to_bytes(8, "big"), "sha1")
    offset = mac[-1] & 15
    value = int.from_bytes(mac[offset:offset+4], "big") & 0x7fffffff
    return f"{value % 1000000:06d}"


def matching_step(seed, code, last=-1):
    now = int(time.time()) // 30
    matches = [i for i in range(now-1, now+2)
               if hmac.compare_digest(digits(seed, i).encode(), code.encode())]
    return max(matches) if matches and min(matches) > last else None


def start(session):
    seed = base64.b32encode(secrets.token_bytes(20)).decode()
    ticket = cipher().encrypt(f"{session}:{seed}".encode()).decode()
    return {"seed": seed, "ticket": ticket}


def confirm(conn, uid, session, ticket, code):
    key = cipher()
    try:
        bound, seed = key.decrypt(ticket.encode(), ttl=300).decode().split(":", 1)
    except (InvalidToken, ValueError):
        return None
    if not hmac.compare_digest(bound, session):
        return None
    step = matching_step(seed, code)
    if step is None:
        return None
    recovery = secrets.token_hex(16)
    conn.execute(text("""INSERT INTO rex_mfa(user_id,ciphertext,last_step,recovery_hash)
        VALUES (:id,:secret,:step,:recovery)"""),
        dict(id=uid, secret=key.encrypt(f"{uid}:{seed}".encode()).decode(),
             step=step, recovery=hashlib.sha256(recovery.encode()).hexdigest()))
    return recovery


def verify(conn, uid, code):
    row = conn.execute(text("SELECT * FROM rex_mfa WHERE user_id=:id FOR UPDATE"),
                       {"id": uid}).mappings().first()
    if not row:
        return True
    if row["recovery_hash"] and hmac.compare_digest(
            row["recovery_hash"], hashlib.sha256(code.encode()).hexdigest()):
        conn.execute(text("UPDATE rex_mfa SET recovery_hash=NULL WHERE user_id=:id"), {"id":uid})
        conn.execute(text("DELETE FROM rex_sessions WHERE user_id=:id"), {"id":uid})
        conn.execute(text("""INSERT INTO rex_auth_audit(event,username)
            SELECT 'mfa_recovery',username FROM rex_users WHERE id=:id"""), {"id":uid})
        return True
    try:
        owner, seed = cipher().decrypt(row["ciphertext"].encode()).decode().split(":", 1)
    except (InvalidToken, ValueError):
        raise HTTPException(503, "Authenticator service unavailable") from None
    if owner != str(uid):
        return False
    step = matching_step(seed, code, row["last_step"])
    if step is None:
        return False
    conn.execute(text("UPDATE rex_mfa SET last_step=:step WHERE user_id=:id"),
                 {"step":step, "id":uid})
    return True
