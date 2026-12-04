# ADR-0011: Job Bank as a DISCOVER source (2026-12-04)

## Status

Accepted (operator yes, 2026-12-04). `scripts/jobbank-feed.py` is sourcer step 2d.

## Context

The operator keeps an active Job Match profile on Job Bank (jobbank.gc.ca), the
Government of Canada board. **Job Match only matches "verified" postings.** These are the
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
| One retry with a 60 s timeout | The search is slow at times. Measured 2026-12-04: two NOCs timed out at 30 s and passed on retry. |

The test is `scripts/test/jobbank-feed-test.py`, on fabricated pages, in the project gate.
Each of three mutants fails it:
- no marker check;
- no location echo;
- a loose marker regex.

## Measured (2026-12-04, three NOCs, 50 km)

- **187 rows**, of which **43 are verified**.
- Per NOC, the verified count equals Job Bank's facet: **12, 16, 15**.
- Runtime is about 1–2 minutes at the crawl delay.

## Rejected

| Option | Why it lost (checked at the source, 2026-12-04) |
|---|---|
| **Job Bank Atom feed** (`/jobsearch/feed/jobSearchRSSfeed`) | It is official and free, but the window is about 3 days. For one NOC it returned 32 rows dated 2026-12-02 to 2026-12-04, against 522 on the search page. With `fsrc=16` it returned 2 verified rows, against 16. A weekly sweep would miss most verified postings. |
| **open.canada.ca "Job Postings Advertised on Canada's National Job Bank Website"** ([dataset](https://open.canada.ca/data/en/dataset/ea639e28-c0fc-48bf-b5dd-b8899bd43072)) | It is official and open (OGL-Canada), but monthly (`frequency: P1M`). The newest file is 2026-11, published 2026-12-03. A row can be about five weeks old before it appears: a labour-market record, not a live posting list. |
| **Apify Job Bank actors** (aurelix, automation-lab, memo23, harpoon and others) | They are third-party and paid, and they read the same public pages or the same monthly CSV. Wiring one brings ADR-0010's pin-and-cost-cap regime and a share of its hard $1/week cap, for no data the free HTML search lacks. |
| **jobspy** | It has no Job Bank site. |

**Weakest assumption:** the HTML markup (`article-<id>`, `noctitle`, the source icon class)
stays stable. The marker and facet guards turn a change into a loud FAILED, never a silent zero.
