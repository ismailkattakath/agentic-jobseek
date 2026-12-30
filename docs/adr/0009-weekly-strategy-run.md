# ADR-0009 — The weekly job-strategy run: a local launchd job, not a cloud routine

**Status:** accepted and implemented, 2026-11-29 (proposed the same day). The guard change
landed as kattakath/skills b8d3649 (kattakath-workspace 3.7.0, § 3.2). The launchd agent landed
as kattakath/nix-config e97abba (`modules/home/jobseek-weekly.nix`, heartbeat `jobseek-weekly`, § 4).

## 1. Problem

The STRATEGY stage (ADR-0008) re-grounds a stale search, but only when someone remembers to run
it. The operator wants it every Monday morning (local time). Its outputs are:

- an updated **Apply List** native Google Doc;
- new **Google Tasks** for any new due dates, never duplicated;
- one **Gmail draft** to the operator, summarising the run.

It must **fail loudly**.

## 2. What the run needs, measured 2026-11-29

| Dependency | Cloud routine (claude.ai) | Local `claude -p` on the Mac |
|---|---|---|
| `$JOBSEEK_DRIVE_DIR`: `status.md`, `posting.md`, `profile.md` (Drive for Desktop) | ❌ no Drive mount; ADR-0006 § 4h had to build an Apps Script drop just to *upload* | ✅ |
| `scripts/evidence.sh`: Neon via the Keychain secret (`secret exec`) | ❌ no Keychain. The routine reaches Neon only read-only through a network secret | ✅ |
| Ollama query embeddings (`scripts/embed.py`) | ❌ none; the routine embeds with fastembed instead (ADR-0006) | ✅ |
| `jobspy` sweep | ⚠️ Limited network; LinkedIn returned 429 even locally | ✅ (rate limits still apply) |
| Kattakath Workspace connector | ⚠️ "may be absent in headless/cron runs" | ❌ under the job's setup-token (2026-12-21); ✅ as `.mcp.json`'s `kws-headless` (§ 3.5) |
| Kattakath guarded writes in `-p` | n/a | ❌ **refused, not prompted** (plugin README) |
| …`gmail_create_draft` | | ✅ not guarded |
| …`tasks_manage_task` create | | ✅ silent; only `delete` and `clear_completed` ask (C1) |
| …`drive_create_file` with `parentId` | | ❌ asks (C10), so it is refused headless |

**Verdict:** the run cannot work in the cloud. Three local dependencies (the Drive files, the
Keychain secret, Ollama) are each a hard stop there. Locally, everything works except publishing
the Doc into its folder.

## 3. Decision

### 3.1 A launchd agent runs `scripts/weekly-strategy.sh` every Monday at 07:00, local time

The runner is in this repo. The schedule is declared in nix-config. Each step fails closed and
exits non-zero:

1. **Preflight.** `JOBSEEK_DRIVE_DIR` is set and mounted, `scripts/evidence.sh "warm-up"` returns a
   row, the `claude` CLI is on PATH, and Ollama answers. A failure stops the run before any agent
   starts.
2. **Weekly lite, not the full team.** A full run cost about 1.6M subagent tokens (2026-11-28). The
   weekly run uses `claude -p` with the job-strategy skill in **lite** mode: the pipeline auditor,
   the sourcer, the strategist's draft, then **one blind reviewer, the evidence auditor**, and the
   strategist's revision. The evidence gate is the system's core promise, so it is never skipped
   (coordinator review, 2026-11-29). Market intel, positioning and the hiring-manager and comp
   skeptics run **monthly** (first Monday), or on demand.
3. **The gate runs in code:** `scripts/strategy-check.py` on the scratch output.
4. **Publish:**
   - the Apply List Doc (`drive_create_file`, `text/markdown`), **directly in `strategy/`**
     (titled "Apply List — <date>"), checked with house-style's `doc_check.py` on its HTML export.
     There is no dated subfolder: a new folder's id is not trusted (§ 3.2), so a headless write
     into it would be refused;
   - Google Tasks for new due dates;
   - one Gmail draft to the operator: what changed, what is due, what failed;
   - **success is visible too** (operator's choice, 2026-11-29): one "Review weekly run — <date>"
     Google Task (dedup key `weekly#<date>`, with the Apply List link, the draft link and the
     counts), and a macOS notification "<N> new roles · <M> due this week" from the run's `SUMMARY:`
     line (`scripts/lib/weekly-notify.sh`; "see Apply List" when the line is missing). It never
     fails the run, and a dry run notifies nothing.
5. **Fail loudly.** Any failure exits non-zero, so launchd logs it, and it:
   - shows a macOS notification (`osascript display notification`);
   - exits non-zero, so nix-config's runitor wrapper pings the healthchecks.io check
     `jobseek-weekly` at `/fail` (period 7 d, grace 6 h). A run that never starts also alerts,
     because the success ping never comes. runitor is the ONLY pinger: it holds the fleet's one
     ping key, and the script has no heartbeat of its own (one source, 2026-11-29);
   - writes the failure into the Gmail draft, if the draft step is still reachable.

### 3.2 One guard change: a trusted folder for headless Drive creates (kattakath/skills)

The Kattakath write guard asks before `drive_create_file` with a parent (C10), and headless runs
refuse every ask. **Shipped** in kattakath-workspace 3.7.0 (kattakath/skills `b8d3649`):

- C10 stays silent only when EVERY parent of a `drive_create_file` call exactly equals an id in
  `$KATTAKATH_WS_TRUSTED_PARENTS`.
- The allowlist holds **exactly one id: the `strategy/` outbox folder**, set in `.envrc.local`.
  `weekly-strategy.sh` exports it, because hooks read the process environment.
- **Adding a second trusted parent needs an operator decision.**
- Measured 2026-11-29 through the guard's own `decide()` on real hook payloads: with the
  variable set, `strategy/` is silent, while a role folder and a dated subfolder still ask;
  unset, every case asks. The `.docx`/base64 denial (native-doc-guard) is unaffected.

### 3.3 Dedup of Tasks: by a stable key

- Each task's notes end with `Key: <company>/<role>#<field>`.
- Before creating one, the run lists the "Job Search" task list and skips any task whose notes
  already carry that key, open or completed.
- It never deletes a task (that would be C1, an ask).

### 3.4 The runner contract (`scripts/weekly-strategy.sh`)

- **Environment:** it sources `<repo>/.envrc.local` itself, so nix-config holds no environment
  values and no folder id. `KATTAKATH_WS_TRUSTED_PARENTS` lives in `.envrc.local` too.
- **Mode:** the first Monday of the month runs the full team; other Mondays run lite
  (`--full` / `--lite` override it). `--dry-run` runs only the preflight.
- **Exit codes:**
  - 0: published.
  - 1: preflight failed (Drive, `claude`, `nix`, Ollama, `evidence.sh`, the trusted-parents
    variable, the connector).
  - 2: the run or the gate failed.
  - 3: a Drive write was refused.
- **Permissions:** `claude -p --permission-mode bypassPermissions`. Hooks still run, so the
  Kattakath write guard still refuses any untrusted write, and the deny rules still apply.
- **Heartbeat:** none in the script. nix-config's runitor wrapper is the only pinger (§ 3.1 step 5),
  so the ping key never reaches this repo, argv or the log.

### 3.5 The headless Workspace route: `.mcp.json`'s `kws-headless` (2026-12-21)

The claude.ai connector does not load in this job: connectors load "only when your active
authentication method is a claude.ai subscription login" (code.claude.com/docs/en/mcp), and
the job runs on a `claude setup-token` credential. So the run reaches the SAME portal
(`https://mcp.kattakath.com/mcp`) as a plain HTTP server under Claude Code's own OAuth.

- **Where it is declared:** `.mcp.json` (project scope, URL only) and `enabledMcpjsonServers`
  in the generated `.claude/settings.json` (`flake.nix`). The approval counts only in a
  trusted checkout, which the main checkout is.
- **The grant:** one interactive `claude mcp login kws-headless` in this checkout. Claude Code
  keeps the token in the Keychain and refreshes it in `-p`. The portal's grant lasts **336 h**,
  then a browser re-login is needed (about every second Monday).
- **When it lapses:** step 0 prints `RESULT: FAIL connector`. The script exits 1 with ONE fixed
  line, the heartbeat's `/fail` reason: `FAIL [connector] … run claude mcp login kws-headless …`.
- **Guards still bind:** the kattakath-workspace plugin's hooks match `^mcp__.+__<tool>$`, so the
  write guard (C10 trusted parents) and the native-Doc guard cover `mcp__kws-headless__*`.
  `foreign-guard` keys on google|gmail|gdrive in the server name, so it does not treat this
  server as foreign.
- **Rejected:** going direct to Google's MCP servers with a minted token (loses the portal's
  allowlist and logging); an API key (connectors never load under one either); the plugin's own
  copy of the server (`deniedMcpServers` in nix-config denies it by name).

## 4. The nix-config spec

- **Agent:** `launchd.user.agents.agentic-jobseek-weekly` runs
  `scripts/weekly-strategy.sh`, with `StartCalendarInterval` Weekday 1, Hour 7, Minute 0
  (local time).
- **Environment:** the same `.envrc.local` values the shell uses (Drive dir, master URL, DB secret
  name), plus `KATTAKATH_WS_TRUSTED_PARENTS`, all from `.envrc.local`, which the script sources.
  The launchd unit passes PATH only, no values (nix-config `db105bc6`).
- **Logs:** to a Drive-hosted run-log folder, not `~/.local/state` (global rule: run logs with
  figures go to Drive).
- **Missed runs:** `RunAtLoad` false. A sleeping Mac runs it on wake, since launchd coalesces
  missed calendar intervals.

## 5. Rejected alternatives

| Option | Why it lost |
|---|---|
| **A cloud `/schedule` routine** | Measured above: no Drive mount, no Keychain and no Ollama. ADR-0006 needed an Apps Script drop and a separate embedder just to *propose* evidence, and this run also reads every `status.md`. |
| **The full nine-agent team every week** | About 1.6M tokens a week for a market and positioning picture that changes monthly. Lite weekly plus a full monthly run keeps the red team where it pays. |
| **Writing the Apply List into My Drive root to dodge C10** | Splits the one home of the Apply List and leaves a manual move every week. |
| **A Gmail draft as the only output** | The operator's rule makes the Apply List a native Doc; an email is a summary of it, not a copy. |

### 5.1 Re-evaluated 2026-12-29: the cloud routine is still rejected

On 2026-12-29 the operator asked again to move the run to a cloud routine. The ties were
re-checked against the code, and the operator chose to **keep launchd** and record why.

| Tie | Where | Why it blocks the cloud |
|---|---|---|
| Drive files read by path | `scripts/strategy-check.py:56` (`evidence/*.jsonl`), the workflow and `job-strategy` SKILL (every `status.md`, `posting.md`, `profile.md`) | A connector read per file, or a mirror at run start: a second copy (**one source**) |
| Neon via the Keychain, plus the re-sync | `scripts/evidence.sh` syncs on drift from the Drive files | The cloud can't sync, so a drifted cache STOPs (`rules/evidence-gate.md`) |
| Ollama query embeddings | `scripts/embed.py` | Retrieval would switch to fastembed, which `evidence-search.sql` scores were never measured on (ADR-0004) |
| Guard plugins | house-style's `drive_create_file` gate and kattakath-workspace's C10 / native-Doc guards are **user-scope** plugins | They would not load in the routine, so a headless Doc publish runs unguarded |
| The heartbeat | runitor holds the fleet's one ping key, from the Keychain | The cloud would need a second copy of the key as an env secret |
| The connector | `.mcp.json`'s `kws-headless` (§ 3.5) | The only tie the cloud removes (the claude.ai connector loads natively there) |

- **Rejected again:** the full port (multi-day: a Drive mirror, a cloud Neon secret,
  fastembed, plugins declared in repo settings, a second ping-key copy).
- **What would reopen it:** the guard plugins loading in routines, plus a Drive-backed
  filesystem in the cloud environment. Without both, the move costs a second copy of the data
  and an unguarded publish.

## 6. Weakest assumptions

- That the Workflow tool runs inside a headless `claude -p` session. The first dry run settles it;
  the fallback is to run the five agents through the Agent tool in the same order.

That the 336 h grant is absolute, not sliding. The Cloudflare docs do not say. Measured
2026-12-21: the claude.ai connector is absent under the setup-token, so § 3.5 replaced it.
**Watched in code, not by a date:** `scripts/kws-login.sh` signs in and records the login time.
Then every weekly run logs one `GRANT:` line (`scripts/grant-age.py`) with the grant's age and
the connector's outcome. The first run past 336 h settles it: `SLIDING` (still works),
`ABSOLUTE` (fails) or `SHORTER` (failed earlier). The current grant's record was seeded
2026-12-29 as `2026-12-21T00:00:00Z` (the measured date; the hour is unknown), so its ages run up
to 24 h high. A verdict within 24 h of 336 h is provisional until the next record, which
`kws-login.sh` writes with an exact time.
