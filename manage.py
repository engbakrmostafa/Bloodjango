#!/usr/bin/env python3
"""Bloodjango developer commands. Run from your repository root."""

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def model_checks():
    from bloodjango.db import plan, schema

    m = schema()
    cells = ["x" if f["kind"] == "text" else "1" for f in m["fields"]]
    plan("create", "editor", m, cells)
    for i, f in enumerate(m["fields"]):
        bad = cells.copy()
        bad[i] = " " if f["kind"] == "text" else str(f["limit"] + 1)
        try:
            plan("create", "editor", m, bad)
        except Problem as err:
            if err.status != 422:
                raise
        else:
            raise AssertionError("invalid field accepted")
    print(f"{len(cells) + 1} generated validation checks passed")


from bloodjango.db import (
    APPDIR,
    CORE,
    PROJECT,
    ROOT,
    Problem,
    check,
    connect,
    make,
    migrate,
    ready,
)


def source_version():
    import hashlib

    digest = hashlib.sha256()
    for path in sorted((ROOT / "core").glob("*.blood")):
        digest.update(path.read_bytes())
    return digest.hexdigest()


def build():
    blood = shutil.which("blood")
    check(blood, "install Blood 0.0.26 and add it to PATH")
    for args in (["check"], ["test"], ["build", "--release", "-o", str(CORE)]):
        subprocess.run([blood, *args], cwd=ROOT / "core", check=True)
    (ROOT / "bj-core.version").write_text(source_version(), encoding="ascii")


def seed():
    from bloodjango.service import Resources

    service = Resources(ready())
    check(
        [f["name"] for f in service.fields]
        == ["sku", "name", "stock", "reorder", "price"],
        "inventory example only",
    )
    with connect() as c:
        check(
            c.one("SELECT username FROM bj_users WHERE role='admin'") is None,
            "seed before enrolling users",
        )
    admin = {"username": "sample", "role": "admin"}
    if service.act(admin, "list", {}):
        return
    for row in [
        ("CB-120", "Braided USB-C cable", 24, 8, 17500),
        ("HD-200", "HDMI adapter", 4, 5, 32000),
        ("ST-810", "Laptop stand", 8, 3, 88000),
        ("KB-014", "Compact keyboard", 0, 3, 125000),
        ("CH-065", "65 W wall charger", 12, 4, 69500),
        ("MS-210", "Wireless mouse", 18, 6, 47500),
    ]:
        service.act(
            admin,
            "create",
            {"fields": dict(zip(["sku", "name", "stock", "reorder", "price"], row))},
        )


def main():
    if hasattr(os, "umask"):
        os.umask(0o077)
    p = argparse.ArgumentParser(prog="bloodjango")
    cmd = p.add_subparsers(dest="cmd", required=True)
    for c in [
        "build",
        "test",
        "check",
        "makemigrations",
        "migrate",
        "seed",
        "stdio",
        "mcp",
        "mcp-token",
        "benchmark",
    ]:
        cmd.add_parser(c)
    cmd.add_parser("launch").add_argument("--desktop",action="store_true")
    cmd.add_parser("worker").add_argument("--once",action="store_true")
    cmd.add_parser("check-deploy")
    cmd.add_parser("new").add_argument("project")
    scaffold = cmd.add_parser("startapp")
    scaffold.add_argument("name")
    scaffold.add_argument("--belongs-to", metavar="APP")
    cmd.add_parser("runserver").add_argument("--port", default=8877, type=int)
    for k in ["createuser", "createsuperuser"]:
        u = cmd.add_parser(k)
        u.add_argument("username", nargs="?", default="admin")
        if k == "createuser":
            u.add_argument(
                "--role", choices=["viewer", "editor", "admin"], default="viewer"
            )
    a = p.parse_args()
    if a.cmd == "build":
        build()
    elif a.cmd=="worker":
        from bloodjango.jobs import worker
        ready()
        worker(a.once)
    elif a.cmd=="check-deploy":
        from bloodjango.runtime import validate
        validate()
        print("Production configuration checks passed")
    elif a.cmd == "new":
        dest = Path(a.project).resolve()
        dest.mkdir()
        for name in ["bloodjango", "core", "inventory", "tests", "docs", "deploy", "mobile"]:
            shutil.copytree(
                ROOT / name,
                dest / name,
                ignore=shutil.ignore_patterns(
                    "__pycache__", ".blood", "*.exe", "*.pdb", "*.log", "*.db", "*.obj"
                ),
            )
        for name in [
            "manage.py",
            "requirements.txt",
            "Dockerfile", "compose.yaml", ".dockerignore", ".gitattributes",
            ".gitignore",
            "LICENSE",
            "README.md",
            "Start.cmd", "StartDesktop.cmd",
            "SECURITY.md",
        ]:
            shutil.copy2(ROOT / name, dest / name)
    elif a.cmd == "startapp":
        import re

        check(a.name not in {"schema","studio","audit","control","screen","security"} and re.fullmatch("[a-z][a-z0-9_]{0,39}", a.name))
        links = []
        if a.belongs_to:
            from bloodjango.db import schema

            check(re.fullmatch("[a-z][a-z0-9_]{0,39}", a.belongs_to), "invalid app")
            parent = schema(PROJECT / a.belongs_to / "model.json")["model"]
            check(parent != a.name and len(parent) <= 37, "invalid reference")
            links.append(
                {
                    "name": parent + "_id",
                    "kind": "reference",
                    "target": parent,
                    "limit": 999999999999999,
                    "unique": False,
                }
            )
        folder = PROJECT / a.name
        folder.mkdir()
        (folder / "model.json").write_text(
            json.dumps(
                {
                    "model": a.name,
                    "fields": [
                        *links,
                        {"name": "name", "kind": "text", "limit": 128, "unique": False},
                    ],
                },
                indent=2,
            ),
            encoding="utf8",
        )
        print("Set BJ_APP=" + a.name + " before running makemigrations and migrate.")
    elif a.cmd == "makemigrations":
        print("Created migration" if make() else "No changes")
    elif a.cmd == "migrate":
        migrate(local_setup=True)
        print("Schema current")
    elif a.cmd == "seed":
        seed()
    elif a.cmd in ("createuser", "createsuperuser"):
        from bloodjango.auth import enroll

        ready()
        enroll(a.username, getattr(a, "role", "admin"))
    elif a.cmd == "mcp-token":
        from bloodjango.auth import login

        check(sys.stdin.isatty() and sys.stdout.isatty(), "use a private terminal")
        print(
            login(
                input("Username: "),
                getpass.getpass("Password: "),
                getpass.getpass("Code: "),
                "mcp",
            )
        )
    elif a.cmd in ("stdio", "mcp"):
        from bloodjango.stdio import serve

        serve(a.cmd == "mcp")
    elif a.cmd == "launch":
        if a.desktop:
            from bloodjango import desktop
            client = desktop.executable()
        marker = ROOT / "bj-core.version"
        if (
            not CORE.is_file()
            or not marker.exists()
            or marker.read_text(encoding="ascii") != source_version()
        ):
            build()
        from bloodjango.auth import enroll
        from bloodjango.web import start

        migrate(local_setup=True)
        with connect() as c:
            first = not c.one("SELECT username FROM bj_users WHERE role='admin'")
        if first:
            if APPDIR.name == "inventory":
                seed()
            if os.name == "nt":
                subprocess.run(["chcp.com", "65001"], capture_output=True)
                sys.stdout.reconfigure(encoding="utf-8")
            print("First setup - create the password for admin. Typing is hidden.")
            print("Then sign in with the code field blank to set up your authenticator.")
            enroll("admin", "admin")
            if os.name == "nt":
                subprocess.run(["cmd.exe", "/c", "cls"])
        import threading
        from bloodjango.jobs import worker
        threading.Thread(target=worker,daemon=True).start()
        if a.desktop:
            desktop.launch(client)
        else:
            start(8877, open_browser=True)
    elif a.cmd == "runserver":
        from bloodjango.web import start

        check(1024 <= a.port <= 65535)
        start(a.port)
    elif a.cmd == "test":
        model_checks()
        subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
            check=True,
            cwd=ROOT,
        )
    elif a.cmd == "benchmark":
        import statistics
        import time

        from bloodjango.db import plan, prepared, schema
        from bloodjango.worker import planner

        m = schema()
        for label, cold in (("fresh process", True), ("persistent stdio", False)):
            ms = []
            for _ in range(50):
                prepared.cache_clear()
                if cold:
                    planner.close()
                t = time.perf_counter()
                plan("list", "viewer", m)
                ms.append((time.perf_counter() - t) * 1000)
            print(
                f"{label}: 50 uncached plans, median {statistics.median(ms):.3f} ms, p95 {sorted(ms)[47]:.3f} ms"
            )
    else:
        ready()
        print("Core and schema ready")


if __name__ == "__main__":
    try:
        main()
    except Problem as e:
        sys.exit(e.message)
