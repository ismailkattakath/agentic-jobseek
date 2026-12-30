#!/usr/bin/env python3
"""Tests for the cover-letter route: scripts/letter-render.sh, scripts/letter-markers.py and
final-check.py's résumé pick. Run by the flake's project-gate on JSON Resume's public sample (MIT)
and a fabricated letter; no real résumé or letter enters the build. Needs typst, verapdf, poppler,
$HOUSE_STYLE and $ATS_SAFE_PDF.

Cases:
  render        letter-render.sh writes <Name>-CoverLetter-<Role>.pdf and its .markers sidecar
  markers       the sidecar is the name, salutation, paragraph openers, closing, signature, in order
  gate          pdf-gate passes the résumé AND the letter in one folder (fonts, UA-1, order)
  swap fails    a sidecar with two markers swapped fails the reading-order check
  résumé pick   final-check's resume_pdf() returns the résumé even when the letter is newer
  no résumé     a folder holding only the letter has no résumé PDF (None)
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE = os.path.join(ROOT, "theme", "test", "sample.resume.json")
LETTER = {
    "salutation": "Dear Acme Corp Hiring Team,",
    "paragraphs": [
        {"text": "I am applying for the Staff Engineer role on the platform team."},
        {
            "lead": "Shipped systems.",
            "text": "I built a service that handled <N> requests a day.",
        },
        {
            "lead": "Measured delivery.",
            "text": "I cut deploy time with a gate that fails closed.",
        },
    ],
    "closing": "Thank you for your consideration.",
}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    fails = []

    def check(ok, label):
        print(("  ok    " if ok else "  FAIL  ") + label)
        if not ok:
            fails.append(label)

    fc = load("final_check", os.path.join(ROOT, "scripts", "final-check.py"))
    with tempfile.TemporaryDirectory() as d:
        shutil.copy(SAMPLE, os.path.join(d, "resume.json"))
        name = json.load(open(SAMPLE))["basics"]["name"]
        stem = name.replace(" ", "")
        resume_pdf = os.path.join(d, f"{stem}-StaffEngineer.pdf")
        subprocess.run(
            [
                "bash",
                os.path.join(ROOT, "scripts", "theme-render.sh"),
                SAMPLE,
                resume_pdf,
            ],
            check=True,
        )
        time.sleep(1.1)  # the letter must be strictly newer than the résumé
        letter = os.path.join(d, "letter.json")
        json.dump(LETTER, open(letter, "w"))
        out = subprocess.run(
            [
                "bash",
                os.path.join(ROOT, "scripts", "letter-render.sh"),
                d,
                letter,
                "Staff Engineer",
            ],
            capture_output=True,
            text=True,
        )
        lpdf = os.path.join(d, f"{stem}-CoverLetter-StaffEngineer.pdf")
        check(
            out.returncode == 0
            and os.path.isfile(lpdf)
            and os.path.isfile(lpdf + ".markers"),
            "render: letter PDF and sidecar written",
        )
        want = [
            name,
            LETTER["salutation"],
            "I am applying for",
            "Shipped systems.",
            "Measured delivery.",
            LETTER["closing"],
            name,
        ]
        got = open(lpdf + ".markers").read().splitlines()
        check(got == want, f"markers: {got}")
        res = subprocess.run(
            [sys.executable, os.path.join(ROOT, "scripts", "pdf-gate.py"), d],
            capture_output=True,
            text=True,
        )
        check(
            res.returncode == 0,
            "gate: résumé and letter both pass\n" + res.stdout[-600:],
        )
        swapped = got[:]
        swapped[3], swapped[4] = swapped[4], swapped[3]
        open(lpdf + ".markers", "w").write("\n".join(swapped) + "\n")
        res = subprocess.run(
            [sys.executable, os.path.join(ROOT, "scripts", "pdf-gate.py"), d],
            capture_output=True,
            text=True,
        )
        check(
            res.returncode != 0,
            "swap fails: swapped markers fail the reading-order check",
        )
        open(lpdf + ".markers", "w").write("\n".join(got) + "\n")
        check(
            fc.resume_pdf(d) == resume_pdf,
            "résumé pick: the PDF without a sidecar, though older",
        )
        os.remove(resume_pdf)
        check(
            fc.resume_pdf(d) is None,
            "no résumé: a letter alone is never taken for the résumé",
        )
    print("letter-route-test: " + ("PASS" if not fails else f"{len(fails)} failure(s)"))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
