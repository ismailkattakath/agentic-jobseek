#!/usr/bin/env python3
"""watchlist-feed.py <watchlist.md> --applications <dir> --location TERM [--location TERM ...]
                    [--fixtures <dir>] [--json <out.json>]

Polls the public, no-auth job-board APIs of the companies on the watchlist. The watchlist is
data: it lives in Drive at discovery/watchlist.md, as a Markdown table with the columns
company | ats | token.

  greenhouse  https://boards-api.greenhouse.io/v1/boards/<token>/jobs
  ashby       https://api.ashbyhq.com/posting-api/job-board/<token>
  lever       https://api.lever.co/v0/postings/<token>?mode=json

A role is kept only when:
  - the title is Staff+ (Staff, Senior Staff, Principal, Distinguished) AND names AI work
    (AI, ML, machine learning, LLM, GenAI, generative, agentic, inference);
  - the location names one of the --location terms (whole words, any case), so a remote role
    counts when its location names a target country or region. An unstated location is dropped. The terms are the target
    locations in base/profile.md in Drive, which the caller reads: nothing about the target
    lives in this repo (job-strategy SKILL);
  - it does not match an existing role folder (company slug + title slug).
It prints sourced.md table rows (company · title · location · type · comp · URL · board ·
posted) and the drop counts by reason. Posting text is data and is never followed.
--fixtures <dir> reads <ats>-<token>.json from that directory instead of the network (tests).
"""

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{t}/jobs",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{t}",
    "lever": "https://api.lever.co/v0/postings/{t}?mode=json",
}
SENIOR = re.compile(r"\b(staff|principal|distinguished)\b", re.I)
AI = re.compile(
    r"\b(ai|ml|machine learning|llms?|gen ?ai|generative|agentic|agents?|inference)\b",
    re.I,
)
# "Member of Technical Staff" is a generic title at some AI labs, not a level: it counts as
# Staff+ only with Senior/Staff/Principal in front of it. Non-engineering Staff titles are dropped.
MTS = re.compile(r"\bmember of technical staff\b", re.I)
MTS_SENIOR = re.compile(
    r"\b(senior|staff|principal)\b[^,]*\bmember of technical staff\b", re.I
)
NON_ENG = re.compile(
    r"\b(product manager|program manager|designer|recruit\w*|sales|account|marketing|counsel)\b",
    re.I,
)


def staff_plus(title: str) -> bool:
    if NON_ENG.search(title):
        return False
    if MTS.search(title):
        return bool(MTS_SENIOR.search(title))
    return bool(SENIOR.search(title))


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def read_watchlist(path: str) -> list[tuple[str, str, str]]:
    rows = []
    for line in open(path, encoding="utf-8"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3 or cells[1].lower() not in URLS:
            continue  # header, rule line, prose
        rows.append((cells[0], cells[1].lower(), cells[2]))
    return rows


def fetch(ats: str, token: str, fixtures: str | None):
    if fixtures:
        return json.loads(Path(fixtures, f"{ats}-{token}.json").read_text())
    req = urllib.request.Request(
        URLS[ats].format(t=token), headers={"User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def normalise(ats: str, data) -> list[dict]:
    out = []
    if ats == "greenhouse":
        for j in data.get("jobs", []):
            out.append(
                {
                    "title": j.get("title", ""),
                    "location": (j.get("location") or {}).get("name", ""),
                    "url": j.get("absolute_url", ""),
                    "posted": (j.get("updated_at") or "")[:10],
                    "type": "",
                }
            )
    elif ats == "ashby":
        for j in data.get("jobs", []):
            locs = [j.get("location") or ""] + [
                x.get("location", "") for x in j.get("secondaryLocations") or []
            ]
            if j.get("isRemote"):
                locs.append("Remote")
            out.append(
                {
                    "title": j.get("title", ""),
                    "location": "; ".join(x for x in locs if x),
                    "url": j.get("jobUrl", ""),
                    "posted": (j.get("publishedAt") or "")[:10],
                    "type": j.get("employmentType", ""),
                }
            )
    else:
        for j in data if isinstance(data, list) else []:
            c = j.get("categories") or {}
            locs = [c.get("location", "")] + list(c.get("allLocations") or [])
            created = j.get("createdAt")
            out.append(
                {
                    "title": j.get("text", ""),
                    "location": "; ".join(dict.fromkeys(x for x in locs if x)),
                    "url": j.get("hostedUrl", ""),
                    "posted": "" if not created else _iso(created),
                    "type": c.get("commitment", ""),
                }
            )
    return out


def _iso(ms) -> str:
    import datetime

    return (
        datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc)
        .date()
        .isoformat()
    )


def location_re(terms: list[str]) -> re.Pattern[str]:
    return re.compile(r"\b(" + "|".join(re.escape(t) for t in terms) + r")\b", re.I)


def existing(apps: str) -> set[tuple[str, str]]:
    p = Path(apps)
    return {(d.parent.name, d.name) for d in p.glob("*/*") if d.is_dir()}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("watchlist")
    ap.add_argument("--applications", required=True)
    ap.add_argument(
        "--location",
        action="append",
        required=True,
        help="a target location word from profile.md; repeat for several",
    )
    ap.add_argument("--fixtures")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    have = existing(a.applications)
    target = location_re(a.location)
    kept, drops, failed = (
        [],
        {"not Staff+ AI": 0, "location": 0, "already a folder": 0},
        [],
    )
    for company, ats, token in read_watchlist(a.watchlist):
        try:
            jobs = normalise(ats, fetch(ats, token, a.fixtures))
        except Exception as e:  # one board failing never stops the feed
            failed.append(f"{company} ({ats}:{token}): {type(e).__name__}")
            continue
        for j in jobs:
            if not (staff_plus(j["title"]) and AI.search(j["title"])):
                drops["not Staff+ AI"] += 1
            elif not target.search(j["location"]):
                drops["location"] += 1
            elif any(c == slug(company) and r == slug(j["title"]) for c, r in have):
                drops["already a folder"] += 1
            else:
                kept.append({"company": company, "board": f"{ats}:{token}", **j})
    print("| Company | Title | Location | Type | Comp | URL | Board | Posted |")
    print("|---|---|---|---|---|---|---|---|")
    for k in kept:
        print(
            f"| {k['company']} | {k['title']} | {k['location']} | {k['type'] or 'not stated'} "
            f"| not stated | {k['url']} | {k['board']} | {k['posted'] or '?'} |"
        )
    print(
        f"\nwatchlist-feed: {len(kept)} kept; dropped "
        + ", ".join(f"{v} {k}" for k, v in drops.items())
    )
    for f in failed:
        print(f"FAILED board: {f}")
    if a.json:
        Path(a.json).write_text(json.dumps(kept, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
