#!/usr/bin/env python3
"""The weekly Apify pull: one capped Actor run per source through nix-apify, one weekly file each.

Usage: scripts/career-sites-pull.py [--source career-sites|ats-jobs-index] [--rehearse]

  No Claude in the fetch. Every Apify call, cap and ledger line belongs to nix-apify (the
  `jobseek-apify` CLI, harness.toml); this script only chooses the call, then de-duplicates and
  writes $JOBSEEK_DRIVE_DIR/discovery/<source>/<UTC date>.json (docs/adr/0013).
  The search knobs come from Drive (discovery/<source>/search.json). Both sources share ONE
  nix-apify ledger (discovery/career-sites/apify-state), so harness.toml's weekly ceiling covers
  their combined spend (docs/adr/0013 § Amendment, fleet row d3b-01). Run it once per source.
  It sources <repo>/.envrc.local itself, as weekly-strategy.sh does: launchd passes no environment.

  Before NOT_BEFORE (UTC date) it only rehearses: an offline `plan` and a read-only
  `profile check`, never `refresh` or `run`. No flag and no environment variable lifts that date.

  Exit 0 saved, already saved this ISO week, or rehearsed · 1 preflight · 2 pull or save failed ·
  3 refused by a cap. On failure, one `FAIL [stage] ...` line on stderr (the heartbeat's reason).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path

UTC = timezone.utc  # datetime.UTC needs Python 3.11; launchd may run the system python3
NOT_BEFORE = date(2027, 1, 7)
TOKEN_ITEM = "apify:api.apify.com:token"
REPO = Path(__file__).resolve().parent.parent
# search.json key -> knob (harness.toml [input] knobs). JSON-encoded on the command line: nix-apify
# parses a non-string knob as JSON against the locked input schema.
KNOBS = (
    "titles",
    "titles_exclude",
    "locations",
    "employment_types",
    "experience",
    "limit",
)
REQUIRED = ("titles", "locations")
DEFAULT_LIMIT = 20


class Source:
    """One nix-apify profile: its slug (= its Drive folder), its search keys and its default limit."""

    def __init__(self, slug: str, knobs: tuple, required: tuple, default_limit: int):
        self.slug, self.knobs, self.required = slug, knobs, required
        self.default_limit = default_limit


SOURCES = {
    "career-sites": Source("career-sites", KNOBS, REQUIRED, DEFAULT_LIMIT),
    # actors/ats-jobs-index.toml: 199 jobs fit its $1.00 per-run cap (operator, 2026-12-29)
    "ats-jobs-index": Source(
        "ats-jobs-index", ("countries", "limit"), ("countries",), 199
    ),
}
# The ONE ledger and data root for every source: a second state dir would be a second ledger,
# and the shared weekly ceiling would no longer see both profiles' spend.
LEDGER_DIR = "career-sites"
WEEKLY_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.json$")
LEGAL = {
    "inc",
    "ltd",
    "llc",
    "llp",
    "corp",
    "corporation",
    "limited",
    "co",
    "plc",
    "ulc",
    "lp",
}

OK, PREFLIGHT, PULL, CAP = 0, 1, 2, 3


class Fail(Exception):
    def __init__(self, code: int, stage: str, why: str):
        super().__init__(why)
        self.code, self.stage, self.why = code, stage, why


def _now() -> datetime:
    return datetime.now(UTC)


def source_envrc(path: Path) -> None:
    """Load KEY=VALUE from a shell file the way weekly-strategy.sh does (`. file`), values unseen."""
    if not path.is_file():
        return
    out = subprocess.run(
        ["bash", "-c", 'set -a; . "$1" >/dev/null 2>&1; env -0', "_", str(path)],
        capture_output=True,
        check=False,
    )
    if out.returncode != 0:
        raise Fail(PREFLIGHT, "env", f"sourcing {path} failed")
    for item in out.stdout.split(b"\0"):
        key, sep, value = item.decode("utf-8", "replace").partition("=")
        if sep and key.startswith(("JOBSEEK_", "APIFY_")) and key not in os.environ:
            os.environ[key] = value


def week_of(d: date) -> tuple[int, int]:
    iso = d.isocalendar()
    return iso[0], iso[1]


def norm(text: object) -> str:
    return " ".join(re.sub(r"[^0-9a-z]+", " ", str(text or "").casefold()).split())


def company_key(job: dict) -> str:
    slug = norm(job.get("company_slug"))
    if slug:
        return slug
    words = norm(job.get("company")).split()
    while words and words[-1] in LEGAL:
        words.pop()
    return " ".join(words)


def repeat_key(job: dict) -> tuple[str, str]:
    return company_key(job), norm(job.get("title"))


def load_search(path: Path, src: Source) -> dict:
    try:
        search = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Fail(PREFLIGHT, "search", f"{path.name} is missing") from None
    except (OSError, ValueError) as e:
        raise Fail(
            PREFLIGHT, "search", f"{path.name} is unreadable: {type(e).__name__}"
        ) from None
    if not isinstance(search, dict):
        raise Fail(PREFLIGHT, "search", f"{path.name} is not an object")
    unknown = sorted(set(search) - set(src.knobs))
    if unknown:
        raise Fail(
            PREFLIGHT, "search", f"{path.name}: unknown keys {', '.join(unknown)}"
        )
    missing = [k for k in src.required if not search.get(k)]
    if missing:
        raise Fail(PREFLIGHT, "search", f"{path.name}: empty {', '.join(missing)}")
    return search


def knob_args(search: dict, src: Source) -> list[str]:
    """The one `--in` list both the rehearsal's plan and the pull's refresh send."""
    args: list[str] = []
    for k in src.knobs:
        if k in search:
            args += ["--in", f"{k}={json.dumps(search[k], separators=(',', ':'))}"]
    return args


def earlier_weekly(out_dir: Path, today: date) -> list[Path]:
    return sorted(
        p
        for p in out_dir.iterdir()
        if (m := WEEKLY_RE.match(p.name)) and m.group(1) < today.isoformat()
    )


def saved_this_week(out_dir: Path, today: date) -> Path | None:
    for p in sorted(out_dir.iterdir()):
        m = WEEKLY_RE.match(p.name)
        if m and week_of(date.fromisoformat(m.group(1))) == week_of(today):
            return p
    return None


def seen_before(files: list[Path]) -> tuple[set[str], set[tuple[str, str]]]:
    ids: set[str] = set()
    keys: set[tuple[str, str]] = set()
    for p in files:
        try:
            jobs = json.loads(p.read_text(encoding="utf-8")).get("jobs", [])
        except (OSError, ValueError, AttributeError):
            raise Fail(
                PULL, "dedupe", f"earlier weekly file {p.name} is unreadable"
            ) from None
        for j in jobs:
            if j.get("id"):
                ids.add(str(j["id"]))
            keys.add(repeat_key(j))
    return ids, keys


def dedupe(
    jobs: list[dict], ids: set[str], keys: set[tuple[str, str]]
) -> tuple[list[dict], int]:
    kept: list[dict] = []
    dropped = 0
    for j in jobs:
        jid, key = str(j.get("id") or ""), repeat_key(j)
        if (jid and jid in ids) or key in keys:
            dropped += 1
            continue
        if jid:
            ids.add(jid)
        keys.add(key)
        kept.append(j)
    return kept, dropped


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_atomic(path: Path, doc: dict) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class Cli:
    """The jobseek-apify CLI, run from the checkout (its app finds harness.toml via git)."""

    def __init__(self, prefix: list[str], token_prefix: list[str], cwd: Path):
        self.prefix, self.token_prefix, self.cwd = prefix, token_prefix, cwd

    def __call__(self, args: list[str], *, token: bool) -> tuple[int, str]:
        argv = (self.token_prefix if token else []) + self.prefix + args
        try:
            p = subprocess.run(
                argv, cwd=self.cwd, capture_output=True, text=True, check=False
            )
        except OSError as e:
            raise Fail(
                PREFLIGHT, "cli", f"{argv[0]} cannot start: {type(e).__name__}"
            ) from None
        if p.returncode != 0 and p.stderr:
            # nix-apify's own message: counts, dollars and paths, never rows or a token
            sys.stderr.write(p.stderr if p.stderr.endswith("\n") else p.stderr + "\n")
        return p.returncode, p.stdout


def cli_fail(stage: str, rc: int, what: str) -> Fail:
    return Fail(
        CAP if rc == 3 else PULL,
        stage,
        f"{what} exited {rc}" + (" (cap refusal)" if rc == 3 else ""),
    )


def parse_json(stdout: str, stage: str) -> dict:
    try:
        return json.loads(stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise Fail(PULL, stage, "jobseek-apify printed no JSON summary") from None


def rehearse(cli: Cli, search: dict, src: Source) -> int:
    rc, out = cli(["plan", src.slug, *knob_args(search, src), "--json"], token=False)
    if rc != 0:
        raise cli_fail("rehearse", rc, "plan")
    plan = parse_json(out, "rehearse")
    rc, _ = cli(["profile", "check", src.slug], token=True)
    if rc != 0:
        raise cli_fail("rehearse", rc, "profile check")
    print(
        f"rehearsed {src.slug}: plan {plan.get('plan_hash')} limit {plan.get('limit')} "
        f"projected ${plan.get('projected_usd')} cap ${plan.get('cap_usd')}; profile check ok; nothing paid"
    )
    return OK


def finished_in_week(summary: dict, today: date) -> bool:
    # nix-apify's run-context sidecar (normalize.write_run_context): <run-id>.run.json beside the raw
    # rows, its finish time as `finished_at` (canonical UTC). It is never a field of refresh --json.
    ctx = Path(summary.get("raw", "")).with_suffix(".run.json")
    try:
        fin = json.loads(ctx.read_text(encoding="utf-8")).get("finished_at")
        when = (
            datetime.fromisoformat(str(fin).replace("Z", "+00:00"))
            .astimezone(UTC)
            .date()
        )
    except (OSError, ValueError, AttributeError, TypeError):
        return False
    return week_of(when) == week_of(today)


def pull(cli: Cli, search: dict, out_dir: Path, today: date, src: Source) -> int:
    base = ["refresh", src.slug, *knob_args(search, src)]
    rc, out = cli([*base, "--fresh", "--json"], token=True)
    if rc == 3:
        # refused by a cap: maybe this week's run already paid and saving failed. Recover it, free.
        rc, out = cli([*base, "--json"], token=True)
        if rc != 0:
            raise cli_fail("pull", rc, "refresh (recovery)")
        summary = parse_json(out, "pull")
        if not (summary.get("reused") and finished_in_week(summary, today)):
            raise Fail(
                CAP,
                "pull",
                "refused by a cap, and no paid run of this search finished this ISO week",
            )
    elif rc != 0:
        raise cli_fail("pull", rc, "refresh --fresh")
    else:
        summary = parse_json(out, "pull")

    try:
        jobs = read_jsonl(Path(summary["records"]))
    except (KeyError, OSError, ValueError):
        raise Fail(
            PULL, "records", "the run's records file is missing or unreadable"
        ) from None
    raw_rows = int(summary.get("fetched", 0))
    if raw_rows > 0 and not jobs:
        # every fetched row rejected by the map or the contract: a broken profile, not an empty week
        raise Fail(
            PULL,
            "normalize",
            f"{raw_rows} rows fetched, 0 normalized (see the run's rejects)",
        )
    ids, keys = seen_before(earlier_weekly(out_dir, today))
    kept, dropped = dedupe(jobs, ids, keys)
    limit = int(search.get("limit", src.default_limit))
    doc = {
        "date": today.isoformat(),
        "run_id": summary.get("run_id"),
        "reused": bool(summary.get("reused")),
        "charged_usd": summary.get("charged_usd"),
        "charge_unsettled": bool(summary.get("unsettled")),
        "raw_rows": raw_rows,
        "truncated": raw_rows >= limit,
        "repeats_dropped": dropped,
        "jobs": kept,
    }
    target = out_dir / f"{today.isoformat()}.json"
    try:
        write_atomic(target, doc)
    except OSError as e:
        raise Fail(
            PULL, "save", f"cannot write {target.name}: {type(e).__name__}"
        ) from None
    charged = "unsettled" if doc["charge_unsettled"] else f"${doc['charged_usd']}"
    print(
        f"saved: {target} · {len(kept)} jobs · {dropped} repeats dropped · raw {raw_rows}"
        f"{' (TRUNCATED)' if doc['truncated'] else ''} · charged {charged}"
        f"{' (reused)' if doc['reused'] else ''}"
    )
    return OK


def run(
    argv: list[str] | None = None,
    *,
    now: Callable[[], datetime] = _now,
    cli_prefix: list[str] | None = None,
    token_prefix: list[str] | None = None,
    envrc: Path | None = REPO / ".envrc.local",
) -> int:
    ap = argparse.ArgumentParser(
        description="The weekly Apify pull, one source per run (docs/adr/0013)."
    )
    ap.add_argument(
        "--source",
        choices=sorted(SOURCES),
        default="career-sites",
        help="which nix-apify profile to pull (default career-sites)",
    )
    ap.add_argument(
        "--rehearse",
        action="store_true",
        help="plan and profile check only; never pays",
    )
    args = ap.parse_args(argv)
    if envrc is not None:
        source_envrc(envrc)

    drive = os.environ.get("JOBSEEK_DRIVE_DIR")
    if not drive:
        raise Fail(PREFLIGHT, "env", "JOBSEEK_DRIVE_DIR is unset")
    src = SOURCES[args.source]
    out_dir = Path(drive) / "discovery" / src.slug
    ledger_dir = Path(drive) / "discovery" / LEDGER_DIR
    for d in {out_dir, ledger_dir}:
        if not d.is_dir():
            raise Fail(
                PREFLIGHT,
                "drive",
                f"discovery/{d.name} is not reachable (Drive not mounted?)",
            )
    os.environ.setdefault("JOBSEEK_APIFY_DATA", str(ledger_dir / "apify"))
    os.environ.setdefault("JOBSEEK_APIFY_STATE", str(ledger_dir / "apify-state"))
    search = load_search(out_dir / "search.json", src)

    cli = Cli(
        cli_prefix
        if cli_prefix is not None
        else ["nix", "run", f"{REPO}#jobseek-apify", "--"],
        token_prefix
        if token_prefix is not None
        else ["secret", "exec", f"APIFY_TOKEN={TOKEN_ITEM}", "--"],
        REPO,
    )
    moment = now().astimezone(UTC)
    today = moment.date()
    if args.rehearse or today < NOT_BEFORE:
        return rehearse(cli, search, src)
    if (done := saved_this_week(out_dir, today)) is not None:
        print(f"already saved this ISO week: {done.name}; nothing to do")
        return OK
    return pull(cli, search, out_dir, today, src)


def main(argv: list[str] | None = None, **kw) -> int:
    try:
        return run(argv, **kw)
    except Fail as f:
        print(f"FAIL [{f.stage}] {f.why}", file=sys.stderr)
        return f.code


if __name__ == "__main__":
    sys.exit(main())
