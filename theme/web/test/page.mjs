// What every page must be, whatever the resume: whole HTML, no empty tags, no machine words.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

export const json = (path) => JSON.parse(readFileSync(resolve(import.meta.dirname, path), 'utf8'));
const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'" };
const body = (html) => html.slice(html.indexOf('<body>'));
/** The words a reader sees, one block per line. */
export const bodyText = (html) =>
  body(html)
    .replace(/<\/(?:p|li|h[1-3])>|<br>/g, '\n')
    .replace(/<[^>]*>/g, '')
    .replace(/&(\w+|#39);/g, (_, e) => ENTITIES[e])
    .trim();

const VOID = new Set(['br']);
const TAGS = new Set(['body', 'main', 'header', 'section', 'div', 'h1', 'h2', 'h3', 'p', 'ul', 'li', 'b', 'strong', 'em', 'code', 'a', 'bdi', 'br', 'html']);

export const check = (html, what) => {
  const page = body(html);
  const open = [];
  for (const [tag, close, name, attributes] of page.matchAll(/<(\/?)([a-z0-9]+)([^>]*)>/g)) {
    assert.ok(TAGS.has(name), `${what}: unexpected ${tag}`);
    assert.match(attributes, /^(?: (?:class|href|lang)="[^"<>]*")*$/, `${what}: unexpected attribute in ${tag}`);
    if (VOID.has(name)) continue;
    if (close) assert.equal(name === 'html' ? 'html' : open.pop(), name, `${what}: badly nested at ${tag}`);
    else open.push(name);
  }
  assert.deepEqual(open, [], `${what}: unclosed tags`);
  const empty = page.match(/<(?!main)(\w+)[^>]*>\s*<\/\1>/);
  assert.equal(empty, null, `${what}: empty tag ${empty?.[0]}`);
  assert.doesNotMatch(page, /href="(?!https?:\/\/[^"]|mailto:[^"]|tel:\+?\d)/i, `${what}: a link to nowhere`);
  assert.doesNotMatch(bodyText(html), /undefined|\bNaN\b|\[object|Invalid Date|native code|\uE000/, what);
  assert.doesNotMatch(bodyText(html), /^\s*[·:,;]|[·,]\s*$|· ·|\(\)/m, `${what}: stray separator`);
  return html;
};
