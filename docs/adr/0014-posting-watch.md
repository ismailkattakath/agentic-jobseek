# ADR-0014 — Watching an apply page that is down: a Claude-free daily script under launchd

- **Status:** accepted 2026-12-30 (operator's pick, in the project session).
- **Scope:** a role that is ready to apply but whose applicant-tracking portal does not load.

## 1. Problem

A role can be "ready to apply" while its portal is down (on 2026-12-30 one portal's host had a
CNAME chain ending in no A record). Checking it by hand each day is a loop with no watcher
(global § Motto, **exceptions only**). The operator wants one notice when the page loads, and
silence until then.

## 2. Decision

`scripts/posting-watch.py`, run once a day by a Home Manager launchd agent declared in
kattakath/nix-config, the same lane as the Thursday career-sites pull (ADR-0013) and the Monday
run (ADR-0009).

- **Opt-in data, in Drive:** a role folder holds `watch.json` (`url`, `until`, `expect`, a regex
  the live posting contains), and an optional `note`: a line added to the Task's notes when the
  page is `open` (what to do on the live posting; left out on `changed`). No URL, company, date or
  note is in this repo (`rules/no-data-here.md`).
- **States:** `down` (DNS, connection, timeout, 5xx), `blocked` (403/429 or a challenge page,
  never bypassed), `open` (200 and `expect` matches), `changed` (200 without it, 404/410, or a
  redirect to another path). Success is never DNS alone: a CNAME with no address is still down.
- **Notify once:** on `open` or `changed`, a macOS notification and one Google Task in "Job
  Search" through the headless Workspace route (ADR-0009 § 3.5), deduped by
  `Key: <company>/<role>#portal`; then `watch.state.json` beside the watch stops it. Claude runs
  only on that state change, never on a quiet day.
- **Expiry is data:** after `until` the watch is skipped. The unit itself is dateless.
- **Exit codes** (the unit's contract): 0 every run that completed, "still down" included; 1 a
  broken preflight (no Drive dir, a bad `watch.json`); 2 usage; 3 the Task step failed (no state
  written, so the next day retries). runitor pings fail only on a non-zero exit.

## 3. The nix-config side (landed there as 9634ee4e, activated 2026-12-30)

- **Agent:** `launchd.agents.jobseek-posting-watch`, `StartCalendarInterval` daily 09:00 local,
  `RunAtLoad` false (a sleeping Mac runs it on wake). Log: `~/Library/Logs/jobseek-posting-watch.log`.
- **Command:** `<checkout>/scripts/posting-watch.py`, no arguments, from the MAIN checkout: a
  landed change reaches the agent only after that checkout is pulled. PATH reaches `python3`,
  `osascript` and `claude`.
- **Token:** `CLAUDE_CODE_OAUTH_TOKEN` through `secret exec`, as `jobseek-weekly` has it; used
  only when a page changes state.
- **No heartbeat** (operator's change there): healthchecks.io's free plan was at its 20-check
  cap. The agent is in nix-config's `unwatchedAgents` (`modules/parts/checks.nix`), so Grafana's
  `fleet-home-agent-failed` alert catches exits 1, 2 and 3. The gap: a run that never starts
  goes unseen.

## 4. Rejected alternatives

| Option | Why it lost |
|---|---|
| A claude.ai cloud scheduled task | ADR-0009 already rejected a cloud routine for this repo's unattended runs; a cloud resolver can disagree with the operator's own DNS; it pays for an agent turn every quiet day |
| A check inside the Monday run | No new scheduler, but weekly: a portal that opens on a Tuesday is found 6 days late |
| Probing by hand | The loop this ADR closes |

## 5. Weakest assumption

`expect` is a string the live posting page contains. A portal that renders the posting only with
JavaScript returns a shell page without it and reads as `changed`: one false notice, never a
silent miss. The first real `open` settles it.
