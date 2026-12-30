#!/usr/bin/env python3
"""Tests for scripts/salutation-check.py (operator's greeting rule, 2026-12-30) and its use in
final-check.py. Fabricated values only.

Cases:
  accepts      the default and plain verified-name shapes (titles, accents, particles)
  refuses      team, department, stock and malformed greetings
  final-check  salutation_results(): a team greeting FAILS a draft folder; the same greeting in a
               submitted folder is reported as kept, never failed; the default passes
"""

import importlib.util
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sal = load("salutation_check", os.path.join(ROOT, "scripts", "salutation-check.py"))
fc = load("final_check", os.path.join(ROOT, "scripts", "final-check.py"))

GOOD = [
    "Dear Hiring Manager,",
    "Dear Jane Doe,",
    "Dear Ms. Doe,",
    "Dear Dr. Jane O'Neil-Smith,",
    "Dear Ms. van der Berg,",
    "Dear Émile Durand,",
    "Dear María José de la Cruz,",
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
    "Dear jane doe,",
    "Dear Jane 2,",
]


def folder(d, name, greeting, stage, applied="null"):
    f = os.path.join(d, name)
    os.makedirs(f)
    open(os.path.join(f, "status.md"), "w").write(
        f'---\nstage: "{stage}"\napplied: {applied}\n---\n'
    )
    open(os.path.join(f, "JaneDoe-CoverLetter-Role.pdf.markers"), "w").write(
        f"Jane Doe\n{greeting}\nFirst words here\nThank you.\nJane Doe\n"
    )
    return f


def main():
    fails = []

    def check(ok, label):
        print(("  ok    " if ok else "  FAIL  ") + label)
        if not ok:
            fails.append(label)

    for s in GOOD:
        ok, why = sal.check(s)
        check(ok, f"accepts {s!r}" + ("" if ok else f": {why}"))
    for s in BAD:
        check(not sal.check(s)[0], f"refuses {s!r}")

    with tempfile.TemporaryDirectory() as d:
        team = "Dear Acme Hiring Team,"
        r = fc.salutation_results(folder(d, "draft", team, "ready to apply"))
        check(
            len(r) == 1 and r[0][0] is False,
            "final-check: team greeting FAILS a draft folder",
        )
        r = fc.salutation_results(folder(d, "sent", team, "applied", "2026-01-02"))
        check(
            len(r) == 1 and r[0][0] is True and "kept as sent" in r[0][2],
            "final-check: submitted folder keeps its greeting (reported, not failed)",
        )
        r = fc.salutation_results(folder(d, "dated", team, "interview", "2026-01-02"))
        check(r[0][0] is True, "final-check: an applied date counts as submitted")
        r = fc.salutation_results(
            folder(d, "good", "Dear Hiring Manager,", "ready to apply")
        )
        check(r[0][0] is True, "final-check: the default passes")

    n = len(GOOD) + len(BAD) + 4
    print(f"salutation-check-test: {n - len(fails)}/{n} pass")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
