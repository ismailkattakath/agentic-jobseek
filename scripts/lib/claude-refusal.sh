# shellcheck shell=bash
# Sourced by scripts/weekly-strategy.sh. Names the one claude failure whose bare exit code hides
# its cause: claude.ai refusing the subscription token with a 403, "Your organization has
# disabled Claude subscription access for Claude Code" (the 2026-12-14 run failed as "claude -p
# exited 1"; the 403 text sat only in the Drive run log, so the /fail ping did not say why).
#
#   claude_refusal <captured claude stdout+stderr>
#
# On the 403 it prints ONE fixed cause line and returns 0; otherwise it prints nothing and
# returns 1. It matches a stable substring and never echoes the captured text, so nothing the
# session printed (a token included) reaches the line that runitor posts to healthchecks.io.
CLAUDE_REFUSAL_MARK='disabled Claude subscription access'

claude_refusal() {
  case "${1:-}" in
  *"$CLAUDE_REFUSAL_MARK"*)
    echo "claude.ai refused the subscription token (403: organization disabled Claude subscription access for Claude Code); use an API key or re-enable access"
    return 0
    ;;
  esac
  return 1
}
