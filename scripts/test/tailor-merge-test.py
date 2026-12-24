#!/usr/bin/env python3
"""tailor-merge.py: fabricated résumés only. Flexible edits merge; every locked edit is refused."""

import copy
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

SCRIPT = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "tailor-merge.py"
)
spec = importlib.util.spec_from_file_location("tailor_merge", SCRIPT)
tm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tm)

MASTER = {
    "basics": {"name": "Jane Doe", "email": "jane@example.com", "label": "Engineer"},
    "work": [
        {
            "name": "acme",
            "position": "Lead",
            "startDate": "2022-03-01",
            "highlights": ["a"],
            "keywords": ["k"],
        },
        {
            "name": "beta",
            "position": "Dev",
            "startDate": "2020-01-01",
            "endDate": "2022-02-01",
        },
        {
            "name": "acme",
            "position": "Dev",
            "startDate": "2018-01-01",
            "endDate": "2019-12-01",
        },
    ],
    "education": [{"institution": "Uni", "studyType": "BSc", "area": "CS"}],
    "skills": [{"name": "S", "keywords": ["x"]}],
    "projects": [{"name": "P"}],
}
PRISTINE = copy.deepcopy(MASTER)
count = 0


def ok(changes):
    global count
    out, bad = tm.merge(changes, MASTER)
    assert not bad and out is not None, (changes, bad)
    assert MASTER == PRISTINE, "merge changed the master"
    count += 1
    return out


def refused(changes):
    global count
    out, bad = tm.merge(changes, MASTER)
    assert out is None and bad, (changes, out)
    count += 1


assert ok({}) == MASTER
r = ok({"basics": {"label": "Architect", "summary": "new"}})
assert r["basics"] == {**MASTER["basics"], "label": "Architect", "summary": "new"}
# Listed roles only, in the master's order, with the master's facts.
r = ok(
    {
        "work": [
            {"name": "beta", "highlights": ["b"]},
            {
                "name": "acme",
                "startDate": "2022-03-01",
                "summary": "s",
                "keywords": None,
            },
        ]
    }
)
assert [w["name"] for w in r["work"]] == ["acme", "beta"]
assert r["work"][0] == {
    "name": "acme",
    "position": "Lead",
    "startDate": "2022-03-01",
    "highlights": ["a"],
    "summary": "s",
}
assert r["work"][1]["highlights"] == ["b"] and r["work"][1]["endDate"] == "2022-02-01"
r = ok({"skills": [], "projects": [{"name": "Q"}]})
assert r["skills"] == [] and r["projects"] == [{"name": "Q"}]

for key in ("name", "email", "phone", "url", "profiles", "location"):
    refused({"basics": {key: "changed"}})
for key in ("position", "url", "endDate", "location"):
    refused({"work": [{"name": "beta", key: "changed"}]})
refused({"work": [{"name": "beta", "endDate": None}]})  # removing one is an edit too
refused({"work": [{"name": "beta", "startDate": "2020"}]})  # a wrong date finds nothing
refused({"work": [{"name": "Beta Inc", "highlights": []}]})  # unknown employer
refused({"work": [{"name": "acme"}]})  # two stints: ambiguous
refused({"work": [{"name": "beta"}, {"name": "beta"}]})
refused({"work": [{"highlights": ["x"]}]})
refused({"work": {"name": "beta"}})
for key in ("education", "meta", "$schema", "certificates"):
    refused({key: []})
refused({"skills": "Python"})
refused({"basics": []})
refused([])

# End to end: a refusal is exit 1 and leaves the old file alone; no master is exit 2.
with tempfile.TemporaryDirectory() as d:
    paths = {n: os.path.join(d, n) for n in ("master", "good", "bad", "out")}
    for name, data in (
        ("master", MASTER),
        ("good", {"basics": {"label": "L"}}),
        ("bad", {"basics": {"name": "X"}}),
    ):
        with open(paths[name], "w") as f:
            json.dump(data, f)

    def run(changes, *extra, env=None):
        cmd = [sys.executable, SCRIPT, paths[changes], paths["out"], *extra]
        return subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)

    assert run("good", "--master", paths["master"]).returncode == 0
    with open(paths["out"]) as f:
        before = f.read()
    assert json.loads(before)["basics"]["label"] == "L"
    bad = run("bad", "--master", paths["master"])
    assert bad.returncode == 1 and "REFUSED  basics.name" in bad.stdout, bad
    offline = {**os.environ, "JOBSEEK_MASTER_URL": "http://127.0.0.1:9/none"}
    assert run("good", env=offline).returncode == 2
    with open(paths["out"]) as f:
        assert f.read() == before
print(f"tailor-merge: {count + 4} checks passed")
