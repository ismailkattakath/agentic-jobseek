#!/usr/bin/env python3
"""Tests for scripts/watchlist-feed.py on mocked Greenhouse, Ashby and Lever responses (no network,
fabricated companies and places). A mutant with the location filter removed must fail this test.

Kept:     Staff AI Engineer, Springfield (greenhouse) · Principal ML Engineer, Remote Freedonia (ashby)
          · Staff Engineer, Agentic AI, Northshire (lever)
Dropped:  Senior AI Engineer (not Staff+) · Staff Accountant (not AI) · Staff AI Engineer,
          Shelbyville (location) · Staff LLM Engineer matching an existing folder · a board whose
          response is missing (reported FAILED, the feed continues)
"""

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = (
    sys.argv[1]
    if len(sys.argv) > 1
    else os.path.join(ROOT, "scripts", "watchlist-feed.py")
)

t = tempfile.mkdtemp()
fx = os.path.join(t, "fx")
apps = os.path.join(t, "applications", "acme-corp", "staff-llm-engineer")
os.makedirs(fx)
os.makedirs(apps)
json.dump(
    {
        "jobs": [
            {
                "title": "Staff AI Engineer",
                "location": {"name": "Springfield, NR"},
                "absolute_url": "https://x/1",
                "updated_at": "2026-11-27T00:00:00Z",
            },
            {
                "title": "Senior AI Engineer",
                "location": {"name": "Springfield, NR"},
                "absolute_url": "https://x/2",
            },
            {
                "title": "Staff AI Engineer",
                "location": {"name": "Shelbyville, SY"},
                "absolute_url": "https://x/3",
            },
            {
                "title": "Staff LLM Engineer",
                "location": {"name": "Springfield"},
                "absolute_url": "https://x/4",
            },
        ]
    },
    open(os.path.join(fx, "greenhouse-acme.json"), "w"),
)
json.dump(
    {
        "jobs": [
            {
                "title": "Principal ML Engineer",
                "location": "Remote - Freedonia",
                "jobUrl": "https://y/1",
                "publishedAt": "2026-11-25",
                "employmentType": "FullTime",
            },
            {
                "title": "Staff Accountant",
                "location": "Springfield",
                "jobUrl": "https://y/2",
            },
            {
                "title": "Member of Technical Staff, Agent Code",
                "location": "Springfield",
                "jobUrl": "https://y/3",
            },
            {
                "title": "Senior Member of Technical Staff, Multimodal AI",
                "location": "Springfield",
                "jobUrl": "https://y/4",
            },
            {
                "title": "Lead/Staff Product Manager (AI Automation)",
                "location": "Freedonia",
                "jobUrl": "https://y/5",
            },
        ]
    },
    open(os.path.join(fx, "ashby-beta.json"), "w"),
)
json.dump(
    [
        {
            "text": "Staff Engineer, Agentic AI",
            "categories": {"location": "Northshire", "commitment": "Full-time"},
            "hostedUrl": "https://z/1",
            "createdAt": 1795000000000,
        }
    ],
    open(os.path.join(fx, "lever-gamma.json"), "w"),
)
wl = os.path.join(t, "watchlist.md")
open(wl, "w").write(
    "# Watchlist\n\n| Company | ATS | Token |\n|---|---|---|\n"
    "| Acme Corp | greenhouse | acme |\n| Beta Inc | ashby | beta |\n"
    "| Gamma Ltd | lever | gamma |\n| Delta Co | greenhouse | delta |\n"
)
r = subprocess.run(
    [
        sys.executable,
        "-I",
        SCRIPT,
        wl,
        "--applications",
        os.path.join(t, "applications"),
        "--fixtures",
        fx,
        "--location",
        "springfield",
        "--location",
        "northshire",
        "--location",
        "freedonia",
    ],
    capture_output=True,
    text=True,
)
out = r.stdout
checks = {
    "kept Springfield Staff AI (greenhouse)": "https://x/1" in out,
    "kept Remote Freedonia Principal ML (ashby)": "https://y/1" in out,
    "kept Northshire Staff Agentic (lever)": "https://z/1" in out,
    "dropped Senior": "https://x/2" not in out,
    "dropped non-AI Staff": "https://y/2" not in out,
    "dropped off-target location": "https://x/3" not in out,
    "dropped existing folder": "https://x/4" not in out,
    "dropped plain Member of Technical Staff": "https://y/3" not in out,
    "kept Senior Member of Technical Staff": "https://y/4" in out,
    "dropped Staff Product Manager": "https://y/5" not in out,
    "missing board reported, feed continued": "FAILED board: Delta Co" in out
    and r.returncode == 0,
    "drop counts": "4 kept; dropped 4 not Staff+ AI, 1 location, 1 already a folder"
    in out,
}
for k, v in checks.items():
    print(f"{'ok  ' if v else 'FAIL'} {k}")
print(f"watchlist-feed-test: {sum(checks.values())}/{len(checks)} passed")
sys.exit(0 if all(checks.values()) else 1)
