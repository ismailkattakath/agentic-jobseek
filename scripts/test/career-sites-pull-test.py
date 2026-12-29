#!/usr/bin/env python3
"""Tests for scripts/career-sites-pull.py against a stub jobseek-apify CLI that records its argv.

No network, no Apify, no token: the stub answers `plan`, `profile check` and `refresh` from a
scenario file. Every company, title and place below is fabricated (Acme Corp, Globex, Springfield).
The clock and the CLI are parameters of main(), set only here, so no flag or environment variable
can move the start date (NOT_BEFORE) in the real script.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import stat
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else ROOT / "scripts" / "career-sites-pull.py"
)
spec = importlib.util.spec_from_file_location("career_sites_pull", SCRIPT)
assert spec and spec.loader
csp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(csp)

STUB = r"""
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a") as f:
    f.write(json.dumps({"argv": args, "token": os.environ.get("STUB_TOKEN") == "1",
                        "state": os.environ.get("JOBSEEK_APIFY_STATE")}) + "\n")
sc_path = Path(os.environ["STUB_SCENARIO"])
sc = json.loads(sc_path.read_text())
if args[0] == "plan":
    if sc.get("plan_rc", 0):
        print("refused", file=sys.stderr); sys.exit(sc["plan_rc"])
    print(json.dumps({"slug": args[1], "plan_hash": "h" * 64, "limit": 20, "projected_usd": 0.25,
                      "cap_usd": 0.25, "plan_file": "/x"}))
    sys.exit(0)
if args[:2] == ["profile", "check"]:
    sys.exit(sc.get("check_rc", 0))
if args[0] == "refresh":
    r = sc["refresh"].pop(0)
    sc_path.write_text(json.dumps(sc))
    if r["rc"]:
        print(f"stub refusal {r['rc']}", file=sys.stderr); sys.exit(r["rc"])
    data = Path(os.environ["JOBSEEK_APIFY_DATA"])
    raw = data / "raw" / "career-sites" / f"{r['run_id']}.jsonl"
    rec = data / "records" / "job.v1" / "career-sites" / f"{r['run_id']}.jsonl"
    raw.parent.mkdir(parents=True, exist_ok=True); rec.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text("".join("{}\n" for _ in range(r["fetched"])))
    # the sidecar as nix-apify's normalize.write_run_context writes it: `finished_at`, never `finishedAt`
    (raw.parent / f"{r['run_id']}.run.json").write_text(json.dumps({"id": r["run_id"], "finished_at": r["finishedAt"],
                                                                     "act_id": None, "build_number": "0.0.85"}))
    rec.write_text("".join(json.dumps(j) + "\n" for j in r["records"]))
    print(json.dumps({"slug": "career-sites", "run_id": r["run_id"], "reused": r.get("reused", False),
                      "charged_usd": r.get("charged_usd", 0.25), "unsettled": r.get("unsettled", False),
                      "projected_usd": 0.25, "fetched": r["fetched"], "kept": len(r["records"]),
                      "rejected": 0, "raw": str(raw), "records": str(rec)}, sort_keys=True))
    sys.exit(0)
sys.exit(2)
"""

SEARCH = {
    "titles": ["Widget Engineer"],
    "titles_exclude": ["co-op", "intern"],
    "locations": ["Springfield"],
    "employment_types": ["FULL_TIME", "CONTRACTOR"],
    "experience": ["5-10", "10+"],
    "limit": 20,
}


def job(
    i, company="Acme Corp", slug: str | None = "acme-corp", title="Widget Engineer"
):
    return {
        "id": f"j{i}",
        "title": title,
        "company": company,
        "company_slug": slug,
        "url": f"https://x/{i}",
        "locations": ["Springfield"],
        "employment_type": ["FULL_TIME"],
        "experience": "5-10",
        "arrangement": None,
        "salary_min": None,
        "salary_max": None,
        "salary_currency": None,
        "posted": None,
        "indexed": None,
        "source": "workday",
    }


def at(s):
    return lambda: datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


class Env:
    def __init__(self, search=SEARCH):
        self.t = Path(tempfile.mkdtemp())
        self.drive = self.t / "drive"
        self.out = self.drive / "discovery" / "career-sites"
        self.out.mkdir(parents=True)
        if search is not None:
            (self.out / "search.json").write_text(json.dumps(search))
        (self.t / "stub.py").write_text(STUB)
        self.log = self.t / "argv.jsonl"
        self.scenario = self.t / "scenario.json"
        self.scenario.write_text("{}")
        self.env = {
            "JOBSEEK_DRIVE_DIR": str(self.drive),
            "JOBSEEK_APIFY_DATA": str(self.t / "apify-data"),
            "JOBSEEK_APIFY_STATE": str(self.t / "apify-state"),
            "STUB_LOG": str(self.log),
            "STUB_SCENARIO": str(self.scenario),
        }

    def set(self, **sc):
        self.scenario.write_text(json.dumps(sc))

    def calls(self):
        if not self.log.exists():
            return []
        return [json.loads(x) for x in self.log.read_text().splitlines()]

    def run(self, now, argv=(), extra_env=None):
        saved = dict(os.environ)
        for k in [k for k in os.environ if k.startswith(("JOBSEEK_", "STUB_"))]:
            del os.environ[k]
        os.environ.update(self.env)
        os.environ.update(extra_env or {})
        err = io.StringIO()
        try:
            with (
                contextlib.redirect_stderr(err),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                rc = csp.main(
                    list(argv),
                    now=now,
                    cli_prefix=[sys.executable, "-I", str(self.t / "stub.py")],
                    token_prefix=["env", "STUB_TOKEN=1"],
                    envrc=None,
                )
        except SystemExit as e:
            rc = e.code
        finally:
            os.environ.clear()
            os.environ.update(saved)
        self.stderr = err.getvalue()
        return rc

    def weekly(self, d):
        p = self.out / f"{d}.json"
        return json.loads(p.read_text()) if p.exists() else None


def verbs(calls):
    return [
        " ".join(
            a for a in c["argv"] if not a.startswith(("--in", "{")) and "=" not in a
        )
        for c in calls
    ]


checks = {}

checks["NOT_BEFORE is 2027-01-07"] = csp.NOT_BEFORE == date(2027, 1, 7)

# 1. the last minute before the start date rehearses: plan + profile check, never refresh or run
e = Env()
e.set(refresh=[])
rc = e.run(at("2027-01-06T23:59:00"))
v = verbs(e.calls())
checks["2027-01-06T23:59Z rehearses, exit 0"] = rc == 0 and v == [
    "plan career-sites --json",
    "profile check career-sites",
]
checks["rehearse: profile check carries the token, plan does not"] = [
    c["token"] for c in e.calls()
] == [False, True]
checks["rehearse writes no weekly file"] = [p.name for p in e.out.iterdir()] == [
    "search.json"
]
plan_in = [a for a in e.calls()[0]["argv"] if a.startswith("titles=")]
checks["rehearse plans the real knobs (JSON-encoded)"] = plan_in == [
    'titles=["Widget Engineer"]'
]

# 2. no flag or environment variable lifts the date
e = Env()
e.set(
    refresh=[
        {
            "rc": 0,
            "run_id": "r1",
            "fetched": 1,
            "finishedAt": "2026-12-30T07:00:00Z",
            "records": [job(1)],
        }
    ]
)
rc = e.run(
    at("2026-12-30T07:00:00"),
    extra_env={
        "NOT_BEFORE": "2020-01-01",
        "JOBSEEK_NOT_BEFORE": "2020-01-01",
        "JOBSEEK_FORCE": "1",
        "CAREER_SITES_FORCE": "1",
    },
)
checks["env vars do not lift the date"] = rc == 0 and all(
    "refresh" not in x for x in verbs(e.calls())
)
rc_force = e.run(at("2026-12-30T07:00:00"), argv=["--force"])
rc_nb = e.run(at("2026-12-30T07:00:00"), argv=["--not-before", "2020-01-01"])
checks["no flag lifts the date (unknown flags exit 2)"] = (
    rc_force == 2 and rc_nb == 2 and all("refresh" not in x for x in verbs(e.calls()))
)
src = SCRIPT.read_text()
checks["NOT_BEFORE is read from no env var"] = "environ" not in "".join(
    ln for ln in src.splitlines() if "NOT_BEFORE" in ln
)

# 3. the start date pulls with --fresh and saves the weekly file
e = Env()
e.set(
    refresh=[
        {
            "rc": 0,
            "run_id": "r1",
            "fetched": 3,
            "finishedAt": "2027-01-07T00:05:00Z",
            "records": [
                job(1),
                job(2, "Globex", "globex"),
                job(3, "Initech", "initech"),
            ],
        }
    ]
)
rc = e.run(at("2027-01-07T00:00:00"))
w = e.weekly("2027-01-07")
checks["2027-01-07T00:00Z pulls with --fresh, exit 0"] = rc == 0 and verbs(
    e.calls()
) == ["refresh career-sites --fresh --json"]
checks["pull carries the token"] = e.calls()[0]["token"] is True
checks["weekly file has the contract keys"] = w is not None and {
    "date",
    "run_id",
    "charged_usd",
    "raw_rows",
    "truncated",
    "repeats_dropped",
    "jobs",
} <= set(w)
checks["weekly file counts"] = w and (
    w["raw_rows"],
    len(w["jobs"]),
    w["repeats_dropped"],
    w["truncated"],
) == (3, 3, 0, False)
checks["no temp file left"] = not [p for p in e.out.iterdir() if p.name.startswith(".")]

# 4. a rerun later the same ISO week is a no-op (exit 0, no CLI call)
n = len(e.calls())
rc = e.run(at("2027-01-10T23:00:00"))  # Sunday, same ISO week
checks["rerun same ISO week (Sunday): exit 0, no call"] = (
    rc == 0 and len(e.calls()) == n
)
# the next ISO week is a new pull, and drops last week's jobs
e.set(
    refresh=[
        {
            "rc": 0,
            "run_id": "r2",
            "fetched": 2,
            "finishedAt": "2027-01-14T07:01:00Z",
            "records": [job(1), job(9, "Hooli", "hooli")],
        }
    ]
)
rc = e.run(at("2027-01-14T07:00:00"))
w2 = e.weekly("2027-01-14")
checks["next week pulls and drops a repeat of an earlier weekly file"] = (
    rc == 0
    and w2
    and ([j["id"] for j in w2["jobs"]], w2["repeats_dropped"]) == (["j9"], 1)
)

# 5. paid run succeeded, then saving failed: the rerun recovers the rows for free
e = Env()
e.set(
    refresh=[
        {
            "rc": 0,
            "run_id": "r1",
            "fetched": 1,
            "finishedAt": "2027-01-07T07:01:00Z",
            "records": [job(1)],
        }
    ]
)
os.chmod(e.out, stat.S_IRUSR | stat.S_IXUSR)
rc = e.run(at("2027-01-07T07:00:00"))
os.chmod(e.out, stat.S_IRWXU)
checks["save failure: exit 2 with one FAIL [save] line"] = (
    rc == 2 and e.stderr.count("FAIL [save]") == 1
)
e.set(
    refresh=[
        {"rc": 3},
        {
            "rc": 0,
            "run_id": "r1",
            "reused": True,
            "fetched": 1,
            "finishedAt": "2027-01-07T07:01:00Z",
            "records": [job(1)],
        },
    ]
)
rc = e.run(at("2027-01-07T09:00:00"))
w = e.weekly("2027-01-07")
checks["recovery: --fresh refused, reuse accepted, saved, exit 0"] = (
    rc == 0
    and verbs(e.calls())[-2:]
    == ["refresh career-sites --fresh --json", "refresh career-sites --json"]
    and w
    and w["reused"]
    and len(w["jobs"]) == 1
)

# 6. search edited mid-week after a paid run: refused, no second charge
e = Env()
e.set(refresh=[{"rc": 3}, {"rc": 3}])
rc = e.run(at("2027-01-08T07:00:00"))
checks["edited search mid-week: exit 3, no file"] = (
    rc == 3 and e.weekly("2027-01-08") is None and "FAIL [pull]" in e.stderr
)

# 7. a reuse from an earlier week is never accepted
e = Env()
e.set(
    refresh=[
        {"rc": 3},
        {
            "rc": 0,
            "run_id": "r0",
            "reused": True,
            "fetched": 1,
            "finishedAt": "2027-01-03T23:59:00Z",
            "records": [job(1)],
        },
    ]
)
rc = e.run(at("2027-01-07T07:00:00"))  # 01-03 is a Sunday: the ISO week before
checks["reuse from last ISO week: exit 3, no file"] = (
    rc == 3 and e.weekly("2027-01-07") is None
)
e = Env()
e.set(
    refresh=[
        {"rc": 3},
        {
            "rc": 0,
            "run_id": "r5",
            "reused": False,
            "fetched": 1,
            "finishedAt": "2027-01-07T07:01:00Z",
            "records": [job(1)],
        },
    ]
)
checks["recovery that is not a reuse: exit 3"] = e.run(at("2027-01-07T07:00:00")) == 3

# 8. zero matching rows: a valid empty weekly file, exit 0
e = Env()
e.set(
    refresh=[
        {
            "rc": 0,
            "run_id": "r1",
            "fetched": 0,
            "finishedAt": "2027-01-07T07:01:00Z",
            "records": [],
        }
    ]
)
rc = e.run(at("2027-01-07T07:00:00"))
w = e.weekly("2027-01-07")
checks["zero rows: empty weekly file, exit 0"] = (
    rc == 0 and w and w["jobs"] == [] and w["raw_rows"] == 0 and not w["truncated"]
)

# 8b. rows fetched but none normalized: a broken profile, never a silent empty week
e = Env()
e.set(
    refresh=[
        {
            "rc": 0,
            "run_id": "r1",
            "fetched": 5,
            "finishedAt": "2027-01-07T07:01:00Z",
            "records": [],
        }
    ]
)
rc = e.run(at("2027-01-07T07:00:00"))
checks["fetched 5, normalized 0: exit 2, FAIL [normalize], no file"] = (
    rc == 2 and "FAIL [normalize]" in e.stderr and e.weekly("2027-01-07") is None
)

# 9. Drive not mounted: non-zero before any call
e = Env()
e.env["JOBSEEK_DRIVE_DIR"] = str(e.t / "not-mounted")
rc = e.run(at("2027-01-07T07:00:00"))
checks["Drive not mounted: exit 1, no CLI call"] = (
    rc == 1 and e.calls() == [] and "FAIL [drive]" in e.stderr
)
e = Env()
del e.env["JOBSEEK_DRIVE_DIR"]
checks["JOBSEEK_DRIVE_DIR unset: exit 1, no call"] = (
    e.run(at("2027-01-07T07:00:00")) == 1 and e.calls() == []
)
e = Env(search=None)
checks["search.json missing: exit 1, no call"] = (
    e.run(at("2027-01-07T07:00:00")) == 1 and e.calls() == []
)
e = Env(search={**SEARCH, "salary": 1})
checks["search.json unknown key: exit 1"] = (
    e.run(at("2027-01-07T07:00:00")) == 1 and e.calls() == []
)

# 10. repeats: slug missing falls back to the normalised company; same id dropped
e = Env()
recs = [
    job(1, "Acme Corp", None),
    job(2, "ACME Corp, Inc.", None, "Widget  engineer"),
    job(3, "Globex", "globex"),
    job(3, "Other", "other", "Different"),
    job(4, "Globex Canada", "globex"),
]
e.set(
    refresh=[
        {
            "rc": 0,
            "run_id": "r1",
            "fetched": 20,
            "finishedAt": "2027-01-07T07:01:00Z",
            "records": recs,
        }
    ]
)
rc = e.run(at("2027-01-07T07:00:00"))
w = e.weekly("2027-01-07")
checks["no slug: normalised company + title catches the repeat"] = w and "j2" not in [
    j["id"] for j in w["jobs"]
]
checks["same id dropped; same slug+title on two ATSes dropped"] = (
    w and [j["id"] for j in w["jobs"]] == ["j1", "j3"] and w["repeats_dropped"] == 3
)
checks["exactly 20 raw rows sets truncated"] = w and w["truncated"] is True

# 11. an unsettled charge is null with charge_unsettled, never a figure
e = Env()
e.set(
    refresh=[
        {
            "rc": 0,
            "run_id": "r1",
            "fetched": 1,
            "finishedAt": "2027-01-07T07:01:00Z",
            "records": [job(1)],
            "charged_usd": None,
            "unsettled": True,
        }
    ]
)
e.run(at("2027-01-07T07:00:00"))
w = e.weekly("2027-01-07")
checks["unsettled charge: null + charge_unsettled"] = (
    w and w["charged_usd"] is None and w["charge_unsettled"] is True
)

# 12. exit-code mapping: 3 is a cap; every other failure is 2; drift fails a rehearsal
for code in (1, 2, 4, 5, 6, 7):
    e = Env()
    e.set(refresh=[{"rc": code}])
    checks[f"refresh --fresh exit {code} -> 2, no retry"] = (
        e.run(at("2027-01-07T07:00:00")) == 2 and len(e.calls()) == 1
    )
e = Env()
e.set(check_rc=5)
checks["rehearse: profile check drift (5) -> 2"] = (
    e.run(at("2027-01-01T07:00:00")) == 2 and "FAIL [rehearse]" in e.stderr
)
e = Env()
e.set(plan_rc=3)
checks["rehearse: plan over cap (3) -> 3, no profile check"] = (
    e.run(at("2027-01-01T07:00:00")) == 3 and len(e.calls()) == 1
)
e = Env()
e.set(refresh=[])
checks["--rehearse after the date only rehearses"] = e.run(
    at("2027-02-04T07:00:00"), argv=["--rehearse"]
) == 0 and all("refresh" not in x for x in verbs(e.calls()))

# --- the second source: the ATS index under the SAME ledger (fleet row d3b-01) ---
ATS = {"countries": ["XX"]}


def ats_env(search=ATS):
    e = Env()
    ats = e.drive / "discovery" / "ats-jobs-index"
    ats.mkdir(parents=True)
    if search is not None:
        (ats / "search.json").write_text(json.dumps(search))
    return e, ats


e, ats = ats_env()
e.set()
rc = e.run(at("2027-01-01T07:00:00"), argv=["--source", "ats-jobs-index"])
checks["ats: rehearse plans + checks ats-jobs-index with its countries knob"] = (
    rc == 0
    and verbs(e.calls())
    == ["plan ats-jobs-index --json", "profile check ats-jobs-index"]
    and 'countries=["XX"]' in e.calls()[0]["argv"]
)
e, ats = ats_env(search=None)
checks["ats: search.json missing -> exit 1, no call"] = (
    e.run(at("2027-01-01T07:00:00"), argv=["--source", "ats-jobs-index"]) == 1
    and e.calls() == []
)
e, ats = ats_env(search={"countries": ["XX"], "titles": ["x"]})
checks["ats: a career-sites key (titles) is unknown here -> exit 1"] = (
    e.run(at("2027-01-01T07:00:00"), argv=["--source", "ats-jobs-index"]) == 1
)
e, ats = ats_env(search={"countries": []})
checks["ats: empty countries -> exit 1"] = (
    e.run(at("2027-01-01T07:00:00"), argv=["--source", "ats-jobs-index"]) == 1
)
# One ledger: with no override, BOTH sources hand nix-apify the career-sites state dir.
e, ats = ats_env()
e.set()
for k in ("JOBSEEK_APIFY_STATE", "JOBSEEK_APIFY_DATA"):
    e.env.pop(k)
e.run(at("2027-01-01T07:00:00"))
e.run(at("2027-01-01T07:00:00"), argv=["--source", "ats-jobs-index"])
states = {c["state"] for c in e.calls()}
checks["one ledger: both sources use discovery/career-sites/apify-state"] = states == {
    str(e.drive / "discovery" / "career-sites" / "apify-state")
}
e, ats = ats_env()
e.set(
    refresh=[
        {
            "rc": 0,
            "run_id": "r1",
            "fetched": 1,
            "records": [job(1)],
            "finishedAt": "2027-01-14T07:00:00Z",
        }
    ]
)
rc = e.run(at("2027-01-14T07:00:00"), argv=["--source", "ats-jobs-index"])
saved = ats / "2027-01-14.json"
checks[
    "ats: after the date, refresh ats-jobs-index; file lands in discovery/ats-jobs-index"
] = (
    rc == 0
    and verbs(e.calls()) == ["refresh ats-jobs-index --fresh --json"]
    and 'countries=["XX"]' in e.calls()[0]["argv"]
    and saved.exists()
    and not (e.out / "2027-01-14.json").exists()
)
e, ats = ats_env()
e.set(refresh=[{"rc": 3}, {"rc": 3}])
checks["ats: the shared ceiling refuses (3) -> exit 3"] = (
    e.run(at("2027-01-14T07:00:00"), argv=["--source", "ats-jobs-index"]) == 3
)

for k, ok in checks.items():
    print(f"{'ok  ' if ok else 'FAIL'} {k}")
print(
    f"career-sites-pull-test: {sum(bool(x) for x in checks.values())}/{len(checks)} passed"
)
sys.exit(0 if all(checks.values()) else 1)
