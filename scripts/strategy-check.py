#!/usr/bin/env python3
"""Gate a job-strategy run's output (ADR-0008 § 4). Code checks the gate, not an agent.

  scripts/strategy-check.py <out-dir> [--min-roles N]

Fails (exit 1) when:
  - shortlist.md cites a doc_id that is not in evidence/approved.jsonl (pending, rejected or
    unknown ids are not evidence: rules/evidence-gate.md);
  - shortlist.md cites no doc_id at all, or names fewer than --min-roles role URLs;
  - redteam.md lacks a finding from each reviewer (HM-, EV-, CM- ids), or a finding has no
    ruling (fixed / rebutted / open).
Reads $JOBSEEK_DRIVE_DIR for the evidence files; prints counts and ids only, never content.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
URL = re.compile(r"https?://[^\s)|>]+")
# A UUID inside a posting link (an ATS job id: jobs.lever.co/<co>/<uuid>) is not a citation.
# The 2026-12-28 weekly run failed its gate on three of these. Strip URLs, and scheme-less
# links (a dotted host, then a path), before matching doc_ids. Only a LINK is stripped: a
# citation written `doc_id=<uuid>` or `evidence/<uuid>` is still checked, so a pending or
# unknown id cannot slip through in that form.
HOST_PATH = re.compile(r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)+/[^\s)|>]*", re.I)


def cited_ids(text: str) -> set[str]:
    """doc_ids cited in text: every UUID outside a URL or a scheme-less link."""
    return set(UUID.findall(HOST_PATH.sub(" ", URL.sub(" ", text))))


RULING = re.compile(r"\b(fixed|rebutted|open)\b", re.I)


def ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {json.loads(line)["doc_id"] for line in path.open() if line.strip()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--min-roles", type=int, default=0)
    ap.add_argument(
        "--lite",
        action="store_true",
        help="a lite run (ADR-0009) has only the evidence auditor: check EV- findings, skip HM-/CM-",
    )
    a = ap.parse_args()
    drive = os.environ.get("JOBSEEK_DRIVE_DIR")
    if not drive:
        sys.exit("strategy-check: JOBSEEK_DRIVE_DIR is unset")
    ev = Path(drive) / "evidence"
    approved, pending, rejected = (
        ids(ev / f"{s}.jsonl") for s in ("approved", "pending", "rejected")
    )
    out = Path(a.out)
    fails = []

    shortlist = (out / "shortlist.md").read_text().split("## Excluded")[0]
    cited = cited_ids(shortlist)
    bad = sorted(cited - approved)
    print(
        f"shortlist: {len(cited)} distinct doc_ids cited, {len(cited) - len(bad)} approved"
    )
    for d in bad:
        state = (
            "pending" if d in pending else "rejected" if d in rejected else "unknown"
        )
        fails.append(f"shortlist cites {state} doc_id {d}")
    if not cited:
        fails.append("shortlist cites no doc_id")
    roles = len(set(URL.findall(shortlist)))
    print(f"shortlist: {roles} distinct role URLs")
    if roles < a.min_roles:
        fails.append(f"shortlist has {roles} role URLs, needs {a.min_roles}")

    red = out / "redteam.md"
    if not red.is_file():
        fails.append(
            "redteam.md missing (the revision has not run, so no finding is ruled)"
        )
    rows = [
        ln
        for ln in (red.read_text().splitlines() if red.is_file() else [])
        if re.search(r"\b(HM|EV|CM)-\d+\b", ln)
    ]
    for p in ("EV",) if a.lite else ("HM", "EV", "CM"):
        mine = [ln for ln in rows if re.search(rf"\b{p}-\d+\b", ln)]
        ruled = [ln for ln in mine if RULING.search(ln)]
        opened = [ln for ln in mine if re.search(r"\bopen\b", ln, re.I)]
        print(
            f"redteam {p}: {len(mine)} findings, {len(ruled)} ruled, {len(opened)} open"
        )
        if not mine:
            fails.append(f"redteam has no {p} finding")
        elif len(ruled) < len(mine):
            fails.append(
                f"redteam {p}: {len(mine) - len(ruled)} finding(s) without a ruling"
            )

    for f in fails:
        print(f"FAIL {f}")
    print(
        "strategy-check: PASS"
        if not fails
        else f"strategy-check: {len(fails)} failure(s)"
    )
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
