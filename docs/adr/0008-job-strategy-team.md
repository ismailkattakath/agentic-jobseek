# ADR-0008 — The STRATEGY stage: an SME agent team with a blind red team

**Status:** accepted, 2026-11-28.

## 1. Problem

DISCOVER → SCAFFOLD → TAILOR → TRACK has no stage that **ranks** postings against the evidence
store or re-grounds a pipeline that has gone stale. Without it:

- interviews and overdue follow-ups go unnoticed while new postings pile up;
- the priority queue ages, and closed postings keep their place in it;
- nobody checks a ranking's claims against **approved** evidence before acting on it.

## 2. Decision

1. **A team of eight specialist agents** (`.claude/agents/`), run by one workflow
   (`.claude/workflows/job-strategy.js`, the `evidence-draft.js` shape): agents write their own
   files and return small status objects, because a workflow script has no filesystem.
2. **Pipeline truth first.** The `pipeline-auditor` runs alone, before any research, and the run
   stops if it fails.
3. **Blind adversarial review.** Three reviewers (`hm-skeptic`, `evidence-auditor`,
   `comp-skeptic`) get the artifact **paths** and raw evidence, never the strategist's return
   value or notes. One revision follows: every finding is **fixed**, **rebutted with evidence**,
   or left **open** for the operator.
4. **The gate is code.** `scripts/strategy-check.py` checks that every cited `doc_id` is
   approved and that every finding has a ruling. An agent does not grade the gate.
5. **Drafts only.** The stage proposes Gmail follow-ups and `status.md` edits. The session
   applies them after the run, searching drafts first; nothing is sent.
6. **No target in code.** Titles, floors and deal-breakers live in Drive `base/profile.md`;
   the agents read them at run time.
7. **Reports are native Google Docs.** Agents write Markdown into a scratch dir, where the gate
   reads it. The session then publishes strategy, shortlist, red-team rulings and the apply list
   to Drive `strategy/<date>/` (since ADR-0009 § 3.1: directly in the flat `strategy/` outbox, no
   dated subfolder). Each is one Kattakath Workspace `drive_create_file` call with
   `textContent` and `contentMimeType: text/markdown`, which Drive converts into a native Doc.
   - Rejected: a house-style `.docx` uploaded as base64 with conversion. The operator ruled it
     out (2026-11-28), and it routes every byte through the model.
   - Rejected: an empty Doc filled with `docs_update_doc`. That tool returned "Document not
     found" for every Doc on 2026-11-28.

## 3. Rejected alternatives

| Option | Why it lost |
|---|---|
| **One "career coach" agent** | A single author grades its own work. That anchoring is exactly what the blind red team exists to break. |
| **A SaaS tracker (Teal, Huntr)** | It cannot enforce the evidence gate, and it would be a second copy of the pipeline state that `status.md` already holds (`rules/no-data-here.md`). |
| **Reviewers that see the strategist's reasoning** | Cheaper to brief, but a reviewer handed the argument tends to return it confirmed. |

## 4. Consequences and weakest assumption

- About nine agents per run, with a medium token spend, mostly from web research.
- **Weakest assumption: sourcing coverage.** Some boards block scrapers without proxies
  (`discovery/searches.md`), and the Indeed connector rate-limits. The sourcer reports blocked
  boards and drop counts, so a thin sweep shows as thin rather than as "covered everything".
- Mailbox access depends on the claude.ai Workspace connector being present in the session. If
  it is absent, the auditor says so and works from the files alone.
