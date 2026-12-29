"""One JSON object per line. No HTTP, prompts or logging on stdout."""

import json
import os
import sys

from .auth import identity, login, revoke
from .db import Problem, check, packed, ready
from .service import Resources


def mcp(req, service):
    method = req.get("method")
    if method == "initialize":
        return {
            "protocolVersion": "2025-06-18",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "bloodjango", "version": "0.3.0"},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {
            "tools": [
                {
                    "name": k,
                    "description": d,
                    "annotations": {"readOnlyHint": True},
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "offset": {
                                "type": "integer",
                                "minimum": 0,
                                "maximum": 10000000,
                            },
                            "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                            "q": {"type": "string", "maxLength": 120},
                        },
                        "additionalProperties": False,
                    },
                }
                for k, d in [
                    ("list_records", "List up to 100 recent records"),
                    (
                        "low_stock",
                        "Search all reorder candidates and return exact totals plus a page of rows",
                    ),
                ]
            ]
        }
    if method == "tools/call":
        params = req.get("params", {})
        check(type(params) is dict)
        args = params.get("arguments", {})
        check(type(args) is dict and args.keys() <= {"offset", "limit", "q"})
        limit = args.get("limit", 100)
        check(type(limit) is int and 1 <= limit <= 100)
        name = params.get("name")
        check(name in ("list_records", "low_stock"))
        user = identity(os.environ.get("BJ_MCP_TOKEN"), "mcp")
        rows = service.act(
            user,
            "query",
            dict(args, limit=limit, state="low" if name == "low_stock" else "all"),
        )
        return {"content": [{"type": "text", "text": packed(rows)}], "isError": False}
    raise Problem(-32601, "unknown method")


def serve(mcp_mode=False):
    service = Resources(ready())
    token = None
    while True:
        line = sys.stdin.buffer.readline(262145)
        if not line or len(line) > 262144:
            return
        ans = {"id": None}
        if mcp_mode:
            ans["jsonrpc"] = "2.0"
        try:
            req = json.loads(line)
            check(isinstance(req, dict))
            ans["id"] = req.get("id")
            method = req.get("method", "")
            check(type(method) is str)
            if mcp_mode:
                check(req.get("jsonrpc") == "2.0")
                if "id" not in req:
                    continue
                result = mcp(req, service)
            else:
                d = req.get("params", {})
                check(type(d) is dict)
                if method == "login":
                    if token:
                        revoke(token)
                        token = None
                    token = login(
                        d.get("username"), d.get("password"), d.get("code"), "stdio"
                    )
                    result = identity(token, "stdio")
                elif method == "logout":
                    revoke(token or "")
                    token = None
                    result = True
                elif method in ("assistant.models", "assistant.chat"):
                    import asyncio
                    from .assistant import assist
                    user=identity(token, "stdio")
                    result=asyncio.run(assist(service,user,method.split(".")[1],d))
                else:
                    result = service.act(identity(token, "stdio"), method, d)
            ans["result"] = result
        except Problem as e:
            ans["error"] = {
                "code": (-32602 if mcp_mode and e.status > 0 else e.status),
                "message": e.message,
            }
        except (ValueError, UnicodeError):
            ans["error"] = {"code": -32700, "message": "invalid JSON"}
        except Exception:
            ans["error"] = {"code": -32603, "message": "internal error"}
        sys.stdout.buffer.write((packed(ans) + "\n").encode())
        sys.stdout.buffer.flush()
