"""Launch a packaged desktop binary against a disposable two-screen fixture."""
import http.server
import subprocess
import sys
import threading
from pathlib import Path

seen = []
class Screen(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path not in ("/", "/studio/"):
            self.send_error(404)
            return
        seen.append(self.path)
        html = b'<!doctype html><html><head><title>Bloodjango Desktop Test</title></head><body><main>Workspace</main></body></html>'
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        self.wfile.write(html)

binary = str(Path(sys.argv[1]).resolve(strict=True))
subprocess.run([binary,"--check"], check=True,timeout=20)
with http.server.ThreadingHTTPServer(("127.0.0.1",8877),Screen) as httpd:
    thread = threading.Thread(target=httpd.serve_forever,daemon=True)
    thread.start()
    try:
        subprocess.run([binary,"--smoke"],check=True,timeout=60)
        assert seen[:2] == ["/","/studio/"], seen
    finally:
        httpd.shutdown()
        thread.join()
print("Desktop origin checks, inventory and Studio navigation passed")
