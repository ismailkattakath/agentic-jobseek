---
name: record-applied
description: Record that the operator applied to a role. Use when the operator says "I applied to <company>", "applied to <role>", "submitted the <company> application", or "mark <role> as applied". Sets the role's status.md to applied with a follow-up date, closes its open Google Task and creates the follow-up Task. Never submits anything itself.
---

# Record an application the operator submitted

The operator submits. This skill only records it. That is the loop most likely to rot when done
by hand (coordinator review, 2026-11-29).

1. **Find the folder** under `$JOBSEEK_DRIVE_DIR/applications/<company>/<role>/`. If more than one
   role matches, ask with AskUserQuestion (one option per folder). Never guess.
2. **Dry run:** `scripts/mark-applied.py "<folder>" [--date YYYY-MM-DD]`. The default date is today;
   use the operator's date if they gave one. It refuses unless the stage is `ready` or `draft`.
3. **Write:** the same command with `--write`. This is the operator's own statement, so no extra
   confirmation is needed.
4. **Tasks** (Kattakath Workspace, the "Job Search" list), using the keys the script printed:
   - `tasks_list_tasks` with `show_completed=false`. **Complete** every open task whose notes
     contain the `CLOSE` key (`tasks_manage_task`, `update`, `status=completed`).
   - **Create** one task: title `Follow up: <Company> — <Role>`, due date as printed, notes
     containing the `CREATE` key line verbatim. The weekly run dedupes on that key.
5. **Report** one line: the folder, the follow-up date, and the Task links.

Never send an email or a message, and never touch an applicant-tracking portal
(`rules/untrusted-content.md`). A follow-up email is a Gmail DRAFT, and only when the operator
asks for one.
