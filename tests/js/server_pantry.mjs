#!/usr/bin/env node
// Device mode: the iPhone app's pantry is the server's while paired both ways (js/mock/pantry.js, app/app_gateway.py).
//
//   node tests/js/server_pantry.mjs           not paired: the pantry stays on the phone, and Grocy and Tandoor are off
//   node tests/js/server_pantry.mjs --relay   the real server: each bridge request is written to stdout as one line "@@ {json}"
//                                             and its answer read from stdin (tests/test_server_pantry_phone.py carries it to the
//                                             real routes through the app's allow-list, and plays the web app).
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
const food = (api, name) => api._foods.find((f) => f.source === 'builtin' && f.name === name);

// ---------------------------------------------------------------------------------------------------------------- not paired
async function alone() {
  const { api } = page((req) => (req.kind === 'serverInfo' ? { ok: true, paired: false } : { error: 'not_paired' }));
  const banana = food(api, 'Banana, raw');
  const made = await api.request('POST', '/api/pantry', { name: 'Bananas', food_id: banana.id, open_g: 300 });
  ok(() => assert.equal(made.food_id, banana.id), 'A1 not paired: kept on the phone');
  const used = await api.request('POST', '/api/pantry/use', { items: [{ food_id: banana.id, grams: 100 }] });
  ok(() => assert.equal(used.used[0].on_hand_g, 200), 'A2 taking stock out on the phone');
  const links = await api.request('GET', '/api/pantry/links');
  ok(() => assert.deepEqual(plain(links), { enabled: false, can_use: false, private_hosts: false, apps: [], links: [] }), 'A3 links off');
  await rejects(api.request('POST', '/api/pantry/links/grocy/import'), 404, null, 'A4 no Grocy without a server');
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
  const banana = food(api, 'Banana, raw');
  const apple = food(api, 'Apple, raw, with skin');
  const onlyHere = food(api, 'Egg white');

  // Before pairing, the phone has its own pantry.
  await api.request('POST', '/api/pantry', { name: 'Bananas', food_id: banana.id, open_g: 300 });
  await api.request('POST', '/api/pantry', { name: 'Eggs', food_id: onlyHere.id, packs: 2, pack_g: 50 });
  // The server has its own.
  const serverApple = (await web('GET', '/api/foods?q=apple')).json.foods.find((f) => f.name === 'Apple, raw, with skin');
  await web('POST', '/api/pantry', { name: 'Apples', food_id: serverApple.id, packs: 3, pack_g: 180, place: 'fridge' });

  paired = true;
  A.forget();
  const list = await api.request('GET', '/api/pantry');
  const byName = Object.fromEntries(list.items.map((it) => [it.name, it]));
  ok(() => assert.deepEqual(Object.keys(byName).sort(), ['Apples', 'Bananas', 'Eggs']), 'R1 paired: one pantry, the phone\'s sent there');
  ok(() => assert.equal(api._pantryMine().length, 0), 'R1 nothing kept on the phone after sending');
  ok(() => assert.equal(byName.Apples.food_id, apple.id), 'R2 the server\'s food is named by the phone\'s id');
  ok(() => assert.equal(byName.Bananas.food_id, banana.id), 'R2 and the phone\'s own item kept its food');
  ok(() => assert.equal(byName.Eggs.food_id, null), 'R3 a food the server does not have: the item is kept without it');
  const onServer = (await web('GET', '/api/pantry')).json.items;
  ok(() => assert.equal(onServer.length, 3), 'R4 the web app sees the same three');

  const used = await api.request('POST', '/api/pantry/use', { items: [{ food_id: apple.id, grams: 200 }, { food_id: onlyHere.id, grams: 30 }] });
  ok(() => assert.equal(used.used[0].food_id, apple.id), 'R5 taking stock out on the server, named here');
  ok(() => assert.equal(used.used[0].on_hand_g, 340), 'R5 the server took 200 g of 540 g');
  ok(() => assert.deepEqual(plain(used.missing), [onlyHere.id]), 'R6 a food the server does not know is missing');

  const changed = await api.request('PUT', `/api/pantry/${byName.Bananas.id}`, { name: 'Bananas', food_id: banana.id, open_g: 120 });
  ok(() => assert.equal(changed.open_g, 120), 'R7 changed on the server');
  ok(() => assert.equal(changed.food_id, banana.id), 'R7 its food named here');
  await rejects(api.request('POST', '/api/pantry', { name: '' }), 400, /name/, 'R8 a mistake reads the same as without a server');
  await api.request('DELETE', `/api/pantry/${byName.Eggs.id}`);
  const after = (await web('GET', '/api/pantry')).json.items.map((it) => it.name).sort();
  ok(() => assert.deepEqual(after, ['Apples', 'Bananas']), 'R9 removed on the server');

  const links = await api.request('GET', '/api/pantry/links');
  ok(() => assert.equal(links.enabled, false), 'R10 links follow the server\'s switch (off)');
  await rejects(api.request('PUT', '/api/pantry/links/grocy', { base_url: 'https://grocy.example.com', key: 'k' }), 404, /web app/,
    'R11 a link is never set up from the phone');

  // The household from the phone (design note 68): make it, two homes with their own pantry, invite by user name, and say yes to one.
  const H = '/api/household';
  ok(() => assert.equal(list.household, null), 'H1 in no household yet');
  const people = await api.request('POST', H, { name: 'Home', move_mine: true });
  ok(() => assert.equal(people.household.members.length, 1), 'H2 made on the server');
  const lake = await api.request('POST', `${H}/homes`, { name: 'Lake' });
  await api.request('PUT', `${H}/homes/${lake.id}/place`, { lat: 44.42, lon: -121.73 });
  const homes = (await api.request('GET', `${H}/homes`)).homes;
  ok(() => assert.deepEqual(plain(homes.map((x) => [x.name, x.lat])), [['Home', null], ['Lake', 44.42]]), 'H3 two homes, and where one is');
  await api.request('POST', '/api/pantry', { name: 'Firewood snacks', home_id: lake.id });
  const atLake = await api.request('GET', `/api/pantry?home_id=${lake.id}`);
  ok(() => assert.deepEqual(plain(atLake.items.map((it) => it.name)), ['Firewood snacks']), 'H4 one home\'s pantry');
  ok(() => assert.equal(atLake.household, 'Home'), 'H4 the list says whose it is');
  const others = await api.request('GET', `${H}/people`);
  ok(() => assert.deepEqual(plain(others.people.map((x) => x.username)), ['sam']), 'H5 who can be invited');
  await api.request('POST', `${H}/asks`, { username: 'sam' });
  const theirs = (await web('GET', `${H}/asks/mine`, undefined)).json;
  ok(() => assert.deepEqual(theirs.asks, []), 'H6 the one who invites has no invite');
  const mine = (await ask({ sam: { method: 'GET', path: `${H}/asks/mine` } })).json.asks;
  ok(() => assert.equal(mine[0].household, 'Home'), 'H7 Sam sees it');
  ok(() => assert.equal(mine.length, 1), 'H7 once');
  await ask({ sam: { method: 'POST', path: `${H}/asks/${mine[0].id}/accept`, json: {} } });
  const both = await api.request('GET', H);
  ok(() => assert.deepEqual(plain(both.household.members.map((m) => m.name).sort()), ['admin', 'sam']), 'H8 Sam is in it');
  const walls = await api.request('GET', `${H}/kitchen-tokens`).catch((e) => e.status);
  ok(() => assert.equal(walls, 404), 'H9 Kitchen Wall tokens stay in the web app');

  offline = true;
  await rejects(api.request('GET', '/api/pantry'), 503, /cannot be reached/, 'R12 offline: said, not a stale list');
}

await alone();
if (RELAY) await real();
console.log(`server pantry${RELAY ? ' (real server)' : ''}: ${checks} checks passed`);
process.exit(0);
