#!/usr/bin/env python3
"""final-check.py <application-folder> [--max-pages N]

Deterministic pre-submission gate for a rendered application. Reads the
folder's resume.json and its submitted PDF (<FullName>-Resume-<Role>.pdf) and checks
what an applicant-tracking system (ATS) does first: flatten the PDF to text,
find the name, contacts, section headings and one date per role.

  FAIL (exit 1)  leftover placeholders, zero-width characters, name not the
                 first line, email/phone missing, a work entry with no date,
                 no recognisable Experience/Skills/Education heading, or ANY PDF in
                 the folder failing ats-safe-pdf's pdf-check (scripts/pdf-gate.py:
                 fonts, veraPDF PDF/UA-1, reading order; fail closed when a tool
                 is missing). A role reaches "ready to apply" only on exit 0.
  WARN           more pages than --max-pages (default 2), missing ATS keywords
                 is NOT checked here (the final-pass review does that).

Needs pdfinfo/pdftotext (poppler). Stdlib only otherwise.
Origin: the 2026-10-28 résumé panel found a 3-page overflow and Google-export
zero-width spaces that no review agent caught; both are cheap to measure.
"""

import argparse
import importlib.util
import glob
import json
import os
import re
import subprocess
import sys


def resume_pdf(folder):
    """The résumé is the newest PDF WITHOUT a .markers sidecar, or None.

    Any other PDF in the folder (a cover letter from scripts/letter-render.sh) carries its
    source-order sidecar; a résumé never does (pdf-gate.py takes its markers from resume.json).
    pdf-gate still checks every PDF.
    """
    pdfs = sorted(
        (
            p
            for p in glob.glob(os.path.join(folder, "*.pdf"))
            if not os.path.isfile(p + ".markers")
        ),
        key=os.path.getmtime,
    )
    return pdfs[-1] if pdfs else None


HEADINGS = {
    "experience": (
        "experience",
        "professional experience",
        "work experience",
        "employment",
    ),
    "skills": ("skills", "technical skills", "core skills"),
    "education": ("education",),
}
# "Mar 2026", "Mar. 2026", "Mar, 2026", "March 2026", "03/2026", "2026-03" — themes differ.
MONTH = r"(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[.,]? \d{4}|\b(?:0[1-9]|1[0-2])/\d{4}\b|\b\d{4}-(?:0[1-9]|1[0-2])\b)"
# "[N tenants?]" style; the closing bracket is optional because extraction can
# split or reorder it (seen when a placeholder wraps across lines).
PLACEHOLDER = re.compile(
    r"\[[^\[\]\n]{0,60}\?\]?|\bTODO\b|\bTBD\b|\bXX+\b|lorem ipsum", re.I
)
ZERO_WIDTH = re.compile("[​‌‍⁠﻿]")


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def submitted(folder):
    """True when status.md records the application as sent (stage applied, or an applied date)."""
    try:
        text = open(os.path.join(folder, "status.md"), encoding="utf-8").read()
    except OSError:
        return False
    stage = re.search(r'^stage:\s*"?([^"\n]*?)"?\s*$', text, re.M)
    applied = re.search(r'^applied:\s*"?([^"\n]*?)"?\s*$', text, re.M)
    return bool(
        (stage and stage.group(1).strip().lower() == "applied")
        or (applied and applied.group(1).strip() not in ("", "null", "~"))
    )


def salutation_results(folder):
    """[(ok, check, detail)] for each letter sidecar's greeting (line 2, from letter-markers.py).
    A submitted folder's letter stays as sent (operator, 2026-12-30): reported, never failed."""
    sal = load_module("salutation_check", "salutation-check.py")
    out = []
    for side in sorted(glob.glob(os.path.join(folder, "*.pdf.markers"))):
        mlines = open(side, encoding="utf-8").read().splitlines()
        ok, why = sal.check(mlines[1] if len(mlines) > 1 else "")
        name = os.path.basename(side)[: -len(".markers")]
        if not ok and submitted(folder):
            ok, why = True, f"submitted, kept as sent ({why})"
        out.append((ok, "letter salutation", f"{name}: {why}"))
    return out


def run(cmd):
    return subprocess.check_output(cmd, text=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder")
    ap.add_argument("--max-pages", type=int, default=2)
    args = ap.parse_args()

    folder = args.folder.rstrip("/")
    resume = json.load(open(os.path.join(folder, "resume.json")))
    basics = resume.get("basics", {})
    name = basics.get("name", "")
    pdf = resume_pdf(folder)
    if pdf is None:
        sys.exit(f"error: no résumé PDF in {folder} — run scripts/render.sh first")

    pages = int(re.search(r"Pages:\s+(\d+)", run(["pdfinfo", pdf])).group(1))
    text = run(["pdftotext", pdf, "-"])
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    lower = {l.lower() for l in lines}
    flat = re.sub(r"\s+", " ", text)
    digits = re.sub(r"\D", "", flat)

    results = []  # (level, check, detail)

    def add(ok, check, detail, level="FAIL"):
        results.append(("PASS" if ok else level, check, detail))

    add(
        pages <= args.max_pages,
        "pages",
        f"{pages} (limit {args.max_pages})",
        level="WARN",
    )
    add(
        bool(lines) and name and lines[0] == name,
        "name is the first line",
        repr(lines[0] if lines else ""),
    )
    email = basics.get("email", "")
    add(not email or email in flat, "email parses", email or "(none in resume.json)")
    phone = re.sub(r"\D", "", basics.get("phone", ""))
    add(
        not phone or phone in digits,
        "phone parses",
        basics.get("phone", "") or "(none)",
    )
    for key, names in HEADINGS.items():
        present = key != "skills" or resume.get("skills")
        add(
            not present or any(n in lower for n in names),
            f"{key} heading",
            "found" if any(n in lower for n in names) else "missing",
        )
    work = resume.get("work", [])
    dates = len(re.findall(MONTH, text))
    add(
        dates >= len(work),
        "a date per work entry",
        f"{dates} dates for {len(work)} roles",
    )
    facts = subprocess.run(
        [
            sys.executable,
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "facts-check.py"),
            os.path.join(folder, "resume.json"),
        ],
        capture_output=True,
        text=True,
    )
    add(
        facts.returncode == 0,
        "locked facts match master",
        (facts.stdout + facts.stderr).strip().replace("\n", "; "),
    )
    ph = PLACEHOLDER.findall(text)
    add(not ph, "no placeholders", ", ".join(ph) or "none")
    zw = len(ZERO_WIDTH.findall(text))
    add(zw == 0, "no zero-width characters", str(zw))

    # ats-safe-pdf gate (scripts/pdf-gate.py): EVERY PDF in the folder, fail closed.
    spec = importlib.util.spec_from_file_location(
        "pdf_gate",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "pdf-gate.py"),
    )
    assert spec and spec.loader
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    for gpdf, ok, check, detail in gate.check_folder(folder):
        add(ok, f"ats-safe-pdf {check}", f"{os.path.basename(gpdf)}: {detail}")

    # The cover letter's greeting (operator, 2026-12-30).
    for ok, check, detail in salutation_results(folder):
        add(ok, check, detail)

    print(f"final-check: {pdf}")
    for level, check, detail in results:
        print(f"  {level:4}  {check:28} {detail}")
    fails = [r for r in results if r[0] == "FAIL"]
    warns = [r for r in results if r[0] == "WARN"]
    print(f"  -> {len(fails)} fail, {len(warns)} warn")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
