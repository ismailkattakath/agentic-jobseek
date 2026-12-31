// Writes dist/css.js, from the house style's style.json and ../roles.json, and dist/fonts.js, the
// fonts as data. Runs at build time only; index.js never touches the disk or the network,
// which is what jsonresume.org asks of a theme (its CONTRIBUTING.md § Contributing Themes).
//
//   HOUSE_STYLE=<kattakath/skills>/plugins/house-style/skills/house-style node build.mjs
//
// `nix develop` exports HOUSE_STYLE and has pyftsubset (fonttools) on PATH.
import { execFileSync } from 'node:child_process';
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const here = import.meta.dirname;
const house = process.env.HOUSE_STYLE;
if (!house) throw new Error("HOUSE_STYLE is not set: run inside 'nix develop'");
const json = (path) => JSON.parse(readFileSync(path, 'utf8'));
const style = json(join(house, 'typst/local/house-style/1.0.0/style.json'));
const roles = json(join(here, '../roles.json'));

const need = (map, key, what) => {
  if (!(key in (map ?? {}))) throw new Error(`style.json has no ${what} "${key}"`);
  return map[key];
};

// The static cuts the PDF uses: 17pt for text sizes, the default cut for headings. Embedded, so a
// visitor's browser asks no font server for anything, and a printed page gets no Type 3 font
// (Chrome makes one from a variable font; ADR-0005 § 1).
const FACES = [
  ['Google Sans 17pt', 400, 'GoogleSans_17pt-Regular.ttf'],
  ['Google Sans 17pt', 500, 'GoogleSans_17pt-Medium.ttf'],
  ['Google Sans', 400, 'GoogleSans-Regular.ttf'],
];
// Latin with its accents, Greek, Cyrillic, punctuation, currency, arrows, common maths.
// Anything else falls back to the reader's system font.
const RANGES = 'U+20-7E,U+A0-24F,U+2B0-36F,U+370-3FF,U+400-45F,U+1E00-1EFF,U+2000-206F,U+20A0-20BF,U+2100-214F,U+2190-2199,U+2200-226F';
const fonts = join(house, 'fonts/google-sans');
const tmp = mkdtempSync(join(tmpdir(), 'theme-fonts-'));
const face = ([family, weight, file]) => {
  const out = join(tmp, `${file}.woff2`);
  execFileSync('pyftsubset', [join(fonts, file), `--unicodes=${RANGES}`, '--flavor=woff2', `--output-file=${out}`]);
  const data = readFileSync(out).toString('base64');
  return `@font-face{font-family:"${family}";font-weight:${weight};src:url(data:font/woff2;base64,${data}) format("woff2")}`;
};

// One spec px is --k: 0.75pt on paper, as in the PDF. On screen it is 1.125px, so 14px body type
// reads at 15.75px, close to a browser's own 16px default.
const px = (n) => (n === 0 ? '0' : `calc(${n}*var(--k))`);
const gap = (name) => px(need(style.space, need(roles.gap, name, 'gap'), 'space token'));
const colour = (name) => `#${need(style, name, 'colour')}`;
const type = (role) => {
  const t = need(style.scale, need(roles.type, role, 'role'), 'type token');
  const family = t.font ? `"${style[t.font]}"` : `"${style.font} 17pt"`;
  return `font:${t.weight} ${px(t.size)}/${px(t.lh)} ${family},Arial,Helvetica,sans-serif;letter-spacing:${px(t.track)}`;
};
const LETTER = 816; // US Letter's 8.5in in spec px, the PDF's page
const measure = LETTER - 2 * style.space[roles.gap.page_x];

// Room kept under a heading, so the lines after it start on the same page: three body lines and the
// gap above them. The padding makes the box that much taller when the browser decides whether it
// fits; the negative margin gives the space back. It is the one way that works in Chrome, Safari
// and Firefox: the last two ignore break-after:avoid (MDN, 2026-12).
const body = need(style.scale, need(roles.type, 'body', 'role'), 'type token');
const room = 3 * body.lh + need(style.space, need(roles.gap, 'context', 'gap'), 'space token');

const css = `
:root{--k:1.125px}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;text-size-adjust:100%}
body{margin:0;background:#fff;color:${colour('text')};border-top:${gap('strip')} solid ${colour('primary')};${type('body')}}
.page{max-width:calc(${measure}*var(--k) + 48px);margin:0 auto;padding:${gap('page_y')} 24px}
h1,h2,h3,p,ul{margin:0}
h1{${type('name')}}
h2{${type('section')};margin:${gap('section_above')} 0 ${gap('section_below')}}
h3{${type('entry')}}
h3+.meta,.head+*{margin-top:${gap('entry_below')}}
h2:last-child{margin-bottom:0}
.entry+.entry{margin-top:${gap('entry_above')}}
.label{${type('entry')}}
.meta{${type('label')};color:${colour('meta')}}
header .meta{color:${colour('text')}}
.context{margin:${gap('context')} 0;color:${colour('meta')}}
p+p,ul+p{margin-top:${gap('paragraph')}}
header p+p{margin-top:0}
ul{padding-inline-start:calc(.65em + ${gap('bullet')})}
b,strong,em{font-weight:500;font-style:normal}
code{font:inherit}
.group{padding-inline-start:${gap('skill_indent')};text-indent:calc(-1*${gap('skill_indent')})}
.group+.group{margin-top:${gap('skill')}}
a{color:${colour('primary')};text-decoration:underline;text-underline-offset:.15em}
p,li,h1,h2,h3{overflow-wrap:break-word}
a{overflow-wrap:anywhere}
@page{margin:${style.space[roles.gap.page_y] * 0.75}pt ${style.space[roles.gap.page_x] * 0.75}pt;@top-left{content:""}@bottom-left{content:""}}
@media print{
:root{--k:.75pt}
body{border:0}
.page{max-width:none;padding:0}
p,li{orphans:2;widows:2}
.head,.whole,li+li{break-inside:avoid}
.head>*{break-after:auto}
.more{padding-bottom:${px(room)};margin-bottom:${px(-room)}}
}
`.trim();

try {
  mkdirSync(join(here, 'dist'), { recursive: true });
  const fontFaces = FACES.map(face).join('\n');
  writeFileSync(join(here, 'dist/css.js'), `export default \`\n${css}\n\`;\n`); // readable: reviewers read it
  writeFileSync(join(here, 'dist/fonts.js'), `export default ${JSON.stringify(fontFaces)};\n`);
  for (const f of ['OFL.txt', 'TRADEMARKS.md']) copyFileSync(join(fonts, f), join(here, 'dist', f));
  console.log(`dist: css ${css.length} bytes, fonts ${Math.round(fontFaces.length / 1024)} KB`);
} finally {
  rmSync(tmp, { recursive: true, force: true });
}
