#!/usr/bin/env bash
# build-timestamp.sh — the UNIX time a résumé or letter PDF records as its creation date.
# Operator, 2026-12-30: a real build date, not 1980. Nix's devShell exports SOURCE_DATE_EPOCH=315532800
# (1980-01-01), which Typst used. Rule: an explicit SOURCE_DATE_EPOCH wins, unless it is that Nix
# placeholder; otherwise today's date at 12:00 UTC, so two builds on one day are byte-identical.
# The git commit date was rejected: it dates the theme's code, not the document.
set -euo pipefail
if [ -n "${SOURCE_DATE_EPOCH:-}" ] && [ "$SOURCE_DATE_EPOCH" != 315532800 ]; then
  printf '%s\n' "$SOURCE_DATE_EPOCH"
else
  now="$(date -u +%s)"
  # 12:00 UTC, not midnight: midnight UTC reads as the previous day in the Americas.
  printf '%s\n' "$((now - now % 86400 + 43200))"
fi
