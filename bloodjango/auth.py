"""Local identities. Password verification plus a single-use authenticator code."""

import getpass, io, base64
from .runtime import protect, reveal
import hmac
import re
import secrets
import sys
import time

import pyotp
import qrcode
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from .db import check, connect, fingerprint

hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_urlsafe(32))


def step(seed, code, now, previous):
    if not re.fullmatch("[0-9]{6}", str(code)):
        return None
    otp = pyotp.TOTP(seed)
    for index in (now // 30, now // 30 - 1, now // 30 + 1):
        if index > previous and hmac.compare_digest(otp.at(index * 30), str(code)):
            return index
    return None


def create_user(name, role, password, seed, counter):
    check(
        re.fullmatch("[a-zA-Z0-9._-]{1,48}", name)
        and role in ("viewer", "editor", "admin")
    )
    check(12 <= len(password) <= 256, "password must be 12 to 256 characters")
    with connect(True) as c:
        c.execute(
            "INSERT INTO bj_users(username,pwd,seed,role,counter) VALUES(?,?,?,?,?)",
            (name, hasher.hash(password), protect(seed) if seed else "", role, counter),
        )


def enroll(name, role):
    check(
        sys.stdin.isatty() and sys.stdout.isatty(),
        "enroll only in a private interactive terminal",
    )
    check(
        re.fullmatch("[a-zA-Z0-9._-]{1,48}", name),
        "use letters, digits, period, dash or underscore",
    )
    password = getpass.getpass("New password (at least 12 characters): ")
    check(
        12 <= len(password) <= 256
        and password == getpass.getpass("Confirm password: "),
        "check password length and confirmation",
    )
    create_user(name,role,password,"",-1)
    print("Sign in with your password in the browser to finish authenticator setup.")


def fail(c,user,now):
    fails=user["attempts"]+1
    c.execute("UPDATE bj_users SET attempts=?,blocked=? WHERE username=?",
              (fails%5,now+90 if fails>=5 else 0,user["username"]))


def session(c,name,tick,kind,now):
    token=secrets.token_urlsafe(32)
    c.execute("UPDATE bj_users SET attempts=0,blocked=0,counter=? WHERE username=?",(tick,name))
    c.execute("DELETE FROM bj_sessions WHERE expires<=?",(now,))
    c.execute("INSERT INTO bj_sessions VALUES(?,?,?,?)",(fingerprint(token),name,now+(3600 if kind=="web" else 900),kind))
    return token


def setup(c,name,now):
    seed=pyotp.random_base32()
    recovery=secrets.token_hex(16).upper()
    challenge=secrets.token_urlsafe(32)
    c.execute("DELETE FROM bj_challenges WHERE username=? OR expires<=?",(name,now))
    c.execute("INSERT INTO bj_challenges VALUES(?,?,?,?,?,0)",
              (fingerprint(challenge),name,protect(seed),fingerprint(recovery),now+300))
    png=io.BytesIO()
    qrcode.make(pyotp.TOTP(seed).provisioning_uri(name,issuer_name="Bloodjango")).save(png,format="PNG")
    return dict(enroll=True,challenge=challenge,recovery=recovery,qr="data:image/png;base64,"+base64.b64encode(png.getvalue()).decode())


def authenticate(username,password,code="",kind="web",recovery="",browser=False):
    check(all(type(v) is str for v in (username,password,code,recovery)) and len(password)<=256 and len(username)<=48 and len(recovery)<=64)
    now=int(time.time())
    with connect() as c:
        initial=c.one("SELECT pwd,blocked FROM bj_users WHERE username=?",(username,))
    if initial and initial["blocked"]>now:
        check(False,"wait before trying again",429)
    try:
        ok=hasher.verify(initial["pwd"] if initial else dummy,password)
    except VerificationError:ok=False
    with connect(True) as c:
        user=c.one("SELECT * FROM bj_users WHERE username=?",(username,))
        if user and user["blocked"]>now:check(False,"wait before trying again",429)
        if user and initial and ok and user["pwd"]==initial["pwd"]:
            if browser and not user["seed"]:
                return setup(c,username,now)
            if browser and recovery:
                old=c.one("SELECT digest FROM bj_recovery WHERE username=?",(username,))
                if old and hmac.compare_digest(old["digest"],fingerprint(recovery.strip().upper())):
                    return setup(c,username,now)
            elif user["seed"]:
                if browser and not code:return {"otp":True}
                tick=step(reveal(user["seed"]),code,now,user["counter"])
                if tick is not None:
                    c.execute("DELETE FROM bj_challenges WHERE username=?",(username,))
                    return session(c,username,tick,kind,now)
        if user:fail(c,user,now)
    check(False,"check password and use a fresh code",401)


def login(username,password,code,kind="web"):
    return authenticate(username,password,code,kind)


def confirm(challenge,code):
    check(isinstance(challenge,str) and len(challenge)<=100 and isinstance(code,str))
    digest=fingerprint(challenge)
    now=int(time.time())
    with connect(True) as c:
        pending=c.one("SELECT * FROM bj_challenges WHERE digest=? AND expires>? AND attempts<5",(digest,now))
        check(pending,"setup expired, sign in again",401)
        name=pending["username"]
        tick=step(reveal(pending["secret"]),code,now,-1)
        if tick is not None:
            c.execute("UPDATE bj_users SET seed=? WHERE username=?",(pending["secret"],name))
            c.execute("DELETE FROM bj_sessions WHERE username=?",(name,))
            c.execute("DELETE FROM bj_challenges WHERE username=?",(name,))
            c.execute("INSERT INTO bj_recovery VALUES(?,?) ON CONFLICT(username) DO UPDATE SET digest=excluded.digest",(name,pending["recovery"]))
            return session(c,name,tick,"web",now)
        c.execute("UPDATE bj_challenges SET attempts=attempts+1 WHERE digest=?",(digest,))
    check(False,"check the authenticator code",401)


def browser_login(body):
    if body.get("challenge"):return confirm(body["challenge"],body.get("code"))
    return authenticate(body.get("username"),body.get("password"),body.get("code",""),
                        recovery=body.get("recovery",""),browser=True)


def rotate_recovery(user,code):
    name=user["username"]
    now=int(time.time())
    with connect(True) as c:
        row=c.one("SELECT * FROM bj_users WHERE username=?",(name,))
        check(row and row["seed"] and row["blocked"]<=now,"try again later",429)
        tick=step(reveal(row["seed"]),code,now,row["counter"])
        if tick is not None:
            key=secrets.token_hex(16).upper()
            c.execute("UPDATE bj_users SET counter=?,attempts=0 WHERE username=?",(tick,name))
            c.execute("DELETE FROM bj_challenges WHERE username=?",(name,))
            c.execute("INSERT INTO bj_recovery VALUES(?,?) ON CONFLICT(username) DO UPDATE SET digest=excluded.digest",(name,fingerprint(key)))
            return {"recovery":key}
        fail(c,row,now)
    check(False,"use a fresh code",422)


def identity(token, kind="web"):
    check(isinstance(token, str) and 20 <= len(token) <= 128, "sign in", 401)
    with connect() as c:
        usr = c.one(
            "SELECT u.username,u.role FROM bj_users u JOIN bj_sessions s ON u.username=s.username WHERE s.digest=? AND s.expires>? AND s.kind=?",
            (fingerprint(token), int(time.time()), kind),
        )
    check(usr, "sign in", 401)
    return usr


def revoke(token):
    with connect(True) as c:
        c.execute("DELETE FROM bj_sessions WHERE digest=?", (fingerprint(token),))


def csrf(token):
    return hmac.digest(token.encode(), b"bloodjango-form-v1", "sha256").hex()
