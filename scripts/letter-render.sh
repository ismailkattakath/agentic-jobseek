#!/usr/bin/env bash
# letter-render.sh <folder> <letter.json> [<Role Title>]
# Render a cover letter with the résumé's theme (theme/letter.typ) to a tagged PDF/UA-1 file in the
# role folder, named <FullNameNoSpaces>-CoverLetter-<Role>.pdf, and write its reading-order sidecar
# (<pdf>.markers) FROM THE SOURCE JSON, never from the PDF (ats-safe-pdf; scripts/pdf-gate.py).
# The letterhead comes from <folder>/resume.json, so contact details are the master's locked facts.
# Then run scripts/final-check.py "<folder>": pdf-gate checks every PDF there, the letter included.
set -euo pipefail

[ "$#" -ge 2 ] || {
  echo "usage: scripts/letter-render.sh <folder> <letter.json> [<Role Title>]" >&2
  exit 2
}
folder="${1%/}"
letter="$2"
role="${3:-}"
command -v typst >/dev/null 2>&1 || {
  echo "error: 'typst' not found on PATH — run inside 'nix develop'" >&2
  exit 1
}
[ -d "${HOUSE_STYLE:-}/typst" ] || {
  echo "error: HOUSE_STYLE is not set — run inside 'nix develop'" >&2
  exit 1
}
[ -f "$folder/resume.json" ] || {
  echo "error: no resume.json in $folder" >&2
  exit 1
}
[ -f "$letter" ] || {
  echo "error: no such file: $letter" >&2
  exit 1
}

here="$(cd "$(dirname "$0")" && pwd)"
# The greeting reads naturally or nothing renders (operator, 2026-12-30): scripts/salutation-check.py.
python3 -I "$here/salutation-check.py" "$letter" >&2
theme="$(cd "$here/../theme" && pwd)"
# Name and markers from the sources, in one place (letter-markers in python, stdlib only).
read -r stem < <(python3 -I -c 'import json,re,sys; print(re.sub(r"\s+","",json.load(open(sys.argv[1]))["basics"]["name"]))' "$folder/resume.json")
rolepart=""
[ -n "$role" ] && rolepart="-$(printf '%s' "$role" | tr -cd '[:alnum:]')"
out="$folder/${stem}-CoverLetter${rolepart}.pdf"

typst compile \
  --font-path "$HOUSE_STYLE/fonts" --ignore-system-fonts \
  --package-path "$HOUSE_STYLE/typst" \
  --pdf-standard ua-1 \
  --creation-timestamp "$(bash "$here/build-timestamp.sh")" \
  --root "$theme" \
  --input resume="$(cat "$folder/resume.json")" \
  --input letter="$(cat "$letter")" \
  --input role="$role" \
  --input pdfkeywords="$(python3 -I "$here/pdf-keywords.py" "$folder/resume.json" "$letter")" \
  "$theme/letter.typ" "$out"

python3 -I "$here/letter-markers.py" "$folder/resume.json" "$letter" >"$out.markers"
echo "$out"
