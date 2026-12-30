// Stand-ins for iCloud and for the devices that share it, for icloud_sync.mjs and icloud_kitchen.mjs: cloud() answers as CloudSync.swift
// does for CloudKit, and each device() is a page of its own with its own storage.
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
export const plain = (v) => JSON.parse(JSON.stringify(v));
const pad = (n) => String(n).padStart(2, '0');
const d0 = new Date(); d0.setDate(d0.getDate() - 1);
export const D = `${d0.getFullYear()}-${pad(d0.getMonth() + 1)}-${pad(d0.getDate())}`;
// The app's own list of the fields that may go (CloudRules.swift): a save it would refuse fails the test here too.
const RULES = readFileSync(join(ROOT, 'ios/KidneyHealthCore/Sources/KidneyHealthCore/CloudRules.swift'), 'utf8');
const FIELDS = Object.fromEntries([...RULES.matchAll(/^ {8}"([a-z]+)": (?:\[([^\]]*)\]|foodFields),$/gm)]
  .map((m) => [m[1], new Set([...(m[2] || /foodFields: Set<String> = \[([^\]]*)\]/.exec(RULES)[1]).matchAll(/"([a-z_]+)"/g)].map((x) => x[1]))]));
function allowed(ch) {
  const kind = ch.name.split('-')[0];
  if (ch.data == null || kind === 'settings') return;
  assert.ok(FIELDS[kind], `the app sends no ${kind}`);
  assert.ok(Buffer.byteLength(ch.data) <= 200 * 1024, 'no record over 200 KB');
  const { v, row, foods, ...more } = JSON.parse(ch.data);
  assert.deepEqual([v, Array.isArray(foods), more], [1, true, {}]);
  for (const [k, r] of [[kind, row], ...foods.map((f) => ['food', f.food])]) for (const key of Object.keys(r)) assert.ok(FIELDS[k].has(key), `the app refuses ${k}.${key}`);
}

// CloudKit as CloudSync.swift answers for it: one zone of records with versions, a change log, and conditional saves.
export function cloud() {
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
        allowed(ch);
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
export async function device(c, opts = {}) {
  const db = opts.db || createFakeIndexedDB();
  const KH = loadDemo({ navigator: { userAgent: 'node', onLine: true, storage: {} }, globals: { KDL_PREVIEW: true, KDL_DEVICE: true } });
  KH.mock.instance = new KH.mock.MockApi({ foodsData: JSON.parse(FOODS), seed: !!opts.seed });
  KH.mock.local._useIndexedDB(db.page(new KH.constructor.constructor(`return ${CLONE_SRC}`)()));
  await KH.mock.local.boot();
  const p = { KH, db, api: KH.mock.instance, I: KH.mock.icloud };
  const global = new KH.constructor.constructor('return globalThis')();
  p.global = global;
  const own = new KH.constructor.constructor('t', 'return JSON.parse(t)'); // answers are objects of the page, as WebKit makes them
  p.own = (v) => own(JSON.stringify(v));
  global.webkit = { messageHandlers: { bridge: { postMessage: async (req) => own(JSON.stringify(c.handle(plain(req), p))) } } };
  p.kept = opts.kept || new Map(); // the page's own storage
  global.localStorage = { getItem: (k) => (p.kept.has(k) ? p.kept.get(k) : null), setItem: (k, v) => { p.kept.set(k, String(v)); }, removeItem: (k) => { p.kept.delete(k); } };
  if (opts.on) await p.I.turnOn();
  p.sync = () => p.I.run({ force: true });
  return p;
}
