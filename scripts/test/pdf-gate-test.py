#!/usr/bin/env python3
"""Tests for scripts/pdf-gate.py: the ats-safe-pdf gate must pass a good PDF, catch mutants,
and fail closed. Run by the flake's project-gate on JSON Resume's public sample (MIT); no real
résumé enters the build. Needs typst, verapdf, poppler, $HOUSE_STYLE and $ATS_SAFE_PDF.

Cases:
  good          the theme's UA-1 render of the sample, with its resume.json  -> every row PASS
  mutant non-UA the SAME source rendered without --pdf-standard ua-1        -> veraPDF FAIL
  stray PDF     a second PDF (e.g. a cover letter) with no .markers sidecar -> reading order FAIL
  sidecar       the same stray PDF with a correct .markers sidecar           -> PASS
  no verapdf    verapdf missing from PATH                                    -> FAIL (fail closed)
  no checker    ats-safe-pdf's pdf-text-check.py not found                   -> FAIL (fail closed)
  empty folder  no PDF at all                                                -> FAIL
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE = os.path.join(ROOT, "theme", "test", "sample.resume.json")


def load_gate():
    spec = importlib.util.spec_from_file_location(
        "pdf_gate", os.path.join(ROOT, "scripts", "pdf-gate.py")
    )
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def render(out, ua=True):
    if ua:
        subprocess.run(
            ["bash", os.path.join(ROOT, "scripts", "theme-render.sh"), SAMPLE, out],
            check=True,
        )
        return
    hs = os.environ["HOUSE_STYLE"]
    subprocess.run(
        [
            "typst", "compile",
            "--font-path", os.path.join(hs, "fonts"), "--ignore-system-fonts",
            "--package-path", os.path.join(hs, "typst"),
            "--input", "resume=" + open(SAMPLE, encoding="utf-8").read(),
            os.path.join(ROOT, "theme", "resume.typ"), out,
        ],
        check=True,
    )  # fmt: skip


def failed(rows, check):
    return [r for r in rows if r[2] == check and not r[1]]


def main():
    gate = load_gate()
    name = json.load(open(SAMPLE, encoding="utf-8"))["basics"]["name"].replace(" ", "")
    fails = []

    def expect(cond, label):
        print(f"  {'ok  ' if cond else 'FAIL'}  {label}")
        if not cond:
            fails.append(label)

    with tempfile.TemporaryDirectory() as tmp:
        good = os.path.join(tmp, "good")
        os.makedirs(good)
        shutil.copy(SAMPLE, os.path.join(good, "resume.json"))
        gpdf = os.path.join(good, f"{name}-SampleRole.pdf")
        render(gpdf)
        rows = gate.check_folder(good)
        expect(
            rows and all(r[1] for r in rows), f"good: every row PASS ({len(rows)} rows)"
        )

        bad = os.path.join(tmp, "bad")
        os.makedirs(bad)
        shutil.copy(SAMPLE, os.path.join(bad, "resume.json"))
        render(os.path.join(bad, f"{name}-SampleRole.pdf"), ua=False)
        rows = gate.check_folder(bad)
        expect(
            bool(failed(rows, "PDF/UA-1 (veraPDF)")),
            "mutant non-UA PDF: veraPDF FAILS it",
        )

        stray = os.path.join(tmp, "stray")
        shutil.copytree(good, stray)
        cl = os.path.join(stray, "cover-letter.pdf")
        shutil.copy(gpdf, cl)
        rows = [r for r in gate.check_folder(stray) if r[0] == cl]
        expect(
            bool(failed(rows, "reading order")),
            "stray PDF without .markers: reading order FAILS",
        )

        open(cl + ".markers", "w", encoding="utf-8").write(
            "\n".join(gate.resume_markers(os.path.join(good, "resume.json"))) + "\n"
        )
        rows = [r for r in gate.check_folder(stray) if r[0] == cl]
        expect(
            rows and all(r[1] for r in rows),
            "stray PDF with a source .markers sidecar: PASS",
        )

        real_which = shutil.which
        gate.shutil.which = lambda b: None if b == "verapdf" else real_which(b)
        try:
            rows = gate.check_folder(good)
        finally:
            gate.shutil.which = real_which
        expect(
            bool(failed(rows, "PDF/UA-1 (veraPDF)")), "verapdf missing: FAILS closed"
        )

        real_checker = gate.checker_path
        gate.checker_path = lambda: None
        try:
            rows = gate.check_folder(good)
        finally:
            gate.checker_path = real_checker
        expect(
            bool(failed(rows, "reading order")),
            "pdf-text-check.py missing: FAILS closed",
        )

        # One resolver: with $ATS_SAFE_PDF unset, the copy installed_plugins.json names wins,
        # never a newer-looking stray in the cache (the old lexical glob picked 1.9.0 > 1.10.0).
        home = os.path.join(tmp, "home")
        cache = os.path.join(home, ".claude/plugins/cache/kattakath/ats-safe-pdf")
        for v in ("1.9.0", "1.10.0"):
            sd = os.path.join(cache, v, "skills/ats-safe-pdf/scripts")
            os.makedirs(sd)
            open(os.path.join(sd, "pdf-text-check.py"), "w").write("")
        json.dump(
            {
                "plugins": {
                    "ats-safe-pdf@kattakath": [
                        {"installPath": os.path.join(cache, "1.10.0")}
                    ]
                }
            },
            open(os.path.join(home, ".claude/plugins/installed_plugins.json"), "w"),
        )
        saved = {k: os.environ.get(k) for k in ("HOME", "ATS_SAFE_PDF")}
        os.environ["HOME"] = home
        os.environ.pop("ATS_SAFE_PDF", None)
        try:
            got = gate.checker_path()
            os.remove(os.path.join(home, ".claude/plugins/installed_plugins.json"))
            none = gate.checker_path()
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        expect(
            got and "/1.10.0/" in got,
            "resolver: the registry's install (1.10.0) wins over a stray 1.9.0",
        )
        expect(none is None, "resolver: no registry entry -> None (fails closed)")

        # PDF metadata (operator, 2026-12-30): ASCII "Resume" role Title, visible Keywords, real date.
        meta = os.path.join(tmp, "meta")
        os.makedirs(meta)
        mpdf = os.path.join(meta, f"{name}-Resume-SampleRole.pdf")
        subprocess.run(
            ["bash", os.path.join(ROOT, "scripts", "theme-render.sh"), SAMPLE, mpdf,
             "--input", "role=Sample Role"],
            check=True,
        )  # fmt: skip
        info = gate.pdf_info(mpdf)
        title = info.get("Title", "")
        expect(
            title.endswith(" — Resume — Sample Role") and "Résumé" not in title,
            f"metadata: Title is '<Name> — Resume — <Role>' in ASCII 'Resume' ({title!r})",
        )  # fmt: skip
        kws = [k for k in info.get("Keywords", "").split(", ") if k]
        expect(5 <= len(kws) <= 7, f"metadata: 5-7 Keywords ({len(kws)})")
        expect(
            "1980" not in info.get("CreationDate", "1980"),
            "metadata: a real creation date, not 1980",
        )
        rows = gate.check_metadata(mpdf)
        expect(
            rows and all(r[0] for r in rows),
            f"metadata: title and keywords PASS ({len(rows)} rows)",
        )
        hidden = os.path.join(meta, f"{name}-Resume-Hidden.pdf")
        subprocess.run(
            ["bash", os.path.join(ROOT, "scripts", "theme-render.sh"), SAMPLE, hidden,
             "--input", "role=Sample Role", "--input", 'pdfkeywords=["Quantum Blockchain Synergy"]'],
            check=True,
        )  # fmt: skip
        rows = [r for r in gate.check_metadata(hidden) if r[1] == "metadata keywords"]
        expect(
            rows and not rows[0][0], "metadata: a Keyword the page never shows FAILS"
        )
        wrong = os.path.join(meta, f"{name}-CoverLetter-SampleRole.pdf")
        shutil.copy(mpdf, wrong)
        rows = [r for r in gate.check_metadata(wrong) if r[1] == "metadata title"]
        expect(
            rows and not rows[0][0], "metadata: a letter file with a Resume Title FAILS"
        )

        empty = os.path.join(tmp, "empty")
        os.makedirs(empty)
        rows = gate.check_folder(empty)
        expect(bool(rows) and not any(r[1] for r in rows), "empty folder: FAILS")

    print("pdf-gate-test: " + ("PASS" if not fails else f"{len(fails)} failure(s)"))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
