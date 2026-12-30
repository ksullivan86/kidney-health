/* Kidney Diet Log — device mode only: the same log on a person's own Apple devices through their iCloud, with no server (design
   note 58; ARCHITECTURE.md "Device mode").

   What goes to iCloud: the person's own foods, saved meals and recipes, the food log, the Journal's notes, the settings
   (js/mock/icloud_settings.js), and the pantry, shopping lists, meal prep and prices (js/mock/icloud_kitchen.js, with its own merging). What never does: weight, blood pressure, lab results, symptoms, mood, energy, sleep, the profile,
   targets, and any entry that treated a low. Apple's developer agreement (3.3.3 D) and App
   Review Guideline 5.1.3 forbid keeping health information in iCloud. KINDS and shareable() below are that rule on the page; the
   app checks it again before anything leaves (ios/KidneyHealthCore/Sources/KidneyHealthCore/CloudRules.swift).

   The page owns the rules and the app only carries (ios/KidneyHealth/Services/CloudSync.swift), through its "bridge" handler:
       { kind: 'icloudStatus' }            → { ok, available, account: 'ok' | 'none' | 'off' | 'later', user }
       { kind: 'icloudFetch', cursor }     → { ok, changes: [{ name, version, data } | { name, deleted: true }], next, more }
       { kind: 'icloudSave', changes: [{ name, base, version, data | null }] }
                                           → { ok, results: [{ name, status, version?, data? }] }
       { kind: 'icloudErase' }             → { ok }
   or { error: 'offline' | 'wait' | 'full' | 'account' | 'reset' | 'no_zone' | 'purged' | 'keys_reset' | 'refused' | 'error', retryAfter? }.
   A record's name is "<kind>-<client_id>" (a note's kind is "note"; the kitchen's kinds are their own names), or "settings"; `data` is JSON text { v: 1, row, foods }, which CloudKit encrypts. A save names `base`,
   the version it was made on: null for a new row, 'deleted' to bring back a row this device itself took out. The app saves only
   when iCloud still has that version, else it answers 'conflict' with iCloud's copy, 'gone' (deleted) or 'missing' (never there).
   A delete keeps the record with no data, so every device learns of it.

   Conflicts follow the server sync's rules, with its code (KH.mock.serverChanges.engine): another device's change is never
   overwritten silently, and a row changed on both waits for the person. A paired server does this work itself, so iCloud sync
   rests while one is paired. Off until the person turns it on.

   Saved with the log in `_icloudSync`: the server sync's state (js/mock/server_changes.js) and
       { on, user, cursor, zone, held: { <client_id>: 1 } entries taken out of iCloud because they became a low treatment,
         refused: { <client_id>: { v, w } }, level: the kinds of row this device has read, sending: (js/mock/icloud_kitchen.js) }.  No DOM. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  if (!KH.flags || KH.flags.DEVICE !== true || !M || !M.serverChanges || !M.icloudSettings || !M.icloudKitchen) return;

  const E = M.serverChanges.engine;
  const T = M.icloudSettings;
  const K = M.icloudKitchen;
  const KINDS = ['food', 'meal', 'entry', 'symptom']; // foods first: a meal or an entry names its food
  const NAMED = { food: 'food', meal: 'meal', entry: 'entry', symptom: 'note' }; // of the Journal, only its notes go
  const KIND_OF = Object.fromEntries([...Object.entries(NAMED), ...K.KINDS.map((k) => [k, k])].map(([kind, name]) => [name, kind]));
  const isKitchen = (kind) => K.KINDS.includes(kind);
  const SETTINGS = 'settings';
  const MAX_CHANGES = 100; // CloudRules.maxChanges
  const MAX_DATA = 200 * 1024; // CloudRules.maxData, in bytes
  const MAX_SAVE = 1000 * 1000; // bytes in one save: CloudKit takes 2 MB
  const MAX_SENDS = 20; // requests in one run; the rest follows in a minute
  const MAX_PAGES = 200;
  const SEND_DELAY_MS = 10000;
  const EVERY_MS = 15 * 60 * 1000;
  const ERROR_PAUSE_MS = 5 * 60 * 1000;
  const NAME_RE = /^([a-z]+)-([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$/;
  const VERSION_RE = /^[0-9a-f]{16}$/;
  const isDict = (v) => v != null && typeof v === 'object' && !Array.isArray(v);

  const MESSAGES = {
    done: 'Up to date.',
    offline: 'iCloud could not be reached. Changes wait on this iPhone and are sent later.',
    wait: 'iCloud asked the app to wait. It tries again later.',
    error: 'iCloud could not sync just now. The app tries again later.',
    full: 'Your iCloud storage is full, so nothing more can be sent. Free some space in iPhone Settings → your name → iCloud.',
    unsaved: 'The log could not be saved on this iPhone, so nothing was synced.',
    server: 'A server is paired with this app and keeps your devices in step, so iCloud sync is resting.',
    none: 'Sign in to iCloud in iPhone Settings to use this.',
    off: 'iCloud is not allowed for this app on this iPhone.',
    later: 'iCloud is not ready on this iPhone yet. The app tries again later.',
    newer: 'Another of your devices has a newer version of this app. Update this one to go on syncing.',
    other_account: 'This iPhone is now signed in to another Apple Account, so iCloud sync was turned off. Your log stays on this iPhone.',
    purged: 'The copy in iCloud was deleted, so iCloud sync was turned off. Your log stays on this iPhone.',
    sample: 'This log holds the sample data, so it is not sent to iCloud.',
  };

  const listeners = new Set();
  const emit = () => { for (const fn of [...listeners]) { try { fn(); } catch (e) { /* a view that threw must not stop syncing */ } } };
  let known = null; // the last icloudStatus answer
  let running = false;
  let again = false;
  let timer = null;
  let changedRows = 0;
  let changedSettings = false;

  function blank() { return Object.assign(E.blank(), { on: false, user: null, cursor: '', zone: false, held: {}, refused: {}, settings: T.blank(), level: 0 }); }
  function stateOf(api) {
    if (!isDict(api._icloudSync)) api._icloudSync = blank();
    if (!isDict(api._icloudSync.settings)) api._icloudSync.settings = T.blank();
    return K.open(api._icloudSync);
  }
  const peek = (api) => (api && isDict(api._icloudSync) ? api._icloudSync : blank());
  const iso = (ms = Date.now()) => new Date(ms).toISOString();
  const bytes = (text) => new TextEncoder().encode(text).length;

  async function ask(request) {
    let handler = null;
    try { handler = window.webkit.messageHandlers.bridge; } catch (e) { handler = null; }
    if (!handler) return { error: 'no_app' };
    try {
      const answer = await handler.postMessage(request);
      return isDict(answer) ? answer : { error: 'error' };
    } catch (e) { return { error: 'error' }; }
  }
  async function save(api, data = false) {
    M.onWrite(api, 'PUT', data ? '/api/device/icloud/data' : '/api/device/icloud');
    if (!M.local || !M.local.on()) return false;
    const s = await M.local.flush();
    return !(s && (s.error || s.conflict));
  }
  function setOutcome(st, outcome) {
    if (st.outcome === outcome) return false;
    st.outcome = outcome; st.message = MESSAGES[outcome] || null;
    return true;
  }
  // An answer that ends the run. Turning off keeps the log; only the sync's own notes go.
  function stop(st, res) {
    const code = res.error;
    if (code === 'purged' || code === 'no_zone') { turnedOff(st, 'purged'); return; }
    if (code === 'account') { setOutcome(st, 'later'); return; }
    if (code === 'wait') {
      const secs = Math.min(Math.max(Number(res.retryAfter) || 60, 1), 24 * 3600);
      st.waitUntil = iso(Date.now() + secs * 1000);
      setOutcome(st, 'wait');
      return;
    }
    if (code === 'offline') { setOutcome(st, 'offline'); return; }
    st.waitUntil = iso(Date.now() + ERROR_PAUSE_MS);
    setOutcome(st, code === 'full' ? 'full' : 'error');
  }
  function turnedOff(st, why) {
    Object.assign(st, blank());
    setOutcome(st, why);
  }

  // ---- which rows may go, and how a row looks in iCloud ----
  // An entry that treated a low is health information, so it stays on this device. It is held back whole: without its mark the
  // other device would count it, and could warn about it, like any food.
  // A symptom, mood, energy or sleep in the Journal is health information too; a note is the person's own words.
  const shareable = (kind, row) => KINDS.includes(kind) && !(kind === 'entry' && row.purpose) && !(kind === 'symptom' && row.symptom !== 'note');
  // USDA and Open Food Facts foods are not the person's rows: they travel inside the meals and entries that use them.
  const mine = (kind, row) => kind !== 'food' || row.source === 'custom';

  function foodIn(ctx, id, foods) {
    const food = ctx.api._foodById.get(Number(id));
    if (!food) return null;
    let cid = null;
    if (food.source === 'custom') for (const [c, f] of ctx.idx.food) if (f === food) { cid = c; break; }
    const ref = M.serverSync._foodRef(food, cid, { f: 'server' }); // USDA and Open Food Facts foods by their own number
    if (food.source === 'builtin') return ref;
    if (ref.client_id === null) return null;
    if (!foods.some((x) => JSON.stringify(x.ref) === JSON.stringify(ref))) foods.push({ ref, food: foodRow(ctx, food) });
    return ref;
  }
  function foodRow(ctx, food) {
    const v = ctx.api._foodView(food);
    const out = {};
    for (const k of ['name', 'brand', 'category', 'source', 'fdc_id', 'serving_desc', 'serving_g', 'nutrients', 'flags', 'kidney_notes', 'hidden', 'gtin',
      'source_url', 'source_license', 'ingredients_text']) out[k] = v[k] === undefined ? null : v[k];
    return out;
  }
  // The JSON text of a row, or null when a food it needs is no longer here.
  function pack(ctx, kind, row) {
    const foods = [];
    let out;
    if (kind === 'food') out = foodRow(ctx, row);
    else if (kind === 'symptom') out = { date: row.date, note: row.note || '', created_at: row.created_at || null };
    else if (kind === 'meal') {
      const v = E.viewOf(ctx.api, 'meal', row);
      const items = [];
      for (const it of row.items || []) {
        const food = foodIn(ctx, it.food_id, foods);
        if (!food) return null;
        const full = ctx.api._foodById.get(Number(it.food_id));
        items.push({ food, food_name: full.name, servings: Number(it.servings),
          nutrients: Object.fromEntries(Object.entries(full.nutrients || {}).map(([k, n]) => [k, n == null ? null : n * Number(it.servings)])) });
      }
      out = { name: v.name, note: v.note, meal_hint: v.meal_hint, servings_made: v.servings_made, steps: v.steps, source_url: v.source_url,
        created_at: row.created_at || null, updated_at: row.updated_at || null, items };
    } else {
      const v = E.viewOf(ctx.api, 'entry', row);
      const food = foodIn(ctx, row.food_id, foods);
      if (!food) return null;
      out = { date: v.date, meal: v.meal, food_name: v.food_name, servings: v.servings, grams: v.grams, note: v.note, status: v.status,
        nutrients: v.nutrients, created_at: row.created_at || null, updated_at: row.updated_at || null, food,
        group_id: row.group_id || null, group_name: row.group_name || null };
    }
    return JSON.stringify({ v: 1, row: out, foods });
  }
  // What a record holds: { row, foods }, 'newer' (written by a newer app), or null when it cannot be used.
  function unpack(kind, text) {
    let d = null;
    try { d = JSON.parse(text); } catch (e) { return null; }
    if (!isDict(d)) return null;
    if (Number(d.v) > 1) return 'newer';
    const r = d.row;
    const pos = (n) => typeof n === 'number' && Number.isFinite(n) && n > 0;
    if (!isDict(r)) return null;
    if (kind === 'entry' && !(/^\d{4}-\d{2}-\d{2}$/.test(r.date) && typeof r.meal === 'string' && typeof r.food_name === 'string' && pos(r.servings)
      && isDict(r.food) && isDict(r.nutrients) && !r.purpose)) return null;
    if (kind === 'food' && !(typeof r.name === 'string' && r.name && typeof r.serving_desc === 'string' && pos(r.serving_g) && isDict(r.nutrients))) return null;
    if (kind === 'meal' && !(typeof r.name === 'string' && r.name && Array.isArray(r.items) && r.items.every((it) => isDict(it) && isDict(it.food) && pos(it.servings)))) return null;
    if (kind === SETTINGS && !isDict(r.set)) return null;
    if (isKitchen(kind) && !K.valid(kind, r)) return null;
    if (kind === 'symptom') {
      if (!(/^\d{4}-\d{2}-\d{2}$/.test(r.date) && typeof r.note === 'string')) return null;
      return { row: { date: r.date, symptom: 'note', label: '', severity: 1, note: r.note, created_at: r.created_at || null }, foods: [] };
    }
    return { row: r, foods: Array.isArray(d.foods) ? d.foods : [] };
  }

  function context(api, { assign = true } = {}) {
    const ctx = { api, st: stateOf(api), idx: { ...E.indexOf(api, { assign }), ...K.indexOf(api, { assign }) }, foods: [], changed: 0, icloud: true, low: K.lowsOf(api), names: new Set() };
    ctx.foodIn = (id, foods) => foodIn(ctx, id, foods);
    return ctx;
  }

  // ---- reading ----
  const kindOf = (name) => { if (name === SETTINGS) return SETTINGS; const m = NAME_RE.exec(String(name)); return (m && KIND_OF[m[1]]) || null; };
  function take(ctx, change) {
    const kind = kindOf(change.name);
    if (!kind) return;
    const { st, idx, api } = ctx;
    if (kind === SETTINGS) {
      const got = !change.deleted && VERSION_RE.test(String(change.version)) ? unpack(kind, change.data) : null;
      if (got && got !== 'newer') T.merge(ctx, change.version, got.row);
      else if (got === 'newer') st.settings.ok = T.record(ctx).version; // the next read says which app to update
      else T.sent(ctx, change.deleted ? 'deleted' : change.version, null); // nothing usable there: this device's own replaces it
      return;
    }
    const id = change.name.slice(change.name.indexOf('-') + 1);
    if (isKitchen(kind)) {
      if (change.deleted) { K.take(ctx, { kind, id, deleted: true }); return; }
      const got = VERSION_RE.test(String(change.version)) ? unpack(kind, change.data) : null;
      if (got && got !== 'newer') K.take(ctx, { kind, id, version: change.version, row: got.row, foods: got.foods });
      return;
    }
    const row = idx[kind].get(id);
    if (row && E.present(api, kind, row) && !shareable(kind, row)) { // became a low treatment here: iCloud's copy goes, this one stays
      if (change.deleted) { delete st.rows[kind][id]; st.held[id] = 1; } else st.rows[kind][id] = { b: change.version };
      return;
    }
    if (change.deleted) { E.applyChange(ctx, { kind, id, op: 'delete', version: null }); return; }
    const got = VERSION_RE.test(String(change.version)) ? unpack(kind, change.data) : null;
    if (!got || got === 'newer') return;
    ctx.foods = got.foods;
    delete st.held[id];
    E.applyChange(ctx, { kind, id, op: 'put', version: change.version, row: got.row });
  }
  // Reads everything new, then applies it in one save with the cursor. Foods come first, so a meal finds its food.
  async function receive(ctx) {
    const { api, st } = ctx;
    let cursor = st.level === K.LEVEL ? st.cursor || '' : ''; // from the start once when a new kind of row syncs: the cursor passed them
    let whole = !cursor;
    const all = [];
    for (let page = 0; ; page += 1) {
      if (page >= MAX_PAGES) { stop(st, { error: 'error' }); return false; }
      const res = await ask({ kind: 'icloudFetch', cursor });
      if (res.error === 'reset' && cursor) { cursor = ''; whole = true; all.length = 0; continue; }
      if ((res.error === 'no_zone' || res.error === 'purged') && !st.zone) { whole = true; cursor = ''; all.length = 0; break; } // nothing there yet: this device starts it
      if (res.error === 'keys_reset') { // iCloud lost its keys, and with them the copy: this device sends its log again
        const erased = await ask({ kind: 'icloudErase' });
        if (erased.error) { stop(st, erased); return false; }
        whole = true; cursor = ''; all.length = 0; st.zone = false;
        break;
      }
      if (res.error || !Array.isArray(res.changes)) { stop(st, res.error ? res : { error: 'error' }); return false; }
      st.zone = true; // there is a copy in iCloud: should it be gone later, someone deleted it
      all.push(...res.changes.filter(isDict));
      cursor = typeof res.next === 'string' ? res.next : cursor;
      if (!res.more) break;
    }
    // Settings after foods and meals, which they name. The kitchen's rows last; a list goes only after what became of its items.
    const ALL = [...KINDS, SETTINGS, ...K.KINDS];
    const order = (c) => { const k = kindOf(c.name); return k === 'list' && c.deleted ? ALL.length : ALL.indexOf(k); };
    const latest = [...new Map(all.map((c) => [c.name, c])).values()].sort((a, b) => order(a) - order(b));
    for (const c of latest) {
      const kind = kindOf(c.name);
      if (kind && !c.deleted && unpack(kind, c.data) === 'newer') { setOutcome(st, 'newer'); return false; } // read again after the update
    }
    ctx.names = new Set(latest.map((c) => c.name));
    ctx.low = K.lowsOf(ctx.api);
    for (const c of latest) take(ctx, c);
    K.finish(ctx);
    if (whole) { // a row iCloud never heard of is sent again; its absence never deletes it here
      const seen = new Set(latest.map((c) => c.name));
      for (const kind of [...KINDS, ...K.KINDS]) for (const id of Object.keys(st.rows[kind])) if (!seen.has(`${NAMED[kind] || kind}-${id}`)) delete st.rows[kind][id];
      if (!seen.has(SETTINGS)) T.sent(ctx, null, null);
    }
    st.cursor = cursor;
    st.level = K.LEVEL;
    return true;
  }

  // ---- sending ----
  function waiting(ctx) {
    const { api, st, idx } = ctx;
    const out = [];
    for (const kind of KINDS) {
      for (const [id, row] of idx[kind]) {
        if (E.itemOf(st, kind, id) || !mine(kind, row) || !shareable(kind, row) || !E.present(api, kind, row)) continue;
        const rs = st.rows[kind][id] || null;
        const version = E.versionOf(api, kind, row);
        if (!version || (rs && version === (rs.l || rs.b)) || (st.refused[id] && st.refused[id].v === version)) continue;
        out.push({ kind, id, row, base: rs ? rs.b : st.held[id] ? 'deleted' : null, version });
      }
      for (const [id, rs] of Object.entries(st.rows[kind])) {
        const row = idx[kind].get(id);
        if (E.itemOf(st, kind, id) || (row && E.present(api, kind, row) && shareable(kind, row))) continue;
        out.push({ kind, id, row: null, base: rs.b, version: null });
      }
    }
    return [...out, ...K.waiting(ctx)];
  }
  function answered(ctx, w, r) {
    const { api, st, idx } = ctx;
    const { kind, id } = w;
    if (kind === SETTINGS) {
      if (r.status === 'done') T.sent(ctx, w.version);
      else if (r.status === 'conflict') take(ctx, r); // merged; the next round sends the result
      else if (r.status === 'refused') st.settings.ok = w.version; // not again until something changes
      else T.sent(ctx, r.status === 'gone' ? 'deleted' : null, null);
      return;
    }
    if (isKitchen(kind)) {
      if (!K.answered(ctx, w, r)) take(ctx, r.status === 'gone' ? { name: r.name, deleted: true } : r);
      return;
    }
    const local = idx[kind].get(id);
    if (r.status === 'refused') { if (w.version) st.refused[id] = { v: w.version, w: 'iCloud did not take it.' }; else delete st.rows[kind][id]; return; }
    if (r.status === 'missing') { delete st.rows[kind][id]; delete st.held[id]; return; }
    if (r.status === 'done' || (r.status === 'gone' && !w.version)) {
      delete st.refused[id]; delete st.held[id];
      if (w.version) { st.rows[kind][id] = { b: w.version }; return; }
      delete st.rows[kind][id];
      if (local && E.present(api, kind, local)) st.held[id] = 1; else if (local) E.removeRow(ctx, kind, id);
      return;
    }
    if (r.status === 'gone') { take(ctx, { name: r.name, deleted: true }); return; }
    if (r.status === 'conflict') take(ctx, r); // the rules of reading: a card, or the same change on both
  }
  async function send(ctx) {
    const { api, st } = ctx;
    for (let n = 0; n < MAX_SENDS; n += 1) {
      const batch = [];
      let size = 0;
      if (T.waiting(ctx)) {
        const { base, version, row } = T.record(ctx);
        const data = JSON.stringify({ v: 1, row, foods: [] });
        if (bytes(data) > MAX_DATA) st.settings.ok = version; // more marks on foods than fit; the log still syncs
        else batch.push({ kind: SETTINGS, id: null, version, change: { name: SETTINGS, base, version, data } });
      }
      for (const w of waiting(ctx)) {
        if (batch.length >= MAX_CHANGES || size > MAX_SAVE) break;
        const data = !w.version ? null : isKitchen(w.kind) ? K.pack(ctx, w) : pack(ctx, w.kind, w.row);
        if (data) size += bytes(data);
        if (w.version && (!data || bytes(data) > MAX_DATA)) {
          delete st.sending[w.id];
          st.refused[w.id] = { v: w.version, w: data ? 'It is too large for iCloud.' : 'A food in it is no longer on this iPhone.' };
          ctx.changed += 1;
          continue;
        }
        batch.push({ ...w, change: { name: `${NAMED[w.kind] || w.kind}-${w.id}`, base: w.base, version: w.version, data } });
      }
      if (!batch.length) return true;
      // What is on its way is noted first: an answer that is never heard must not make a bowl count twice.
      if (batch.some((w) => w.version && isKitchen(w.kind)) && !(await save(api))) { setOutcome(st, 'unsaved'); return false; }
      const res = await ask({ kind: 'icloudSave', changes: batch.map((w) => w.change) });
      if (res.error || !Array.isArray(res.results)) { stop(st, res.error ? res : { error: 'error' }); return false; }
      st.zone = true;
      const by = new Map(res.results.filter(isDict).map((r) => [r.name, r]));
      let moved = 0;
      for (const w of batch) { const r = by.get(w.change.name); if (r) { answered(ctx, w, r); moved += 1; } }
      if (!moved) { stop(st, { error: 'error' }); return false; }
      if (!(await save(api, ctx.changed > 0))) { setOutcome(st, 'unsaved'); return false; }
      told(ctx);
    }
    soon(60 * 1000);
    return true;
  }
  function told(ctx) {
    if (!ctx.changed) return;
    changedRows += ctx.changed; ctx.changed = 0;
    if (ctx.settings) { changedSettings = true; ctx.settings = false; }
    emit();
  }

  // ---- one run ----
  async function check() {
    const s = await ask({ kind: 'icloudStatus' });
    const before = known && `${known.available}|${known.account}`;
    known = s.ok ? { available: s.available === true, account: s.account || 'later', user: typeof s.user === 'string' ? s.user : null }
      : { available: false, account: 'later', user: null };
    if (before !== `${known.available}|${known.account}`) emit();
    return known;
  }
  async function once(force) {
    const api = M.instance;
    if (!api || !M.local || !M.local.on() || !peek(api).on) return;
    const st = stateOf(api);
    if (!force && st.waitUntil && Date.now() < Date.parse(st.waitUntil)) return;
    const was = st.outcome;
    let dirty = !!st.waitUntil;
    st.waitUntil = null;
    const ready = async () => {
      if (api._sample === true) { turnedOff(st, 'sample'); return false; }
      const info = await ask({ kind: 'serverInfo' });
      if (info.error || info.paired) { setOutcome(st, info.paired ? 'server' : 'error'); return false; }
      const k = await check();
      if (!k.available || k.account !== 'ok') { setOutcome(st, ['none', 'off'].includes(k.account) ? k.account : 'later'); return false; }
      if (!k.user) { setOutcome(st, 'later'); return false; }
      if (st.user !== k.user) { turnedOff(st, 'other_account'); return false; } // two people's logs are never mixed
      return true;
    };
    if (await ready()) {
      const ctx = context(api);
      const cursor = st.cursor;
      if (await receive(ctx)) {
        // The cursor alone is not worth a write: it is kept with the next save.
        const first = !st.first;
        st.first = true;
        if ((ctx.changed || first) && !(await save(api, ctx.changed > 0))) { st.cursor = cursor; setOutcome(st, 'unsaved'); told(ctx); return; }
        told(ctx);
        // New IDs must be stored before a row that carries one leaves the device; waiting() below reads them from the marks.
        if ((waiting(ctx).length || T.waiting(ctx)) && !(await save(api))) { setOutcome(st, 'unsaved'); return; }
        if (await send(ctx)) { st.syncedAt = iso(); setOutcome(st, 'done'); }
      }
    }
    if (dirty || st.outcome !== was || st.waitUntil) { dirty = false; await save(api); }
  }
  async function run({ force = false } = {}) {
    if (running) { again = true; return status(); }
    if (!peek(M.instance).on) return status();
    running = true; emit();
    try { await once(force); } catch (e) { setOutcome(stateOf(M.instance), 'error'); } finally { running = false; }
    emit();
    if (again) { again = false; soon(1000); }
    return status();
  }
  function soon(ms = SEND_DELAY_MS) {
    if (!peek(M.instance).on) return;
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => { timer = null; run(); }, ms);
    if (timer && typeof timer.unref === 'function') timer.unref();
  }

  // ---- the person's choices ----
  async function turnOn() {
    const api = M.instance;
    const k = await check();
    const st = stateOf(api);
    if (api._sample === true) setOutcome(st, 'sample');
    else if (!k.available || k.account !== 'ok' || !k.user) setOutcome(st, ['none', 'off'].includes(k.account) ? k.account : 'later');
    else {
      if (st.user !== k.user) Object.assign(st, blank());
      Object.assign(st, { on: true, user: k.user, outcome: null, message: null, waitUntil: null });
      await save(api);
      return run({ force: true });
    }
    await save(api);
    emit();
    return status();
  }
  async function idle() { for (let i = 0; running && i < 1200; i += 1) await new Promise((r) => setTimeout(r, 50)); }
  // Off on this device only. What it knew is kept, so turning it on again goes on from there.
  async function turnOff() {
    const api = M.instance;
    const st = stateOf(api);
    st.on = false;
    if (timer) { clearTimeout(timer); timer = null; }
    await idle();
    Object.assign(st, { on: false, outcome: null, message: null, waitUntil: null });
    await save(api);
    emit();
    return status();
  }
  // Deletes the copy in iCloud. Every device keeps its own log; the others turn iCloud sync off when they next look.
  async function erase() {
    await turnOff();
    const api = M.instance;
    const res = await ask({ kind: 'icloudErase' });
    const st = stateOf(api);
    if (res.ok) Object.assign(st, blank()); else { stop(st, res); st.waitUntil = null; st.on = false; }
    await save(api);
    emit();
    return { ok: !!res.ok, message: res.ok ? null : 'The copy in iCloud could not be deleted just now. Try again when you are online.' };
  }
  async function decide(key, choice) {
    const api = M.instance;
    if (E.settle(context(api), key, choice)) {
      changedRows += 1;
      await save(api, true);
      emit();
      soon(1000);
    }
    return status();
  }
  async function clearNotices() { const api = M.instance; stateOf(api).notices = []; await save(api); emit(); }

  function status() {
    const api = M.instance;
    const st = peek(api);
    const out = { available: !!(known && known.available), on: !!st.on, running, syncedAt: st.syncedAt, outcome: st.outcome, message: st.message, waiting: 0,
      review: st.on ? st.items.length : 0, notices: st.notices.map((n) => n.text), refused: [],
      items: st.items.map((x) => ({ key: x.key, type: x.type, kind: x.kind, op: x.op || null, name: x.name, what: E.WHAT[x.kind],
        server: E.lines(x.kind, x.server), mine: E.lines(x.kind, x.mine) })) };
    if (!api || !st.on) return out;
    try {
      const ctx = context(api, { assign: false });
      out.waiting = waiting(ctx).length + (T.unsent(st) ? 1 : 0);
      for (const kind of KINDS) for (const [id, row] of ctx.idx[kind]) if (st.refused[id]) out.refused.push({ text: E.nameOf(kind, row), why: st.refused[id].w });
      for (const kind of K.KINDS) for (const [id, row] of ctx.idx[kind]) if (st.refused[id]) out.refused.push({ text: row.name, why: st.refused[id].w });
    } catch (e) { /* the counts wait for the next draw */ }
    return out;
  }
  function takeSettings() { const yes = changedSettings; changedSettings = false; return yes; }
  function takeChanged() { const n = changedRows; changedRows = 0; return n; }
  function needsReview(kind, id) { const st = peek(M.instance); return !!(id && st.on && st.items.some((x) => x.key === E.keyOf(kind, String(id)))); }

  if (M.local && typeof M.local.subscribe === 'function') {
    let last = null;
    M.local.subscribe((s) => { if (s && s.on && s.changedAt && s.changedAt !== last) { last = s.changedAt; soon(); } });
  }
  try {
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') soon(1000); });
  } catch (e) { /* no document */ }
  try {
    const t = setInterval(() => run(), EVERY_MS);
    if (t && typeof t.unref === 'function') t.unref();
  } catch (e) { /* no timers */ }

  M.icloud = { KINDS, MAX_CHANGES, MAX_DATA, check, run, soon, status, turnOn, turnOff, erase, decide, clearNotices, takeChanged, takeSettings, needsReview,
    handedOver: K.handedOver,
    subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); },
    _waiting: (api) => waiting(context(api)).map(({ kind, id, base, version }) => ({ kind, id, base, version })) };
})();
