#!/usr/bin/env bash
# kws-login.sh — sign the headless Workspace portal in again (ADR-0009 § 3.5) and record WHEN.
# The weekly run's GRANT line (scripts/grant-age.py) reads that time to settle whether the 336 h
# grant is absolute or sliding (ADR-0009 § 6). Only the time is written, never a token.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${JOBSEEK_DRIVE_DIR:?set it in .envrc.local}"
claude mcp login kws-headless
mkdir -p "$JOBSEEK_DRIVE_DIR/runs"
date -u +%FT%TZ >"$JOBSEEK_DRIVE_DIR/runs/kws-headless-login"
echo "kws-login: recorded $(cat "$JOBSEEK_DRIVE_DIR/runs/kws-headless-login")"
