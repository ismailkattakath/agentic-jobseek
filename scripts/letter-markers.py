#!/usr/bin/env python3
"""letter-markers.py <resume.json> <letter.json> — the cover letter's reading-order markers.

One line per block, in the order theme/letter.typ draws them: the name (letterhead), the
salutation, the first words of each paragraph, the closing and the signature. Each marker starts
a line of extracted text, as ats-safe-pdf's pdf-text-check.py requires. Derived from the SOURCE,
never from the PDF under test (ats-safe-pdf, step 5). Stdlib only.
"""

import json
import sys

WORDS = 4  # enough to be unique, short enough never to wrap before the marker ends


def markers(resume, letter):
    name = resume.get("basics", {}).get("name", "")
    out = [name, letter.get("salutation", "Dear Hiring Manager,")]
    for p in letter["paragraphs"]:
        first = (p.get("lead") or p["text"]).split()
        out.append(" ".join(first[:WORDS]))
    out.append(letter.get("closing", "Thank you for your consideration."))
    out.append(name)
    return [m for m in out if m]


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: letter-markers.py <resume.json> <letter.json>")
    resume = json.load(open(sys.argv[1], encoding="utf-8"))
    letter = json.load(open(sys.argv[2], encoding="utf-8"))
    print("\n".join(markers(resume, letter)))


if __name__ == "__main__":
    main()
