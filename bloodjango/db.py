"""SQL execution, connection management and migration journal. Plans come from Blood."""

import hashlib
import json
import os
import re
import sqlite3
import subprocess
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / ("bj-core.exe" if os.name == "nt" else "bj-core")
PROJECT = Path(os.environ.get("BJ_PROJECT", ROOT)).resolve()
STATE = PROJECT / ".state"
APP = os.getenv("BJ_APP", "inventory")
if not re.fullmatch("[a-z][a-z_0-9]{0,39}", APP):
    raise ValueError("Invalid BJ_APP")
APPDIR = PROJECT / APP
PG = os.getenv("BJ_POSTGRES_DSN")
DIALECT = "postgres" if PG else "sqlite"


class Problem(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message
        super().__init__(message)


def check(ok, message="invalid request", status=422):
    if not ok:
        raise Problem(status, message)


def packed(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()


def schema(path=None):
    path = path or APPDIR / "model.json"
    m = json.loads(path.read_text(encoding="utf8"))
    check(set(m) == {"model", "fields"} and type(m["fields"]) is list)
    check(m["model"] not in ("schema", "studio", "audit"), "reserved route")
    for f in m["fields"]:
        check(
            set(f) == {"name", "kind", "limit", "unique"} and type(f["unique"]) is bool
        )
        check(
            type(f["limit"]) is int and f["name"] not in {"id", "revision", "__proto__"}
        )
    plan("schema", "admin", m)
    return m


def plan(op, role, model, values=()):
    payload = packed(dict(model, op=op, role=role, values=values, dialect=DIALECT))
    check(len(payload.encode()) <= 255000, "input too large", 413)
    # Only cache reusable plans. Each user-supplied field value must pass Blood validation.
    if values:
        return invoke(payload)
    return prepared(payload, CORE.stat().st_mtime_ns)


@lru_cache(maxsize=128)
def prepared(payload, version):
    return invoke(payload)


def invoke(payload):
    cp = subprocess.run(
        [str(CORE)],
        input=payload.encode(),
        capture_output=True,
        timeout=10,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if cp.returncode:
        raise Problem(500, "Blood core rejected the request envelope")
    data = json.loads(cp.stdout)
    check(data["status"] == 200, data["error"], data["status"])
    return data["sql"]


class Session:
    def __init__(self, db):
        self.db = db

    def execute(self, query, args=()):
        return self.db.execute(query.replace("?", "%s") if PG else query, args)

    def one(self, *args):
        row = self.execute(*args).fetchone()
        return dict(row) if row else None

    def all(self, *args):
        return [dict(row) for row in self.execute(*args)]


@contextmanager
def connect(write=False):
    STATE.mkdir(exist_ok=True, mode=0o700)
    if PG:
        import psycopg
        from psycopg.rows import dict_row

        db = psycopg.connect(PG, row_factory=dict_row, connect_timeout=4)
        errors = (psycopg.IntegrityError,)
    else:
        db = sqlite3.connect(STATE / "local.sqlite3", timeout=8)
        db.row_factory = sqlite3.Row
        errors = (sqlite3.IntegrityError,)
    try:
        if write:
            if PG:
                db.execute("SELECT pg_advisory_xact_lock(197856410)")
            else:
                db.execute("BEGIN IMMEDIATE")
        yield Session(db)
        db.commit()
    except errors:
        db.rollback()
        raise Problem(409, "duplicate or invalid field value") from None
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def history():
    return sorted((APPDIR / "migrations").glob("[0-9][0-9][0-9][0-9].json"))


def make():
    current = schema()
    entries = history()
    if entries and current == schema(entries[-1]):
        return False
    target = APPDIR / "migrations"
    target.mkdir(exist_ok=True)
    list(
        changes(schema(entries[-1]) if entries else None, current)
    )  # validate before writing
    with (target / f"{len(entries) + 1:04}.json").open("x", encoding="utf8") as f:
        json.dump(current, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return True


def changes(old, new):
    if not old:
        yield plan("init", "admin", new)
        return
    prev = old["fields"]
    check(
        new["model"] == old["model"] and new["fields"][: len(prev)] == prev,
        "rename, removal and type changes require an explicit migration",
    )
    for i in range(len(prev), len(new["fields"])):
        field = new["fields"][i]
        check(
            not field["unique"] and field["kind"] != "text",
            "adding required text or unique fields needs a backfill",
        )
        yield plan("add", "admin", dict(new, fields=new["fields"][: i + 1]))


def migrate():
    entries = history()
    check(entries and schema(entries[-1]) == schema(), "run makemigrations first")
    with connect(True) as c:
        for sql in (
            "CREATE TABLE IF NOT EXISTS bj_migrations (app TEXT, sequence_id INTEGER, digest TEXT NOT NULL, PRIMARY KEY(app,sequence_id))",
            "CREATE TABLE IF NOT EXISTS bj_users (username TEXT PRIMARY KEY, pwd TEXT NOT NULL, seed TEXT NOT NULL, role TEXT NOT NULL, counter BIGINT NOT NULL, attempts INTEGER DEFAULT 0, blocked BIGINT DEFAULT 0)",
            "CREATE TABLE IF NOT EXISTS bj_sessions (digest TEXT PRIMARY KEY, username TEXT NOT NULL, expires BIGINT NOT NULL, kind TEXT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS bj_studio (app TEXT, version INTEGER, state TEXT, content TEXT, author TEXT, stamp BIGINT, PRIMARY KEY(app,version))",
            "CREATE TABLE IF NOT EXISTS bj_audit (app TEXT, event_id TEXT PRIMARY KEY, stamp BIGINT, username TEXT, action TEXT, row_id BIGINT, detail TEXT)",
        ):
            c.execute(sql)
        done = c.all(
            "SELECT * FROM bj_migrations WHERE app=? ORDER BY sequence_id", (APP,)
        )
        check(len(done) <= len(entries), "missing migration")
        old = None
        for i, path in enumerate(entries, 1):
            check(path.stem == f"{i:04}", "migration gap")
            new = schema(path)
            digest = fingerprint(packed(new))
            if i <= len(done):
                check(
                    done[i - 1]["digest"] == digest and done[i - 1]["sequence_id"] == i,
                    "migration history changed",
                )
            else:
                for sql in changes(old, new):
                    c.execute(sql)
                c.execute("INSERT INTO bj_migrations VALUES(?,?,?)", (APP, i, digest))
            old = new


def ready():
    m = schema()
    with connect() as c:
        row = c.one(
            "SELECT digest FROM bj_migrations WHERE app=? ORDER BY sequence_id DESC LIMIT 1",
            (APP,),
        )
        check(row and row["digest"] == fingerprint(packed(m)), "run migrate")
    return m
