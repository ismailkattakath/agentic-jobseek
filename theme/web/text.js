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
  return String(v).replace(/\r\n?|[\v\f\u0085\u2028\u2029]/g, '\n').replace(INVISIBLE, '').trim();
};
export const first = (...values) => values.map(text).find(Boolean) ?? '';
export const join = (parts, separator) => parts.filter(Boolean).join(separator);
export const isObject = (v) => typeof v === 'object' && v !== null && !Array.isArray(v);

/** One value where a list belongs is a list of one. */
export const list = (v) => (Array.isArray(v) ? v : [v]).filter((x) => x !== null && x !== undefined);
export const objects = (v) => list(v).filter(isObject);
/** An object where a text belongs gives its own texts: { name: "Speed", summary: "x2" } is "Speed: x2". */
export const texts = (v) =>
  list(v).map((x) => (isObject(x) && !(x instanceof Date) ? join(Object.values(x).map(text), ': ') : text(x))).filter(Boolean);

/** "a, b", or "a; b" when an item has a comma of its own (one inside brackets is clear as it is). */
export const series = (items) => items.join(items.some((i) => i.replace(/\([^()]*\)/g, '').includes(',')) ? '; ' : ', ');

// ── Dates ──────────────────────────────────────────────────────────────────────────────────────
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const MONTH = '(?:(jan)(?:uary)?|(feb)(?:ruary)?|(mar)(?:ch)?|(apr)(?:il)?|(may)|(june?)|(july?)|(aug)(?:ust)?|(sep)(?:t|tember)?|(oct)(?:ober)?|(nov)(?:ember)?|(dec)(?:ember)?)\\.?';
const NUMERIC = /^(\d{4})(?:[-/.](0?[1-9]|1[0-2])(?:[-/.]\d{1,2}(?:[T ]\d.*)?)?)?$/;
const MONTH_FIRST = /^(0?[1-9]|1[0-2])\/(\d{4})$/;
const NAMED = new RegExp(`^(?:\\d{1,2} )?${MONTH}(?: \\d{1,2})?,? (\\d{4})$`, 'i');
const SEASON = /^(?:spring|summer|fall|autumn|winter|q[1-4]|early|mid|late)[ -](?:of )?\d{4}$/i;
// "Present" in the ways resumes write it, with what joins it to a start. "Date" counts only as "to date".
const NOW = new RegExp(
  '(?<![\\p{L}\\p{N}])(?:(?:(?:up|(?:un)?till?|to|at|the|through) )*'
  + "(?:present|current|currently|now|ongoing|today|présent|presente|actual|actualmente|actualidad|atual|heute|aujourd'hui|en cours|obecnie|heden)"
  + '|(?:up )?(?:to|till?) date)(?![\\p{L}\\p{N}])', 'iu',
);
/** The text without its "Present" (the operator's rule). A year after the word is kept: "Present (expected 2027)". */
const closed = (raw) => {
  const now = raw.match(NOW);
  if (!now) return raw;
  const after = raw.slice(now.index + now[0].length);
  const kept = [raw.slice(0, now.index), /(?<!\d)\d{4}(?!\d)/.test(after) ? after : ''].map((x) => x.replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, ''));
  return join(kept, ', ');
};

/** "2026-03-01" is "Mar 2026", read from the digits; a year stays a year; other text stays as written. */
export const date = (v) => {
  const raw = text(v);
  if (raw.length > 80) return { label: raw, known: false };
  const left = closed(raw);
  if (/^(?:000[01]|9999)(?!\d)/.test(left)) return { label: '', known: false }; // "no date" in databases
  const month = (m, year) => ({ label: `${m} ${year}`, known: true });
  const [, year, number] = left.match(NUMERIC) ?? [];
  if (year) return number ? month(MONTHS[number - 1], year) : { label: year, known: true };
  const [, first, second] = left.match(MONTH_FIRST) ?? [];
  if (first) return month(MONTHS[first - 1], second);
  const named = left.match(NAMED);
  if (named) return month(MONTHS[named.slice(1, 13).findIndex(Boolean)], named[13]);
  if (!/[\p{L}\p{N}]/u.test(left)) return { label: '', known: false }; // "-", "?"
  return { label: left, known: SEASON.test(left) };
};

/**
 * Both ends, or the one there is. An open start stands alone. The rarer case says so: a job's lone
 * end is "Until", a degree's lone start is "From" (a degree's lone end is its graduation). A job
 * that began and ended in the same month says both, or it would read as still open.
 */
export const span = (from, to, { degree = false, once = degree } = {}) => {
  const [start, end] = [date(from), date(to)];
  if (start.label && end.label) return once && start.label === end.label ? start.label : `${start.label} – ${end.label}`;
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
/** An address as the page shows it; text that is no address, as written. */
export const shown = (v) => (address(v) ? bare(address(v)) : text(v));
const anchor = (href, html) => `<a href="${esc(href)}">${html}</a>`;

/** The address, or the given words, as a link; plain text when there is nowhere to go. */
export const link = (v, words = '') => {
  const url = address(v);
  return url ? anchor(url, esc(words || bare(url))) : esc(words || text(v));
};
const MAIL = /^[\p{L}\p{N}!#$%&'*+/=?^_{|}~-]+(?:\.[\p{L}\p{N}!#$%&'*+/=?^_{|}~-]+)*@(?:[\p{L}\p{N}-]+\.)+[\p{L}\p{N}-]{2,}$/u;
export const mail = (v) => {
  const raw = text(v);
  return MAIL.test(raw) ? anchor(`mailto:${raw.replace(/[%?&#]/g, encodeURIComponent)}`, esc(raw)) : esc(raw);
};
/** A link only when the whole value is one number: "ext. 5" or two numbers would dial a wrong one. */
export const phone = (v) => {
  const raw = text(v);
  const number = raw.replace(/^(\(?(?:\+|00)[\d\s().-]{0,8}?)\(0\)/, '$1').replace(/[\s().-]/g, '');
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
// word's edge, so "f(*args, **kwargs)", "C*-algebra" and "snake_case" stay as written. Scripts that
// don't put spaces between words have an edge at every letter. Lengths are bounded, so no text can
// make a pattern slow.
const UNSPACED = '\\p{Script=Han}\\p{Script=Hiragana}\\p{Script=Katakana}\\p{Script=Hangul}\\p{Script=Thai}';
const mark = (m, not) =>
  new RegExp(
    `(^|[^\\p{L}\\p{N}${not}]|[${UNSPACED}])${m}((?!\\.(?!\\p{L}))[^\\s,;:)\\]${not}](?:[^${not}]{0,1000}[^\\s${not}])?)${m}(?![${not}]|(?![${UNSPACED}])[\\p{L}\\p{N}])`,
    'gu',
  );
const BOTH = mark('\\*\\*\\*', '*');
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
    esc(MARKS.reduce(
      (out, [tag, re]) => out.replace(re, (_, before, body) => `${before}${hold(`<${tag}>${esc(body)}</${tag}>`)}`),
      s.replace(BOTH, (_, before, body) => `${before}${hold(`<strong><em>${esc(body)}</em></strong>`)}`),
    ));
  const rest = raw
    .replaceAll('\uE000', '')
    .replace(/\\([\\`*_[\]()!#])/g, (_, c) => hold(esc(c)))
    .replace(/`([^`]{1,500})`/g, (_, body) => hold(`<code>${esc(body)}</code>`))
    .replace(/\[([^[\]]{1,500})\]\(((?:[^()\s]|\([^()\s]{0,500}\)){1,2000})\)/g, (_, label, url) => {
      const target = release(url);
      const href = target !== url ? '' : MAIL.test(url.replace(/^mailto:/i, '')) && /^mailto:/i.test(url) ? url : address(url);
      return hold(href ? anchor(href, marked(label)) : marked(label));
    });
  return release(marked(rest));
};

/** The paragraphs of a text, as HTML. A blank line ends a paragraph; a new line stays a new line. */
export const paragraphs = (v, { markdown = false } = {}) => {
  const out = [[]];
  for (const line of join(texts(v), '\n\n').split('\n')) {
    if (line.trim()) out.at(-1).push(markdown ? inline(line.trim()) : esc(line.trim()));
    else if (out.at(-1).length) out.push([]);
  }
  return out.filter((lines) => lines.length).map((lines) => lines.join('<br>'));
};
// A pasted bullet ("• Led…", "- Led…") is dropped: the list draws its own.
const BULLET = /^[•●○◦▪■‣·*–\uF0B7-]\s+/;
/** The items of a list. One text that is itself a pasted list becomes its items. */
export const items = (v, options) =>
  texts(v)
    .flatMap((x) => {
      const lines = x.split('\n').map((l) => l.trim()).filter(Boolean);
      return lines.every((l) => BULLET.test(l)) ? lines : [x];
    })
    .map((x) => paragraphs(x.replace(BULLET, ''), options).join('<br>'))
    .filter(Boolean);
