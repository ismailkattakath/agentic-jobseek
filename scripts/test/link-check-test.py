#!/usr/bin/env python3
"""Tests for scripts/link-check.py against a local HTTP server (no internet). Synthetic links only.

Cases:
  a Docs link       printed as DRIVE <id>, never fetched
  a live page       200            -> OK
  a removed page    404            -> DEAD, exit 1
  only live links                  -> exit 0
"""

import http.server
import os
import subprocess
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "scripts", "link-check.py")


class H(http.server.BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.send_response(200 if self.path == "/live" else 404)
        self.end_headers()

    do_GET = do_HEAD

    def log_message(self, *a):
        pass


srv = http.server.HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_port}"
DOC = "https://docs.google.com/document/d/" + "A" * 30 + "/edit"


def run(text):
    p = os.path.join(tempfile.mkdtemp(), "apply.md")
    open(p, "w").write(text)
    return subprocess.run(
        [sys.executable, "-I", SCRIPT, p], capture_output=True, text=True
    )


ok = []
r = run(f"| Acme | [cover]({DOC}) | {base}/live | {base}/gone |\n")
ok.append(f"DRIVE {'A' * 30}" in r.stdout)
ok.append(f"OK 200 {base}/live" in r.stdout)
ok.append(f"DEAD 404 {base}/gone" in r.stdout and r.returncode == 1)
ok.append(run(f"{DOC}\n{base}/live\n").returncode == 0)
names = ["drive link", "live page", "removed page", "only live"]
for n, o in zip(names, ok):
    print(f"{'ok  ' if o else 'FAIL'} {n}")
print(f"link-check-test: {sum(ok)}/{len(ok)} passed")
srv.shutdown()
sys.exit(0 if all(ok) else 1)
