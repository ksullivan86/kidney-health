#!/usr/bin/env node
// Device mode, design note 58: the pantry, shopping lists, meal prep and prices on a person's own devices through iCloud
// (js/mock/icloud_kitchen.js). Two or more devices edit and delete, offline and back, and must end the same, with nothing doubled.
//   node tests/js/icloud_kitchen.mjs [seed]
// Exits 1 with the failed check on any mismatch.
import assert from 'node:assert/strict';
import { D, cloud, device, plain } from './icloud_lab.mjs';

let checks = 0;
const KHDAY = (n) => { const d = new Date(`${D}T12:00:00`); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); };
const eq = (a, b, label) => { checks += 1; assert.deepEqual(plain(a === undefined ? null : a), plain(b === undefined ? null : b), label); };
const yes = (a, label) => { checks += 1; assert.ok(a, label); };
const get = (p, path) => p.api.request('GET', path);
const post = (p, path, body = {}) => p.api.request('POST', path, body);
const put = (p, path, body) => p.api.request('PUT', path, body);
const patch = (p, path, body) => p.api.request('PATCH', path, body);
const del = (p, path) => p.api.request('DELETE', path);
const food = (p, re) => p.api._foods.find((f) => f.source === 'builtin' && re.test(f.name));
const banana = (p) => food(p, /^Banana/);
const pantry = async (p) => (await get(p, '/api/pantry')).items;
const item = async (p, name) => (await pantry(p)).find((x) => x.name === name) || null;
const add = (p, o) => post(p, '/api/pantry', { name: 'Rice', place: 'cupboard', unit: 'g', packs: 1, pack_g: 1000, ...o });
const BODY = ['name', 'food_id', 'place', 'unit', 'packs', 'pack_g', 'open_g', 'tare_g', 'best_before', 'barcode'];
const edit = async (p, name, o) => { const it = await item(p, name); return put(p, `/api/pantry/${it.id}`, { ...Object.fromEntries(BODY.map((k) => [k, it[k]])), ...o }); };
const lists = async (p) => (await get(p, '/api/shopping-lists')).lists;
const items = async (p, name) => { const l = (await lists(p)).find((x) => x.name === name); return l ? (await get(p, `/api/shopping-lists/${l.id}`)).items : null; };
const addTo = async (p, name, body) => post(p, `/api/shopping-lists/${(await lists(p)).find((x) => x.name === name).id}/items`, body);
const change = async (p, name, what, body) => patch(p, `/api/shopping-lists/${(await lists(p)).find((x) => x.name === name).id}/items/${(await items(p, name)).find((x) => x.name === what).id}`, body);
const off = async (p, name, what) => del(p, `/api/shopping-lists/${(await lists(p)).find((x) => x.name === name).id}/items/${(await items(p, name)).find((x) => x.name === what).id}`);
const settle = async (...ps) => { for (let i = 0; i < 3; i += 1) for (const p of ps) await p.sync(); }; // eslint-disable-line no-await-in-loop
// What a person sees, without this device's own numbers.
async function seen(p) {
  const foodName = (id) => (id == null ? null : p.api._foodById.get(id).name);
  const by = (a) => a.map((x) => JSON.stringify(x)).sort();
  const shop = [];
  for (const l of await lists(p)) {
    const got = await get(p, `/api/shopping-lists/${l.id}`); // eslint-disable-line no-await-in-loop
    shop.push([l.name, by(got.items.map((i) => [i.name, i.amount, i.note, i.aisle, i.ticked, foodName(i.food_id)]))]);
  }
  return {
    pantry: by((await pantry(p)).map((i) => [i.name, foodName(i.food_id), i.place, i.unit, i.packs, i.pack_g, i.open_g, i.tare_g, i.best_before, i.barcode, i.on_hand_g, i.photo ? 1 : 0])),
    shop: by(shop),
    batches: by((await get(p, '/api/batches')).batches.map((b) => [b.name, b.total_g, b.left_g, b.items.map((i) => [i.food_name, i.servings]), b.totals])),
    preps: by((await get(p, '/api/preps')).preps.map((b) => [b.name, b.containers, b.gone, b.eaten, b.planned, b.left, b.meal, b.place, b.prep_on, b.best_before, !!b.made_at, by(b.days), b.totals])),
    cooks: by((await get(p, '/api/cooks')).cooks.map((c) => [c.name, by(c.items.map((i) => [i.food_name, i.servings, i.added]))])),
    prices: by((await get(p, '/api/prices')).prices.map((x) => [x.name, x.price_cents, x.store, x.bought_on, foodName(x.food_id)])),
    log: by(p.api._entries.map((e) => [e.client_id, e.food_name, Math.round(e.grams ?? e.servings * 100), e.status, e.date, e.meal])),
  };
}
async function alike(a, b, label) { eq(await seen(b), await seen(a), label); eq([a.I.status().waiting, b.I.status().waiting], [0, 0], `${label}: nothing left to send`); }
async function pair(c = cloud()) { const a = await device(c, { on: true }); const b = await device(c, { on: true }); return { c, a, b }; }

// 1. Everything reaches the other device, the same to what a person sees; then nothing more is sent.
{
  const { c, a, b } = await pair();
  const cake = await post(a, '/api/foods', { name: 'Rice cake', serving_desc: '1 piece', serving_g: 9, nutrients: { potassium_mg: 26 } });
  await add(a, { food_id: cake.id, open_g: 250, best_before: '2031-02-03', barcode: '4012345678901', tare_g: 12 });
  await add(a, { name: 'Eggs', unit: 'pcs', packs: 6, pack_g: null, place: 'fridge' });
  await lists(a);
  await addTo(a, 'My list', { name: 'Milk', amount: '2 l', note: 'the blue one' });
  await post(a, '/api/shopping-lists', { name: 'Hardware' });
  const meal = await post(a, '/api/meals', { name: 'Stew', items: [{ food_id: cake.id, servings: 2 }, { food_id: banana(a).id, servings: 1 }] });
  await post(a, '/api/batches', { name: 'Stew', items: [{ food_id: cake.id, servings: 10 }], total_g: 2000, meal_id: meal.id });
  const prep = await post(a, '/api/preps', { name: 'Boxes', items: [{ food_id: banana(a).id, servings: 1, later: true }, { food_id: cake.id, servings: 2 }], containers: 5, meal: 'lunch', place: 'fridge', made: true, meal_id: meal.id });
  await post(a, `/api/preps/${prep.id}/plan`, { dates: [D], meal: 'lunch' });
  const pot = await post(a, '/api/cooks', { name: 'Soup', meal_id: meal.id });
  await put(a, `/api/cooks/${pot.id}/items/${pot.items[0].id}`, { servings: 3, adding: true });
  await post(a, '/api/prices', { store: 'Market', items: [{ name: 'Rice', price: 3.5, amount: 1000, unit: 'g', food_id: cake.id }] });
  await a.sync(); await b.sync();
  await alike(a, b, 'all of it');
  eq((await get(b, '/api/preps')).preps[0].meal_id, b.api._templates.find((t) => t.name === 'Stew').id, 'a prep knows its recipe');
  eq(b.api._foods.filter((f) => f.name === 'Rice cake').length, 1, 'one Rice cake');
  eq((await lists(b)).map((l) => l.name), ['My list', 'Hardware'], 'the lists, in order');
  const n = c.sent.length;
  await settle(a, b);
  eq(c.sent.length, n, 'a quiet sync sends nothing');
  const saved = b.KH.mock.local.status().savedAt;
  await b.sync();
  eq(b.KH.mock.local.status().savedAt, saved, 'and writes nothing');

  // 2. Edits and deletes, from either side.
  await edit(b, 'Rice', { name: 'Brown rice', packs: 3 });
  await del(b, `/api/pantry/${(await item(b, 'Eggs')).id}`);
  await change(b, 'My list', 'Milk', { ticked: true });
  await del(b, `/api/shopping-lists/${(await lists(b)).find((l) => l.name === 'Hardware').id}`);
  await del(b, `/api/batches/${(await get(b, '/api/batches')).batches[0].id}`);
  await del(b, `/api/cooks/${(await get(b, '/api/cooks')).cooks[0].id}`);
  await del(b, `/api/preps/${(await get(b, '/api/preps')).preps[0].id}`);
  await b.sync(); await a.sync();
  await alike(a, b, 'edits and deletes');
  eq([(await item(a, 'Brown rice')).packs, await item(a, 'Eggs'), (await lists(a)).length, (await get(a, '/api/preps')).preps.length], [3, null, 1, 0], 'as the other device left it');
  yes([...c.zone.values()].filter((r) => /^(list|batch|cook|prep)-/.test(r.name) && r.data == null).length >= 4, 'deleted rows keep no data in iCloud');
}

// 3. Stock is counted: what both devices used is used, whether logged, thrown away or cooked, and an answer never heard counts once.
{
  const { c, a, b } = await pair();
  await add(a, { food_id: banana(a).id });
  await settle(a, b);
  const eat = async (p, g) => { const e = await post(p, '/api/log', { date: D, meal: 'lunch', food_id: banana(p).id, grams: g }); await post(p, '/api/pantry/use', { entry: e.client_id, items: [{ food_id: banana(p).id, grams: g }] }); return e; };
  const e1 = await eat(a, 100);
  const e2 = await eat(b, 200);
  await settle(a, b);
  eq([(await item(a, 'Rice')).on_hand_g, (await item(b, 'Rice')).on_hand_g], [700, 700], '100 g here and 200 g there is 300 g');
  await post(a, '/api/pantry/use', { items: [{ food_id: banana(a).id, grams: 50 }] });
  await post(b, '/api/pantry/use', { items: [{ food_id: banana(b).id, grams: 50 }] });
  await settle(b, a);
  eq([(await item(a, 'Rice')).on_hand_g, (await item(b, 'Rice')).on_hand_g], [600, 600], 'the same amount on both is two bowls, not one');
  // one entry deleted on both devices: its food goes back once
  await del(a, `/api/log/${e1.id}`);
  await del(b, `/api/log/${b.api._entries.find((x) => x.client_id === e1.client_id).id}`);
  await settle(a, b);
  eq([(await item(a, 'Rice')).on_hand_g, (await item(b, 'Rice')).on_hand_g], [700, 700], 'put back once');
  // changed on one, deleted on the other device it was not logged on
  await del(a, `/api/log/${a.api._entries.find((x) => x.client_id === e2.client_id).id}`);
  await settle(a, b);
  eq([(await item(a, 'Rice')).on_hand_g, (await item(b, 'Rice')).on_hand_g], [900, 900], 'an entry of the other device gives its food back too');
  // the answer to a save is lost
  await eat(a, 100);
  const real = c.handle;
  c.handle = (req, d) => { const r = real(req, d); return d === a && req.kind === 'icloudSave' ? { error: 'offline' } : r; };
  await a.sync();
  c.handle = real;
  await eat(b, 100); await b.sync();
  await eat(a, 100);
  await settle(a, b);
  eq([(await item(a, 'Rice')).on_hand_g, (await item(b, 'Rice')).on_hand_g], [600, 600], 'an answer never heard counts once');
  // somebody counts: the count wins over use before it, and use on the other device still comes off
  await edit(b, 'Rice', { packs: 2, open_g: null });
  await eat(a, 100);
  await settle(a, b);
  eq([(await item(a, 'Rice')).on_hand_g, (await item(b, 'Rice')).on_hand_g], [1900, 1900], 'a new count, less what was eaten');
  await alike(a, b, 'the counted pantry');
}

// 4. A delete against a change. Smaller amounts and ticks give way; a new name or more of it brings the row back.
{
  const { a, b } = await pair();
  await add(a, { food_id: banana(a).id }); await add(a, { name: 'Oats' }); await add(a, { name: 'Flour' });
  await lists(a); await addTo(a, 'My list', { name: 'Milk' }); await addTo(a, 'My list', { name: 'Bread' });
  await post(a, '/api/shopping-lists', { name: 'Party' }); await addTo(a, 'Party', { name: 'Cups' });
  await settle(a, b);
  await del(a, `/api/pantry/${(await item(a, 'Rice')).id}`);
  await post(b, '/api/pantry/use', { items: [{ food_id: banana(b).id, grams: 50 }] });
  await del(a, `/api/pantry/${(await item(a, 'Oats')).id}`);
  await edit(b, 'Oats', { packs: 4 });
  await edit(a, 'Flour', { best_before: '2030-01-01' });
  await del(b, `/api/pantry/${(await item(b, 'Flour')).id}`);
  await off(a, 'My list', 'Milk'); await change(b, 'My list', 'Milk', { ticked: true });
  await off(a, 'My list', 'Bread'); await change(b, 'My list', 'Bread', { amount: '2' });
  await del(a, `/api/shopping-lists/${(await lists(a)).find((l) => l.name === 'Party').id}`);
  await addTo(b, 'Party', { name: 'Cake' });
  await settle(a, b);
  await alike(a, b, 'deletes against changes');
  eq((await pantry(a)).map((x) => [x.name, x.packs]), [['Flour', 1], ['Oats', 4]], 'used up is gone; bought again and dated stay');
  eq((await items(a, 'My list')).map((x) => x.name), ['Bread'], 'ticked and removed is gone; the new amount stays');
  eq((await items(a, 'Party')).map((x) => x.name), ['Cake'], 'an item added to a list deleted elsewhere keeps the list');
}

// 5. Fields changed on both devices: each keeps its own, and for one field the later wins. Then a new device, and one long offline.
{
  const { c, a, b } = await pair();
  await add(a, { name: 'Beans' });
  await lists(a); await addTo(a, 'My list', { name: 'Milk' });
  await settle(a, b);
  await edit(a, 'Beans', { place: 'fridge' });
  await edit(b, 'Beans', { best_before: '2030-05-05' });
  await change(a, 'My list', 'Milk', { note: 'oat' });
  await change(b, 'My list', 'Milk', { ticked: true });
  await settle(a, b);
  await alike(a, b, 'two fields');
  const it = await item(a, 'Beans');
  eq([it.place, it.best_before], ['fridge', '2030-05-05'], 'both changes to the pantry item');
  eq((await items(a, 'My list')).map((x) => [x.note, x.ticked]), [['oat', true]], 'both changes to the shopping item');
  await change(a, 'My list', 'Milk', { amount: '1 l' });
  await new Promise((r) => setTimeout(r, 1100));
  await change(b, 'My list', 'Milk', { amount: '3 l' });
  await settle(b, a);
  eq([(await items(a, 'My list'))[0].amount, (await items(b, 'My list'))[0].amount], ['3 l', '3 l'], 'the later one, whichever synced first');
  const d = await device(c, { on: true });
  await alike(a, d, 'a new device');
  // a restart, and the zone read again from the start
  const a2 = await device(c, { db: a.db });
  a2.api._icloudSync.cursor = 'x:9';
  await del(b, `/api/pantry/${(await item(b, 'Beans')).id}`); await b.sync();
  await a2.sync();
  await alike(b, a2, 'after a restart and a lost cursor');
}

// 6. Two devices with things of their own turn it on: the same thing on both is one thing.
{
  const c = cloud();
  const a = await device(c); const b = await device(c);
  for (const p of [a, b]) { await lists(p); await addTo(p, 'My list', { name: 'Milk', amount: '1 l' }); await add(p, { food_id: banana(p).id }); await add(p, { name: p === a ? 'Salt' : 'Pepper' }); }
  await a.I.turnOn(); await b.I.turnOn();
  await settle(a, b);
  await alike(a, b, 'two pantries become one');
  eq([(await pantry(a)).map((x) => x.name), (await items(a, 'My list')).length, (await lists(a)).length], [['Pepper', 'Rice', 'Salt'], 1, 1], 'nothing twice');
  const d = await device(c);
  await lists(d); // it made its own empty list before it joined
  await post(a, '/api/shopping-lists', { name: 'Camping' }); await patch(a, `/api/shopping-lists/${(await lists(a)).find((l) => l.name === 'My list').id}`, { name: 'Weekly' });
  await a.sync(); await d.I.turnOn(); await settle(d, a);
  eq((await lists(d)).map((l) => l.name).sort(), ['Camping', 'Weekly'], 'no empty extra list');
  await alike(a, d, 'the third device');
}

// 7. Meal prep: containers, bowls and pots on two devices.
{
  const { a, b } = await pair();
  const eggs = { food_id: banana(a).id, servings: 1 };
  await post(a, '/api/preps', { name: 'Boxes', items: [eggs], containers: 6, meal: 'lunch', place: 'fridge', made: true });
  await post(a, '/api/batches', { name: 'Chili', items: [eggs], total_g: 2000 });
  await post(a, '/api/cooks', { name: 'Soup', items: [eggs, { food_id: food(a, /^Rice/).id, servings: 2 }] });
  await settle(a, b);
  const prep = async (p) => (await get(p, '/api/preps')).preps[0];
  const batch = async (p, n = 'Chili') => (await get(p, '/api/batches')).batches.find((x) => x.name === n);
  const pot = async (p) => (await get(p, '/api/cooks')).cooks[0];
  for (const p of [a, b]) {
    await post(p, `/api/preps/${(await prep(p)).id}/eat`, { date: D, meal: p === a ? 'lunch' : 'dinner' });
    await post(p, `/api/batches/${(await batch(p)).id}/serve`, { grams: 300, date: D, meal: 'lunch' });
    const it = (await pot(p)).items[p === a ? 0 : 1];
    await put(p, `/api/cooks/${(await pot(p)).id}/items/${it.id}`, { servings: it.servings, adding: true });
  }
  const body = (x, o) => ({ ...Object.fromEntries(['name', 'containers', 'gone', 'meal', 'place', 'prep_on', 'best_before'].map((k) => [k, x[k]])), items: x.items.map((i) => ({ food_id: i.food_id, servings: i.servings, later: i.later })), made: true, ...o });
  for (const p of [a, b]) { const x = await prep(p); await put(p, `/api/preps/${x.id}`, body(x, { gone: x.gone + 1 })); }
  await settle(a, b);
  await alike(a, b, 'cooked and eaten on both');
  eq([(await prep(a)).eaten, (await prep(a)).gone, (await prep(a)).left], [2, 2, 2], 'two eaten and two given away of six');
  eq((await batch(a)).left_g, 1400, 'two bowls of 300 g');
  eq((await pot(a)).items.map((i) => i.added), [true, true], 'both put their part in');
  // finished on both devices: one batch; and one finished here while something was added there
  for (const p of [a, b]) await post(p, `/api/cooks/${(await pot(p)).id}/finish`, { total_g: 1500 });
  await settle(a, b);
  await alike(a, b, 'finished on both');
  eq((await get(a, '/api/batches')).batches.length, 2, 'one new batch');
  await post(a, '/api/cooks', { name: 'Curry', items: [eggs] });
  await settle(a, b);
  const line = (await pot(a)).items[0];
  await put(a, `/api/cooks/${(await pot(a)).id}/items/${line.id}`, { servings: 1, adding: true });
  await post(a, `/api/cooks/${(await pot(a)).id}/finish`, { total_g: 900 });
  await post(b, `/api/cooks/${(await pot(b)).id}/items`, { food_id: banana(b).id, servings: 4 });
  await settle(a, b);
  await alike(a, b, 'a pot finished elsewhere');
  yes(b.I.status().notices.some((n) => /Curry/.test(n)), 'and the device whose addition was dropped says so');
  // a container planned here and taken out of the log there
  await del(b, `/api/log/${b.api._entries.find((e) => e.meal === 'dinner').id}`);
  await settle(b, a);
  eq([(await prep(a)).eaten, (await prep(a)).left], [1, 3], 'the container is back');
}

// 8. Clearing the ticked items into the pantry on both devices makes one pantry item each.
{
  const { a, b } = await pair();
  await lists(a); await addTo(a, 'My list', { name: 'Jam' }); await addTo(a, 'My list', { name: 'Tea' }); await change(a, 'My list', 'Jam', { ticked: true });
  await settle(a, b);
  for (const p of [a, b]) await post(p, `/api/shopping-lists/${(await lists(p))[0].id}/clear-ticked`, { to_pantry: true });
  await settle(a, b);
  await alike(a, b, 'cleared on both');
  eq([(await pantry(a)).map((x) => [x.name, x.packs]), (await items(a, 'My list')).map((x) => x.name)], [[['Jam', 1]], ['Tea']], 'one jar of jam');
  eq((await get(b, `/api/shopping-lists/${(await lists(b))[0].id}/again`)).items.map((x) => x.name), ['Jam'], 'and Buy again knows it');
}

// 9. Nothing about a low treatment leaves this device, and the food it took is off the shelf everywhere.
{
  const { c, a, b } = await pair();
  await add(a, { food_id: banana(a).id });
  await settle(a, b);
  const e = await post(a, '/api/log', { date: D, meal: 'snack', food_id: banana(a).id, grams: 100, purpose: 'hypo' });
  await post(a, '/api/pantry/use', { entry: e.client_id, items: [{ food_id: banana(a).id, grams: 100 }] });
  await settle(a, b);
  yes(!JSON.stringify([...c.zone.values()]).includes(e.client_id), 'no word of the entry');
  yes(!/hypo|purpose/.test(JSON.stringify(c.sent)), 'nor of a low');
  eq((await item(b, 'Rice')).on_hand_g, 900, 'the amount left is right on the other device');
  // an ordinary entry that becomes one, and its food put back
  const f = await post(a, '/api/log', { date: D, meal: 'snack', food_id: banana(a).id, grams: 100 });
  await post(a, '/api/pantry/use', { entry: f.client_id, items: [{ food_id: banana(a).id, grams: 100 }] });
  await settle(a, b);
  await put(a, `/api/log/${f.id}`, { purpose: 'hypo' });
  await settle(a, b);
  yes(!JSON.stringify([...c.zone.values()].filter((r) => r.data)).includes(f.client_id), 'taken out once it is one');
  eq([(await item(a, 'Rice')).on_hand_g, (await item(b, 'Rice')).on_hand_g], [800, 800], 'still off the shelf');
  await del(a, `/api/log/${e.id}`);
  await settle(a, b);
  eq([(await item(a, 'Rice')).on_hand_g, (await item(b, 'Rice')).on_hand_g], [900, 900], 'deleted: back on both');
}

// 10. An app from before this passed these rows by; once updated it reads iCloud from the start.
{
  const { c, a } = await pair();
  await add(a, {}); await a.sync();
  const old = await device(c);
  Object.assign(old.api, { _icloudSync: { ...plain(a.api._icloudSync), level: undefined, sending: undefined, rows: { food: {}, meal: {}, entry: {}, symptom: {} } } });
  await old.sync();
  await alike(a, old, 'after the update');
}

// 11. Broken rows are passed over; a paired server rests the sync; rows handed to a server are not deleted from iCloud.
{
  const { c, a, b } = await pair();
  await add(a, {}); await a.sync();
  const id = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
  for (const [kind, row] of [['pantry', { name: 'X', place: 'moon' }], ['item', { name: 'X' }], ['list', {}], ['batch', { name: 'X', items: 'no' }], ['prep', { name: 'X' }], ['cook', { name: 'X' }], ['price', { name: 'X' }]]) {
    c.zone.set(`${kind}-${id}`, { name: `${kind}-${id}`, version: '0123456789abcdef', data: JSON.stringify({ v: 1, row, foods: [] }), seq: ++c.seq });
  }
  await b.sync();
  eq([(await pantry(b)).map((x) => x.name), b.I.status().outcome], [['Rice'], 'done'], 'broken rows do no harm');
  b.paired = true; await b.sync();
  eq(b.I.status().outcome, 'server', 'resting');
  b.api._pantry.items.length = 0; b.KH.mock.icloudKitchen.handedOver(b.api);
  b.paired = false; await b.sync();
  eq([(await pantry(b)).length, (await pantry(a)).length, c.live('pantry').length], [1, 1, 2], 'back on this device, never deleted for the others');
}

// 12. Hundreds of rows go in several saves.
{
  const { c, a, b } = await pair();
  for (let i = 0; i < 230; i += 1) await add(a, { name: `Tin ${i}` });
  await a.sync(); await b.sync();
  eq([(await pantry(b)).length, c.live('pantry').length], [230, 230], 'all of them');
  await alike(a, b, 'a big pantry');
}

// 13. Three devices do anything in any order, often offline and sometimes without hearing the answer. They end the same.
function dice(seed) { let s = seed; return (n) => { s = (Math.imul(s, 1103515245) + 12345) >>> 0; return (s >>> 8) % n; }; }
// ---- 14. a container thrown out while the rest are planned: it stays out, though more are planned than left ----
{
  const c = cloud(); const a = await device(c, { on: true }); const b = await device(c, { on: true });
  const f = banana(a).id; const prep = async (p) => (await get(p, '/api/preps')).preps[0];
  await post(a, '/api/preps', { name: 'Jars', items: [{ food_id: f, servings: 1 }], containers: 4, meal: 'lunch', place: 'fridge', made: true });
  await post(a, `/api/preps/${(await prep(a)).id}/plan`, { dates: [KHDAY(1), KHDAY(2)], meal: 'lunch' });
  await settle(a, b);
  await post(a, `/api/preps/${(await prep(a)).id}/eat`, { date: D, meal: 'snack' });
  await post(b, `/api/preps/${(await prep(b)).id}/eat`, { date: D, meal: 'dinner' });
  const x = await prep(b);
  await put(b, `/api/preps/${x.id}`, { name: x.name, items: [{ food_id: f, servings: 1, later: false }], containers: 4, gone: 1, meal: 'lunch', place: 'fridge', made: true });
  await settle(a, b);
  await alike(a, b, 'thrown out with the rest planned');
  eq([(await prep(a)).eaten, (await prep(a)).gone, (await prep(a)).left, (await prep(a)).planned], [2, 1, 1, 2], 'a container thrown out stays out');
}

async function muddle(seed) {
  const r = dice(seed);
  const c = cloud();
  const ps = [await device(c, { on: true }), await device(c, { on: true }), await device(c, { on: true })];
  const real = c.handle;
  let deaf = false;
  c.handle = (req, d) => { const x = real(req, d); return deaf && req.kind === 'icloudSave' ? { error: 'offline' } : x; };
  const any = (a) => a[r(a.length)];
  const names = ['Rice', 'Milk', 'Oats', 'Eggs', 'Tea'];
  let step = '';
  for (let n = 0; n < 90; n += 1) {
    const p = any(ps);
    const stock = await pantry(p); const ls = await lists(p); const l = any(ls); const its = (await get(p, `/api/shopping-lists/${l.id}`)).items;
    const bs = (await get(p, '/api/batches')).batches; const pr = (await get(p, '/api/preps')).preps; const co = (await get(p, '/api/cooks')).cooks;
    const f = banana(p).id;
    const acts = [
      () => add(p, { name: any(names), food_id: r(2) ? f : null, packs: r(3), open_g: r(2) ? 100 * r(9) || null : null }),
      () => stock.length && edit(p, any(stock).name, any([{ packs: r(5) }, { place: any(['fridge', 'freezer']) }, { best_before: '2030-01-0' + (1 + r(9)) }, { open_g: 50 }])),
      () => stock.length && del(p, `/api/pantry/${any(stock).id}`),
      async () => { const e = await post(p, '/api/log', { date: D, meal: 'lunch', food_id: f, grams: 10 + r(90) }); await post(p, '/api/pantry/use', { entry: e.client_id, items: [{ food_id: f, grams: e.grams }] }); },
      () => p.api._entries.length && del(p, `/api/log/${any(p.api._entries).id}`),
      () => post(p, '/api/pantry/use', { items: [{ food_id: f, grams: 5 + r(40) }] }),
      () => addTo(p, l.name, { name: any(names), amount: String(r(4)) }),
      () => its.length && change(p, l.name, any(its).name, any([{ ticked: true }, { ticked: false }, { note: `n${r(9)}` }, { name: any(names) }])),
      () => its.length && del(p, `/api/shopping-lists/${l.id}/items/${any(its).id}`),
      () => (ls.length < 4 ? post(p, '/api/shopping-lists', { name: any(['A', 'B', 'C']) }) : del(p, `/api/shopping-lists/${l.id}`)),
      () => post(p, `/api/shopping-lists/${l.id}/clear-ticked`, { to_pantry: !!r(2) }),
      () => post(p, '/api/batches', { name: any(names), items: [{ food_id: f, servings: 2 }], total_g: 1000 }),
      () => bs.length && post(p, `/api/batches/${any(bs).id}/serve`, { grams: 100, date: D, meal: 'dinner' }),
      () => bs.length && r(3) === 0 && del(p, `/api/batches/${any(bs).id}`),
      () => post(p, '/api/preps', { name: any(names), items: [{ food_id: f, servings: 1 }], containers: 1 + r(5), meal: 'lunch', place: 'fridge', made: true }),
      () => { const x = pr.length && any(pr); return x && x.left && post(p, `/api/preps/${x.id}/eat`, { date: D, meal: any(['lunch', 'dinner']) }); },
      () => pr.length && r(3) === 0 && del(p, `/api/preps/${any(pr).id}`),
      () => { const x = pr.length && any(pr); return x && post(p, `/api/preps/${x.id}/plan`, { dates: [KHDAY(1 + r(3))], meal: 'lunch' }); },
      () => { const x = pr.length && any(pr); return x && x.left && put(p, `/api/preps/${x.id}`, { ...Object.fromEntries(['name', 'containers', 'meal', 'place', 'prep_on', 'best_before'].map((k) => [k, x[k]])),
        items: x.items.map((i) => ({ food_id: i.food_id, servings: i.servings, later: i.later })), made: true, gone: x.gone + 1 }); },
      () => co.length < 5 && post(p, '/api/cooks', { name: any(names), items: [{ food_id: f, servings: 1 }] }),
      () => { const x = co.length && any(co); const i = x && x.items.find((y) => !y.added); return i && put(p, `/api/cooks/${x.id}/items/${i.id}`, { servings: 1 + r(3), adding: true }); },
      () => { const x = co.length && any(co); return x && x.items.some((y) => y.added) && post(p, `/api/cooks/${x.id}/finish`, { total_g: 500 }); },
      async () => { deaf = r(4) === 0; await p.sync(); deaf = false; },
      () => p.sync(), () => p.sync(),
    ];
    const k = r(acts.length); step = `${n}:${k}`;
    try { await acts[k](); } catch (e) { if (!e || !e.status) throw e; } // the app's own "no" is fine
  }
  await settle(...ps); await settle(...ps);
  // An entry whose sending was never answered, then deleted elsewhere, is a question to the person (log rows only). Say: delete it here too.
  for (const p of ps) for (const it of [...p.I.status().items]) await p.I.decide(it.key, 'server'); // eslint-disable-line no-await-in-loop
  await settle(...ps); await settle(...ps);
  const label = `muddle ${seed} (after ${step})`;
  const first = await seen(ps[0]);
  for (const p of ps.slice(1)) eq(await seen(p), first, label);
  eq(ps.map((p) => p.I.status().waiting), [0, 0, 0], `${label}: settled`);
  yes(ps[0].api._pantry.items.every((i) => (i.open_g ?? 0) >= 0 && i.packs >= 0), `${label}: nothing below zero`);
  const cids = [...ps[0].api._pantry.items, ...ps[0].api._shop.items].map((i) => i.client_id);
  eq(new Set(cids).size, cids.length, `${label}: every row once`);
}
const only = Number(process.argv[2]) || null; // another seed, to look at one muddle again
for (let s = 1; s <= (only ? 1 : 6); s += 1) await muddle(only || s); // eslint-disable-line no-await-in-loop

console.log(`icloud_kitchen: ${checks} checks passed`);
process.exit(0);
