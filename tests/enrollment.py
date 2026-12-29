"""Synthetic first login and Studio round-trip. No QR codes or credentials in artifacts."""
import os
import sys
import tempfile
import shutil
import secrets
import socket
import subprocess
import time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
import pyotp
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
for name in list(os.environ):
    if name.startswith("BJ_"):os.environ.pop(name)
with tempfile.TemporaryDirectory() as folder:
    os.environ["BJ_PROJECT"]=folder
    shutil.copytree(root/"inventory",Path(folder)/"inventory")
    from bloodjango import db,auth,runtime
    from manage import seed
    db.migrate()
    seed()
    password=secrets.token_hex(22)
    auth.create_user("operator","admin",password,"",-1)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    server=subprocess.Popen([sys.executable,"manage.py","runserver","--port",str(port)],cwd=root)
    try:
        with sync_playwright() as engine:
            browser=engine.chromium.launch()
            page=browser.new_page(viewport={"width":390,"height":844})
            page.set_default_timeout(9500)
            failures=[]
            page.on("pageerror",lambda e: failures.append(type(e).__name__))
            address="http://127.0.0.1:"+str(port)
            for _ in range(100):
                try:page.goto(address);break
                except Exception:time.sleep(.1)
            page.fill("[name=username]","operator")
            page.fill("[name=password]",password)
            page.click("#login button")
            expect(page.locator("#setup")).to_be_visible()
            assert page.locator("#qr").evaluate("e=>e.naturalWidth>0")
            assert len(page.locator("#backup").inner_text())==32
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            with db.connect() as c:
                seed=runtime.reveal(c.one("SELECT secret FROM bj_challenges")["secret"])
            page.check("#secured")
            page.fill("[name=code]",pyotp.TOTP(seed).now())
            page.click("#login button")
            expect(page.locator("#body tr")).to_have_count(6)
            page.goto(address+"/studio/")
            page.wait_for_selector("#columns label")
            page.fill("[name=notice]","Delivery at 12")
            page.click("#design .primary")
            expect(page.locator("#publish")).to_be_enabled()
            page.click("#publish")
            expect(page.locator("#version")).to_contain_text("Published")
            page.locator("#databaseTools summary").click()
            page.fill("#field","cost")
            page.select_option("#kind","money")
            page.click("#column button")
            expect(page.locator("#statement")).to_contain_text("ADD COLUMN")
            page.fill("#verify","cost")
            page.click("#applyColumn button")
            expect(page.locator('#columns input[value="cost"]')).to_have_count(1)
            page.goto(address)
            expect(page.locator("#hero")).to_have_text("Delivery at 12")
            expect(page.locator("#body tr")).to_have_count(6)
            assert not failures
            browser.close()
            print("Enrollment, mobile, private key display, migration and live notice OK")
    finally:
        server.terminate()
        server.wait(timeout=10)
