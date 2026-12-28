#!/usr/bin/env python3
"""The Doc route on house-style's own scripts (no stub): scripts/house-style-dir resolves them,
and doc_md.py --prepare passes the report shapes this repo publishes. Synthetic text only.

Needs HOUSE_STYLE_DIR (the flake's pinned house-style skill dir) and markdownlint-cli2 on PATH.

Cases:
  resolve env            $HOUSE_STYLE_DIR with the Doc scripts       -> printed
  resolve installed      installed_plugins.json names a good install  -> printed
  resolve too old        a copy without doc_check.py / doc_style.py   -> exit 1, names the fix
  prepare report shapes  Apply List, strategy, shortlist, red team    -> PASS
  prepare cover letter   '# <Name>' letterhead first                  -> PASS
  untitled letter        contact line first                           -> FAIL
"""

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RESOLVER = os.path.join(ROOT, "scripts", "house-style-dir")
HS = os.environ["HOUSE_STYLE_DIR"]

DOCS = {
    "apply.md": "# Apply List — 2026-01-05\n\nUsing this system: [Guide](https://example.com/g)\n\n"
    "## Now\n\n| # | Company | Role | step | URL |\n| :--- | :--- | :--- | :--- | :--- |\n"
    "| 1 | Acme Corp | Staff Engineer | **Submit** (ready). | https://example.com/1 |\n\n"
    "## Apply this week\n\n| # | Company | Role | step | URL |\n| :--- | :--- | :--- | :--- | :--- |\n"
    "| 1 | Globex | Principal Engineer | Scaffold, tailor. | https://example.com/2 |\n",
    "strategy.md": "# Strategy — 2026-01-05\n\n## Verdict\n\nLead with platform roles.\n\n"
    "## Positioning\n\n**Top proof points**\n\n- Guardrails in code (`ev-0001`).\n\n"
    "## Channels\n\n```text\ndirect ──► referral ──► agency\n```\n",
    "shortlist.md": "# Shortlist — 2026-01-05\n\n| rank | company | fit | next action |\n"
    "|---|---|---|---|\n| 1 | Acme Corp | 78 | tailor |\n\n## Excluded\n\n"
    "| company | reason |\n|---|---|\n| Hooli | below the floor |\n",
    "redteam.md": "# Red Team — 2026-01-05\n\n## hm-skeptic\n\n| finding | verdict |\n"
    "|---|---|\n| No eval metric | open: needs operator decision |\n",
    "cover.md": "# Jane Doe\n\njane@example.com | Springfield, NR\n\nJanuary 5, 2026\n\n"
    "Dear Acme Hiring Team,\n\nBody.\n\nSincerely, Jane Doe\n",
}


def run(args, env=None):
    return subprocess.run(args, capture_output=True, text=True, env=env)


def main():
    results = []

    def case(name, ok, detail=""):
        results.append(ok)
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}{'' if ok else '  ' + detail}")

    with tempfile.TemporaryDirectory() as tmp:
        r = run([sys.executable, "-I", RESOLVER])
        case("resolve env", r.returncode == 0 and r.stdout.strip() == HS, r.stderr)

        home = os.path.join(tmp, "home")
        os.makedirs(os.path.join(home, ".claude/plugins"))
        install = os.path.dirname(os.path.dirname(HS))  # <install>/skills/house-style
        json.dump(
            {"plugins": {"house-style@kattakath": [{"installPath": install}]}},
            open(os.path.join(home, ".claude/plugins/installed_plugins.json"), "w"),
        )
        env = {k: v for k, v in os.environ.items() if k != "HOUSE_STYLE_DIR"}
        env["HOME"] = home
        r = run([sys.executable, "-I", RESOLVER], env)
        case(
            "resolve installed",
            r.returncode == 0 and r.stdout.strip() == HS.rstrip("/"),
            r.stderr,
        )

        old = os.path.join(tmp, "old/skills/house-style")
        os.makedirs(os.path.join(old, "scripts"))
        open(os.path.join(old, "scripts/doc_md.py"), "w").write("")
        r = run([sys.executable, "-I", RESOLVER], dict(os.environ, HOUSE_STYLE_DIR=old))
        case(
            "resolve too old",
            r.returncode == 1
            and "plugin update" in r.stderr
            and "doc_check.py" in r.stderr,
            r.stderr,
        )

        paths = []
        for name, text in DOCS.items():
            p = os.path.join(tmp, name)
            open(p, "w", encoding="utf-8").write(text)
            paths.append(p)
        r = run(
            [
                sys.executable,
                "-I",
                os.path.join(HS, "scripts/doc_md.py"),
                "--prepare",
                *paths,
            ]
        )
        prepared = all(os.path.isfile(p[:-3] + ".doc.md") for p in paths)
        case(
            "prepare report shapes + cover letter",
            r.returncode == 0 and prepared,
            r.stdout + r.stderr,
        )

        bad = os.path.join(tmp, "untitled.md")
        open(bad, "w").write("Jane Doe | Springfield, NR\n\nDear Acme Hiring Team,\n")
        r = run(
            [
                sys.executable,
                "-I",
                os.path.join(HS, "scripts/doc_md.py"),
                "--prepare",
                bad,
            ]
        )
        case("untitled letter fails", r.returncode != 0, r.stdout + r.stderr)

    print(f"doc-route-test: {sum(results)}/{len(results)} passed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
