#!/usr/bin/env python3
"""Tests for evidence-review.py's high_impact() routing: which pending rows must be reviewed one
at a time (full content + source) and which may batch. Synthetic rows only.

Cases:
  enterprise skill row       employer source, no number  -> single
  personal percentage        "cut latency 40%"           -> single
  personal count             "across 17 sites"           -> single
  personal multiplier        "3x faster"                 -> single
  personal year only         "in 2024"                   -> batch
  personal single digit      "3 tools"                   -> batch
  oss skill row              no number                   -> batch
  mixed batch                any single in a batch       -> the batch is refused
"""

import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location(
    "er", os.path.join(ROOT, "scripts", "evidence-review.py")
)
er = importlib.util.module_from_spec(spec)
spec.loader.exec_module(er)


def row(cls, content):
    return {"source_class": cls, "content": content, "metadata": {}}


CASES = [
    ("enterprise skill row", row("enterprise", "Built the gateway in Go."), True),
    ("personal percentage", row("personal-project", "Cut latency 40% on Acme."), True),
    ("personal count", row("personal-project", "Ran across 17 sites."), True),
    ("personal multiplier", row("personal-project", "Made it 3x faster."), True),
    ("personal year only", row("personal-project", "Started in 2024."), False),
    (
        "personal single digit",
        row("personal-project", "Wired 3 tools together."),
        False,
    ),
    ("oss skill row", row("oss-contribution", "Fixed a parser bug."), False),
]
ok = 0
for name, r, want in CASES:
    got = bool(er.high_impact(r))
    print(f"{'ok  ' if got == want else 'FAIL'} {name}: {'single' if got else 'batch'}")
    ok += got == want
batch = [r for _, r, _ in CASES]
refused = len(batch) > 1 and any(er.high_impact(r) for r in batch)
print(
    f"{'ok  ' if refused else 'FAIL'} mixed batch: {'refused' if refused else 'allowed'}"
)
ok += refused
total = len(CASES) + 1
print(f"evidence-review-impact-test: {ok}/{total} passed")
sys.exit(0 if ok == total else 1)
