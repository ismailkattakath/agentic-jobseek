#!/usr/bin/env python3
"""doc-replace.py <role-folder> <kind> <old-doc-id> <new-doc-id> <new-export> [--write]

Create -> verify -> relink -> retire, enforced in code (the coordinator's review, 2026-11-29:
twice in one session an old Doc was trashed before its replacement existed). Drive writes go
through the Kattakath Workspace connector, so the agent CREATES the new Doc first
(drive_create_file + text/markdown) and exports it (drive_download_file_content, text/html).
This script then:

  1. verifies the export with doc-render-check.py (the same gate every Doc passes);
  2. checks the role's status.md has exactly one "- <kind>: " line, and that it names old-doc-id;
  3. with --write, points that line at new-doc-id and logs the swap;
  4. only then prints "RETIRE <old-doc-id>". Nothing earlier may trash, move or unlink the old Doc.

Exit 0 = relinked (or, without --write, would relink); 1 = refused, the old Doc stays live.
Prints ids and counts only, never Doc content.
"""

import datetime
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOC_ID = re.compile(r"^[A-Za-z0-9_-]{25,}$")


def refuse(msg: str) -> int:
    print(f"doc-replace: REFUSED: {msg}. The old Doc stays live; do not retire it.")
    return 1


def main(argv: list[str]) -> int:
    write = "--write" in argv
    args = [a for a in argv if a != "--write"]
    if len(args) != 5:
        print((__doc__ or "").strip().splitlines()[0])
        return 2
    folder, kind, old, new, export = args
    for name, v in (("old", old), ("new", new)):
        if not DOC_ID.match(v):
            return refuse(f"{name}-doc-id {v!r} is not a Drive file id")
    if old == new:
        return refuse("old and new ids are the same")

    check = subprocess.run(
        [sys.executable, "-I", str(HERE / "doc-render-check.py"), export],
        capture_output=True,
        text=True,
    )
    if check.returncode:
        print(check.stdout.strip())
        return refuse("the new Doc's export failed doc-render-check")

    status = Path(folder) / "status.md"
    if not status.is_file():
        return refuse(f"{status} not found")
    text = status.read_text()
    lines = [
        i
        for i, ln in enumerate(text.splitlines())
        if ln.lower().startswith(f"- {kind.lower()}: ")
    ]
    if len(lines) != 1:
        return refuse(f'status.md has {len(lines)} "- {kind}: " lines, needs exactly 1')
    rows = text.splitlines(keepends=True)
    line = rows[lines[0]]
    if old not in line:
        return refuse(f'the "- {kind}: " line does not name {old}')
    if new in text:
        return refuse(f"status.md already names {new}")

    if not write:
        print(f"doc-replace: would relink {kind} {old} -> {new} (dry run; add --write)")
        return 0
    rows[lines[0]] = line.replace(old, new)
    today = datetime.date.today().isoformat()
    entry = f"- {today}: {kind} replaced by {new} (verified); {old} to retire.\n"
    log = next((i for i, r in enumerate(rows) if r.strip() == "## Log"), None)
    if log is None:
        rows += ["\n## Log\n\n", entry]
    else:  # newest last: insert before the next section, or at the end
        end = next(
            (i for i in range(log + 1, len(rows)) if rows[i].startswith("## ")),
            len(rows),
        )
        while end > log + 1 and not rows[end - 1].strip():
            end -= 1
        if rows[end - 1 : end] and not rows[end - 1].endswith("\n"):
            rows[end - 1] += "\n"
        rows.insert(end, entry)
    out = "".join(rows)
    tmp = status.with_suffix(".md.tmp")
    tmp.write_text(out)
    os.replace(tmp, status)
    print(f"doc-replace: relinked {kind} {old} -> {new}")
    print(f"RETIRE {old}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
