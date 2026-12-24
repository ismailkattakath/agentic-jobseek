#!/usr/bin/env python3
"""tailor-merge.py <tailor.json> <resume.json> [--master <file>]

Build a tailored résumé from a fresh copy of the master ($JOBSEEK_MASTER_URL) plus ONLY the
flexible changes in tailor.json. The agent writes tailor.json, never resume.json, so a locked fact
(facts-check.py) has no way in: any key outside this shape is refused and nothing is written.

  {
    "basics":   {"label": "...", "summary": "..."},
    "work":     [{"name": "<employer, exactly as in the master>",
                  "startDate": "<only to tell two stints at one employer apart>",
                  "summary": "...", "highlights": ["..."], "keywords": ["..."]}],
    "skills":   [...],
    "projects": [...]
  }

A section left out stays as the master has it. "work" lists the roles to show; the others are
dropped, and the master's order is kept. In basics and work, null removes a flexible key.
Exit 1 on a refused change; exit 2 when a file or the master cannot be read.
"""

import argparse
import copy
import importlib.util
import json
import os
import sys

_spec = importlib.util.spec_from_file_location(
    "facts_check",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "facts-check.py"),
)
facts = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(facts)

SECTIONS = ("basics", "work", "skills", "projects")
BASICS = ("label", "summary")
WORK = ("summary", "highlights", "keywords")
WORK_ID = ("name", "startDate")  # these find the master's entry; they never write to it


def merge(changes, master):
    """Return (resume, refusals). The résumé is None when anything is refused."""
    if not isinstance(changes, dict):
        return None, ["tailor.json: must be one JSON object"]
    out, bad = copy.deepcopy(master), []

    def apply(where, target, edit, allowed, ident=()):
        for key, value in edit.items():
            if key in ident:
                continue
            if key not in allowed:
                bad.append(f"{where}.{key}: not a flexible field")
            elif value is None:
                target.pop(key, None)
            else:
                target[key] = value

    for key in changes:
        if key not in SECTIONS:
            bad.append(f"{key}: not a flexible section")
    basics = changes.get("basics", {})
    if isinstance(basics, dict):
        apply("basics", out.setdefault("basics", {}), basics, BASICS)
    else:
        bad.append("basics: must be an object")
    for key in ("skills", "projects"):
        if key in changes:
            if isinstance(changes[key], list):
                out[key] = copy.deepcopy(changes[key])
            else:
                bad.append(f"{key}: must be a list")
    if "work" in changes:
        roles, picked = out.get("work", []), set()
        edits = changes["work"]
        if not isinstance(edits, list):
            bad.append("work: must be a list")
            edits = []
        for i, edit in enumerate(edits):
            if not isinstance(edit, dict) or "name" not in edit:
                bad.append(f"work[{i}]: must be an object with the employer's name")
                continue
            where = f"work[{i}] {edit['name']!r}"
            hits = [
                n
                for n, role in enumerate(roles)
                if all(role.get(k) == edit[k] for k in WORK_ID if k in edit)
            ]
            if len(hits) != 1:
                bad.append(f"{where}: matches {len(hits)} master entries, needs 1")
            elif hits[0] in picked:
                bad.append(f"{where}: listed twice")
            else:
                picked.add(hits[0])
                apply(where, roles[hits[0]], edit, WORK, WORK_ID)
        out["work"] = [role for n, role in enumerate(roles) if n in picked]
    if not bad:
        bad = facts.compare(out, master)  # the same exact compare every build runs
    return (None if bad else out), bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("changes")
    ap.add_argument("out")
    ap.add_argument("--master", help="start from this file, not the live master")
    args = ap.parse_args()
    try:
        with open(args.changes) as f:
            changes = json.load(f)
        master = facts.load_master(args.master)
    except (OSError, KeyError, ValueError) as e:
        print(f"error: cannot read the changes or the master: {e!r}", file=sys.stderr)
        return 2
    resume, bad = merge(changes, master)
    for line in bad:
        print(f"REFUSED  {line}")
    if bad:
        print("REFUSED: nothing was written")
        return 1
    with open(args.out, "w") as f:
        json.dump(resume, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("MERGED flexible changes into a fresh copy of the master")
    return 0


if __name__ == "__main__":
    sys.exit(main())
