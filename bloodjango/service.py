"""Model resources, stock journal, and versioned server-driven views."""

import json
import re
import sqlite3
import time
import uuid
from . import cache, studio, jobs
from .runtime import bump
from contextlib import contextmanager

from .db import APP, PG, fingerprint, Problem, check, connect, packed, plan


def number(n, low=1, high=2**62):
    check(type(n) is int and low <= n <= high, "invalid number")
    return n


def audit(db, user, action, row_id=0, detail=None):
    db.execute(
        "INSERT INTO bj_audit VALUES(?,?,?,?,?,?,?)",
        (
            APP,
            uuid.uuid4().hex,
            time.time_ns() // 1000,
            user["username"],
            action,
            row_id,
            packed(detail or {}),
        ),
    )


def get_layout(db, model, draft=False):
    row = db.one(
        "SELECT * FROM bj_studio WHERE app=? "
        + ("" if draft else "AND state='published' ")
        + "ORDER BY version DESC LIMIT 1",
        (APP,),
    )
    first = [f["name"] for f in model["fields"]]
    base = {
        "title": "Inventory"
        if model["model"] == "product"
        else model["model"].replace("_", " ").title(),
        "title_ar": "المخزون" if model["model"] == "product" else model["model"],
        "accent": "teal",
        "compact": False,
        "metrics": True,
        "journal": True,
        "columns": first,
        "labels": {},
    }
    content = json.loads(row["content"]) if row else base
    content.setdefault("labels", {})
    studio.extensions(content,model)
    return {
        "version": row["version"] if row else 0,
        "layout": content,
        "state": row["state"] if row else "published",
    }


def check_layout(layout, m):
    check(
        isinstance(layout, dict)
        and set(layout) - {"labels",*studio.DEFAULTS}
        == {"title", "title_ar", "accent", "compact", "metrics", "journal", "columns"}
    )
    for k in ["title", "title_ar"]:
        v = layout[k]
        check(
            type(v) is str
            and v.strip()
            and len(v) <= 54
            and not re.search(r"[<>\x00-\x1f]", v),
            "invalid heading",
        )
    check(layout["accent"] in ("teal", "plum", "blue", "rust"))
    for k in ["compact", "metrics", "journal"]:
        check(type(layout[k]) is bool)
    cols = layout["columns"]
    known = [f["name"] for f in m["fields"]]
    check(
        type(cols) is list
        and cols
        and all(k in known for k in cols)
        and len(cols) == len(set(cols)),
        "choose at least one distinct field",
    )
    labels = layout.get("labels", {})
    check(type(labels) is dict and labels.keys() <= set(known), "unknown label field")
    for pair in labels.values():
        check(
            type(pair) is list
            and len(pair) == 2
            and all(
                isinstance(title, str)
                and len(title) <= 40
                and not re.search(r"[<>\x00-\x1f]", title)
                for title in pair
            ),
            "invalid bilingual labels",
        )
    return studio.extensions(layout,m)


class Snapshot:
    """Reuse one read transaction for a report or a sequence of related reads."""

    def __init__(self, db, model, role):
        self.db, self.m, self.role = db, model, role
        self.fields = model["fields"]
        self._get = plan("get", role, model)
        self._list = plan("list", role, model)

    def get(self, pk):
        row = self.db.one(self._get, [number(pk)])
        check(row, "missing record", 404)
        return row

    @property
    def objects(self):
        from .orm import Query
        return Query(self)

    def latest(self, limit=100, offset=0):
        return self.db.all(
            self._list, [number(limit, 1, 500), number(offset, 0, 10000000)]
        )

    def parent(self, field):
        link = next(
            (f for f in self.fields if f["kind"] == "reference" and f["name"] == field),
            None,
        )
        check(link, "unknown link")
        entry = self.db.one(
            "SELECT definition FROM bj_models WHERE model=?", (link["target"],)
        )
        check(entry, "migrate linked app first", 409)
        return json.loads(entry["definition"])

    def related(self, field, rows):
        model = self.parent(field)
        keys = sorted({number(row[field]) for row in rows})
        if not keys:
            return {}
        sql = plan("many", self.role, model, ["?"] * len(keys))
        return {str(row["id"]): row for row in self.db.all(sql, keys)}

    def query(self, /, **options):
        """Page and aggregates always see a single snapshot."""
        role = self.role
        check(options.keys() <= {"q", "state", "sort", "direction", "offset", "limit"})
        q = options.get("q", "")
        check(isinstance(q, str) and len(q) <= 120 and "\0" not in q, "invalid search")
        q = q.strip()
        sort = options.get("sort", "id")
        direction = options.get("direction", "desc")
        state = options.get("state", "all")
        check(sort in ["id", *(f["name"] for f in self.fields)], "invalid sort")
        check(
            direction in ("asc", "desc") and state in ("all", "low", "empty"),
            "invalid filter",
        )
        limit = number(options.get("limit", 50), 1, 500)
        offset = number(options.get("offset", 0), 0, 10000000)
        choices = (sort, direction, state, "match" if q else "all")
        page = plan("query", role, self.m, choices)
        aggregate = plan("summary", role, self.m, choices)
        args = []
        if q:
            like = (
                "%" + q.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
            )
            args = [like for f in self.fields if f["kind"] == "text"]
        db = self.db
        try:
            totals = db.one(aggregate, args)
        except sqlite3.OperationalError as error:
            if "integer overflow" not in str(error):
                raise
            totals = db.one(plan("summary_exact", role, self.m, choices), args)
        for name in ("units", "worth"):
            if name in totals:
                totals[name] = str(totals[name] or 0)
        rows = db.all(page, [*args, limit, offset])
        related = {
            f["name"]: self.related(f["name"], rows)
            for f in self.fields
            if f["kind"] == "reference"
        }
        return dict(
            rows=rows,
            related=related,
            totals=totals,
            offset=offset,
            limit=limit,
            more=offset + len(rows) < totals["records"],
        )


class Resources:
    def __init__(self, model):
        self.m = model
        self.fields = model["fields"]
        self.stock = next(
            (f["name"] for f in self.fields if f["kind"] == "stock"), None
        )

    def studio(self, user, action, data):
        plan("studio", user["role"], self.m)
        with connect(action != "read") as db:
            head = get_layout(db, self.m, True)
            if action != "read":
                check(
                    number(data.get("version"), 0) == head["version"],
                    "another editor saved changes. Reload Studio",
                    409,
                )
                state = "draft"
                if action == "save":
                    layout = data.get("layout")
                elif action == "publish":
                    check(head["state"] == "draft", "save a draft first", 409)
                    layout = head["layout"]
                    state = "published"
                elif action == "restore":
                    saved = db.one(
                        "SELECT content FROM bj_studio WHERE app=? AND version=? AND state='published'",
                        (APP, number(data.get("restore"))),
                    )
                    check(saved, "version missing", 404)
                    layout = json.loads(saved["content"])
                else:
                    raise Problem(400, "unknown studio action")
                check_layout(layout, self.m)
                version = head["version"] + 1
                db.execute(
                    "INSERT INTO bj_studio VALUES(?,?,?,?,?,?)",
                    (
                        APP,
                        version,
                        state,
                        packed(layout),
                        user["username"],
                        int(time.time()),
                    ),
                )
                if action=="publish": bump(db)
                audit(db, user, "studio." + action, detail={"version": version})
            return dict(
                get_layout(db, self.m, True),
                history=db.all(
                    "SELECT version,author,stamp FROM bj_studio WHERE app=? AND state='published' ORDER BY version DESC LIMIT 20",
                    (APP,),
                ),
            )

    @contextmanager
    def snapshot(self, user):
        role = user["role"]
        plan("list", role, self.m)
        with connect() as db:
            db.execute(
                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
                if PG
                else "BEGIN"
            )
            yield Snapshot(db, self.m, role)

    def batch(self, user, action, data):
        """Fail the entire receipt on any conflict. Replays never issue stock twice."""
        check(self.stock, "stock field required")
        update = plan("adjust", user["role"], self.m)
        get = plan("get", user["role"], self.m)
        check(
            set(data) == {"request_id", "reason", "lines"},
            "expected request_id, reason, lines",
        )
        key, reason, lines = data["request_id"], data["reason"], data["lines"]
        check(
            isinstance(key, str) and re.fullmatch("[a-zA-Z0-9_-]{12,80}", key),
            "invalid receipt key",
        )
        check(
            isinstance(reason, str)
            and reason.strip()
            and len(reason) <= 120
            and not re.search(r"[\x00-\x1f]", reason),
            "enter a short reason",
        )
        check(type(lines) is list and 1 <= len(lines) <= 50, "choose 1 to 50 rows")
        seen = set()
        for line in lines:
            check(type(line) is dict and set(line) == {"id", "revision", "delta"})
            pk = number(line["id"])
            check(pk not in seen, "duplicate row")
            seen.add(pk)
            number(line["revision"])
            check(number(line["delta"], -100000000, 100000000) != 0, "zero change")
        maximum = next(f["limit"] for f in self.fields if f["name"] == self.stock)
        digest = fingerprint(packed(data))
        scope = (APP, user["username"], key)
        commit = action == "batch.apply"
        with connect(True) as db:
            old = db.one(
                "SELECT digest,receipt FROM bj_batches WHERE app=? AND username=? AND request_id=?",
                scope,
            )
            if old:
                check(
                    commit and old["digest"] == digest, "receipt key already used", 409
                )
                return dict(json.loads(old["receipt"]), replayed=True)
            changes = []
            layout=get_layout(db,self.m)["layout"]
            for line in lines:
                pk, rev, delta = line["id"], line["revision"], line["delta"]
                before = db.one(get, (pk,))
                check(
                    before and before["revision"] == rev,
                    f"row {pk} changed, reload first",
                    409,
                )
                qty = before[self.stock] + delta
                check(
                    0 <= qty <= maximum,
                    f"stock outside allowed range for row {pk}",
                    409,
                )
                studio.enforce(layout,{**before,self.stock:qty})
                if commit:
                    after = db.one(update, (delta, pk, rev, delta))
                    check(after, "stock changed during confirmation", 409)
                    audit(
                        db,
                        user,
                        "adjust",
                        pk,
                        dict(
                            before=before,
                            after=after,
                            reason=reason.strip(),
                            receipt=key,
                        ),
                    )
                changes.append(
                    dict(id=pk, before=before[self.stock], after=qty, revision=rev + 1)
                )
            result = dict(
                request_id=key,
                reason=reason.strip(),
                changes=changes,
                committed=commit,
                replayed=False,
            )
            if commit:
                bump(db)
                db.execute(
                    "INSERT INTO bj_batches VALUES(?,?,?,?,?)",
                    (*scope, digest, packed(result)),
                )
            return result

    def act(self, user, op, d):
        check(type(d) is dict)
        role = user["role"]
        if op=="jobs.enqueue":return jobs.enqueue(user,d.get("kind"),d.get("params",{}))
        if op=="jobs.status":return jobs.inspect(user,d.get("id"))
        if op=="objects":
            with self.snapshot(user) as read:
                where=d.get("where",{})
                check(isinstance(where,dict) and "self" not in where)
                qs=read.objects.filter(**where)
                if "sum" in d:return qs.aggregate(d["sum"],d.get("group"))
                if "after" in d:qs=qs.after(d["after"])
                for key in ("order","fields","related"):
                    check(type(d.get(key,[])) is list and all(type(k) is str for k in d.get(key,[])))
                if d.get("order"):
                    check("after" not in d,"keyset requires id order")
                    qs=qs.order_by(*d["order"])
                return qs.values(*d.get("fields",[])).select_related(*d.get("related",[])).all(d.get("limit",100))
        if op == "lookup":
            check(d.keys() <= {"field", "q", "offset", "limit"})
            with self.snapshot(user) as read:
                target = read.parent(d.get("field"))
                lookup = Snapshot(read.db, target, role)
                return lookup.query(**{k: v for k, v in d.items() if k != "field"})
        if op == "query":
            with self.snapshot(user) as read:
                return cache.cached(read.db,user,self.m,d,lambda:read.query(**d))
        if op in ("batch.preview", "batch.apply"):
            return self.batch(user, op, d)
        if op in ("studio.export","studio.import"):
            return studio.transfer(self,user,op[7:],d)
        if op.startswith("studio."):
            return self.studio(user, op[7:], d)
        if op == "schema":
            plan("schema", role, self.m)
            with connect() as db:
                return dict(self.m, **get_layout(db, self.m), user=user)
        if op == "audit":
            plan("list", role, self.m)
            with connect() as db:
                return db.all(
                    "SELECT stamp,username,action,row_id,detail FROM bj_audit WHERE app=? AND action NOT LIKE 'studio.%' ORDER BY stamp DESC LIMIT 30",
                    (APP,),
                )
        check(
            op in ("get", "list", "create", "edit", "adjust", "delete"),
            "unknown operation",
            404,
        )
        args = []
        values = []
        if op in ("create", "edit"):
            row = d.get("fields")
            check(
                type(row) is dict and set(row) == {f["name"] for f in self.fields},
                "field set mismatch",
            )
            for f in self.fields:
                v = row[f["name"]]
                if f["kind"] == "text":
                    check(type(v) is str and "\x00" not in v, f["name"])
                    v = v.strip()
                else:
                    number(v, 0, 999999999999999)
                values.append(str(v))
                args.append(v)
        sql = plan(op, role, self.m, values)
        if op == "list":
            args = [
                number(d.get("limit", 100), 1, 500),
                number(d.get("offset", 0), 0, 10000000),
            ]
            with connect() as db:
                return db.all(sql, args)
        if op != "create":
            key = number(d.get("id"))
            if op == "get":
                with connect() as db:
                    result = db.one(sql, [key])
                    check(result, "missing record", 404)
                    return result
            rev = number(d.get("revision"))
            args += [key, rev]
        if op == "adjust":
            delta = number(d.get("delta"), -100000000, 100000000)
            check(delta != 0 and self.stock, "enter a nonzero stock change")
            args = [delta, key, rev, delta]
        with connect(True) as db:
            before = None
            if op != "create":
                before = db.one(plan("get", role, self.m), [key])
                check(
                    before and before["revision"] == rev,
                    "record changed, refresh first",
                    409,
                )
                if self.stock and op == "edit":
                    check(
                        row[self.stock] == before[self.stock],
                        "use stock adjustment",
                        409,
                    )
                if self.stock and op == "delete":
                    check(before[self.stock] == 0, "empty stock before deleting", 409)
            result = db.one(sql, args)
            check(result, "insufficient stock or stale revision", 409)
            if op!="delete": studio.enforce(get_layout(db,self.m)["layout"],result)
            bump(db)
            audit(
                db,
                user,
                op,
                result["id"],
                {"before": before, "after": result if op != "delete" else None},
            )
            return result


def describe(m):
    types = {
        f["name"]: (
            {"type": "string", "maxLength": f["limit"], "minLength": 1}
            if f["kind"] == "text"
            else {
                "type": "integer",
                "maximum": f["limit"],
                "minimum": 1 if f["kind"] == "reference" else 0,
            }
        )
        for f in m["fields"]
    }
    attrs = {
        "type": "object",
        "properties": types,
        "additionalProperties": False,
        "required": list(types),
    }
    integer = {"type": "integer", "minimum": 1}
    paths = {}

    def route(path, verb, body=None):
        spec = {
            "responses": {
                "200": {"description": "OK"},
                "409": {"description": "Conflict"},
                "422": {"description": "Invalid input"},
            }
        }
        if "{" in path:
            spec["parameters"] = [
                {"name": "id", "in": "path", "required": True, "schema": integer}
            ]
        if body:
            spec["requestBody"] = {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": body,
                            "required": list(body),
                        }
                    }
                },
            }
        if verb != "get":
            spec.setdefault("parameters", []).append(
                {
                    "in": "header",
                    "name": "X-CSRF",
                    "required": True,
                    "schema": {"type": "string"},
                }
            )
        paths.setdefault(path, {})[verb] = spec

    root = "/api/" + m["model"]
    route(root, "get")
    route(root, "post", {"fields": attrs})
    route(root + "/query", "get")
    paths[root + "/query"]["get"]["parameters"] = [
        {"name": name, "in": "query", "schema": spec}
        for name, spec in {
            "q": {"type": "string", "maxLength": 120},
            "state": {"enum": ["all", "low", "empty"]},
            "sort": {"enum": ["id", *types]},
            "direction": {"enum": ["asc", "desc"]},
            "offset": {"type": "integer", "minimum": 0, "maximum": 10000000},
            "limit": {"type": "integer", "minimum": 1, "maximum": 500},
        }.items()
    ]
    route(root + "/{id}", "get")
    route(root + "/{id}", "put", {"fields": attrs, "revision": integer})
    route(root + "/{id}", "delete", {"revision": integer})
    links = [f["name"] for f in m["fields"] if f["kind"] == "reference"]
    if links:
        route(root + "/lookup", "get")
        paths[root + "/lookup"]["get"]["parameters"] = [
            {
                "name": "field",
                "in": "query",
                "required": True,
                "schema": {"enum": links},
            },
            *[
                item
                for item in paths[root + "/query"]["get"]["parameters"]
                if item["name"] in ("q", "limit", "offset")
            ],
        ]
    if any(f["kind"] == "stock" for f in m["fields"]):
        delta = {
            "type": "integer",
            "minimum": -100000000,
            "maximum": 100000000,
            "not": {"const": 0},
        }
        row = {
            "type": "object",
            "required": ["id", "revision", "delta"],
            "additionalProperties": False,
            "properties": {"id": integer, "revision": integer, "delta": delta},
        }
        for suffix in ("/batch/preview", "/batch/apply"):
            route(
                root + suffix,
                "post",
                {
                    "lines": {
                        "type": "array",
                        "items": row,
                        "minItems": 1,
                        "maxItems": 50,
                    },
                    "request_id": {
                        "type": "string",
                        "pattern": "^[a-zA-Z0-9_-]{12,80}$",
                    },
                    "reason": {"type": "string", "minLength": 1, "maxLength": 120},
                },
            )
        route(
            root + "/{id}/adjust",
            "post",
            {"revision": integer, "delta": {"type": "integer"}},
        )
    return {
        "openapi": "3.1.0",
        "info": {"title": m["model"], "version": "0.3.0"},
        "paths": paths,
        "components": {
            "securitySchemes": {
                "session": {"type": "apiKey", "in": "cookie", "name": "bj"}
            }
        },
        "security": [{"session": []}],
    }
