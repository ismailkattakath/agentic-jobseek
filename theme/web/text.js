// Reads values out of a resume, and turns them into safe HTML. Pure functions, no resume layout.
// Blank means absent: missing, null, "", spaces, the wrong type, or a list of those.

const ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const esc = (v) => v.replace(/[&<>"']/g, (c) => ESCAPES[c]);

// Invisible characters that break copied text or flip a line: soft hyphen, zero-width space, word
// joiner, byte order mark, direction overrides, control characters. The joiners U+200C and U+200D
// stay: they are spelling in Persian and Malayalam.
const INVISIBLE = /[\u0000-\u0008\u000B-\u001F\u007F\u00AD\u200B\u2060\uFEFF\u202A-\u202E\u2066-\u2069]/g;

export const text = (v) => {
  if (v instanceof Date) return Number.isNaN(v.getTime()) ? '' : v.toISOString().slice(0, 10);
  if (typeof v !== 'string' && !Number.isFinite(v)) return '';
  return String(v).replace(/\r\n?/g, '\n').replace(INVISIBLE, '').trim();
};
export const first = (...values) => values.map(text).find(Boolean) ?? '';
export const join = (parts, separator) => parts.filter(Boolean).join(separator);
export const isObject = (v) => typeof v === 'object' && v !== null && !Array.isArray(v);

/** One value where a list belongs is a list of one. */
export const list = (v) => (Array.isArray(v) ? v : [v]).filter((x) => x !== null && x !== undefined);
export const objects = (v) => list(v).filter(isObject);
export const texts = (v) => list(v).map(text).filter(Boolean);

/** "a, b", or "a; b" when an item has a comma of its own (one inside brackets is clear as it is). */
export const series = (items) => items.join(items.some((i) => i.replace(/\([^()]*\)/g, '').includes(',')) ? '; ' : ', ');

// ── Dates ──────────────────────────────────────────────────────────────────────────────────────
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const DATE = /^([12]\d{3})(?:-(0[1-9]|1[0-2])(?:-\d{2}(?:T\S*)?)?)?$/;
const NOW = '(?:(?:(?:un)?till? |to )?(?:present|current|currently|now|ongoing|today)|(?:till?|to) date)\\b';
const IS_NOW = new RegExp(`^[-–—\\s]*${NOW}`, 'i');
const TO_NOW = new RegExp(`\\s*(?:[-–—]|\\bto\\b)\\s*${NOW}[^\\d]*$`, 'i');

/** "2026-03-01" is "Mar 2026", read from the digits; a year stays a year; other text stays as written. */
export const date = (v) => {
  const raw = text(v);
  const [, year, month] = raw.match(DATE) ?? [];
  if (year) return { label: month ? `${MONTHS[month - 1]} ${year}` : year, known: true };
  // "Present" is never printed (the operator's rule), and 9999 is how some systems write it.
  if (raw.length > 80) return { label: raw, known: false };
  return { label: IS_NOW.test(raw) || raw.startsWith('9999') ? '' : raw.replace(TO_NOW, ''), known: false };
};

/**
 * Both ends, or the one there is. An open start stands alone. The rarer case says so: a job's lone
 * end is "Until", a degree's lone start is "From" (a degree's lone end is its graduation).
 */
export const span = (from, to, { degree = false } = {}) => {
  const [start, end] = [date(from), date(to)];
  if (start.label && end.label) return start.label === end.label ? start.label : `${start.label} – ${end.label}`;
  if (start.label) return degree && start.known ? `From ${start.label}` : start.label;
  return !degree && end.known ? `Until ${end.label}` : end.label;
};

// ── Places ─────────────────────────────────────────────────────────────────────────────────────
const COUNTRIES = new Intl.DisplayNames(['en'], { type: 'region', fallback: 'none' });
const country = (v) => {
  const code = text(v);
  if (!/^[a-z]{2}$/i.test(code) || /^zz$/i.test(code)) return code;
  return COUNTRIES.of(code.toUpperCase())?.replace(/ SAR China$/, '') ?? code;
};
/** City, region, country. A street address and postal code are never shown. */
export const place = (v) =>
  isObject(v)
    ? [...new Set([text(v.city), text(v.region), country(v.countryCode)])].filter(Boolean).join(', ')
    : text(v);

// ── Links ──────────────────────────────────────────────────────────────────────────────────────
const BARE = /^(?:[a-z0-9-]+\.)+[a-z]{2,24}(?:[/?#:]|$)/i;
const FILE = /^[^/?#]*\.(?:html?|php|pdf|json|css|js|png|jpe?g|gif|svg|webp|txt|md|xml|ya?ml|docx?|zip)$/i;

/** The http(s) address in a url field, with a forgotten "https://" put back; '' for anything else. */
const address = (v) => {
  const raw = text(v);
  const url = BARE.test(raw) && !FILE.test(raw) ? `https://${raw}` : raw;
  return /^https?:\/\/(?:[^\s./?#]+\.)+[^\s./?#]+(?:[/?#]\S*)?$/i.test(url) ? url : '';
};
const bare = (url) => {
  const shown = url.replace(/^https?:\/\/(?:www\.(?=[^/]*\.))?/i, '');
  let end = shown.length;
  while (shown[end - 1] === '/') end -= 1;
  return shown.slice(0, end);
};
const anchor = (href, html) => `<a href="${esc(href)}">${html}</a>`;

/** The address, or the given words, as a link; plain text when there is nowhere to go. */
export const link = (v, words = '') => {
  const url = address(v);
  return url ? anchor(url, esc(words || bare(url))) : esc(words || text(v));
};
export const mail = (v) => {
  const raw = text(v);
  return /^[^\s@:]+@[^\s@:]+\.[^\s@:]+$/.test(raw) ? anchor(`mailto:${raw}`, esc(raw)) : esc(raw);
};
/** A link only when the whole value is one number: "ext. 5" or two numbers would dial a wrong one. */
export const phone = (v) => {
  const raw = text(v);
  const number = raw.replace(/^(\+[\d\s]*)\(0\)/, '$1').replace(/[\s().-]/g, '');
  return /^\+?\d{7,15}$/.test(number) ? anchor(`tel:${number}`, esc(raw)) : esc(raw);
};
export const doi = (v) => {
  const id = text(v).replace(/^(?:https?:\/\/(?:dx\.)?doi\.org\/|doi:\s*)/i, '');
  const url = /^10\.\d{4,9}\/\S+$/.test(id) ? `https://doi.org/${encodeURI(id).replace(/[?#]/g, encodeURIComponent)}` : '';
  return { id, url, html: id && `DOI ${url ? anchor(url, esc(id)) : esc(id)}` };
};

// ── Prose ──────────────────────────────────────────────────────────────────────────────────────
// Inline Markdown as the JSON Resume SPEC § 2 allows it: **strong**, *emphasis*, `code`,
// [links](https://…). Stricter than CommonMark on purpose: a mark opens and closes only at a
// word's edge, so "f(*args, **kwargs)", "C*-algebra" and "snake_case" stay as written. Lengths are
// bounded, so no text can make a pattern slow.
const mark = (m, not) =>
  new RegExp(`(^|[^\\p{L}\\p{N}${not}])${m}([^\\s,.;:)\\]${not}](?:[^${not}]{0,1000}[^\\s${not}])?)${m}(?![\\p{L}\\p{N}${not}])`, 'gu');
const MARKS = [
  ['em', mark('_', '_')], ['em', mark('\\*', '*')],
  ['strong', mark('__', '_')], ['strong', mark('\\*\\*', '*')],
  ['em', mark('_', '_')], ['em', mark('\\*', '*')],
];
const HOLD = /\uE000(\d+)\uE000/g;

const inline = (raw) => {
  const held = [];
  const hold = (html) => `\uE000${held.push(html) - 1}\uE000`;
  const release = (html) => html.replace(HOLD, (_, i) => release(held[i]));
  const marked = (s) =>
    esc(MARKS.reduce((out, [tag, re]) => out.replace(re, (_, before, body) => `${before}${hold(`<${tag}>${esc(body)}</${tag}>`)}`), s));
  const rest = raw
    .replaceAll('\uE000', '')
    .replace(/\\([\\`*_[\]()!#])/g, (_, c) => hold(esc(c)))
    .replace(/`([^`]{1,500})`/g, (_, body) => hold(`<code>${esc(body)}</code>`))
    .replace(/\[([^[\]]{1,500})\]\(((?:[^()\s]|\([^()\s]{0,500}\)){1,2000})\)/g, (_, label, url) => {
      const target = release(url);
      const safe = target === url && (/^mailto:[^\s@:]+@[^\s@:]+$/i.test(url) || (/^https?:/i.test(url) && address(url)));
      return hold(safe ? anchor(url, marked(label)) : marked(label));
    });
  return release(marked(rest));
};

/** The paragraphs of a text, as HTML. A blank line ends a paragraph; a new line stays a new line. */
export const paragraphs = (v, { markdown = false } = {}) => {
  const out = [[]];
  for (const line of text(v).split('\n')) {
    if (line.trim()) out.at(-1).push(markdown ? inline(line.trim()) : esc(line.trim()));
    else if (out.at(-1).length) out.push([]);
  }
  return out.filter((lines) => lines.length).map((lines) => lines.join('<br>'));
};
/** A pasted bullet ("• Led…", "- Led…") is dropped: the list draws its own. */
export const item = (v, options) => paragraphs(text(v).replace(/^[•◦▪‣·\uF0B7-]\s+/, ''), options).join('<br>');
