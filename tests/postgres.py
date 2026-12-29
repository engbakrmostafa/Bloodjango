"""Run only against a disposable database. Creates and removes one random schema."""

import os
for _key in ("BJ_ENV","BJ_MASTER_KEY","BJ_MASTER_KEY_FILE","BJ_POSTGRES_DSN_FILE","BJ_REDIS","BJ_REDIS_FILE","BJ_ORIGIN"):
    os.environ.pop(_key,None)
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from cryptography.fernet import Fernet
os.environ["BJ_MASTER_KEY"]=Fernet.generate_key().decode()
dsn = os.environ["BJ_TEST_POSTGRES"]
name = "bj_test_" + secrets.token_hex(8)
with psycopg.connect(dsn, autocommit=True) as con:
    con.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(name)))
    try:
        os.environ["BJ_POSTGRES_DSN"] = make_conninfo(
            dsn, options="-c search_path=" + name
        )
        os.environ["BJ_APP"] = "inventory"
        os.environ.pop("BJ_PROJECT", None)
        import pyotp

        from bloodjango import auth, db
        from bloodjango.service import Resources

        db.migrate()
        db.migrate()
        app = Resources(db.ready())
        seed = pyotp.random_base32()
        pw = secrets.token_urlsafe(20)
        auth.create_user("owner", "admin", pw, seed, -1)
        user = auth.identity(auth.login("owner", pw, pyotp.TOTP(seed).now()))
        item = app.act(
            user,
            "create",
            dict(fields=dict(name="Sample", sku="X", stock=2, reorder=1, price=3)),
        )
        receipt = dict(
            request_id=secrets.token_hex(12),
            reason="handover",
            lines=[dict(id=item["id"], revision=item["revision"], delta=-1)],
        )
        assert not app.act(user, "batch.preview", receipt)["committed"]
        assert app.act(user, "batch.apply", receipt)["committed"]
        assert app.act(user, "batch.apply", receipt)["replayed"]
        report = app.act(user, "query", dict(q="sam", state="low"))
        assert report["totals"] == dict(records=1, units="1", low=1, worth="3")
        updated = app.act(user, "adjust", dict(report["rows"][0], delta=-1))
        assert updated["stock"] == 0
        model = {
            "model": "inspection",
            "fields": [
                {
                    "name": "product_id",
                    "kind": "reference",
                    "target": "product",
                    "limit": 99999,
                    "unique": False,
                }
            ],
        }
        with db.connect(True) as session:
            session.execute(db.plan("init", "admin", model))
        inspection = Resources(model)
        link = inspection.act(
            user, "create", dict(fields=dict(product_id=updated["id"]))
        )
        assert (
            inspection.act(user, "query", {})["related"]["product_id"][
                str(updated["id"])
            ]
            == updated
        )
        try:
            app.act(user, "delete", updated)
        except db.Problem as e:
            assert e.status == 409
        else:
            raise AssertionError("referenced product removed")
        inspection.act(user, "delete", link)
        app.act(user, "delete", updated)
        assert not app.act(user, "list", {})
        print(
            "PostgreSQL OK: migrations, TOTP, batch retry, report, foreign key, delete"
        )
    finally:
        con.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(name)))
