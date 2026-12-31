# jsonresume-theme-kattakath

A one-column [JSON Resume](https://jsonresume.org) theme: Material 3 type, no dependencies, no
network requests. It is the web twin of the PDF theme one folder up, and takes its fonts, colours,
sizes and spacing from the same files. Why, and what publishing it needs:
[ADR-0015](../../docs/adr/0015-web-theme.md).

```bash
nix develop          # node, pyftsubset and $HOUSE_STYLE
cd theme/web
node build.mjs       # style.json + roles.json + fonts -> dist/style.js
node --test
```

To look at a page:

```bash
node -e 'import("./index.js").then(({render}) => console.log(render(JSON.parse(require("fs").readFileSync(process.argv[1], "utf8")))))' resume.json > /tmp/resume.html
```

A job with no end date shows its start date alone.

The code is MIT. The embedded Google Sans is under the SIL Open Font License (`dist/OFL.txt`);
"Google Sans" is a trademark of Google LLC, which does not sponsor or endorse this theme.
