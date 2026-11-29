#!/usr/bin/env bash
# weekly-strategy.sh — the weekly job-strategy run (docs/adr/0009-weekly-strategy-run.md).
# Run by a launchd agent (nix-config) every Monday 07:00 local, or by hand for a dry run:
#
#   scripts/weekly-strategy.sh [--full] [--dry-run]
#
#   default    LITE run: pipeline auditor + sourcer + strategist draft (ADR-0009 § 3.1).
#              The first Monday of a month is a FULL run (the whole ADR-0008 team), unless --lite.
#   --full     force the full team.
#   --dry-run  preflight only: check every dependency, publish nothing, ping nothing.
#
# Contract (nix-config relies on it):
#   It sources <repo>/.envrc.local ITSELF; the launchd agent passes no environment.
#   Exit 0 published · 1 preflight failed · 2 run or gate failed · 3 publish refused.
#   Heartbeat: the Keychain item NAMED in $JOBSEEK_WEEKLY_HEARTBEAT_SECRET (default
#   jobseek-weekly-heartbeat-url) holds the URL; it is read under `secret exec` and never printed.
#   Success pings <url>; any failure pings <url>/fail and shows a macOS notification.
#   Run log: $JOBSEEK_DRIVE_DIR/runs/weekly-<date>.log (a machine log, not a human document).
#
# The operator's rule (verbatim, absolute, .claude/rules/google-workspace-first.md): "ABSOLUTELY
# THERE SHOULD NEVER BE AN OVERRIDE TO MY KATTAKAKATH GOOGLE WORKSPACE FIRST RULE UNDER NO
# CIRCUMSTANCES, AMONG WHICH NATIVE GOOGLE DOCS USAGE AND NEVER DOCX ROUTE IS THE CORE."
# Nothing here submits an application or sends mail: the run ends in a Gmail DRAFT.
set -uo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo" || exit 1
mode=auto
dry=0
for a in "$@"; do
  case "$a" in
  --full) mode=full ;;
  --lite) mode=lite ;;
  --dry-run) dry=1 ;;
  *)
    echo "usage: scripts/weekly-strategy.sh [--full|--lite] [--dry-run]" >&2
    exit 1
    ;;
  esac
done

# --- the one place the environment comes from (no env in nix-config) ---
if [ -f "$repo/.envrc.local" ]; then
  # shellcheck disable=SC1091
  . "$repo/.envrc.local"
fi
# Hooks read process.env, not the shell: export what the claude child and its guard need, even if
# .envrc.local set it without `export` (C10 carve-out, kattakath-workspace >= 3.7.0).
export JOBSEEK_DRIVE_DIR JOBSEEK_MASTER_URL JOBSEEK_DB_SECRET KATTAKATH_WS_TRUSTED_PARENTS 2>/dev/null || true
date="$(date +%F)"
dom="$(date +%d)"
[ "$mode" = auto ] && { [ "${dom#0}" -le 7 ] && mode=full || mode=lite; }
log_dir="${JOBSEEK_DRIVE_DIR:-/nonexistent}/runs"
log="$log_dir/weekly-$date.log"

fail() { # fail <exit-code> <stage> <message>
  local code="$1" stage="$2" msg="$3"
  echo "FAIL [$stage] $msg" >&2
  [ -d "$log_dir" ] && echo "$(date -u +%FT%TZ) FAIL [$stage] $msg" >>"$log"
  if [ "$dry" -eq 0 ]; then
    osascript -e "display notification \"$stage: $msg\" with title \"Job search weekly run FAILED\"" 2>/dev/null || true
    ping_heartbeat /fail
  fi
  exit "$code"
}
ping_heartbeat() { # the URL lives in the Keychain; `secret exec` keeps it out of argv and logs
  local item="${JOBSEEK_WEEKLY_HEARTBEAT_SECRET:-jobseek-weekly-heartbeat-url}"
  command -v secret >/dev/null 2>&1 || return 0
  # shellcheck disable=SC2016  # $HB is expanded by the inner shell, inside `secret exec`.
  secret exec HB="$item" -- sh -c 'curl -fsS -m 10 -o /dev/null "$HB$0"' "${1:-}" 2>/dev/null || true
}

# --- 1. preflight: every hard dependency, before any agent starts ---
[ -n "${JOBSEEK_DRIVE_DIR:-}" ] && [ -d "$JOBSEEK_DRIVE_DIR/applications" ] ||
  fail 1 preflight "JOBSEEK_DRIVE_DIR unset or Drive not mounted"
mkdir -p "$log_dir"
echo "$(date -u +%FT%TZ) start mode=$mode dry=$dry" >>"$log"
command -v claude >/dev/null 2>&1 || fail 1 preflight "claude CLI not on PATH"
command -v nix >/dev/null 2>&1 || fail 1 preflight "nix not on PATH"
curl -fsS -m 5 -o /dev/null http://127.0.0.1:11434/api/tags || fail 1 preflight "Ollama not answering on :11434"
scripts/evidence.sh "warm-up: weekly strategy run" --k 1 >/dev/null 2>>"$log" ||
  fail 1 preflight "evidence.sh failed (Neon or the Keychain secret)"
[ -n "${KATTAKATH_WS_TRUSTED_PARENTS:-}" ] ||
  fail 1 preflight "KATTAKATH_WS_TRUSTED_PARENTS unset: the headless Doc publish would be refused (ADR-0009 § 3.2)"
if [ "$dry" -eq 1 ]; then
  echo "preflight OK (mode=$mode); --dry-run publishes nothing" | tee -a "$log"
  exit 0
fi

# --- 2–4. the run itself, in headless Claude Code; the prompt is the stored operator procedure ---
scratch="$(mktemp -d "${TMPDIR:-/tmp}/jobseek-weekly.XXXX")"
prompt="$(
  cat <<EOF
Weekly job-strategy run, $date, mode=$mode. This is the operator's stored procedure (docs/adr/0009); run it exactly.
THE RULE (verbatim, absolute): "ABSOLUTELY THERE SHOULD NEVER BE AN OVERRIDE TO MY KATTAKAKATH GOOGLE WORKSPACE FIRST RULE UNDER NO CIRCUMSTANCES, AMONG WHICH NATIVE GOOGLE DOCS USAGE AND NEVER DOCX ROUTE IS THE CORE."
0. If no mcp__claude_ai_Kattakath_Workspace__* tool is available (ToolSearch "+Kattakath_Workspace drive"), print exactly "RESULT: FAIL connector" and stop.
1. Follow .claude/skills/job-strategy/SKILL.md. Run the job-strategy Workflow with args {drive: "$JOBSEEK_DRIVE_DIR", out: "$scratch/out", scratch: "$scratch/work", repo: "$repo", date: "$date", minRoles: 10, lite: $([ "$mode" = lite ] && echo true || echo false)}.
2. Gate: python3 -I scripts/strategy-check.py "$scratch/out" --min-roles 10 $([ "$mode" = lite ] && echo --lite). On FAIL print "RESULT: FAIL gate" and stop.
3. Publish the Apply List (and, in a full run, the strategy, shortlist and red-team reports) as native Google Docs DIRECTLY in the strategy/ folder, parentId = "${KATTAKATH_WS_TRUSTED_PARENTS}" (the one trusted outbox; never create a dated subfolder: its new id is untrusted and the headless write would be refused), titled "<Report> — $date", via drive_create_file + text/markdown. Check each with scripts/doc-render-check.py on its HTML export. A refused write prints "RESULT: FAIL publish" and stops.
4. Google Tasks: for every role whose status.md has a next_action_due in the next 14 days, ensure one task exists in the "Job Search" list whose notes contain "Key: <company>/<role>#next_action_due". Create only missing ones; never delete or edit.
5. Create ONE Gmail DRAFT to the operator (never send): subject "Job search weekly — $date", body = what changed, what is due this week, the Apply List link, anything that failed.
6. Nothing is submitted to any portal and no email is sent. Print exactly "RESULT: OK" at the end.
EOF
)"
out="$(claude -p "$prompt" --permission-mode bypassPermissions 2>>"$log")"
rc=$?
printf '%s\n' "$out" >>"$log"
rm -rf "$scratch"
[ $rc -eq 0 ] || fail 2 run "claude -p exited $rc"
result="$(printf '%s\n' "$out" | grep -E '^RESULT: ' | tail -1)"
case "$result" in
"RESULT: OK") ;;
"RESULT: FAIL connector") fail 1 preflight "Kattakath connector absent in the headless session" ;;
"RESULT: FAIL publish") fail 3 publish "a Drive write was refused (C10 trusted parents?)" ;;
"RESULT: FAIL "*) fail 2 run "${result#RESULT: FAIL }" ;;
*) fail 2 run "no RESULT line: the run did not finish" ;;
esac

echo "$(date -u +%FT%TZ) OK mode=$mode" >>"$log"
ping_heartbeat ""
exit 0
