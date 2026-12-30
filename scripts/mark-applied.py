#!/usr/bin/env python3
"""mark-applied.py <role-folder> [--date YYYY-MM-DD] [--follow-up-days 7] [--write]

Records that the OPERATOR applied (the record-applied skill; the agent never submits). It edits only
the role's status.md front matter and log:

  stage: "applied"   applied: <date>   next_action: "Follow up"   next_action_due: <date + N days>
  ## Log  - <date>: applied (operator). Follow-up due <due>.

It refuses unless the stage is "ready" or "draft". "applied", "interview" and "closed" mean it was
already recorded, or the role has moved on. Without --write it prints the change and writes nothing.
It prints the Task actions for the skill, using the key the weekly run dedupes on:
  CLOSE  Key: <company-dir>/<role-dir>#next_action_due   (every OPEN task with this key)
  CREATE Key: <company-dir>/<role-dir>#next_action_due  due <due>  (the follow-up; the weekly
         run then finds it and creates no duplicate)
"""

import argparse
import datetime
import os
import re
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--follow-up-days", type=int, default=7)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    folder = Path(a.folder).resolve()
    st = folder / "status.md"
    if not st.is_file():
        print(f"mark-applied: REFUSED: {st} not found")
        return 1
    day = datetime.date.fromisoformat(a.date)
    due = (day + datetime.timedelta(days=a.follow_up_days)).isoformat()
    text = st.read_text()
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        print("mark-applied: REFUSED: status.md has no front matter")
        return 1
    front = m.group(1)
    # The value may hold spaces: the tailor writes "ready to apply" (every live folder, 2026-12-30).
    stage = re.search(r'^stage:\s*"?([^"\n]*?)"?\s*$', front, re.M)
    if not stage or stage.group(1) not in ("ready", "ready to apply", "draft"):
        got = stage.group(1) if stage else "missing"
        print(
            f'mark-applied: REFUSED: stage is "{got}", needs "ready", "ready to apply" or "draft"'
        )
        return 1

    def setkey(fm: str, key: str, value: str) -> str:
        pat = re.compile(rf"^{key}:.*$", re.M)
        line = f"{key}: {value}"
        return pat.sub(line, fm, count=1) if pat.search(fm) else fm + "\n" + line

    new = front
    for k, v in (
        ("stage", '"applied"'),
        ("applied", day.isoformat()),
        ("next_action", '"Follow up"'),
        ("next_action_due", due),
    ):
        new = setkey(new, k, v)
    body = text[m.end() :]
    entry = f"- {day.isoformat()}: applied (operator). Follow-up due {due}.\n"
    if re.search(r"^## Log\s*$", body, re.M):
        body = body.rstrip("\n") + "\n" + entry
    else:
        body = body.rstrip("\n") + "\n\n## Log\n\n" + entry
    out = f"---\n{new}\n---\n{body}"
    key = f"{folder.parent.name}/{folder.name}"
    print(
        f'mark-applied: {key}: stage "{stage.group(1)}" -> "applied", follow-up due {due}'
    )
    print(f"CLOSE  Key: {key}#next_action_due")
    print(f"CREATE Key: {key}#next_action_due  due {due}")
    if not a.write:
        print("dry run: add --write to apply")
        return 0
    tmp = st.with_suffix(".md.tmp")
    tmp.write_text(out)
    os.replace(tmp, st)
    print("written")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
