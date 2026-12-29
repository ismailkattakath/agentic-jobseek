# Career-Site Pull Implementation Plan

> **Status: EXECUTED 2026-12-28.** This plan is a record, so its unticked boxes are not open work.
> - Task 1: kattakath/nix-apify 3baf9ea.
> - Task 2: 70e85a1.
> - Task 3: 52a9778, then the fixes 99cfd7e and 9a056d2.
> - Task 4: kattakath/nix-config 99c6ab6 (`modules/home/jobseek-career-sites.nix`, heartbeat
>   `jobseek-career-sites`).
> - Later: fe5dd87 added the ATS index as a second source under the same ledger (ADR-0013
>   § Amendment). The caps below are the plan's originals; `harness.toml` holds the current ones.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** a weekly, Claude-free pull of career-site jobs into Drive, at most $0.25 a week, nothing paid before 2027-01-07.
**Architecture:** nix-apify owns every Apify call and cap. This repo holds config plus one wrapper script. nix-config schedules it.
**Tech Stack:** Python stdlib, nix-apify `mkConsumer`, launchd, healthchecks.io.
**Spec:** `docs/superpowers/specs/2026-12-23-career-sites-pull-design.md`

## Global Constraints
- **No paid Actor run before 2027-01-07 (UTC date), by anyone, tests included.** Allowed: `profile add|check|validate`, `plan`.
- Per-run cap 0.25, weekly 0.25, monthly 1.25 USD; limit 20; build 0.0.85.
- No target (title, city, level) and no posting text in any repo; fixtures are synthetic.
- Never print the token. Its Keychain item is `apify:api.apify.com:token`.
- Order: Task 1 lands before Task 2 pins it; Task 3 lands before Task 4 activates.

## Review Focus
- Paid run succeeded, then saving failed: the rerun recovers the rows for free (Task 3).
- Search terms edited mid-week after a paid run: refused, no second charge (Tasks 1, 3).
- Zero matching rows: a valid empty weekly file, exit 0 (Task 3).
- Drive not mounted: non-zero exit before any paid call (Task 3).
- `org_linkedin_slug` missing: the repeat check falls back to the normalised company name (Task 3).

### Task 1 (kattakath/nix-apify): weekly cap
**Files:** `schemas/harness.v1.json`, `src/nix_apify/{config,ledger,runner}.py`, their tests, README caps section, CHANGELOG.
**Produces:** optional `[budget] weekly_usd` (number > 0); `Harness.weekly_usd: float | None`; `Ledger.week_to_date(now: datetime) -> float`.
- [ ] Failing tests: absent key = today's behaviour; two $0.25-cap runs in one ISO week with `weekly_usd = 0.25`: the second exits 3 with no start request, also with `--fresh`; a different plan is refused too; Sunday 23:59Z and Monday 00:00Z are different weeks, including across a year end; a FAILED run with an unsettled charge counts at its cap; one confirmed at $0 admits a retry; a free reuse is never refused; `reserve_usd` counts.
- [ ] Implement beside the monthly check in `run()`, under the same `ledger.locked()`, with `_costs()` as the source. The refusal names the weekly cap.
- [ ] `nix flake check`; land; report the sha.

### Task 2 (this repo): consumer config
**Files:** `flake.nix`, `flake.lock`, `harness.toml`, `actors/career-sites.{toml,lock.json}`, `records/job.v1.json`.
**Produces:** `nix run .#jobseek-apify`; slug `career-sites`; knobs `titles, titles_exclude, locations, employment_types, experience, limit`.
- [ ] Add the nix-apify input at Task 1's sha. `[consumer]`: cli `jobseek-apify`, env_prefix `JOBSEEK`, data_env `JOBSEEK_APIFY_DATA`, state_env `JOBSEEK_APIFY_STATE`.
- [ ] `profile add`, then pin 0.0.85. If the live prices or the build differ from the spec, stop and ask the operator.
- [ ] Defaults: `timeRange 7d`, `limit 20`, `removeAgency true`, `includeCompanyDetails false`, `descriptionType text`, and the trial's `ats` list (Drive: `discovery/career-sites/trial-2026-12-23/*.input.json`). Knob aliases: `titleSearch, titleExclusionSearch, locationSearch, aiEmploymentTypeFilter, aiExperienceLevelFilter, limit`.
- [ ] `job.v1` fields: `id, title, company, company_slug, url, locations, employment_type, experience, arrangement, salary_min, salary_max, salary_currency, posted, indexed, source`. No description and no hiring-manager field.
- [ ] Wire the `profiles-valid` check. Skip `agents-md-drift` and `cli-spec-drift`: they would add generated copies.
- [ ] Prove `plan` projects exactly 0.25 at limit 20 and exits 3 at 21.

### Task 3 (this repo): the pull script and the sourcer
**Files:** `scripts/career-sites-pull.py`, `scripts/test/career-sites-pull-test.py`, `flake.nix` (project-gate), `.claude/agents/sourcer.md`, `scripts/weekly-strategy.sh` (draft contents), `docs/adr/0013-career-sites-pull.md`, `CLAUDE.md`.
**Produces:** `scripts/career-sites-pull.py [--rehearse]`; it sources `.envrc.local` as `weekly-strategy.sh` does. Exit 0 saved, already saved or rehearsed; 1 preflight; 2 pull failed; 3 refused by a cap. One `FAIL [stage] …` stderr line on failure.
**Weekly file:** `{date, run_id, charged_usd, raw_rows, truncated, repeats_dropped, jobs: [job.v1]}`, written to a temp file, then renamed.
- [ ] Failing tests against a stub CLI that records its argv: `NOT_BEFORE = 2027-01-07`, so 2027-01-06T23:59Z rehearses (`plan` and `profile check`, never `refresh` or `run`) and 2027-01-07T00:00Z pulls with `--fresh`; no flag or env var lifts that date; plus every Review Focus line for this task.
- [ ] Recovery: when the `--fresh` call exits 3, call once without `--fresh`. Accept it only if it is a reuse whose run finished in the current ISO week; otherwise exit 3.
- [ ] Repeats: key = (`company_slug` or normalised company, normalised title), within the file and against earlier weekly files; also drop a seen `id`.
- [ ] Test `flock` and append on the Drive mount for `JOBSEEK_APIFY_STATE`. If they fail, keep the ledger in `~/.local/state` and copy it to Drive after each run.
- [ ] Create Drive `discovery/career-sites/search.json` from the trial input: add co-op and intern title exclusions, `FULL_TIME` + `CONTRACTOR`, `5-10` + `10+`.
- [ ] Offline replay of the trial rows: 2 co-op rows removed by the filters and 1 repeat by the script, leaving 17.
- [ ] Sourcer step 2f: read the newest weekly file (board `career-sites:<source>`), apply the usual role-folder match and deal-breakers, and report `Career sites: <N> new, $<cost>`, `TRUNCATED`, `STALE` (over 7 days old) or `ABSENT`. Never call the Actor, never fail the stage.
- [ ] `nix flake check`; one real `--rehearse`; land; report the sha.

### Task 4 (kattakath/nix-config): schedule and alert
**Files:** `modules/home/jobseek-career-sites.nix` (pattern: `jobseek-weekly.nix`), its enable flag where `local.jobseekWeekly` is set, `modules/parts/heartbeats.nix`, `modules/darwin/logging.nix`, `docs/map/modules-home.md` (byte budget).
- [ ] Agent `jobseek-career-sites`: Thursday 07:00 local, under runitor with `-on-nonzero-exit fail`; no Claude token. The script reads the Apify token itself through `secret exec`.
- [ ] Heartbeat `jobseek-career-sites`: period 604800, grace 21600, tags `jobseek, macos, weekly`.
- [ ] Both flake checks; the terranix-infra-reviewer; a clean healthchecks plan before its apply (and Grafana's, if its plan changes); land; `activate`.
- [ ] Kick the agent once before 2027-01-07: it rehearses, exits 0, and the ledger gains no run.
