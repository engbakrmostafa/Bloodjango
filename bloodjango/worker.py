"""One bounded, single-flight stdio planner per host process."""

import atexit
import json
import os
import queue
import subprocess
import threading
from concurrent.futures import Future


class Planner:
    def __init__(self):
        self.lock = threading.Lock()
        self.child = None
        atexit.register(self.close)

    @staticmethod
    def pump(child, jobs):
        while (job := jobs.get()) is not None:
            message, answer = job
            try:
                child.stdin.write(message + b"\n")
                child.stdin.flush()
                line = child.stdout.readline(262145)
                if len(line) > 262144 or not line.endswith(b"\n"):
                    raise OSError("no complete planner response")
                answer.set_result(json.loads(line))
            except Exception as exc:
                answer.set_exception(exc)
                return

    def stop(self):
        if self.child is None:
            return
        self.jobs.put(None)
        child, self.child = self.child, None
        if child.poll() is None:
            child.kill()
        child.wait(timeout=3)
        self.thread.join(timeout=3)
        child.stdin.close()
        child.stdout.close()

    def close(self):
        with self.lock:
            self.stop()

    def request(self, binary, payload):
        with self.lock:
            version = binary.stat().st_mtime_ns
            if (
                self.child is None
                or self.child.poll() is not None
                or self.version != version
            ):
                self.stop()
                self.child = subprocess.Popen(
                    [str(binary)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    env={
                        k: v
                        for k, v in os.environ.items()
                        if k.upper()
                        in {
                            "PATH",
                            "SYSTEMROOT",
                            "WINDIR",
                            "TEMP",
                            "TMP",
                            "LANG",
                            "LC_ALL",
                            "LD_LIBRARY_PATH",
                        }
                    },
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                self.version = version
                self.jobs = queue.SimpleQueue()
                self.thread = threading.Thread(
                    target=self.pump, args=(self.child, self.jobs), daemon=True
                )
                self.thread.start()
            future = Future()
            self.jobs.put((payload.encode(), future))
            try:
                return future.result(timeout=10)
            except BaseException:
                self.stop()
                raise


planner = Planner()
