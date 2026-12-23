# Weekly career-site pull: design (approved by the operator, 2026-12-23)

**Intent.** Company career sites (Workday and similar) post roles the free sources miss. Pull them every
week with a plain script, no Claude in the fetch, and leave a file the sourcer reads on Monday.

## Decided by the operator
- Actor `fantastic-jobs/career-site-job-listing-api`, at most **$0.25 a week**.
- **No paid run before 2027-01-07.** Weekly on **Thursday**, so the first paid run is that day.
- All Apify access goes through `kattakath/nix-apify`. No Apify client or cost code in this repo.
- The ATS index (ADR-0010) and its $1/week cap are untouched.

## Measured 2026-12-23 (read-only API calls)
- The account's monthly usage credit resets on 2027-01-07 (UTC), so the first paid run waits for it.
- Prices: $0.012 per row + $0.01 start. 20 rows = $0.25 exactly, so **20 is the maximum**.
- Trial run: build 0.0.85, 20 rows, $0.25, limit reached (older matches were cut off).
- `timeRange` follows the indexing date (`date_created`), not `date_posted`: 3 rows were posted earlier.
- Repeats: one employer on two ATSes. `org_linkedin_slug` + title catches both; `domain_derived` does not.
- The co-op rows carry `ai_employment_type = INTERN`, `ai_experience_level = 0-2`: filterable before billing.
- nix-apify reuses a past SUCCEEDED run of the same plan with no time limit, so an unchanged weekly
  search would return week 1 forever. It has per-run and monthly caps, but no weekly one.
- The headless Monday run cannot load claude.ai connectors, so the ATS index step did not run on 2026-12-22 ($0).

## Design
| Part | Home |
|---|---|
| Weekly cap `[budget] weekly_usd`, per ISO week (UTC), checked under the ledger lock | nix-apify |
| `harness.toml`, `actors/career-sites.toml` + lock, `records/job.v1.json`, `scripts/career-sites-pull.py` | this repo |
| Search terms, locations, employment types, experience levels | Drive: `discovery/career-sites/search.json` |
| Raw rows, records, spend ledger, weekly file `discovery/career-sites/<date>.json` | Drive |
| Schedule (Thursday 07:00 local) and heartbeat | nix-config |

- Before the start date the script rehearses: offline plan and a read-only profile check, never a paid call.
- A rerun in the same week never pays twice. It exits 0 if the file exists, else reuses that week's paid run.
- Repeats within the file and against earlier weekly files are dropped; exactly 20 raw rows sets `truncated`.
- Any failure exits non-zero, so the heartbeat fails. The Monday run reports an absent or stale file and continues.

## Approaches
| Option | Verdict |
|---|---|
| Own Thursday job, cap in nix-apify | **Picked** |
| Weekly guard in this repo's script | Lost: spending rules would live in two places |
| A step inside `weekly-strategy.sh` | Lost: a failed Monday preflight would lose the pull too |
| Monday before 07:00 | Lost: on wake both jobs start together and the sourcer can miss the file |

**Not goals:** repairing the ATS index step; scoring or applying to roles.
**Weakest assumption:** 20 rows cover a week. `truncated` in each weekly file measures it.
**Known cost:** a repeat is still billed ($0.012), because the Actor cannot remove it.
