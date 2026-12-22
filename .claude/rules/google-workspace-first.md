# Google Workspace first — human-read documents are native Google Docs, never a `.docx`

> **The operator's rule (2026-11-28, verbatim, absolute):** "ABSOLUTELY THERE SHOULD NEVER BE AN
> OVERRIDE TO MY KATTAKAKATH GOOGLE WORKSPACE FIRST RULE UNDER NO CIRCUMSTANCES, AMONG WHICH NATIVE
> GOOGLE DOCS USAGE AND NEVER DOCX ROUTE IS THE CORE."

No skill, agent, workflow or prompt overrides this rule.

## The one route

Every document a person reads is a **native Google Doc** in the right Drive folder. That covers a
cover letter, research notes, interview prep, the backing map, the facts sheet, the strategy
reports and the apply list. Each is created in **one** call to the Kattakath Workspace connector, the hub for every
Google app:

- **Prepare first, always:** `scripts/doc-render-check.py --prepare <file.md>`, then send the
  **`<file>.doc.md` it names, verbatim,** as `textContent`. house-style (>= 2.2.0) installs a
  PreToolUse gate on `drive_create_file` that DENIES `text/markdown` unless its `doc_md.py --check`
  passes. `--prepare` runs that same check, with the copy of `doc_md.py` the gate runs (resolved
  from `installed_plugins.json` at run time). It also runs the `<word>` lint, then `doc_md.py`
  (Title Case on headings and table headers, bold lead-in lines become headings), then `--check`.
  What the check demands of the source:
  - **Line 1 is `# Title`.** A cover letter's title is the candidate's name, as a letterhead:
    `# <Name>`, then the contact line (operator's decision, 2026-12-22).
  - Heading levels go up one at a time; one `#` only.
  - Every fence names a language (`text` for a diagram); diagrams are ≤ 78 columns and use only
    house-style's box glyphs.
  - No `<word>`: the import treats it as HTML and DROPS it ("Tailor <company>" became "Tailor "
    on 2026-11-29). Write `[company]` or a code span. After publishing,
    `--source <file.md> <export>` also fails when such text is missing from the Doc.

  A FAIL lists each reason; fix the source and re-run. Never publish around it.
- **Tool:** `drive_create_file`.
- **Fields:** `title`, `parentId` (the Drive folder), `textContent` (the prepared `.doc.md` text) and
  `contentMimeType: "text/markdown"`.
- **Result:** Drive converts the Markdown into a native Doc, with real headings and tables.
- **Verify:** `drive_get_file_metadata` shows a non-zero `fileSize`, and the snippet opens with
  the title.
- **Check how it rendered from the HTML export, never from the read-back.** Export with
  `drive_download_file_content`, `exportMimeType: "text/html"`. The connector saves a large export
  to a file; pass that file to `scripts/doc-render-check.py`. Do not judge from
  `drive_read_file_content`: its Markdown view escapes markup (`\*\*`, `\#`) and mis-decodes
  emoji, so a Doc that rendered correctly looks broken. On 2026-11-29 all 53 Docs passed this
  check.
- **Link it from the role's `status.md`,** under `## Documents`: `- <Kind>: <Doc URL>`.
- **Replacing a Doc: create, verify, relink, then retire. Enforced by `scripts/doc-replace.py`.**
  Create the new Doc and export it first. Then run
  `scripts/doc-replace.py <folder> "<Kind>" <old-id> <new-id> <export> --write`. It refuses unless the
  export passes `doc-render-check.py` and `status.md` names the old id exactly once. Only its
  `RETIRE <old-id>` line licenses trashing the old Doc. Never trash first: it happened twice on
  2026-11-28 and 2026-11-29.

## Never

- **Trash, move or unlink a Doc before its replacement is verified** (no `RETIRE` line from
  `doc-replace.py` yet).
- **A `.docx` at any stage.** That includes a house-style `gdoc.py` build, a base64 upload and a
  conversion upload.
- **Human-read Markdown written into Drive.** Draft it in a scratch directory, then publish it as
  a Doc.
- **Another Google MCP or the raw Google APIs.** Use Kattakath Workspace only.
- **`docs_update_doc` on an empty Doc as a way to write one.** On 2026-11-28 it returned "Document
  not found" for every Doc.

## Markdown and JSON stay in Drive only for files a script parses

| File | Read or written by |
|---|---|
| `status.md` | the scaffold, `final-check.py`, and the skills that update a role's stage |
| `posting.md`, `job.json` | `extract-posting.py`, `job-validate.py`, `job-evidence.sh` |
| `evidence.md` | written by `job-evidence.sh` |
| `base/profile.md`, `base/application-profile.md` | tool inputs read by the agents |
| `discovery/searches.md`, `discovery/watchlist.md` | the sourcer's sweep terms and `watchlist-feed.py`'s company list |
| `evidence/*.jsonl` | the evidence scripts |
| `runs/weekly-<date>.log` | a plain-text machine log written by `scripts/weekly-strategy.sh` (not Markdown) |

## PDFs

A résumé, CV or cover-letter PDF is built with the **ats-safe-pdf** method:

- Typst with `--pdf-standard ua-1`, as `scripts/theme-render.sh` does.
- It must pass the plugin's `/pdf-check`. The operator, verbatim: "that MUST BE the one being
  used, especially when it is a resume, coverletter etc."
- **Enforced in code:** `scripts/pdf-gate.py`, called by `scripts/final-check.py`.
  - Every PDF in a role folder must pass fonts, veraPDF UA-1 and reading order, or the folder
    never reaches "ready to apply".
  - It fails closed when a tool is missing.
  - Tests in `scripts/test/pdf-gate-test.py` cover a good PDF, a non-UA mutant, a stray PDF with
    no markers, and missing tools. They run in the flake's project-gate.
