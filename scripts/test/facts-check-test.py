#!/usr/bin/env python3
"""facts-check.py: fabricated résumés only. Tailored prose passes; every locked-field edit fails."""

import copy
import importlib.util
import os
import subprocess
import sys

SCRIPT = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "facts-check.py"
)
spec = importlib.util.spec_from_file_location("facts_check", SCRIPT)
fc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fc)


def job(name, position, start, end=None):
    out = {"name": name, "position": position, "url": f"https://{name}.example"}
    out["startDate"] = start
    if end:
        out["endDate"] = end
    return out


MASTER = {
    "basics": {
        "name": "Jane Doe",
        "email": "jane@example.com",
        "phone": "1",
        "url": "https://example.com",
        "label": "Engineer",
        "profiles": [{"network": "X", "url": "https://example.com/x"}],
    },
    "work": [
        job("acme", "Lead", "2022-03-01"),
        job("beta", "Dev", "2020-01-01", "2022-02-01"),
        job("acme", "Dev", "2018-01-01", "2019-12-01"),
    ],
    "education": [
        {
            "institution": "Uni",
            "url": "https://uni.example",
            "studyType": "BSc",
            "area": "CS",
            "startDate": "2014-09-01",
            "endDate": "2018-06-01",
        }
    ],
}
count = 0


def check(edit, fails):
    global count
    r = copy.deepcopy(MASTER)
    edit(r)
    got = fc.compare(r, MASTER)
    assert bool(got) == fails, (fails, got)
    count += 1


check(lambda r: None, False)
check(lambda r: r["basics"].update(label="Architect", summary="new"), False)
check(lambda r: r["work"][0].update(highlights=["x"], summary="y"), False)
check(lambda r: r["work"].pop(1), False)  # leaving a role out is allowed
check(lambda r: r["work"].pop(0), False)  # a repeat employer's older stint pairs up
check(lambda r: r["work"][0].update(endDate="2022-11"), True)  # master has none
check(lambda r: r["work"][0].update(endDate=None), True)
check(lambda r: r["work"][1].pop("endDate"), True)
check(lambda r: r["work"][1].update(startDate="2020"), True)  # years-only is an edit
check(lambda r: r["work"].append(job("gamma", "Dev", "2010-01-01")), True)
check(lambda r: r["work"].append(copy.deepcopy(r["work"][1])), True)
for key in fc.BASICS:
    check(lambda r, k=key: r["basics"].update({k: "changed"}), True)
for key in fc.WORK:
    check(lambda r, k=key: r["work"][1].update({k: "changed"}), True)
for key in fc.EDUCATION:
    check(lambda r, k=key: r["education"][0].update({k: "changed"}), True)

# An unreadable master is exit 2, never a pass.
sample = os.path.join(
    os.path.dirname(SCRIPT), "..", "theme", "test", "sample.resume.json"
)
env = {**os.environ, "JOBSEEK_MASTER_URL": "http://127.0.0.1:9/none"}
run = subprocess.run([sys.executable, SCRIPT, sample], env=env, capture_output=True)
assert run.returncode == 2, run
print(f"facts-check: {count + 1} checks passed")
