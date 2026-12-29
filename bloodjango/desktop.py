"""Own the local HTTP server for exactly one desktop client session."""
import asyncio
import os
import sys
from pathlib import Path

from aiohttp import web
from .db import ROOT, check
from . import runtime

def executable():
    check(not runtime.deployed(), "Desktop local mode requires a development workspace")
    if sys.platform == "win32":
        binaries = [ROOT / "Bloodjango-Windows-x64" / "Bloodjango.exe",
                    ROOT / ".tools" / "desktop" / "Bloodjango.exe"]
    elif sys.platform == "darwin":
        binaries = [Path("/Applications/Bloodjango.app/Contents/MacOS/Bloodjango")]
    else:
        binaries = [Path("/usr/bin/bloodjango-desktop")]
    binary = next((p for p in binaries if p.is_file() and os.access(p,os.X_OK)), None)
    check(binary is not None, "Install the Bloodjango desktop client first. See desktop/README.md.")
    return binary

async def run(binary, *, smoke=False):
    from .web import make_app
    check(not runtime.deployed(), "Desktop local mode requires a development workspace")
    runner=web.AppRunner(make_app(8877), access_log=None)
    await runner.setup()
    try:
        try:
            await web.TCPSite(runner,"127.0.0.1",8877).start()
        except OSError:
            check(False,"Port 8877 is unavailable. Stop your local server or open the client directly.")
        # Database, provider and master keys belong only to the server.
        env={k:v for k,v in os.environ.items() if not k.upper().startswith("BJ_")}
        try:
            process=await asyncio.create_subprocess_exec(
                str(binary),"--smoke" if smoke else "--local",env=env)
        except OSError:
            check(False,"Cannot start Bloodjango Desktop")
        try:
            result=await process.wait()
            check(result==0,"Desktop client exited unexpectedly")
        finally:
            if process.returncode is None:
                process.terminate()
                await process.wait()
    finally:
        await runner.cleanup()

def launch(binary):
    # The child process requires the Windows proactor event loop.
    try:
        asyncio.run(run(binary))
    except KeyboardInterrupt:
        pass
