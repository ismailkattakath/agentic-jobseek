#!/usr/bin/env python3
"""ats-index-call.py --country CC [--country CC ...] [--max-jobs N] [--cap USD]

Builds the ONE weekly call to the Apify ATS jobs index (jtpalms/ats-jobs-index, ADR-0010) and
enforces the operator's HARD $1/week spend cap in code (2026-11-29):

  projected max = max_jobs × PRICE_PER_JOB + START_FEE_PER_GB × MEMORY_GB
  projected max > cap  ->  exit 1, nothing printed to run: the sourcer must not call the Actor.
  otherwise            ->  print the call as JSON: {actor, input, callOptions}, where
                           callOptions.maxTotalChargeUsd = cap, so Apify's server enforces it too.

The prices and the build are the ones pinned in ADR-0010 § 1 (checked at the source 2026-11-29).
A price or build change is a re-measure plus an operator decision, never an edit here alone.
The weekly run makes one call a week, so the per-run cap is the weekly cap.

--country is required: the target countries (ISO 3166-1 alpha-2) come from base/profile.md in
Drive, which the caller reads. Nothing about the target lives in this repo (job-strategy SKILL).
"""

import argparse
import json
import sys

ACTOR = "jtpalms/ats-jobs-index"
BUILD = "1.0.20"
PRICE_PER_JOB = 0.003  # USD, free tier, "Job returned" event
START_FEE_PER_GB = 0.00005  # USD, "Actor Start", one event per GB of memory
MEMORY_GB = 1  # the Actor's default run memory (1024 MB, measured on the trial run)
WEEKLY_CAP = 1.00  # USD, the operator's hard cap


def projected(max_jobs: int) -> float:
    return round(max_jobs * PRICE_PER_JOB + START_FEE_PER_GB * MEMORY_GB, 5)


def build_call(max_jobs: int, cap: float, countries: list[str]) -> dict:
    return {
        "actor": ACTOR,
        "input": {
            "timeRange": "7d",
            "keywords": [
                "ai",
                "ml",
                "machine learning",
                "llm*",
                "genai",
                "generative",
                "agentic",
                "agent*",
                "inference",
            ],
            "seniority": ["staff-principal"],
            "countries": countries,
            "postedWithinDays": 7,
            "includeDescription": False,
            "maxJobs": max_jobs,
        },
        "callOptions": {
            "build": BUILD,
            "maxTotalChargeUsd": cap,
            "memory": MEMORY_GB * 1024,
        },
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--country",
        action="append",
        required=True,
        help="a target country from profile.md (ISO alpha-2); repeat for several",
    )
    ap.add_argument("--max-jobs", type=int, default=300)
    ap.add_argument("--cap", type=float, default=WEEKLY_CAP)
    a = ap.parse_args(argv)
    if a.cap > WEEKLY_CAP:
        print(
            f"ats-index-call: REFUSED: cap ${a.cap:.2f} is above the operator's ${WEEKLY_CAP:.2f}/week"
        )
        return 1
    cost = projected(a.max_jobs)
    if cost > a.cap:
        print(
            f"ats-index-call: REFUSED: projected max ${cost:.5f} for {a.max_jobs} jobs is over the ${a.cap:.2f} cap"
        )
        return 1
    print(json.dumps(build_call(a.max_jobs, a.cap, a.country)))
    print(
        f"ats-index-call: OK projected max ${cost:.5f} <= cap ${a.cap:.2f}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
