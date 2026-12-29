"""All identities and data are temporary. Never connect to the developer database."""

import concurrent.futures
import json
import os
for _key in ("BJ_ENV","BJ_MASTER_KEY","BJ_MASTER_KEY_FILE","BJ_POSTGRES_DSN_FILE","BJ_REDIS","BJ_REDIS_FILE","BJ_ORIGIN"):
    os.environ.pop(_key,None)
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

    def receipt(self, *rows):
        return dict(
            request_id=secrets.token_hex(16),
            reason="Goods in",
            lines=[dict(id=r["id"], revision=r["revision"], delta=1) for r in rows],
        )

    def test_snapshot_is_bounded(self):
        item = self.app.act(admin, "create", sample())
        with self.app.snapshot(viewer) as snap:
            self.assertEqual(snap.get(item["id"]), item)
            self.assertEqual(snap.latest(1), [item])
            self.assertEqual(snap.query(q=item["sku"])["rows"], [item])
            with self.assertRaises(Problem):
                snap.latest(501)
        with self.assertRaises(Problem):
            with self.app.snapshot(dict(viewer, role="invalid")):
                pass

    def test_batch_preview_and_retry(self):
        products = [self.app.act(editor, "create", sample()) for _ in range(2)]
        data = self.receipt(*products)
        preview = self.app.act(editor, "batch.preview", data)
        self.assertFalse(preview["committed"])
        self.assertEqual(self.app.act(viewer, "get", products[0]), products[0])
        result = self.app.act(editor, "batch.apply", data)
        self.assertEqual(result["changes"], preview["changes"])
        self.assertEqual(
            self.app.act(editor, "batch.apply", data), dict(result, replayed=True)
        )
        self.assertEqual(self.app.act(viewer, "get", products[0])["stock"], 5)
        with self.assertRaises(Problem):
            self.app.act(editor, "batch.apply", dict(data, reason="different"))
        self.assertEqual(
            len(
                [
                    e
                    for e in self.app.act(viewer, "audit", {})
                    if data["request_id"] in e["detail"]
                ]
            ),
            2,
        )

    def test_batch_rolls_back_data_and_ledger(self):
        items = [self.app.act(editor, "create", sample()) for _ in range(2)]
        data = self.receipt(*items)
        data["lines"][1]["delta"] = -20
        for action in ("batch.preview", "batch.apply"):
            with self.assertRaises(Problem):
                self.app.act(editor, action, data)
        self.assertEqual(self.app.act(viewer, "get", items[0]), items[0])
        self.assertFalse(
            any(
                data["request_id"] in e["detail"]
                for e in self.app.act(viewer, "audit", {})
            )
        )
        data["lines"][1]["delta"] = 2
        self.app.act(editor, "batch.preview", data)
        self.app.act(editor, "adjust", dict(items[1], delta=-1))
        with self.assertRaises(Problem):
            self.app.act(editor, "batch.apply", data)
        self.assertEqual(self.app.act(viewer, "get", items[0]), items[0])

    def test_batch_permissions_and_bounds(self):
        item = self.app.act(editor, "create", sample())
        for action in ("batch.preview", "batch.apply"):
            with self.assertRaises(Problem) as problem:
                self.app.act(viewer, action, self.receipt(item))
            self.assertEqual(problem.exception.status, 403)
        for data in (
            self.receipt(),
            self.receipt(item, item),
            dict(self.receipt(item), reason=" "),
            dict(self.receipt(item), request_id="abc"),
            self.receipt(*[dict(item, id=i + 1) for i in range(51)]),
        ):
            with self.assertRaises(Problem):
                self.app.act(editor, "batch.apply", data)

    def test_concurrent_replay(self):
        item = self.app.act(editor, "create", sample())
        data = self.receipt(item)
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            booked = list(
                pool.map(lambda _: self.app.act(editor, "batch.apply", data), range(4))
            )
        self.assertEqual(sum(not r["replayed"] for r in booked), 1)
        self.assertEqual(self.app.act(viewer, "get", item)["stock"], 5)

    def test_catalog_large_exact_totals(self):
        with db.connect(True) as c:
            c.db.executemany(
                "INSERT INTO record_product (sku,name,stock,reorder,price) VALUES (?,?,?,?,?)",
                [(f"mass-{i}", "Large", 100000000, 0, 999999900) for i in range(105)],
            )
        report = self.app.act(
            viewer, "query", dict(q="MaSs-", limit=2, sort="sku", direction="asc")
        )
        self.assertEqual(
            report["totals"],
            dict(
                records=105,
                units="10500000000",
                low=0,
                worth=str(105 * 100000000 * 999999900),
            ),
        )
        self.assertTrue(report["more"])
        last = self.app.act(
            viewer,
            "query",
            dict(q="mass-", offset=104, limit=2, sort="sku", direction="asc"),
        )
        self.assertFalse(last["more"])
        self.assertEqual(len(last["rows"]), 1)
        self.assertEqual(report["totals"], last["totals"])

    def test_search_escaping_permissions_and_ties(self):
        items = [
            self.app.act(admin, "create", sample(name="قلم!_% خاص", stock=0))
            for _ in range(2)
        ]
        self.app.act(admin, "create", sample(name="قلم!99 خاص"))
        report = self.app.act(
            viewer, "query", dict(q="قلم!_%", sort="stock", state="empty")
        )
        self.assertEqual(report["rows"], items)
        self.assertEqual(report["totals"]["low"], 2)
        for opts in (
            dict(sort="does_not_exist"),
            dict(direction="sideways"),
            dict(state="none"),
            dict(q="x" * 121),
            dict(limit=True),
            dict(offset=-1),
            dict(extra=4),
        ):
            with self.assertRaises(Problem):
                self.app.act(viewer, "query", opts)

    def test_worker_reuses_and_recovers(self):
        db.plan("create", "editor", self.app.m, ["X", "item", "1", "2", "4"])
        worker = db.planner.child

        def send(i):
            try:
                db.plan(
                    "create",
                    "editor",
                    self.app.m,
                    ["Y", "مخزون" if i % 2 else "", "1", "2", "4"],
                )
                return True
            except Problem as e:
                self.assertEqual(e.status, 422)
                return False

        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            self.assertEqual(list(pool.map(send, range(40))), [False, True] * 20)
        self.assertIs(worker, db.planner.child)
        worker.kill()
        worker.wait(timeout=5)
        self.assertTrue(send(1))
        self.assertIsNot(worker, db.planner.child)

    def test_reference_integrity_and_eager_loading(self):
        item = self.app.act(admin, "create", sample(stock=0))
        folder = Path(sandbox.name) / "inspection"
        subprocess.run(
            [
                sys.executable,
                "manage.py",
                "startapp",
                "inspection",
                "--belongs-to",
                "inventory",
            ],
            check=True,
            cwd=ROOT,
            capture_output=True,
        )
        with (
            patch.object(db, "APPDIR", folder),
            patch.object(db, "APP", "inspection"),
            patch("bloodjango.service.APP", "inspection"),
        ):
            self.assertTrue(db.make())
            db.migrate()
            linked = Resources(db.ready())
            for key in (0, item["id"] + 999):
                with self.assertRaises(Problem):
                    linked.act(
                        editor,
                        "create",
                        dict(fields=dict(name="Invalid", product_id=key)),
                    )
            cards = [
                linked.act(
                    editor,
                    "create",
                    dict(fields=dict(name=title, product_id=item["id"])),
                )
                for title in ("First", "Second")
            ]
            self.assertEqual(
                linked.act(viewer, "lookup", {"field": "product_id", "q": item["sku"]})[
                    "rows"
                ],
                [item],
            )
            page = linked.act(viewer, "query", {})
            self.assertEqual(page["related"], {"product_id": {str(item["id"]): item}})
            self.assertEqual(page["rows"], cards[::-1])
            with self.assertRaises(Problem):
                linked.act(viewer, "lookup", {"field": "unknown"})
        with self.assertRaises(Problem) as err:
            self.app.act(admin, "delete", item)
        self.assertEqual(err.exception.status, 409)

    def test_bilingual_validation(self):
        draft = self.app.act(admin, "studio.read", {})
        for labels in (
            {"bad": ["x", "y"]},
            {"name": ["<name>", "اسم"]},
            {"sku": ["missing"]},
        ):
            with self.assertRaises(Problem):
                self.app.act(
                    admin,
                    "studio.save",
                    dict(draft, layout=dict(draft["layout"], labels=labels)),
                )

    def test_stdio_receipt(self):
        item = self.app.act(admin, "create", sample())
        data = self.receipt(item)
        out = self.pipe(
            "stdio",
            [
                dict(method="login", params=account("editor")),
                dict(method="batch.preview", params=data),
                dict(method="batch.apply", params=data),
                dict(method="query", params={"q": item["sku"]}),
            ],
        )
        self.assertFalse(out[1]["result"]["committed"])
        self.assertTrue(out[2]["result"]["committed"])
        self.assertEqual(out[3]["result"]["rows"][0]["stock"], 5)

    def test_mcp_beyond_page_one(self):
        item = self.app.act(admin, "create", sample(stock=0, sku="LAST-REORDER"))
        with db.connect(True) as c:
            c.db.executemany(
                "INSERT INTO record_product (sku,name,stock,reorder,price) VALUES (?,?,?,?,?)",
                [(f"page-{i}", "Large", 10, 0, 2) for i in range(102)],
            )
        request = {
            "method": "tools/call",
            "params": {
                "name": "low_stock",
                "arguments": {"q": "last-reorder", "limit": 1},
            },
        }
        result = self.pipe("mcp", [request], auth.login(**account(), kind="mcp"))[0][
            "result"
        ]
        self.assertEqual(json.loads(result["content"][0]["text"])["rows"], [item])


class BrowserAPI(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = TestClient(TestServer(web.make_app(8877)))
        await self.client.start_server()
        self.headers = {"Host": "127.0.0.1:8877", "Origin": "http://127.0.0.1:8877"}

    async def asyncTearDown(self):
        await self.client.close()

    async def test_http_query_and_batch_guards(self):
        h = self.headers
        token = (
            (await self.client.post("/login", json=account("editor"), headers=h))
            .cookies["bj"]
            .value
        )
        h["Cookie"] = "bj=" + token
        h["X-CSRF"] = auth.csrf(token)
        data = sample(stock=0)
        item = await (
            await self.client.post("/api/product", json=data, headers=h)
        ).json()
        req = await self.client.get(
            "/api/product/query", params={"q": item["sku"], "state": "low"}, headers=h
        )
        self.assertEqual((await req.json())["rows"], [item])
        body = dict(
            request_id=secrets.token_hex(12),
            reason="Supplier",
            lines=[dict(id=item["id"], revision=1, delta=2)],
        )
        url = "/api/product/batch/"
        self.assertEqual(
            (
                await self.client.post(
                    url + "apply", json=body, headers=dict(h, **{"X-CSRF": "bad"})
                )
            ).status,
            403,
        )
        for phase in ("preview", "apply"):
            response = await self.client.post(url + phase, json=body, headers=h)
            self.assertEqual((await response.json())["committed"], phase == "apply")
        self.assertTrue(
            (
                await (
                    await self.client.post(url + "apply", json=body, headers=h)
                ).json()
            )["replayed"]
        )
        self.assertEqual(
            (
                await self.client.get("/api/product/query?sort=unknown", headers=h)
            ).status,
            422,
        )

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
