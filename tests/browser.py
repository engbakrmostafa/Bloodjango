"""Optional Playwright test, isolated from any existing database."""

import os
for _key in ("BJ_ENV","BJ_MASTER_KEY","BJ_MASTER_KEY_FILE","BJ_POSTGRES_DSN_FILE","BJ_REDIS","BJ_REDIS_FILE","BJ_ORIGIN"):
    os.environ.pop(_key,None)
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
with tempfile.TemporaryDirectory() as sandbox:
    os.environ["BJ_PROJECT"] = sandbox
    os.environ.pop("BJ_POSTGRES_DSN", None)
    os.environ["BJ_APP"] = "inventory"
    shutil.copytree(ROOT / "inventory", Path(sandbox) / "inventory")
    import pyotp

    from bloodjango import auth, db
    from manage import seed

    db.migrate()
    seed()
    key = pyotp.random_base32()
    pwd = secrets.token_urlsafe(32)
    auth.create_user("operator", "admin", pwd, key, -1)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    linked = "--linked" in sys.argv
    if linked:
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
        )
        os.environ["BJ_APP"] = "inspection"
        for command in ("makemigrations", "migrate"):
            subprocess.run([sys.executable, "manage.py", command], check=True, cwd=ROOT)
    proc = subprocess.Popen(
        [sys.executable, "manage.py", "runserver", "--port", str(port)], cwd=ROOT
    )
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            context = b.new_context(viewport={"width": 1280, "height": 900})
            page = context.new_page()
            page.set_default_timeout(6000)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            addr = "http://127.0.0.1:" + str(port)
            for i in range(50):
                try:
                    page.goto(addr)
                    break
                except Exception:
                    time.sleep(0.2)
            page.fill("[name=username]", "operator")
            page.fill("[name=password]", pwd)
            page.fill("[name=code]", pyotp.TOTP(key).now())
            page.click("#login button")
            if linked:
                page.wait_for_selector("#new")
                page.click("#new")
                page.locator("#inputs input[type=search]").fill("HD-200")
                expect(page.locator("#inputs select option")).to_have_count(2)
                page.select_option("#inputs select", index=1)
                page.fill("#edit input[name=name]", "Inspection A")
                page.click("#confirm")
                expect(page.locator("#body")).to_contain_text("HDMI adapter")
                expect(page.locator("#body")).to_contain_text("Inspection A")
                page.click("#logout")
                assert not errors, errors
                b.close()
                print("Browser linked form and lookup OK")
            else:
                expect(page.locator("#body tr")).to_have_count(6)
                if os.getenv("BJ_SHOTS"):
                    page.screenshot(
                        path=os.path.join(os.environ["BJ_SHOTS"], "desktop.png"),
                        full_page=True,
                    )
                page.click("#new")
                for k, v in dict(
                    name="Travel case",
                    sku="TR-12",
                    stock="3",
                    reorder="2",
                    price="35.10",
                ).items():
                    page.fill("#edit [name=" + k + "]", v)
                page.click("#confirm")
                expect(page.locator("#body")).to_contain_text("TR-12")
                page.locator("#body tr").first.locator("button").first.click()
                page.fill("[name=delta]", "-1")
                page.click("#confirm")
                expect(page.locator("#body tr").first.locator(".low")).to_have_text("2")
                page.fill("#search", "HD-200")
                expect(page.locator("#body tr")).to_have_count(1)
                expect(
                    page.locator("#stats .metric").first.locator("strong")
                ).to_have_text("1")
                page.fill("#search", "")
                page.select_option("#state", "empty")
                expect(page.locator("#body")).to_contain_text("KB-014")
                expect(page.locator("#body tr")).to_have_count(1)
                page.select_option("#state", "all")
                expect(page.locator("#body tr")).to_have_count(7)
                page.locator(".pick input").nth(0).check()
                page.locator(".pick input").nth(1).check()
                page.click("#batch")
                page.fill("#reason", "Shipment A")
                page.locator("#lines input").nth(0).fill("3")
                page.locator("#lines input").nth(1).fill("-2")
                page.click("#apply")
                expect(page.locator("#lines output").first).to_contain_text("5")
                expect(page.locator("#body tr").first.locator(".low")).to_have_text("2")
                page.click("#apply")
                expect(page.locator("#receipt")).not_to_be_visible()
                expect(page.locator("#changes")).to_contain_text("Shipment A")
                page.goto(addr + "/studio/")
                page.wait_for_selector("#columns label")
                page.fill("[name=title]", "Warehouse")
                page.click("#design summary")
                page.fill('#captions [data-key="name"][data-lang="0"]', "Item title")
                page.fill('#captions [data-key="name"][data-lang="1"]', "اسم المنتج")
                page.click("#design .primary")
                expect(page.locator("#publish")).to_be_enabled()
                other = page.context.new_page()
                other.goto(addr)
                expect(other.locator("#heading")).to_have_text("Inventory")
                expect(other.locator("#labels")).not_to_contain_text("Item title")
                page.click("#publish")
                expect(other.locator("#labels")).to_contain_text("Item title")
                other.close()
                expect(page.locator("#version")).to_contain_text("Published")
                page.goto(addr)
                expect(page.locator("#heading")).to_have_text("Warehouse")
                page.set_viewport_size({"width": 390, "height": 844})
                page.click("#lang")
                expect(page.locator("html")).to_have_attribute("dir", "rtl")
                expect(page.locator("#body tr")).to_have_count(7)
                expect(
                    page.locator("#body tr").first.locator("td").nth(2)
                ).to_have_attribute("data-label", "اسم المنتج")
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= window.innerWidth"
                )
                if os.getenv("BJ_SHOTS"):
                    page.screenshot(
                        path=os.path.join(os.environ["BJ_SHOTS"], "mobile.png")
                    )
                page.click("#logout")
                page.wait_for_selector("#login")
                assert not errors, errors
                b.close()
                print(
                    "Browser OK: TOTP, create, filter, batch, draft, live bilingual labels, RTL 390, logout"
                )
    finally:
        proc.terminate()
        proc.wait(timeout=10)
