#!/usr/bin/env python3
"""Tests for scripts/mark-applied.py on synthetic role folders. No real application data.

Cases:
  ready -> applied   front matter set, log appended, keys printed  -> exit 0
  dry run            nothing written                               -> exit 0
  already applied    stage "applied"                               -> exit 1, unchanged
  closed             stage "closed"                                -> exit 1, unchanged
"""

import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "scripts", "mark-applied.py")
STATUS = (
    '---\ncompany: "Acme Corp"\nrole: "Staff Engineer"\nstage: "{stage}"\ncreated: 2026-01-01\n'
    "applied: null\nnext_action: null\nnext_action_due: null\n---\n\n# Status\n\n## Log\n\n"
    "- 2026-01-01: scaffolded.\n"
)


def case(name, stage, write=True, want=0):
    d = os.path.join(tempfile.mkdtemp(), "acme-corp", "staff-engineer")
    os.makedirs(d)
    st = os.path.join(d, "status.md")
    before = STATUS.format(stage=stage)
    open(st, "w").write(before)
    argv = [sys.executable, "-I", SCRIPT, d, "--date", "2026-12-01"]
    r = subprocess.run(
        argv + (["--write"] if write else []), capture_output=True, text=True
    )
    after = open(st).read()
    ok = r.returncode == want
    if want == 0 and write:
        ok = ok and 'stage: "applied"' in after and "applied: 2026-12-01" in after
        ok = ok and "next_action_due: 2026-12-08" in after
        ok = ok and after.rstrip().endswith("Follow-up due 2026-12-08.")
        ok = (
            ok
            and "CREATE Key: acme-corp/staff-engineer#next_action_due  due 2026-12-08"
            in r.stdout
        )
    else:
        ok = ok and after == before
    print(f"{'ok  ' if ok else 'FAIL'} {name} (exit {r.returncode})")
    return ok


res = [
    case("ready -> applied", "ready"),
    case("ready to apply -> applied", "ready to apply"),
    case("dry run", "ready", write=False),
    case("already applied", "applied", want=1),
    case("closed", "closed", want=1),
]
print(f"mark-applied-test: {sum(res)}/{len(res)} passed")
sys.exit(0 if all(res) else 1)
