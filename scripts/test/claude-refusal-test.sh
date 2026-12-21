#!/usr/bin/env bash
# shellcheck disable=SC2319 # check() takes the status of the test right before it, on purpose
# Tests that scripts/weekly-strategy.sh fails LOUDLY when claude.ai refuses the subscription
# token (the 403 "Your organization has disabled Claude subscription access for Claude Code",
# seen 2026-12-14). It drives the real script in a temp copy with stub claude, nix, curl,
# osascript and scripts/evidence.sh, so nothing leaves the machine.
#   403 on stdout   -> exit non-zero, the cause line on stderr
#   403 on stderr   -> the same
#   success         -> exit 0, no cause line (unchanged)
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
cp "$src/scripts/weekly-strategy.sh" "$repo/scripts/"
cp "$src"/scripts/lib/*.sh "$repo/scripts/lib/"
printf '#!/bin/sh\nexit 0\n' >"$repo/scripts/evidence.sh"
printf 'JOBSEEK_DRIVE_DIR=%s\nKATTAKATH_WS_TRUSTED_PARENTS=fake-parent\n' "$t/drive" >"$repo/.envrc.local"
chmod +x "$repo/scripts/weekly-strategy.sh" "$repo/scripts/evidence.sh"

# --- stubs on PATH; CLAUDE_STUB picks claude's behaviour ---
msg='Your organization has disabled Claude subscription access for Claude Code · Use an Anthropic API key instead, or ask your admin to enable access'
cat >"$t/bin/claude" <<EOF
#!/bin/sh
case "\${CLAUDE_STUB:-ok}" in
  403-stdout) echo '$msg'; exit 1 ;;
  403-stderr) echo '$msg' >&2; exit 1 ;;
  *) printf 'SUMMARY: new=1 due=0\nRESULT: OK\n'; exit 0 ;;
esac
EOF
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
