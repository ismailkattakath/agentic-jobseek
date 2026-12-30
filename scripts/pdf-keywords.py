#!/usr/bin/env python3
"""pdf-keywords.py <resume.json> [<letter.json>] — the PDF's Keywords, as a JSON array.

Operator, 2026-12-30: 5–7 terms, taken ONLY from text the PDF shows. No ATS reads them (parsers
read the text layer); they help desktop and SharePoint search find the file. Hidden terms would
read as keyword stuffing, so every term comes from the visible source and pdf-gate.py fails a
PDF whose Keywords are not all in its extracted text.

  résumé  the skills' keywords, round-robin across groups (the first of each group, then the
          second, …): the Skills section prints every one of them
  letter  the same ordered list, kept only where the term appears in the letter's own text
Terms with a comma (the Keywords separator) or more than four words are skipped. At most 7.
"""

import json
import re
import sys

MAX = 7


def ordered_terms(resume):
    groups = [
        [k for k in s.get("keywords", []) if isinstance(k, str)]
        for s in resume.get("skills", [])
    ]
    out, seen = [], set()
    for i in range(max((len(g) for g in groups), default=0)):
        for g in groups:
            if i < len(g):
                t = " ".join(g[i].split())
                if t and "," not in t and len(t.split()) <= 4 and t.lower() not in seen:
                    seen.add(t.lower())
                    out.append(t)
    return out


def letter_text(letter):
    parts = [letter.get("salutation", ""), letter.get("closing", "")]
    for p in letter.get("paragraphs", []):
        parts += [p.get("lead") or "", p.get("text") or ""]
    return " ".join(" ".join(parts).split())


def keywords(resume, letter=None):
    terms = ordered_terms(resume)
    if letter is not None:
        text = letter_text(letter).lower()
        terms = [
            t
            for t in terms
            if re.search(r"(?<![\w])" + re.escape(t.lower()) + r"(?![\w])", text)
        ]
    return terms[:MAX]


def main():
    if len(sys.argv) not in (2, 3):
        print(__doc__.strip().splitlines()[0], file=sys.stderr)
        return 2
    resume = json.load(open(sys.argv[1], encoding="utf-8"))
    letter = (
        json.load(open(sys.argv[2], encoding="utf-8")) if len(sys.argv) == 3 else None
    )
    print(json.dumps(keywords(resume, letter), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
