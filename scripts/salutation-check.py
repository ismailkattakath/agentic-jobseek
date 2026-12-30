#!/usr/bin/env python3
"""salutation-check.py <letter.json | "<salutation>"> — a cover letter's greeting must read naturally.

The operator's rule (2026-12-30):
  - Default: "Dear Hiring Manager,".
  - A real person's name only when it is verified (from the posting, a recruiter email or a
    confirmed contact). This check cannot verify a name; the tailor-application skill says where
    the name must come from. It only refuses the shapes that are never right.
  - Never a team or department ("Dear Acme Platform team," reads as generated), and never
    "To Whom It May Concern," or "Dear Sir or Madam,".

Used by scripts/letter-render.sh (refuses before rendering) and scripts/final-check.py (fails a
folder whose letter sidecar carries a bad greeting). Exit 0 = ok, 1 = refused. Stdlib only.
"""

import json
import os
import re
import sys

DEFAULT = "Dear Hiring Manager,"

# Words that make a greeting address a group, not a person.
GROUP = re.compile(
    r"\b(team|teams|department|dept|group|division|committee|panel|unit|office|"
    r"recruit\w*|talent|people|staff|hr|careers?|hiring\s+team|squad|org|organi[sz]ation)\b",
    re.I,
)
STOCK = re.compile(
    r"to\s+whom|sir\s+or\s+madam|madam\s+or\s+sir|dear\s+all\b|^hello\b|^hi\b|^greetings",
    re.I,
)
TITLES = {
    "Dr",
    "Dr.",
    "Mr",
    "Mr.",
    "Ms",
    "Ms.",
    "Mrs",
    "Mrs.",
    "Mx",
    "Mx.",
    "Prof",
    "Prof.",
}
# Lower-case name particles (van der Berg, de la Cruz, bin Ali): allowed between capitalised words.
PARTICLES = {
    "van",
    "von",
    "der",
    "den",
    "de",
    "del",
    "della",
    "la",
    "le",
    "da",
    "di",
    "du",
    "dos",
    "bin",
    "binti",
    "al",
    "el",
    "ter",
    "ten",
}
NAME_CHARS = re.compile(r"^[^\W\d_](?:[^\W\d_]|['’.-])*$")


def is_person(s):
    """'Dear <Name>,': up to 5 name words (any script, accents allowed), an optional title,
    lower-case particles between capitalised words; at least one capitalised word."""
    if not (s.startswith("Dear ") and s.endswith(",")):
        return False
    words = s[len("Dear ") : -1].split(" ")
    if words and words[0] in TITLES:
        words = words[1:]
    if not 1 <= len(words) <= 5 or not all(NAME_CHARS.match(w) for w in words):
        return False
    caps = [w for w in words if w[0].isupper()]
    return bool(caps) and all(w[0].isupper() or w in PARTICLES for w in words)


def check(salutation):
    """(ok, reason) for one greeting line."""
    s = (salutation or "").strip()
    if not s:
        return False, "empty salutation (use the default, " + repr(DEFAULT) + ")"
    if s == DEFAULT:
        return True, "default"
    if STOCK.search(s):
        return False, f"{s!r} is a stock greeting; use {DEFAULT!r}"
    if GROUP.search(s):
        return (
            False,
            f"{s!r} addresses a team or department; use {DEFAULT!r} or a verified name",
        )
    if re.search(r"hiring", s, re.I):
        return False, f"{s!r} is not the default; write exactly {DEFAULT!r}"
    if not is_person(s):
        return False, f"{s!r} is not 'Dear <Name>,'; use {DEFAULT!r} or a verified name"
    return (
        True,
        "a named person (must be verified: posting, recruiter email or confirmed contact)",
    )


def main():
    if len(sys.argv) != 2:
        sys.exit('usage: salutation-check.py <letter.json | "<salutation>">')
    arg = sys.argv[1]
    if os.path.isfile(arg):
        s = json.load(open(arg, encoding="utf-8")).get("salutation", "")
    else:
        s = arg
    ok, reason = check(s)
    print(("PASS  " if ok else "FAIL  ") + f"salutation: {reason}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
