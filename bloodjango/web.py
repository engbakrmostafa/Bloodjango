"""Single-process loopback browser adapter for the same resources as stdio."""

import asyncio
import os
from . import runtime,assistant,studio,jobs,cache
import sys
import logging
import secrets
import time
from collections import deque

from aiohttp import WSMsgType, web
from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import auth
from .db import ROOT, Problem, check, ready
from .service import Resources, describe

TEMPLATES = Environment(
    loader=FileSystemLoader(ROOT / "bloodjango/templates"),
    autoescape=select_autoescape(),
)
policy = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'; img-src 'self' data: https:; media-src 'self' https:; connect-src 'self' ws://127.0.0.1:*",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-origin",
}
logger = logging.getLogger(__name__)


def make_app(port):
    resource = Resources(ready())
    host = "127.0.0.1:" + str(port)
    origin = "http://" + host
    secure=runtime.deployed()
    if secure:
        runtime.validate()
        origin=runtime.origin()
        host=origin.split("://")[1]
    active = {}
    ai_slots=asyncio.Semaphore(2)
    attempts = deque()
    limit = asyncio.Semaphore(16)

    async def run(fn, *args):
        async with limit:
            return await asyncio.to_thread(fn, *args)

    @web.middleware
    async def guard(req, handler):
        try:
            check(req.host == host, "local host only", 403)
            if req.method not in ("GET", "HEAD") or req.path == "/events":
                check(req.headers.get("Origin") == origin, "origin rejected", 403)
                if req.path != "/events":
                    check(req.content_type == "application/json", "expected JSON", 415)
                    if req.path != "/login":
                        check(
                            secrets.compare_digest(
                                req.headers.get("X-CSRF", "").encode(),
                                auth.csrf(req.cookies.get("bj", "")).encode(),
                            ),
                            "form expired",
                            403,
                        )
            response = await handler(req)
        except Problem as e:
            response = web.json_response({"error": e.message}, status=e.status)
        except (ValueError, UnicodeError):
            response = web.json_response({"error": "invalid data"}, status=400)
        except web.HTTPException as e:
            response = web.Response(status=e.status, text=e.reason)
        except Exception as e:
            logger.error("adapter failure: %s", type(e).__name__)
            response = web.json_response({"error": "operation failed"}, status=500)
        if not response.prepared:
            response.headers.update(policy)
            if secure:
                response.headers["Strict-Transport-Security"]="max-age=31536000"
                response.headers["Content-Security-Policy"]=policy["Content-Security-Policy"].replace("ws://127.0.0.1:*","wss://"+host)
        return response

    app = web.Application(middlewares=[guard], client_max_size=131072)
    routes = web.RouteTableDef()

    async def data(req):
        obj = await req.json()
        check(type(obj) is dict)
        return obj

    @routes.get("/")
    @routes.get("/admin/")
    @routes.get("/studio/")
    async def page(req):
        token = req.cookies.get("bj", "")
        try:
            who = await run(auth.identity, token)
        except Problem:
            who = None
        if req.path == "/studio/" and who:
            check(who["role"] == "admin", "admin only", 403)
        html = TEMPLATES.get_template("index.html").render(
            user=who,
            csrf=auth.csrf(token) if who else "",
            model=resource.m,
            studio=req.path == "/studio/",
        )
        return web.Response(text=html, content_type="text/html")

    @routes.get("/static/{file}")
    async def asset(req):
        name = req.match_info["file"]
        check(
            name in ("console.js","console.css","icon-192.png","icon-512.png","app.js", "site.css", "manifest.webmanifest", "mark.svg"),
            "missing",
            404,
        )
        return web.FileResponse(ROOT / "bloodjango/static" / name)

    @routes.post("/login")
    async def sign_in(req):
        now = time.monotonic()
        while attempts and now - attempts[0] > 60:
            attempts.popleft()
        check(len(attempts) < 20, "try again later", 429)
        attempts.append(now)
        payload = await data(req)
        token=await run(auth.browser_login,payload)
        if isinstance(token,dict):return web.json_response(token)
        res = web.json_response({"ok": True})
        res.set_cookie(
            "bj", token, secure=secure, httponly=True, samesite="Strict", max_age=3600, path="/"
        )
        return res

    @routes.post("/logout")
    async def sign_out(req):
        token = req.cookies.get("bj", "")
        await run(auth.revoke, token)
        for ws, t in list(active.items()):
            if t == token:
                await ws.close()
        res = web.json_response({"ok": True})
        res.del_cookie("bj", path="/")
        return res

    @routes.get("/events")
    async def events(req):
        token = req.cookies.get("bj", "")
        await run(auth.identity, token)
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=2048)
        await ws.prepare(req)
        active[ws] = token
        try:
            while True:
                try:
                    msg = await asyncio.wait_for(ws.receive(), timeout=25)
                    if msg.type != WSMsgType.TEXT:
                        break
                except asyncio.TimeoutError:
                    pass
                try:
                    await run(auth.identity, token)
                except Problem:
                    break
        finally:
            active.pop(ws, None)
            await ws.close()
        return ws

    async def invalidate():
        for ws, token in list(active.items()):
            try:
                await run(auth.identity, token)
                await asyncio.wait_for(ws.send_json({"type": "refresh"}), timeout=1)
            except (Problem, ConnectionError, asyncio.TimeoutError):
                active.pop(ws, None)
                await ws.close()

    @routes.get("/sw.js")
    async def sw(req):
        return web.FileResponse(ROOT/"bloodjango/static/sw.js")

    @routes.get("/healthz")
    async def health(req):
        await run(ready)
        return web.json_response({"ok": True})

    @routes.route("*", "/api/{path:.*}")
    async def api(req):
        nonlocal resource
        user = await run(auth.identity, req.cookies.get("bj", ""))
        parts = req.match_info["path"].split("/")
        method = req.method
        body = await data(req) if method in ("POST", "PUT", "DELETE") else {}
        if parts==["security","recovery"] and method=="POST":
            return web.json_response(await run(auth.rotate_recovery,user,body.get("code")))
        if parts==["screen"] and method=="GET":
            schema=await run(resource.act,user,"schema",{})
            return web.json_response({"format":"bloodjango.screen/1","screen":schema,"items":await run(resource.act,user,"query",{"limit":50})})
        if parts[:1]==["control"] and len(parts)==2:
            check(user["role"]=="admin","admin only",403)
            op=parts[1]
            if op=="status" and method=="GET":
                return web.json_response({"ai":await run(assistant.public),"jobs":await run(jobs.inspect,user),"cache":cache.stats})
            check(method=="POST","POST required",405)
            if op=="settings":result=await run(assistant.save,user,body)
            elif op in ("models","chat"):
                check(not ai_slots.locked(),"assistant busy",429)
                async with ai_slots:result=await assistant.assist(resource,user,op,body)
            elif op=="preview":result=await run(studio.preview_model,resource.m,body)
            elif op=="add":
                result=await run(studio.add_field,resource,user,body)
                resource=Resources(await run(ready))
                await invalidate()
            elif op in ("export","import"):result=await run(studio.transfer,resource,user,op,body)
            elif op=="job":result=await run(jobs.enqueue,user,body.get("kind"),body.get("params",{}))
            elif op=="result":result=await run(jobs.inspect,user,body.get("id"))
            else:check(False,"unknown operation",404)
            return web.json_response(result)
        if parts == ["openapi.json"] and method == "GET":
            return web.json_response(describe(resource.m))
        if parts==[resource.m["model"],"objects"] and method=="POST":
            action="objects"
        elif parts in (["schema"], ["audit"]) and method == "GET":
            action = parts[0]
        elif (
            len(parts) == 2
            and parts[0] == resource.m["model"]
            and parts[1] in ("query", "lookup")
            and method == "GET"
        ):
            action = parts[1]
            body = dict(req.query)
            for key in ("offset", "limit"):
                if key in body:
                    body[key] = int(body[key])
        elif len(parts) == 3 and parts[:2] == [resource.m["model"], "batch"]:
            check(
                method == "POST" and parts[2] in ("preview", "apply"),
                "wrong method",
                405,
            )
            action = "batch." + parts[2]
        elif parts[0] == "studio":
            if method == "GET" and len(parts) == 1:
                action = "studio.read"
            else:
                check(
                    method == "POST"
                    and len(parts) == 2
                    and parts[1] in ("save", "publish", "restore"),
                    "wrong method",
                    405,
                )
                action = "studio." + parts[1]
        else:
            check(parts[0] == resource.m["model"], "missing", 404)
            if len(parts) > 1:
                body["id"] = int(parts[1])
            if len(parts) == 1 and method == "GET":
                body = {
                    "offset": int(req.query.get("offset", "0")),
                    "limit": int(req.query.get("limit", "100")),
                }
            action = {
                (1, "GET"): "list",
                (1, "POST"): "create",
                (2, "GET"): "get",
                (2, "PUT"): "edit",
                (2, "DELETE"): "delete",
            }.get((len(parts), method))
            if len(parts) == 3 and parts[2] == "adjust" and method == "POST":
                action = "adjust"
            check(action, "wrong method", 405)
        result = await run(resource.act, user, action, body)
        if action in (
            "edit",
            "batch.apply",
            "create",
            "adjust",
            "delete",
            "studio.publish",
        ):
            await invalidate()
        return web.json_response(result)

    app.add_routes(routes)
    return app


def start(port, open_browser=False):
    def announce(message):
        print(message)
        if open_browser and not runtime.deployed():
            import webbrowser

            webbrowser.open(f"http://127.0.0.1:{port}/")

    # The loopback host only needs sockets. On Windows the proactor can call
    # shutdown() after Chromium has already reset a closed tab's socket.
    loop = asyncio.SelectorEventLoop() if sys.platform == "win32" else None
    web.run_app(
        make_app(port),
        loop=loop,
        host="0.0.0.0" if runtime.deployed() and os.getenv("BJ_CONTAINER")=="1" else "127.0.0.1",
        port=port,
        access_log=None,
        print=announce,
    )
