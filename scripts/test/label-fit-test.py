#!/usr/bin/env python3
"""The theme's one-line label gate (theme/lib.typ header): a label that fits renders, one that
would wrap fails the build with a message naming the fix. Runs on JSON Resume's public sample
(MIT) with fabricated labels; no real résumé enters the build. Needs typst and $HOUSE_STYLE."""

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE = os.path.join(ROOT, "theme", "test", "sample.resume.json")
CASES = [
    ("fits", "Staff Engineer | Platform & APIs", 0),
    (
        "wraps",
        "Staff Engineer | " + ", ".join(["Distributed Systems Architecture"] * 4),
        1,
    ),
]


def main():
    fails = []
    with tempfile.TemporaryDirectory() as d:
        for name, label, want in CASES:
            r = json.load(open(SAMPLE))
            r["basics"]["label"] = label
            src, out = os.path.join(d, f"{name}.json"), os.path.join(d, f"{name}.pdf")
            json.dump(r, open(src, "w"))
            p = subprocess.run(
                ["bash", os.path.join(ROOT, "scripts", "theme-render.sh"), src, out],
                capture_output=True,
                text=True,
            )
            got = 0 if p.returncode == 0 else 1
            ok = got == want and (want == 0 or "basics.label wraps" in p.stderr)
            print(("  ok    " if ok else "  FAIL  ") + f"{name}: exit {p.returncode}")
            if not ok:
                print(p.stderr[-400:])
                fails.append(name)
    print("label-fit-test: " + ("PASS" if not fails else f"{len(fails)} failure(s)"))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
