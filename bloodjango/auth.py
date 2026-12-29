"""Local identities. Password verification plus a single-use authenticator code."""

import getpass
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
            (name, hasher.hash(password), seed, role, counter),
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
    seed = pyotp.random_base32()
    qr = qrcode.QRCode(border=3)
    qr.add_data(pyotp.TOTP(seed).provisioning_uri(name, issuer_name="Bloodjango"))
    print("Scan this private setup QR with your authenticator. Never share it.")
    qr.print_ascii(invert=True)
    code = getpass.getpass("Six-digit code: ")
    counter = step(seed, code, int(time.time()), -1)
    check(counter is not None, "incorrect code")
    create_user(name, role, password, seed, counter)
    print("Enrolled. Wait for a fresh code before signing in.")


def login(username, password, code, kind="web"):
    name = username
    check(
        all(type(v) is str for v in (name, password, code))
        and len(password) <= 256
        and len(name) <= 48
    )
    now = int(time.time())
    token = secrets.token_urlsafe(32)
    success = False
    with connect(True) as c:
        user = c.one("SELECT * FROM bj_users WHERE username=?", (name,))
        if user and user["blocked"] > now:
            check(False, "wait before trying again", 429)
        try:
            ok = hasher.verify(user["pwd"] if user else dummy, password)
        except VerificationError:
            ok = False
        if user and ok:
            tick = step(user["seed"], code, now, user["counter"])
            success = tick is not None
        if success:
            c.execute(
                "UPDATE bj_users SET attempts=0,blocked=0,counter=? WHERE username=?",
                (tick, name),
            )
            c.execute("DELETE FROM bj_sessions WHERE expires<=?", (now,))
            c.execute(
                "INSERT INTO bj_sessions VALUES(?,?,?,?)",
                (
                    fingerprint(token),
                    name,
                    now + (3600 if kind == "web" else 900),
                    kind,
                ),
            )
        elif user:
            fails = user["attempts"] + 1
            c.execute(
                "UPDATE bj_users SET attempts=?,blocked=? WHERE username=?",
                (fails % 5, now + 90 if fails >= 5 else 0, name),
            )
    check(success, "check password and use a fresh code", 401)
    return token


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
