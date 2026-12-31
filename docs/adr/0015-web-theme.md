# ADR-0015 — A web theme for jsonresume.org, on the PDF theme's tokens

**Status:** proposed, 2026-12-30; hardened before publishing, 2026-12-31 (§ Contract). Extends ADR-0005, which made the PDF theme and left the hosted
page on someone else's HTML theme.

## Decision

- **`theme/web/` is an npm-shaped JSON Resume theme** (`jsonresume-theme-kattakath`): `render(resume)`
  returns one HTML page. It is `"private": true` until the operator says publish.
- **One look, three renderers.** Values live once, in house-style's `style.json`
  (`github:kattakath/skills`); which token plays which part lives once, in `theme/roles.json`.

  | Reads the values | Output |
  |---|---|
  | `theme/lib.typ` (Typst) | the ATS PDF |
  | `theme/web/build.mjs` | the web page |
  | house-style's `doc_style.py` | Google Docs |

- **Start date only** for a job with no end date, never "Present" (operator, 2026-12-24).

## Why, and what it beat

- **An existing gallery theme.** Seven tried on the master, 2026-12-30: stackoverflow, elegant, even,
  kendall, professional and macchiato print "Present" or "Current" for a job with no end date; `flat`
  does not, but prints raw dates (`2026-03-01 —`). The rest of the gallery was not tried.
- **`@jsonresume/core` and their generator.** It brings React and styled-components for one page of
  static HTML, and its own tokens, which would be a second copy of ours. This theme has no
  dependencies.
- **Google Fonts by URL.** They serve the variable file, which Chrome turns into Type 3 in a printed
  PDF (ADR-0005 § 1), and every visitor's browser would call Google. The build embeds the same
  static cuts the PDF uses, cut down to Latin, Greek and Cyrillic (about 150 KB in all).

## Contract (2026-12-31)

The operator: "the most stable [template] and respecting schema while being within its bounds of
design decisions (no photo regardless of the value for example)". So the web theme answers to the
schema, and differs from the PDF where they disagree:

| Rule | Why |
|---|---|
| Every schema field is shown, or is on a written list with its reason | The first version dropped about 30 fields in silence. `test/schema.test.mjs` generates resumes from `schema.json` 1.11.0 and fails on any other loss |
| Region, country, project type and per-entry keywords are shown | The PDF hides them: it shows the city only, and hiding keywords took it from 6 pages to 5 (ADR-0005 § 5). A published theme can't decide that for other people's resumes |
| Any JSON renders a page | jsonresume.org repairs resumes before a theme sees them; the CLI and other hosts don't |
| The page break rule is one box, `.head`, with room kept under it | Safari and Firefox ignore `break-after:avoid`. In Chrome that rule, on a date line that ends its entry, glued whole sections together |
| No paper size | `size:letter` left A4 readers with no choice |
| Markdown marks open and close only at a word's edge | `@jsonresume/utils` reads `f(*args, **kwargs)` as emphasis, and `**a _b** c_` gives badly nested HTML |

**Print check (2026-12-31).** Node can't lay out a page, so this was checked by hand in Chrome: the
print styles at paper width, in columns one page high, which break by the same rules as pages. Seven
resumes, each pushed down in 25 steps, on Letter and A4: no title left alone, no short entry split,
nothing cut off or overlapping. With the `.more` and `.whole` rules switched off, the same check found
31 titles left alone in three of those resumes on Letter alone, so it does see the fault. Repeat it
when those rules or `room` in `build.mjs` change. Safari and Firefox were not run.

Still different: the PDF prints "– Present" for a current job (ADR-0005 § 4.1); this theme never does.

## What jsonresume.org needs

From its `CONTRIBUTING.md` and `packages/resume-themes` (read at `8e98840`, 2026-12-21):

1. Publish to npm, then open an issue with the package name and its source. They read the code and
   pin an **exact version**.
2. A theme must render every section, escape text, and touch neither disk nor network. The tests in
   `theme/web/test/` check each.
3. Then `"meta": {"theme": "kattakath"}` in the master makes it the default at
   `jsonresume.org/@ismailkattakath`.

**The cost:** the tokens are built into the package. A change to `style.json` reaches the PDF with
the next `flake.lock` update, but reaches the web page only with a new version and a new pin there.

## Limits

- Its host writes a blank `summary` over a project's `description` before any theme runs, so that
  text is lost in every theme there.
- `jsonresume.org/@<user>.pdf` prints this page through Chrome. The PDF that goes to an employer
  stays the Typst one, gated by `theme-check.py`.
- The photo (`basics.image`) is left out, as on the PDF.
