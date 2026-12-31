// JSON Resume → one HTML page, in the PDF theme's layout (../lib.typ, ../resume.typ).
// Pure: a resume in, a string out. No clock, disk or network, and the input is never changed.
// What each field does, and which are left out on purpose: README.md § Fields.
import css from './dist/css.js';
import fonts from './dist/fonts.js';
import {
  date, doi, esc, first, isObject, items, join, link, list, mail, objects, paragraphs, phone, place, series, shown, span, text, texts,
} from './text.js';

const MARKDOWN = { markdown: true }; // the fields SPEC § 2 names; every other field is literal
const p = (html, cls) => (html ? `<p${cls ? ` class="${cls}"` : ''}>${html}</p>` : '');
/** Facts on one line. Each is isolated, so a right-to-left one can't reorder its neighbours. */
const facts = (parts) => parts.filter(Boolean).map((html) => `<bdi>${html}</bdi>`).join(' · ');
const bullets = (v, options) => {
  const all = items(v, options);
  return all.length ? `<ul>${all.map((i) => `<li>${i}</li>`).join('')}</ul>` : '';
};
/** "Label (note): a, b", with whichever parts there are. */
const line = ({ label, note, values }) => {
  const end = esc(series(values));
  if (!label) return p(join([end, end && note ? `(${esc(note)})` : esc(note ?? '')], ' '), 'group');
  const colon = end ? ':' : '';
  return p(`<b>${esc(label)}${note ? '' : colon}</b>${note ? ` (${esc(note)})${colon}` : ''}${end ? ` ${end}` : ''}`, 'group');
};
const labelled = (label, values) => (values.length ? line({ label, values }) : '');

// ── Page structure ─────────────────────────────────────────────────────────────────────────────
// What a page break must not do is leave a title behind. `.head` is a title with its facts, kept in
// one piece; with it goes the first section title. A short entry is kept whole (`.whole`). A longer
// one keeps room under its head for the lines that follow (`.more`, build.mjs). A head so long that
// it may have to split gives up that room. `.gap` is the space under a head that ends on a title.
const visible = (html) => html.replace(/<[^>]*>/g, '').length;
const isShort = (html) => visible(html) <= 280 && (html.match(/<(?:p|li|br)\b/g) ?? []).length <= 4;
const block = (title, { heading = '', meta = '', rest = '' }) => {
  const h2 = title ? `<h2>${title}</h2>` : '';
  const head = `${h2}${heading ? `<h3>${heading}</h3>` : ''}${p(meta, 'meta')}`;
  if (!head) return rest;
  const long = rest && !isShort(rest) && visible(heading + meta) < 600;
  return `<div class="${join(['head', !meta && rest && 'gap', long && 'more'], ' ')}">${head}</div>${rest}`;
};
/** A section, or nothing when no entry has anything to show. */
const section = (title, entries) => {
  const filled = entries.filter((e) => e.heading || e.meta || e.rest).map((e) => ({ rest: '', ...e }));
  if (!filled.length) return '';
  return `<section>${filled.map((e, i) => `<div class="entry${isShort(e.rest) ? ' whole' : ''}">${block(i ? '' : title, e)}</div>`).join('')}</section>`;
};
const prose = (title, html) => section(title, [{ rest: html }]);

/** An entry: its title, or its dates when it has none; the facts line; then text, bullets, labels. */
const entry = ({ title, dates = '', meta = [], context = [], items = '', labels = [] }) => {
  const heading = join(title, ' — ');
  return {
    heading: esc(heading || dates),
    meta: facts([heading && esc(dates), ...meta]),
    rest: [...context.map((html) => p(html, 'context')), items, ...labels].join(''),
  };
};
const lines = (html) => html.map((x) => p(x)).join('');

// ── Fields that need a rule ────────────────────────────────────────────────────────────────────
// The values the schema suggests get a capital; anything else ("iOS app") stays as written.
const TYPES = new Map([
  'Full-time', 'Part-time', 'Contract', 'Freelance', 'Internship', 'Temporary',
  'Volunteering', 'Presentation', 'Talk', 'Application', 'Conference', 'Article', 'Book', 'Patent', 'Thesis',
].map((t) => [t.toLowerCase(), t]));
const type = (v) => TYPES.get(text(v).toLowerCase()) ?? text(v);
const isBreak = (v) => /^career[\s-]?break$/i.test(text(v));
const saysBreak = (v) => /career[\s-]?break/i.test(v);

/** The skills an entry used: its keywords, then its skill references (SPEC § 3), each once. */
const used = (e, skills) => {
  const refs = list(e.skills).map((s) => {
    if (!isObject(s)) return skills.get(text(s)) ?? text(s);
    const detail = series([text(s.level), ...texts(s.keywords)].filter(Boolean));
    return join([text(s.name), text(s.name) && detail ? `(${detail})` : detail], ' ');
  });
  return labelled('Skills', [...new Set([...texts(e.keywords), ...refs.filter(Boolean)])]);
};
const numbered = (label, v) => (/^\d/.test(v) ? `${label} ${v}` : v);
/** "ISBN 978…", without saying it twice. */
const named = (label, v) => (v.toLowerCase().startsWith(label.toLowerCase()) ? v : `${label} ${v}`);
const IDS = new Map([['isbn', 'ISBN'], ['arxiv', 'arXiv'], ['pmid', 'PMID']]);

const role = (skills, organisation) => (w) => {
  const title = [text(w.position), organisation(w)].filter(Boolean);
  const kind = isBreak(w.type) ? 'Career break' : type(w.type);
  if (!title.length && isBreak(w.type)) title.push(kind);
  return entry({
    title,
    dates: span(w.startDate, w.endDate),
    meta: [esc(place(w.location)), isBreak(w.type) && title.some(saysBreak) ? '' : esc(kind), link(first(w.url, w.website))],
    context: [...paragraphs(w.description), ...paragraphs(w.summary, MARKDOWN)],
    items: bullets(w.highlights, MARKDOWN),
    labels: [used(w, skills)],
  });
};
const project = (skills) => (x) => entry({
  title: [text(x.name), series(texts(x.roles))].filter(Boolean),
  dates: span(x.startDate, x.endDate, { once: true }),
  meta: [esc(type(x.type)), esc(text(x.entity)), link(first(x.url, x.website))],
  context: paragraphs(first(x.summary, x.description), MARKDOWN), // summary wins (SPEC § 3)
  items: bullets(x.highlights, MARKDOWN),
  labels: [used(x, skills)],
});
const degree = (skills) => (e) => {
  const score = first(e.score, e.gpa);
  return entry({
    title: [join([text(e.studyType), text(e.area)], ', '), text(e.institution)].filter(Boolean),
    dates: span(e.startDate, e.endDate, { degree: true }),
    meta: [esc(place(e.location)), esc(score && !/gpa|grade|score/i.test(score) ? `Grade: ${score}` : score), link(first(e.url, e.website))],
    context: paragraphs(e.summary, MARKDOWN),
    labels: [labelled('Courses', texts(e.courses)), used(e, skills)],
  });
};
const certificate = (c) => {
  const expiry = date(c.expiryDate);
  const id = text(c.credentialId);
  return entry({
    title: [text(c.name), text(c.issuer)].filter(Boolean),
    dates: date(c.date).label,
    meta: [
      esc(expiry.known ? `Valid until ${expiry.label}` : expiry.label && (/^(?:no|does|valid|expire)/i.test(expiry.label) ? expiry.label : `Expires: ${expiry.label}`)),
      esc(id && !/^(?:credential|id)\b/i.test(id) ? `Credential ID ${id}` : id),
      link(first(c.url, c.website)),
    ],
    context: paragraphs(c.summary, MARKDOWN),
  });
};
const award = (a) => entry({
  title: [text(a.title), text(a.awarder)].filter(Boolean),
  dates: date(a.date).label,
  context: paragraphs(a.summary, MARKDOWN),
});
const publication = (x) => {
  const ids = isObject(x.identifiers) ? x.identifiers : {};
  const paper = doi(ids.doi);
  const url = first(x.url, x.website);
  const pages = text(x.pages);
  return entry({
    title: [text(x.name), text(x.publisher)].filter(Boolean),
    dates: date(x.releaseDate).label,
    meta: [
      esc(type(x.type)),
      esc(join([numbered('vol.', text(x.volume)), numbered('no.', text(x.issue)), numbered(/^\d+$/.test(pages) ? 'p.' : 'pp.', pages)], ', ')),
      paper.html,
      ...Object.entries(ids).filter(([k, v]) => k !== 'doi' && text(v)).map(([k, v]) => esc(named(IDS.get(k) ?? text(k), text(v)))),
      url === paper.url ? '' : link(url),
    ],
    context: [esc(series(texts(x.authors))), ...paragraphs(x.summary, MARKDOWN)].filter(Boolean),
  });
};
const reference = (x) => {
  const from = join([text(x.name), text(x.relationship), text(x.organization), date(x.date).label], ', ');
  if (x.availableOnRequest === true) return { rest: p(esc(from ? `${from}: available on request` : 'Available on request')) };
  const quote = paragraphs(x.reference);
  return { rest: `${lines(quote)}${p(esc(from && quote.length ? `— ${from}` : from))}` };
};

/** One-line groups. A bare word in the list is read as the name. */
const groups = (v, map) => list(v).map((g) => map(isObject(g) ? g : { name: g, language: g }));
const oneLiners = (title, v, map) => prose(title, groups(v, map).filter((g) => g.label || g.note || g.values.length).map(line).join(''));
const fluency = (l) => {
  const [label, level] = [text(l.fluency), text(l.scale?.level)];
  const scale = level && join([text(l.scale.framework), level], ' ');
  if (!label || !scale) return label || scale;
  return label.toLowerCase().includes(level.toLowerCase()) ? label : `${label} (${scale})`;
};

/** A profile's address usually says which network and who. What it doesn't say goes in front of it. */
const letters = (v) => v.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
const profile = (x) => {
  const [url, network, username] = [first(x.url, x.website), text(x.network), text(x.username)];
  const says = (v) => letters(url).includes(letters(v));
  if (url && says(username)) return says(network) ? link(url) : link(url, `${network}: ${shown(url)}`);
  return link(url, username && join([network, username], ': '));
};

const header = (b) => {
  const reach = facts([mail(b.email), phone(b.phone), esc(isObject(b.location) || !/\d/.test(text(b.location)) ? place(b.location) : '')]);
  const read = facts([link(first(b.url, b.website)), ...objects(b.profiles).map(profile)]);
  const name = esc(text(b.name));
  const html = `${name && `<h1>${name}</h1>`}${p(esc(text(b.label)), 'label')}${p(join([reach, read], '<br>'), 'meta')}`;
  return html && `<header>${html}</header>`;
};

/** Right-to-left by the tag's script when it names one ("ku-Arab", "ar-Latn"), else by its language. */
const isRtl = (tag) => {
  const script = tag.match(/-([a-z]{4})(?=-|$)/i)?.[1];
  return script ? /^(?:arab|hebr|syrc|thaa|nkoo|adlm)$/i.test(script) : /^(?:ar|arc|ckb|dv|fa|he|ps|sd|ug|ur|yi)(?:-|$)/i.test(tag);
};

export const render = (resume) => {
  const r = isObject(resume) ? resume : {};
  const b = isObject(r.basics) ? r.basics : {};
  const skills = new Map(objects(r.skills).map((s) => [text(s.id), text(s.name)]).filter(([id, name]) => id && name));
  const tag = text(isObject(r.meta) ? r.meta.language : '').replaceAll('_', '-');
  const lang = /^[a-z]{2,3}(?:-[a-z0-9]{2,8}){0,4}$/i.test(tag) ? tag : 'en';
  const name = text(b.name).replaceAll('\n', ' ');
  const about = join([name, text(b.label)], ', ');
  const body = [
    header(b),
    prose('Summary', lines(paragraphs(b.summary, MARKDOWN))),
    prose('Objective', lines(paragraphs(r.objective))),
    oneLiners('Skills', r.skills, (s) => ({ label: text(s.name), note: text(s.level), values: texts(s.keywords) })),
    section('Experience', objects(r.work).map(role(skills, (w) => first(w.name, w.company)))),
    section('Projects', objects(r.projects).map(project(skills))),
    section('Education', objects(r.education).map(degree(skills))),
    // Not on the PDF: jsonresume.org asks a theme to render every section it is given.
    section('Certificates', objects(r.certificates).map(certificate)),
    section('Awards', objects(r.awards).map(award)),
    section('Publications', objects(r.publications).map(publication)),
    section('Volunteering', objects(r.volunteer).map(role(skills, (v) => text(v.organization)))),
    oneLiners('Languages', r.languages, (l) => ({ label: text(l.language), values: [fluency(l)].filter(Boolean) })),
    oneLiners('Interests', r.interests, (i) => ({ label: text(i.name), values: texts(i.keywords) })),
    section('References', objects(r.references).map(reference)),
  ].join('');
  return `<!doctype html>
<html lang="${lang}"${isRtl(lang) ? ' dir="rtl"' : ''}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(join([name, 'Resume'], ' — '))}</title>
${about ? `<meta name="description" content="${esc(about)}">` : ''}
<style>${fonts}
${css}</style>
</head>
<body><main class="page">${body}</main></body>
</html>
`;
};

/** jsonresume.org and resume-cli read these: locations stay objects, and a PDF gets the print styles. */
export const supportsStructuredLocations = true;
export const pdfRenderOptions = { mediaType: 'print' };
export default { render, supportsStructuredLocations, pdfRenderOptions };
