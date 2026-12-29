"""SQL execution, connection management and migration journal. Plans come from Blood."""

import hashlib
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from .worker import planner

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / ("bj-core.exe" if os.name == "nt" else "bj-core")
PROJECT = Path(os.environ.get("BJ_PROJECT", ROOT)).resolve()
STATE = PROJECT / ".state"
APP = os.getenv("BJ_APP", "inventory")
if not re.fullmatch("[a-z][a-z_0-9]{0,39}", APP):
    raise ValueError("Invalid BJ_APP")
APPDIR = PROJECT / APP
PG = Path(os.environ["BJ_POSTGRES_DSN_FILE"]).read_text().strip() if os.getenv("BJ_POSTGRES_DSN_FILE") else os.getenv("BJ_POSTGRES_DSN")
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
    check(m["model"] not in ("schema", "studio", "audit", "control", "screen", "security"), "reserved route")
    for f in m["fields"]:
        expected = {"name", "kind", "limit", "unique"}
        if f["kind"] == "reference":
            expected.add("target")
            check(
                isinstance(f.get("target"), str)
                and re.fullmatch("[a-z][a-z0-9_]{0,39}", f["target"]),
                "invalid target",
            )
        check(set(f) == expected and type(f["unique"]) is bool)

        check(
            type(f["limit"]) is int and f["name"] not in {"id", "revision", "__proto__"}
        )
    plan("schema", "admin", m)
    return m


def plan(op, role, model, values=()):
    native_fields = [{"target": "", **field} for field in model["fields"]]
    payload = packed(
        dict(
            model,
            fields=native_fields,
            op=op,
            role=role,
            values=values,
            dialect=DIALECT,
        )
    )
    check(len(payload.encode()) <= 255000, "input too large", 413)
    # Only cache reusable plans. Each user-supplied field value must pass Blood validation.
    if values and op not in ("query", "summary", "summary_exact", "many"):
        return invoke(payload)
    return prepared(payload, CORE.stat().st_mtime_ns)


@lru_cache(maxsize=128)
def prepared(payload, version):
    return invoke(payload)


def invoke(payload):
    try:
        data = planner.request(CORE, payload)
    except (OSError, ValueError, TimeoutError) as exc:
        raise Problem(503, "Blood planner unavailable") from exc
    check(data["status"] == 200, data["error"], data["status"])
    return data["sql"]


class ExactSum:
    """Compute in arbitrary precision even when a product exceeds SQLite int64."""

    def __init__(self):
        self.total = 0

    def step(self, units, price):
        self.total += units * price

    def finalize(self):
        return str(self.total)


class Session:
    def __init__(self, db):
        self.db = db

    def execute(self, query, args=()):
        return self.db.execute(query.replace("%","%%").replace("?", "%s") if PG else query, args)

    def one(self, *args):
        row = self.execute(*args).fetchone()
        return dict(row) if row else None

    def all(self, *args):
        return [dict(row) for row in self.execute(*args)]


@lru_cache(maxsize=1)
def pool():
    import atexit
    from psycopg_pool import ConnectionPool
    from psycopg.rows import dict_row
    clients=ConnectionPool(PG,min_size=1,max_size=12,timeout=8,open=True,kwargs= {"row_factory":dict_row,"connect_timeout":4})
    atexit.register(clients.close)
    return clients

@contextmanager
def connect(write=False):
    if PG:
        import psycopg
        db=pool().getconn()
        errors = (psycopg.IntegrityError,)
    else:
        try:
            db = sqlite3.connect(STATE / "local.sqlite3", timeout=8)
        except sqlite3.OperationalError as exc:
            if getattr(exc, "sqlite_errorcode", 0) & 255 == sqlite3.SQLITE_CANTOPEN:
                raise Problem(503, "Cannot open .state/local.sqlite3. Check the project location and "
                                   "your account's Modify access to .state. Preserve the database and master.key.") from exc
            raise
        db.row_factory = sqlite3.Row
        db.create_aggregate("bj_exact", 2, ExactSum)
        db.execute("PRAGMA foreign_keys=ON")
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
        if PG: pool().putconn(db)
        else: db.close()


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
            not field["unique"] and field["kind"] not in ("text", "reference"),
            "adding required text, links or unique fields needs a backfill",
        )
        yield plan("add", "admin", dict(new, fields=new["fields"][: i + 1]))


def _windows_admin():
    if os.name != "nt":
        return False
    from ctypes import windll
    return bool(windll.shell32.IsUserAnAdmin())


def _prepare_local_state(*, local_setup):
    # Python's private Windows ACL can grant an elevated token access
    # through Administrators while excluding the same user's desktop token.
    try:
        if local_setup and not STATE.exists() and _windows_admin() and os.getenv("BJ_ENV") != "production":
            raise Problem(503, "First setup requires a normal Windows session. "
                               "Close this window and start Bloodjango without Run as administrator.")
        STATE.mkdir(exist_ok=True, mode=0o700)
    except PermissionError as exc:
        raise Problem(503, "Cannot access the private .state folder. Check your account permissions.") from exc


def migrate(*, local_setup=False):
    if not PG:
        _prepare_local_state(local_setup=local_setup)
    entries = history()
    check(entries and schema(entries[-1]) == schema(), "run makemigrations first")
    with connect(True) as c:
        for sql in (
            "CREATE TABLE IF NOT EXISTS bj_models (model TEXT PRIMARY KEY, app TEXT UNIQUE NOT NULL, definition TEXT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS bj_batches (app TEXT, username TEXT, request_id TEXT, digest TEXT NOT NULL, receipt TEXT NOT NULL, PRIMARY KEY(app,username,request_id))",
            "CREATE TABLE IF NOT EXISTS bj_migrations (app TEXT, sequence_id INTEGER, digest TEXT NOT NULL, PRIMARY KEY(app,sequence_id))",
            "CREATE TABLE IF NOT EXISTS bj_users (username TEXT PRIMARY KEY, pwd TEXT NOT NULL, seed TEXT NOT NULL, role TEXT NOT NULL, counter BIGINT NOT NULL, attempts INTEGER DEFAULT 0, blocked BIGINT DEFAULT 0)",
            "CREATE TABLE IF NOT EXISTS bj_sessions (digest TEXT PRIMARY KEY, username TEXT NOT NULL, expires BIGINT NOT NULL, kind TEXT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS bj_studio (app TEXT, version INTEGER, state TEXT, content TEXT, author TEXT, stamp BIGINT, PRIMARY KEY(app,version))",
            "CREATE TABLE IF NOT EXISTS bj_audit (app TEXT, event_id TEXT PRIMARY KEY, stamp BIGINT, username TEXT, action TEXT, row_id BIGINT, detail TEXT)",
            "CREATE INDEX IF NOT EXISTS bj_audit_recent ON bj_audit(app,stamp DESC)",
        ):
            c.execute(sql)
        from .runtime import tables
        tables(c)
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
                for field in new["fields"]:
                    if field["kind"] == "reference":
                        check(
                            c.one(
                                "SELECT app FROM bj_models WHERE model=?",
                                (field["target"],),
                            ),
                            "migrate the referenced app first",
                        )
                for sql in changes(old, new):
                    c.execute(sql)
                c.execute("INSERT INTO bj_migrations VALUES(?,?,?)", (APP, i, digest))
            old = new
        previous=c.one("SELECT definition FROM bj_models WHERE app=?",(APP,))
        c.execute(
            "INSERT INTO bj_models(model,app,definition) VALUES(?,?,?) ON CONFLICT(model) DO UPDATE SET definition=excluded.definition WHERE bj_models.app=excluded.app",
            (old["model"], APP, packed(old)),
        )
        check(
            c.one("SELECT app FROM bj_models WHERE model=?", (old["model"],))["app"]
            == APP,
            "model name in use",
        )
        extra=c.all("SELECT field,definition FROM bj_designs WHERE app=? ORDER BY field",(APP,))
        if extra:
            # Preserve Studio creation order across restarts and workspace exports.
            if previous:
                fields=json.loads(previous["definition"])["fields"]
                order={f["name"]:i for i,f in enumerate(fields)}
                extra.sort(key=lambda f:order.get(f["field"],len(order)))
            old=dict(old,fields=old["fields"]+[json.loads(f["definition"]) for f in extra])
            plan("schema","admin",old)
            c.execute("UPDATE bj_models SET definition=? WHERE app=?",(packed(old),APP))
        if index := plan("index", "admin", old):
            c.execute(index)


def ready():
    m = schema()
    with connect() as c:
        row = c.one(
            "SELECT digest FROM bj_migrations WHERE app=? ORDER BY sequence_id DESC LIMIT 1",
            (APP,),
        )
        check(row and row["digest"] == fingerprint(packed(m)), "run migrate")
        m=json.loads(c.one("SELECT definition FROM bj_models WHERE app=?",(APP,))["definition"])
        plan("schema","admin",m)
    return m
