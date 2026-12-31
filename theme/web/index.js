// JSON Resume → one HTML page, in the PDF theme's layout (../lib.typ, ../resume.typ).
// Pure: a resume in, a string out. Every value is escaped, because anyone can write a resume.
import style from './dist/style.js';

const esc = (v) =>
  String(v).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const text = (v) => (typeof v === 'string' || typeof v === 'number' ? String(v).trim() : '');
const list = (v) => (Array.isArray(v) ? v.filter((x) => x !== null && x !== undefined) : []);
const texts = (v) => list(v).map(text).filter(Boolean);
const join = (parts, separator) => parts.filter(Boolean).join(separator);

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const month = (v) => {
  const [, y, m] = text(v).match(/^(\d{4})-(\d{2})/) ?? [];
  return MONTHS[m - 1] ? `${MONTHS[m - 1]} ${y}` : text(v);
};
// No end date: the start date alone, never "Present" (the operator's rule, 2026-12-24).
const span = (e) => esc(join([month(e.startDate), month(e.endDate)], ' – '));

const bare = (url) => url.replace(/^https?:\/\/(www\.)?/, '').replace(/\/+$/, '');
const link = (v) => {
  const url = text(v);
  if (!url) return '';
  if (!/^https?:\/\/[^\s]+$/i.test(url)) return esc(url); // javascript:, data: and the like stay text
  return `<a href="${esc(url)}">${esc(bare(url))}</a>`;
};

const p = (html, cls) => (html ? `<p${cls ? ` class="${cls}"` : ''}>${html}</p>` : '');
const bullets = (v) => {
  const items = texts(v);
  return items.length ? `<ul>${items.map((i) => `<li>${esc(i)}</li>`).join('')}</ul>` : '';
};
const section = (title, body) => (body ? `<section><h2>${title}</h2>${body}</section>` : '');
const entry = ({ title, meta = [], context, items }) =>
  `<div class="entry"><h3>${esc(join(title.map(text), ' — '))}</h3>${p(join(meta, ' · '), 'meta')}${p(esc(text(context)), 'context')}${bullets(items)}</div>`;
const entries = (v, map) => list(v).map((e) => entry(map(e))).join('');
const groups = (v, name, words) =>
  list(v)
    .map((g) => {
      const label = text(g[name]);
      const rest = esc(join(words(g), ', '));
      return p(join([label && `<b>${esc(label)}${rest ? ':' : ''}</b>`, rest], ' '), 'group');
    })
    .join('');

const header = (b) => {
  const phone = text(b.phone);
  const email = text(b.email);
  const reach = [
    email && `<a href="mailto:${esc(email)}">${esc(email)}</a>`,
    phone && `<a href="tel:${esc(phone.replace(/[^\d+]/g, ''))}">${esc(phone)}</a>`,
    esc(text(b.location?.city)), // the city only, as on the PDF
  ];
  const read = [link(b.url), ...list(b.profiles).map((x) => link(x.url) || esc(join([text(x.network), text(x.username)], ': ')))];
  const contact = join([join(reach, ' · '), join(read, ' · ')], '<br>');
  return `<header><h1>${esc(text(b.name))}</h1>${p(esc(text(b.label)), 'label')}${p(contact, 'meta')}</header>`;
};

export const render = (resume) => {
  const r = resume ?? {};
  const b = r.basics ?? {};
  const name = text(b.name);
  const body = [
    header(b),
    section('Summary', p(esc(text(b.summary)))),
    section('Skills', groups(r.skills, 'name', (s) => (texts(s.keywords).length ? texts(s.keywords) : [text(s.level)]))),
    section('Experience', entries(r.work, (w) => ({
      title: [w.position, w.name ?? w.company], meta: [span(w), link(w.url)], context: w.summary, items: w.highlights,
    }))),
    section('Projects', entries(r.projects, (x) => ({
      title: [x.name, texts(x.roles).join(', ')], meta: [span(x), link(x.url)], context: x.description ?? x.summary, items: x.highlights,
    }))),
    section('Education', entries(r.education, (e) => ({
      title: [join([text(e.studyType), text(e.area)], ', '), e.institution],
      meta: [span(e), link(e.url), esc(text(e.score))], items: e.courses,
    }))),
    // Not on the PDF: jsonresume.org asks a theme to render every section it is given.
    section('Certificates', entries(r.certificates, (c) => ({
      title: [c.name, c.issuer], meta: [esc(month(c.date)), link(c.url)],
    }))),
    section('Awards', entries(r.awards, (a) => ({
      title: [a.title, a.awarder], meta: [esc(month(a.date))], context: a.summary,
    }))),
    section('Publications', entries(r.publications, (x) => ({
      title: [x.name, x.publisher], meta: [esc(month(x.releaseDate)), link(x.url)], context: x.summary,
    }))),
    section('Volunteering', entries(r.volunteer, (v) => ({
      title: [v.position, v.organization], meta: [span(v), link(v.url)], context: v.summary, items: v.highlights,
    }))),
    section('Languages', groups(r.languages, 'language', (l) => [text(l.fluency)])),
    section('Interests', groups(r.interests, 'name', (i) => texts(i.keywords))),
    section('References', list(r.references).map((x) => p(esc(join([text(x.reference), text(x.name)], ' — ')))).join('')),
  ].join('');
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(join([name, 'Resume'], ' — '))}</title>
${text(b.label) ? `<meta name="description" content="${esc(join([name, text(b.label)], ', '))}">` : ''}
<style>${style}</style>
</head>
<body><main class="page">${body}</main></body>
</html>
`;
};

export default { render };
