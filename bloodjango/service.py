"""Model resources, stock journal, and versioned server-driven views."""

import json
import re
import time
import uuid

from .db import APP, Problem, check, connect, packed, plan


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
        "title": "Inventory",
        "title_ar": "المخزون",
        "accent": "teal",
        "compact": False,
        "metrics": True,
        "journal": True,
        "columns": first,
    }
    return {
        "version": row["version"] if row else 0,
        "layout": json.loads(row["content"]) if row else base,
        "state": row["state"] if row else "published",
    }


def check_layout(layout, m):
    check(
        isinstance(layout, dict)
        and set(layout)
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
    return layout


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
                audit(db, user, "studio." + action, detail={"version": version})
            return dict(
                get_layout(db, self.m, True),
                history=db.all(
                    "SELECT version,author,stamp FROM bj_studio WHERE app=? AND state='published' ORDER BY version DESC LIMIT 20",
                    (APP,),
                ),
            )

    def act(self, user, op, d):
        check(type(d) is dict)
        role = user["role"]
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
            else {"type": "integer", "maximum": f["limit"], "minimum": 0}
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
    route(root + "/{id}", "get")
    route(root + "/{id}", "put", {"fields": attrs, "revision": integer})
    route(root + "/{id}", "delete", {"revision": integer})
    if any(f["kind"] == "stock" for f in m["fields"]):
        route(
            root + "/{id}/adjust",
            "post",
            {"revision": integer, "delta": {"type": "integer"}},
        )
    return {
        "openapi": "3.1.0",
        "info": {"title": m["model"], "version": "0.1.0"},
        "paths": paths,
        "components": {
            "securitySchemes": {
                "session": {"type": "apiKey", "in": "cookie", "name": "bj"}
            }
        },
        "security": [{"session": []}],
    }
