#!/usr/bin/env bash
# shellcheck disable=SC2319 # check() takes the status of the test right before it, on purpose
# Tests that scripts/weekly-strategy.sh fails LOUDLY when claude.ai refuses the subscription
# token (the 403 "Your organization has disabled Claude subscription access for Claude Code",
# seen 2026-12-14). It drives the real script in a temp copy with stub claude, nix, curl,
# osascript and scripts/evidence.sh, so nothing leaves the machine.
#   403 on stdout   -> exit non-zero, the cause line on stderr
#   403 on stderr   -> the same
#   success         -> exit 0, no cause line (unchanged)
#   no connector    -> exit 1, ONE fixed line naming the fix (`claude mcp login kws-headless`)
#   prompt + stdin  -> step 0 names the kws-headless prefix; claude's stdin is /dev/null
#   under runitor   -> the /fail ping's body carries the cause (a loopback stub stands in for
#                      healthchecks.io; skipped only when runitor is not on PATH)
set -u
src="$(cd "$(dirname "$0")/../.." && pwd)"
t="$(mktemp -d)"
cause='claude.ai refused the subscription token'

# --- a temp copy of the repo: the script finds its lib and evidence.sh relative to itself.
# It runs as `bash <script>`: the Linux Nix sandbox has no /usr/bin/env for its shebang (exit 126). ---
repo="$t/repo"
mkdir -p "$repo/scripts/lib" "$t/drive/applications" "$t/bin"
cp "$src/scripts/weekly-strategy.sh" "$src/scripts/house-style-dir" "$repo/scripts/"
cp "$src"/scripts/lib/*.sh "$repo/scripts/lib/"
printf '#!/bin/sh\nexit 0\n' >"$repo/scripts/evidence.sh"
printf 'JOBSEEK_DRIVE_DIR=%s\nKATTAKATH_WS_TRUSTED_PARENTS=fake-parent\n' "$t/drive" >"$repo/.envrc.local"
chmod +x "$repo/scripts/weekly-strategy.sh" "$repo/scripts/evidence.sh"

# --- stubs on PATH; CLAUDE_STUB picks claude's behaviour ---
msg='Your organization has disabled Claude subscription access for Claude Code · Use an Anthropic API key instead, or ask your admin to enable access'
cat >"$t/bin/claude" <<EOF
#!/bin/sh
[ -n "\${CLAUDE_ARGV_LOG:-}" ] && printf '%s\n' "\$@" >"\$CLAUDE_ARGV_LOG"
[ -n "\${CLAUDE_STDIN_LOG:-}" ] && cat >"\$CLAUDE_STDIN_LOG"
case "\${CLAUDE_STUB:-ok}" in
  no-connector) printf 'RESULT: FAIL connector\n'; exit 0 ;;
  403-stdout) echo '$msg'; exit 1 ;;
  403-stderr) echo '$msg' >&2; exit 1 ;;
  *) printf 'SUMMARY: new=1 due=0\nRESULT: OK\n'; exit 0 ;;
esac
EOF
# The Doc-gate preflight runs house-style's real doc_md.py --prepare: the caller names the copy
# (the flake passes its pinned one) and markdownlint-cli2 must be on PATH.
: "${HOUSE_STYLE_DIR:?set HOUSE_STYLE_DIR to a house-style skill dir (>= 2.6.0)}"
HOUSE_STYLE_MARKDOWNLINT="$(command -v markdownlint-cli2)" || {
  echo "claude-refusal-test: markdownlint-cli2 not on PATH" >&2
  exit 1
}
export HOUSE_STYLE_DIR HOUSE_STYLE_MARKDOWNLINT
for b in nix curl osascript; do printf '#!/bin/sh\nexit 0\n' >"$t/bin/$b"; done
chmod +x "$t"/bin/*
export PATH="$t/bin:$PATH"

pass=0 total=0
check() { # check <name> <condition-exit-code>
  total=$((total + 1))
  if [ "$2" -eq 0 ]; then pass=$((pass + 1)) && echo "ok   $1"; else echo "FAIL $1"; fi
}

for mode in 403-stdout 403-stderr; do
  CLAUDE_STUB=$mode bash "$repo/scripts/weekly-strategy.sh" --lite >"$t/out" 2>"$t/err"
  rc=$?
  [ "$rc" -ne 0 ]
  check "$mode: exits non-zero (got $rc)" $?
  grep -q "$cause" "$t/err"
  check "$mode: names the cause on stderr" $?
  [ "$(grep -c "$cause" "$t/err")" -eq 1 ]
  check "$mode: one cause line, not the raw 403 text twice" $?
done

CLAUDE_STUB=ok bash "$repo/scripts/weekly-strategy.sh" --lite >"$t/out" 2>"$t/err"
rc=$?
[ "$rc" -eq 0 ]
check "success: exits 0 (got $rc)" $?
! grep -q "$cause" "$t/err" "$t/out"
check "success: no cause line" $?

# --- the headless Workspace server (kws-headless, .mcp.json): a missing or expired grant ---
fix='claude mcp login kws-headless'
CLAUDE_STUB=no-connector bash "$repo/scripts/weekly-strategy.sh" --lite >"$t/out" 2>"$t/err"
rc=$?
[ "$rc" -eq 1 ]
check "no-connector: exits 1, a preflight failure (got $rc)" $?
[ "$(grep -c "$fix" "$t/err")" -eq 1 ]
check "no-connector: one stderr line names the fix" $?
grep -q '336 h' "$t/err"
check "no-connector: the line names the grant's 336 h lifetime" $?

# claude must not wait on an inherited stdin ("no stdin data received in 3s"), and step 0 must
# probe the server the run actually has: kws-headless, not the claude.ai connector.
printf 'LEAKED-STDIN\n' | CLAUDE_STUB=ok CLAUDE_ARGV_LOG="$t/argv" CLAUDE_STDIN_LOG="$t/stdin" \
  bash "$repo/scripts/weekly-strategy.sh" --lite >/dev/null 2>&1
! grep -q LEAKED-STDIN "$t/stdin"
check "stdin: claude -p reads /dev/null, not the caller's stdin" $?
grep -q 'mcp__kws-headless__' "$t/argv" && ! grep -q 'mcp__claude_ai_Kattakath_Workspace__' "$t/argv"
check "prompt: step 0 probes mcp__kws-headless__*, not the claude.ai prefix" $?

# --- end to end through the real runitor, as the launchd agent runs it ---
if command -v runitor >/dev/null 2>&1 && command -v python3 >/dev/null 2>&1; then
  cat >"$t/hc.py" <<'PY'
import http.server, sys
log, portfile = sys.argv[1], sys.argv[2]
class H(http.server.BaseHTTPRequestHandler):
    def _hit(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n).decode("utf-8", "replace") if n else ""
        with open(log, "a") as f:
            f.write(f"PATH {self.path}\n{body}\n")
        self.send_response(200); self.end_headers(); self.wfile.write(b"OK")
    do_GET = do_POST = do_HEAD = _hit
    def log_message(self, *a): pass
s = http.server.HTTPServer(("127.0.0.1", 0), H)
open(portfile, "w").write(str(s.server_address[1]))
s.serve_forever()
PY
  python3 -I "$t/hc.py" "$t/hits" "$t/port" &
  hc=$!
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    [ -s "$t/port" ] && break
    sleep 0.2
  done
  url="http://127.0.0.1:$(cat "$t/port")"
  : >"$t/hits"
  CLAUDE_STUB=403-stderr PING_KEY=test-key runitor -api-url "$url" -slug jobseek-weekly \
    -on-nonzero-exit fail -- bash "$repo/scripts/weekly-strategy.sh" --lite >/dev/null 2>&1
  rc=$?
  [ "$rc" -ne 0 ]
  check "runitor: exits non-zero (got $rc)" $?
  grep -Eq '^PATH /test-key/jobseek-weekly/fail(\?|$)' "$t/hits"
  check "runitor: pinged /fail" $?
  awk '/^PATH .*\/fail/{f=1;next} /^PATH /{f=0} f' "$t/hits" | grep -q "$cause"
  check "runitor: the /fail body carries the cause" $?
  : >"$t/hits"
  CLAUDE_STUB=no-connector PING_KEY=test-key runitor -api-url "$url" -slug jobseek-weekly \
    -on-nonzero-exit fail -- bash "$repo/scripts/weekly-strategy.sh" --lite >/dev/null 2>&1
  awk '/^PATH .*\/fail/{f=1;next} /^PATH /{f=0} f' "$t/hits" | grep -q "$fix"
  check "runitor: a dead kws-headless grant's /fail body names the fix" $?
  : >"$t/hits"
  CLAUDE_STUB=ok PING_KEY=test-key runitor -api-url "$url" -slug jobseek-weekly \
    -on-nonzero-exit fail -- bash "$repo/scripts/weekly-strategy.sh" --lite >/dev/null 2>&1
  ! grep -q '/fail' "$t/hits" && grep -Eq '^PATH /test-key/jobseek-weekly(\?|$)' "$t/hits"
  check "runitor: success pings success, never /fail" $?
  kill "$hc" 2>/dev/null
else
  echo "skip runitor leg (runitor or python3 not on PATH)"
fi

echo "claude-refusal-test: $pass/$total passed"
[ "$pass" -eq "$total" ]
