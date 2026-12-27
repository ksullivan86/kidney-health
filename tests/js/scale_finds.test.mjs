// The iPhone app finds the scale again when it moves between the phone and the kitchen's bridge (owner, 2026-12-25: "the pantry re
// weigh isnt connecting to the scale (it conneted fine with the add)"). The real reader (js/views/scale.js) on the real in-page
// API (js/mock/scale.js), with a stand-in app and server. The scale has one Bluetooth link: `has` is who holds it.
// Run by tests/test_kitchen_scale_ui.py. No network.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { loadDemo } from './demo_loader.mjs';
import { makePage } from './fake_page.mjs';

const VIEW = readFileSync(new URL('../../app/static/js/views/scale.js', import.meta.url), 'utf8');
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const readings = (g) => [1000, 800, 600, 400, 200, 0].map((age) => [age, g]);
const open = [];
test.afterEach(() => { for (const r of open.splice(0)) r.stop(); });

function phone(world) {
  const KH = loadDemo({ navigator: { userAgent: 'node', onLine: true, storage: {} }, globals: { KDL_PREVIEW: true, KDL_DEVICE: true } });
  const api = KH.mock.start({ seed: false });
  const global = new KH.constructor.constructor('return globalThis')();
  const stops = [];
  let reads = 0;
  const json = (status, body) => ({ ok: true, status, json: JSON.stringify(body) });
  global.webkit = { messageHandlers: { bridge: { postMessage: async (req) => {
    if (req.kind === 'serverInfo') return { ok: true, paired: true, server: 'https://food.home.example' };
    if (req.kind === 'serverApi') {
      if (req.path === '/push/v1/about') return json(200, { account: { id: 1 }, api_version: 1 });
      if (req.path.startsWith('/push/v1/api/scale')) {
        if (world.serverScale === false) return json(200, { available: false });
        const ready = world.has === 'bridge';
        return json(200, { available: true, state: ready ? 'ready' : 'unreachable', grams: ready ? 220 : null, recent: ready ? readings(220) : [],
          holder: null, mine: true, scale: '1', scales: [{ id: '1', name: 'Kitchen scale' }] });
      }
      return json(404, { detail: 'Not Found' });
    }
    if (req.kind === 'scaleStatus') return { ok: true, available: true, reason: null };
    if (req.kind === 'scaleRead') {
      reads += 1;
      if (world.silent) return { ok: true, available: true, state: 'ready', grams: null, recent: [], holder: null, mine: true };
      if (world.bluetooth === 'off') return { ok: true, available: true, state: 'bluetooth_off', grams: null, recent: [], holder: null, mine: true };
      const ready = world.has === 'phone';
      return { ok: true, available: true, state: ready ? 'ready' : 'connecting', grams: ready ? 180 : null, recent: ready ? readings(180) : [], holder: null, mine: true };
    }
    if (req.kind === 'scaleStop') { stops.push(Date.now()); return { ok: true }; }
    return { error: 'bad_request' };
  } } } };
  global.document = makePage().document;
  KH.request = (method, path, body) => api.request(method, path, body);
  new global.Function('setTimeout', 'clearTimeout', VIEW)(setTimeout, clearTimeout);
  const seen = [];
  const reader = KH.scaleLive.reader((v) => seen.push(v));
  open.push(reader);
  return { KH, reader, seen, stops, reads: () => reads, last: () => seen[seen.length - 1] };
}

test('the phone weighed last, then the bridge took the scale back: weighing goes through the server', async () => {
  const world = { has: 'phone' };
  const p = phone(world);
  await p.reader.start();
  await wait(400);
  assert.deepEqual([p.last().live, p.last().grams, p.KH.scaleEngine.chosen()], [true, 180, 'phone']);
  p.reader.stop();
  world.has = 'bridge';
  await p.reader.start(); // the pantry's Weigh, right after
  await wait(400);
  assert.deepEqual([p.last().live, p.last().grams, p.KH.scaleEngine.chosen()], [true, 220, '1']);
  assert.ok(p.stops.length >= 2, 'the phone stops looking, so it does not take the bridge\'s scale');
});

test('the server\'s scale was used last, then its bridge went away: weighing goes over Bluetooth', async () => {
  const world = { has: 'bridge' };
  const p = phone(world);
  await p.reader.start();
  await wait(400);
  assert.equal(p.last().grams, 220);
  p.reader.stop();
  world.has = 'phone';
  await p.reader.start();
  await wait(400);
  assert.deepEqual([p.last().live, p.last().grams, p.KH.scaleEngine.chosen()], [true, 180, 'phone']);
});

test('the bridge takes the scale while the screen is open: it is found again after a few seconds', async () => {
  const world = { has: 'phone' };
  const p = phone(world);
  await p.reader.start();
  await wait(400);
  assert.equal(p.last().grams, 180);
  world.has = 'bridge';
  for (let i = 0; i < 75 && p.last().grams !== 220; i++) await wait(200);
  assert.deepEqual([p.last().live, p.last().grams, p.KH.scaleEngine.chosen()], [true, 220, '1']);
});

test('Bluetooth off is said, and turning it on is noticed', async () => {
  const world = { has: 'phone', bluetooth: 'off', serverScale: false };
  const p = phone(world);
  await p.reader.start();
  await wait(400);
  assert.match(p.last().text, /^Bluetooth is off/);
  world.bluetooth = 'on';
  await wait(600);
  assert.equal(p.last().grams, 180);
});

test('a scale the bridge holds, on a server that is still connecting: the phone\'s Bluetooth stays out of it', async () => {
  const world = { has: 'nobody' };
  const p = phone(world);
  const started = p.reader.start();
  await wait(1500); // the server says unreachable, then its bridge answers, as in a browser
  assert.equal(p.reads(), 0, 'the phone has not looked for the scale: it could have taken the bridge\'s only link');
  world.has = 'bridge';
  await started;
  await wait(400);
  assert.deepEqual([p.last().live, p.last().grams, p.KH.scaleEngine.chosen(), p.reads()], [true, 220, '1', 0]);
});

test('a phone that is connected but gets no weight does not count: the kitchen\'s scale is used', async () => {
  const world = { has: 'phone', silent: true };
  const p = phone(world);
  p.reader.start();
  await wait(3500);
  assert.equal(p.last().live, false);
  world.has = 'bridge';
  for (let i = 0; i < 60 && !p.last().live; i++) await wait(200);
  assert.deepEqual([p.last().live, p.last().grams, p.KH.scaleEngine.chosen()], [true, 220, '1']);
});
