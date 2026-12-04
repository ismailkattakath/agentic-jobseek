#!/usr/bin/env python3
"""Tests for scripts/env-drift.py: synthetic routine, setup script and venv; no network.

Cases:
  everything set, fastembed at the pin  -> "env drift: none"
  a required variable unset             -> reported; an unset OPTIONAL one is not
  fastembed at another version          -> reported
  no venv                               -> reported
  the real routine's table parses       -> at least one required and one optional variable
Every case exits 0 (the check observes the run, it never stops it), and no value is printed.
"""

import os
import stat
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = (
    sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "scripts", "env-drift.py")
)

t = tempfile.mkdtemp()
md = os.path.join(t, "routine.md")
open(md, "w").write(
    "# R\n\n## Inputs\n\n| Variable | Meaning |\n|---|---|\n"
    "| `REQ_ONE` | needed |\n| `OPT_ONE` | ping URL; optional |\n\n### Environment\n\n| `NOT_AN_INPUT` | x |\n"
)
setup = os.path.join(t, "setup.sh")
open(setup, "w").write("pip install --quiet fastembed==9.9.9 onnxruntime==1.0.0\n")


def venv(version):
    d = tempfile.mkdtemp(dir=t)
    os.makedirs(os.path.join(d, "bin"))
    py = os.path.join(d, "bin", "python")
    open(py, "w").write(f"#!/bin/sh\necho {version}\n")
    os.chmod(py, os.stat(py).st_mode | stat.S_IEXEC)
    return d


def run(env, v):
    e = {k: val for k, val in os.environ.items() if k not in ("REQ_ONE", "OPT_ONE")}
    e.update(env)
    return subprocess.run(
        [sys.executable, "-I", SCRIPT, md, "--setup", setup, "--venv", v],
        capture_output=True,
        text=True,
        env=e,
    )


ok = {}
r = run({"REQ_ONE": "s3cret-value"}, venv("9.9.9"))
ok["clean environment: none"] = (
    r.returncode == 0 and r.stdout.strip() == "env drift: none"
)
ok["no value printed"] = "s3cret-value" not in r.stdout + r.stderr
r = run({}, venv("9.9.9"))
ok["required unset reported"] = "REQ_ONE is unset" in r.stdout and r.returncode == 0
ok["optional unset not reported"] = "OPT_ONE" not in r.stdout
ok["section ends at the next heading"] = "NOT_AN_INPUT" not in r.stdout
r = run({"REQ_ONE": "x"}, venv("0.1.0"))
ok["version drift reported"] = "fastembed is 0.1.0, setup.sh pins 9.9.9" in r.stdout
r = run({"REQ_ONE": "x"}, os.path.join(t, "absent"))
ok["missing venv reported"] = (
    "setup script did not run" in r.stdout and r.returncode == 0
)

import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("env_drift", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
real = mod.inputs(open(os.path.join(ROOT, "routines", "evidence-discover.md")).read())
ok["real Inputs table parses"] = any(not o for _, o in real) and any(o for _, o in real)
ok["real setup.sh has a fastembed pin"] = bool(
    mod.pinned_fastembed(open(os.path.join(ROOT, "routines", "setup.sh")).read())
)
for k, v in ok.items():
    print(f"{'ok  ' if v else 'FAIL'} {k}")
print(f"env-drift-test: {sum(ok.values())}/{len(ok)} passed")
sys.exit(0 if all(ok.values()) else 1)
