#!/usr/bin/env python3
"""Tests for scripts/doc-render-check.py on synthetic Google-Docs-shaped HTML exports. No real Doc
or personal data enters the build.

Cases:
  rendered      real bold span, heading, emoji, table               -> PASS
  code comment  "# comment" inside a monospace code span             -> PASS (not a heading)
  literal bold  "**x**" left as text                                 -> FAIL
  literal head  "# Title" left as text                               -> FAIL
  table rule    "|---|" left as text                                 -> FAIL
  escaped       "\\*" or "\\#" in the text                           -> FAIL
  mojibake      an emoji's UTF-8 read as Latin-1 ("ð\\x9f\\x94´")    -> FAIL
  json input    the connector's saved {content: base64} shape         -> parsed, PASS
"""

import base64
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location(
    "drc", os.path.join(ROOT, "scripts", "doc-render-check.py")
)
assert spec and spec.loader
drc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(drc)
DRC = os.path.join(ROOT, "scripts", "doc-render-check.py")

GOOD = (
    "<html><head><style>.c1{color:red}</style></head><body>"
    "<h1>Apply List</h1><h2>\U0001f534 Now</h2>"
    '<p><span style="font-weight:700">Acme Corp</span> · Staff Engineer</p>'
    "<table><tr><td>Role</td><td>Fit</td></tr><tr><td>Staff</td><td>88</td></tr></table>"
    "</body></html>"
)
CASES = [
    ("rendered", GOOD, True),
    (
        "code comment",
        '<p><span style="font-family:&quot;Roboto Mono&quot;">#  run the scaffold</span></p>',
        True,
    ),
    ("literal bold", "<p>**Acme Corp** · Staff</p>", False),
    ("literal heading", "<p># Apply List</p>", False),
    ("literal table rule", "<p>| Role | Fit |</p><p>|---|---|</p>", False),
    ("escaped markup", "<p>\\*\\*Acme\\*\\* and \\#4</p>", False),
    ("mojibake", "<h2>\u00f0\u009f\u0094\u00b4 Now</h2>", False),
]


def main():
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, body, want in CASES:
            p = os.path.join(tmp, name.replace(" ", "-") + ".html")
            open(p, "w", encoding="utf-8").write(body)
            _, defects, _ = drc.check(p)
            ok = (not defects) == want
            print(
                f"  {'ok  ' if ok else 'FAIL'}  {name}: {'PASS' if not defects else defects}"
            )
            if not ok:
                fails.append(name)
        p = os.path.join(tmp, "export.json")
        json.dump(
            {
                "title": "Apply List",
                "content": base64.b64encode(GOOD.encode()).decode(),
            },
            open(p, "w"),
        )
        title, defects, bold = drc.check(p)
        ok = not defects and title == "Apply List" and bold == 1
        print(
            f"  {'ok  ' if ok else 'FAIL'}  json input: title={title!r} bold={bold} defects={defects}"
        )
        if not ok:
            fails.append("json input")
        # Angle-bracket placeholders: the import strips <word> as HTML (2026-11-29).
        lint_cases = [
            ("lint: bare placeholder", "Run Tailor <company> now.\n", ["company"]),
            ("lint: code span kept", "Run `tailor <company>` now.\n", []),
            ("lint: fence kept", "```\nscripts/x.sh <folder>\n```\n", []),
            ("lint: autolink kept", "See <https://example.com/x>.\n", []),
            ("lint: square brackets", "Run Tailor [company] now.\n", []),
        ]
        for name, md, want in lint_cases:
            got = drc.angle_tokens(md)
            ok = got == want
            print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {got}")
            if not ok:
                fails.append(name)
        # --source: the token's text missing from the export is a FAIL.
        src = os.path.join(tmp, "src.md")
        open(src, "w").write("Tailor <company> today.\n")
        exp = os.path.join(tmp, "stripped.html")
        open(exp, "w").write("<html><body><p>Tailor  today.</p></body></html>")
        r = subprocess.run(
            [sys.executable, "-I", DRC, "--source", src, exp],
            capture_output=True,
            text=True,
        )
        ok = r.returncode == 1 and "stripped" in r.stdout
        print(f"  {'ok  ' if ok else 'FAIL'}  --source: stripped token caught")
        if not ok:
            fails.append("--source")
    print(
        "doc-render-check-test: "
        + ("PASS" if not fails else f"{len(fails)} failure(s)")
    )
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
