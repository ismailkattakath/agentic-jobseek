#!/usr/bin/env python3
"""Tests for prepare.py's GitLab client on a fake HTTP layer (no network, fabricated project and
SHAs, sleep mocked so nothing waits).

  429 + Retry-After, then 200      → success; the sleep is the header's seconds
  429 + RateLimit-Reset (epoch)    → sleeps until the reset
  429 + Retry-After past the cap   → sleeps the cap
  persistent 429 on a commit DIFF  → discovery.json `notes` ("diff skipped: rate-limited …"),
                                     no `errors`; the commit stays, without its diff
  persistent 429 on a non-diff call → still an `errors` entry (the heartbeat /fail stays armed)
  500                              → unchanged: 3 attempts, 10 s then 20 s
"""

import email.message
import importlib.util
import io
import json
import os
import sys
import tempfile
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = (
    sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "scripts", "prepare.py")
)
os.environ["JOBSEEK_GITLAB_TOKEN"] = "fake-token"  # the urllib path, never glab
os.environ["JOBSEEK_GITHUB_AUTHOR"] = "jane-doe"
spec = importlib.util.spec_from_file_location("prepare", SCRIPT)
prepare = importlib.util.module_from_spec(spec)
sys.path.insert(0, os.path.dirname(SCRIPT))  # prepare.py loads group.py beside it
spec.loader.exec_module(prepare)

NOW = 1_800_000_000.0
SHA = "abcdef0123456789abcdef0123456789abcdef01"
PROJECT = {"id": 4242, "path_with_namespace": "acme/widgets"}
COMMIT = {"id": SHA, "parent_ids": ["f" * 40], "authored_date": "2026-01-05T10:00:00Z",
          "message": "Add the widget cache\n", "web_url": "https://gitlab.example/acme/widgets/-/commit/" + SHA}  # fmt: skip
sleeps, calls = [], []
prepare.time.sleep = sleeps.append
prepare.time.time = lambda: NOW


def err(code, **headers):
    h = email.message.Message()
    for k, v in headers.items():
        h[k.replace("_", "-")] = str(v)
    return urllib.error.HTTPError(
        "https://gitlab.example", code, "x", h, io.BytesIO(b"")
    )


class Body(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def serve(routes):
    """routes: [(path-substring, [response, …])]; the last response repeats."""

    def urlopen(req, timeout=None):
        path = req.full_url.split("/api/v4/", 1)[1]
        calls.append(path)
        for frag, seq in routes:
            if frag in path:
                r = seq.pop(0) if len(seq) > 1 else seq[0]
                if isinstance(r, Exception):
                    raise r
                return Body(json.dumps(r).encode())
        raise AssertionError(f"unrouted {path}")

    prepare.urllib.request.urlopen = urlopen


def reset():
    sleeps.clear()
    calls.clear()


# 1. 429 + Retry-After, then 200 → success, the sleep honoured
def case_1():
    reset()
    serve([("x", [err(429, Retry_After=7), {"ok": 1}])])
    assert prepare.GitLab().get("x") == {"ok": 1}
    assert sleeps == [7], sleeps


# 2. 429 + RateLimit-Reset only → sleep until the reset
def case_2():
    reset()
    serve([("x", [err(429, RateLimit_Reset=int(NOW) + 30), {"ok": 2}])])
    assert prepare.GitLab().get("x") == {"ok": 2}
    assert sleeps == [30], sleeps


# 3. Retry-After beyond the cap → the cap
def case_3():
    reset()
    serve([("x", [err(503, Retry_After=999), {"ok": 3}])])
    assert prepare.GitLab().get("x") == {"ok": 3}
    assert sleeps == [120], sleeps


# 4. 500 is unchanged: 3 attempts, 10 s then 20 s, then an error
def case_4():
    reset()
    serve([("x", [err(500)])])
    try:
        prepare.GitLab().get("x")
        raise AssertionError("500 must raise")
    except RuntimeError as e:
        assert "HTTP 500" in str(e), e
    assert sleeps == [10, 20] and len(calls) == 3, (sleeps, calls)


def discover(routes, called=None):
    """main() --phase group with GitHub stubbed out; returns discovery.json and gitlab.json."""
    reset()
    serve(routes)
    out = tempfile.mkdtemp()

    def fake_github(author, since, until, out_dir):
        if called is not None:
            called.append(1)
        for k in ("prs", "issues", "commits"):
            json.dump([], open(os.path.join(out_dir, f"{k}.json"), "w"))
        return {
            "github_prs": 0,
            "github_issues": 0,
            "github_commits_raw": 0,
            "errors": [],
        }

    prepare.discover = fake_github
    prepare.main(["--phase", "group", "--offline", "--since", "2026-01-01T00:00:00Z",
                  "--until-at", "2026-01-11T00:00:00Z", "--out", out])  # fmt: skip
    disc = json.load(open(os.path.join(out, "discovery.json")))
    gp = os.path.join(out, "gitlab.json")
    return disc, (json.load(open(gp)) if os.path.exists(gp) else None)


# 5. persistent 429 on one commit's DIFF → a note, not an error; the commit is kept
def case_5():
    disc, gl = discover([
        ("projects?membership", [[PROJECT]]),
        ("/diff", [err(429, Retry_After=5)]),
        ("/repository/commits?", [[COMMIT]]),
    ])  # fmt: skip
    assert disc.get("errors") == [], disc
    assert disc.get("notes") == [
        f"diff skipped: rate-limited acme/widgets@{SHA[:12]}"
    ], disc
    assert (
        gl and gl[0]["sha"] == SHA and gl[0]["diff"] == "" and gl[0]["files"] == []
    ), gl
    assert sum(1 for c in calls if "/diff" in c) == 5, (
        calls
    )  # ~5 attempts, then skipped


# 6. persistent 429 on a NON-diff call (the commit list) → still an error
def case_6():
    disc, _ = discover([
        ("projects?membership", [[PROJECT]]),
        ("/repository/commits?", [err(429, Retry_After=5)]),
    ])  # fmt: skip
    assert any("HTTP 429" in e for e in disc.get("errors", [])), disc
    assert not disc.get("notes"), disc


# 7. --gitlab-only → no GitHub discovery call at all; GitLab still runs; notes say so
def case_7():
    reset()
    serve([
        ("projects?membership", [[PROJECT]]),
        ("/diff", [[{"new_path": "cache.py", "diff": "+x\n"}]]),
        ("/repository/commits?", [[COMMIT]]),
    ])  # fmt: skip
    out = tempfile.mkdtemp()

    def no_github(*a):
        raise AssertionError("GitHub discovery called under --gitlab-only")

    prepare.discover = no_github
    prepare.main(["--phase", "group", "--offline", "--gitlab-only", "--since", "2026-01-01T00:00:00Z",
                  "--until-at", "2026-01-11T00:00:00Z", "--out", out])  # fmt: skip
    disc = json.load(open(os.path.join(out, "discovery.json")))
    assert disc["errors"] == [] and disc["github_prs"] == 0, disc
    assert any("GitHub discovery skipped" in n for n in disc["notes"]), disc
    assert disc["gitlab_commits"] == 1, disc
    for k in ("prs", "issues", "commits"):
        assert json.load(open(os.path.join(out, f"{k}.json"))) == [], k


# 8. without the switch: GitHub discovery IS called, and no skip note
def case_8():
    called = []
    disc, _ = discover([
        ("projects?membership", [[PROJECT]]),
        ("/diff", [[{"new_path": "cache.py", "diff": "+x\n"}]]),
        ("/repository/commits?", [[COMMIT]]),
    ], called)  # fmt: skip
    assert called == [1], called
    assert not any("GitHub discovery skipped" in n for n in disc.get("notes", [])), disc


failed = []
for n, case in sorted(
    (k, v) for k, v in dict(globals()).items() if k.startswith("case_")
):
    try:
        case()
        print(f"{n}: PASS")
    except (Exception, SystemExit) as e:  # noqa: BLE001 — argparse exits; report every case
        failed.append(n)
        print(f"{n}: FAIL {type(e).__name__}: {str(e)[:160]}")
if failed:
    sys.exit(f"prepare-gitlab-test: {len(failed)} failed")
print("prepare-gitlab-test: ok")
