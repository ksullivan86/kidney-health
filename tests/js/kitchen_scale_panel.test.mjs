// The scale panel in the food entry sheet (js/views/scale.js) with a fake API: the button shows only when there is a scale, a
// steady weight fills in the grams as if typed, someone else's hold offers Take over, and closing lets go. Run by
// tests/test_kitchen_scale_ui.py. No network.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import test from 'node:test';
import { makePage, settle } from './fake_page.mjs';

const read = (rel) => readFileSync(new URL(`../../app/static/${rel}`, import.meta.url), 'utf8');
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const steady = (g) => [[1000, g], [800, g], [600, g], [400, g], [200, g], [0, g]];

const opened = [];
test.afterEach(() => { for (const dlg of opened.splice(0)) { dlg.open = false; dlg.fire('close'); } }); // a failed test stops polling too

function setup(answer, win = {}) {
  const page = makePage();
  const calls = [];
  const KH = {
    request: async (method, path, body) => { calls.push([method, path, body]); return answer(method, path, body); },
  };
  for (const id of ['entry-scale-open', 'entry-scale', 'entry-scale-weight', 'entry-scale-status', 'entry-scale-tare', 'entry-scale-take',
    'entry-scale-done']) page.$(`#${id}`).tag = /open|tare|take|done/.test(id) ? 'button' : 'div';
  const dlg = page.$('#sheet-entry'); dlg.open = true; opened.push(dlg);
  const grams = page.$('#entry-grams'); grams.tag = 'input';
  const inputs = [];
  grams.addEventListener('input', () => inputs.push(grams.value));
  const context = vm.createContext({ window: { KH, ...win }, document: page.document, Event: page.Event, setTimeout, clearTimeout, console });
  vm.runInContext(read('js/engine/scale.js'), context);
  vm.runInContext(read('js/views/scale.js'), context);
  return { page, KH, calls, dlg, grams, inputs };
}

test('no scale: no button', async () => {
  const { page, KH } = setup(() => ({ available: false }));
  KH.scale.sheetOpened();
  await settle();
  assert.equal(page.$('#entry-scale-open').hidden, true);
});

test('a steady weight fills in the grams; Done lets go', async () => {
  let view = { available: true, state: 'ready', grams: 0, recent: steady(0), holder: null, mine: true };
  const { page, KH, calls, dlg, grams, inputs } = setup((method, path) => {
    if (path === '/api/scale') return { available: true, state: 'idle', grams: null, recent: [], holder: null, mine: false };
    return view;
  });
  KH.scale.sheetOpened();
  await settle();
  const open = page.$('#entry-scale-open');
  assert.equal(open.hidden, false, 'there is a scale: the button shows');
  assert.ok(!calls.some(([, p]) => p.includes('live')), 'opening the sheet does not connect to the scale');
  open.fire('click');
  await wait(350);
  assert.equal(page.$('#entry-scale').hidden, false);
  assert.ok(calls.some(([m, p]) => m === 'POST' && p === '/api/scale/claim'));
  assert.equal(page.$('#entry-scale-status').textContent, 'Put the food on the scale.');
  assert.deepEqual(inputs, [], 'an empty scale fills in nothing');
  view = { ...view, grams: 152.4, recent: steady(152.4) };
  await wait(350);
  assert.equal(grams.value, '152.4');
  assert.deepEqual(inputs, ['152.4'], 'filled in once, as if typed');
  assert.equal(page.$('#entry-scale-status').textContent, '152.4 g is filled in.');
  assert.equal(page.$('#entry-scale-weight').textContent, '152.4 g');
  await wait(300);
  assert.deepEqual(inputs, ['152.4'], 'the same weight is not filled in again');
  view = { ...view, recent: [[300, 140], [200, 150], [100, 160], [0, 170.1]] };
  await wait(300);
  assert.equal(page.$('#entry-scale-status').textContent, 'Hold still…');
  page.$('#entry-scale-done').fire('click');
  await settle();
  assert.equal(page.$('#entry-scale').hidden, true);
  assert.ok(calls.some(([m, p]) => m === 'POST' && p === '/api/scale/release'));
  const asked = calls.length;
  await wait(400);
  assert.equal(calls.length, asked, 'no more asking once closed');
  assert.ok(dlg);
});

test('someone else is weighing: say who and offer Take over; Zero is theirs', async () => {
  let mine = false;
  const { page, KH, calls } = setup((method, path, body) => {
    if (path === '/api/scale') return { available: true, state: 'idle' };
    if (path === '/api/scale/claim') {
      if (!body.take_over) { const e = new Error('Ana is using the scale.'); e.status = 409; throw e; }
      mine = true;
    }
    return { available: true, state: 'ready', grams: 80, recent: steady(80), holder: { name: mine ? 'Sam' : 'Ana', since_s: 3 }, mine };
  });
  KH.scale.sheetOpened();
  await settle();
  page.$('#entry-scale-open').fire('click');
  await wait(350);
  assert.equal(page.$('#entry-scale-status').textContent, 'Ana is using the scale. You can take over.');
  assert.equal(page.$('#entry-scale-take').hidden, false);
  assert.equal(page.$('#entry-scale-tare').disabled, true);
  assert.equal(page.$('#entry-grams').value, '', 'someone else\'s weight is not filled in');
  page.$('#entry-scale-take').fire('click');
  await wait(350);
  assert.ok(calls.some(([, p, b]) => p === '/api/scale/claim' && b && b.take_over === true));
  assert.equal(page.$('#entry-scale-take').hidden, true);
  assert.equal(page.$('#entry-grams').value, '80');
  page.$('#sheet-entry').open = false; page.$('#sheet-entry').fire('close');
});

test('closing the sheet closes the panel and lets go', async () => {
  const { page, KH, calls, dlg } = setup((method, path) => (path === '/api/scale'
    ? { available: true, state: 'idle' } : { available: true, state: 'connecting', grams: null, recent: [], holder: null, mine: true }));
  KH.scale.sheetOpened();
  await settle();
  page.$('#entry-scale-open').fire('click');
  await wait(300);
  assert.equal(page.$('#entry-scale-status').textContent, 'Connecting to the scale…');
  dlg.open = false;
  dlg.fire('close');
  await settle();
  assert.equal(page.$('#entry-scale').hidden, true);
  assert.equal(page.$('#entry-scale-open').hidden, true);
  assert.ok(calls.some(([, p]) => p === '/api/scale/release'));
});

test('Bluetooth off or not allowed is said plainly', async () => {
  for (const [state, words] of [['bluetooth_off', 'Bluetooth is off'], ['not_allowed', 'may not use Bluetooth'], ['unreachable', 'not answering']]) {
    const { page, KH, dlg } = setup((method, path) => (path === '/api/scale'
      ? { available: true, state: 'idle' } : { available: true, state, grams: null, recent: [], holder: null, mine: true }));
    KH.scale.sheetOpened();
    await settle();
    page.$('#entry-scale-open').fire('click');
    await wait(300);
    assert.ok(page.$('#entry-scale-status').textContent.includes(words), state);
    dlg.open = false; dlg.fire('close');
  }
});

test('several scales: only those that answer are offered, and one that answers alone is used with no picker', async () => {
  const scales = [{ id: '1', name: 'Plate scale' }, { id: '2', name: 'Soup scale' }];
  const { page, KH, calls } = setup((method, path) => {
    const id = (/scale=(\d)/.exec(path) || [])[1] || '1';
    if (path === '/api/scale') return { available: true, state: 'idle', grams: null, recent: [], holder: null, mine: false, scale: '1', scales };
    const state = id === '2' ? 'ready' : 'unreachable'; // the plate scale is off
    return { available: true, state, grams: 0, recent: state === 'ready' ? steady(0) : [], holder: null, mine: true, scale: id, scales };
  });
  KH.scale.sheetOpened();
  await settle();
  page.$('#entry-scale-open').fire('click');
  await wait(1900); // the plate scale is asked again for a second: a server that is still connecting says unreachable too
  assert.equal(KH.scaleEngine.chosen(), '2', 'the one scale that answered is used');
  assert.ok(calls.some(([m, p]) => m === 'POST' && p === '/api/scale/claim?scale=2'));
  assert.equal(page.$('#entry-scale-pick').hidden, true, 'one scale answered: no picker');
  assert.equal(page.$('#entry-scale-status').textContent, 'Put the food on the scale.');
  page.$('#entry-scale-done').fire('click');
  await settle();
});
