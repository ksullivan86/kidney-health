// A Bluetooth scale of the browser's own (js/web_scale.js) with a pretend navigator.bluetooth, and the packets it reads
// (js/engine/scale.js; the same ones as ios KitchenScaleTests.swift). Run by tests/test_web_scale.py. No network.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const JS = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'app', 'static', 'js');
const HDS_194 = [0x03, 0xce, 0x07, 0x94, 0x00, 0x00, 0x5e];
const QN = [0x10, 0x12, 0x00, 0x4c, 0x01, 0x02, 0x05, 0x01, 0xb9, 0x19, 0x7d, 0x7e, 0x1f, 0x02, 0x58, 0x02, 0x01, 0xc0];
const long = (n) => `0000${n.toString(16).padStart(4, '0')}-0000-1000-8000-00805f9b34fb`;
const flush = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); };

function page({ kind = 'hds', refuse = null, noBluetooth = false } = {}) {
  const log = { asked: 0, connects: 0, disconnects: 0, written: [] };
  const store = new Map();
  let notify = null, dropped = null;
  const part = (n) => ({ uuid: long(n), addEventListener: (t, f) => { notify = f; }, startNotifications: async () => {}, writeValue: async (b) => { log.written.push([...b]); } });
  const parts = kind === 'hds' ? [part(0xfff4), part(0x36f5)] : [part(0xfff1)];
  const gatt = { connected: false, connect: async () => { log.connects += 1; gatt.connected = true; return gatt; }, disconnect: () => { log.disconnects += 1; gatt.connected = false; dropped(); },
    getPrimaryService: async () => ({ getCharacteristics: async () => parts }) };
  const device = { gatt, addEventListener: (t, f) => { dropped = f; } };
  const bluetooth = { requestDevice: async () => { log.asked += 1; if (refuse) throw Object.assign(new Error(refuse), { name: refuse }); return device; } };
  const window = { localStorage: { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v), removeItem: (k) => store.delete(k) } };
  window.KH = { flags: {} };
  const ctx = vm.createContext({ window, navigator: noBluetooth ? {} : { bluetooth }, URL, Date, setInterval: () => 1, clearInterval: () => {}, Uint8Array });
  for (const f of ['engine/scale.js', 'web_scale.js']) vm.runInContext(readFileSync(join(JS, f), 'utf8'), ctx);
  const send = (bytes) => { const b = Uint8Array.from(bytes); notify({ target: { value: { buffer: b.buffer, byteOffset: 0, byteLength: b.length } } }); };
  return { KH: window.KH, W: window.KH.webScale, log, store, send, drop: () => { gatt.connected = false; dropped(); } };
}
const none = async () => ({ available: false });

test('the packets of both scales', () => {
  const E = page().KH.scaleEngine;
  assert.equal(E.halfDecentGrams(HDS_194), 194);
  assert.equal(E.halfDecentGrams([0x03, 0xce, 0xff, 0xe2, 0, 0, 0xd0]), -3);
  assert.equal(E.halfDecentGrams([0x03, 0xce, 0x07, 0x94, 0, 0, 0x5f]), null); // damaged
  assert.equal(E.halfDecentGrams([0x03, 0xaa, 0x01, 0x01, 0, 0, 0xa9]), null); // a button
  assert.equal(E.halfDecentGrams([...HDS_194, 0]), null);
  assert.equal(E.qnGrams(QN), 652.5);
  assert.equal(E.qnGrams([...QN.slice(0, 17), 0xc1]), null);
  assert.equal(E.qnTareKey([0x15, 0x04, 0x01, 0x1a]), true);
});

test('nothing changes in a browser without Bluetooth, or until the person connects a scale', async () => {
  assert.equal(await page({ noBluetooth: true }).W.handle('GET', '/api/scale', none), undefined);
  const p = page();
  assert.equal(await p.W.handle('GET', '/api/scale', none), undefined);
  assert.equal(await p.W.handle('GET', '/api/recipes', none), undefined);
  assert.equal(p.log.asked, 0);
});

test('connect, weigh, zero, let go, and weigh again without asking', async () => {
  const p = page();
  assert.equal(await p.W.connect(), true);
  assert.deepEqual(p.log.written[0], [0x03, 0x0a, 0x03, 0xff, 0xff, 0, 0x0a]); // the heartbeat
  assert.equal((await p.W.handle('GET', '/api/scale', none)).available, true);
  p.send(HDS_194);
  const v = await p.W.handle('GET', '/api/scale?live=true', none);
  assert.equal(v.state, 'ready');
  assert.equal(v.grams, 194);
  await p.W.handle('POST', '/api/scale/tare', none);
  assert.deepEqual(p.log.written.at(-1), [0x03, 0x0f, 0, 0, 0, 1, 0x0d]);
  assert.equal((await p.W.handle('POST', '/api/scale/release', none)).state, 'idle');
  assert.equal(p.log.disconnects, 1);
  await p.W.handle('POST', '/api/scale/claim', none);
  await flush();
  assert.equal((await p.W.handle('GET', '/api/scale?live=true', none)).state, 'ready');
  assert.deepEqual([p.log.asked, p.log.connects], [1, 2]);
});

test('a dropped scale says so and connects again while the panel is open', async () => {
  const p = page();
  await p.W.connect();
  p.drop();
  assert.equal((await p.W.handle('GET', '/api/scale?live=true', none)).state, 'connecting');
  await flush();
  assert.equal((await p.W.handle('GET', '/api/scale?live=true', none)).state, 'ready');
});

test('the Arboleaf has no zero of its own: the page takes the weight away', async () => {
  const p = page({ kind: 'qn' });
  await p.W.connect();
  p.send(QN);
  await p.W.handle('POST', '/api/scale/tare', none);
  p.send(QN);
  assert.equal((await p.W.handle('GET', '/api/scale?live=true', none)).grams, 0);
});

test("the server's scales stay first, and this one joins their list", async () => {
  const p = page();
  const server = async () => ({ available: true, scale: '1', scales: [{ id: '1', name: 'Kitchen' }] });
  await p.W.connect();
  const v = await p.W.handle('GET', '/api/scale', server);
  assert.deepEqual([...v.scales.map((x) => x.id)], ['1', 'ble']);
  assert.equal(await p.W.handle('GET', '/api/scale?live=true', server), undefined); // goes to the server
  assert.equal(await p.W.handle('GET', '/api/scale?live=true&scale=1', server), undefined);
  assert.equal((await p.W.handle('GET', '/api/scale?live=true&scale=ble', server)).scale, 'ble');
});

test('closing the browser list is not a connection, and nothing is remembered', async () => {
  const p = page({ refuse: 'NotFoundError' });
  await assert.rejects(p.W.connect(), { name: 'NotFoundError' });
  assert.equal(p.W.known(), false);
  assert.equal(p.store.size, 0);
});

test('stop using it: gone from every screen', async () => {
  const p = page();
  await p.W.connect();
  assert.equal(p.W.known(), true);
  p.W.forget();
  assert.equal(await p.W.handle('GET', '/api/scale', none), undefined);
});
