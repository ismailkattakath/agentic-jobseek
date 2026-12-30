#!/usr/bin/env python3
"""Tests for scripts/posting-watch.py on a local HTTP server and a fabricated Drive folder
(Acme Corp, made-up paths; no real posting, no network beyond 127.0.0.1 and a .invalid name).

Cases:
  probe        open / changed (no marker, 404, redirect elsewhere) / blocked (403, challenge) /
               down (503, DNS failure, redirect to the same path)
  run: down    still down -> exit 0, no state, no notification
  run: open    notifies once (stub Task), writes watch.state.json; the next run does not notify
  run: fail    a failed Task step -> exit 3 and NO state (the next run retries)
  run: expired a watch past its until date is skipped, exit 0
  dry run      probes, never notifies or writes state
  preflight    a watch.json that does not parse -> exit 1
"""

import http.server
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "scripts", "posting-watch.py")
MARK = "Apply for this job"


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body="", headers=()):
        self.send_response(code)
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):
        p = self.path
        if p == "/jobs/1/open":
            self.send(200, f"<html><body><h1>Engineer</h1><a>{MARK}</a></body></html>")
        elif p == "/jobs/1/nomark":
            self.send(200, "<html><body>Search all jobs</body></html>")
        elif p == "/jobs/1/gone":
            self.send(404, "not found")
        elif p == "/jobs/1/moved":
            self.send(302, "", [("Location", "/jobs/search")])
        elif p == "/jobs/1/loop":
            self.send(302, "", [("Location", "/jobs/1/loop/")])
        elif p == "/jobs/1/forbidden":
            self.send(403, "forbidden")
        elif p == "/jobs/1/challenge":
            self.send(200, "<html>Please verify you are human (captcha)</html>")
        else:
            self.send(503, "unavailable")


def load():
    spec = importlib.util.spec_from_file_location("posting_watch", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    fails = []

    def check(ok, label):
        print(("  ok    " if ok else "  FAIL  ") + label)
        if not ok:
            fails.append(label)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    pw = load()
    pw.TIMEOUT = 5

    cases = {
        "/jobs/1/open": "open",
        "/jobs/1/nomark": "changed",
        "/jobs/1/gone": "changed",
        "/jobs/1/moved": "changed",
        "/jobs/1/loop": "down",
        "/jobs/1/forbidden": "blocked",
        "/jobs/1/challenge": "blocked",
        "/jobs/1/busy": "down",
    }
    for path, want in cases.items():
        got, detail = pw.probe(base + path, MARK)
        check(got == want, f"probe {path}: {want} (got {got}: {detail})")
    got, _ = pw.probe("http://careers-acme.invalid/jobs/1/job", MARK)
    check(got == "down", f"probe DNS failure: down (got {got})")

    with tempfile.TemporaryDirectory() as d:
        drive = os.path.join(d, "drive")
        role = os.path.join(drive, "applications", "acme-corp", "staff-engineer")
        os.makedirs(role)
        open(os.path.join(role, "status.md"), "w").write(
            '---\ncompany: "Acme Corp"\nrole: "Staff Engineer"\nstage: "ready to apply"\n---\n'
        )
        wf = os.path.join(role, "watch.json")
        sf = os.path.join(role, "watch.state.json")
        log = os.path.join(d, "prompts.txt")
        stub = os.path.join(d, "stub.py")
        open(stub, "w").write(
            "import sys\nopen(sys.argv[1], 'a').write(sys.stdin.read() + '\\n---\\n')\n"
            "print('TASK: t-1') if sys.argv[2] == 'ok' else sys.exit(1)\n"
        )

        NOTE = "Score the résumé on this posting; send the scores on."

        def watch(path, until="2027-01-16"):
            json.dump(
                {"url": base + path, "until": until, "expect": MARK, "note": NOTE},
                open(wf, "w"),
            )

        def run(*extra, notify="ok", today="2027-01-10"):
            env = dict(os.environ, JOBSEEK_DRIVE_DIR=drive)
            env["JOBSEEK_WATCH_NOTIFY"] = f"{sys.executable} {stub} {log} {notify}"
            r = subprocess.run(
                [sys.executable, SCRIPT, "--today", today, *extra],
                capture_output=True,
                text=True,
                env=env,
                timeout=120,
            )
            return r.returncode, r.stdout + r.stderr

        def prompts():
            return open(log).read().count("---") if os.path.exists(log) else 0

        watch("/jobs/1/busy")
        rc, out = run()
        check(
            rc == 0 and not os.path.exists(sf) and prompts() == 0,
            f"run down: exit 0, nothing written ({rc})",
        )

        watch("/jobs/1/open")
        rc, out = run("--dry-run")
        check(
            rc == 0 and not os.path.exists(sf) and prompts() == 0,
            "dry run: probes only",
        )

        rc, out = run(notify="fail")
        check(rc == 3 and not os.path.exists(sf), f"run fail: exit 3, no state ({rc})")

        rc, out = run()
        st = json.load(open(sf)) if os.path.exists(sf) else {}
        check(
            rc == 0 and st.get("state") == "open" and st.get("task") == "TASK: t-1",
            f"run open: state written ({rc}: {out.strip()[-120:]})",
        )
        p = open(log).read()
        check(
            "Key: acme-corp/staff-engineer#portal" in p and "Acme Corp" in p,
            "Task prompt carries the dedupe key and the company",
        )
        check(NOTE in p, "open: the watch's note joins the Task notes")
        check(
            NOTE not in pw.task_prompt("k", "Acme", "Role", "u", "changed", "d", NOTE),
            "changed: the note stays out (the posting is gone)",
        )
        n = prompts()
        rc, out = run()
        check(
            rc == 0 and prompts() == n and "notified already" in out,
            "notifies once: second run is silent",
        )

        os.remove(sf)
        watch("/jobs/1/open", until="2027-01-16")
        rc, out = run(today="2027-01-17")
        check(
            rc == 0 and not os.path.exists(sf) and "expired" in out,
            "expired watch skipped",
        )

        open(wf, "w").write("{not json")
        rc, out = run()
        check(rc == 1, f"preflight: bad watch.json exits 1 ({rc})")

    srv.shutdown()
    print(f"posting-watch-test: {'PASS' if not fails else f'{len(fails)} FAIL'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
