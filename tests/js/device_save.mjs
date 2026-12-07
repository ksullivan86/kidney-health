#!/usr/bin/env node
// Saving a large log on the phone (design note 38; js/mock/persist.js). With years of data a save stays small and the page does
// not pause after each change:
//   * a long list is stored in parts (schema 2) and a save writes only the parts that changed; the next start reads it back the
//     same; a list that gets short again goes back into the one record (schema 1) and its parts are deleted; a missing part makes
//     the copy unreadable, so it is neither loaded nor overwritten;
//   * the safety copy is compact JSON; with a large log it waits after a change, so several changes share one copy, and what
//     waits is copied at once when the app goes to the background;
//   * flush() waits for a save that is already running, so an answer from it means the rows are stored (addBody);
//   * Start over tells the iPhone app ("startOver" to its phone handler) and sends no copy of the new start; a change the safety
//     copy did not hold yet is copied first.
// Run against a fake IndexedDB, like device_mode.mjs; pytest (tests/test_device_mode.py) runs it. Exits 1 on any mismatch.
import assert from 'node:assert/strict';
import { loadDemo } from './demo_loader.mjs';
import { createFakeIndexedDB } from './fake_idb.mjs';

const D = new Date().toISOString().slice(0, 10);
const CLONE_SRC = `(function clone(v) {
  if (v === null || typeof v !== 'object') return v;
  const tag = Object.prototype.toString.call(v);
  if (tag === '[object Map]') return new Map([...v].map(([k, x]) => [clone(k), clone(x)]));
  if (tag === '[object Set]') return new Set([...v].map(clone));
  if (Array.isArray(v)) return v.map(clone);
  const o = {}; for (const k of Object.keys(v)) o[k] = clone(v[k]); return o;
})`;
let checks = 0;
const ok = (fn, label) => { checks += 1; try { fn(); } catch (e) { e.message = `${label}: ${e.message}`; throw e; } };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

function loadPage(profile) {
  const KH = loadDemo({ navigator: { userAgent: 'node', onLine: true, storage: {} }, globals: { KDL_PREVIEW: true, KDL_DEVICE: true } });
  const api = KH.mock.start({ seed: false }) || KH.mock.instance;
  if (KH.mock.instance !== api) KH.mock.instance = api;
  KH.mock.local._useIndexedDB(profile.page(new KH.constructor.constructor(`return ${CLONE_SRC}`)()));
  const global = new KH.constructor.constructor('return globalThis')();
  const copies = [];
  const phone = [];
  const listeners = [];
  global.webkit = { messageHandlers: { safetyCopy: { postMessage: (text) => copies.push(String(text)) }, phone: { postMessage: (m) => phone.push(String(m)) } } };
  global.document = { visibilityState: 'visible', getElementById: () => null, addEventListener: (kind, fn) => { if (kind === 'visibilitychange') listeners.push(fn); } };
  const background = () => { global.document.visibilityState = 'hidden'; for (const fn of listeners) fn(); global.document.visibilityState = 'visible'; };
  return { KH, api, local: KH.mock.local, copies, phone, background };
}
const raw = (profile) => profile.databases.get('kdl-demo-local').stores.get('state'); // the stored objects themselves
const addEntries = (api, n) => {
  const food = api._foods.find((f) => f.source === 'builtin');
  for (let i = 0; i < n; i += 1) api._insertEntry({ date: D, meal: 'snack', food, servings: 1 + (i % 3) });
};

// 1. A large log is stored in parts; one change writes one part; the next start reads the same log.
const profile = createFakeIndexedDB();
{
  const { api, local, copies, background } = loadPage(profile);
  await local.boot();
  ok(() => assert.equal(raw(profile).get('current').schema, 1), 'an empty log is one record (schema 1)');
  addEntries(api, 3100);
  await api.request('POST', '/api/symptoms', { date: D, symptom: 'itching', severity: 1 });
  await local.flush();
  const rec = raw(profile).get('current');
  ok(() => assert.equal(rec.schema, 2), 'a long list makes the record schema 2');
  ok(() => assert.deepEqual({ ...rec.parts }, { _entries: 7 }), 'the entries are in 7 parts of 500');
  ok(() => assert.equal('_entries' in rec.state, false), 'and not in the record itself');
  ok(() => assert.equal(raw(profile).get('_entries#6').length, 100), 'the last part holds the rest');
  ok(() => assert.equal(copies.length, 0), 'a large log: no safety copy right after the save');
  const before = [0, 1, 2, 3, 4, 5, 6].map((i) => raw(profile).get(`_entries#${i}`));
  api._entries[700].note = 'more salt than usual'; // an edit in place, in the second part
  await api.request('POST', '/api/symptoms', { date: D, symptom: 'cramps', severity: 2 });
  await local.flush();
  const after = [0, 1, 2, 3, 4, 5, 6].map((i) => raw(profile).get(`_entries#${i}`));
  ok(() => assert.deepEqual(after.map((p, i) => p !== before[i]), [false, true, false, false, false, false, false]), 'only the changed part is written again');
  ok(() => assert.equal(after[1][200].note, 'more salt than usual'), 'with the edit');
  addEntries(api, 1);
  await api.request('POST', '/api/symptoms', { date: D, symptom: 'cramps', severity: 1 });
  await local.flush();
  ok(() => assert.equal(raw(profile).get('_entries#0'), before[0], 'unchanged'), 'a new entry leaves the first parts alone');
  ok(() => assert.equal(raw(profile).get('_entries#6').length, 101), 'the new entry is in the last part');
  // the app goes to the background: what waits is copied at once, compact, and holds every change
  background();
  ok(() => assert.equal(copies.length, 1), 'the safety copy is made when the app goes to the background');
  ok(() => assert.equal(copies[0].includes('\n  '), false), 'compact JSON');
  const doc = JSON.parse(copies[0]);
  ok(() => assert.equal(doc.format, 'kidney-health-export'), 'the copy is the export');
  ok(() => assert.equal(doc.log_entries.length, 3101), 'with every entry');
  ok(() => assert.equal(doc.symptoms.length, 3), 'and every change');
  ok(() => assert.equal('version' in doc.log_entries[0] || 'added_by' in doc.log_entries[0], false), 'entries as in the export');
  await local.flush();
  background();
  ok(() => assert.equal(copies.length, 1), 'nothing new: no second copy');
}
{
  const { api, local } = loadPage(profile);
  const s = await local.boot();
  ok(() => assert.equal(s.on && !s.blocked, true), 'the next start loads the parts');
  ok(() => assert.equal(api._entries.length, 3101), 'every entry is back');
  ok(() => assert.equal(api._entries[700].note, 'more salt than usual'), 'in its place');
  ok(() => assert.equal(api._symptoms.length, 3), 'with the rest of the state');
  const first = raw(profile).get('_entries#0');
  await wait(300); // what the parts hold is read again after the start
  await api.request('POST', '/api/symptoms', { date: D, symptom: 'itching', severity: 3 });
  await local.flush();
  ok(() => assert.equal(raw(profile).get('_entries#0'), first, 'unchanged'), 'after a start, a save writes no unchanged part');
  // a list that gets short again goes back into the record, and its parts are deleted
  api._entries.splice(500);
  await api.request('POST', '/api/symptoms', { date: D, symptom: 'itching', severity: 2 });
  await local.flush();
  const rec = raw(profile).get('current');
  ok(() => assert.equal(rec.schema, 1), 'a short log is one record again');
  ok(() => assert.equal(rec.state._entries.length, 500), 'with its entries');
  ok(() => assert.deepEqual([...raw(profile).keys()].sort(), ['current']), 'the parts are deleted');
}
// a missing part: the copy is not loaded and not overwritten
{
  const broken = createFakeIndexedDB();
  const first = loadPage(broken);
  await first.local.boot();
  addEntries(first.api, 1200);
  await first.api.request('POST', '/api/symptoms', { date: D, symptom: 'itching', severity: 1 });
  await first.local.flush();
  raw(broken).delete('_entries#1');
  const rev = raw(broken).get('current').rev;
  const { api, local } = loadPage(broken);
  const s = await local.boot();
  ok(() => assert.equal(s.blocked && s.blocked.code, 'unreadable'), 'a missing part makes the copy unreadable');
  await api.request('POST', '/api/symptoms', { date: D, symptom: 'itching', severity: 1 });
  await local.flush();
  ok(() => assert.equal(raw(broken).get('current').rev, rev), 'and it is not overwritten');
}

// 2. flush() while a save is running waits for it and saves what it did not hold (window.KHDevice.addBody answers after it).
{
  const fresh = createFakeIndexedDB();
  const { api, local } = loadPage(fresh);
  await local.boot();
  await api.request('POST', '/api/symptoms', { date: D, symptom: 'itching', severity: 1 });
  const firstSave = local.flush(); // running
  await api.request('POST', '/api/body/weights/batch', { rows: [{ date: D, time: '07:00', kg: 70.1, context: 'morning', source: 'apple_health', source_key: 'hk-1' }] });
  const s = await local.flush();
  await firstSave;
  ok(() => assert.equal(s.error, null), 'the second flush saved');
  ok(() => assert.equal(raw(fresh).get('current').state._weights.length, 1), 'the rows added during the running save are stored when flush() answers');
}

// 3. Start over: the app is told, the new start is not copied, and a change not copied yet is copied first.
{
  const fresh = createFakeIndexedDB();
  const { api, local, copies, phone } = loadPage(fresh);
  await local.boot();
  addEntries(api, 3100); // a large log: the copy waits
  await api.request('POST', '/api/symptoms', { date: D, symptom: 'itching', severity: 1 });
  await local.flush();
  ok(() => assert.equal(copies.length, 0), 'the copy is waiting');
  await local.restart({ sample: false });
  ok(() => assert.deepEqual(phone, ['startOver']), 'the iPhone app is told about the start over');
  ok(() => assert.equal(copies.length, 1), 'one copy: the log as it was');
  ok(() => assert.equal(JSON.parse(copies[0]).log_entries.length, 3100), 'with the entries before the start over');
  const next = loadPage(fresh);
  await next.local.boot();
  ok(() => assert.equal(next.api._entries.length, 0), 'the new start is empty');
  ok(() => assert.deepEqual([...raw(fresh).keys()].sort(), ['current']), 'and its stored copy has no parts left');
  await next.api.request('POST', '/api/symptoms', { date: D, symptom: 'itching', severity: 1 });
  await next.local.flush();
  ok(() => assert.equal(next.copies.length, 1), 'the first change after it makes the next copy');
}
await wait(0);
console.log(`device save: ${checks} checks passed`);
process.exit(0);
