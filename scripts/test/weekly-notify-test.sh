#!/usr/bin/env bash
# Tests for scripts/lib/weekly-notify.sh with a stub osascript (no real notification).
#   success with SUMMARY -> notifies "<n> new roles · <m> due this week"
#   SUMMARY missing      -> still notifies "see Apply List"
#   dry run              -> notifies nothing
#   osascript fails      -> notify_done still returns 0 (the success path never fails the run)
set -u
here="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=scripts/lib/weekly-notify.sh
. "$here/lib/weekly-notify.sh"
t="$(mktemp -d)"
log="$t/calls"
printf '#!/bin/sh\nprintf "%%s\\n" "$*" >>"%s"\n' "$log" >"$t/osa-ok"
printf '#!/bin/sh\nexit 7\n' >"$t/osa-bad"
chmod +x "$t/osa-ok" "$t/osa-bad"
pass=0 total=0
check() { # check <name> <condition-exit-code>
  total=$((total + 1))
  if [ "$2" -eq 0 ]; then pass=$((pass + 1)) && echo "ok   $1"; else echo "FAIL $1"; fi
}

: >"$log"
OSASCRIPT="$t/osa-ok" notify_done 0 "$(printf 'x\nSUMMARY: new=5 due=2\nRESULT: OK\n')"
grep -q '5 new roles · 2 due this week' "$log" && grep -q 'Job search weekly run done' "$log"
check "success path notifies with the counts" $?

: >"$log"
OSASCRIPT="$t/osa-ok" notify_done 0 "RESULT: OK"
grep -q 'see Apply List' "$log"
check "missing SUMMARY still notifies" $?

: >"$log"
OSASCRIPT="$t/osa-ok" notify_done 1 "SUMMARY: new=5 due=2"
[ ! -s "$log" ]
check "dry run notifies nothing" $?

OSASCRIPT="$t/osa-bad" notify_done 0 "SUMMARY: new=1 due=1"
check "a failing osascript never fails the run" $?

echo "weekly-notify-test: $pass/$total passed"
[ "$pass" -eq "$total" ]
