#!/usr/bin/env node
// Device mode: shopping lists on the paired server (js/mock/server_shopping.js), and rows sent once from two devices (design notes 53 and 58).
//
//   node tests/js/server_shopping.mjs           no server and an older server
//   node tests/js/server_shopping.mjs --relay   the real server: each bridge request is one line "@@ {json}" on stdout and its answer one
//                                               on stdin (tests/test_server_shopping_phone.py). Two devices of one person shared their
//                                               kitchen through iCloud before they were paired; the web app is someone else in the household.
// Exits 1 with the failed check on any mismatch.
import assert from 'node:assert/strict';
import { createInterface } from 'node:readline';
import { cloud, device, plain } from './icloud_lab.mjs';

let checks = 0;
const same = (got, want, label) => { checks += 1; assert.deepEqual(plain(got === undefined ? null : got), want, label); };
async function refused(promise, status, label) {
  checks += 1;
  try { await promise; } catch (e) { assert.equal(e.status, status, `${label}: ${e.message}`); return e; }
  throw new Error(`${label}: it went through`);
}
const LISTS = '/api/shopping-lists';
const sleep = (ms) => new Promise((r) => { setTimeout(r, ms); });
const make = (p) => ({ ...p, req: (method, path, body) => p.api.request(method, path, body) });
const banana = (p) => p.api._foods.find((f) => f.source === 'builtin' && f.name === 'Banana, raw');
const names = async (p) => (await p.req('GET', LISTS)).lists.map((l) => l.name);
const open = async (p, name) => { const l = (await p.req('GET', LISTS)).lists.find((x) => x.name === name); return { id: l.id, items: (await p.req('GET', `${LISTS}/${l.id}`)).items }; };
const rows = async (p, name) => (await open(p, name)).items.map((i) => [i.name, i.amount, i.ticked]);

// The bridge of a phone that is paired: `server` answers each serverApi request; `net.up` false is no signal.
function paired(p, net, server) {
  const bridge = p.global.webkit.messageHandlers.bridge;
  const icloud = bridge.postMessage;
  bridge.postMessage = async (req) => {
    if (!net.paired || !String(req.kind).startsWith('server')) return icloud(req);
    if (req.kind === 'serverInfo') return p.own({ ok: true, paired: true, server: 'food.example.org' });
    if (!net.up) return p.own({ error: 'offline' });
    const answer = await server(plain(req));
    if (net.deaf && net.deaf(req)) return p.own({ error: 'offline' }); // it got there, and the answer was lost
    return p.own(answer);
  };
}
const again = (p) => p.KH.mock.serverApi.forget();

async function alone() {
  const c = cloud();
  for (const services of [null, { pantry: true, kitchen: true }]) {
    const p = make(await device(c));
    const asked = [];
    paired(p, { paired: !!services, up: true }, (r) => { if (/shopping/.test(r.path)) asked.push(r.path); return r.path === '/push/v1/about' ? { ok: true, status: 200, json: JSON.stringify({ account: 'a', api_version: 3, services }) } : { ok: true, status: 200, json: '{"items":[],"batches":[],"preps":[],"cooks":[]}' }; });
    const l = (await p.req('GET', LISTS)).lists[0];
    await p.req('POST', `${LISTS}/${l.id}/items`, { name: 'Milk' });
    same([await rows(p, 'My list'), asked], [[['Milk', '', false]], []], services ? 'an older server is not asked' : 'no server: the phone keeps its own');
  }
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
  const c = cloud();
  const net = { paired: false, up: true, deaf: null };
  const a = make(await device(c, { on: true })); const b = make(await device(c, { on: true }));
  for (const p of [a, b]) paired(p, net, (r) => ask({ bridge: r }));

  // Before pairing, both devices have the same kitchen through iCloud.
  const mine = (await a.req('GET', LISTS)).lists[0];
  await a.req('POST', `${LISTS}/${mine.id}/items`, { name: 'Milk', amount: '1 l' });
  const bread = (await a.req('POST', `${LISTS}/${mine.id}/items`, { name: 'Bread' })).item;
  await a.req('PATCH', `${LISTS}/${mine.id}/items/${bread.id}`, { ticked: true });
  const camp = await a.req('POST', LISTS, { name: 'Camping' });
  await a.req('POST', `${LISTS}/${camp.id}/items`, { name: 'Matches' });
  await a.req('POST', '/api/pantry', { name: 'Bananas', food_id: banana(a).id, packs: 1, pack_g: 1000 });
  await a.req('POST', '/api/batches', { name: 'Soup', items: [{ food_id: banana(a).id, servings: 2 }], total_g: 800 });
  await a.req('POST', '/api/preps', { name: 'Jars', items: [{ food_id: banana(a).id, servings: 1 }], containers: 4, made: true });
  await a.req('POST', '/api/cooks', { name: 'Stew', items: [{ food_id: banana(a).id, servings: 1 }] });
  await a.sync(); await b.sync();
  same(await rows(b, 'My list'), [['Milk', '1 l', false], ['Bread', '', true]], 'iCloud brought it to the other device');

  // Both are paired. Each hands over what it has: the server has it once.
  net.paired = true;
  for (const p of [a, b]) { again(p); await p.KH.mock.serverSync.sendNow(); } // eslint-disable-line no-await-in-loop
  let lost = 2;
  net.deaf = (r) => r.method === 'POST' && /\/items$/.test(r.path) && lost-- > 0; // two answers are lost on the way
  for (let i = 0; i < 4; i += 1) { again(a); try { await a.req('GET', LISTS); } catch (e) { if (e.status !== 503) throw e; } } // eslint-disable-line no-await-in-loop
  net.deaf = null; again(a);
  for (const p of [a, b]) for (const path of ['/api/pantry', '/api/batches', '/api/preps', '/api/cooks', LISTS]) await p.req('GET', path); // eslint-disable-line no-await-in-loop
  for (const p of [a, b]) {
    same(await rows(p, 'My list'), [['Milk', '1 l', false], ['Bread', '', true]], 'the list, once, and Milk is still 1 l');
    same((await rows(p, 'Camping')), [['Matches', '', false]], 'the second list, once');
    same((await names(p)).filter((n) => n === 'Camping' || n === 'My list').length, 2, 'no list twice');
    same((await p.req('GET', '/api/pantry')).items.map((i) => [i.name, i.on_hand_g]), [['Bananas', 1000]], 'one item in the pantry');
    same([(await p.req('GET', '/api/batches')).batches.length, (await p.req('GET', '/api/preps')).preps.map((x) => x.left), (await p.req('GET', '/api/cooks')).cooks.length], [1, [4], 1], 'one batch, four jars, one pot');
    same([p.api._shop.items.length, p.api._pantryMine().length], [0, 0], 'and kept in one place');
  }
  const house = (await web('GET', LISTS)).lists;
  same(house.map((l) => [l.name, l.shared]), [['Home', true], ['My list', false]].filter(([n]) => house.some((l) => l.name === n)), 'the household does not see the phone\'s own lists');
  same(house.some((l) => ['Camping'].includes(l.name)), false, 'nor Camping');

  // One list for the web app and both devices.
  const home = house.find((l) => l.shared);
  await web('POST', `${LISTS}/${home.id}/items`, { name: 'Apples' });
  same(await rows(a, home.name), [['Apples', '', false]], 'what the household adds is on the phone');
  const there = await open(a, home.name);
  await a.req('PATCH', `${LISTS}/${home.id}/items/${there.items[0].id}`, { ticked: true });
  same([await rows(b, home.name), (await web('GET', `${LISTS}/${home.id}`)).items.map((i) => i.ticked)], [[['Apples', '', true]], [true]], 'ticked on one, ticked on all');

  // In a shop with no signal: the lists are there, and what is done goes when the signal is back.
  await sleep(3500); // the lists not opened yet are read a little later
  net.up = false; again(a);
  const mineA = (await a.req('GET', LISTS)).lists.find((l) => l.name === 'My list');
  same(await rows(a, 'My list'), [['Milk', '1 l', false], ['Bread', '', true]], 'the list with no signal');
  same(await rows(a, 'Camping'), [['Matches', '', false]], 'also one not opened since');
  const milk = (await open(a, 'My list')).items[0];
  await a.req('PATCH', `${LISTS}/${mineA.id}/items/${milk.id}`, { ticked: true });
  const eggs = (await a.req('POST', `${LISTS}/${mineA.id}/items`, { name: 'Eggs', amount: '6', food_id: banana(a).id })).item;
  same(eggs.id < 0, true, 'a number of its own');
  same((await a.req('POST', `${LISTS}/${mineA.id}/items`, { name: 'eggs', amount: '4' })).merged, true, 'the same thing again is one row');
  const jam = (await a.req('POST', `${LISTS}/${mineA.id}/items`, { name: 'Jam' })).item;
  await a.req('PATCH', `${LISTS}/${mineA.id}/items/${jam.id}`, { note: 'plum' });
  const tea = (await a.req('POST', `${LISTS}/${mineA.id}/items`, { name: 'Tea' })).item;
  await a.req('DELETE', `${LISTS}/${mineA.id}/items/${tea.id}`);
  same(await rows(a, 'My list'), [['Eggs', '6 + 4', false], ['Jam', '', false], ['Milk', '1 l', true], ['Bread', '', true]], 'all of it shows at once');
  await a.req('POST', `${LISTS}/${mineA.id}/clear-ticked`, { to_pantry: false });
  await refused(a.req('POST', LISTS, { name: 'New' }), 503, 'a new list needs the server');
  await refused(a.req('POST', `${LISTS}/${mineA.id}/clear-ticked`, { to_pantry: true }), 503, 'and so does the pantry');
  // the app is closed and opened, still with no signal
  await a.KH.mock.local.flush();
  const a2 = make(await device(c, { db: a.db })); paired(a2, net, (r) => ask({ bridge: r }));
  same((await rows(a2, 'My list')).map((r) => r[0]), ['Eggs', 'Jam'], 'kept over a restart');
  for (const path of ['/api/pantry', '/api/preps', '/api/batches']) await refused(a2.req('GET', path), 503, `${path} says the server is away, not that it is empty`); // eslint-disable-line no-await-in-loop
  same((await a2.req('GET', '/api/recipes')).recipes.length >= 0, true, 'recipes open without the server');
  // meanwhile, on the other device
  net.up = true; again(b);
  const bl = await open(b, 'My list');
  await b.req('POST', `${LISTS}/${bl.id}/items`, { name: 'Salt' });
  await b.req('DELETE', `${LISTS}/${(await open(b, 'Camping')).id}`);
  lost = 1; again(a2);
  net.deaf = (r) => r.method === 'POST' && /\/items$/.test(r.path) && lost-- > 0;
  try { await a2.req('GET', LISTS); } catch (e) { if (e.status !== 503) throw e; }
  net.deaf = null; again(a2); again(b);
  for (const p of [a2, b]) same(await rows(p, 'My list'), [['Eggs', '6 + 4', false], ['Jam', '', false], ['Salt', '', false]], 'back online: everything once, on both');
  same((await open(b, 'My list')).items.find((i) => i.name === 'Jam').note, 'plum', 'with its note');
  same((await names(a2)).includes('Camping'), false, 'the list deleted on the other device is gone here');
  same(a2.api._shopThere.queue.length, 0, 'nothing waits');
  // a row made without a signal is still the one on the screen: its number is the server's from now on
  const kept = await a2.req('PATCH', `${LISTS}/${bl.id}/items/${jam.id}`, { ticked: true });
  same([kept.name, kept.ticked, kept.id > 0], ['Jam', true, true], 'the open screen goes on');

  // A recipe on the phone knows the server's pantry.
  const cake = await a2.req('POST', '/api/meals', { name: 'Banana bowl', servings_made: 1, steps: ['Slice.'], items: [{ food_id: banana(a2).id, servings: 1 }] });
  const got = await a2.req('GET', `/api/recipes/${cake.id}`);
  same(got.ingredients.map((i) => [i.name, i.status]), [['Banana, raw', 'have']], 'in the pantry');
  same(await a2.req('POST', `/api/recipes/${cake.id}/to-list`, { list_id: bl.id, servings: 1 }), { added: 0, merged: 0, skipped: 1 }, 'so it is not put on the list');
  same((await a2.req('POST', `/api/recipes/${cake.id}/to-list`, { list_id: bl.id, servings: 20 })).added, 1, 'twenty need more');
  const cooked = await a2.req('POST', `/api/recipes/${cake.id}/cooked`, { servings: 2, use_pantry: true });
  same([cooked.used.length, (await web('GET', '/api/pantry')).items[0].on_hand_g < 1000], [1, true], 'cooked: it came out of the household\'s pantry');

  // No longer paired: the server's lists go from the phone, and the phone's own from before come back from iCloud.
  net.paired = false; again(a2);
  same((await names(a2)).includes(home.name), false, 'the household\'s list is not left on the phone');
  same(a2.api._shopThere, null, 'nor kept');
  same([(await a2.req('GET', '/api/pantry')).items.length, a2.api._kitchenAt ?? null], [0, null], 'the pantry is the phone\'s own again');
  a2.I.soon(1e8); await a2.sync();
  same((await names(a2)).includes('My list'), true, 'and iCloud goes on where it was');
  same(c.live('pantry').length, 1, 'nothing was deleted there');
}

if (process.argv.includes('--relay')) { await real(); console.log(`server shopping (real server): ${checks} checks passed`); } else { await alone(); console.log(`server shopping: ${checks} checks passed`); }
process.exit(0);
