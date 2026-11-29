# shellcheck shell=bash
# Sourced by scripts/weekly-strategy.sh. The success ping (operator's choice, 2026-11-29): a run
# that SUCCEEDS notifies too, so the summary does not sit unseen in Gmail Drafts.
#
#   notify_done <dry 0|1> <run output>
#
# Reads the run's "SUMMARY: new=<n> due=<m>" line. Text "<n> new roles · <m> due this week", or
# "see Apply List" when the line is missing. A dry run notifies nothing. It NEVER fails: every
# error is swallowed and it returns 0. $OSASCRIPT overrides the binary (tests).
notify_done() {
  local dry="${1:-0}" out="${2:-}" s n m text
  [ "$dry" -eq 1 ] && return 0
  s="$(printf '%s\n' "$out" | grep -E '^SUMMARY: new=[0-9]+ due=[0-9]+' | tail -1)" || true
  if [ -n "$s" ]; then
    n="$(printf '%s' "$s" | sed -E 's/.*new=([0-9]+).*/\1/')"
    m="$(printf '%s' "$s" | sed -E 's/.*due=([0-9]+).*/\1/')"
    text="$n new roles · $m due this week"
  else
    text="see Apply List"
  fi
  "${OSASCRIPT:-osascript}" -e "display notification \"$text\" with title \"Job search weekly run done\"" >/dev/null 2>&1 || true
  return 0
}
