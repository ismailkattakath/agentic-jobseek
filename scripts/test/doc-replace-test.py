#!/usr/bin/env python3
"""Tests for scripts/doc-replace.py on synthetic role folders. No real Doc or personal data.

Cases:
  good           rendered export, one matching line   -> exit 0, relinked, RETIRE printed, logged
  dry run        same without --write                 -> exit 0, status.md unchanged, no RETIRE
  bad export     literal **bold** in the export        -> exit 1, unchanged, no RETIRE
  wrong old id   the line names another Doc            -> exit 1, unchanged
  two lines      two "- Cover letter: " lines          -> exit 1, unchanged
  same ids       old == new                            -> exit 1
"""

import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "scripts", "doc-replace.py")
OLD = "1" + "a" * 43
NEW = "1" + "b" * 43
OTHER = "1" + "c" * 43
GOOD_HTML = "<html><body><h1>Cover letter</h1><p><span style='font-weight:700'>Acme</span> role.</p></body></html>"
BAD_HTML = "<html><body><p>**Acme** role.</p></body></html>"
STATUS = (
    "# Acme Corp / Staff Engineer\n\n## Documents\n\n"
    "- Cover letter: https://docs.google.com/document/d/{id}/edit\n{extra}\n"
    "## Log\n\n- 2026-01-01: scaffolded.\n"
)


def case(name, html, status_id=OLD, extra="", old=OLD, new=NEW, write=True, want=0):
    d = tempfile.mkdtemp()
    st = os.path.join(d, "status.md")
    before = STATUS.format(id=status_id, extra=extra)
    open(st, "w").write(before)
    ex = os.path.join(d, "export.html")
    open(ex, "w").write(html)
    argv = [sys.executable, "-I", SCRIPT, d, "Cover letter", old, new, ex]
    r = subprocess.run(
        argv + (["--write"] if write else []), capture_output=True, text=True
    )
    after = open(st).read()
    ok = r.returncode == want
    if want == 0 and write:
        ok = (
            ok
            and NEW in after
            and OLD in after.split("## Log")[1]
            and f"RETIRE {OLD}" in r.stdout
        )
        ok = ok and after.index("scaffolded") < after.index("replaced by")
    else:
        ok = ok and after == before and "RETIRE" not in r.stdout
    print(f"{'ok  ' if ok else 'FAIL'} {name} (exit {r.returncode})")
    return ok


results = [
    case("good", GOOD_HTML),
    case("dry run", GOOD_HTML, write=False),
    case("bad export", BAD_HTML, want=1),
    case("wrong old id", GOOD_HTML, status_id=OTHER, want=1),
    case(
        "two lines",
        GOOD_HTML,
        extra=f"- Cover letter: https://docs.google.com/document/d/{OTHER}/edit\n",
        want=1,
    ),
    case("same ids", GOOD_HTML, new=OLD, want=1),
]
print(f"doc-replace-test: {sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
