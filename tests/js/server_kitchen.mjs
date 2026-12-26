#!/usr/bin/env node
// Device mode: batches, preps and pots on the paired server (js/mock/server_kitchen.js; design notes 43, 56 and 57).
//
//   node tests/js/server_kitchen.mjs           no server, an older server and no connection
//   node tests/js/server_kitchen.mjs --relay   the real server: each bridge request is one line "@@ {json}" on stdout and its answer
//                                              one on stdin (tests/test_server_kitchen_phone.py). The phone and the web app belong
//                                              to two people of one household.
// Exits 1 with the failed check on any mismatch.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { loadDemo } from './demo_loader.mjs';
import { createFakeIndexedDB } from './fake_idb.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const FOODS = readFileSync(join(ROOT, 'data', 'foods.json'), 'utf8');
const RELAY = process.argv.includes('--relay');
const plain = (v) => JSON.parse(JSON.stringify(v));
let checks = 0;
const same = (got, want, label) => { checks += 1; assert.deepEqual(plain(got), want, label); };
async function refused(promise, status, label) {
  checks += 1;
  try { await promise; } catch (e) { assert.equal(e.status, status, `${label}: ${e.message}`); return e; }
  throw new Error(`${label}: it went through`);
}
const CLONE = 'return (v) => (v === undefined ? undefined : structuredClone(v))';

async function page(bridge) {
  const KH = loadDemo({ navigator: { userAgent: 'node', onLine: true, storage: {} }, globals: { KDL_PREVIEW: true, KDL_DEVICE: true, structuredClone } });
  KH.mock.instance = new KH.mock.MockApi({ foodsData: JSON.parse(FOODS), seed: false });
  KH.mock.local._useIndexedDB(createFakeIndexedDB().page(new KH.constructor.constructor(CLONE)()));
  await KH.mock.local.boot();
  const global = new KH.constructor.constructor('return globalThis')();
  global.webkit = { messageHandlers: { bridge: { postMessage: async (req) => bridge(plain(req)) } } };
  const api = KH.mock.instance;
  return { KH, api, req: (method, path, body) => api.request(method, path, body) };
}
const builtin = (api) => api._foods.find((f) => f.source === 'builtin' && f.name === 'Banana, raw');
const today = (() => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; })();
const day = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };

async function alone() {
  for (const [label, bridge, asked] of [
    ['no server', (r) => (r.kind === 'serverInfo' ? { ok: true, paired: false } : { error: 'not_paired' }), 0],
    ['an older server', (r) => (r.kind === 'serverInfo' ? { ok: true, paired: true, server: 'food.example.org' }
      : r.kind === 'serverApi' && r.path === '/push/v1/about' ? { ok: true, status: 200, json: JSON.stringify({ account: 'a', api_version: 1, services: { pantry: true } }) }
        : { ok: true, status: 404, json: '{"detail":"Not Found"}' }), 0]]) {
    const calls = [];
    const p = await page((r) => { if (/batches|preps|cooks/.test(r.path || '')) calls.push(r.path); return bridge(r); });
    const cook = await p.req('POST', '/api/cooks', { name: 'Soup' });
    await p.req('POST', `/api/cooks/${cook.id}/items`, { food_id: builtin(p.api).id, servings: 2 });
    const batch = await p.req('POST', `/api/cooks/${cook.id}/finish`, { total_g: 500 });
    same((await p.req('GET', '/api/batches')).batches.map((b) => b.id), [batch.id], `${label}: the phone keeps its own`);
    same(calls.length, asked, `${label}: the server is not asked`);
  }
  // Share a meal (design note 61): entries go by their client_id, after what this phone has was sent. An older server has no such thing.
  for (const has of [true, false]) {
    const sent = [];
    const p = await page((r) => {
      if (r.kind === 'serverInfo') return { ok: true, paired: true, server: 'food.example.org' };
      if (r.path === '/push/v1/about') return { ok: true, status: 200, json: JSON.stringify({ account: 'a', api_version: 1, services: has ? { shared_meals: true } : {} }) };
      if (!/meal-offers/.test(r.path || '')) return { ok: true, status: 404, json: '{"detail":"Not Found"}' };
      sent.push([r.method, r.path, r.body ? JSON.parse(r.body) : null]);
      return { ok: true, status: 200, json: '{"people":[{"user_id":2,"name":"Terry"}],"offers":[],"sent":[],"already":[]}' };
    });
    const entry = await p.req('POST', '/api/log', { date: today, meal: 'lunch', food_id: builtin(p.api).id, servings: 1 });
    same((await p.req('GET', '/api/household/meal-offers')).people.length, has ? 1 : 0, 'who to share with');
    const body = { date: today, meal: 'lunch', to: [2], entries: [entry.id] };
    if (!has) { await refused(p.req('POST', '/api/household/meal-offers', body), 404, 'an older server'); same(sent.length, 0, 'is not asked'); continue; }
    await p.req('POST', '/api/household/meal-offers', body);
    await p.req('POST', '/api/household/meal-offers/7/add', { portion: 0.5 });
    same(sent.slice(1), [['POST', '/push/v1/api/household/meal-offers', { date: today, meal: 'lunch', to: [2], client_ids: [entry.client_id] }],
      ['POST', '/push/v1/api/household/meal-offers/7/add', { portion: 0.5 }]], 'the entries by client_id, and the answer');
  }
  // A food's label for Open Food Facts (design note 62): the server's account sends it. An older server is never asked.
  for (const has of [true, false]) {
    const sent = [];
    const p = await page((r) => {
      if (r.kind === 'serverInfo') return { ok: true, paired: true, server: 'food.example.org' };
      if (r.path === '/push/v1/about') return { ok: true, status: 200, json: JSON.stringify({ account: 'a', api_version: 1, services: has ? { off_send: true } : {} }) };
      if (!/foods\/off/.test(r.path || '')) return { ok: true, status: 404, json: '{"detail":"Not Found"}' };
      sent.push([r.method, r.path, r.body ? JSON.parse(r.body) : null]);
      return { ok: true, status: 200, json: '{"on":true,"account":"food-log","lines":[]}' };
    });
    same((await p.req('GET', '/api/foods/off/send')).on, has, 'offered only when the server says so');
    const label = { gtin: '049000028911', name: 'Cola' };
    if (!has) { await refused(p.req('POST', '/api/foods/off/preview', label), 503, 'an older server'); same(sent.length, 0, 'is not asked'); continue; }
    await p.req('POST', '/api/foods/off/preview', label);
    same(sent.slice(1), [['POST', '/push/v1/api/foods/off/preview', label]], 'the label goes to the server');
  }
  let up = true;
  const about = { account: 'a', api_version: 1, services: { kitchen: true } };
  const p = await page((r) => {
    if (r.kind === 'serverInfo') return { ok: true, paired: true, server: 'food.example.org' };
    if (r.path === '/push/v1/about') return { ok: true, status: 200, json: JSON.stringify(about) };
    return up ? { ok: true, status: 200, json: '{"cooks":[],"shared":false}' } : { error: 'offline' };
  });
  same((await p.req('GET', '/api/cooks')).cooks, [], 'the server answers');
  up = false;
  const e = await refused(p.req('GET', '/api/cooks'), 503, 'no connection');
  same(/server cannot be reached/.test(e.message), true, 'and says so');
}

function relay() {
  const rl = createInterface({ input: process.stdin });
  const waiting = [];
  rl.on('line', (line) => { const next = waiting.shift(); if (next) next(JSON.parse(line)); });
  return (msg) => new Promise((resolve) => { waiting.push(resolve); process.stdout.write(`@@ ${JSON.stringify(msg)}\n`); });
}
async function real() {
  const ask = relay();
  const web = async (method, path, json) => { const r = await ask({ web: { method, path, json } }); assert.ok(r.status < 300, `${method} ${path}: ${JSON.stringify(r)}`); return r.json; };
  let paired = false;
  const { api, req, KH } = await page((r) => (paired ? ask({ bridge: r }) : r.kind === 'serverInfo' ? { ok: true, paired: false } : { error: 'not_paired' }));
  const banana = builtin(api);

  // Before pairing: a batch half eaten, a prep with one container thrown out, and a saved meal with a food of the person's own.
  const oats = await req('POST', '/api/foods', { name: 'Kitchen test oats', category: 'other', serving_desc: '40 g', serving_g: 40, nutrients: { calories_kcal: 150 } });
  const meal = await req('POST', '/api/meals', { name: 'Test porridge', items: [{ food_id: oats.id, servings: 2 }, { food_id: banana.id, servings: 1 }] });
  const early = await req('POST', '/api/batches', { name: 'Early soup', items: [{ food_id: banana.id, servings: 3 }], total_g: 600 });
  await req('PUT', `/api/batches/${early.id}`, { name: 'Early soup', total_g: 600, left_g: 250 });
  const jars = await req('POST', '/api/preps', { name: 'Test porridge', meal_id: meal.id, items: meal.items.map((it) => ({ food_id: it.food_id, servings: it.servings, later: false })), containers: 3, meal: 'breakfast', made: true });
  await req('PUT', `/api/preps/${jars.id}`, { name: jars.name, items: jars.items.map((it) => ({ food_id: it.food_id, servings: it.servings, later: it.later })), containers: 3, gone: 1, meal: 'breakfast', place: jars.place, made: true });

  paired = true;
  KH.mock.serverApi.forget();
  await KH.mock.serverSync.sendNow();
  let [preps, batches] = [(await req('GET', '/api/preps')).preps, (await req('GET', '/api/batches')).batches];
  same(batches.map((b) => [b.name, b.left_g, b.total_g, b.items.map((it) => it.food_id)]), [['Early soup', 250, 600, [banana.id]]], 'the batch moved to the server');
  same(preps.map((p) => [p.name, p.left, p.meal_id, p.items.map((it) => it.food_id)]), [['Test porridge', 2, meal.id, [oats.id, banana.id]]], 'the containers that were left moved');
  same([api._batchMine().length, api._prepMine().length], [0, 0], 'and are kept in one place');
  same((await web('GET', '/api/preps')).preps.map((p) => [p.name, p.left]), [['Test porridge', 2]], 'the household sees them on the web');

  // Eat one and plan one: logged on the server, and on this phone's Today at once.
  const ate = await req('POST', `/api/preps/${preps[0].id}/eat`, { date: today, meal: 'breakfast' });
  same(ate.prep.left, 1, 'one left');
  await req('POST', `/api/preps/${preps[0].id}/plan`, { dates: [day(1)], meal: 'breakfast' });
  const log = async (date) => (await req('GET', `/api/log?date=${date}`)).entries.map((e) => [e.food_name, e.servings, e.status]);
  same(await log(today), [['Kitchen test oats', 2, 'eaten'], ['Banana, raw', 1, 'eaten']], 'today');
  same((await log(day(1))).map((e) => e[2]), ['planned', 'planned'], 'tomorrow');
  const bowl = await req('POST', `/api/batches/${batches[0].id}/serve`, { grams: 100, date: today, meal: 'lunch', status: 'eaten' });
  same(bowl.batch.left_g, 150, 'the bowl came off the batch');
  same((await log(today)).length, 3, 'and is on Today');

  // Cook together: a pot from this phone's recipe, filled from the web too.
  const pot = await req('POST', '/api/cooks', { name: 'Test porridge', meal_id: meal.id });
  same([pot.meal_id, pot.items.map((it) => [it.food_id, it.added])], [meal.id, [[oats.id, false], [banana.id, false]]], 'the pot lists the recipe');
  await req('PUT', `/api/cooks/${pot.id}/items/1`, { servings: 2.5, adding: true });
  const syrup = await web('POST', '/api/foods', { name: 'Webs own syrup', category: 'other', serving_desc: '10 g', serving_g: 10, nutrients: { calories_kcal: 30 } });
  await web('PUT', `/api/cooks/${pot.id}/items/2`, { servings: 1, adding: true });
  await web('POST', `/api/cooks/${pot.id}/items`, { food_id: syrup.id, servings: 2 });
  const now = await req('GET', `/api/cooks/${pot.id}`);
  same(now.items.map((it) => [it.food_name, it.by === 'You', it.added]), [['Kitchen test oats', true, true], ['Banana, raw', false, true], ['Webs own syrup', false, true]], 'who added what');
  same(now.items[2].food_id < 0, true, 'a food only the server has');
  await refused(req('PUT', `/api/cooks/${pot.id}/items/2`, { servings: 3, adding: true }), 409, 'someone was first');
  const fresh = await req('POST', '/api/foods', { name: 'Made just now', category: 'other', serving_desc: '10 g', serving_g: 10, nutrients: { calories_kcal: 5 } });
  const more = await req('POST', `/api/cooks/${pot.id}/items`, { food_id: fresh.id, servings: 1 });
  same(more.items[3].food_id, fresh.id, 'a food made on the phone is sent first');
  await req('DELETE', `/api/cooks/${pot.id}/items/4`);
  const done = await req('POST', `/api/cooks/${pot.id}/finish`, { total_g: 400 });
  same(done.items.map((it) => it.food_name), ['Kitchen test oats', 'Banana, raw', 'Webs own syrup'], 'the pot is a batch');
  const mine = await req('POST', `/api/batches/${done.id}/serve`, { grams: 200, date: today, meal: 'dinner', status: 'eaten' });
  same(mine.entries.length, 3, 'a bowl of it');
  same((await log(today)).length, 6, 'with the food that only the server had');

  // What the household is cooking: the web's recipe, planned from the phone, and a share of it in this phone's log.
  const stew = await web('POST', '/api/meals', { name: 'Webs stew', servings_made: 4, items: [{ food_id: syrup.id, servings: 8 }] });
  same((await req('GET', '/api/household/menu')).menu.map((d) => [d.name, d.meal_id === stew.id]), [['Test porridge', false], ['Webs stew', true]], 'the household menu: my own dish and theirs');
  const row = await req('POST', '/api/household/plan', { date: today, meal: 'snack', meal_id: stew.id, servings: 4 });
  same((await req('GET', `/api/household/plan?start=${today}&end=${day(6)}`)).plan.map((r) => [r.name, r.servings]), [['Webs stew', 4]], 'the house plan');
  await req('POST', `/api/household/plan/${row.id}/eat`, { servings: 1.5 });
  same((await log(today)).slice(-1), [['Webs own syrup', 3, 'eaten']], 'my share is on Today');
  await req('DELETE', `/api/household/plan/${row.id}`);
  await req('DELETE', `/api/preps/${preps[0].id}`);
  same((await req('GET', '/api/preps')).preps, [], 'removed on the server');
}

if (RELAY) await real(); else await alone();
console.log(`server kitchen${RELAY ? ' (real server)' : ''}: ${checks} checks passed`);
process.exit(0);
