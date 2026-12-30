// agentic-jobseek's own résumé theme: JSON Resume → tagged PDF (PDF/UA-1), Material 3 design.
// Why Typst, the measurements behind every choice, and what it beat: docs/adr/0005-own-theme.md.
//
// The résumé arrives as a build INPUT, never a file in this tree (rules/no-data-here.md):
//   typst compile --input resume="$(cat resume.json)" theme/resume.typ out.pdf
#let resume-text = sys.inputs.at("resume", default: none)
#assert(resume-text != none, message: "pass --input resume=<JSON Resume text>")
#let r = json(bytes(resume-text))
#let b = r.at("basics", default: (:))
#let get(d, key) = d.at(key, default: none)
#let many(d, key) = d.at(key, default: ())

// ── Tokens: the house-style Typst package (github:kattakath/skills, plugins/house-style) ─────
// Fonts, colours, the Material 3 print scale, the spacing scale and `tok`/`styled` all come
// from it, so this résumé, the long-form PDFs and the Google Docs share one definition. The
// reasoning behind each token (type roles, px × 0.75 = pt, optical sizes, colour roles, the
// exact line pitch) is in docs/adr/0005-own-theme.md § 4. Only the role → token map is ours.
#import "@local/house-style:1.0.0": color, font, k, scale, space, styled, tok
#let T = (
  name: scale.display-small,
  // One M3 step below Headline Small: Title Large (22/28, M3 baseline type scale). house-style
  // has no title-large token, so the values sit here (ADR-0005 § 4.1, a paper-specific deviation).
  section: (size: 22, lh: 28, track: 0, weight: 400, font: scale.headline-small.font),
  entry: scale.title-medium, // jobs, projects
  body: scale.body-medium, // Emphasized = weight 500
  label: scale.label-medium, // dates, roles, contact
)

#let months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
#let fmt(d) = if d.len() >= 7 {
  months.at(int(d.slice(5, 7)) - 1) + " " + d.slice(0, 4)
} else { d }
// `current: true` (a job): no end date reads "<start> – Present" (operator, 2026-12-30).
// Anything else with no end date prints its start date alone.
#let span(e, current: false) = {
  let dates = (get(e, "startDate"), get(e, "endDate")).filter(d => d != none)
  if dates.len() == 0 { return none }
  let s = dates.map(fmt).join(" – ")
  if current and get(e, "endDate") == none { s + " – Present" } else { s }
}
#let bare(u) = u.replace("https://", "").replace("http://", "").replace(regex("^www\."), "").trim("/")
#let url-link(u) = link(u, bare(u))
// Join the present (non-none) parts with a separator.
#let joined(parts, sep) = parts.filter(p => p != none).join(sep)

// PDF metadata (operator, 2026-12-30): Title "<Name> — Resume — <Role>" in plain ASCII "Resume",
// Keywords only from the visible text (scripts/pdf-keywords.py picks them; pdf-gate.py checks
// each one is in the extracted text), no Subject. The date comes from --creation-timestamp.
#let role-input = sys.inputs.at("role", default: none)
#let kw-input = json(bytes(sys.inputs.at("pdfkeywords", default: "[]")))
#let setup(doc, kind: "Resume") = {
  let name = b.at("name", default: "")
  let title = (name, kind, role-input).filter(p => p != none and p != "").join(" — ")
  set document(title: title, author: name, keywords: kw-input)
  set page(paper: "us-letter", margin: (x: space(1200), y: space(600))) // 1in sides, 0.5in top/bottom
  // Primary strip along the top edge of every page: a page background, so a tagged-PDF artifact.
  set page(background: place(top + left, rect(width: 100%, height: space(100), fill: color.primary)))
  set text(lang: "en", region: "CA", font: font, hyphenate: false, fill: color.text, ..tok(T.body))
  set par(justify: false, leading: 0pt, spacing: space(125))
  set list(spacing: space(0), indent: space(0), body-indent: space(100))
  set strong(delta: 100) // 400 → 500 = Emphasized Body Medium
  // Never break a line inside a hyphen or slash compound: extractors join "event-" + "driven"
  // into "eventdriven" and split "Python/" + "FastAPI" into "Python/ FastAPI" (both measured).
  // Boxing keeps the real characters in the text; only line breaking changes.
  show regex("~?[A-Za-z0-9.]+([-/][A-Za-z0-9.]+)+"): it => box(it)
  show link: it => underline(text(fill: color.primary, it))
  show heading.where(level: 1): it => block(below: space(0), styled(T.name, it.body))
  // No divider between sections (ADR-0005 § 4.1): the heading's own size and space carry the
  // break, and the rule cost height in every section.
  show heading.where(level: 2): it => block(above: space(300), below: space(100), styled(T.section, it.body))
  // `below` ≥ space100: PDFKit glued a heading to the line under it at a ~2pt gap (measured).
  show heading.where(level: 3): it => block(above: space(200), below: space(100), styled(T.entry, it.body))
  doc
}

// The one meta line under every entry heading: "date · link" (Experience, Projects, Education).
#let meta(body) = styled(T.label, text(fill: color.meta, body))
// A role's context line ("Takeoff: …"): its own paragraph under the meta line, in the meta
// colour, so it never runs into the dates. The family has no italic cut, so colour carries it.
#let context-line(body) = block(above: space(100), below: space(100), text(fill: color.meta, body))

#let header() = {
  heading(level: 1, b.at("name", default: ""))
  // The label is ONE line or the build fails: a wrapped headline reads as two titles. Width is
  // measured, not counted (85 characters fit, 81 wrapped; glyph widths differ). The fix is in
  // the tailor: drop the last focus term; never shrink the type. Its wording is
  // scripts/label-check.py's rule: "<level> Engineer · <focus>", never the posting's title.
  if get(b, "label") != none {
    context {
      let l = styled(T.entry, b.label)
      let w = measure(l).width
      let avail = page.width - 2 * space(1200)
      assert(
        w <= avail,
        message: "basics.label wraps ("
          + str(calc.round(w / avail * 100))
          + "% of the line): drop the last focus term",
      )
      l
    }
    linebreak()
  }
  let loc = b.at("location", default: (:))
  // Two deliberate lines (operator, 2026-12-30): how to reach me, then where to read more.
  let reach = (
    if get(b, "email") != none { link("mailto:" + b.email, b.email) },
    if get(b, "phone") != none { [#b.phone] },
    if get(loc, "city") != none { [#loc.city] }, // city only; region/country stay in the JSON
  )
  let read = (
    if get(b, "url") != none { url-link(b.url) },
    if get(b, "calendar") != none { url-link(b.calendar) },
    ..many(b, "profiles").map(p => if get(p, "url") != none { url-link(p.url) }),
  )
  styled(T.label, (joined(reach, " · "), joined(read, " · ")).filter(l => l != none).join(linebreak()))
}

// Per-entry Keywords lines: hidden by default (their distinct terms belong in skills);
// `--input keywords=show` brings them back.
#let show-kw = sys.inputs.at("keywords", default: "hide") == "show"
#let keywords(e) = if show-kw and many(e, "keywords").len() > 0 [*Keywords:* #e.keywords.join(", ")]

#let summary() = if get(b, "summary") != none [== Summary
  #b.summary]

#let experience() = if many(r, "work").len() > 0 [== Experience
  #for w in r.work [
    === #joined((get(w, "position"), get(w, "name")), " — ")
    #meta(joined((span(w, current: true), if get(w, "url") != none { url-link(w.url) }), " · "))
    #if get(w, "summary") != none { context-line(w.summary) }
    #list(..many(w, "highlights"))
    #keywords(w)
  ]]

#let projects() = if many(r, "projects").len() > 0 [== Projects
  #for p in r.projects [
    === #joined((get(p, "name"), many(p, "roles").join(", ")), " — ")
    #meta(joined((span(p), if get(p, "url") != none { url-link(p.url) }), " · "))
    #if get(p, "description") != none { context-line(p.description) }
    #list(..many(p, "highlights"))
    #keywords(p)
  ]]

// One paragraph per group with a hanging indent: group names form a scannable left edge while
// the text stays one flow (side-by-side cells misread in pdftotext — measured).
#let skills() = if many(r, "skills").len() > 0 [== Skills
  #set par(hanging-indent: space(300), spacing: space(50))
  #for s in r.skills [
    *#get(s, "name"):* #many(s, "keywords").join(", ")

  ]]

#let education() = if many(r, "education").len() > 0 [== Education
  #for e in r.education [
    // Like a job: "<degree> — <institution>", then the one "date · link" meta line.
    === #joined((joined((get(e, "studyType"), get(e, "area")), ", "), get(e, "institution")), " — ")
    #meta(joined((span(e), if get(e, "url") != none { url-link(e.url) }), " · "))
  ]]
