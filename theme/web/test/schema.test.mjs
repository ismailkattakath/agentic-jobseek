// The promise: every field in the JSON Resume schema is shown, or is on the list below with a
// reason. The resumes here are generated from schema.json, so a field added upstream fails this
// test until someone decides. schema.json (1.11.0) and conformance/ are copied from
// github.com/jsonresume/jsonresume.org at 8e98840, packages/schema (LICENSE.jsonresume.md).
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { render } from '../index.js';
import { bodyText, check, json } from './page.mjs';

const schema = json('schema.json');

// path → why it is not shown (when: the case in which it isn't)
const HIDDEN = {
  $schema: 'about the file',
  'basics.image': 'no photo, whatever the value (design)',
  'basics.location.address': 'a home address is private',
  'basics.location.postalCode': 'a home address is private',
  'work[].location.address': 'the city says enough',
  'work[].location.postalCode': 'the city says enough',
  'volunteer[].location.address': 'the city says enough',
  'volunteer[].location.postalCode': 'the city says enough',
  'education[].location.address': 'the city says enough',
  'education[].location.postalCode': 'the city says enough',
  'basics.profiles[].network': 'when the address already says it, or when alone',
  'skills[].id': 'a key for references inside the file (SPEC § 3)',
  'languages[].scale.framework': 'when it has no level',
  'projects[].description': 'when there is a summary, which wins (SPEC § 3)',
  'references[].reference': 'when it is available on request (SPEC § 3)',
  'meta.canonical': 'about the file',
  'meta.version': 'about the file',
  'meta.lastModified': 'about the file',
  'meta.language': 'sets the page language',
  'meta.translations[].language': 'about the file',
  'meta.translations[].url': 'about the file',
};
const skip = /(^|\.)custom$/; // SPEC § 7: a display SHOULD NOT render it

/** Every leaf: its path, its schema, and how to put a value there. `pick` chooses a oneOf branch. */
function* leaves(node, path = '', build = (v) => v) {
  const s = node.$ref ? { ...schema.definitions[node.$ref.split('/').pop()], ref: node.$ref } : node;
  if (skip.test(path)) return;
  const branches = s.oneOf ?? s.anyOf;
  if (branches) {
    for (const b of branches) yield* leaves(b, path, build);
  } else if (s.type === 'object') {
    for (const [k, v] of Object.entries(s.properties ?? {}))
      yield* leaves(v, path ? `${path}.${k}` : k, (x) => build({ [k]: x }));
  } else if (s.type === 'array') {
    yield* leaves(s.items, `${path}[]`, (x) => build([x]));
  } else {
    yield { path, s, build };
  }
}
const all = [...leaves(schema)];

/** A value of the right kind, and what a reader should then see. */
const sample = ({ path, s }) => {
  if (s.type === 'boolean') return [true, 'available on request'];
  if (s.ref?.endsWith('iso8601')) return ['2017-05-09', 'May 2017'];
  if (path.endsWith('countryCode')) return ['PT', 'Portugal'];
  if (path.endsWith('email')) return ['zebra@example.org', 'zebra@example.org'];
  if (path.endsWith('url')) return ['https://zebra.example.org/x', 'zebra.example.org/x'];
  if (path.endsWith('doi')) return ['10.1000/zebra', 'DOI 10.1000/zebra'];
  return ['Zebra', 'Zebra'];
};

test('the schema has the fields this test thinks it has', () => {
  assert.ok(all.length > 110, `${all.length} fields`);
  for (const path of Object.keys(HIDDEN)) assert.ok(all.some((l) => l.path === path), `no such field: ${path}`);
});

test('every field, alone in the resume, is shown or is on the hidden list', () => {
  for (const leaf of all) {
    const [value, words] = sample(leaf);
    const seen = bodyText(check(render(leaf.build(value)), leaf.path));
    const shown = seen.toLowerCase().includes(words.toLowerCase());
    const conditional = /^when/.test(HIDDEN[leaf.path] ?? '');
    if (!(leaf.path in HIDDEN)) assert.ok(shown, `${leaf.path} vanished: ${JSON.stringify(seen)}`);
    else if (!conditional) assert.ok(!shown, `${leaf.path} is on the hidden list but shows`);
  }
});

const merge = (a, b) => {
  if (Array.isArray(a) && Array.isArray(b)) return a[0] && b[0] && typeof a[0] === 'object' && typeof b[0] === 'object' ? [merge(a[0], b[0])] : [...a, ...b];
  if (a && b && typeof a === 'object' && typeof b === 'object' && !(b instanceof Date) && !Array.isArray(a) && !Array.isArray(b)) {
    const out = { ...a };
    for (const [k, v] of Object.entries(b)) out[k] = k in out ? merge(out[k], v) : v;
    return out;
  }
  return b;
};
const word = (i) => `Zed${String.fromCharCode(97 + (i % 26))}${String.fromCharCode(97 + Math.floor(i / 26))}q`;
/** A resume with every field filled, each with its own word where the field is free text. */
const full = (without = () => false, place = 'object') => {
  const words = new Map();
  let resume = {};
  all.forEach((leaf, i) => {
    const [value, seen] = sample(leaf);
    const mine = value === 'Zebra' ? word(i) : value;
    if (leaf.path === 'references[].availableOnRequest' || without(leaf)) return;
    // A location is one text or one object (SPEC § 4), so one resume can't hold both.
    if (/\]\.location/.test(leaf.path) && leaf.path.endsWith('.location') !== (place === 'text')) return;
    resume = merge(resume, leaf.build(mine));
    words.set(leaf.path + i, [leaf.path, value === 'Zebra' ? mine : seen]);
  });
  return [resume, [...words.values()]];
};

test('a resume with every field at once shows each of them once', () => {
  for (const place of ['object', 'text']) {
  const [resume, words] = full(undefined, place);
  const seen = bodyText(check(render(resume), 'full'));
  for (const [path, w] of words) {
    if (path in HIDDEN || !/^Zed/.test(w)) continue;
    assert.equal(seen.split(w).length - 1, 1, `${path} (${w}) appears ${seen.split(w).length - 1} times`);
  }
  }
});

const BLANK = [undefined, null, '', '  \n ', [], {}, [null], [''], [{}]];
const WRONG = [0, 42, -1, true, false, Number.NaN, 'text', '\u0000', ['a', 'b'], { a: 'b' }, [[['x']]], new Date(Number.NaN), new Date(0)];
const HARD = [
  'x'.repeat(5000), '<script>alert(1)</script>', '"><img src=x onerror=alert(1)>', "' onmouseover='x", '&amp; &lt;b&gt;', '**', '_', '[a](javascript:alert(1))',
  '{{name}} ${name}', '__proto__', 'constructor', 'toString', 'മലയാളം', 'العربية', '日本語の履歴書', '👩‍💻', '\uD800', '\u202Eevil', 'https://', 'https://www.', '-', '—', '%', 'null', '2020-13-45',
];

test('a field in any state never breaks the page, and never takes another field with it', () => {
  const list = all.filter((l) => !skip.test(l.path));
  for (const leaf of list) {
    // What is on the page with this field simply absent must stay there with it in any state.
    const [rest, words] = full((l) => l.path === leaf.path);
    const visible = words.filter(([path, w]) => !(path in HIDDEN) && /^Zed/.test(w));
    for (const value of [...BLANK, ...WRONG, ...HARD]) {
      check(render(leaf.build(value)), `${leaf.path} = ${String(JSON.stringify(value)).slice(0, 40)}`);
      const seen = bodyText(check(render(merge(rest, leaf.build(value))), leaf.path));
      for (const [path, w] of visible) {
        if (path === leaf.path || path.startsWith(`${leaf.path}.`)) continue; // a text location replaces the whole object
        // The two fields SPEC § 3 lets win over another.
        if (leaf.path === 'references[].availableOnRequest' && path === 'references[].reference') continue;
        assert.ok(seen.includes(w), `${leaf.path} = ${String(JSON.stringify(value)).slice(0, 40)} hid ${path}`);
      }
    }
  }
});

test('blank means absent: no heading, label, separator or empty tag is left behind', () => {
  const empty = render({}).replace(/<title>.*<\/title>/, '');
  for (const leaf of all)
    for (const value of BLANK) assert.equal(render(leaf.build(value)).replace(/<title>.*<\/title>/, ''), empty, `${leaf.path} = ${JSON.stringify(value)}`);
  for (const section of Object.keys(schema.properties)) for (const value of [...BLANK, 'x', 7, [[]]]) check(render({ [section]: value }), section);
});

test("the schema's own valid resumes all render", () => {
  const dir = join(import.meta.dirname, 'conformance');
  for (const f of readdirSync(dir)) check(render(JSON.parse(readFileSync(join(dir, f), 'utf8'))), f);
});
