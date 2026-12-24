#!/usr/bin/env python3
"""facts-check.py <resume.json> [--master <file>]

Locked facts: a tailored résumé may choose which roles to show and rewrite its own prose, but the
facts are copied from the master ($JOBSEEK_MASTER_URL) and never edited here.

  LOCKED    basics: name, email, phone, url, profiles
            work: name, position, url, startDate, endDate
            education: institution, url, studyType, area, startDate, endDate
  FLEXIBLE  basics.label, summaries, highlights, skills, projects, and which entries appear

A key the master does not have must stay absent: a role with no endDate there gets none here, and
the theme then prints its start date alone. Fix a wrong fact in the master, never in a role folder.
Exit 1 on any difference; exit 2 when the master cannot be read (never a silent pass).
"""

import argparse
import json
import os
import sys
import time
import urllib.request

BASICS = ("name", "email", "phone", "url", "profiles")
WORK = ("name", "position", "url", "startDate", "endDate")
EDUCATION = ("institution", "url", "studyType", "area", "startDate", "endDate")


def compare(resume, master):
    """Return one line per locked fact that differs from the master."""
    out = []

    def diff(where, mine, theirs, keys):
        for k in keys:
            if (k in mine) != (k in theirs) or mine.get(k) != theirs.get(k):
                a = repr(mine[k]) if k in mine else "(absent)"
                b = repr(theirs[k]) if k in theirs else "(absent)"
                out.append(f"{where}.{k}: {a}, master has {b}")

    diff("basics", resume.get("basics", {}), master.get("basics", {}), BASICS)
    for section, ident, keys in (
        ("work", ("name", "position", "startDate"), WORK),
        ("education", ("institution", "studyType", "startDate"), EDUCATION),
    ):
        left = list(master.get(section, []))
        for i, entry in enumerate(resume.get(section, [])):
            # The entry's own name must exist; repeat employers pair up by the closest match.
            same = [m for m in left if m.get(ident[0]) == entry.get(ident[0])]
            where = f"{section}[{i}] {entry.get(ident[0])!r}"
            if not same:
                out.append(f"{where}: no such entry left in the master")
                continue
            best = max(same, key=lambda m: sum(m.get(k) == entry.get(k) for k in ident))
            left.remove(best)
            diff(where, entry, best, keys)
    return out


def load_master(path):
    if path:
        with open(path) as f:
            return json.load(f)
    url = os.environ["JOBSEEK_MASTER_URL"]
    url += ("&" if "?" in url else "?") + f"t={int(time.time())}"
    with urllib.request.urlopen(url, timeout=30) as r:  # noqa: S310
        return json.loads(r.read().decode("utf-8"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("resume")
    ap.add_argument("--master", help="compare with this file, not the live master")
    args = ap.parse_args()
    with open(args.resume) as f:
        resume = json.load(f)
    try:
        master = load_master(args.master)
    except (OSError, KeyError, ValueError) as e:
        print(f"error: cannot read the master résumé: {e!r}", file=sys.stderr)
        return 2
    bad = compare(resume, master)
    for line in bad:
        print(f"FAIL locked fact  {line}")
    if not bad:
        print("PASS locked facts match the master")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
