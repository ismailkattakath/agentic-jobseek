#!/usr/bin/env python3
"""pdf-gate.py <role-folder> — every PDF in a role folder must pass ats-safe-pdf's pdf-check.

The operator's rule (2026-11-28): the ats-safe-pdf method "MUST BE the one being used,
especially when it is a resume, coverletter etc." (.claude/rules/google-workspace-first.md § PDFs).
This is that rule as code. final-check.py imports it, so a folder cannot reach "ready to apply"
with an unchecked PDF.

The checks run on every *.pdf at the top of the folder. Sub-folders such as v-2026-08/ hold
backups and are not checked. They are the three steps of ats-safe-pdf's /pdf-check:
  fonts        `pdffonts`: no Type 3 font, and every font embedded.
  conformance  `verapdf --flavour ua1`: prints PASS.
  order        ats-safe-pdf's own scripts/pdf-text-check.py with --markers, in the geo, raw and
               tag readers. The markers never come from the PDF under test. The résumé PDF takes
               them from resume.json (the same source order as theme-check.py). Any other PDF,
               such as a cover letter, needs a `<name>.pdf.markers` sidecar written from its
               source. Without one it FAILS.

It FAILS CLOSED. A missing verapdf, pdffonts, pdftotext or pdf-text-check.py is a failure,
never a skip. pdf-text-check.py is found at $ATS_SAFE_PDF/scripts/ (the devShell and the flake
gate set it from the pinned kattakath-skills input), else from the installed plugin that
~/.claude/plugins/installed_plugins.json names (scripts/house-style-dir's resolver).

Exit 1 on any failure. Standard library only.
"""

import glob
import importlib.machinery
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def checker_path():
    """ats-safe-pdf's pdf-text-check.py, or None: $ATS_SAFE_PDF, else the INSTALLED plugin
    named in installed_plugins.json, through house-style-dir's resolver (one resolver)."""
    loader = importlib.machinery.SourceFileLoader(
        "house_style_dir", os.path.join(HERE, "house-style-dir")
    )
    spec = importlib.util.spec_from_loader("house_style_dir", loader)
    assert spec
    hsd = importlib.util.module_from_spec(spec)
    loader.exec_module(hsd)
    for d in hsd.candidates("ats-safe-pdf", "ATS_SAFE_PDF"):
        c = os.path.join(d, "scripts", "pdf-text-check.py")
        if os.path.isfile(c):
            return c
    return None


def resume_markers(resume_path):
    """Source-order needles from resume.json, via theme-check.py's markers() (one copy)."""
    spec = importlib.util.spec_from_file_location(
        "theme_check", os.path.join(HERE, "theme-check.py")
    )
    assert spec and spec.loader
    tc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tc)
    r = json.load(open(resume_path, encoding="utf-8"))
    name = r.get("basics", {}).get("name")
    return ([name] if name else []) + [needle for _, _, needle in tc.markers(r)]


def is_resume_pdf(pdf, resume_path):
    """The résumé PDF is named <FullNameNoSpaces>-Resume-<Role>.pdf (render.sh; before 2026-12-30, <FullNameNoSpaces>-<Role>.pdf)."""
    try:
        name = (
            json.load(open(resume_path, encoding="utf-8"))
            .get("basics", {})
            .get("name", "")
        )
    except (OSError, ValueError):
        return False
    stem = re.sub(r"\s+", "", name)
    return bool(stem) and os.path.basename(pdf).startswith(stem + "-")


def check_pdf(pdf, folder):
    """[(ok, check, detail)] for one PDF."""
    out = []
    # 1. fonts
    if not shutil.which("pdffonts"):
        out.append((False, "fonts", "pdffonts unavailable (fail closed)"))
    else:
        rows = subprocess.run(
            ["pdffonts", pdf], capture_output=True, text=True
        ).stdout.splitlines()[2:]
        t3 = [r for r in rows if "Type 3" in r]
        # columns: name type encoding emb sub uni object ID -> 'emb' is the 4th field from the right
        unemb = [
            r.split()[0] for r in rows if len(r.split()) >= 6 and r.split()[-5] != "yes"
        ]
        ok = bool(rows) and not t3 and not unemb
        out.append(
            (
                ok,
                "fonts",
                f"{len(rows)} fonts; Type 3: {len(t3)}; not embedded: {unemb or 'none'}",
            )
        )
    # 2. conformance
    if not shutil.which("verapdf"):
        out.append((False, "PDF/UA-1 (veraPDF)", "verapdf unavailable (fail closed)"))
    else:
        v = subprocess.run(
            ["verapdf", "--flavour", "ua1", "--format", "text", pdf],
            capture_output=True,
            text=True,
        )
        ok = any(line.startswith("PASS") for line in v.stdout.splitlines())
        out.append(
            (
                ok,
                "PDF/UA-1 (veraPDF)",
                "PASS"
                if ok
                else (v.stdout.strip().splitlines() or ["no output"])[0][:120],
            )
        )
    # 3. reading order
    checker = checker_path()
    resume = os.path.join(folder, "resume.json")
    sidecar = pdf + ".markers"
    if not checker or not shutil.which("pdftotext"):
        out.append(
            (
                False,
                "reading order",
                "ats-safe-pdf pdf-text-check.py or pdftotext unavailable (fail closed)",
            )
        )
        return out
    if os.path.isfile(sidecar):
        markers = [ln.rstrip("\n") for ln in open(sidecar, encoding="utf-8")]
    elif os.path.isfile(resume) and is_resume_pdf(pdf, resume):
        markers = resume_markers(resume)
    else:
        out.append(
            (
                False,
                "reading order",
                f"no source markers: add {os.path.basename(sidecar)} (never derived from the PDF)",
            )
        )
        return out
    with tempfile.NamedTemporaryFile(
        "w", suffix=".markers", delete=False, encoding="utf-8"
    ) as f:
        f.write("\n".join(markers) + "\n")
        mpath = f.name
    try:
        r = subprocess.run(
            [sys.executable, "-I", checker, pdf, "--markers", mpath],
            capture_output=True,
            text=True,
        )
    finally:
        os.unlink(mpath)
    summary = "; ".join(ln.strip() for ln in r.stdout.splitlines() if ln.strip())[:200]
    out.append((r.returncode == 0, "reading order", summary or r.stderr.strip()[:200]))
    return out


def pdf_info(pdf):
    """{field: value} from pdfinfo (Title, Keywords, …); {} when pdfinfo is missing."""
    if not shutil.which("pdfinfo"):
        return {}
    out = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout
    return {
        k.strip(): v.strip()
        for k, _, v in (ln.partition(":") for ln in out.splitlines())
        if _
    }


def norm_text(s):
    return " ".join(s.lower().split())


def check_metadata(pdf):
    """[(ok, check, detail)]: the Title names the document in plain ASCII ("Resume", operator
    2026-12-30) and every Keyword is in the extracted text (hidden terms read as stuffing)."""
    if not shutil.which("pdfinfo") or not shutil.which("pdftotext"):
        return [(False, "metadata", "pdfinfo or pdftotext unavailable (fail closed)")]
    info = pdf_info(pdf)
    base = os.path.basename(pdf)
    out = []
    title = info.get("Title", "")
    want = (
        " — Resume"
        if "-Resume-" in base
        else " — Cover Letter"
        if "-CoverLetter" in base
        else None
    )
    if want:
        ok = want in title and "Résumé" not in title
        out.append(
            (
                ok,
                "metadata title",
                f"{title!r}" + ("" if ok else f": wants {want!r}, no 'Résumé'"),
            )
        )
    kws = [k.strip() for k in info.get("Keywords", "").split(",") if k.strip()]
    if kws:
        text = norm_text(
            subprocess.run(
                ["pdftotext", pdf, "-"], capture_output=True, text=True
            ).stdout
        )
        missing = [k for k in kws if norm_text(k) not in text]
        out.append(
            (
                not missing,
                "metadata keywords",
                f"{len(kws)} visible" if not missing else f"not in the text: {missing}",
            )
        )
    return out


def check_folder(folder):
    """[(pdf, ok, check, detail)] for every top-level PDF; an empty folder is a failure."""
    pdfs = sorted(glob.glob(os.path.join(folder, "*.pdf")))
    if not pdfs:
        return [("(none)", False, "PDF present", "no PDF in the folder")]
    return [
        (p, ok, c, d)
        for p in pdfs
        for ok, c, d in check_pdf(p, folder) + check_metadata(p)
    ]


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: scripts/pdf-gate.py <role-folder>")
    rows = check_folder(sys.argv[1].rstrip("/"))
    for pdf, ok, check, detail in rows:
        print(
            f"  {'PASS' if ok else 'FAIL':4}  {os.path.basename(pdf):40} {check:20} {detail}"
        )
    fails = sum(1 for r in rows if not r[1])
    print(f"pdf-gate: {'PASS' if not fails else f'{fails} failure(s)'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
