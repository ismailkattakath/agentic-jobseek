#!/usr/bin/env python3
"""Tests for scripts/strategy-check.py on a synthetic evidence store and run. No real data.

Cases:
  approved citation, ATS job id in a posting URL  -> PASS (a URL's UUID is not a citation)
  same, scheme-less link (jobs.example.com/<uuid>) -> PASS
  a bare unknown UUID cited                       -> FAIL "unknown doc_id"
  a pending doc_id cited                          -> FAIL "pending doc_id"
"""

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "scripts", "strategy-check.py")
APPROVED = "11111111-1111-4111-8111-111111111111"
PENDING = "22222222-2222-4222-8222-222222222222"
JOBID = "33333333-3333-4333-8333-333333333333"
UNKNOWN = "44444444-4444-4444-8444-444444444444"


def run(shortlist):
    drive = tempfile.mkdtemp()
    ev = os.path.join(drive, "evidence")
    os.makedirs(ev)
    for state, did in (
        ("approved", APPROVED),
        ("pending", PENDING),
        ("rejected", None),
    ):
        with open(os.path.join(ev, f"{state}.jsonl"), "w") as f:
            if did:
                f.write(json.dumps({"doc_id": did}) + "\n")
    out = tempfile.mkdtemp()
    open(os.path.join(out, "shortlist.md"), "w").write(shortlist)
    open(os.path.join(out, "redteam.md"), "w").write("| EV-1 | claim | fixed |\n")
    p = subprocess.run(
        [sys.executable, "-I", SCRIPT, out, "--min-roles", "1", "--lite"],
        env={**os.environ, "JOBSEEK_DRIVE_DIR": drive},
        capture_output=True,
        text=True,
    )
    return p.returncode, p.stdout


def main():
    fails = []

    def expect(name, shortlist, rc, needle):
        got, out = run(shortlist)
        ok = got == rc and needle in out
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
        if not ok:
            fails.append(name)
            print(out)

    row = f"| 1 | Acme Corp | Staff Engineer | evidence {APPROVED} |"
    expect(
        "ATS job id inside a posting URL is not a citation",
        f"{row} https://jobs.example.com/acme/{JOBID} |\n",
        0,
        "1 distinct doc_ids cited, 1 approved",
    )
    expect(
        "scheme-less posting link is not a citation",
        f"{row} jobs.example.com/acme/{JOBID} https://example.com/1 |\n",
        0,
        "strategy-check: PASS",
    )
    expect(
        "a bare unknown UUID still fails",
        f"{row} {UNKNOWN} https://example.com/1 |\n",
        1,
        f"unknown doc_id {UNKNOWN}",
    )
    expect(
        "a pending id cited as doc_id=<uuid> still fails",
        f"{row} doc_id={PENDING} https://example.com/1 |\n",
        1,
        f"pending doc_id {PENDING}",
    )
    expect(
        "an unknown id cited as evidence/<uuid> still fails",
        f"{row} evidence/{UNKNOWN} https://example.com/1 |\n",
        1,
        f"unknown doc_id {UNKNOWN}",
    )
    expect(
        "a pending doc_id still fails",
        f"{row} {PENDING} https://example.com/1 |\n",
        1,
        f"pending doc_id {PENDING}",
    )
    print(
        "strategy-check-test: " + ("PASS" if not fails else f"{len(fails)} failure(s)")
    )
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
