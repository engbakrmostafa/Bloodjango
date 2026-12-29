"""Exercise the real desktop host on a clean disposable project. No user credentials."""
import asyncio
import os
from pathlib import Path
import shutil
import socket
import sys
import tempfile

root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root))
for name in list(os.environ):
    if name.startswith("BJ_"):
        os.environ.pop(name)

async def verify():
    from bloodjango import desktop,db
    from bloodjango.web import policy
    from manage import seed
    db.migrate()
    seed()
    client=Path(sys.argv[1]).resolve(strict=True)
    # Also verify the actual rendered page, independently of the platform shell.
    with db.connect() as conn:
        assert conn.one("SELECT COUNT(*) AS n FROM record_product")["n"]==6
    requests=[]
    from bloodjango import web as site
    from unittest.mock import patch
    make=site.make_app
    def record(port):
        app=make(port)
        async def check_response(request,response):
            if request.path in ("/","/studio/"):
                assert response.status==200
                assert response.headers["Cache-Control"]==policy["Cache-Control"]
                assert b'id="login"' in response.body
                requests.append(request.path)
        app.on_response_prepare.append(check_response)
        return app
    with patch.object(site,'make_app',record):
        await desktop.run(client,smoke=True)
    assert requests==["/","/studio/"],requests
    with socket.socket() as sock:
        sock.settimeout(1)
        assert sock.connect_ex(("127.0.0.1",8877))!=0
    print("Desktop connected to real Inventory and Studio login pages, then released port 8877")

with tempfile.TemporaryDirectory() as project:
    shutil.copytree(root/"inventory",Path(project)/"inventory")
    os.environ["BJ_PROJECT"]=project
    asyncio.run(verify())
