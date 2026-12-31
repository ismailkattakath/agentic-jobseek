// The web theme's gate, offline: `node build.mjs && node --test`. The rules are the ones
// jsonresume.org checks (its theme-kit) plus ours: start date only, no network, tokens from the
// house style.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { render } from '../index.js';

const here = import.meta.dirname;
const json = (path) => JSON.parse(readFileSync(path, 'utf8'));
const sample = json(join(here, '../../test/sample.resume.json'));
const visible = (html) =>
  html.replace(/<style>[\s\S]*?<\/style>/, '').replace(/<[^>]+>/g, ' ').replace(/&#(\d+);/g, (_, n) => String.fromCharCode(n));

test('renders every section of the public sample, in the PDF order first', () => {
  const html = render({ ...sample, certificates: [{ name: 'Cert', issuer: 'Issuer', date: '2020-02-01' }] });
  const titles = [...html.matchAll(/<h2>(.*?)<\/h2>/g)].map((m) => m[1]);
  assert.deepEqual(titles, ['Summary', 'Skills', 'Experience', 'Projects', 'Education', 'Certificates', 'Awards',
    'Publications', 'Volunteering', 'Languages', 'Interests', 'References']);
  const seen = visible(html).replace(/\s+/g, ' ');
  for (const w of sample.work) for (const h of w.highlights) assert.ok(seen.includes(h.trim()), h);
  assert.doesNotMatch(seen, /undefined|\bnull\b|NaN|\[object/);
});

test('a job with no end date shows its start date alone', () => {
  const html = visible(render({ work: [{ name: 'Acme', position: 'Engineer', startDate: '2026-03-01' }] }));
  assert.match(html, /Mar 2026/);
  assert.doesNotMatch(html, /Mar 2026\s*[–-]|present|current/i);
  assert.match(visible(render({ work: [{ name: 'A', startDate: '2024-08-01', endDate: '2026-03-01' }] })), /Aug 2024 – Mar 2026/);
});

test('resume text cannot add markup, and only http(s) becomes a link', () => {
  const evil = '"><script>alert(1)</script>';
  const html = render({
    basics: { name: evil, label: evil, email: evil, phone: evil, url: 'javascript:alert(1)', summary: evil },
    work: [{ name: evil, url: `https://x.example/${evil}`, highlights: [evil] }],
    skills: [{ name: evil, keywords: [evil] }],
  });
  assert.doesNotMatch(html, /<script/i);
  assert.doesNotMatch(html, /href="javascript:/i);
});

test('an empty or malformed resume still renders a page', () => {
  for (const r of [undefined, {}, { basics: null, work: null, skills: {}, projects: [null, {}] }])
    assert.match(render(r), /<main class="page">/);
});

test('the page asks no server for anything', () => {
  const html = render({});
  assert.doesNotMatch(html, /url\((?!data:)|@import|<link|<script|src=/);
});

test('colours come from the house style', () => {
  const style = json(join(process.env.HOUSE_STYLE, 'typst/local/house-style/1.0.0/style.json'));
  for (const key of ['primary', 'text', 'meta']) assert.ok(render({}).includes(`#${style[key]}`), key);
});
