#!/usr/bin/env python3
"""Tests for scripts/grant-age.py: each verdict, a missing record, and exit 0 always."""

import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "scripts", "grant-age.py")
LOGIN = "2026-01-01T00:00:00Z"


def run(login_file, outcome, now):
    p = subprocess.run(
        [sys.executable, "-I", SCRIPT, login_file, outcome, "--now", now],
        capture_output=True,
        text=True,
    )
    return p.returncode, p.stdout.strip()


def main():
    fails = []
    d = tempfile.mkdtemp()
    rec = os.path.join(d, "kws-headless-login")
    open(rec, "w").write(LOGIN + "\n")
    cases = [
        ("ok after 336 h -> SLIDING", rec, "ok", "2026-01-15T01:00:00Z", "SLIDING"),
        (
            "fail before 336 h -> SHORTER",
            rec,
            "fail",
            "2026-01-08T00:00:00Z",
            "SHORTER",
        ),
        ("fail at 337 h -> ABSOLUTE", rec, "fail", "2026-01-15T01:00:00Z", "ABSOLUTE"),
        ("ok at 168 h -> OPEN", rec, "ok", "2026-01-08T00:00:00Z", "age 168 h"),
        ("no record -> unknown", os.path.join(d, "absent"), "ok", LOGIN, "age unknown"),
    ]
    for name, f, outcome, now, needle in cases:
        rc, out = run(f, outcome, now)
        ok = rc == 0 and needle in out
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
        if not ok:
            fails.append(name)
            print("   ", rc, out)
    print("grant-age-test: " + ("PASS" if not fails else f"{len(fails)} failure(s)"))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
