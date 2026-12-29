# ADR-0013: A weekly career-site pull, Claude-free, capped in nix-apify (2026-12-23)

## Status

Accepted (operator decision, 2026-12-23). Design and plan:
`docs/superpowers/specs/2026-12-23-career-sites-pull-design.md`,
`docs/superpowers/plans/2026-12-23-career-sites-pull.md`. The script is
`scripts/career-sites-pull.py`; the sourcer reads its file in step 2f.

## Context

- **The gap.** Company career sites (Workday, iCIMS, SuccessFactors and similar) post roles that
  jobspy, the watchlist feeds and Job Bank miss.
- **The source.** The Apify Actor `fantastic-jobs/career-site-job-listing-api`, pay-per-event:
  $0.012 a row plus $0.01 a start (measured 2026-12-23, read-only API). At a $0.25 cap, 20 rows is
  the maximum.
- **A trial run (2026-12-23, build 0.0.85, 20 rows, $0.25)** showed:
  - `timeRange` follows the indexing date, not the posting date.
  - One employer listed on two ATSes. `org_linkedin_slug` + title catches it; the domain does not.
  - Co-op rows carry `ai_employment_type = INTERN`, `ai_experience_level = 0-2`, so the Actor's
    own filters drop them before they are billed.
- **The headless Monday run cannot load claude.ai connectors**, so a connector-based Actor call
  there does not run (the ATS index step was $0 on 2026-12-22).

## Decision

A plain weekly script, no Claude in the fetch, run by its own launchd job on **Thursday**
(nix-config). Every Apify call and cap belongs to **nix-apify** (`harness.toml`,
`actors/career-sites.toml`, the `jobseek-apify` CLI).

| Rule | Where it lives |
|---|---|
| Per-run cap $0.25, weekly $0.25 (ISO week, UTC), monthly $1.25; limit 20; build pinned | nix-apify config in this repo |
| **No paid run before 2027-01-07 (UTC date).** Before it the script only rehearses (`plan`, `profile check`); no flag or env var lifts it | `NOT_BEFORE` in the script |
| Search terms, locations, types, levels | Drive `discovery/career-sites/search.json` |
| Raw rows, records, spend ledger, weekly files | Drive `discovery/career-sites/` (`apify/`, `apify-state/`, `<date>.json`) |
| Schedule and heartbeat | nix-config |

- **One payment a week.** A weekly file already in the ISO week exits 0 with no call. Otherwise the
  script calls `refresh --fresh`. On a cap refusal (exit 3) it calls once without `--fresh`, and
  accepts only a reuse whose run finished this ISO week: a paid run whose save failed is recovered
  free, and an edited search mid-week is refused, never paid twice.
- **Repeats** are dropped within the file and against earlier weekly files, by `id` and by
  (company slug, else the normalised company name; normalised title).
- **The ledger in Drive.** nix-apify's own lock and append (`flock LOCK_EX`, one `O_APPEND`
  write) were tested on the Drive mount on 2026-12-23: a second holder was excluded and 200 of
  200 concurrent lines came back whole. One Mac runs the job, so this holds.
- **Exit codes:** 0 saved, already saved or rehearsed · 1 preflight · 2 pull or save failed ·
  3 refused by a cap. A failure prints one `FAIL [stage] …` line, so the heartbeat fails loudly.
- **The Monday run never fails on it.** The sourcer reports `Career sites: <N> new, $<cost>`,
  `TRUNCATED`, `STALE` or `ABSENT`, and never calls the Actor.

## Alternatives

| Option | Verdict |
|---|---|
| Own Thursday job, weekly cap in nix-apify | **Chosen** |
| A weekly guard in this repo's script | Rejected: the spending rules would live in two places |
| A step inside `weekly-strategy.sh` | Rejected: a failed Monday preflight would lose the pull too |
| Monday before 07:00 | Rejected: on wake both jobs start together and the sourcer can miss the file |
| The claude.ai Apify connector, as the ATS index does | Rejected: the headless run cannot load connectors |

## Consequences

- **Weakest assumption:** 20 rows cover a week. Each weekly file's `truncated` measures it.
- **Known cost:** a repeat is still billed ($0.012); the Actor cannot remove it.
- The ATS index (ADR-0010) and its $1/week cap were unchanged at first; see § Amendment.

## Amendment — 2026-12-29: the ATS index joins this pull (one ledger, one ceiling)

The operator reversed "unchanged" by click-to-select (fleet row d3b-01). Two caps, each blind to
the other's spend, enforced no single weekly Apify total.

- **One ledger.** The ATS index is the profile `actors/ats-jobs-index.toml` (build 1.0.22, $1.00 a
  run, 199 jobs). `scripts/career-sites-pull.py --source ats-jobs-index` pulls it into
  `discovery/ats-jobs-index/<date>.json`. Both sources keep nix-apify state in
  `discovery/career-sites/apify-state`, so the same ledger sees both.
- **One ceiling.** `harness.toml` `[budget] weekly_usd = 1.25` (the two approved caps summed) and
  `monthly_usd = 6.25`.
- **Retired:** `scripts/ats-index-call.py`, its test, and the sourcer's connector call (step 2c
  now reads the file).
- **Rejected:** the sourcer calling `jobseek-apify` itself, which keeps a paid call inside an
  unattended Claude run.
- **Weakest assumption:** that nix-config's Thursday job runs both sources. Until it does, no ATS
  rows arrive. The connector path returned nothing headless anyway ($0 on 2026-12-22 and 2026-12-28).
