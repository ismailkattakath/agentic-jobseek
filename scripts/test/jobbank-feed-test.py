#!/usr/bin/env python3
"""Tests for scripts/jobbank-feed.py on fabricated Job Bank search pages (no network, made-up
employers, NOC codes and postal code). Mutants that must fail: the verified marker check, the
location echo check and the facet cross-check.

NOC 11111 (location echoed, facet 2):
  verified pass  Acme Corp software architect (verified) · Globex cloud architect (verified)
  all pass       a third-party copy (not verified, in window) · Acme again (dedup by id)
                 · an old posting (out of window, and it stops the paging)
  existing folder  globex/cloud-architect → dropped as "already a folder"
NOC 22222: the page echoes "various locations" → FAILED, the feed continues.
NOC 33333: facet says 3, verified pass finds 1 → FAILED.
NOC 44444: a verified-pass row WITHOUT the Job Bank marker → FAILED (markup change).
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
    else os.path.join(ROOT, "scripts", "jobbank-feed.py")
)
LOC = "A1A 1A1"


def page(title_loc, articles, facet=None):
    f = (
        f"<span>Verified jobs</span> <span>{facet}</span> <span>jobs found</span>"
        if facet is not None
        else ""
    )
    return (
        f"<html><head><title>Software engineers {title_loc} - Search - Job Bank</title>"
        f"</head><body>{f}{''.join(articles)}</body></html>"
    )


def art(i, title, company, date, verified):
    mark = (
        '<span class="postedonJB">Posted on Job Bank</span>'
        '<span class="job-source job-source-icon-16"></span>'
        if verified
        else '<span class="job-source job-source-icon-9"></span>'
    )
    return (
        f'<article id="article-{i}"><a href="/jobsearch/jobposting/{i}">'
        f'<h3 class="title"><span class="flag"><span class="telework">Hybrid</span>{mark}</span>'
        f'<span class="noctitle"> {title} </span></h3><ul>'
        f'<li class="date">{date}</li><li class="business">{company}</li>'
        f'<li class="location"><span class="wb-inv">Location</span> Springfield (ON)</li>'
        f'<li class="salary">Salary $100.00 hourly</li></ul></a></article>'
    )


OK = f"{LOC.replace(' ', '')} within 50 km"
t = tempfile.mkdtemp()
fx = os.path.join(t, "fx")
os.makedirs(fx)
os.makedirs(os.path.join(t, "applications", "globex", "cloud-architect"))
files = {
    "11111-verified-1": page(
        OK,
        [
            art(1, "software architect", "Acme Corp", "November 30, 2030", True),
            art(2, "cloud architect", "Globex", "November 01, 2030", True),
        ],
        facet=2,
    ),
    "11111-all-1": page(
        OK,
        [
            art(3, "software architect", "Initech", "December 01, 2030", False),
            art(1, "software architect", "Acme Corp", "November 30, 2030", True),
            art(4, "software architect", "Old Co", "October 01, 2030", False),
        ],
        facet=2,
    ),
    "11111-all-2": page(
        OK, [art(5, "never read", "Paged Too Far", "December 01, 2030", False)]
    ),
    "22222-verified-1": page(
        "in various locations",
        [art(6, "x", "Wide", "December 01, 2030", True)],
        facet=1,
    ),
    "33333-verified-1": page(
        OK, [art(7, "x", "Short", "December 01, 2030", True)], facet=3
    ),
    "44444-verified-1": page(
        OK, [art(8, "x", "Unmarked", "December 01, 2030", False)], facet=1
    ),
}
for k, v in files.items():
    open(os.path.join(fx, k + ".html"), "w").write(v)

out_json = os.path.join(t, "out.json")
cmd = [sys.executable, "-I", SCRIPT, "--location", LOC, "--today", "2030-12-02"]
cmd += ["--applications", os.path.join(t, "applications"), "--fixtures", fx]
cmd += ["--json", out_json]
for n in ("11111", "22222", "33333", "44444"):
    cmd += ["--noc", n]
p = subprocess.run(cmd, capture_output=True, text=True)
out = p.stdout
rows = json.load(open(out_json)) if os.path.exists(out_json) else []
by = {r["company"]: r for r in rows}

checks = {
    "exit 0": p.returncode == 0,
    "verified Acme kept, flagged": by.get("Acme Corp", {}).get("verified") is True,
    "Acme once (dedup by id)": sum(r["company"] == "Acme Corp" for r in rows) == 1,
    "third-party Initech kept, not verified": by.get("Initech", {}).get("verified")
    is False,
    "board column": "| jobbank:verified |" in out and "| jobbank |" in out,
    "existing folder dropped": "Globex" not in by and "1 already a folder" in out,
    "out-of-window dropped": "Old Co" not in by,
    "paging stops at window": "Paged Too Far" not in by,
    "location not echoed → FAILED": "NOC 22222" in out and "not resolved" in out,
    "facet mismatch → FAILED": "NOC 33333" in out and "facet says 3" in out,
    "unmarked verified row → FAILED": "NOC 44444" in out
    and "without the Job Bank marker" in out,
    "no FAILED rows leak": not any(
        r["company"] in ("Wide", "Short", "Unmarked") for r in rows
    ),
    "verified sorted first": rows and rows[0]["verified"] is True,
}


# Stop-on-challenge: a captcha page on the first NOC stops the WHOLE sweep (exit 3, the next
# NOC is never read); a 429 does the same. 11111 reuses the good fixtures above.
def blocked_run(first: str) -> subprocess.CompletedProcess:
    c = [sys.executable, "-I", SCRIPT, "--location", LOC, "--today", "2030-12-02"]
    c += ["--applications", os.path.join(t, "applications"), "--fixtures", fx]
    return subprocess.run(
        c + ["--noc", first, "--noc", "11111"], capture_output=True, text=True
    )


open(os.path.join(fx, "55555-verified-1.html"), "w").write(
    page(OK, [], facet=None).replace("<body>", "<body>Please complete the CAPTCHA")
)
open(os.path.join(fx, "66666-verified-1.html"), "w").write(page(OK, [], facet=0))
open(os.path.join(fx, "66666-verified-1.status"), "w").write("429")
cap, rate = blocked_run("55555"), blocked_run("66666")
checks["captcha page → exit 3"] = cap.returncode == 3 and "BLOCKED board" in cap.stdout
checks["captcha stops the sweep"] = "Acme Corp" not in cap.stdout
checks["HTTP 429 → exit 3, sweep stops"] = (
    rate.returncode == 3
    and "HTTP 429" in rate.stdout
    and "Acme Corp" not in rate.stdout
)

# Jitter: Scrapy's 0.5-1.5x convention around a base of 2x Crawl-delay → [5, 15] s, never < 5.
import importlib.util

spec = importlib.util.spec_from_file_location("jbf", SCRIPT)
assert spec and spec.loader
jbf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(jbf)
gaps = [jbf.gap() for _ in range(2000)]
checks["gap never below Crawl-delay"] = (
    min(gaps) >= jbf.DELAY and jbf.gap(lambda: 0.0) == 5
)
checks["gap jittered up to 15 s"] = max(gaps) > 12 and jbf.gap(lambda: 1.0) == 15
# Backoff: 30 s then 90 s, jittered 0.5-1.5x, never below the Crawl-delay.
checks["backoff 30 s then 90 s, jittered"] = (
    jbf.backoff(1, lambda: 0.5) == 30
    and jbf.backoff(2, lambda: 0.5) == 90
    and jbf.backoff(1, lambda: 0.0) == 15
    and jbf.backoff(2, lambda: 1.0) == 135
)

# Retry on the network path: a 5xx and a timeout are retried up to ATTEMPTS, a 403 never.
import urllib.error


class Resp:
    status = 200

    def read(self):
        return b"<html>ok</html>"

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None


def fetch_with(script):
    calls = []

    def fake_urlopen(req, timeout=None):
        calls.append(1)
        r = script[len(calls) - 1]
        if isinstance(r, BaseException):
            raise r
        return Resp()

    real = (jbf.urllib.request.urlopen, jbf.time.sleep)
    jbf.urllib.request.urlopen, jbf.time.sleep = fake_urlopen, lambda _: None
    try:
        f = jbf.Fetcher(None)
        try:
            body = f.get("11111", "all", 1, LOC, 50)
        except Exception as e:  # noqa: BLE001
            body = e
    finally:
        jbf.urllib.request.urlopen, jbf.time.sleep = real
    return len(calls), body


def http(code):
    return urllib.error.HTTPError("u", code, "x", {}, None)


n, b = fetch_with([http(500), http(503), Resp()])
checks["5xx retried, 3rd try succeeds"] = n == 3 and b == "<html>ok</html>"
n, b = fetch_with([http(500), TimeoutError(), http(500)])
checks["gives up after ATTEMPTS and raises"] = n == jbf.ATTEMPTS == 3 and isinstance(
    b, urllib.error.HTTPError
)
n, b = fetch_with([http(403)])
checks["403 is a block, never retried"] = n == 1 and isinstance(b, jbf.Challenge)
n, b = fetch_with([http(404)])
checks["4xx not retried"] = n == 1 and isinstance(b, urllib.error.HTTPError)

checks["honest generic User-Agent"] = (
    "Mozilla" not in jbf.USER_AGENT and "@" not in jbf.USER_AGENT
)

for k, v in checks.items():
    print(("PASS " if v else "FAIL ") + k)
if not all(checks.values()):
    print(out, p.stderr)
print(f"jobbank-feed-test: {sum(checks.values())}/{len(checks)} passed")
sys.exit(0 if all(checks.values()) else 1)
