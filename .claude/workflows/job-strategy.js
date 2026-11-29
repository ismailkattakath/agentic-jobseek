export const meta = {
  name: 'job-strategy',
  description: 'STRATEGY stage: pipeline truth, three research lanes, a strategist, a three-reviewer red team and one revision (ADR-0008)',
  whenToUse: 'Run by the job-strategy skill when the pipeline is stale or a fresh ranked shortlist is wanted',
  phases: [
    { title: 'Pipeline', detail: 'reconcile status.md with the mailbox; is each posting still open' },
    { title: 'Research', detail: 'sourcer, market intel and positioning in parallel' },
    { title: 'Synthesis', detail: 'strategist drafts strategy, shortlist and the proposed apply list' },
    { title: 'Red team', detail: 'hiring-manager, evidence and comp skeptics, blind to the reasoning' },
    { title: 'Revise', detail: 'every finding fixed, rebutted with evidence, or left open' },
  ],
}
// args: {drive, out, repo, date, dryRun?, scope?, minRoles?, agentTypes?, lite?, smoke?, maxOutputTokens?}
//   smoke  - wiring test for any workflow change: sourcer -> strategist draft -> evidence auditor on
//            ONE role folder (scope), dry run implied, no pipeline auditor, no Drive writes
//            (coordinator review, 2026-11-29: a 9-agent dry run on one posting was poor value)
//   maxOutputTokens - overrides the per-mode output-token budget (BUDGET below)
//   drive  - the job-search folder ($JOBSEEK_DRIVE_DIR, resolved by the caller)
//   out    - this run's working folder: a SCRATCH dir, never Drive. Its Markdown is the input of
//            scripts/strategy-check.py; the skill then publishes the four reports as native Google
//            Docs via the Kattakath Workspace connector (job-strategy SKILL.md step 6).
//   scope  - dry run only: one role folder; the run is then sized "smoke"
//   agentTypes - true once .claude/agents/ is loaded by the session; otherwise each agent is the
//                default type and reads its definition file as its procedure (same text).
// Workflow scripts have no filesystem, so each agent writes its own file under `out` and
// returns a small status object. Reviewers get file PATHS of the artifacts only, never a
// return value of the strategist: that keeps their review unanchored (ADR-0008 § 2).
const A = args || {}
for (const k of ['drive', 'out', 'repo', 'date']) if (!A[k]) throw new Error(`args.${k} is required`)
const SMOKE = !!A.smoke
const DRY = SMOKE || !!A.dryRun
const LIMIT = DRY ? 'smoke' : 'full'
const SCOPE = DRY ? (A.scope || 'all') : 'all'
const MIN_ROLES = DRY ? 1 : (A.minRoles || 10)
const STATUS = {
  type: 'object',
  properties: {
    wrote: { type: 'array', items: { type: 'string' } },
    count: { type: 'integer' },
    blocked: { type: 'array', items: { type: 'string' } },
    note: { type: 'string' },
  },
  required: ['wrote', 'note'],
}
const REVISED = {
  type: 'object',
  properties: {
    fixed: { type: 'integer' },
    rebutted: { type: 'integer' },
    open: { type: 'integer' },
    openFindings: { type: 'array', items: { type: 'string' } },
    wrote: { type: 'array', items: { type: 'string' } },
  },
  required: ['fixed', 'rebutted', 'open', 'openFindings', 'wrote'],
}
// scratch: helper scripts, query dumps and fetched pages. Kept OUT of `out`, which is Drive on a
// real run and should hold only the deliverables (the 2026-11-28 dry run left x.* helper dirs there).
const SCRATCH = A.scratch || `${A.out}/.scratch`
const ctx =
  `DRIVE=${A.drive}\nOUT=${A.out}\nSCRATCH=${SCRATCH}\nDATE=${A.date}\nREPO=${A.repo}\nLIMIT=${LIMIT}\n` +
  `SCOPE=${SCOPE}\nMIN_ROLES=${MIN_ROLES}\nDRY_RUN=${DRY}\n` +
  `Run shell commands from REPO (source REPO/.envrc.local first if JOBSEEK_MASTER_URL is unset). ` +
  `Write your deliverable files (named in your procedure) in OUT and nothing else there: helper ` +
  `scripts, query dumps, raw sweep JSON and fetched pages go under SCRATCH (make your own subdir ` +
  `with mktemp -d). Nothing is sent, submitted or drafted in Gmail by this stage.\n\n` +
  `OPERATOR RULE (verbatim, absolute, rules/google-workspace-first.md): "ABSOLUTELY THERE SHOULD ` +
  `NEVER BE AN OVERRIDE TO MY KATTAKAKATH GOOGLE WORKSPACE FIRST RULE UNDER NO CIRCUMSTANCES, AMONG ` +
  `WHICH NATIVE GOOGLE DOCS USAGE AND NEVER DOCX ROUTE IS THE CORE." For you that means: never ` +
  `create a .docx and never write human-read Markdown into Drive. Your Markdown goes to OUT (scratch). ` +
  `The session publishes the reports as native Google Docs through Kattakath Workspace.`
// Output-token budget per mode, a HARD stop. budget.spent() counts the WHOLE turn's output tokens
// (main loop included), so the guard measures from this workflow's start: on 2026-11-29 an
// absolute check tripped at 2,502,427 after a sourcer that used 117,590 subagent tokens. In an
// interactive session the delta still includes any main-loop output during the run; headless
// (the weekly run) the main loop is idle while the workflow runs.
// The caps are a judgement call, not a measurement; each run returns its spend, so the first
// metered runs should replace them.
const MODE = SMOKE ? 'smoke' : A.lite ? 'lite' : 'full'
const BUDGET = { smoke: 100000, lite: 250000, full: 500000 }
const CAP = A.maxOutputTokens || BUDGET[MODE]
const BASE = budget.spent()
const used = () => budget.spent() - BASE
const guard = (where) => {
  const spent = used()
  if (spent > CAP) throw new Error(`token budget exceeded after ${where}: ${spent} > ${CAP} output tokens (mode=${MODE})`)
  log(`tokens after ${where}: ${spent}/${CAP} (mode=${MODE})`)
}
const tokens = () => ({ mode: MODE, spent: used(), cap: CAP })
const run = (name, task, opts = {}) =>
  agent(
    `You are the \`${name}\` agent of the job-strategy team.\n` +
      `Your procedure is ${A.repo}/.claude/agents/${name}.md — read it once and follow it.\n\n${ctx}\n\n${task}`,
    {
      label: opts.label || name,
      phase: opts.phase,
      schema: opts.schema || STATUS,
      ...(A.agentTypes ? { agentType: name } : {}),
    },
  )

if (SMOKE) {
  if (!A.scope) throw new Error('smoke needs args.scope: one role folder')
  phase('Research')
  const s = await run('sourcer', 'SMOKE: wiring test, keep the sweep minimal. Return the files you wrote, the count of candidate roles kept, blocked boards, and a one-line note.', { phase: 'Research' })
  if (!s) throw new Error('smoke: sourcer returned nothing')
  guard('sourcer')
  phase('Synthesis')
  const d = await run('strategist', 'MODE=draft LITE=true SMOKE=true: one role only; cite approved rows from scripts/evidence.sh directly. Return the files you wrote, the number of shortlisted roles, and a one-line note.', { phase: 'Synthesis', label: 'strategist:draft' })
  if (!d) throw new Error('smoke: strategist draft returned nothing')
  guard('strategist')
  phase('Red team')
  const e = await run('evidence-auditor', 'Return the files you wrote, the number of findings, and a one-line note.', { phase: 'Red team' })
  if (!e) throw new Error('smoke: evidence-auditor returned nothing')
  return { smoke: true, dryRun: true, out: A.out, research: { sourcer: s }, draft: d, reviews: [e], tokens: tokens() }
}

phase('Pipeline')
const pipe = await run('pipeline-auditor', 'Return the files you wrote, the folder count, anything blocked (e.g. GMAIL), and a one-line note.', { phase: 'Pipeline' })
if (!pipe) throw new Error('pipeline-auditor returned nothing: pipeline truth runs first, so the run stops here')
log(`pipeline: ${pipe.note}`)
guard('pipeline')

// lite (ADR-0009 weekly run): pipeline truth + a fresh sweep + the strategist's draft. Market intel,
// positioning and the red team are the monthly full run's job; lite trades their depth for ~1/3
// of the tokens. The strategist then cites evidence.sh rows directly (no positioning.md).
const LITE = !!A.lite
phase('Research')
const research = await parallel([
  () => run('sourcer', 'Return the files you wrote, the count of candidate roles kept, blocked boards, and a one-line note.', { phase: 'Research' }),
  ...(LITE ? [] : [
    () => run('market-intel', 'Return the files you wrote, the count of cited sources, and a one-line note.', { phase: 'Research' }),
    () => run('positioning', 'Return the files you wrote, the count of approved proof points, and a one-line note.', { phase: 'Research' }),
  ]),
])
const [src, mkt, pos] = research
if (!LITE && !pos) throw new Error('positioning returned nothing: the shortlist cannot be evidence-cited without it')
if (LITE && !src) throw new Error('sourcer returned nothing: a lite run is a fresh sweep, so it stops here')
log(`research: sourcer=${src ? src.count : 'FAILED'}` + (LITE ? ' (lite: no market/positioning)' : ` market=${mkt ? mkt.count : 'FAILED'} positioning=${pos.count}`))

phase('Synthesis')
const draft = await run('strategist', `MODE=draft${LITE ? ' LITE=true: market.md and positioning.md are absent; cite approved rows from scripts/evidence.sh directly and keep the previous strategy.md lane unless pipeline.md or sourced.md changes it' : ''}. Return the files you wrote, the number of shortlisted roles, and a one-line note.`, { phase: 'Synthesis', label: 'strategist:draft' })
if (!draft) throw new Error('strategist draft returned nothing')
guard('draft')
if (LITE) {
  // Lite keeps ONE blind reviewer, the evidence auditor: the evidence gate is the system's core
  // promise (coordinator review, 2026-11-29). The hiring-manager and comp skeptics run monthly.
  phase('Red team')
  const ev = await run('evidence-auditor', 'Return the files you wrote, the number of findings, and a one-line note.', { phase: 'Red team' })
  if (!ev) throw new Error('evidence-auditor returned nothing: a lite run never publishes an unaudited shortlist')
  phase('Revise')
  guard('evidence-auditor')
  const rev = await run('strategist', 'MODE=revise LITE=true: only review-evidence.md exists; rule every EV finding. Return the counts of fixed, rebutted and open findings, the open findings one line each, and the files you wrote.', { phase: 'Revise', label: 'strategist:revise', schema: REVISED })
  return { lite: true, dryRun: DRY, out: A.out, pipeline: pipe, research: { sourcer: src }, draft, reviews: [ev], revised: rev, tokens: tokens() }
}

phase('Red team')
const reviews = await parallel(['hm-skeptic', 'evidence-auditor', 'comp-skeptic'].map((name) => () =>
  run(name, 'Return the files you wrote, the number of findings, and a one-line note.', { phase: 'Red team' })))
const missing = ['hm-skeptic', 'evidence-auditor', 'comp-skeptic'].filter((_, i) => !reviews[i])
if (missing.length) log(`red team: NO REVIEW from ${missing.join(', ')}; the revision rules on what exists`)
guard('red team')

phase('Revise')
const revised = await run('strategist', 'MODE=revise. Return the counts of fixed, rebutted and open findings, the open findings one line each, and the files you wrote.', { phase: 'Revise', label: 'strategist:revise', schema: REVISED })

return {
  dryRun: DRY,
  out: A.out,
  pipeline: pipe,
  research: { sourcer: src, market: mkt, positioning: pos },
  draft,
  reviews: reviews.map((r, i) => r || { missing: ['hm-skeptic', 'evidence-auditor', 'comp-skeptic'][i] }),
  revised,
  tokens: tokens(),
}
