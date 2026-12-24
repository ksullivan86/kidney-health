#!/usr/bin/env node
// Device mode, design note 58: the same log on a person's own devices through iCloud (js/mock/icloud_sync.js).
// A stand-in for the iPhone app's bridge and for CloudKit stands behind two or more pages, each a device with its own storage.
//   node tests/js/icloud_sync.mjs
// Exits 1 with the failed check on any mismatch.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadDemo } from './demo_loader.mjs';
import { createFakeIndexedDB } from './fake_idb.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const FOODS = readFileSync(join(ROOT, 'data', 'foods.json'), 'utf8');
const CLONE_SRC = `(function clone(v) {
  if (v === null || typeof v !== 'object') return v;
  const tag = Object.prototype.toString.call(v);
  if (tag === '[object Map]') return new Map([...v].map(([k, x]) => [clone(k), clone(x)]));
  if (tag === '[object Set]') return new Set([...v].map(clone));
  if (Array.isArray(v)) return v.map(clone);
  const o = {}; for (const k of Object.keys(v)) o[k] = clone(v[k]); return o;
})`;
const plain = (v) => JSON.parse(JSON.stringify(v));
const pad = (n) => String(n).padStart(2, '0');
const d0 = new Date(); d0.setDate(d0.getDate() - 1);
const D = `${d0.getFullYear()}-${pad(d0.getMonth() + 1)}-${pad(d0.getDate())}`;
let checks = 0;
const eq = (a, b, label) => { checks += 1; assert.deepEqual(plain(a === undefined ? null : a), plain(b === undefined ? null : b), label); };
const yes = (a, label) => { checks += 1; assert.ok(a, label); };

// CloudKit as CloudSync.swift answers for it: one zone of records with versions, a change log, and conditional saves.
function cloud() {
  const c = { zone: null, user: 'u'.repeat(64), sent: [], fail: null, seq: 0, page: 200, zoneNo: 0 };
  c.handle = (req, device) => {
    if (req.kind === 'serverInfo') return { ok: true, paired: !!device.paired, server: device.paired ? 'food.example.org' : '' };
    if (req.kind === 'icloudStatus') return { ok: true, available: true, account: device.account || 'ok', user: device.user || c.user };
    if (c.fail && c.fail.when(req)) { const f = c.fail; if (!f.keep) c.fail = null; return f.answer; }
    if (req.kind === 'icloudErase') { c.zone = null; return { ok: true }; }
    if (req.kind === 'icloudFetch') {
      if (!c.zone) return { error: 'no_zone' };
      const [no, at] = req.cursor ? req.cursor.split(':').map(Number) : [c.zoneNo, 0];
      if (no !== c.zoneNo) return { error: 'reset' };
      const rows = [...c.zone.values()].filter((r) => r.seq > at).sort((a, b) => a.seq - b.seq);
      const part = rows.slice(0, c.page);
      return { ok: true, more: rows.length > part.length, next: `${no}:${part.length ? part[part.length - 1].seq : at}`,
        changes: part.map((r) => (r.data == null ? { name: r.name, deleted: true } : { name: r.name, version: r.version, data: r.data })) };
    }
    if (req.kind === 'icloudSave') {
      if (!c.zone) { c.zone = new Map(); c.zoneNo += 1; }
      assert.ok(req.changes.length <= 100, 'at most 100 in one save');
      return { ok: true, results: req.changes.map((ch) => {
        c.sent.push(ch);
        const cur = c.zone.get(ch.name);
        const gone = cur && cur.data == null;
        if (ch.data != null && cur && !gone && cur.version === ch.version) return { name: ch.name, status: 'done', version: cur.version };
        if (!cur && ch.base != null && ch.base !== 'deleted') return { name: ch.name, status: 'missing' };
        if (gone && ch.base !== 'deleted') return { name: ch.name, status: 'gone' };
        if (cur && !gone && cur.version !== ch.base) return { name: ch.name, status: 'conflict', version: cur.version, data: cur.data };
        c.zone.set(ch.name, { name: ch.name, version: ch.version, data: ch.data, seq: ++c.seq });
        return { name: ch.name, status: 'done', version: ch.version };
      }) };
    }
    return { error: 'bad_request' };
  };
  c.live = (kind) => [...(c.zone || new Map()).values()].filter((r) => r.name.startsWith(`${kind}-`) && r.data != null);
  return c;
}
async function device(c, opts = {}) {
  const db = opts.db || createFakeIndexedDB();
  const KH = loadDemo({ navigator: { userAgent: 'node', onLine: true, storage: {} }, globals: { KDL_PREVIEW: true, KDL_DEVICE: true } });
  KH.mock.instance = new KH.mock.MockApi({ foodsData: JSON.parse(FOODS), seed: !!opts.seed });
  KH.mock.local._useIndexedDB(db.page(new KH.constructor.constructor(`return ${CLONE_SRC}`)()));
  await KH.mock.local.boot();
  const p = { KH, db, api: KH.mock.instance, I: KH.mock.icloud };
  const global = new KH.constructor.constructor('return globalThis')();
  const own = new KH.constructor.constructor('t', 'return JSON.parse(t)'); // answers are objects of the page, as WebKit makes them
  global.webkit = { messageHandlers: { bridge: { postMessage: async (req) => own(JSON.stringify(c.handle(plain(req), p))) } } };
  if (opts.on) await p.I.turnOn();
  p.sync = () => p.I.run({ force: true });
  return p;
}
const banana = (p) => p.api._foods.find((f) => f.source === 'builtin' && /^Banana/.test(f.name)) || p.api._foods.find((f) => f.source === 'builtin');
const log = (p, o = {}) => p.api.request('POST', '/api/log', { date: D, meal: 'lunch', food_id: banana(p).id, servings: 1, ...o });
const same = (a, b) => b.api._entries.find((e) => e.client_id === a.client_id) || null;
const row = (p, r) => p.api._entry(r.id);

// 1. Off until turned on; then foods, meals and the log reach the other device, the same to the last field that counts.
{
  const c = cloud();
  const a = await device(c);
  const pudding = await a.api.request('POST', '/api/foods', { name: 'Pudding', serving_desc: '1 bowl', serving_g: 150, nutrients: { potassium_mg: 180 } });
  const e1 = row(a, await log(a, { note: 'with milk' }));
  const e2 = row(a, await log(a, { food_id: pudding.id, grams: 50, servings: undefined }));
  await a.api.request('POST', '/api/meals', { name: 'Usual', items: [{ food_id: pudding.id, servings: 1 }, { food_id: banana(a).id, servings: 2 }] });
  // health readings and a low treatment: never
  await a.api.request('POST', '/api/labs', { analyte: 'potassium', value: 5.1, unit: 'mmol/L', taken_on: D });
  await a.api.request('POST', '/api/symptoms', { date: D, symptom: 'itching', severity: 2 });
  await a.api.request('POST', '/api/body/weights', { date: D, time: '07:15', kg: 70.2, context: 'morning' });
  await a.api.request('POST', '/api/body/blood-pressure', { date: D, time: '07:20', systolic: 122, diastolic: 78, context: 'morning' });
  const low = row(a, await log(a, { meal: 'snack', purpose: 'hypo' }));
  await a.sync();
  eq(c.sent.length, 0, 'nothing leaves while it is off');
  let s = await a.I.turnOn();
  eq([s.on, s.outcome, s.waiting], [true, 'done', 0], 'on and up to date');
  eq(c.sent.map((x) => x.name.split('-')[0]).sort(), ['entry', 'entry', 'food', 'meal'], 'only food goes');
  yes(!c.sent.some((x) => x.name.includes(low.client_id)), 'a low treatment stays on this device');
  yes(!/hypo|itching|systolic|\\"kg|purpose|analyte/.test(JSON.stringify(c.sent)), 'and nothing about health is in what was sent');

  const b = await device(c, { on: true });
  eq(b.api._entries.length, 2, 'both entries');
  eq([same(e1, b).note, same(e2, b).grams, same(e2, b).food_name], ['with milk', 50, 'Pudding'], 'as they were');
  eq(b.api._foods.filter((f) => f.name === 'Pudding').length, 1, 'one Pudding, not one for each entry');
  eq(b.api._templates.map((t) => [t.name, t.items.length]), [['Usual', 2]], 'the saved meal');
  for (const kind of ['food', 'meal', 'entry']) {
    for (const [id, rs] of Object.entries(b.api._icloudSync.rows[kind])) eq([rs.b, rs.l], [a.api._icloudSync.rows[kind][id].b, undefined], `${kind}: the same version on both`);
  }
  eq(b.I.status().waiting, 0, 'nothing to send back');
  const n = c.sent.length;
  await a.sync(); await b.sync(); await a.sync();
  eq(c.sent.length, n, 'a quiet sync sends nothing');
  const saved = b.KH.mock.local.status().savedAt;
  await b.sync();
  eq(b.KH.mock.local.status().savedAt, saved, 'and writes nothing to the device');

  // 2. An edit and a delete follow.
  await a.api.request('PUT', `/api/log/${e1.id}`, { servings: 3 });
  await a.api.request('DELETE', `/api/log/${e2.id}`);
  await a.sync(); await b.sync();
  eq(same(e1, b).servings, 3, 'the edit');
  eq(same(e2, b), null, 'the delete');
  const stone = [...c.zone.values()].find((r) => r.name === `entry-${e2.client_id}`);
  eq(stone.data, null, 'a deleted entry leaves no data in iCloud');

  // 3. Both changed one entry: a card, nothing overwritten, and each answer.
  const both = async (x, y) => {
    await a.api.request('PUT', `/api/log/${e1.id}`, { servings: x });
    await b.api.request('PUT', `/api/log/${same(e1, b).id}`, { servings: y });
    await a.sync();
    return b.sync();
  };
  s = await both(4, 5);
  eq([s.review, s.items[0].type], [1, 'conflict'], 'a card on the second device');
  eq([same(e1, b).servings, row(a, e1).servings], [5, 4], 'each keeps its own until the person chooses');
  yes(b.I.needsReview('entry', e1.client_id), 'Today marks it');
  await b.sync();
  eq(JSON.parse(c.zone.get(`entry-${e1.client_id}`).data).row.servings, 4, 'iCloud is not overwritten');
  await b.I.decide(s.items[0].key, 'mine');
  await b.sync(); await a.sync();
  eq(row(a, e1).servings, 5, 'Use mine');
  s = await both(6, 7);
  await b.I.decide(s.items[0].key, 'server');
  await b.sync();
  eq([same(e1, b).servings, b.I.status().review, b.I.status().waiting], [6, 0, 0], 'Keep the saved one');
  s = await both(8, 8);
  eq([s.review, s.waiting], [0, 0], 'the same change on both is no conflict');

  // 4. Deleted there, changed here: the change is dropped and the person is told.
  await a.api.request('DELETE', `/api/log/${e1.id}`);
  await b.api.request('PUT', `/api/log/${same(e1, b).id}`, { servings: 2 });
  await a.sync();
  s = await b.sync();
  eq([same(e1, b), s.notices.length], [null, 1], 'gone, with a notice');

  // 5. An entry that becomes a low treatment leaves iCloud and stays where it was marked; unmarked, it comes back.
  const e3 = row(a, await log(a, { servings: 1.5 }));
  await a.sync(); await b.sync();
  yes(same(e3, b), 'shared first');
  await a.api.request('PUT', `/api/log/${e3.id}`, { purpose: 'hypo' });
  await a.sync();
  eq(c.zone.get(`entry-${e3.client_id}`).data, null, 'its data is out of iCloud');
  await a.sync(); await b.sync(); await a.sync();
  eq([row(a, e3).purpose, a.I.status().review, same(e3, b)], ['hypo', 0, null], 'kept here, marked, with no question; gone there');
  await a.api.request('PUT', `/api/log/${e3.id}`, { purpose: 'none' });
  await a.sync(); await b.sync();
  yes(same(e3, b), 'back once it is an ordinary entry');
  // the other device edits it while this one marks it: still out of iCloud, still marked here
  await b.api.request('PUT', `/api/log/${same(e3, b).id}`, { servings: 2 });
  await b.sync();
  await a.api.request('PUT', `/api/log/${e3.id}`, { purpose: 'hypo' });
  await a.sync(); await a.sync();
  eq([c.zone.get(`entry-${e3.client_id}`).data, row(a, e3).purpose, a.I.status().review], [null, 'hypo', 0], 'the mark wins');

  // 6. A restart keeps everything; the log can still be sent to a server later.
  const a2 = await device(c, { db: a.db });
  eq([a2.I.status().on, plain(a2.api._icloudSync.rows)], [true, plain(a.api._icloudSync.rows)], 'kept with the log');
  for (const k of ['food', 'meal', 'entry']) for (const m of Object.values(b.api._serverSync.rows[k])) eq(m.s, undefined, 'no row from iCloud is taken for one a server has');
}

// 7. Two devices with logs of their own: both logs are kept, and one saved meal of the same name.
{
  const c = cloud();
  const [a, b] = [await device(c), await device(c)];
  await log(a); await log(b, { servings: 2 });
  for (const p of [a, b]) await p.api.request('POST', '/api/meals', { name: 'Toast', items: [{ food_id: banana(p).id, servings: 1 }] });
  await a.I.turnOn(); await b.I.turnOn(); await a.sync();
  eq([a.api._entries.length, b.api._entries.length], [2, 2], 'both logs on both');
  eq([a.api._templates.length, b.api._templates.length, b.I.status().review], [1, 1, 0], 'one Toast');
}

// 8. Pages, batches and a cursor iCloud no longer knows.
{
  const c = cloud(); c.page = 7;
  const a = await device(c);
  for (let i = 0; i < 130; i += 1) await log(a, { servings: 1 + i / 100 });
  await a.I.turnOn();
  eq(c.live('entry').length, 130, 'more than one request');
  const b = await device(c, { on: true });
  eq(b.api._entries.length, 130, 'more than one page');
  b.api._icloudSync.cursor = '99:1';
  await b.sync();
  eq([b.api._entries.length, b.I.status().waiting, b.I.status().review], [130, 0, 0], 'read again from the start, nothing twice');
}

// 9. The copy erased: the other device keeps its log and turns off. Turned on again, both logs join; nothing is lost.
{
  const c = cloud();
  const a = await device(c); const e = row(a, await log(a)); await a.I.turnOn();
  const b = await device(c, { on: true });
  const r = await a.I.erase();
  eq([r.ok, a.I.status().on, c.zone, a.api._entries.length], [true, false, null, 1], 'erased, the log stays');
  let s = await b.sync();
  eq([s.on, s.outcome, b.api._entries.length], [false, 'purged', 1], 'the other turns off and keeps its log');
  await log(b, { servings: 2 });
  await b.I.turnOn(); await a.I.turnOn(); await b.sync();
  eq([a.api._entries.length, b.api._entries.length], [2, 2], 'on again: joined');
  yes(same(e, b), 'the first entry is one row on both');
  // erased and started again by one device before the other looked: the other's rows are sent, never deleted
  await a.I.erase(); await a.api.request('DELETE', `/api/log/${e.id}`); await a.I.turnOn();
  s = await b.sync();
  eq([s.on, b.api._entries.length], [true, 2], 'a new copy deletes nothing');
}

// 10. iCloud lost its keys: this device sends its log again.
{
  const c = cloud();
  const a = await device(c); await log(a); await a.I.turnOn();
  c.fail = { when: (r) => r.kind === 'icloudFetch', answer: { error: 'keys_reset' } };
  const s = await a.sync();
  eq([s.outcome, c.live('entry').length], ['done', 1], 'sent again');
}

// 11. Answers that stop a run lose nothing.
for (const [answer, outcome] of [[{ error: 'offline' }, 'offline'], [{ error: 'wait', retryAfter: 90 }, 'wait'], [{ error: 'full' }, 'full'], [{ error: 'error' }, 'error']]) {
  const c = cloud();
  const a = await device(c); await a.I.turnOn(); await log(a);
  c.fail = { when: (r) => r.kind === 'icloudSave', answer };
  let s = await a.sync();
  eq([s.outcome, s.waiting], [outcome, 1], `${outcome}: it waits`);
  if (outcome === 'wait') { await a.I.run(); eq(c.live('entry').length, 0, 'waits as asked'); }
  s = await a.sync();
  eq([s.outcome, s.waiting, c.live('entry').length], ['done', 0, 1], `${outcome}: then it goes`);
}

// 12. Another Apple Account, no account, a paired server, and the sample data.
{
  const c = cloud();
  const a = await device(c); await log(a); await a.I.turnOn();
  const n = c.sent.length;
  await log(a, { servings: 2 });
  a.paired = true;
  let s = await a.sync();
  eq([s.on, s.outcome, c.sent.length], [true, 'server', n], 'a paired server does the work');
  a.paired = false; a.account = 'none';
  s = await a.sync();
  eq([s.on, s.outcome, c.sent.length], [true, 'none', n], 'signed out: rests');
  a.account = 'ok'; a.user = 'v'.repeat(64);
  s = await a.sync();
  eq([s.on, s.outcome, c.sent.length, a.api._entries.length], [false, 'other_account', n, 2], 'another account: off, nothing sent, the log stays');
  const b = await device(cloud(), { on: true });
  eq(b.I.status().outcome, 'done', 'an empty log is fine');
}

// 13. A row from a newer app stops the sync until this one is updated, and a broken one is passed over.
{
  const c = cloud();
  const a = await device(c); await log(a); await a.I.turnOn();
  const b = await device(c, { on: true });
  const id = (n) => `entry-${String(n).repeat(8)}-0000-4000-8000-000000000000`;
  c.zone.set(id(1), { name: id(1), version: '0'.repeat(16), data: '{"v":1,"row":{"date":"x"}}', seq: ++c.seq });
  c.zone.set('weight-1', { name: 'weight-1', version: '0'.repeat(16), data: '{"v":1,"row":{"kg":70}}', seq: ++c.seq });
  let s = await b.sync();
  eq([s.outcome, b.api._entries.length, (b.api._weights || []).length], ['done', 1, 0], 'passed over');
  const at = b.api._icloudSync.cursor;
  c.zone.set(id(2), { name: id(2), version: '0'.repeat(16), data: '{"v":2,"row":{}}', seq: ++c.seq });
  s = await b.sync();
  eq([s.outcome, b.api._icloudSync.cursor], ['newer', at], 'read again after the update');
}

console.log(`icloud_sync: ${checks} checks passed`);
process.exit(0);
