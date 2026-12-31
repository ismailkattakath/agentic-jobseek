# jsonresume-theme-kattakath

A one-column [JSON Resume](https://jsonresume.org) theme that shows every field in the schema, copes
with any field being blank or odd, and prints cleanly from the browser. Material 3 type, no
dependencies, no network requests, no photo.

```js
import { render } from 'jsonresume-theme-kattakath';
const html = render(resume); // one complete page
```

## Fields

Every field is optional and works alone. Blank (missing, `null`, `""`, spaces, an empty list) leaves
nothing behind. A value of the wrong type is read the obvious way or skipped.

| Field | Shown as |
|---|---|
| Dates | `Mar 2026`, or `2026`; both ends as `Aug 2024 – Mar 2026`. `March 2026`, `03/2026` and timestamps are read too; anything else is shown as written |
| Start with no end | The start alone. **"Present" is never printed**, even when the file says it, in English or another common language |
| End with no start | `Until Jan 2020`. For a degree the end stands alone, and a lone start is `From Sep 2022` |
| Location | City, region, country |
| `work[].type` | `Full-time`. A `career-break` says "Career break" |
| `keywords` and `skills` of an entry | One "Skills:" line; references are looked up in the top-level skills |
| `skills[].level`, `languages[].scale` | `Web (Expert): …`, `French: Fluent (CEFR C1)` |
| `projects[].summary` | Wins over the older `description` |
| `references[].availableOnRequest` | "available on request" in place of the text |
| Prose (`summary`, `highlights`, project `description`) | Inline Markdown: bold, emphasis (both as medium weight), code, links |
| `url` | A link showing the bare address; `github.com/ada` gets its `https://` |
| `phone`, `email` | A link only when the value is exactly one number or address |

**Left out on purpose:** `basics.image`, street addresses and postal codes (and a `basics.location`
written as one text with a number in it), a profile's network when its address already says it, `skills[].id`, `meta`, `custom`. The list with reasons is `HIDDEN` in
`test/schema.test.mjs`: the test builds resumes from the schema and fails if any other field vanishes.

**Limits:** section titles, month names and labels are English. Firefox and Safari add their own date
and address to a printed page unless the reader turns that off; Chrome and Edge don't.

## Printing

Letter and A4, whichever the reader picks. A title never ends a page: a short entry is kept whole, and
a longer one keeps room for the three lines after its title, in a way that Chrome, Safari and Firefox
all follow.

## Build

It is the web twin of the PDF theme one folder up, and takes its fonts, colours, sizes and spacing
from the same files ([ADR-0015](../../docs/adr/0015-web-theme.md)).

```bash
nix develop          # node, pyftsubset and $HOUSE_STYLE
cd theme/web
npm run build        # style.json + roles.json + fonts -> dist/
npm test
```

To publish: raise `version` here, merge, then from the repo's root run
`nix develop -c npm publish ./theme/web`. It builds and tests first. jsonresume.org pins an exact
version, so each release also needs a new pin there.

The code is MIT (`LICENSE`). The embedded Google Sans is under the SIL Open Font License
(`dist/OFL.txt`); "Google Sans" is a trademark of Google LLC, which does not sponsor or endorse this
theme.
