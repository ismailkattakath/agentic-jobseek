#!/usr/bin/env python3
"""label-check.py <resume.json> [<job.json>] — the résumé headline reads as a person, not a posting.

Operator, 2026-12-30 (reverses 5c65ec6's "the label is the posting's title"): `basics.label` is
"<level> Engineer · <focus>", e.g. "Staff / Principal Engineer · Agentic AI & Backend".
  - one " · " splits the level part from the focus (2–3 areas the evidence backs);
  - the level part names Engineer or Developer, and no "|" anywhere;
  - it never contains the posting's title (job.json `title`), word for word;
  - it agrees with the summary: a level word the summary opens with (Principal, Staff, Senior,
    Lead) must be in the label's level part.
The one-line width rule stays in the theme (theme/lib.typ header). Exit 0 PASS, 1 FAIL, 2 usage.
"""

import json
import re
import sys

LEVELS = ("principal", "staff", "senior", "lead")


def norm(s):
    return " ".join(re.sub(r"[^0-9a-z]+", " ", (s or "").lower()).split())


def check(label, summary="", posting_title=""):
    """(ok, reason)."""
    label = " ".join((label or "").split())
    if not label:
        return False, "basics.label is empty"
    if "|" in label:
        return False, f"{label!r} uses '|'; write '<level> Engineer · <focus>'"
    parts = label.split(" · ")
    if len(parts) != 2 or not all(p.strip() for p in parts):
        return False, f"{label!r} is not '<level> Engineer · <focus>' (one ' · ')"
    level, _focus = parts
    if not re.search(r"\b(Engineer|Developer)\b", level):
        return False, f"level part {level!r} names no Engineer or Developer"
    if posting_title and norm(posting_title) and norm(posting_title) in norm(label):
        return False, f"{label!r} copies the posting title {posting_title!r}"
    first = norm(summary).split(" ")[:1]
    if first and first[0] in LEVELS and first[0] not in norm(level).split():
        return (
            False,
            f"the summary opens with {first[0]!r} but the label's level is {level!r}",
        )
    return True, "level · focus"


def main():
    if len(sys.argv) not in (2, 3):
        print(__doc__.strip().splitlines()[0], file=sys.stderr)
        return 2
    b = json.load(open(sys.argv[1], encoding="utf-8")).get("basics", {})
    title = ""
    if len(sys.argv) == 3:
        title = json.load(open(sys.argv[2], encoding="utf-8")).get("title", "")
    ok, why = check(b.get("label", ""), b.get("summary", ""), title)
    print(f"{'PASS' if ok else 'FAIL'} label: {why}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
