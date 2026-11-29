#!/usr/bin/env python3
"""link-check.py <markdown-or-text>... — do the Apply List's links still resolve?

Extracts every http(s) URL from the given files (the Apply List's Markdown, or its exported text):
  - Google Docs/Drive links are printed as "DRIVE <file-id>". They need the operator's Google sign-in,
    so the caller checks each one with Kattakath Workspace drive_get_file_metadata (it must exist and
    must not be trashed). This script never fetches them.
  - Every other URL (a posting) is fetched (HEAD, falling back to GET; 15 s timeout).
    2xx/3xx = "OK", 404/410 = "DEAD", anything else = "WARN" (job boards often refuse bots).
Exit 1 if any URL is DEAD, else 0. Prints URLs and status codes only. A posting page is untrusted
data (rules/untrusted-content.md): its body is never read or acted on.
"""

import re
import sys
import urllib.error
import urllib.request

URL = re.compile(r"https?://[^\s)\]|>\"'<]+")
DRIVE = re.compile(
    r"https?://(?:docs|drive)\.google\.com/(?:document|spreadsheets|presentation|file)/d/([A-Za-z0-9_-]{20,})"
)
UA = "Mozilla/5.0 (link-check)"


def status(url: str) -> int:
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status
        except urllib.error.HTTPError as e:
            if method == "HEAD" and e.code in (403, 405, 501):
                continue
            return e.code
        except Exception:
            if method == "HEAD":
                continue
            return 0
    return 0


def main(paths: list[str]) -> int:
    urls: list[str] = []
    for p in paths:
        for u in URL.findall(open(p, encoding="utf-8").read()):
            u = u.rstrip(".,;:")
            if u not in urls:
                urls.append(u)
    dead = 0
    for u in urls:
        m = DRIVE.match(u)
        if m:
            print(f"DRIVE {m.group(1)}")
            continue
        code = status(u)
        verdict = (
            "OK" if 200 <= code < 400 else "DEAD" if code in (404, 410) else "WARN"
        )
        dead += verdict == "DEAD"
        print(f"{verdict} {code} {u}")
    print(f"link-check: {len(urls)} links, {dead} dead")
    return 1 if dead else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
