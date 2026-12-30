# ADR-0011: Job Bank as a DISCOVER source (2026-12-04)

## Status

Accepted (operator yes, 2026-12-04). `scripts/jobbank-feed.py` is sourcer step 2d. Job Bank's terms of use forbid automated access; the operator accepted that risk (option C, § Access).

## Context

Job Bank (jobbank.gc.ca) is the Government of Canada board. Its Job Match service pairs a
job seeker's profile with postings, and **Job Match only matches "verified" postings.** These are the
postings a registered employer submits on Job Bank itself. Job Bank also copies postings from
external boards. Those copies never match, and jobspy and the Indeed connector already sweep
their originals ([Job Bank help, qaid=28](https://www.jobbank.gc.ca/support/question?qaid=28&tid=8)).
The sweep therefore needs two things:
- every verified posting for the profile's occupation codes (NOC, National Occupational
  Classification) near the target location;
- each row flagged as verified or not.

The NOC codes, the location and the radius are data. They live in Drive
`discovery/searches.md`; the script takes them as arguments.

## Decision

Parse the public HTML search (`/jobsearch/jobsearch`) with stdlib only. Run two passes per NOC,
newest first:

| Pass | Filter | Stops at |
|---|---|---|
| **verified** | `fsrc=16`, the "Verified jobs" source filter | the last page (`--max-pages`), whatever the age |
| **all** | no source filter | the first posting older than `--days` |

**What makes a row verified:** it carries the Job Bank source marker (`job-source-icon-16`
or `postedonJB`).

## Guards

Each guard reports `FAILED board: jobbank NOC <n>` and lets the other NOCs continue.

| Guard | Catches |
|---|---|
| The page title must echo `<location> within <km> km` | A location Job Bank cannot resolve. It widens silently to "various locations": measured, a "City, PR" string gave 68 results nation-wide. |
| Every verified-pass row carries the marker | A markup change that would otherwise read as "0 verified" |
| The verified rows equal the page's own "Verified jobs N" facet | A pagination or parse loss |
| A 5 s gap between requests | Job Bank's `robots.txt` `Crawl-delay: 5` |
| Two retries with backoff (30 s, then 90 s, jittered 0.5-1.5x), each with a 60 s timeout | The search fails in spells. Measured: 2026-12-04 two NOCs timed out; 12-22 one 500; 12-29 all three NOCs returned 500/503 through the old single 5-15 s retry, and a probe 2 h later returned 200. Pattern: exponential backoff with jitter (AWS Architecture Blog). Rejected: more retries (a long outage still ends in the same `FAILED board:` line, only later). |

The test is `scripts/test/jobbank-feed-test.py`, on fabricated pages, in the project gate.
Each of three mutants fails it:
- no marker check;
- no location echo;
- a loose marker regex.

## Access: terms of use, robots.txt and the operator's decision (2026-12-04)

**Job Bank's terms forbid automated access.** From the Job Seeker Terms of Use
(<https://www.jobbank.gc.ca/termsofuseseeker>, § "User registration", page modified 2026-09-24),
verbatim:

> "Job Bank prohibits the use of any script, robot, spider, Web crawler, screen scraper,
> automated query program, artificial intelligence or other automated device, software, or
> process to access its services or otherwise interfere in any way with its operations and
> infrastructure."

- **robots.txt (re-checked 2026-12-04):** `User-agent: *` and `Crawl-delay: 5`, with no
  `Disallow`. The terms are stricter than robots.txt, and the operator accepted them.
- **Found after landing.** The clause came to light after this ADR first landed (04730cc). By
  then one job-strategy run and two test sweeps had already called the search.

| Option | What it meant |
|---|---|
| A | Retire the script and sourcer step 2d. Use Job Match's own email alerts (via the Gmail intake) and the licensed monthly open-data CSV. |
| B | Disable step 2d in the unattended weekly run; keep the script for manual use. |
| C | Keep the script and step 2d running, with the risk accepted. |

**Decision: the operator accepted the risk (C), 2026-12-04.** This records the operator's
decision, not a recommendation from this ADR. The account-side details behind it are in the
2026-12-04 `discover-measurements` run log in Drive.

**Hardening that came with the decision** (`scripts/jobbank-feed.py`, tested in
`scripts/test/jobbank-feed-test.py`):
- **User-Agent:** an honest, generic client name
  (`agentic-jobseek-jobbank-feed/1.1 …`), not a spoofed browser string. It carries no person,
  email or repo owner.
- **Gaps:** jittered with Scrapy's `RANDOMIZE_DOWNLOAD_DELAY` convention, 0.5–1.5× a base
  of 2 × Crawl-delay. That gives 5–15 s, never below `Crawl-delay: 5`. A sweep is about 24 GETs,
  so it takes about 4 minutes.
- **Stop on challenge:** HTTP 403 or 429, or a captcha or challenge page, stops the whole
  sweep at once, with no retry and no next NOC. It prints the partial rows and a
  `BLOCKED board:` line and exits **3**. Only a timeout or a 5xx is retried (twice, with backoff); after the third failure that NOC
  prints a `FAILED board:` line and the sweep goes on, which never fails the stage.

## Measured (2026-12-04, three NOCs, 50 km)

- **187 rows**, of which **43 are verified**.
- Per NOC, the verified count equals Job Bank's facet: **12, 16, 15**.
- Runtime is about 1–2 minutes at the crawl delay.

## Leads: Job Bank mail is a lead, not an alert (2026-12-04)

- **The trigger.** Job Match can email a job seeker when an employer sends an invitation to
  apply or when a posting matches the résumé.
- **Why these mails are leads.** The sweep shows postings; it cannot show which employer sent an
  invitation. So the sourcer's Gmail intake (step 3b) classes these mails as **leads**:
  `jobbank:invitation` is the highest-priority row and is never dropped by a floor;
  `jobbank:match` is the other.
- **What the intake extracts:** employer, title, URL, NOC and the invitation code.
- **Sender (2026-12-04).**
  - Job Bank mail comes from `no-reply-jobbank-ei@esdc-edsc.gc.ca`, lands in **Promotions**, and
    matches none of the intake's keywords. `jobbank.gc.ca` sends nothing.
  - So the intake query adds `from:esdc-edsc.gc.ca`.
- **Query widening, measured over 30 days of mail:**
  - The old keyword query missed one lead, a recruiter's interview-scheduling follow-up.
  - Adding `interview` catches it, at the cost of a few non-lead threads.
  - No other term had a measured miss behind it, so none was added.
  - The counts are in the 2026-12-04 `discover-measurements` run log in Drive.

## Rejected

| Option | Why it lost (checked at the source, 2026-12-04) |
|---|---|
| **Job Bank Atom feed** (`/jobsearch/feed/jobSearchRSSfeed`) | It is official and free, but the window is about 3 days. For one NOC it returned 32 rows dated 2026-12-02 to 2026-12-04, against 522 on the search page. With `fsrc=16` it returned 2 verified rows, against 16. A weekly sweep would miss most verified postings. |
| **open.canada.ca "Job Postings Advertised on Canada's National Job Bank Website"** ([dataset](https://open.canada.ca/data/en/dataset/ea639e28-c0fc-48bf-b5dd-b8899bd43072)) | It is official and open (OGL-Canada), but monthly (`frequency: P1M`). The newest file is 2026-11, published 2026-12-03. A row can be about five weeks old before it appears: a labour-market record, not a live posting list. |
| **Apify Job Bank actors** (aurelix, automation-lab, memo23, harpoon and others) | They are third-party and paid, and they read the same public pages or the same monthly CSV. Wiring one brings ADR-0010's pin-and-cost-cap regime and a share of its hard $1/week cap, for no data the free HTML search lacks. |
| **jobspy** | It has no Job Bank site. |
| **A port to the fleet's scrape-harness** (weighed by the operator, 2026-12-04) | Rejected for now. A sweep is about 24 GETs. The harness's per-run Touch ID would break the unattended Monday sweep (ADR-0009), and a stdlib parser with the politeness above covers this volume. **Revisit when** the sweep needs detail-page fetching, kept history, or more boards behind the same politeness layer. |

**Weakest assumption:** the HTML markup (`article-<id>`, `noctitle`, the source icon class)
stays stable. The marker and facet guards turn a change into a loud FAILED, never a silent zero.
