// The rules in README.md § Fields, one case per line. `node build.mjs && node --test`, offline.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import theme, { pdfRenderOptions, render, supportsStructuredLocations } from '../index.js';
import { bodyText, check, json } from './page.mjs';

const page = (resume) => check(render(resume), JSON.stringify(resume).slice(0, 80));
const seen = (resume) => bodyText(page(resume));
const html = (resume) => page(resume).replace(/^[\s\S]*<main class="page">|<\/main>[\s\S]*$/g, '');
const each = (cases, f) => {
  for (const [input, wanted] of cases) assert.equal(f(input), wanted, JSON.stringify(input));
};

// ── The operator's rules ─────────────────────────────────────────────────────────────────────
const DATED = { work: 'name', volunteer: 'organization', education: 'institution', projects: 'name' };

test('"Present" is never printed for an open entry, however the file says it', () => {
  const words = ['Present', 'present', 'PRESENT', 'Current', 'currently', 'Now', 'ongoing', 'Today', 'to date', 'until now', 'Till date', '- Present', 'Present.', 'Present (remote)', '9999-12-31', '(Present)', 'up to present', 'to the present', 'at present', '[Present]', '→ Present', 'Presente', 'Présent', 'heute', 'en cours'];
  for (const [section, name] of Object.entries(DATED)) {
    for (const endDate of [...words, undefined, null, '']) {
      const text = seen({ [section]: [{ [name]: 'Acme', startDate: '2026-03-01', endDate }] });
      assert.doesNotMatch(text, /present|présent|current|now|ongoing|today|heute|cours|date|\bup\b|\bto\b|9999|[–()-]/i, `${section}: ${endDate}`);
      assert.match(text, /Mar 2026/);
    }
    for (const startDate of ['Mar 2026 - Present', 'Mar 2026 (Present)', 'March 2026 until present', 'Mar 2026, present', '2026-03 − Present', '2026-03-01 / Present'])
      assert.match(seen({ [section]: [{ [name]: 'Acme', startDate }] }), /\n(From )?Mar 2026$/, startDate);
  }
});

test('a photo is never shown', () => {
  for (const image of ['https://example.com/me.jpg', 'data:image/png;base64,AAAA', { url: 'https://example.com/me.jpg' }])
    assert.equal(html({ basics: { image, picture: image } }), '');
});

// ── Dates ────────────────────────────────────────────────────────────────────────────────────
test('dates: as precise as written, in any time zone', () => {
  const at = (startDate, endDate, section = 'work') => seen({ [section]: [{ [DATED[section]]: 'A', startDate, endDate }] }).split('\n')[2] ?? '';
  each([
    [['2024-08-01', '2026-03-31'], 'Aug 2024 – Mar 2026'], [['2024-08', '2026-03'], 'Aug 2024 – Mar 2026'], [['2019', '2021'], '2019 – 2021'],
    [['2020-01-01'], 'Jan 2020'], [['2020-01-01', '2020-01-31'], 'Jan 2020 – Jan 2020'], [['2019', '2019'], '2019 – 2019'], [['2006-03-01T00:00:00.000Z'], 'Mar 2006'], [['2020-06-31'], 'Jun 2020'],
    [[undefined, '2020-01'], 'Until Jan 2020'], [[undefined, 'Summer 2020'], 'Until Summer 2020'], [[undefined, 'March 2020'], 'Until Mar 2020'], [['Sept. 2020'], 'Sep 2020'], [['May 5, 2020'], 'May 2020'], [['5 May 2020'], 'May 2020'], [['05/2020'], 'May 2020'], [['2020/5'], 'May 2020'], [['2020-05-15 10:00:00'], 'May 2020'], [['2020', '0000-00-00'], '2020'], [['2020', '-'], '2020'], [['2019-06 to now (3 yrs)'], 'Jun 2019'], [['2020 – present, part-time'], '2020'], [['0001-01-01T00:00:00'], ''], [['Marketing 2020'], 'Marketing 2020'], [['2020-05-06-07'], '2020-05-06-07'], [['2020-13'], '2020-13'], [['2012-2014'], '2012-2014'],
    [['2020-05 (expected)'], '2020-05 (expected)'], [['Date TBD'], 'Date TBD'], [[new Date('2020-01-01')], 'Jan 2020'], [[2020, 2021], '2020 – 2021'],
  ], ([a, b]) => at(a, b));
  each([[[undefined, '2018-06'], 'Jun 2018'], [['2022-09'], 'From Sep 2022'], [['Sep 2022'], 'From Sep 2022'], [['2018', '2018'], '2018'], [['2023-09', 'Present (expected May 2027)'], 'Sep 2023 – expected May 2027'], [['2014', '2018'], '2014 – 2018']], ([a, b]) => at(a, b, 'education'));
});

test('an entry with no title takes its dates as the title, and a career break is named', () => {
  assert.equal(html({ work: [{ startDate: '2020', highlights: ['Did it'] }] }), '<section><div class="entry whole"><div class="head"><h2>Experience</h2><h3>2020</h3></div><ul><li>Did it</li></ul></div></section>');
  assert.equal(seen({ work: [{ type: 'career-break', startDate: '2020', endDate: '2021' }] }), 'Experience\nCareer break\n2020 – 2021');
  assert.equal(seen({ work: [{ name: 'Career break', type: 'career-break' }] }), 'Experience\nCareer break');
  assert.equal(seen({ work: [{ position: 'Parental leave', type: 'Career Break' }] }), 'Experience\nParental leave\nCareer break');
  assert.equal(seen({ work: [{ position: 'Carer', name: 'Family', type: 'career-break', startDate: '2020' }] }), 'Experience\nCarer — Family\n2020 · Career break');
});

// ── Fields that meet ─────────────────────────────────────────────────────────────────────────
test('places: city, region, country, each on its own; free text as written', () => {
  each([
    [{ city: 'Toronto', region: 'ON', countryCode: 'CA' }, 'Toronto, ON, Canada'], [{ countryCode: 'pt' }, 'Portugal'], [{ region: 'Bavaria' }, 'Bavaria'],
    [{ city: 'Singapore', countryCode: 'SG' }, 'Singapore'], [{ city: 'Hong Kong', countryCode: 'HK' }, 'Hong Kong'], [{ countryCode: 'USA' }, 'USA'], [{ countryCode: 'ZZ' }, 'ZZ'],
    [{ address: '1 Main St', postalCode: 'M1M' }, ''], ['1 Main St, Toronto', ''], ['Toronto, ON', 'Toronto, ON'],
  ], (location) => seen({ basics: { location } }));
  assert.match(seen({ work: [{ name: 'A', location: 'Menlo Park, CA' }] }), /\nMenlo Park, CA$/);
  assert.match(seen({ work: [{ name: 'A', location: { city: 'Porto', countryCode: 'PT' } }] }), /\nPorto, Portugal$/);
});

test('skills an entry used: keywords and references together, each once', () => {
  const skills = [{ id: 'ts', name: 'TypeScript' }, { name: 'Go' }];
  assert.match(seen({ skills, work: [{ name: 'A', keywords: ['Go', 'Nix'], skills: ['ts', 'Go', 'constructor', { name: 'Backend', level: 'Master', keywords: ['SQL'] }] }] }),
    /\nSkills: Go, Nix, TypeScript, constructor, Backend \(Master, SQL\)$/);
});

test('one-line groups read well with any part missing', () => {
  const one = (section, g) => seen({ [section]: [g] }).split('\n')[1];
  each([
    [['skills', { name: 'Web', level: 'Expert', keywords: ['CSS', 'HTML'] }], 'Web (Expert): CSS, HTML'], [['skills', { name: 'Web' }], 'Web'], [['skills', { level: 'Expert' }], 'Expert'],
    [['skills', { keywords: ['Go'], level: 'Expert' }], 'Go (Expert)'], [['skills', { name: 'Web', keywords: 'CSS, HTML' }], 'Web: CSS, HTML'], [['skills', 'Go'], 'Go'],
    [['languages', { language: 'French', fluency: 'Fluent', scale: { framework: 'CEFR', level: 'C1' } }], 'French: Fluent (CEFR C1)'],
    [['languages', { language: 'French', fluency: 'C1', scale: { framework: 'CEFR', level: 'C1' } }], 'French: C1'], [['languages', { language: 'French', scale: { framework: 'CEFR', level: 'C1' } }], 'French: CEFR C1'],
    [['languages', { fluency: 'Fluent' }], 'Fluent'], [['languages', 'English'], 'English'], [['interests', { keywords: ['Chess'] }], 'Chess'],
  ], ([section, g]) => one(section, g));
});

test('education, certificates, publications, references', () => {
  const last = (r) => seen(r).split('\n').slice(1).join(' | ');
  each([
    [{ education: [{ studyType: 'BSc', area: 'CS', institution: 'MIT', score: '3.8', courses: ['C, C++', 'Algebra'] }] }, 'BSc, CS — MIT | Grade: 3.8 | Courses: C, C++; Algebra'],
    [{ education: [{ institution: 'MIT', score: 'GPA 3.8' }] }, 'MIT | GPA 3.8'],
    [{ certificates: [{ name: 'CKA', date: '2020', expiryDate: '2023-05', credentialId: '99' }] }, 'CKA | 2020 · Valid until May 2023 · Credential ID 99'],
    [{ certificates: [{ name: 'CKA', expiryDate: 'Never', credentialId: 'ID 99' }] }, 'CKA | Expires: Never · ID 99'], [{ certificates: [{ name: 'CKA', expiryDate: 'Does not expire' }] }, 'CKA | Does not expire'],
    [{ publications: [{ name: 'P', identifiers: { isbn: 'ISBN 978', arxiv: 'arXiv:2101.1' } }] }, 'P | ISBN 978 · arXiv:2101.1'],
    [{ publications: [{ name: 'P', authors: ['Ada, L.', 'Bo, C.'], volume: '12', issue: 'No. 3', pages: '45-67', type: 'article' }] }, 'P | Article · vol. 12, No. 3, pp. 45-67 | Ada, L.; Bo, C.'],
    [{ publications: [{ name: 'P', pages: '45', url: 'https://doi.org/10.1000/182', identifiers: { doi: 'https://doi.org/10.1000/182', isbn: '978', hal: 'h1' } }] }, 'P | p. 45 · DOI 10.1000/182 · ISBN 978 · hal h1'],
    [{ references: [{ name: 'Ada', relationship: 'Manager', reference: 'Great.' }] }, 'Great. | — Ada, Manager'], [{ references: [{ name: 'Ada' }] }, 'Ada'],
    [{ references: [{ name: 'Ada', reference: 'Great.', availableOnRequest: true }] }, 'Ada: available on request'], [{ references: [{ availableOnRequest: true }] }, 'Available on request'],
    [{ projects: [{ name: 'X', summary: 'New', description: 'Old' }] }, 'X | New'], [{ projects: [{ name: 'X', summary: '', description: 'Old' }] }, 'X | Old'],
    [{ projects: [{ name: 'X', type: 'iOS app' }] }, 'X | iOS app'], [{ work: [{ name: 'X', type: 'full-time' }] }, 'X | Full-time'], [{ work: [{ name: ' ', company: 'Old Co' }] }, 'Old Co'],
  ], last);
  assert.match(html({ publications: [{ name: 'P', identifiers: { doi: '10.1000/a#b?c' } }] }), /href="https:\/\/doi\.org\/10\.1000\/a%23b%3Fc"/);
});

// ── Links ────────────────────────────────────────────────────────────────────────────────────
test('links go where they say, or are plain text', () => {
  const url = (v) => html({ basics: { url: v } }).match(/<a href="([^"]*)">([^<]*)/)?.slice(1).join(' ') ?? null;
  each([
    ['https://www.ada.dev/', 'https://www.ada.dev/ ada.dev'], ['HTTPS://Ada.dev/x', 'HTTPS://Ada.dev/x Ada.dev/x'], ['github.com/ada', 'https://github.com/ada github.com/ada'], ['www.ada.dev', 'https://www.ada.dev ada.dev'],
    ['http://ada.dev?a=1&b=2', 'http://ada.dev?a=1&amp;b=2 ada.dev?a=1&amp;b=2'], ['cv.pdf', null], ['my site', null], ['javascript:alert(1)', null], ['https://', null], ['https://www.', null], ['ftp://a.b', null], ['data:text/html,x', null],
  ], url);
  const profile = (p) => html({ basics: { profiles: [p] } }).replace(/<header><p class="meta"><bdi>|<\/bdi><\/p><\/header>/g, '');
  each([
    [{ network: 'GitHub', username: 'ada', url: 'https://github.com/ada' }, '<a href="https://github.com/ada">github.com/ada</a>'],
    [{ network: 'Twitter', username: 'ada', url: 'https://twitter.com' }, '<a href="https://twitter.com">Twitter: ada</a>'],
    [{ network: 'Matrix', username: '@ada:x.org' }, 'Matrix: @ada:x.org'], [{ network: 'GitHub' }, ''],
    [{ network: 'Portfolio', url: 'https://bit.ly/3x' }, '<a href="https://bit.ly/3x">Portfolio: bit.ly/3x</a>'], [{ network: 'Mastodon', username: 'lena', url: 'https://hachyderm.io/@lena' }, '<a href="https://hachyderm.io/@lena">Mastodon: hachyderm.io/@lena</a>'],
    [{ network: 'Stack Overflow', url: 'https://stackoverflow.com/u/1' }, '<a href="https://stackoverflow.com/u/1">stackoverflow.com/u/1</a>'],
  ], profile);
});

test('a phone or e-mail is a link only when it is exactly one', () => {
  const tel = (phone) => html({ basics: { phone } }).match(/href="tel:([^"]*)"/)?.[1] ?? null;
  each([['+1 (416) 555-0100', '+14165550100'], ['416.555.0100', '4165550100'], ['+44 (0)20 7946 0958', '+442079460958'], ['(+44) (0)20 7946 0958', '+442079460958'], ['+49-(0)30-123456', '+4930123456'], ['0044 (0)20 7946 0958', '00442079460958'], ['416-555-0100 ext. 5', null], ['416-555-0100 / 416-555-0199', null], ['on request', null], ['911', null]], tel);
  const to = (email) => html({ basics: { email } }).match(/href="mailto:([^"]*)"/)?.[1] ?? null;
  each([['ada@x.org', 'ada@x.org'], ['mailto:ada@x.org', null], ['ada at x.org', null], ['ada@x', null], ['<ada@x.org>', null], ['ada@x.org;', null], ['ada@x..org', null], ['a+b@x.org', 'a+b@x.org'], ['a%b@x.org', 'a%25b@x.org'], ['josé@exämple.de', 'josé@exämple.de']], to);
});

// ── Text ─────────────────────────────────────────────────────────────────────────────────────
const point = (h) => html({ work: [{ name: 'A', highlights: [h] }] }).match(/<li>([\s\S]*)<\/li>/)?.[1];

test('inline Markdown is shown where the SPEC allows it, and technical text is left alone', () => {
  each([
    ['Cut costs **40%** with *care*', 'Cut costs <strong>40%</strong> with <em>care</em>'], ['`npm i` and __this__ and _that_', '<code>npm i</code> and <strong>this</strong> and <em>that</em>'],
    ['[Rust](https://rust-lang.org)', '<a href="https://rust-lang.org">Rust</a>'], ['[Go](https://en.wikipedia.org/wiki/Go_(language))', '<a href="https://en.wikipedia.org/wiki/Go_(language)">Go</a>'],
    ['[me](mailto:a@b.co)', '<a href="mailto:a@b.co">me</a>'], ['[x](javascript:alert(1))', 'x'], ['[**b**](https://x.org)', '<a href="https://x.org"><strong>b</strong></a>'],
    ['**a _b_ c**', '<strong>a <em>b</em> c</strong>'], ['*a **b** c*', '<em>a <strong>b</strong> c</em>'], ['**a _b** c_', '**a <em>b** c</em>'],
    ['Built **.NET** services', 'Built <strong>.NET</strong> services'], ['***both***', '<strong><em>both</em></strong>'], ['降低**40%**成本', '降低<strong>40%</strong>成本'],
    ['[Live demo](demo.ada.dev)', '<a href="https://demo.ada.dev">Live demo</a>'], ['a **', 'a **'], ['*. b*', '*. b*'],
    ['f(*args, **kwargs)', 'f(*args, **kwargs)'], ['SELECT *, count(*) FROM t', 'SELECT *, count(*) FROM t'], ['C*-algebras and K*-theory', 'C*-algebras and K*-theory'], ['snake_case_name', 'snake_case_name'],
    ['2*3*4', '2*3*4'], ['5 * 3 * 2', '5 * 3 * 2'], ['______', '______'], ['\\*not\\*', '*not*'], ['**<b>**', '<strong>&lt;b&gt;</strong>'], ['# not a title', '# not a title'],
    ['• Led', 'Led'], ['- Led', 'Led'], ['● Led', 'Led'], ['* Led', 'Led'], ['• Led\n• Built', 'Led</li><li>Built'], ['Java\fPython', 'Java<br>Python'], [{ name: 'Speed', summary: 'x2' }, 'Speed: x2'], ['-5% churn', '-5% churn'], ['one\ntwo', 'one<br>two'],
  ], point);
  assert.match(html({ skills: [{ name: '**C**' }], work: [{ name: '*A*', description: '**d**' }], volunteer: [{ highlights: ['**v**'] }] }), /\*\*C\*\*[\s\S]*\*A\*[\s\S]*\*\*d\*\*[\s\S]*<strong>v/);
});

test('paragraphs and lines are kept; spelling is never touched', () => {
  assert.match(html({ basics: { summary: ['one', 'two'] } }), /<p>one<\/p><p>two<\/p>/);
  assert.match(html({ basics: { summary: 'one **a\n\nb** two\nthree' } }), /<p>one \*\*a<\/p><p>b\*\* two<br>three<\/p>/);
  for (const name of ['അവന്‍', 'می‌خواهم', '👩‍💻', 'Zoë Müller', '山田太郎']) assert.equal(seen({ basics: { name } }), name);
  assert.equal(seen({ basics: { name: 'so\u00ADft \u202Eevil\u202C a\u200Bb\uFEFF' } }), 'soft evil ab');
});

test('resume text cannot add markup', () => {
  const evil = '"><script>alert(1)</script><a href="javascript:x" onclick=\'y\'>';
  const fill = (v) => (typeof v === 'string' ? evil : Array.isArray(v) ? v.map(fill) : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, fill(x)])) : v);
  page(fill(json('../../test/sample.resume.json'))); // check() allows only our own tags and attributes
});

// ── The page ─────────────────────────────────────────────────────────────────────────────────
test('sections come in the PDF order, entries in the author\'s', () => {
  const one = { name: 'x', title: 'x', organization: 'x', institution: 'x', language: 'x', reference: 'x' };
  const r = { basics: { name: 'N', summary: 's' }, objective: 'o' };
  for (const s of ['references', 'interests', 'languages', 'volunteer', 'publications', 'awards', 'certificates', 'education', 'projects', 'work', 'skills']) r[s] = [one];
  assert.deepEqual([...page(r).matchAll(/<h2>(.*?)<\/h2>/g)].map((m) => m[1]),
    ['Summary', 'Objective', 'Skills', 'Experience', 'Projects', 'Education', 'Certificates', 'Awards', 'Publications', 'Volunteering', 'Languages', 'Interests', 'References']);
  assert.match(seen({ work: [{ name: 'B', startDate: '2010' }, { name: 'C', startDate: '2020' }, { name: 'A' }] }), /B[\s\S]*C[\s\S]*A/);
});

test('the page takes the resume\'s language and direction', () => {
  const tag = (language) => page({ meta: { language } }).match(/<html ([^>]*)>/)[1];
  each([[undefined, 'lang="en"'], ['pt-BR', 'lang="pt-BR"'], ['en_US', 'lang="en-US"'], ['English please', 'lang="en"'], ['"><x', 'lang="en"'], ['ar', 'lang="ar" dir="rtl"'], ['fa-IR', 'lang="fa-IR" dir="rtl"'], ['arn', 'lang="arn"'], ['ku-Arab', 'lang="ku-Arab" dir="rtl"'], ['ar-Latn', 'lang="ar-Latn"']], tag);
});

test('same resume, same page: no clock, no time zone, no change to the input', () => {
  const freeze = (v) => (v && typeof v === 'object' ? Object.freeze(Object.fromEntries(Object.entries(v).map(([k, x]) => [k, Array.isArray(x) ? Object.freeze(x.map(freeze)) : freeze(x)]))) : v);
  const sample = json('../../test/sample.resume.json');
  const here = render(freeze(sample));
  for (const TZ of ['America/Los_Angeles', 'Pacific/Auckland'])
    assert.equal(execFileSync(process.execPath, ['--input-type=module', '-e', "import{render}from'./index.js';import{readFileSync}from'node:fs';process.stdout.write(render(JSON.parse(readFileSync('../test/sample.resume.json','utf8'))))"],
      { cwd: join(import.meta.dirname, '..'), env: { ...process.env, TZ, LANG: 'fr_FR.UTF-8' }, encoding: 'utf8', maxBuffer: 1e8 }), here);
});

test('no text is slow', () => {
  for (const part of ['[', '[a](', '*', '**a ', '_a', '`', '/', '\\', '(', 'a.', '\n', '\n ', '-', ' - now', '<', '\uE000'])
    for (const field of [{ basics: { summary: part.repeat(200_000 / part.length) } }, { basics: { url: `https://a.co/${part.repeat(200_000 / part.length)}x`, phone: part.repeat(1e5), email: part.repeat(1e5) } }, { work: [{ startDate: part.repeat(1e5) }] }]) {
      const start = performance.now();
      render(field);
      assert.ok(performance.now() - start < 500, `${JSON.stringify(part)}: ${Math.round(performance.now() - start)} ms`);
    }
});

test('the page asks no server for anything, and its colours are the house style\'s', () => {
  const all = render({});
  assert.doesNotMatch(all, /<img|<picture|<svg|url\((?!data:)|@import|<link|<script|src=/);
  const style = json(join(process.env.HOUSE_STYLE, 'typst/local/house-style/1.0.0/style.json'));
  for (const key of ['primary', 'text', 'meta']) assert.ok(all.includes(`#${style[key]}`), key);
});

// What a browser does with these rules can only be seen in a browser (ADR-0015 § Print check). This
// keeps them from being lost or changed by accident.
test('the print rules are there, and the room under a title is given back in full', () => {
  const css = render({}).match(/@page[\s\S]*<\/style>/)[0];
  for (const rule of ['@media print{', '--k:.75pt', 'orphans:2;widows:2', '.head,.whole,li+li{break-inside:avoid}', '@top-left{content:""}', '@bottom-left{content:""}']) assert.ok(css.includes(rule), rule);
  const [, room, back] = css.match(/\.more\{padding-bottom:calc\((\d+)\*var\(--k\)\);margin-bottom:calc\(-(\d+)\*var\(--k\)\)\}/);
  assert.equal(room, back);
  assert.equal(+room, 3 * 20 + 8); // three lines of body text and the gap above them
  assert.doesNotMatch(css, /size:|break-after:avoid|display:none|visibility/);
});

test('a short entry is kept whole, a longer one keeps room under its title, a huge title does neither', () => {
  const classes = (w) => [...html({ work: [w] }).matchAll(/class="((?:entry|head)[^"]*)"/g)].map((m) => m[1]).join('|');
  const long = Array(6).fill('Did it');
  each([
    [{ name: 'A' }, 'entry whole|head'], [{ name: 'A', summary: 'Short.' }, 'entry whole|head'], [{ name: 'A', highlights: long }, 'entry|head more'],
    [{ name: 'A', startDate: '2020', summary: 'long '.repeat(80) }, 'entry|head more'], [{ name: 'A '.repeat(400), highlights: long }, 'entry|head'],
    [{ name: 'A', url: `https://a.co/${'x'.repeat(300)}`, highlights: long }, 'entry|head more'], // the address counts once, not twice
  ], classes);
});

test('hosts find what they look for', () => {
  assert.equal(supportsStructuredLocations, true);
  assert.deepEqual(pdfRenderOptions, { mediaType: 'print' });
  assert.deepEqual(theme, { render, supportsStructuredLocations, pdfRenderOptions });
});

test('the packed npm package works on its own', () => {
  const dir = mkdtempSync(join(tmpdir(), 'theme-pack-'));
  try {
    mkdirSync(join(dir, 'home'));
    // Under `npm publish` npm hands its own settings down (a dry run would pack nothing here).
    const own = Object.fromEntries(Object.entries(process.env).filter(([k]) => !/^npm_/i.test(k)));
    const env = { ...own, HOME: join(dir, 'home'), npm_config_cache: join(dir, 'cache') };
    const [{ filename, files }] = JSON.parse(execFileSync('npm', ['pack', '--json', '--ignore-scripts', '--pack-destination', dir], { cwd: join(import.meta.dirname, '..'), env, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }));
    assert.deepEqual(files.map((f) => f.path).sort(), ['LICENSE', 'README.md', 'dist/OFL.txt', 'dist/TRADEMARKS.md', 'dist/css.js', 'dist/fonts.js', 'index.js', 'package.json', 'text.js']);
    execFileSync('tar', ['-xzf', join(dir, filename), '-C', dir]);
    const out = execFileSync(process.execPath, ['--input-type=module', '-e', "import t from './package/index.js';process.stdout.write(t.render({basics:{name:'Ada'}}).slice(-60))"], { cwd: dir, encoding: 'utf8' });
    assert.match(out, /<h1>Ada<\/h1>/);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('the sample reads the way it did when someone last looked', () => {
  assert.equal(`${seen(json('../../test/sample.resume.json'))}\n`, readFileSync(join(import.meta.dirname, 'sample.txt'), 'utf8'));
});
