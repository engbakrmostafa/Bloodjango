"""Run only against a disposable database. Creates and removes one random schema."""

import os
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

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
        updated = app.act(user, "adjust", dict(item, delta=-2))
        assert updated["stock"] == 0
        app.act(user, "delete", updated)
        assert not app.act(user, "list", {})
        print("PostgreSQL OK: migrations, TOTP, insert, adjust, delete, list")
    finally:
        con.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(name)))
