"""All identities and data are temporary. Never connect to the developer database."""

import concurrent.futures
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pyotp
from aiohttp.test_utils import TestClient, TestServer

ROOT = Path(__file__).resolve().parents[1]
sandbox = tempfile.TemporaryDirectory()
os.environ["BJ_PROJECT"] = sandbox.name
os.environ["BJ_APP"] = "inventory"
os.environ.pop("BJ_POSTGRES_DSN", None)
shutil.copytree(ROOT / "inventory", Path(sandbox.name) / "inventory")
from bloodjango import auth, db, web
from bloodjango.db import Problem
from bloodjango.service import Resources

admin = {"username": "alex", "role": "admin"}
viewer = {"username": "reader", "role": "viewer"}
editor = {"username": "sam", "role": "editor"}


def sample(**kw):
    return dict(
        fields=dict(
            {
                "sku": secrets.token_hex(5),
                "name": "قلم",
                "price": 6500,
                "stock": 4,
                "reorder": 2,
            },
            **kw,
        )
    )


def account(role="admin"):
    name = secrets.token_hex(5)
    seed = pyotp.random_base32()
    pwd = secrets.token_urlsafe(25)
    auth.create_user(name, role, pwd, seed, -1)
    return dict(username=name, password=pwd, code=pyotp.TOTP(seed).now())


def setUpModule():
    db.migrate()


class App(unittest.TestCase):
    def setUp(self):
        self.app = Resources(db.ready())

    def test_native_plan(self):
        sql = db.plan("list", "viewer", self.app.m)
        self.assertIn("LIMIT ? OFFSET ?", sql)
        with self.assertRaises(Problem):
            db.plan("list", "viewer", dict(self.app.m, model="unsafe model"))

    def test_invalid_values(self):
        for kwargs in (
            dict(stock=-1),
            dict(stock=True),
            dict(name="  "),
            dict(sku="a" * 41),
            dict(price=1000000000),
        ):
            with self.assertRaises(Problem):
                self.app.act(admin, "create", sample(**kwargs))

    def test_crud_and_revision(self):
        data = sample(stock=0)
        r = self.app.act(editor, "create", data)
        self.assertEqual(self.app.act(viewer, "get", r), r)
        with self.assertRaises(Problem):
            self.app.act(admin, "create", data)
        data["fields"]["name"] = "Pencil"
        current = self.app.act(editor, "edit", {**r, **data})
        self.assertEqual(current["revision"], 2)
        with self.assertRaises(Problem):
            self.app.act(admin, "delete", r)
        self.app.act(admin, "delete", current)
        with self.assertRaises(Problem):
            self.app.act(admin, "get", current)

    def test_roles(self):
        with self.assertRaises(Problem):
            self.app.act(viewer, "create", sample())
        with self.assertRaises(Problem):
            self.app.act(editor, "delete", dict(id=1, revision=1))
        with self.assertRaises(Problem):
            self.app.act(editor, "studio.read", {})
        with self.assertRaises(Problem):
            self.app.act(viewer, "init", {})

    def test_stock_guard(self):
        data = sample()
        r = self.app.act(admin, "create", data)
        with self.assertRaises(Problem):
            self.app.act(admin, "adjust", dict(r, delta=-5))
        with self.assertRaises(Problem):
            self.app.act(admin, "delete", r)
        data["fields"]["stock"] = 0
        with self.assertRaises(Problem):
            self.app.act(admin, "edit", {**r, **data})
        self.assertEqual(self.app.act(editor, "adjust", dict(r, delta=-4))["stock"], 0)

    def test_concurrent_edit(self):
        r = self.app.act(admin, "create", sample())

        def attempt(_):
            try:
                return self.app.act(editor, "adjust", dict(r, delta=-3))["stock"]
            except Problem as e:
                return e.status

        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(attempt, [1, 2])), [1, 409])
        self.assertEqual(self.app.act(viewer, "get", r)["stock"], 1)

    def test_private_studio_and_conflicts(self):
        call = lambda action, d={}: self.app.act(admin, "studio." + action, d)
        original = self.app.act(viewer, "schema", {})["layout"]
        head = call("read")
        draft = call("save", dict(head, layout=dict(original, title="North")))
        self.assertEqual(self.app.act(viewer, "schema", {})["layout"], original)
        with self.assertRaises(Problem):
            call("save", head)
        with self.assertRaises(Problem):
            call("save", dict(draft, layout=dict(original, title="<tag>")))
        first = call("publish", draft)
        self.assertEqual(self.app.act(viewer, "schema", {})["layout"]["title"], "North")
        second = call("publish", call("save", dict(first, layout=original)))
        old = call("restore", dict(second, restore=first["version"]))
        self.assertEqual(old["state"], "draft")
        self.assertEqual(old["layout"], first["layout"])
        self.assertEqual(self.app.act(viewer, "schema", {})["layout"], original)

    def test_migrate_preserves_existing_data(self):
        folder = Path(sandbox.name) / "other"
        shutil.copytree(ROOT / "inventory", folder)
        version2 = folder / "migrations/0002.json"
        version2.unlink()
        with patch.object(db, "APPDIR", folder), patch.object(db, "APP", "other"):
            m = json.loads((folder / "migrations/0001.json").read_text())
            m["model"] = "other"
            (folder / "migrations/0001.json").write_text(json.dumps(m))
            (folder / "model.json").write_text(json.dumps(m))
            db.migrate()
            data = sample()
            del data["fields"]["price"]
            item = Resources(m).act(admin, "create", data)
            m["fields"].append(self.app.fields[-1])
            (folder / "model.json").write_text(json.dumps(m))
            self.assertTrue(db.make())
            db.migrate()
            self.assertFalse(db.make())
            db.migrate()
            self.assertEqual(Resources(m).act(admin, "get", item), dict(item, price=0))
            m["fields"].pop()
            (folder / "model.json").write_text(json.dumps(m))
            with self.assertRaises(Problem):
                db.make()

    def test_totp_and_revocation(self):
        data = account()
        with self.assertRaises(Problem):
            auth.login(**dict(data, code="bad"))
        with self.assertRaises(Problem):
            auth.login(**dict(data, password="bad"))
        token = auth.login(**data)
        with self.assertRaises(Problem):
            auth.login(**data)
        self.assertEqual(auth.identity(token)["username"], data["username"])
        with self.assertRaises(Problem):
            auth.identity(token, "mcp")
        auth.revoke(token)
        with self.assertRaises(Problem):
            auth.identity(token)

    def test_throttle(self):
        data = account()
        for i in range(5):
            with self.assertRaises(Problem):
                auth.login(**dict(data, code="invalid"))
        with self.assertRaises(Problem) as caught:
            auth.login(**data)
        self.assertEqual(caught.exception.status, 429)

    def pipe(self, mode, requests, token=""):
        raw = b"".join(
            json.dumps(dict(r, id=i, jsonrpc="2.0")).encode() + b"\n"
            for i, r in enumerate(requests)
        )
        proc = subprocess.run(
            [sys.executable, "manage.py", mode],
            cwd=ROOT,
            input=raw,
            env=dict(os.environ, BJ_MCP_TOKEN=token),
            stdout=subprocess.PIPE,
            check=True,
            timeout=20,
        )
        return [json.loads(line) for line in proc.stdout.splitlines()]

    def test_stdio(self):
        out = self.pipe(
            "stdio",
            [
                dict(method="list"),
                dict(method="login", params=account("viewer")),
                dict(method="list"),
                dict(method="create", params=sample()),
                dict(method="logout"),
                dict(method="list"),
            ],
        )
        self.assertEqual(out[0]["error"]["code"], 401)
        self.assertIsInstance(out[2]["result"], list)
        self.assertEqual(out[3]["error"]["code"], 403)
        self.assertEqual(out[5]["error"]["code"], 401)

    def test_read_only_mcp(self):
        calls = [
            dict(method="initialize"),
            dict(method="tools/list"),
            dict(method="tools/call", params={"name": "low_stock"}),
            dict(method="tools/call", params={"name": "delete"}),
        ]
        self.assertIn("error", self.pipe("mcp", calls)[2])
        out = self.pipe("mcp", calls, auth.login(**account(), kind="mcp"))
        self.assertEqual(len(out[1]["result"]["tools"]), 2)
        self.assertIn("content", out[2]["result"])
        self.assertIn("error", out[3])


class BrowserAPI(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = TestClient(TestServer(web.make_app(8877)))
        await self.client.start_server()
        self.headers = {"Host": "127.0.0.1:8877", "Origin": "http://127.0.0.1:8877"}

    async def asyncTearDown(self):
        await self.client.close()

    async def test_auth_csrf_and_api(self):
        h = self.headers
        self.assertEqual(
            (await self.client.get("/", headers={"Host": "other.invalid"})).status, 403
        )
        self.assertEqual((await self.client.get("/api/product", headers=h)).status, 401)
        self.assertEqual(
            (
                await self.client.post(
                    "/login", json={}, headers=dict(h, Origin="https://other.invalid")
                )
            ).status,
            403,
        )
        r = await self.client.post("/login", json=account(), headers=h)
        self.assertEqual(r.status, 200)
        token = r.cookies["bj"].value
        h["Cookie"] = "bj=" + token
        self.assertEqual(
            (await self.client.post("/api/product", json=sample(), headers=h)).status,
            403,
        )
        h["X-CSRF"] = auth.csrf(token)
        self.assertIn(
            "/api/product",
            (await (await self.client.get("/api/openapi.json", headers=h)).json())[
                "paths"
            ],
        )
        socket = await self.client.ws_connect("/events", headers=h)
        try:
            res = await self.client.post("/api/product", json=sample(), headers=h)
            self.assertEqual(res.status, 200)
            self.assertEqual(await socket.receive_json(timeout=3), {"type": "refresh"})
        finally:
            await socket.close()
        await self.client.post("/logout", json={}, headers=h)
        self.assertEqual((await self.client.get("/api/product", headers=h)).status, 401)
