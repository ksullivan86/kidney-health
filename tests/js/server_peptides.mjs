#!/usr/bin/env node
// Device mode: the iPhone app's peptide log is the server's while paired both ways (js/mock/peptides.js, app/app_gateway.py).
//
//   node tests/js/server_peptides.mjs           not paired: the log stays on the phone
//   node tests/js/server_peptides.mjs --relay   the real server, as in server_pantry.mjs (tests/test_server_peptides_phone.py)
// Exits 1 with the failed check on any mismatch.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { loadDemo } from './demo_loader.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const FOODS = readFileSync(join(ROOT, 'data', 'foods.json'), 'utf8');
const RELAY = process.argv.includes('--relay');
const plain = (v) => JSON.parse(JSON.stringify(v));
let checks = 0;
const ok = (fn, label) => { checks += 1; try { fn(); } catch (e) { e.message = `${label}: ${e.message}`; throw e; } };
async function rejects(promise, status, re, label) {
  checks += 1;
  try { await promise; } catch (e) {
    try { assert.equal(e.status, status); if (re) assert.match(String(e.detail || e.message), re); } catch (x) { x.message = `${label}: ${x.message}`; throw x; }
    return;
  }
  throw new Error(`${label}: it went through`);
}

function page(bridge) {
  const KH = loadDemo({ navigator: { userAgent: 'node', onLine: true, storage: {} }, globals: { KDL_PREVIEW: true, KDL_DEVICE: true } });
  KH.mock.instance = new KH.mock.MockApi({ foodsData: JSON.parse(FOODS), seed: false });
  const global = new KH.constructor.constructor('return globalThis')();
  global.webkit = { messageHandlers: { bridge: { postMessage: async (req) => bridge(plain(req)) } } };
  return { KH, api: KH.mock.instance, A: KH.mock.serverApi };
}
const LIST = '/api/peptides?start=2026-01-01&end=2026-01-31';
const log = (name, amount, date, more = {}) => ({ name, amount, unit: 'mg', date, ...more });

// ---------------------------------------------------------------------------------------------------------------- not paired
async function alone() {
  const { api } = page((req) => (req.kind === 'serverInfo' ? { ok: true, paired: false } : { error: 'not_paired' }));
  const made = await api.request('POST', '/api/peptides', log('BPC-157', 0.25, '2026-01-02'));
  const list = await api.request('GET', LIST);
  ok(() => assert.deepEqual(plain(list.logs), [plain(made)]), 'A1 not paired: kept on the phone');
  await rejects(api.request('POST', '/api/peptides', log('Lantus', 4, '2026-01-02')), 400, /not for insulin/, 'A2 insulin is refused here too');
  await api.request('DELETE', `/api/peptides/${made.id}`);
  ok(() => assert.equal(api._peptidesOf(api._currentUser().id).length, 0), 'A3 removed');
}

// ---------------------------------------------------------------------------------------------------------------- the real server
function relay() {
  const rl = createInterface({ input: process.stdin });
  const waiting = [];
  rl.on('line', (line) => { const next = waiting.shift(); if (next) next(JSON.parse(line)); });
  return (msg) => new Promise((resolve) => { waiting.push(resolve); process.stdout.write(`@@ ${JSON.stringify(msg)}\n`); });
}
async function real() {
  const ask = relay();
  const web = async (method, path, json) => ask({ web: { method, path, json } });
  let paired = false;
  let offline = false;
  const p = page((req) => {
    if (!paired) return req.kind === 'serverInfo' ? { ok: true, paired: false } : { error: 'not_paired' };
    if (offline && req.kind === 'serverApi') return { error: 'offline' };
    return ask({ bridge: req });
  });
  const { api, A } = p;
  // Before pairing, the phone has its own log and schedule. The server has one too.
  await api.request('POST', '/api/peptides', log('Tirzepatide', 2.5, '2026-01-03', { time: '08:00', site: 'thigh_left', note: 'phone' }));
  await api.request('POST', '/api/peptides', log('Tirzepatide', 2.5, '2026-01-10'));
  await api.request('PUT', '/api/peptides/schedule', { name: 'Tirzepatide', every_days: 7 });
  await web('POST', '/api/peptides', log('BPC-157', 0.25, '2026-01-05'));

  paired = true;
  A.forget();
  const list = await api.request('GET', LIST);
  ok(() => assert.deepEqual(plain(list.logs.map((r) => [r.name, r.date])), [['Tirzepatide', '2026-01-03'], ['BPC-157', '2026-01-05'], ['Tirzepatide', '2026-01-10']]), 'R1 paired: one log');
  ok(() => assert.deepEqual([list.logs[0].time, list.logs[0].site, list.logs[0].note], ['08:00', 'thigh_left', 'phone']), 'R1 sent whole');
  ok(() => assert.equal(list.peptides[0].next, '2026-01-17'), 'R2 the schedule went along');
  ok(() => assert.equal(api._peptidesOf(api._currentUser().id).length, 0), 'R3 nothing kept on the phone after sending');
  await api.request('GET', LIST);
  ok(() => assert.equal(list.logs.length, 3), 'R3 nothing sent twice');

  const changed = await api.request('PUT', `/api/peptides/${list.logs[1].id}`, log('BPC-157', 0.5, '2026-01-06'));
  ok(() => assert.equal(changed.amount, 0.5), 'R4 changed on the server');
  await rejects(api.request('POST', '/api/peptides', log('Humalog', 4, '2026-01-06')), 400, /not for insulin/, 'R5 a mistake reads the same');
  await api.request('DELETE', `/api/peptides/${changed.id}`);
  const after = (await web('GET', LIST)).json.logs.map((r) => r.name);
  ok(() => assert.deepEqual(plain(after), ['Tirzepatide', 'Tirzepatide']), 'R6 the web app sees the same');

  offline = true;
  A.forget();
  await rejects(api.request('GET', LIST), 503, /cannot be reached/, 'R7 offline: said, not half a log');
  await api.request('POST', '/api/peptides', log('Tirzepatide', 5, '2026-01-17'));
  ok(() => assert.equal(api._peptidesOf(api._currentUser().id).length, 1), 'R8 offline: a new log is kept here');
  offline = false;
  A.forget();
  const again = await api.request('GET', LIST);
  ok(() => assert.deepEqual(plain(again.logs.map((r) => r.amount)), [2.5, 2.5, 5]), 'R9 and sent when the server is back');
}

await alone();
if (RELAY) await real();
console.log(`server peptides${RELAY ? ' (real server)' : ''}: ${checks} checks passed`);
process.exit(0);
