#!/usr/bin/env bash
# render.sh <application-folder> [role-title]
# Validate + render an application's resume.json with the own theme, gate it, and name the PDF
#   <FullNameInPascalCase>-Resume-<RoleTitleInPascalCase>.pdf   (e.g. JaneDoe-Resume-StaffEngineer.pdf;
#   the letter is <Name>-CoverLetter-<Role>.pdf, operator 2026-12-30)
# FullName comes from basics.name in the folder's resume.json; RoleTitle from [role-title]
# (defaults to the folder's basename). Enforces the repo's submitted-PDF naming convention.
set -euo pipefail

usage() {
  echo "usage: scripts/render.sh <application-folder> [role-title]" >&2
  # shellcheck disable=SC2016 # a literal $JOBSEEK_DRIVE_DIR is the point of the example
  echo '  e.g. scripts/render.sh "$JOBSEEK_DRIVE_DIR/applications/acme-corp/staff-engineer" "Staff Engineer"' >&2
  exit 2
}
[ "$#" -ge 1 ] && [ "$#" -le 2 ] || usage

for bin in jsonresume jq typst pdftotext python3; do
  command -v "$bin" >/dev/null 2>&1 || {
    echo "error: '$bin' not found on PATH" >&2
    exit 1
  }
done

dir="${1%/}"
resume="$dir/resume.json"
# tailor.json holds the flexible changes only: rebuild resume.json from it and the live master.
# Folders from before tailor-merge.py have none; facts-check.py below still guards them.
if [ -f "$dir/tailor.json" ]; then
  python3 "$(dirname "$0")/tailor-merge.py" "$dir/tailor.json" "$resume"
fi
[ -f "$resume" ] || {
  echo "error: no resume.json in $dir" >&2
  exit 1
}

# Role title: explicit arg, else the folder's basename (the role slug).
role_raw="${2:-$(basename "$dir")}"

# PascalCase: strip non-alphanumerics to spaces, capitalize each word, join.
pascal() {
  printf '%s' "$1" |
    sed -E 's/[^A-Za-z0-9]+/ /g' |
    awk '{for(i=1;i<=NF;i++) printf "%s", toupper(substr($i,1,1)) substr($i,2)}'
}

name_raw="$(jq -r '.basics.name // ""' "$resume")"
[ -n "$name_raw" ] || {
  echo "error: basics.name is empty in $resume — populate it first" >&2
  exit 1
}

full="$(pascal "$name_raw")"
role="$(pascal "$role_raw")"
[ -n "$full" ] && [ -n "$role" ] || {
  echo "error: empty name/role after PascalCasing" >&2
  exit 1
}
out="$dir/$full-Resume-$role.pdf"

# Validate before rendering; then the locked facts (names, titles, dates, links, education) must
# equal the live master's.
jsonresume validate --path "$resume"
python3 "$(dirname "$0")/facts-check.py" "$resume"
# The headline reads "<level> Engineer · <focus>", never the posting's title (operator, 2026-12-30).
job=()
[ -f "$dir/job.json" ] && job=("$dir/job.json")
python3 -I "$(dirname "$0")/label-check.py" "$resume" "${job[@]}"

# Render with the repo's own theme (theme/, docs/adr/0005-own-theme.md), then gate the text
# layer: order + completeness in an ATS-style extraction. A failing gate keeps the PDF but
# exits non-zero, so it is never mistaken for a good render.
here="$(dirname "$0")"
bash "$here/theme-render.sh" "$resume" "$out" --input role="$role_raw"
python3 "$here/theme-check.py" "$resume" "$out"

echo "rendered $out"
