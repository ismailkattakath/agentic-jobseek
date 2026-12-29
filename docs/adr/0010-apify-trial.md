# ADR-0010: Apify Actors trial for sourcing (2026-11-29)

## Status

Trial done. Glassdoor is rejected; LinkedIn search stays opt-in per role.

**Superseded in part, 2026-12-29 (operator, by click-to-select; fleet row d3b-01):** the ATS jobs
index no longer runs through the claude.ai connector or `scripts/ats-index-call.py` (retired). It is
the nix-apify profile `actors/ats-jobs-index.toml`, pulled each Thursday by
`scripts/career-sites-pull.py --source ats-jobs-index` under the ONE `harness.toml` budget and ledger
it shares with career sites (ADR-0013 § Amendment). **The build and prices now have one home: the lock,
`actors/ats-jobs-index.lock.json`**, which `jobseek-apify profile check` re-reads for drift. The § 1
table below is the dated 2026-11-29 measurement, kept as history. On 2026-12-29 the live Actor was
build 1.0.22 at $0.005 a job (price tier MAX), so the operator kept the $1.00 cap and cut the run to
199 jobs ($0.99505 projected).

## Context

The operator approved a small paid trial of three community Apify Actors (cap USD 2), each run
through the claude.ai Apify connector. One could be wired into the Monday run only if it beats
the free sources on measured results. The free sources are jobspy, the watchlist feed
(`scripts/watchlist-feed.py`) and the recruiter-email intake.

## 1. Vetting and pins (checked at the source, 2026-11-29)

| Actor | Build used | Pricing (free tier) | Not deprecated | Users |
|---|---|---|---|---|
| `jtpalms/ats-jobs-index` | 1.0.20 (`n545Uc9XHRd1McBVL`) | $0.003 per job returned | yes | 187 |
| `bebity/glassdoor-jobs-scraper` | 0.1.69 (`lgmbqXGwsBdC9jT45`, log v0.3.5) | $0.0004 per job, +$0.001 per salary benchmark | yes | 3,916 |
| `harvestapi/linkedin-profile-search` | 0.0.310 (`2GuxfrtoAVTWuoT39`) | $0.10 per search page | yes | 60,480 |

Any wiring pins the build number above (`callOptions.build`), never `latest`. A bump is
measured again before it is adopted (global motto, **look first**: own the pin).

## 2. Measured results

| Actor | Runs | Charged (usageTotalUsd) | Result |
|---|---|---|---|
| ATS jobs index | 1 | $0.01205 | 4 jobs out of 66,887 scanned; 2 passed the deal-breakers; **1 new** that jobspy and the watchlist missed (a fintech one was also on jobspy via Indeed); all 4 URLs live (HTTP 200) and posted within 7 days |
| Glassdoor + pay | 3 | $0.00015 | **FAILED upstream**: `auth-failed: cookie service returned 502` in the Actor's own cookie provider, every run, with or without a location. No roles, no benchmarks |
| LinkedIn profile search | 4 | $0.40000 | 2 companies searched: 2 relevant people at one, 0 at the other (the search returned other companies); no public email. Who and where live in the Drive run log, never in this repo. 2 runs charged $0.10 each with 0 items: the first query was too fuzzy (43M matches), and a $0.15 cap left no room for a page |
| **Total** | 8 | **$0.4122** | cap $2.00 |

## 3. Decision

- **ATS jobs index: candidate for the weekly run.** It costs about $0.01 a week and found 1
  qualifying role that the free sources missed. It also covers Workable, Recruitee, Gem and others
  that the watchlist feed cannot. It needs the operator's yes.
- **Glassdoor: rejected for now.** Broken upstream; nothing was measured. Re-trial only after the
  author fixes the cookie service. The comp benchmarks stay with market-intel's cited sources.
- **LinkedIn profile search: opt-in per role, off by default.** It costs $0.10 a search and its
  precision is poor without a company filter. Use it only on the operator's request for a named
  outreach draft. At most name, title and profile URL are kept, never in the repo. Never guess an
  email.

## 4. Rejected alternatives

- **Wiring all three.** Two of them showed no measured win.
- **The Glassdoor Actor with residential proxies.** The failure is in the author's cookie service,
  not in proxies.
- **A self-hosted ATS crawl.** The watchlist feed already covers the three public APIs we target;
  the index adds breadth at about $0.01 a week.

**Weakest assumption:** a single 7-day sample (1 new role) is too small to prove the index's value.
Four weekly runs would settle it.
