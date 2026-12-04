#!/usr/bin/env python3
"""Tests for scripts/ats-index-call.py: the $1/week hard cap is enforced in code. No network, no
spend. A mutant that ignores the cap must fail this test (pass its path as argv[1]).

Cases:
  300 jobs (default)      projected $0.90005 <= $1     -> exit 0, call JSON, server cap = 1.0, pinned build
  400 jobs                projected $1.20005 >  $1     -> exit 1, no call printed
  --cap 2                 above the operator's $1      -> exit 1
  333 jobs                projected $0.99905           -> exit 0 (boundary)
  334 jobs                projected $1.00205           -> exit 1 (boundary)
  no --country            the target is never defaulted -> refused (argparse), no call
"""

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = (
    sys.argv[1]
    if len(sys.argv) > 1
    else os.path.join(ROOT, "scripts", "ats-index-call.py")
)


def run(*args):
    return subprocess.run(
        [sys.executable, "-I", SCRIPT, "--country", "CA", *args],
        capture_output=True,
        text=True,
    )


ok = {}
r = run()
try:
    call = json.loads(r.stdout)
except ValueError:
    call = {}
ok["300 jobs allowed, server cap 1.0, pinned build"] = (
    r.returncode == 0
    and call.get("input", {}).get("maxJobs") == 300
    and call.get("callOptions", {}).get("maxTotalChargeUsd") == 1.0
    and call.get("callOptions", {}).get("build") == "1.0.20"
    and call.get("input", {}).get("countries") == ["CA"]
)
r = subprocess.run([sys.executable, "-I", SCRIPT], capture_output=True, text=True)
ok["no --country refused (the target is never defaulted here)"] = (
    r.returncode != 0 and '"actor"' not in r.stdout
)
r = run("--max-jobs", "400")
ok["400 jobs refused"] = (
    r.returncode == 1 and "REFUSED" in r.stdout and '"actor"' not in r.stdout
)
r = run("--cap", "2")
ok["cap above $1 refused"] = r.returncode == 1 and '"actor"' not in r.stdout
ok["333 jobs allowed (boundary)"] = run("--max-jobs", "333").returncode == 0
ok["334 jobs refused (boundary)"] = run("--max-jobs", "334").returncode == 1
for k, v in ok.items():
    print(f"{'ok  ' if v else 'FAIL'} {k}")
print(f"ats-index-call-test: {sum(ok.values())}/{len(ok)} passed")
sys.exit(0 if all(ok.values()) else 1)
