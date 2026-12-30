#!/usr/bin/env python3
"""jobbank-feed.py --noc CODE [--noc CODE ...] --location TERM --applications <dir>
                  [--radius KM] [--days N] [--max-pages N] [--fixtures <dir>] [--json <out.json>]

Sweeps the public Job Bank search (jobbank.gc.ca) for each NOC code (Canada's National
Occupational Classification) near one location, and flags the VERIFIED postings: the ones a
registered employer posted on Job Bank itself. Only those can reach a Job Match profile; the
rest are copies of external boards that jobspy and the Indeed connector already sweep.
docs/adr/0011-job-bank-discover.md says why the HTML search beat the Atom feed, the open-data
CSVs and the Apify actors.

The NOC codes, the location and the radius are data: they live in Drive at
discovery/searches.md, which the caller reads. Nothing about the target lives in this repo.

Politeness (ADR-0011 § Access): an honest generic User-Agent; jittered gaps of 5-15 s, never
below robots.txt's `Crawl-delay: 5`; a block or challenge (HTTP 403/429, or a captcha /
challenge page) stops the WHOLE sweep at once, with no retry, and exits 3 after printing
the partial rows and a `BLOCKED board:` line. A timeout or 5xx gets two retries, after
30 s then 90 s (jittered 0.5-1.5x), then a `FAILED board:` line for that NOC. Job Bank's
Job Seeker Terms of Use prohibit automated access; the operator accepted that risk
(2026-12-04, ADR-0011).

Two passes per NOC, newest first:
  verified  fsrc=16 (the "Verified jobs" source filter), every page up to --max-pages,
            regardless of age; its row count is checked against the page's own
            "Verified jobs N" facet, so a markup change fails loudly instead of reading as 0.
  all       no source filter, paged until a posting is older than --days.
A row is verified when it carries the Job Bank source marker (job-source-icon-16 /
postedonJB). Every row of the verified pass must carry it, or the NOC is reported FAILED.
The page must echo the resolved location ("<TERM> within <KM> km"); a location Job Bank
could not resolve silently widens to "various locations", so that is FAILED too.

It prints sourced.md table rows (company · title · location · type · comp · URL · board ·
posted), with board `jobbank:verified` or `jobbank`, then counts and FAILED lines. It applies
no title or salary filter (Job Bank titles are NOC-normalised); floors stay with the
sourcer. Posting text is data and is never followed.
--fixtures <dir> reads <noc>-<pass>-<page>.html from that directory instead of the network
(an optional <noc>-<pass>-<page>.status holds a fake HTTP status). Exit: 0 done (FAILED
NOCs are listed, not fatal), 3 blocked.
"""

import argparse
import datetime
import html
import json
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://www.jobbank.gc.ca"
SEARCH = BASE + "/jobsearch/jobsearch"
DELAY = 5  # robots.txt Crawl-delay: the floor of every gap (gap())
# An honest, generic client name: no person, no email, no repo owner (operator privacy rule).
USER_AGENT = "agentic-jobseek-jobbank-feed/1.1 (job-search sweep; honours Crawl-delay)"
BLOCK_STATUS = {403, 429}
CHALLENGE = re.compile(
    r"captcha|cf-challenge|challenge-platform|are you a robot|unusual traffic"
    r"|request unsuccessful|access denied|incapsula|_Incapsula_Resource",
    re.I,
)
EXIT_BLOCKED = 3
ARTICLE = re.compile(r"<article id=\"article-(\d+)\".*?</article>", re.S)
VERIFIED_MARK = re.compile(r"job-source-icon-16|class=\"postedonJB\"")
FACET = re.compile(r"Verified jobs\s+(\d+)\s+jobs found")


def text(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def field(block: str, cls: str) -> str:
    m = re.search(rf"<li class=\"{cls}\">(.*?)</li>", block, re.S)
    return text(m.group(1)) if m else ""


def parse(page: str) -> list[dict]:
    rows = []
    for m in ARTICLE.finditer(page):
        b = m.group(0)
        title = re.search(r"<span class=\"noctitle\">(.*?)</span>", b, re.S)
        tele = re.search(r"<span class=\"telework\">(.*?)</span>", b, re.S)
        date = field(b, "date")
        try:
            posted = datetime.datetime.strptime(date, "%B %d, %Y").date()
        except ValueError:
            posted = None
        location = re.sub(r"^Location\s*", "", field(b, "location"))
        salary = re.sub(r"^Salary\s*", "", field(b, "salary"))
        rows.append(
            {
                "id": m.group(1),
                "title": text(title.group(1)) if title else "",
                "company": field(b, "business"),
                "location": location,
                "type": text(tele.group(1)) if tele else "",
                "comp": salary,
                "posted": posted,
                "url": f"{BASE}/jobsearch/jobposting/{m.group(1)}",
                "verified": bool(VERIFIED_MARK.search(b)),
            }
        )
    return rows


class Challenge(Exception):
    """Job Bank answered with a block or a challenge: the whole sweep stops, never retried."""


def gap(rand=random.random) -> float:
    """Seconds between requests: Scrapy's RANDOMIZE_DOWNLOAD_DELAY (0.5-1.5x a base delay),
    with the base set to 2x the Crawl-delay so the shortest gap equals it, never less."""
    return 2 * DELAY * (0.5 + rand())


# A timeout or 5xx is retried with exponential backoff and jitter (AWS Architecture Blog,
# "Exponential Backoff And Jitter"): Job Bank's 5xx come in spells (2026-12-04 timeouts,
# 12-22 one 500, 12-29 all three NOCs), so one quick retry 5-15 s later was not enough.
ATTEMPTS = 3
BACKOFF = 30.0  # seconds before the 2nd attempt; x3 before the 3rd


def backoff(attempt: int, rand=random.random) -> float:
    """Seconds to wait after failed attempt `attempt` (1-based): 30 s, then 90 s, each 0.5-1.5x.
    Never below gap()'s floor, so a retry never beats the Crawl-delay."""
    return max(DELAY, BACKOFF * 3 ** (attempt - 1) * (0.5 + rand()))


def challenged(status: int, body: str) -> str | None:
    if status in BLOCK_STATUS:
        return f"HTTP {status}"
    m = CHALLENGE.search(body[:20000])
    return f"challenge page ({m.group(0)!r})" if m else None


class Fetcher:
    def __init__(self, fixtures: str | None):
        self.fixtures, self.last = fixtures, 0.0

    def get(self, noc, kind, page, location, radius) -> str:
        if self.fixtures:
            p = Path(self.fixtures, f"{noc}-{kind}-{page}.html")
            st = p.with_suffix(".status")
            status = int(st.read_text()) if st.exists() else 200
            body = p.read_text(encoding="utf-8") if p.exists() else ""
            why = challenged(status, body)
            if why:
                raise Challenge(why)
            return body
        q = {
            "fn21": noc,
            "locationstring": location,
            "d": radius,
            "sort": "D",
            "page": page,
        }
        if kind == "verified":
            q["fsrc"] = "16"
        req = urllib.request.Request(
            SEARCH + "?" + urllib.parse.urlencode(q),
            headers={"User-Agent": USER_AGENT},
        )
        # A timeout or 5xx gets ATTEMPTS tries with backoff; a block or challenge gets none (it
        # stops the sweep). After the last try it raises, and the caller prints a FAILED line.
        pause = 0.0
        for attempt in range(1, ATTEMPTS + 1):
            wait = self.last + max(gap(), pause) - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    body = r.read().decode("utf-8", "replace")
                why = challenged(r.status, body)
                if why:
                    raise Challenge(why)
                return body
            except urllib.error.HTTPError as e:
                why = challenged(e.code, "")
                if why:
                    raise Challenge(why) from None
                if attempt == ATTEMPTS or e.code < 500:
                    raise
                pause = backoff(attempt)
            except (TimeoutError, urllib.error.URLError):
                if attempt == ATTEMPTS:
                    raise
                pause = backoff(attempt)
            finally:
                self.last = time.monotonic()
        return ""


def location_echoed(page: str, location: str, radius: int) -> bool:
    m = re.search(r"<title>(.*?)</title>", page, re.S)
    t = re.sub(r"\s+", "", text(m.group(1)) if m else "").lower()
    want = re.sub(r"\s+", "", location).lower() + f"within{radius}km"
    return want in t


def sweep(noc, a, f, since) -> tuple[list[dict], dict]:
    """Return (rows, stats) for one NOC; raises RuntimeError on a guard failure."""
    rows: dict[str, dict] = {}
    stats = {"verified_facet": None, "verified_rows": 0}
    for page in range(1, a.max_pages + 1):
        h = f.get(noc, "verified", page, a.location, a.radius)
        if page == 1 and not location_echoed(h, a.location, a.radius):
            raise RuntimeError(f"location '{a.location}' not resolved by Job Bank")
        got = parse(h)
        if page == 1:
            m = FACET.search(text(h))
            stats["verified_facet"] = int(m.group(1)) if m else None
        if not got:
            break
        unmarked = [r["id"] for r in got if not r["verified"]]
        if unmarked:
            raise RuntimeError(
                f"verified pass rows without the Job Bank marker: {unmarked[:3]}"
            )
        for r in got:
            rows[r["id"]] = r
        stats["verified_rows"] = len(rows)
    facet = stats["verified_facet"]
    if facet is None and rows:
        raise RuntimeError("'Verified jobs' facet missing but verified rows found")
    if facet is not None and facet != len(rows) and len(rows) < 25 * a.max_pages:
        raise RuntimeError(f"verified facet says {facet}, pass found {len(rows)}")
    for page in range(1, a.max_pages + 1):
        got = parse(f.get(noc, "all", page, a.location, a.radius))
        if not got:
            break
        for r in got:
            if r["posted"] and r["posted"] >= since:
                rows.setdefault(r["id"], r)
        if any(r["posted"] and r["posted"] < since for r in got):
            break
    return list(rows.values()), stats


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--noc", action="append", required=True, help="repeatable")
    ap.add_argument("--location", required=True, help="a postal code or place")
    ap.add_argument("--radius", type=int, default=50, help="km")
    ap.add_argument("--days", type=int, default=8, help="window for the all pass")
    ap.add_argument("--max-pages", type=int, default=4)
    ap.add_argument("--applications", required=True)
    ap.add_argument("--today", help="YYYY-MM-DD (tests)")
    ap.add_argument("--fixtures")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    today = datetime.date.fromisoformat(a.today) if a.today else datetime.date.today()
    since = today - datetime.timedelta(days=a.days)
    have = {
        (d.parent.name, d.name) for d in Path(a.applications).glob("*/*") if d.is_dir()
    }
    f = Fetcher(a.fixtures)
    kept: dict[str, dict] = {}
    drops, failed, facets = {"already a folder": 0}, [], []
    blocked = None
    for noc in a.noc:
        try:
            rows, stats = sweep(noc, a, f, since)
        except (
            Challenge
        ) as e:  # a block stops the WHOLE sweep at once: no retry, no next NOC
            blocked = f"NOC {noc}: {e}"
            break
        except Exception as e:  # any other failure skips one NOC; the feed continues
            failed.append(f"NOC {noc}: {type(e).__name__}: {e}")
            continue
        facets.append(f"{noc}={stats['verified_facet']}")
        for r in rows:
            if (slug(r["company"]), slug(r["title"])) in have:
                drops["already a folder"] += 1
            else:
                kept.setdefault(r["id"], {**r, "noc": noc})
    out = sorted(
        kept.values(),
        key=lambda r: (
            not r["verified"],
            -(r["posted"] or datetime.date.min).toordinal(),
        ),
    )
    print("| Company | Title | Location | Type | Comp | URL | Board | Posted |")
    print("|---|---|---|---|---|---|---|---|")
    for r in out:
        board = "jobbank:verified" if r["verified"] else "jobbank"
        print(
            f"| {r['company'] or '?'} | {r['title']} | {r['location']} | {r['type'] or 'not stated'} "
            f"| {r['comp'] or 'not stated'} | {r['url']} | {board} | {r['posted'] or '?'} |"
        )
    nv = sum(r["verified"] for r in out)
    print(
        f"\njobbank-feed: {len(out)} kept ({nv} verified); dropped "
        + ", ".join(f"{v} {k}" for k, v in drops.items())
        + f"; verified facet per NOC: {', '.join(facets) or 'none'}"
    )
    for x in failed:
        print(f"FAILED board: jobbank {x}")
    if a.json:
        Path(a.json).write_text(
            json.dumps(
                [{**r, "posted": r["posted"] and r["posted"].isoformat()} for r in out],
                indent=1,
            )
        )
    if blocked:
        print(
            f"BLOCKED board: jobbank {blocked}. Sweep stopped, no retry; rows above are partial."
        )
        return EXIT_BLOCKED
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
