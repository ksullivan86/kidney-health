// The shared lab save (KH.views.labs.saveImported) sends more than 1,000 results in several requests of at most 1,000, in order,
// with a progress line, adds up the answers, and says plainly what was saved when a later request fails.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import test from 'node:test';

const root = new URL('../../app/static/js/', import.meta.url);
const text = (node) => (typeof node === 'string' ? node : (node?.children || []).map(text).join(''));

function setup(answer) {
  const elements = new Map();
  const posts = [];
  const h = (tag, attrs = {}, ...children) => {
    const node = {
      tag, attrs, parent: null, children: [], value: '', hidden: false, textContent: '',
      append(...nodes) { for (const n of nodes.flat(Infinity).filter((v) => v != null)) { if (typeof n === 'object') n.parent = this; this.children.push(n); } return this; },
      prepend(n) { n.parent = this; this.children.unshift(n); },
      remove() { if (this.parent) this.parent.children = this.parent.children.filter((c) => c !== this); },
      querySelectorAll(sel) {
        const cls = sel.replace(/^\./, '');
        const out = [];
        const walk = (n) => { if (typeof n !== 'object') return; if (String(n.attrs.class || '').split(' ').includes(cls)) out.push(n); n.children.forEach(walk); };
        this.children.forEach(walk);
        return out;
      },
      after() {}, setAttribute() {}, addEventListener() {}, focus() {}, scrollIntoView() {},
    };
    node.append(...children);
    Object.defineProperty(node, 'childNodes', { get() { return this.children; } });
    return node;
  };
  const $ = (sel) => {
    const id = sel.replace(/^#/, '');
    if (!elements.has(id)) elements.set(id, h('div'));
    return elements.get(id);
  };
  const toasts = [];
  const KH = {
    $, h, state: {}, views: {}, forms: {}, toast: (m) => toasts.push(m), toastError: () => {},
    util: { parseDate: (d) => new Date(`${d}T12:00:00Z`), todayStr: () => '2026-10-29', addDays: (d) => d },
    sheets: { onSubmit() {} }, router: { register() {} },
    clear(node) { node.children = []; return node; },
    api: {
      labs: async () => ({ labs: [], alerts: [] }),
      kidneyFunction: async () => ({}),
      importLabs: async (body) => {
        posts.push(body.results.length);
        return answer(posts.length, body);
      },
    },
  };
  const context = vm.createContext({ window: { KH }, console });
  for (const file of ['engine/rules.js', 'engine/kidney_function.js', 'engine/targets.js', 'engine/lab_import.js', 'views/labs.js']) {
    vm.runInContext(readFileSync(new URL(file, root), 'utf8'), context);
  }
  const box = h('div');
  box.append(h('p', { class: 'review' }, 'the review'));
  const rows = (n) => Array.from({ length: n }, (_, i) => ({ analyte: 'potassium', value: 4.4, unit: 'mmol/L', taken_on: `day-${i}`, label: 'Potassium', text: '4.4 mmol/L' }));
  return { KH, box, posts, toasts, rows, live: () => $('#labs-live').textContent, save: KH.views.labs.saveImported };
}

// The progress line is a node whose text is set with textContent.
const firstText = (box) => box.children[0].textContent;

test('2,431 results go in three requests of 1,000, 1,000 and 431, in order, and the answers are added up', async () => {
  const s = setup((n, body) => ({ saved: body.results.length - (n === 1 ? 0 : 1), duplicates: n === 2 ? 1 : 0,
    refused: n === 3 ? [{ index: 5, reason: 'too high' }] : [], alerts: [] }));
  const seen = [];
  s.KH.api.importLabs = (orig => async (body) => { seen.push([firstText(s.box), body.results[0].taken_on]); return orig(body); })(s.KH.api.importLabs);
  let savedCalled = 0;
  const res = await s.save(s.rows(2431), s.box, 'your file', () => { savedCalled += 1; });
  assert.deepEqual(s.posts, [1000, 1000, 431]);
  assert.deepEqual(seen, [['Saving 1,000 of 2,431 results…', 'day-0'], ['Saving 2,000 of 2,431 results…', 'day-1000'], ['Saving 2,431 of 2,431 results…', 'day-2000']]);
  assert.equal(res.saved, 2429);
  assert.equal(res.duplicates, 1);
  assert.deepEqual(JSON.parse(JSON.stringify(res.refused)), [{ index: 2005, reason: 'too high' }]); // the index is the row's own in `kept`
  assert.equal(savedCalled, 1);
  assert.equal(text(s.box.children[0]), 'Saved 2,429 results, 1 already saved, 1 refused.');
  assert.match(text(s.box.children[1]), /^Potassium 4\.4 mmol\/L \(.*\): too high$/);
  assert.equal(s.box.querySelectorAll('.lab-import-progress').length, 0);
});

test('1,000 results or fewer are one request with no progress line', async () => {
  const s = setup((n, body) => ({ saved: body.results.length, duplicates: 0, refused: [], alerts: [] }));
  s.KH.api.importLabs = (orig => async (body) => { assert.equal(s.box.querySelectorAll('.lab-import-progress').length, 0); return orig(body); })(s.KH.api.importLabs);
  await s.save(s.rows(1000), s.box, 'your file');
  assert.deepEqual(s.posts, [1000]);
});

test('a later request that fails keeps the review, says what was saved, and Save again sends them all (the server skips saved ones)', async () => {
  const s = setup((n, body) => {
    if (n === 2) throw Object.assign(new Error('Bad Gateway'), { status: 502, detail: 'The server did not answer.' });
    return { saved: body.results.length, duplicates: 0, refused: [], alerts: [] };
  });
  let savedCalled = 0;
  await assert.rejects(s.save(s.rows(2431), s.box, 'your file', () => { savedCalled += 1; }), (err) => err.handled === true);
  assert.deepEqual(s.posts, [1000, 1000]);
  assert.equal(savedCalled, 0); // the review stays: the file is not forgotten
  const said = 'Saved 1,000 results before it stopped: The server did not answer. 1,431 results were not sent. '
    + 'Press Save again to add them: results already saved are skipped.';
  assert.equal(text(s.box.children[0]), said);
  assert.equal(s.box.children[0].attrs.role, 'alert');
  assert.equal(text(s.box.children[1]), 'the review');
  assert.equal(s.live(), said);
  assert.equal(s.box.querySelectorAll('.lab-import-progress').length, 0);
});

test('a first request that fails is the caller\'s to show, unchanged', async () => {
  const s = setup(() => { throw Object.assign(new Error('bad'), { status: 400, detail: 'results.0.value: too high' }); });
  await assert.rejects(s.save(s.rows(2431), s.box, 'your file'), (err) => err.status === 400 && !err.handled);
  assert.deepEqual(s.posts, [1000]);
  assert.equal(s.box.querySelectorAll('.lab-import-progress').length, 0);
  assert.equal(text(s.box.children[0]), 'the review');
});
