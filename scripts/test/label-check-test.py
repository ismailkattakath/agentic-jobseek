#!/usr/bin/env python3
"""Tests for scripts/label-check.py (operator, 2026-12-30): the headline is
'<level> Engineer · <focus>', never the posting's title, and agrees with the summary's level.
Also scripts/pdf-keywords.py: keywords come only from visible text. Fabricated values only."""

import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load(name, file):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(ROOT, "scripts", file)
    )
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


lc = load("label_check", "label-check.py")
pk = load("pdf_keywords", "pdf-keywords.py")
TITLE = "Staff Software Developer, Widgets & Automation"
SUMMARY = "Principal engineer for multi-tenant SaaS."
CASES = [
    ("Staff / Principal Engineer · Agentic AI & Backend", True),
    ("Principal Software Engineer · Platforms & APIs", True),
    (
        "Staff Software Developer, Widgets & Automation | Agentic AI",
        False,
    ),  # pipe + title
    (
        "Staff Software Developer, Widgets & Automation · Agentic AI",
        False,
    ),  # the posting title
    ("Staff Engineer · Agentic AI", False),  # summary opens with "Principal"
    ("Agentic AI & Backend", False),  # no level part
    ("Principal Architect · Agentic AI", False),  # no Engineer / Developer
    ("", False),
]


def main():
    fails = []

    def check(ok, label):
        print(("  ok    " if ok else "  FAIL  ") + label)
        if not ok:
            fails.append(label)

    for label, want in CASES:
        ok, why = lc.check(label, SUMMARY, TITLE)
        check(ok == want, f"{'accepts' if want else 'refuses'} {label!r} ({why})")

    resume = {
        "skills": [
            {"name": "A", "keywords": ["Python", "FastAPI", "Go, Rust"]},
            {"name": "B", "keywords": ["AWS Lambda", "Terraform"]},
            {"name": "C", "keywords": ["python", "A Very Long Five Word Term"]},
        ]
    }
    got = pk.keywords(resume)
    check(
        got == ["Python", "AWS Lambda", "FastAPI", "Terraform"],
        f"résumé keywords: round-robin, deduped, no comma or 5-word terms ({got})",
    )
    letter = {
        "salutation": "Dear Hiring Manager,",
        "paragraphs": [{"text": "I ship Terraform and python."}],
    }
    got = pk.keywords(resume, letter)
    check(
        got == ["Python", "Terraform"],
        f"letter keywords: only terms the letter shows ({got})",
    )

    print(f"label-check-test: {'PASS' if not fails else f'{len(fails)} FAIL'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
