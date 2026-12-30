#!/usr/bin/env python3
"""Tests for scripts/salutation-check.py (operator's greeting rule, 2026-12-30): the default and
plain named greetings pass; team, department, stock and malformed greetings fail. Fabricated values only.
"""

import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location(
    "salutation_check", os.path.join(ROOT, "scripts", "salutation-check.py")
)
assert spec and spec.loader
sal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sal)

GOOD = [
    "Dear Hiring Manager,",
    "Dear Jane Doe,",
    "Dear Ms. Doe,",
    "Dear Dr. Jane O'Neil-Smith,",
]
BAD = [
    "",
    "Dear Acme Platform team,",
    "Dear Acme Intelligence & Automation team,",
    "Dear Hiring Team,",
    "Dear Acme Corp Hiring Team,",
    "Dear Engineering Department,",
    "Dear Talent Acquisition,",
    "Dear Recruiting Committee,",
    "To Whom It May Concern,",
    "Dear Sir or Madam,",
    "Dear hiring manager,",
    "Dear Hiring Manager",
    "Hello Jane,",
    "Dear Acme,team,",
]


def main():
    fails = []
    for s in GOOD:
        ok, why = sal.check(s)
        print(
            ("  ok    " if ok else "  FAIL  ")
            + f"accepts {s!r}"
            + ("" if ok else f": {why}")
        )
        if not ok:
            fails.append(s)
    for s in BAD:
        ok, why = sal.check(s)
        print(("  ok    " if not ok else "  FAIL  ") + f"refuses {s!r}")
        if ok:
            fails.append(s)
    print(
        f"salutation-check-test: {len(GOOD) + len(BAD) - len(fails)}/{len(GOOD) + len(BAD)} pass"
    )
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
