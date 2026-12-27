// Which location's pantry opens (js/engine/home_place.js; design note 68). Where the phone is comes from a fake app and never leaves the page.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import test from 'node:test';

const code = readFileSync(new URL('../../app/static/js/engine/home_place.js', import.meta.url), 'utf8');
const HOME = { id: 1, name: 'Home', main: true, lat: 45.52, lon: -122.68 };
const LAKE = { id: 2, name: 'Lake', lat: 44.42, lon: -121.73 };

function page({ device = true, on = true, answer } = {}) {
  const store = new Map(on ? [['kh.homeByPlace', '1']] : []);
  const asked = [];
  let now = 1000000;
  const context = vm.createContext({ console, Promise, Math, Number,
    setTimeout: (fn, ms, v) => setTimeout(fn, ms === 2500 ? 20 : ms, v), // the wait for the phone, shortened
    Date: class extends Date { static now() { return now; } },
    localStorage: { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v), removeItem: (k) => store.delete(k) },
    webkit: { messageHandlers: { bridge: { postMessage: async (m) => { asked.push({ ...m }); return answer(m); } } } } });
  vm.runInContext(`globalThis.window = globalThis; globalThis.KH = { flags: { DEVICE: ${device} } };`, context);
  vm.runInContext(code, context);
  context.homes = [HOME, LAKE];
  vm.runInContext('KH.request = async () => { if (!homes) throw new Error("404"); return { homes }; };', context);
  return { set: (homes) => { context.homes = homes; }, P: vm.runInContext('KH.homePlace', context), asked, wait: (ms) => { now += ms; } };
}
const at = (home, accuracy = 65) => () => ({ ok: true, lat: home.lat, lon: home.lon, accuracy });

test('the home the phone is at', () => {
  const { P } = page({ answer: at(HOME) });
  assert.equal(P.match([HOME, LAKE], { lat: 45.521, lon: -122.681, accuracy: 65 }), 1);
  assert.equal(P.match([HOME, LAKE], { lat: 44.425, lon: -121.73, accuracy: 65 }), 2);
  assert.equal(P.match([HOME, LAKE], { lat: 45.0, lon: -122.2, accuracy: 65 }), null); // on the road
  assert.equal(P.match([{ id: 3, lat: null, lon: null }], { lat: 45, lon: -122, accuracy: 5 }), null);
  assert.equal(P.match([HOME, LAKE], null), null);
  assert.ok(Math.abs(P.metres(HOME, LAKE) - 143000) < 3000);
});

test('an approximate position counts only when one home fits', () => {
  const { P } = page({ answer: at(HOME) });
  const near = { id: 4, lat: 45.56, lon: -122.68 }; // 4.4 km from Home
  assert.equal(P.match([HOME, LAKE], { lat: 45.55, lon: -122.70, accuracy: 6000 }), 1);
  assert.equal(P.match([HOME, near], { lat: 45.55, lon: -122.70, accuracy: 6000 }), null);
});

test('opens where the phone is, and a home picked by hand stays until the phone is somewhere else', async () => {
  let here = LAKE;
  const p = page({ answer: () => at(here)() });
  assert.deepEqual({ ...(await p.P.pick([HOME, LAKE])) }, { home: 2, base: 2, here: 2 });
  p.P.choose(1); // looking into Home's pantry does not move anyone
  assert.deepEqual({ ...(await p.P.pick([HOME, LAKE])) }, { home: 1, base: 2, here: 2 });
  assert.equal(p.asked.length, 1); // asked at most every two minutes
  p.wait(130000);
  assert.equal((await p.P.pick([HOME, LAKE])).home, 1); // still at the lake
  here = HOME; p.wait(130000);
  await p.P.pick([HOME, LAKE]);
  here = LAKE; p.wait(130000);
  assert.equal((await p.P.pick([HOME, LAKE])).home, 2);
  assert.deepEqual(p.asked[0], { kind: 'homePlace', action: 'here' });
});

test('off, refused, away or in a browser: the main location', async () => {
  for (const [label, opts, asks] of [['off', { on: false, answer: at(LAKE) }, 0], ['a browser', { device: false, answer: at(LAKE) }, 0],
    ['refused', { answer: () => ({ error: 'not_allowed' }) }, 1], ['an older app', { answer: () => { throw new Error('x'); } }, 1]]) {
    const p = page(opts);
    assert.deepEqual({ ...(await p.P.pick([HOME, LAKE])) }, { home: 1, base: 1, here: null }, label);
    assert.equal(p.asked.length, asks, label);
  }
  const p = page({ answer: at(LAKE) });
  assert.equal((await p.P.pick([{ id: 1 }, { id: 2, main: true }])).home, 2);
  await p.P.pick([HOME]); // one location: nothing to choose
  assert.equal(p.asked.length, 1);
});

test('a slow phone: the list opens at the main location, then moves', async () => {
  const p = page({ answer: (m) => new Promise((ok) => { setTimeout(() => ok(at(LAKE)(m)), 60); }) });
  let moved = 0;
  assert.equal((await p.P.pick([HOME, LAKE], () => { moved += 1; })).home, 1);
  await new Promise((ok) => { setTimeout(ok, 100); });
  assert.equal(moved, 1);
  assert.equal((await p.P.pick([HOME, LAKE])).home, 2);
});

test('food comes out of the pantry where the phone is, whatever is being looked at', async () => {
  const p = page({ answer: at(LAKE) });
  await p.P.pick([HOME, LAKE]);
  p.P.choose(1);
  const mine = await p.P.mine();
  assert.deepEqual([mine.home, mine.here], [2, 2]);
  p.set([HOME]);
  assert.equal(await p.P.mine(), null); // one location: nothing to say
  p.set(null);
  assert.equal(await p.P.mine(), null); // in no household
  const web = page({ device: false, answer: at(LAKE) });
  const main = await web.P.mine();
  assert.deepEqual([main.home, main.here], [1, null]);
});

test('a place the app does not know: which locations it could be', async () => {
  const cabin = { id: 3, name: 'Cabin', lat: null, lon: null };
  const p = page({ answer: at(LAKE) });
  await p.P.pick([HOME, cabin]);
  assert.deepEqual([...p.P.unknown([HOME, cabin])].map((x) => x.id), [3]);
  assert.equal(p.P.unknown([HOME, LAKE, cabin]).length, 0); // it is at the lake
  const rough = page({ answer: at(LAKE, 3000) });
  await rough.P.pick([HOME, cabin]);
  assert.equal(rough.P.unknown([HOME, cabin]).length, 0); // too rough to save
  assert.equal(page({ on: false }).P.unknown([HOME, cabin]).length, 0);
});
