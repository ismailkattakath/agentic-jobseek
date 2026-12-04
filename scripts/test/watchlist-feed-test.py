#!/usr/bin/env python3
"""Tests for scripts/watchlist-feed.py on mocked Greenhouse, Ashby and Lever responses (no network,
fabricated companies). A mutant with the location filter removed must fail this test.

Kept:     Staff AI Engineer, Toronto (greenhouse) · Principal ML Engineer, Remote Canada (ashby)
          · Staff Engineer, Agentic AI, Ontario (lever)
Dropped:  Senior AI Engineer (not Staff+) · Staff Accountant (not AI) · Staff AI Engineer, San
          Francisco (location) · Staff LLM Engineer matching an existing folder · a board whose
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
                "location": {"name": "Toronto, ON"},
                "absolute_url": "https://x/1",
                "updated_at": "2026-11-27T00:00:00Z",
            },
            {
                "title": "Senior AI Engineer",
                "location": {"name": "Toronto, ON"},
                "absolute_url": "https://x/2",
            },
            {
                "title": "Staff AI Engineer",
                "location": {"name": "San Francisco, CA"},
                "absolute_url": "https://x/3",
            },
            {
                "title": "Staff LLM Engineer",
                "location": {"name": "Toronto"},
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
                "location": "Remote - Canada",
                "jobUrl": "https://y/1",
                "publishedAt": "2026-11-25",
                "employmentType": "FullTime",
            },
            {
                "title": "Staff Accountant",
                "location": "Toronto",
                "jobUrl": "https://y/2",
            },
            {
                "title": "Member of Technical Staff, Agent Code",
                "location": "Toronto",
                "jobUrl": "https://y/3",
            },
            {
                "title": "Senior Member of Technical Staff, Multimodal AI",
                "location": "Toronto",
                "jobUrl": "https://y/4",
            },
            {
                "title": "Lead/Staff Product Manager (AI Automation)",
                "location": "Canada",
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
            "categories": {"location": "Ontario", "commitment": "Full-time"},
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
        "toronto",
        "--location",
        "ontario",
        "--location",
        "canada",
    ],
    capture_output=True,
    text=True,
)
out = r.stdout
checks = {
    "kept Toronto Staff AI (greenhouse)": "https://x/1" in out,
    "kept Remote Canada Principal ML (ashby)": "https://y/1" in out,
    "kept Ontario Staff Agentic (lever)": "https://z/1" in out,
    "dropped Senior": "https://x/2" not in out,
    "dropped non-AI Staff": "https://y/2" not in out,
    "dropped US location": "https://x/3" not in out,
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
