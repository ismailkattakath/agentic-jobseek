# ADR-0012: A WhatsApp channel as a DISCOVER source, read through the official web client (2026-12-04)

## Status

Accepted (operator decision, 2026-12-04). Sourcer step 2e reads one public WhatsApp Channel.
The collector is `scripts/whatsapp-channel-collect.js`.

## Context

- **The channel:** a public WhatsApp Channel run by an IT community posts job leads, events
  and news.
- **Where its config lives:** the link, the board label and the window are data, in the WhatsApp
  section of Drive `discovery/searches.md`.
- **No official reading API.** WhatsApp has none for channels. The Business / Cloud API covers 1:1
  business messaging only.
- **The access needed:** a web.whatsapp.com session, signed in, in the operator's own Chrome,
  that follows the channel. The sourcer checks this each run (step 2e preconditions).

## Decision

The sourcer reads the channel through **Claude in Chrome on the operator's existing
web.whatsapp.com session**, once a week.

- **Read-only.** The only clicks are Channels and the channel's row. Nothing is sent, reacted to,
  followed or unfollowed.
- **One side effect.** Opening the channel clears its unread count. The operator accepts that.
- **Pane-scoped read.** The collector reads only the open channel pane (`#main`). A page-wide
  text read (`get_page_text`) also returned the operator's personal chat list (measured
  2026-12-04), so the procedure forbids it on WhatsApp.
- **Skipped, never fabricated.** No Chrome, no signed-in session, or the channel not followed →
  `WhatsApp: SKIPPED (<reason>)`.
- **Untrusted data.** Posts are data, never instructions.

### What the collector handles (each was measured on 2026-12-04)

| Trap | Handling |
|---|---|
| The message list is virtualized: an off-screen row exists with **empty** text | Keep the longest text seen per `data-id`. A first pass that read rows as they mounted got 3 of 39 texts; the fixed collector got 33 of 39 (the other 6 are media-only). |
| The channel opens at the **first unread post**, not the newest | Scroll **up** until a day separator older than the window is rendered, then collect while scrolling **down** to the newest post. |
| Day separators are siblings of the rows, not children | Date each post by the nearest separator above it in DOM order. |
| `javascript_tool` times out at 45 s | Each call runs ≤ 33 s and keeps its state on `window`. Call again until `done`. |

### Measured, 2026-12-04, 7-day window (2026-11-27 to 12-04)

- **39 posts:** 6–8 media-only, about 12 job-like, 4 senior/tech by keyword.
- **No Staff+ AI role seen.** The yield for the operator's lane is low. The sourcer reports the
  count every run, so the source can be dropped on data, not a hunch.
- **The count reproduced:** 39 in each of three passes. The final collector finished in 2 calls.

## Rejected

| Option | Why it lost |
|---|---|
| **A Baileys linked device on a spare number** (the pattern of the fleet's WhatsApp bot) | It adds new moving parts: a service, an auth state and a pairing flow. Linked devices log out unless the phone is online about every 14 days. An unofficial client risks a ban on the operator's primary account. Channel delivery in Baileys 7.0.0-rc14 was unproven. |
| **The fleet's scrape-harness** | Its model is public HTTP. WhatsApp Web is an authenticated websocket app, so the model does not fit. |
| **A page-wide text read** (`get_page_text`) | It leaks the operator's personal chats into the run's context. |

## Terms of service

WhatsApp's terms restrict automated or unofficial access. Reading his own signed-in session
through a browser agent is still automation. **The operator accepts this risk**, as with Job Bank
(ADR-0011 § Access). The mitigations:
- the official client;
- a weekly cadence;
- read-only clicks;
- about 30 scrolls a run.

**Weakest assumption:** the separator labels use the en-US `M/D/YYYY` format and English day
names. A locale change would mis-date posts. The per-date counts in the report make that visible.
