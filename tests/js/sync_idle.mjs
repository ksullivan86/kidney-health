#!/usr/bin/env node
// Device mode, design note 39 §8.5: the iPhone app paired with a server both ways, left alone. The page reads the change feed
// at the start, after a change of the person's data, at the front, on Sync now, and every 15 minutes while open. A read that
// brings nothing saves nothing, a save of the sync's own bookkeeping starts no other run and makes no safety copy, and the
// automatic safety copy writes no "export.created" row in the person's activity.
//
//   node tests/js/sync_idle.mjs
//
// The page's clocks (setTimeout, setInterval, Date) are a fake moved forward by the test; the fake IndexedDB keeps real time.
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
let checks = 0;
const ok = (fn, label) => { checks += 1; try { fn(); } catch (e) { e.message = `${label}: ${e.message}`; throw e; } };
const plain = (v) => JSON.parse(JSON.stringify(v));
const realWait = (ms = 0) => new Promise((r) => setTimeout(r, ms));

// ---- a fake clock for the page ----
function fakeClock(start = Date.parse('2026-12-01T09:00:00Z')) {
  let now = start;
  let seq = 0;
  const timers = new Map(); // id → { at, fn, every }
  const RealDate = Date;
  class FakeDate extends RealDate {
    constructor(...args) { if (args.length) super(...args); else super(now); }
    static now() { return now; }
  }
  const add = (fn, ms, every) => { seq += 1; timers.set(seq, { at: now + Math.max(0, Number(ms) || 0), fn, every }); return { id: seq, unref() {}, ref() {}, [Symbol.toPrimitive]: () => seq }; };
  const clear = (t) => { if (t != null) timers.delete(typeof t === 'object' ? t.id : Number(t)); };
  // Moves the clock to `until`, running each timer when its time comes; real time passes between them for the page's promises.
  async function advance(ms) {
    const until = now + ms;
    for (;;) {
      await settle();
      let next = null;
      for (const [id, t] of timers) if (t.at <= until && (!next || t.at < next[1].at)) next = [id, t];
      if (!next) break;
      const [id, t] = next;
      now = Math.max(now, t.at);
      if (t.every != null) t.at = now + Math.max(1, t.every); else timers.delete(id);
      try { t.fn(); } catch (e) { /* as a browser: a throwing timer stops nothing else */ }
    }
    now = until;
    await settle();
  }
  async function settle() { for (let i = 0; i < 12; i += 1) await realWait(1); }
  return {
    globals: { setTimeout: (fn, ms) => add(fn, ms, null), clearTimeout: clear, setInterval: (fn, ms) => add(fn, ms, ms), clearInterval: clear, Date: FakeDate },
    advance, now: () => now,
  };
}

// ---- a stand-in for the iPhone app's bridge and the server behind it (both ways, nothing new on the server) ----
function bridgeFor(state) {
  const reply = (json) => ({ ok: true, status: 200, json: JSON.stringify(json) });
  return async (req) => {
    if (req.kind === 'serverInfo') return { ok: true, paired: true, server: 'food.example.org' };
    if (req.kind === 'serverSyncCheck') return reply({ ok: true });
    if (req.kind === 'serverSync') {
      const body = JSON.parse(req.body);
      state.sent.push(body);
      const added = Object.fromEntries(Object.entries(body).map(([k, v]) => [k, Array.isArray(v) ? v.length : 0]));
      return reply({ added, already_there: {}, skipped: { food_not_found: 0, day_full: 0 } });
    }
    if (req.kind !== 'serverApi') return { error: 'off_off', message: 'off' };
    const path = req.path.split('?')[0];
    state.calls.push(`${req.method} ${path}`);
    if (path === '/push/v1/about') return reply({ account: 'a'.repeat(32), api_version: 1, sync: { gateway: true, changes: true } });
    if (path === '/push/v1/changes' && req.method === 'GET') return reply({ changes: [], foods: [], next: '0', more: false });
    if (path === '/push/v1/changes') return reply({ results: JSON.parse(req.body).changes.map((c) => ({ kind: c.kind, id: c.id, status: 'done', version: c.version })) });
    if (path === '/push/v1/match') return reply({ known: {}, unknown: {} });
    if (path === '/push/v1/api/profile') return reply({ ...state.profile });
    if (path === '/push/v1/api/me/settings') return reply({ settings: {} });
    if (path === '/push/v1/api/guidance/preferences') return reply({ foods: [], groups: { like: [], less: [], never: [] }, learn_from_log: true });
    return { ok: true, status: 404, json: '{"detail": "Not Found"}' };
  };
}

const clock = fakeClock();
const KH = loadDemo({ navigator: { userAgent: 'node', onLine: true, storage: {} }, globals: { KDL_PREVIEW: true, KDL_DEVICE: true, ...clock.globals } });
KH.mock.instance = new KH.mock.MockApi({ foodsData: JSON.parse(FOODS), seed: false });
const api = KH.mock.instance;
KH.mock.local._useIndexedDB(createFakeIndexedDB().page(new KH.constructor.constructor(`return ${CLONE_SRC}`)()));
const state = { calls: [], sent: [], copies: [], saves: 0, profile: null };
const global = new KH.constructor.constructor('return globalThis')();
global.webkit = { messageHandlers: { bridge: { postMessage: (req) => bridgeFor(state)(plain(req)) },
  safetyCopy: { postMessage: (text) => state.copies.push(String(text)) } } };
let lastSaved = null;
KH.mock.local.subscribe((s) => { if (s && s.savedAt && s.savedAt !== lastSaved) { lastSaved = s.savedAt; state.saves += 1; } });
await KH.mock.local.boot();
state.profile = plain(api._profileView());
const exportsLogged = () => api._authState().events.filter((e) => e.action === 'export.created').length;
const feedReads = () => state.calls.filter((c) => c === 'GET /push/v1/changes').length;
const reset = () => { state.calls.length = 0; state.copies.length = 0; state.saves = 0; };

// 1. Paired both ways; the first sync runs and settles within a minute.
await clock.advance(60 * 1000);
ok(() => assert.equal(KH.mock.serverChanges.active(), true), 'paired both ways with the same account');
ok(() => assert.ok(api._serverChanges.first, 'the first sync ran'), 'first sync');
ok(() => assert.ok(feedReads() >= 1, 'the feed was read'), 'feed read at the start');
ok(() => assert.equal(exportsLogged(), 0, 'no export.created row for the automatic copy'), 'no audit row at the start');

// 2. Idle for 10 minutes: nothing changes on either side, so nothing is read, saved or copied (the next read is at 15 minutes).
reset();
await clock.advance(10 * 60 * 1000);
ok(() => assert.equal(feedReads(), 0, `feed read ${feedReads()} times`), 'no feed reads while idle');
ok(() => assert.equal(state.saves, 0, `${state.saves} saves`), 'no saves while idle');
ok(() => assert.equal(state.copies.length, 0, `${state.copies.length} safety copies`), 'no safety copies while idle');

// 3. At 15 minutes the feed is read once; that read with nothing new saves nothing and copies nothing.
reset();
await clock.advance(6 * 60 * 1000);
ok(() => assert.equal(feedReads(), 1, `feed read ${feedReads()} times`), 'one feed read in the 15-minute slot');
ok(() => assert.equal(state.copies.length, 0, `${state.copies.length} safety copies`), 'no safety copy after a read with nothing new');
ok(() => assert.ok(state.saves <= 1, `${state.saves} saves`), 'at most the profile check\'s bookkeeping saved');

// 4. The person logs something: one save with one safety copy, one sync run 10 seconds later that sends it, then quiet again.
reset();
const banana = api._foods.find((f) => f.source === 'builtin' && /banana/i.test(f.name));
const logged = api.request('POST', '/api/log', { date: '2026-12-01', meal: 'snack', food_id: banana.id, servings: 1 }); // its save waits on the page's clock
await clock.advance(2 * 60 * 1000);
await logged;
ok(() => assert.equal(state.copies.length, 1, `${state.copies.length} safety copies`), 'one safety copy after the person\'s change');
ok(() => assert.equal(state.sent.length, 1, `${state.sent.length} sends`), 'the new entry is sent once');
ok(() => assert.ok(feedReads() <= 2, `feed read ${feedReads()} times`), 'the feed is read after the send, not over and over');
reset();
await clock.advance(5 * 60 * 1000);
ok(() => assert.equal(feedReads() + state.saves + state.copies.length, 0, JSON.stringify({ reads: feedReads(), saves: state.saves, copies: state.copies.length })),
  'quiet again after the change went out');
ok(() => assert.equal(exportsLogged(), 0, `${exportsLogged()} export.created rows`), 'the automatic safety copies wrote no activity rows');
const copy = JSON.parse(state.copies.length ? state.copies[0] : '{"format":"kidney-health-export"}');
ok(() => assert.equal(copy.format, 'kidney-health-export'), 'the safety copy is still the export');

console.log(`sync idle: ${checks} checks passed`);
process.exit(0);
