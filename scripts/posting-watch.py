#!/usr/bin/env python3
"""posting-watch.py [--dry-run] [--today YYYY-MM-DD] — daily check of apply pages that were down.

A role folder opts in with a `watch.json` beside its status.md (data, in Drive, never here):

  {"url": "<the apply page>", "until": "YYYY-MM-DD", "expect": "<regex the live page contains>",
   "note": "<optional: a line added to the Task's notes when the page is open>"}

For each watch still before its `until` date and not yet notified, it probes the page once:

  down     no DNS answer, no connection, a timeout or a 5xx          -> nothing, exit 0
  blocked  403/429, or a bot/challenge page                          -> nothing, exit 0 (never bypassed)
  open     HTTP 200 and the body matches `expect`                    -> notify
  changed  HTTP 200 without `expect`, 404/410, or a redirect to a
           different path (posting gone or moved)                     -> notify

"Notify" means once, then never again for that watch: a macOS notification, a Google Task in
"Job Search" through the headless Workspace route weekly-strategy.sh uses (ADR-0009 § 3.5),
deduped by its `Key: <company>/<role>#portal` line, and `watch.state.json` written beside the
watch. After `until` a watch is expired and skipped. Claude runs only on a state change.

It sources <repo>/.envrc.local itself, as career-sites-pull.py does: launchd passes no environment.
Exit codes (the contract nix-config's unit relies on, docs/adr/0014):
  0  ran: every watch probed, skipped or notified ("still down" is a normal run)
  1  preflight: JOBSEEK_DRIVE_DIR unset or unreadable, or a watch.json does not parse
  2  usage
  3  a notification failed (the state is NOT written, so the next run retries)
Override the Task step with JOBSEEK_WATCH_NOTIFY=<command> (tests): it gets the prompt on stdin.
"""

import argparse
import json
import os
import re
import shlex
import socket
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TIMEOUT = 20
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"
CHALLENGE = re.compile(
    r"captcha|cf-chl|challenge-platform|access denied|are you a robot|verify you are human|px-captcha",
    re.I,
)


def source_envrc(path):
    """KEY=VALUE from a shell file the way weekly-strategy.sh does (`. file`), values unseen."""
    if not path.is_file():
        return
    out = subprocess.run(
        ["bash", "-c", 'set -a; . "$1" >/dev/null 2>&1; env -0', "_", str(path)],
        capture_output=True,
        check=False,
    )
    for item in out.stdout.split(b"\0"):
        key, sep, value = item.decode("utf-8", "replace").partition("=")
        if sep and key.startswith("JOBSEEK_") and key not in os.environ:
            os.environ[key] = value


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def probe(url, expect):
    """(state, detail) for one apply page. One request, no retries, no redirects followed."""
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    try:
        with opener.open(req, timeout=TIMEOUT) as r:
            body = r.read(2_000_000).decode("utf-8", "replace")
            code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
        if code in (301, 302, 303, 307, 308):
            loc = urllib.parse.urljoin(url, e.headers.get("Location", ""))
            same = urllib.parse.urlsplit(loc).path.rstrip("/") == urllib.parse.urlsplit(
                url
            ).path.rstrip("/")
            return (
                ("down", f"redirect {code} to the same path")
                if same
                else ("changed", f"redirect {code} -> {loc}")
            )
        if code in (404, 410):
            return "changed", f"HTTP {code}: posting gone"
        if code in (403, 429):
            return "blocked", f"HTTP {code}"
        return "down", f"HTTP {code}"
    except (
        urllib.error.URLError,
        socket.timeout,
        TimeoutError,
        ConnectionError,
        OSError,
    ) as e:
        reason = getattr(e, "reason", e)
        return "down", f"{type(reason).__name__}: {reason}"
    if code != 200:
        return "down", f"HTTP {code}"
    if CHALLENGE.search(body[:20000]) and not re.search(expect, body):
        return "blocked", "a bot or challenge page (not bypassed)"
    if re.search(expect, body):
        return "open", "HTTP 200 and the posting marker is present"
    return "changed", "HTTP 200 but the posting marker is missing (gone or moved)"


def task_prompt(key, company, role, url, state, detail, note=""):
    # The watch's optional note joins the notes only when the page is open: it says what to do on
    # the live posting, which a gone or moved page cannot serve.
    extra = f"{note}\n" if note and state == "open" else ""
    what = "is open again" if state == "open" else "changed (gone or moved)"
    return (
        "Create exactly one Google Task through the kws-headless Tasks tools, then stop. "
        "List: 'Job Search' (tasks_list_task_lists to find it). First list its open tasks "
        f"(show_completed=false); if any task's notes contain the line 'Key: {key}#portal', "
        "create nothing and reply 'TASK: exists'. Otherwise create it with "
        f"title 'Apply now: {company} — {role} (portal {what})', due today, and notes:\n"
        f"Key: {key}#portal\nApply page: {url}\nProbe: {state} — {detail}\n{extra}"
        "Then reply with one line 'TASK: <task id>'. Send no email or message; touch nothing else."
    )


def notify(key, company, role, url, state, detail, note=""):
    """(ok, detail). macOS notification (best effort), then the Task (must succeed)."""
    title = f"{company} apply page {'open' if state == 'open' else 'changed'}"
    try:  # best effort: no osascript (Linux, the Nix sandbox) is not a failure
        subprocess.run(
            [
                "osascript",
                "-e",
                f"display notification {json.dumps(detail)} with title {json.dumps(title)}",
            ],
            capture_output=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass
    prompt = task_prompt(key, company, role, url, state, detail, note)
    override = os.environ.get("JOBSEEK_WATCH_NOTIFY")
    if override:
        r = subprocess.run(
            shlex.split(override), input=prompt, capture_output=True, text=True
        )
    else:
        r = subprocess.run(
            ["claude", "-p", prompt, "--permission-mode", "bypassPermissions"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            cwd=REPO,
        )
    line = next((l for l in r.stdout.splitlines()[::-1] if l.startswith("TASK: ")), "")
    if r.returncode != 0 or not line:
        return (
            False,
            f"task step failed (exit {r.returncode}): {(r.stderr or r.stdout).strip()[-300:]}",
        )
    return True, line


def front(status_md, field):
    m = re.search(rf'^{field}:\s*"?([^"\n]*?)"?\s*$', status_md, re.M)
    return m.group(1).strip() if m else ""


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="probe and print; no notification, no state",
    )
    ap.add_argument("--today", help="YYYY-MM-DD (tests)")
    args = ap.parse_args()

    source_envrc(REPO / ".envrc.local")
    drive = os.environ.get("JOBSEEK_DRIVE_DIR")
    apps = Path(drive or "") / "applications"
    if not drive or not apps.is_dir():
        print(
            "FAIL [preflight] JOBSEEK_DRIVE_DIR is unset or has no applications/",
            file=sys.stderr,
        )
        return 1
    today = date.fromisoformat(args.today) if args.today else date.today()

    rc = 0
    watches = sorted(apps.glob("*/*/watch.json"))
    if not watches:
        print("posting-watch: no watches")
    for wf in watches:
        folder = wf.parent
        key = f"{folder.parent.name}/{folder.name}"
        try:
            w = json.loads(wf.read_text(encoding="utf-8"))
            url, until, expect = w["url"], date.fromisoformat(w["until"]), w["expect"]
            re.compile(expect)
        except (ValueError, KeyError, re.error) as e:
            print(f"FAIL [preflight] {key}/watch.json: {e}", file=sys.stderr)
            return 1
        sf = folder / "watch.state.json"
        if sf.is_file():
            print(
                f"{key}: notified already ({json.loads(sf.read_text()).get('notified', '?')})"
            )
            continue
        if today > until:
            print(f"{key}: expired ({until})")
            continue
        state, detail = probe(url, expect)
        print(f"{key}: {state} — {detail}")
        if state not in ("open", "changed") or args.dry_run:
            continue
        status = (
            (folder / "status.md").read_text(encoding="utf-8")
            if (folder / "status.md").is_file()
            else ""
        )
        company, role = (
            front(status, "company") or folder.parent.name,
            front(status, "role") or folder.name,
        )
        ok, note = notify(
            key,
            company,
            role,
            url,
            state,
            detail,
            " ".join(str(w.get("note", "")).split()),
        )
        print(f"{key}: notify {'ok' if ok else 'FAILED'} — {note}")
        if not ok:
            rc = 3
            continue
        sf.write_text(
            json.dumps(
                {
                    "notified": today.isoformat(),
                    "state": state,
                    "detail": detail,
                    "task": note,
                },
                indent=1,
            )
            + "\n",
            encoding="utf-8",
        )
    return rc


if __name__ == "__main__":
    sys.exit(main())
