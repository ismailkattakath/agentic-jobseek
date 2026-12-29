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
#   Heartbeat: NOT here. nix-config's wrapper runs this script under runitor with the fleet's one
#   ping key (healthchecks.io check jobseek-weekly): start, success on exit 0, /fail on non-zero.
#   A second pinger here would need a second copy of that key. Any failure shows a notification.
#   runitor posts this script's output as the ping body, so each failure's one "FAIL [stage]"
#   stderr line IS the /fail reason (e.g. "FAIL [auth] claude.ai refused the subscription token").
#   Run log: $JOBSEEK_DRIVE_DIR/runs/weekly-<date>.log (a machine log, not a human document).
#
# The operator's rule (verbatim, absolute, .claude/rules/google-workspace-first.md): "ABSOLUTELY
# THERE SHOULD NEVER BE AN OVERRIDE TO MY KATTAKAKATH GOOGLE WORKSPACE FIRST RULE UNDER NO
# CIRCUMSTANCES, AMONG WHICH NATIVE GOOGLE DOCS USAGE AND NEVER DOCX ROUTE IS THE CORE."
# Nothing here submits an application or sends mail: the run ends in a Gmail DRAFT.
set -uo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=scripts/lib/weekly-notify.sh
. "$repo/scripts/lib/weekly-notify.sh"
# shellcheck source=scripts/lib/claude-refusal.sh
. "$repo/scripts/lib/claude-refusal.sh"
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
envsrc="$repo/.envrc.local"
if [ -f "$envsrc" ]; then
  # shellcheck disable=SC1090
  . "$envsrc"
  # Name the exact file and its mtime, never a value: two observers once checked different copies
  # (a worktree's vs the main checkout's) and four round-trips went by before anyone compared them.
  envinfo="$envsrc (mtime $(python3 -I -c 'import os,sys,time;print(time.strftime("%Y-%m-%dT%H:%M",time.localtime(os.stat(sys.argv[1]).st_mtime)))' "$envsrc" 2>/dev/null || echo '?'))"
else
  envinfo="$envsrc (MISSING)"
fi
echo "env: sourced $envinfo"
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
  fi
  exit "$code"
}

# The headless Workspace route (ADR-0009 § 3.5): .mcp.json's kws-headless server, signed in once
# with Claude Code's own OAuth. Its grant is the portal's 336 h session: when it lapses, step 0
# prints "RESULT: FAIL connector" and this ONE fixed line is the /fail reason. No double quotes:
# fail() puts it inside an osascript string. The backticks are literal text, not a substitution.
# shellcheck disable=SC2016
KWS_HEADLESS_FIX='Kattakath Workspace portal (kws-headless) absent or its grant expired: run scripts/kws-login.sh in the agentic-jobseek dir (claude mcp login kws-headless, then it records the time; the portal grant lasts 336 h)'

# --- 1. preflight: every hard dependency, before any agent starts ---
[ -n "${JOBSEEK_DRIVE_DIR:-}" ] && [ -d "$JOBSEEK_DRIVE_DIR/applications" ] ||
  fail 1 preflight "JOBSEEK_DRIVE_DIR unset or Drive not mounted (env: $envinfo)"
mkdir -p "$log_dir"
echo "$(date -u +%FT%TZ) start mode=$mode dry=$dry" >>"$log"
command -v claude >/dev/null 2>&1 || fail 1 preflight "claude CLI not on PATH"
command -v nix >/dev/null 2>&1 || fail 1 preflight "nix not on PATH"
# house-style's drive_create_file gate runs doc_md.py --check, which needs markdownlint-cli2 and
# fails closed without it. launchd's PATH lacks the per-user Nix profile, so name the binary
# explicitly: the gate (and doc_md.py --prepare) honour $HOUSE_STYLE_MARKDOWNLINT.
export USER="${USER:-$(id -un)}"
if [ -z "${HOUSE_STYLE_MARKDOWNLINT:-}" ]; then
  HOUSE_STYLE_MARKDOWNLINT="$(command -v markdownlint-cli2 || true)"
  [ -n "$HOUSE_STYLE_MARKDOWNLINT" ] || HOUSE_STYLE_MARKDOWNLINT="/etc/profiles/per-user/$USER/bin/markdownlint-cli2"
fi
[ -x "$HOUSE_STYLE_MARKDOWNLINT" ] ||
  fail 1 preflight "markdownlint-cli2 not found ($HOUSE_STYLE_MARKDOWNLINT): house-style's Doc gate would deny every publish"
export HOUSE_STYLE_MARKDOWNLINT
# Prove the whole prepare + check path on a synthetic Doc before any agent starts.
docprobe="$(mktemp -d "${TMPDIR:-/tmp}/jobseek-docprobe.XXXX")"
printf '# Preflight Probe\n\n## section one\n\n| a | b |\n| --- | --- |\n| 1 | 2 |\n' >"$docprobe/probe.md"
hs="$(python3 -I scripts/house-style-dir 2>>"$log")" ||
  fail 1 preflight "house-style's Doc scripts not installed or too old (needs >= 2.6.0; see $log)"
python3 -I "$hs/scripts/doc_md.py" --prepare "$docprobe/probe.md" >>"$log" 2>&1 ||
  fail 1 preflight "house-style doc_md.py --prepare failed on a synthetic Doc (see $log)"
rm -r "$docprobe"
curl -fsS -m 5 -o /dev/null http://127.0.0.1:11434/api/tags || fail 1 preflight "Ollama not answering on :11434"
scripts/evidence.sh "warm-up: weekly strategy run" --k 1 >/dev/null 2>>"$log" ||
  fail 1 preflight "evidence.sh failed (Neon or the Keychain secret)"
[ -n "${KATTAKATH_WS_TRUSTED_PARENTS:-}" ] ||
  fail 1 preflight "KATTAKATH_WS_TRUSTED_PARENTS unset in $envinfo: the headless Doc publish would be refused (ADR-0009 § 3.2)"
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
0. The Kattakath Workspace portal is the mcp__kws-headless__* server here (.mcp.json; claude.ai connectors do not load under this token). If no mcp__kws-headless__* tool is available (ToolSearch "+kws-headless drive"), or its first call fails to authenticate, print exactly "RESULT: FAIL connector" and stop. Steps 4 and 5b need Google Tasks: if no mcp__kws-headless__tasks_* tool is available (ToolSearch "+kws-headless tasks") or tasks_list_task_lists fails, print exactly "RESULT: FAIL connector" and stop now, before the workflow spends an hour (the 2026-12-28 run reached step 4 with no Tasks tools). Every "Kattakath Workspace <tool>" in the skills means mcp__kws-headless__<tool> in this run.
1. Follow .claude/skills/job-strategy/SKILL.md. Run the job-strategy Workflow with args {drive: "$JOBSEEK_DRIVE_DIR", out: "$scratch/out", scratch: "$scratch/work", repo: "$repo", date: "$date", minRoles: 10, lite: $([ "$mode" = lite ] && echo true || echo false)}.
2. Gate: python3 -I scripts/strategy-check.py "$scratch/out" --min-roles 10 $([ "$mode" = lite ] && echo --lite). On FAIL print "RESULT: FAIL gate" and stop.
3. Publish the Apply List (and, in a full run, the strategy, shortlist and red-team reports) as native Google Docs DIRECTLY in the strategy/ folder, parentId = "${KATTAKATH_WS_TRUSTED_PARENTS}" (the one trusted outbox; never create a dated subfolder: its new id is untrusted and the headless write would be refused), titled "<Report> — $date", via drive_create_file + text/markdown. Before publishing: put the usage guide's link on the Apply List's first line under its title (drive_search_files title = 'How to Use the Job Search System', not trashed; "Using this system: [How to Use the Job Search System](url)"), then run python3 -I "$hs/scripts/doc_md.py" --prepare on every file and fix each reason it lists until every file prints PASS (house-style's drive_create_file gate denies anything else), and send each prepared <file>.doc.md verbatim as textContent; the title is the file's # Title text. After each create, style its code blocks: docs_read_doc, python3 -I "$hs/scripts/doc_style.py" doc.json, then docs_update_doc with its requests and writeControl (0 blocks means skip; a failed restyle is listed in the Gmail draft, never a run failure). Then check each with python3 -I "$hs/scripts/doc_check.py" --source <file>.doc.md on its HTML export. A refused write prints "RESULT: FAIL publish" and stops.
3b. Links: python3 -I scripts/link-check.py "$scratch/out/APPLY-LIST.proposed.md". For each "DRIVE <id>" line, drive_get_file_metadata must show the file exists and is not trashed. List every DEAD posting and every missing or trashed Doc in the Gmail draft (step 5) under "Stale links". A stale link does not fail the run.
4. Google Tasks: for every role whose status.md has a next_action_due in the next 14 days, ensure one task exists in the "Job Search" list whose notes contain "Key: <company>/<role>#next_action_due". Create only missing ones; never delete or edit.
5. Create ONE Gmail DRAFT to the operator (never send): subject "Job search weekly — $date", body = what changed, what is due this week, the Apply List link, the sourcer's "ATS index:" line verbatim, the sourcer's "Career sites:" line verbatim (new count and cost, or TRUNCATED, STALE or ABSENT: an absent or stale file is reported, never a run failure; ADR-0013), every "possible-impersonation" flag from sourced.md (sender, subject, thread id; flag only, never act), anything that failed.
5b. Review task: in the "Job Search" Google Tasks list, ensure ONE task whose notes contain "Key: weekly#$date". Create it only if missing (tasks_list_tasks first): title "Review weekly run — $date", due $date. Its notes hold the Apply List Doc link, the Gmail draft's link (https://mail.google.com/mail/u/0/#drafts?compose=<draft id>), and the counts: new roles, roles due this week, stale links, apify_usd. Never edit, complete or delete any other task.
5c. Print exactly one line "SUMMARY: new=<new roles this run> due=<roles due this week>" (integers).
6. Nothing is submitted to any portal and no email is sent. Print the workflow's token use as one line, exactly "TOKENS: mode=<mode> spent=<spent> cap=<cap> apify_usd=<the sum of the charged_usd figures on the sourcer's "ATS index:" and "Career sites:" lines, 0 for an absent, stale, failed or unsettled one>" (from its returned tokens object; a budget breach throws, which is "RESULT: FAIL budget"). Then print exactly "RESULT: OK" at the end.
EOF
)"
errf="$scratch/claude.stderr"
# </dev/null: with no stdin redirect, -p waits 3 s for piped input ("no stdin data received").
# The job-strategy Workflow runs as a background task, and -p kills background tasks 10 min after
# its last turn ("Background tasks still running 10m after the last turn ... stopping them"): the
# 2026-12-22 run died that way, with no RESULT line. Raise that ceiling, but keep it finite so a
# hung workflow still fails loudly (ADR-0009): 8 h, above the longest past run (~6 h, 2026-12-07).
# 0 would wait forever. Override with JOBSEEK_BG_WAIT_MS.
# Source: https://code.claude.com/docs/en/headless § "Background tasks at exit" (default 10 min,
# 0 = no cap) and https://code.claude.com/docs/en/env-vars (milliseconds; needs v2.1.182+).
export CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS="${JOBSEEK_BG_WAIT_MS:-28800000}"
out="$(claude -p "$prompt" --permission-mode bypassPermissions </dev/null 2>"$errf")"
rc=$?
err="$(cat "$errf" 2>/dev/null)"
[ -n "$err" ] && printf '%s\n' "$err" >>"$log"
printf '%s\n' "$out" >>"$log"
rm -rf "$scratch"
result="$(printf '%s\n' "$out" | grep -E '^RESULT: ' | tail -1)"
# Name a refused subscription (claude.ai 403) instead of a bare exit code. Only on the failure
# path: a run that finished may legitimately quote the phrase in its own output.
if [ $rc -ne 0 ] || [ -z "$result" ]; then
  cause="$(claude_refusal "$out$err")" && fail 2 auth "$cause"
fi
[ $rc -eq 0 ] || fail 2 run "claude -p exited $rc"
tokens="$(printf '%s\n' "$out" | grep -E '^TOKENS: ' | tail -1)"
echo "$(date -u +%FT%TZ) ${tokens:-TOKENS: not reported}" >>"$log"
# ADR-0009 § 6's open assumption (is the 336 h grant absolute?), settled by evidence each run:
# the login time scripts/kws-login.sh records, and this run's connector outcome. Never fails.
conn=ok
[ "$result" = "RESULT: FAIL connector" ] && conn=fail
echo "$(date -u +%FT%TZ) $(python3 -I scripts/grant-age.py "$log_dir/kws-headless-login" "$conn" 2>&1)" >>"$log"
case "$result" in
"RESULT: OK") ;;
"RESULT: FAIL connector") fail 1 connector "$KWS_HEADLESS_FIX" ;;
"RESULT: FAIL publish") fail 3 publish "a Drive write was refused (C10 trusted parents?)" ;;
"RESULT: FAIL "*) fail 2 run "${result#RESULT: FAIL }" ;;
*) fail 2 run "no RESULT line: the run did not finish" ;;
esac

echo "$(date -u +%FT%TZ) OK mode=$mode $(printf '%s\n' "$out" | grep -E '^SUMMARY: ' | tail -1)" >>"$log"
notify_done "$dry" "$out" # the success ping; it never fails the run
exit 0
