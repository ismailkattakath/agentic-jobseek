#!/usr/bin/env python3
"""env-drift.py [ROUTINE_MD] [--venv DIR]

Step 0 of routines/evidence-discover.md: a READ-ONLY drift check of the live cloud environment
against the routine's own Inputs table, so the table needs no second copy of the variable list.

  - every variable named in the Inputs table is set, unless its row says "optional"
    (names only; a value is never read beyond "is it non-empty", never printed);
  - the setup script ran: the venv's python exists and its fastembed version is the one
    routines/setup.sh pins.

What it cannot see, and why: the environment's network allowlist, its network secrets (a proxy
injects them; the session never holds them) and the UI's one-line setup field. No API exposes the
environment's settings to the session, so those stay a hand-kept mirror.

Prints `env drift: none` or one `env drift: <what>` line per finding, and always exits 0: it
observes the run and never stops it.
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def inputs(md: str) -> list[tuple[str, bool]]:
    """(name, optional) for every row of the Inputs table."""
    section = md.split("## Inputs", 1)[-1].split("\n#", 1)[0]
    rows = re.findall(r"^\| `([A-Z][A-Z0-9_]*)` \|(.*)\|\s*$", section, re.M)
    return [(name, "optional" in rest.lower()) for name, rest in rows]


def pinned_fastembed(setup: str) -> str | None:
    m = re.search(r"\bfastembed==([0-9][0-9A-Za-z.]*)", setup)
    return m.group(1) if m else None


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "routine", nargs="?", default=ROOT / "routines" / "evidence-discover.md"
    )
    ap.add_argument("--setup", default=ROOT / "routines" / "setup.sh")
    ap.add_argument("--venv", default="/opt/fe")
    a = ap.parse_args(argv)
    found = []
    names = inputs(Path(a.routine).read_text())
    if not names:
        found.append("the Inputs table lists no variables (parse failed)")
    for name, optional in names:
        if not optional and not os.environ.get(name):
            found.append(f"{name} is unset (required by the Inputs table)")
    want = pinned_fastembed(Path(a.setup).read_text())
    py = Path(a.venv) / "bin" / "python"
    if not py.exists():
        found.append(f"{py} is missing: the setup script did not run")
    elif want:
        r = subprocess.run(
            [
                str(py),
                "-c",
                "import importlib.metadata as m; print(m.version('fastembed'))",
            ],
            capture_output=True,
            text=True,
        )
        have = r.stdout.strip() or "not installed"
        if have != want:
            found.append(f"fastembed is {have}, setup.sh pins {want}")
    for line in found or ["none"]:
        print(f"env drift: {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
