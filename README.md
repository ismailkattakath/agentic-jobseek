# agentic-jobseek

[![ci](https://github.com/ismailkattakath/agentic-jobseek/actions/workflows/ci.yml/badge.svg)](https://github.com/ismailkattakath/agentic-jobseek/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/github/license/ismailkattakath/agentic-jobseek)](LICENSE)
[![Nix flake](https://img.shields.io/badge/Nix-flake-5277C3.svg?logo=nixos&logoColor=white)](flake.nix)

A Claude Code job search: discover postings, tailor a JSON Resume under an evidence gate, track each application

## Background

The project **discovers** postings, **tailors** a JSON Resume to each role (only with claims an
evidence store backs) and **tracks** every application. The operator decides every submission.

**This repo holds procedures, never data.** Résumés, postings, applications and career evidence
live in Google Drive, reached through `$JOBSEEK_DRIVE_DIR`.

## Install

`nix develop` (or `direnv allow`) supplies the toolchain; the header of [`flake.nix`](flake.nix)
lists it. Bring your own `jsonresume` on `PATH` (the same header says why). Optional: `jobspy`.

```bash
echo 'export JOBSEEK_DRIVE_DIR="<your job-search folder in Drive for Desktop>"' > .envrc.local
echo 'export JOBSEEK_MASTER_URL="<raw URL of the master JSON Resume>"' >> .envrc.local
direnv allow                       # .envrc sources the gitignored .envrc.local
secret set neon:agentic-jobseek:uri  # the cache's Postgres+pgvector connection string (docs/adr/0006)
echo 'export JOBSEEK_DB_SECRET="neon:agentic-jobseek:uri"' >> .envrc.local
scripts/evidence-sync.sh           # sync the evidence cache from $JOBSEEK_DRIVE_DIR/evidence/
```

## Usage

```bash
scripts/new-application.sh "Acme Corp" "Staff Engineer"   # scaffold a role folder in Drive
# paste the job description into its posting.md, then in Claude Code:
#   "tailor the Acme Corp staff-engineer application"     → the tailor-application skill
scripts/render.sh "$JOBSEEK_DRIVE_DIR/applications/acme-corp/staff-engineer" "Staff Engineer"
scripts/final-check.py "$JOBSEEK_DRIVE_DIR/applications/acme-corp/staff-engineer"
```

| Read | For |
|---|---|
| [`CLAUDE.md`](CLAUDE.md) | the architecture, where the data lives, the rules and every command |
| [`docs/adr/`](docs/adr/) | the decisions, each with the option it beat |

## Contributing

See the [contributing guide](https://github.com/ismailkattakath/.github/blob/main/.github/CONTRIBUTING.md)
and the [Code of Conduct](https://github.com/ismailkattakath/.github/blob/main/.github/CODE_OF_CONDUCT.md).
Report security issues privately, as the [security policy](https://github.com/ismailkattakath/.github/blob/main/.github/SECURITY.md)
describes.

## License

[MIT](LICENSE) © 2026 Ismail Kattakath

