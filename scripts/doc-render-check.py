#!/usr/bin/env python3
"""doc-render-check.py <export.json|export.html>... — did a Markdown→Google Doc import render?

Before publishing, every Doc route runs ONE command (house-style's drive_create_file gate denies
anything else):
    doc-render-check.py --prepare <file.md>...   # lint + doc_md.py -> <file>.doc.md + --check
then sends <file>.doc.md's text verbatim as textContent. `--where` prints the doc_md.py in use.

Checks the Doc's HTML EXPORT (Kattakath Workspace drive_download_file_content,
exportMimeType text/html), never drive_read_file_content: that tool's Markdown view escapes
markup (\\*\\*, \\#) and mis-decodes emoji, so it reports defects the Doc does not have
(measured 2026-11-29 on the Apply List Doc: 0 literal ** and 46 bold spans in the export).

FAIL when the rendered text holds:
  - literal Markdown that should have rendered: **bold**, a leading "# ", a "|---|" table rule;
  - mojibake: UTF-8 read as Latin-1 (e.g. "ð\x9f", "â€", "Ã©");
  - escaped markup: "\\*", "\\#".
Input: the tool's saved JSON ({content: base64, title}) or a raw .html file.
"""

import base64
import html
import json
import os
import re
import subprocess
import sys

MOJIBAKE = re.compile("ð\x9f|ð[\x80-\xbf]|â€|Ã[\x80-\xbf©¨¢¤]")
LITERAL = {
    "literal **bold**": re.compile(r"\*\*[^*\n]+\*\*"),
    "literal heading #": re.compile(r"(^|\n)\s*#{1,6} "),
    "literal table rule": re.compile(r"\|\s*:?-{3,}"),
    "escaped markup": re.compile(r"\\[*#_]"),
}


def text_of(path):
    raw = open(path, encoding="utf-8").read()
    title = path
    if raw.lstrip().startswith("{"):
        d = json.loads(raw)
        title = d.get("title", path)
        raw = base64.b64decode(d["content"]).decode("utf-8")
    body = re.sub(r"<(style|script)\b.*?</\1>", "", raw, flags=re.S | re.I)
    # Code renders in a monospace font; a "# comment" there is correct, not a literal heading.
    body = re.sub(
        r"<span[^>]*font-family:[^\">]*(Mono|Courier|Consolas)[^>]*>.*?</span>",
        "",
        body,
        flags=re.S | re.I,
    )
    body = re.sub(r"<br\s*/?>|</(p|li|h\d|tr|td)>", "\n", body, flags=re.I)
    return title, html.unescape(re.sub(r"<[^>]+>", "", body)), raw


def check(path):
    title, text, raw = text_of(path)
    fails = [name for name, rx in LITERAL.items() if rx.search(text)]
    if MOJIBAKE.search(text):
        fails.append("mojibake")
    bold = len(re.findall(r"font-weight:\s*(700|bold)", raw))
    return title, fails, bold


# Drive's Markdown import treats <word> as HTML and drops it: "Tailor <company>" became
# "Tailor " (measured 2026-11-29 on the usage guide). Code spans and fences keep it literally.
ANGLE = re.compile(r"<(/?[A-Za-z][^<>\n]*)>")


def angle_tokens(md):
    """Unescaped <...> outside code, i.e. text the import would strip. Autolinks
    (<https://...>, <a@b>) render as links, so they are allowed."""
    md = re.sub(r"```.*?```|~~~.*?~~~", "", md, flags=re.S)
    md = re.sub(r"`[^`\n]*`", "", md)
    return [
        t
        for t in ANGLE.findall(md)
        if not re.match(r"(https?|mailto):|[^\s@]+@[^\s@]+$", t)
    ]


def lint(paths):
    """Pre-publish: refuse Markdown whose <placeholder> text the import would strip."""
    bad = 0
    for p in paths:
        toks = angle_tokens(open(p, encoding="utf-8").read())
        bad += bool(toks)
        shown = ", ".join(f"<{t}>" for t in sorted(set(toks))[:8])
        print(
            f"{'FAIL' if toks else 'PASS'}  {p}"
            + (
                f"  {len(toks)} angle-bracket token(s) the import strips: {shown}; use [placeholder] or a code span"
                if toks
                else ""
            )
        )
    print(f"doc-render-check --lint: {len(paths) - bad}/{len(paths)} PASS")
    return 1 if bad else 0


def doc_md_path():
    """house-style's doc_md.py, the same copy its drive_create_file gate (doc-gate.py) runs:
    $HOUSE_STYLE_DOC_MD, else the installed plugin's path from installed_plugins.json, read at
    run time so a plugin update needs no change here. None when neither resolves."""
    env = os.environ.get("HOUSE_STYLE_DOC_MD")
    if env:
        return env if os.path.isfile(env) else None
    reg = os.path.expanduser("~/.claude/plugins/installed_plugins.json")
    try:
        plugins = json.load(open(reg, encoding="utf-8"))["plugins"]
    except (OSError, ValueError, KeyError):
        return None
    for key, installs in plugins.items():
        if key.split("@")[0] != "house-style":
            continue
        for inst in installs:
            p = os.path.join(
                inst.get("installPath", ""), "skills/house-style/scripts/doc_md.py"
            )
            if os.path.isfile(p):
                return p
    return None


def prepared_path(src):
    """report.md -> report.doc.md; a file already named *.doc.md is checked in place."""
    if src.endswith(".doc.md"):
        return src
    return (src[:-3] if src.endswith(".md") else src) + ".doc.md"


def prepare(paths):
    """Pre-publish, the ONE step every Doc route runs: the angle-bracket lint, then house-style's
    doc_md.py (Title Case, bold lead-ins as headings) into <src>.doc.md, then `doc_md.py --check`
    (the exact check its drive_create_file gate denies on). PASS names the file whose text goes,
    byte for byte, into textContent. Fails closed when doc_md.py cannot be found."""
    tool = doc_md_path()
    if not tool:
        print(
            "FAIL  house-style doc_md.py not found ($HOUSE_STYLE_DOC_MD, or house-style in "
            "~/.claude/plugins/installed_plugins.json): the check fails closed"
        )
        return 1
    bad = 0
    for src in paths:
        reasons = [
            f"<{t}> is stripped by the import; use [placeholder] or a code span"
            for t in sorted(set(angle_tokens(open(src, encoding="utf-8").read())))
        ]
        out = prepared_path(src)
        if out != src:
            # No -I: doc_md.py imports its sibling common.py (house-style < 2.4.1 needs sys.path[0]).
            r = subprocess.run(
                [sys.executable, tool, src], capture_output=True, text=True, timeout=60
            )
            if r.returncode != 0:
                reasons.append(
                    f"doc_md.py failed (exit {r.returncode}): {r.stderr.strip()[-300:]}"
                )
            else:
                open(out, "w", encoding="utf-8").write(r.stdout)
        if os.path.isfile(out) and not any(x.startswith("doc_md.py") for x in reasons):
            r = subprocess.run(
                [sys.executable, tool, "--check", out],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if r.returncode != 0:
                reasons += [
                    line[2:] if line.startswith("- ") else line
                    for line in (r.stderr or r.stdout).strip().splitlines()
                ] or [f"doc_md.py --check failed (exit {r.returncode})"]
        bad += bool(reasons)
        if reasons:
            print(f"FAIL  {src}")
            for x in reasons:
                print(f"      - {x}")
        else:
            print(f"PASS  {src} -> send {out} verbatim as textContent")
    print(
        f"doc-render-check --prepare: {len(paths) - bad}/{len(paths)} PASS  (doc_md: {tool})"
    )
    return 1 if bad else 0


def main():
    if sys.argv[1:2] == ["--lint"]:
        sys.exit(lint(sys.argv[2:]))
    if sys.argv[1:2] == ["--prepare"]:
        sys.exit(prepare(sys.argv[2:]))
    if sys.argv[1:2] == ["--where"]:
        p = doc_md_path()
        print(p or "house-style doc_md.py: NOT FOUND")
        sys.exit(0 if p else 1)
    bad = 0
    src = None
    args = sys.argv[1:]
    if args[:1] == ["--source"]:
        src, args = args[1], args[2:]
    toks = angle_tokens(open(src, encoding="utf-8").read()) if src else []
    for p in args:
        title, fails, bold = check(p)
        if toks:
            text = text_of(p)[1]
            lost = sorted({t for t in toks if t not in text})
            if lost:
                fails.append(
                    "stripped <…> text: " + ", ".join(f"<{t}>" for t in lost[:8])
                )
        bad += bool(fails)
        print(
            f"{'FAIL' if fails else 'PASS'}  {title}  ({bold} bold spans){'  ' + ', '.join(fails) if fails else ''}"
        )
    print(f"doc-render-check: {len(args) - bad}/{len(args)} PASS")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
