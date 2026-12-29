#!/usr/bin/env python3
"""grant-age.py <login-file> <ok|fail> [--now ISO] — one GRANT line for the weekly run log.

ADR-0009 § 6 leaves one assumption open: is the kws-headless portal grant (336 h) absolute, or
does each use slide it? This settles it from evidence the weekly run already has. The login time
is recorded by scripts/kws-login.sh, never read from the Keychain. The connector's outcome is this
run's: `fail` when step 0 printed "RESULT: FAIL connector", else `ok`.

  connector ok   at > 336 h  -> SLIDING   (the grant outlived 336 h)
  connector fail at < 336 h  -> SHORTER   (the grant ended before 336 h)
  connector fail at >= 336 h -> ABSOLUTE  (consistent with a fixed 336 h grant)
  connector ok   at <= 336 h -> OPEN      (no verdict yet)

Always exits 0: it reports, it never fails the run.
"""

import sys
from datetime import datetime, timezone

GRANT_H = 336


def parse(ts):
    return datetime.strptime(ts.strip(), "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=timezone.utc
    )


def line(login_file, outcome, now):
    try:
        login = parse(open(login_file, encoding="utf-8").read())
    except (OSError, ValueError):
        return "GRANT: age unknown (no login record; sign in with scripts/kws-login.sh)"
    age = (now - login).total_seconds() / 3600
    if outcome == "ok" and age > GRANT_H:
        verdict = "SLIDING: the grant outlived 336 h"
    elif outcome == "fail" and age < GRANT_H:
        verdict = "SHORTER: the grant ended before 336 h"
    elif outcome == "fail":
        verdict = "ABSOLUTE: consistent with a fixed 336 h grant"
    else:
        verdict = "OPEN: no verdict yet"
    stamp = login.strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"GRANT: login {stamp} age {age:.0f} h connector {outcome} -> {verdict}"


def main(argv):
    if len(argv) < 3 or argv[2] not in ("ok", "fail"):
        print("usage: grant-age.py <login-file> <ok|fail> [--now ISO]", file=sys.stderr)
        return 0
    now = datetime.now(timezone.utc)
    if "--now" in argv:
        now = parse(argv[argv.index("--now") + 1])
    print(line(argv[1], argv[2], now))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
