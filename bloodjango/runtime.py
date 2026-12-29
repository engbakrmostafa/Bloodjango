"""Runtime configuration, secret storage and shared service tables."""
import os
import re
import secrets
import threading
from pathlib import Path
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from . import db

def config(key,default=""):
    file=os.getenv(key+"_FILE")
    return Path(file).read_text().strip() if file else os.getenv(key,default)

def deployed():
    return os.getenv("BJ_ENV")=="production"

def origin():
    url=os.getenv("BJ_ORIGIN","")
    db.check(re.fullmatch(r"https://[a-z0-9][a-z0-9.-]+(?::[0-9]{2,5})?",url),"set BJ_ORIGIN to the exact HTTPS origin")
    return url

_lock=threading.Lock()

@lru_cache(maxsize=4)
def cipher(folder):
    key=config("BJ_MASTER_KEY")
    if not key:
        db.check(not deployed() and not db.PG,"set BJ_MASTER_KEY or BJ_MASTER_KEY_FILE")
        with _lock:
            folder.mkdir(exist_ok=True,mode=0o700)
            path=folder/"master.key"
            if not path.exists():
                try:
                    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as out:
                        out.write(Fernet.generate_key())
                except FileExistsError:pass
            key=path.read_bytes().strip()
    return Fernet(key)

def protect(raw):
    return "v1:"+cipher(db.STATE).encrypt(raw.encode()).decode()

def reveal(blob):
    db.check(blob.startswith("v1:"),"encrypted credential required",503)
    try:return cipher(db.STATE).decrypt(blob[3:].encode()).decode()
    except InvalidToken:
        raise db.Problem(503,"check deployment key") from None

def tables(c):
    for sql in (
      "CREATE TABLE IF NOT EXISTS bj_runtime (id INTEGER PRIMARY KEY, space TEXT NOT NULL, epoch BIGINT NOT NULL, keycheck TEXT NOT NULL)",
      "CREATE TABLE IF NOT EXISTS bj_challenges (digest TEXT PRIMARY KEY,username TEXT UNIQUE,secret TEXT NOT NULL,recovery TEXT NOT NULL,expires BIGINT,attempts INTEGER)",
      "CREATE TABLE IF NOT EXISTS bj_recovery (username TEXT PRIMARY KEY,digest TEXT NOT NULL)",
      "CREATE TABLE IF NOT EXISTS bj_ai (app TEXT PRIMARY KEY,provider TEXT,model TEXT,secret TEXT)",
      "CREATE TABLE IF NOT EXISTS bj_jobs (job_id TEXT PRIMARY KEY,app TEXT,kind TEXT,actor TEXT,payload TEXT,status TEXT,attempts INTEGER,available BIGINT,lease TEXT,result TEXT,created BIGINT,UNIQUE(app,actor,job_id))",
      "CREATE INDEX IF NOT EXISTS bj_jobs_ready ON bj_jobs(app,status,available)",
      "CREATE TABLE IF NOT EXISTS bj_designs (app TEXT,field TEXT,definition TEXT,actor TEXT,PRIMARY KEY(app,field))",
      "CREATE TABLE IF NOT EXISTS bj_credits (name TEXT PRIMARY KEY,period BIGINT,used INTEGER)",
    ): c.execute(sql)
    c.execute("INSERT INTO bj_runtime VALUES(1,?,0,?) ON CONFLICT(id) DO NOTHING",
              (secrets.token_hex(16),protect("bloodjango-v3")))
    db.check(reveal(c.one("SELECT keycheck FROM bj_runtime WHERE id=1")["keycheck"])=="bloodjango-v3","wrong runtime key")
    for row in c.all("SELECT username,seed FROM bj_users WHERE seed<>'' AND seed NOT LIKE 'v1:%'"):
        c.execute("UPDATE bj_users SET seed=? WHERE username=?",(protect(row["seed"]),row["username"]))

def bump(c):
    c.execute("UPDATE bj_runtime SET epoch=epoch+1 WHERE id=1")

def validate():
    origin()
    db.check(db.PG and config("BJ_MASTER_KEY"),"PostgreSQL and a managed key are required")
    db.check(os.getenv("BJ_ENV")=="production","set BJ_ENV=production")
    db.check(db.STATE.is_dir() and os.access(db.STATE,os.W_OK),"private writable state directory required")
    with db.connect() as c:
        db.check(reveal(c.one("SELECT keycheck FROM bj_runtime WHERE id=1")["keycheck"])=="bloodjango-v3","key mismatch")
        db.check(c.one("SELECT username FROM bj_users WHERE role='admin'"),"provision an admin first")
    db.ready()
