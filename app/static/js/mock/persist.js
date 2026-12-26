/* Kidney Diet Log — demo only: "Keep my data in this browser" (ARCHITECTURE.md "Keep my data in this browser").

   The Pages demo answers every /api call from an in-page copy of the server (js/mock/*) that lives in memory. This file lets a
   person choose, once and on purpose, to keep that copy in this browser's IndexedDB so the demo works as a small log with no
   server: the whole state of the demo API is saved after each write that went through (debounced), and read back at the next
   start. Nothing is sent anywhere. It is OFF unless the person turned it on in the sheet js/views/demo_local.js opens, and it
   is only reachable in the demo build (window.KDL_PREVIEW): `allowed()` is false in the installed app, which therefore never
   opens a database from here (tests/test_demo_local_ui.py, tests/js/demo_local_storage.mjs).

   Stored record (one key, "current", in the object store "state" of the database "kdl-demo-local"):
       { format: "kidney-health-demo-local", schema: 1, rev, savedAt, foodsVersion, state: {…the demo API's own properties…} }
   A long list (more than PARTS_FROM rows of one of PARTS, such as years of log entries) is kept beside it in parts of PART_ROWS
   rows, under the keys "<name>#0", "<name>#1", …, and left out of `state`; the record is then schema 2 and says how many parts
   each list has: `parts: { _entries: 55 }`. A save writes only the parts whose rows changed (compared with a copy of what was
   stored), so a change in a large log does not write the whole log again. The record and its parts are written and read in one
   transaction. A page that knows only schema 1 does not load a schema 2 copy and does not overwrite it.
   * `schema` is the shape of `state`. A copy with a NEWER schema than this file knows is never loaded and never overwritten
     (the sheet says why); an unreadable one is treated the same. Change the shape of the demo's state in a way an old copy
     cannot satisfy → bump SCHEMA and add the step to `migrate()`. Properties the mock creates lazily need no step.
   * `rev` counts the saves. A save only goes through when the stored rev is the one this page loaded or wrote last, inside one
     transaction: a second tab that changed the data first makes this page stop saving (and say so) instead of overwriting it.
   Every IndexedDB call is inside try/catch and rejects with a plain sentence; where IndexedDB is missing or refuses (private
   browsing, blocked site data, a sandboxed frame) the demo stays in memory and the sheet says so. A database is created only when
   the person turns the mode on; starting the demo only looks for an existing one and never leaves an empty one behind.

   No network, no storage but IndexedDB (and navigator.storage.persist() for the "keep it" request), no DOM. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;

  const DB_NAME = 'kdl-demo-local';
  const DB_VERSION = 1;
  const STORE = 'state';
  const KEY = 'current';
  const FORMAT = 'kidney-health-demo-local';
  const SCHEMA = 2;
  // Lists kept in parts once they are long (schema 2). Their rows are plain data and nothing else in the state points at them.
  const PARTS = ['_entries', '_readings', '_weights', '_labs', '_symptoms'];
  const PARTS_FROM = 1000;
  const PART_ROWS = 500;
  const partKey = (name, i) => `${name}#${i}`;
  const SAVE_DELAY_MS = 1500;
  // Derived caches of the demo API, rebuilt on demand: never saved.
  const TRANSIENT = new Set(['_guidanceVectors']);

  const st = {
    on: false, // the mode is on: a copy is stored and every write is saved
    blocked: null, // { code: 'newer' | 'unreadable', message }: a stored copy this page will not load, change or delete
    unavailable: null, // why IndexedDB cannot be used here, once something tried
    persisted: null, // navigator.storage.persist(): true granted, false not granted, null unknown
    savedAt: null, // ISO time of the last save (or of the copy loaded)
    changedAt: null, // ISO time of the last save that held a change to the person's data (not only sync bookkeeping)
    rev: 0,
    saving: false,
    error: null, // the last save failed: a sentence for the person (the copy on disk is the one before)
    conflict: false, // another tab changed the stored copy: this page no longer saves
  };
  const listeners = new Set();
  let override; // tests: a stand-in for window.indexedDB (undefined → the page's own)
  let timer = null;
  let dirty = false;
  let changed = false; // the waiting save holds a change to the person's data, not only the sync's own bookkeeping

  const emit = () => { for (const fn of [...listeners]) { try { fn(status()); } catch (e) { /* a view that threw must not stop a save */ } } };
  function status() {
    return { on: st.on, blocked: st.blocked, unavailable: st.unavailable, persisted: st.persisted, savedAt: st.savedAt, changedAt: st.changedAt,
      saving: st.saving, error: st.error, conflict: st.conflict, allowed: allowed() };
  }
  // The demo build only (scripts/build_preview.py --pages / the self-contained preview set window.KDL_PREVIEW). The installed app,
  // and a development server's ?mock=1 page, never use this.
  function allowed() { return !!(KH.flags && KH.flags.PREVIEW === true && M.instance); }
  // Device mode (design note 38): the app inside the iPhone app keeps its data from the first start, with no question, and hands
  // a copy of the export to the app after a save that changed the person's data (the safety copy in the Files app). A save of
  // the sync's own bookkeeping alone (a cursor, when it last ran) makes no copy. The copy is the export's document, built here
  // without the GET /api/me/export.json route: the person's activity lists the exports they made, not this automatic copy, as the
  // server's own automatic copies are not listed there either. It is compact JSON (no indentation): the same document, which
  // imports back the same way, at about two thirds of the size.
  // With years of data the copy takes a moment to build, so it is not made after every save then: a copy that took longer than
  // COPY_QUICK_MS (before the first one is timed: a log of more than COPY_LARGE_ENTRIES entries) makes the next one wait
  // COPY_WAIT_MS after the change, so several changes share one copy. Whatever is waiting is copied at once when the app goes to
  // the background (the page is hidden), before the save. The data itself is saved in this browser after every change as before.
  const COPY_QUICK_MS = 100;
  const COPY_LARGE_ENTRIES = 3000;
  const COPY_WAIT_MS = 3 * 60 * 1000;
  let changeSeq = 0; // counts the changes of the person's data in this page
  let copiedSeq = 0; // the changes the last safety copy holds
  let copyTimer = null;
  let copyMs = null; // how long the last safety copy took in this page
  function device() { return !!(KH.flags && KH.flags.DEVICE === true); }
  const clock = () => (typeof performance !== 'undefined' && performance && typeof performance.now === 'function' ? performance.now() : Date.now());
  function safetyCopy() {
    if (copyTimer) { clearTimeout(copyTimer); copyTimer = null; }
    if (!device()) return;
    let handler = null;
    try { handler = window.webkit.messageHandlers.safetyCopy; } catch (e) { return; } // outside the iPhone app there is no one to tell
    if (!handler) return;
    const api = M.instance;
    if (!api || typeof api._exportDocument !== 'function') return;
    const seq = changeSeq;
    try {
      const t = clock();
      const text = `${JSON.stringify(api._exportDocument())}\n`;
      copyMs = clock() - t;
      handler.postMessage(text);
      copiedSeq = Math.max(copiedSeq, seq);
    } catch (e) { /* the next save tries again */ }
  }
  // After a save that holds a change: the copy now (a small log) or once the wait is over (a large one).
  function planCopy() {
    if (!device() || copiedSeq >= changeSeq || copyTimer) return;
    const api = M.instance;
    const quick = copyMs != null ? copyMs < COPY_QUICK_MS : !(api && Array.isArray(api._entries) && api._entries.length > COPY_LARGE_ENTRIES);
    if (quick) { safetyCopy(); return; }
    copyTimer = setTimeout(() => { copyTimer = null; if (copiedSeq < changeSeq) safetyCopy(); }, COPY_WAIT_MS);
  }

  function factory() {
    if (override !== undefined) return override;
    try { return window.indexedDB || null; } catch (e) { return null; } // a sandboxed frame throws on the property itself
  }
  const NO_STORAGE = 'This browser does not let this page store data (private browsing, blocked site data, or a frame without storage). The demo stays in memory: nothing is saved.';
  function problem(e, fallback = NO_STORAGE) {
    const name = e && e.name;
    if (name === 'QuotaExceededError') return 'This browser has no room left to save. Export your data, free some space, then try again.';
    if (name === 'SecurityError' || name === 'InvalidStateError' || name === 'NotAllowedError') return NO_STORAGE;
    return e && e.userMessage ? e.userMessage : fallback;
  }
  const unavailableError = (message) => Object.assign(new Error(message), { name: 'Unavailable', userMessage: message });

  function result(req) {
    return new Promise((resolve, reject) => { req.onsuccess = () => resolve(req.result); req.onerror = () => reject(req.error); });
  }
  // Opens the database. create: false never leaves one behind: an upgrade means there was none, so it is aborted and null answers.
  function openDb({ create }) {
    return new Promise((resolve, reject) => {
      const f = factory();
      if (!f) { reject(unavailableError(NO_STORAGE)); return; }
      let req;
      let none = false;
      try { req = f.open(DB_NAME, DB_VERSION); } catch (e) { reject(e); return; }
      req.onupgradeneeded = () => {
        if (create) { try { req.result.createObjectStore(STORE); } catch (e) { reject(e); } return; }
        none = true;
        try { req.transaction.abort(); } catch (e) { /* the open fails next */ }
      };
      req.onsuccess = () => {
        const db = req.result;
        db.onversionchange = () => { try { db.close(); } catch (e) { /* already closed */ } }; // never hold up another tab's delete
        resolve(db);
      };
      req.onerror = (ev) => {
        if (ev && typeof ev.preventDefault === 'function') ev.preventDefault();
        if (none) resolve(null); else reject(req.error || unavailableError(NO_STORAGE));
      };
      req.onblocked = () => { /* waits for the other tab to let go */ };
    });
  }
  // The stored record with its parts put back into `state` (schema 2), in one transaction. A part that is missing or not a list
  // makes the record unreadable (classify), so it is neither loaded nor overwritten. What the parts hold is learnt after the start
  // (learnStored), off the way of the first screen.
  async function readRecord() {
    const db = await openDb({ create: false });
    if (!db) return null;
    try {
      const got = await new Promise((resolve, reject) => {
        let tx;
        try { tx = db.transaction(STORE, 'readonly'); } catch (e) { reject(e); return; }
        const os = tx.objectStore(STORE);
        const out = { value: undefined, pieces: new Map() };
        const getReq = os.get(KEY);
        getReq.onsuccess = () => {
          out.value = getReq.result;
          const lists = out.value && typeof out.value === 'object' ? out.value.parts : null;
          if (!lists || typeof lists !== 'object') return;
          for (const name of Object.keys(lists)) {
            const n = lists[name];
            if (!PARTS.includes(name) || !Number.isInteger(n) || n < 0 || n > 100000) { out.bad = true; return; }
            for (let i = 0; i < n; i++) {
              const key = partKey(name, i);
              const req = os.get(key);
              req.onsuccess = () => out.pieces.set(key, req.result);
            }
          }
        };
        tx.oncomplete = () => resolve(out);
        tx.onabort = () => reject(tx.error || unavailableError(NO_STORAGE));
        tx.onerror = () => { /* onabort follows */ };
      });
      const value = got.value;
      if (value === undefined) return null;
      const lists = value && typeof value === 'object' ? value.parts : null;
      forgetStored();
      if (lists == null) return value;
      if (got.bad || typeof lists !== 'object' || !value.state || typeof value.state !== 'object') return { ...value, state: null };
      const state = { ...value.state };
      for (const name of Object.keys(lists)) {
        const pieces = Array.from({ length: lists[name] }, (_, i) => got.pieces.get(partKey(name, i)));
        if (pieces.some((rows) => !Array.isArray(rows))) return { ...value, state: null };
        state[name] = [].concat(...pieces);
      }
      return { ...value, state };
    } finally { try { db.close(); } catch (e) { /* ignore */ } }
  }

  // ---- parts (schema 2) ----
  const stored = new Map(); // part key → a copy of the rows as stored, to tell which parts a save must write (none known: write it)
  let storedGen = 0; // counts the writes, so a read that crossed one is not taken for what is stored
  function forgetStored() { stored.clear(); storedGen += 1; }
  // After the start: read the parts again, a few at a time, as the copy to compare with (what IndexedDB hands back is already a
  // copy). It starts LEARN_AFTER_MS after the start, out of the way of the first screen, or at once when a save comes first (the
  // save waits for it). A chunk read while a save went through is dropped; a part not known is written whole by the next save.
  const LEARN_AFTER_MS = 2000;
  let learnFor = null;
  let learning = null;
  function learnNow() {
    if (learnFor && !learning) { const lists = learnFor; learnFor = null; learning = learnStored(lists); }
    return learning;
  }
  async function learnStored(lists) {
    const keys = [];
    for (const name of Object.keys(lists || {})) for (let i = 0; i < lists[name]; i++) keys.push(partKey(name, i));
    if (!keys.length) return;
    let db = null;
    try {
      db = await openDb({ create: false });
      for (let at = 0; db && at < keys.length; at += 8) {
        await new Promise((r) => setTimeout(r, 30));
        const chunk = keys.slice(at, at + 8).filter((k) => !stored.has(k));
        if (!chunk.length) continue;
        const gen = storedGen;
        const got = await new Promise((resolve, reject) => {
          const tx = db.transaction(STORE, 'readonly');
          const os = tx.objectStore(STORE);
          const out = new Map();
          for (const key of chunk) { const req = os.get(key); req.onsuccess = () => out.set(key, req.result); }
          tx.oncomplete = () => resolve(out);
          tx.onabort = () => reject(tx.error);
        });
        if (gen !== storedGen) continue;
        for (const [key, rows] of got) if (Array.isArray(rows) && !stored.has(key)) stored.set(key, rows);
      }
    } catch (e) { /* the next save writes the parts it does not know */ } finally { if (db) { try { db.close(); } catch (e) { /* ignore */ } } }
  }
  const plainObject = (v) => v !== null && typeof v === 'object' && Object.getPrototypeOf(v) === Object.prototype;
  // A copy of plain data (lists, plain objects, numbers, text). Anything else is kept as it is: `same` never finds it equal, so
  // a part that holds one is always written.
  function copyData(v) {
    if (Array.isArray(v)) return v.map(copyData);
    if (plainObject(v)) { const o = {}; for (const k of Object.keys(v)) o[k] = copyData(v[k]); return o; }
    return v;
  }
  function same(a, b) {
    if (a === b) return typeof a !== 'object' || a === null ? true : false; // the same object twice: no copy to compare with
    if (typeof a !== typeof b) return false;
    if (typeof a === 'number') return Number.isNaN(a) && Number.isNaN(b);
    if (Array.isArray(a)) {
      if (!Array.isArray(b) || a.length !== b.length) return false;
      for (let i = 0; i < a.length; i++) if (!same(a[i], b[i])) return false;
      return true;
    }
    if (!plainObject(a) || !plainObject(b)) return false;
    const ka = Object.keys(a), kb = Object.keys(b);
    if (ka.length !== kb.length) return false;
    for (let i = 0; i < ka.length; i++) if (ka[i] !== kb[i] || !same(a[ka[i]], b[ka[i]])) return false;
    return true;
  }
  // What one save writes: the record (schema 2 when a list is long, without that list in `state`) and the parts that changed.
  function splitRecord(record) {
    let state = record.state;
    const lists = {};
    const put = [];
    for (const name of PARTS) {
      const rows = state[name];
      if (!Array.isArray(rows) || rows.length <= PARTS_FROM) continue;
      if (state === record.state) state = { ...record.state };
      delete state[name];
      const n = Math.ceil(rows.length / PART_ROWS);
      lists[name] = n;
      for (let i = 0; i < n; i++) {
        const key = partKey(name, i);
        const slice = rows.slice(i * PART_ROWS, (i + 1) * PART_ROWS);
        const before = stored.get(key);
        if (!before || !same(slice, before)) put.push([key, slice, copyData(slice)]);
      }
    }
    if (!Object.keys(lists).length) return { record, put, lists: null };
    return { record: { ...record, schema: 2, state, parts: lists }, put, lists };
  }

  // What a stored record is to this version of the page.
  function migrate(record) { return record; } // schema 1 is the first: nothing to carry forward yet
  function classify(rec) {
    if (rec == null) return { kind: 'none' };
    const shaped = typeof rec === 'object' && rec.format === FORMAT && Number.isInteger(rec.schema) && rec.schema >= 1
      && rec.state && typeof rec.state === 'object' && !Array.isArray(rec.state);
    if (!shaped) {
      return { kind: 'unreadable', message: 'A copy of data is stored in this browser by this demo, but it cannot be read. It was not loaded and it will not be changed or deleted.' };
    }
    if (rec.schema > SCHEMA) {
      return { kind: 'newer', schema: rec.schema, message: `The copy stored in this browser was saved by a newer version of this demo (format ${rec.schema}; this page reads up to ${SCHEMA}). It was not loaded and it will not be changed or deleted. Open the newer demo to use it.` };
    }
    return { kind: 'ok', record: migrate(rec) };
  }

  function buildRecord(api) {
    const state = {};
    for (const key of Object.keys(api)) if (!TRANSIENT.has(key)) state[key] = api[key];
    return { format: FORMAT, schema: 1, savedAt: new Date().toISOString(), foodsVersion: api.foodsVersion || null, state }; // 2 with parts
  }
  // One transaction: read the stored copy, check it is still the one this page knows, write the next revision.
  // expect: 'none' (turning on: nothing may be there) or the rev this page loaded or wrote last.
  async function writeRecord(whole, expect) {
    const { record, put, lists } = splitRecord(whole);
    const db = await openDb({ create: true });
    try {
      return await new Promise((resolve, reject) => {
        let outcome = null;
        let tx;
        try { tx = db.transaction(STORE, 'readwrite'); } catch (e) { reject(e); return; }
        const os = tx.objectStore(STORE);
        const getReq = os.get(KEY);
        getReq.onsuccess = () => {
          const cur = getReq.result;
          if (cur != null && (typeof cur !== 'object' || cur.format !== FORMAT || !Number.isInteger(cur.schema) || cur.schema > SCHEMA)) {
            outcome = { conflict: 'foreign' }; try { tx.abort(); } catch (e) { /* ignore */ } return;
          }
          const curRev = cur ? (Number.isInteger(cur.rev) ? cur.rev : 0) : 0;
          if ((expect === 'none' && cur != null) || (expect !== 'none' && (cur == null || curRev !== expect))) {
            outcome = { conflict: 'changed' }; try { tx.abort(); } catch (e) { /* ignore */ } return;
          }
          try {
            os.put({ ...record, rev: curRev + 1 }, KEY);
            for (const [key, rows] of put) os.put(rows, key);
            const old = cur && cur.parts && typeof cur.parts === 'object' ? cur.parts : {};
            for (const name of Object.keys(old)) {
              const keep = (lists && lists[name]) || 0;
              for (let i = keep; i < Number(old[name]); i++) os.delete(partKey(name, i));
            }
            outcome = { rev: curRev + 1 };
          } catch (e) { reject(e); try { tx.abort(); } catch (e2) { /* ignore */ } }
        };
        tx.oncomplete = () => {
          if (outcome && !outcome.conflict) { // what is stored now: the parts written, and those left as they were
            storedGen += 1;
            for (const key of [...stored.keys()]) {
              const [name, i] = key.split('#');
              if (!lists || !(Number(i) < (lists[name] || 0))) stored.delete(key);
            }
            for (const [key, , snapshot] of put) stored.set(key, snapshot);
          }
          resolve(outcome || { conflict: 'changed' });
        };
        tx.onabort = () => (outcome && outcome.conflict ? resolve(outcome) : reject(tx.error || unavailableError('The save was cancelled.')));
        tx.onerror = () => { /* onabort follows */ };
      });
    } finally { try { db.close(); } catch (e) { /* ignore */ } }
  }
  function deleteDb() {
    return new Promise((resolve, reject) => {
      const f = factory();
      if (!f) { resolve(); return; }
      let req;
      try { req = f.deleteDatabase(DB_NAME); } catch (e) { reject(e); return; }
      const giveUp = setTimeout(() => reject(unavailableError('Another tab of this demo is still open and holds the stored copy. Close it, then try again.')), 8000);
      req.onsuccess = () => { clearTimeout(giveUp); resolve(); };
      req.onerror = () => { clearTimeout(giveUp); reject(req.error || unavailableError(NO_STORAGE)); };
      req.onblocked = () => { /* the other tab closes its connection on versionchange */ };
    });
  }

  // A browser may ask the person before it answers (Firefox does); the answer is optional, so waiting for it has an end.
  const PERSIST_WAIT_MS = 8000;
  async function askPersistent() {
    try {
      if (typeof navigator === 'undefined' || !navigator.storage) return null;
      if (typeof navigator.storage.persisted === 'function' && await navigator.storage.persisted()) return true;
      if (typeof navigator.storage.persist === 'function') {
        let timer;
        const gaveUp = new Promise((resolve) => { timer = setTimeout(() => resolve(null), PERSIST_WAIT_MS); });
        try { return await Promise.race([navigator.storage.persist().then((granted) => !!granted), gaveUp]); } finally { clearTimeout(timer); }
      }
    } catch (e) { /* the question is optional */ }
    return null;
  }
  async function knowPersistent() {
    try {
      if (typeof navigator !== 'undefined' && navigator.storage && typeof navigator.storage.persisted === 'function') return !!(await navigator.storage.persisted());
    } catch (e) { /* ignore */ }
    return null;
  }

  // ---- saving ----
  function scheduleSave(data = true) {
    if (!st.on || st.conflict) return;
    dirty = true;
    if (data) { changed = true; changeSeq += 1; }
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => { timer = null; flush(); }, SAVE_DELAY_MS);
  }
  // Saves now (also what the debounce calls). Resolves when this page's changes so far are stored (or the save failed: see
  // status().error); never rejects. A save already running is waited for first, then what it did not hold is saved: an answer
  // from here means the rows are stored (window.KHDevice.addBody answers the iPhone app only after it, js/mock/device.js).
  let running = null; // the save in progress
  async function flush() {
    if (timer) { clearTimeout(timer); timer = null; }
    while (running) {
      await running;
      if (timer) { clearTimeout(timer); timer = null; }
    }
    if (!st.on || st.conflict || !M.instance) return status();
    if (!dirty && !st.error) return status();
    const p = save();
    running = p;
    p.then(() => { if (running === p) running = null; });
    return p;
  }
  async function save() {
    st.saving = true;
    if (learnFor || learning) await learnNow();
    dirty = false;
    const withData = changed;
    changed = false;
    st.saving = true; emit();
    try {
      const out = await writeRecord(buildRecord(M.instance), st.rev);
      if (out.conflict) {
        st.conflict = true;
        st.error = 'Another tab changed the data stored in this browser. This page has stopped saving so it cannot overwrite it. Export what you need from here, then reload the page.';
      } else {
        st.rev = out.rev; st.savedAt = new Date().toISOString(); st.error = null;
        if (withData) { st.changedAt = st.savedAt; planCopy(); }
      }
      if (out.conflict) changed = changed || withData;
    } catch (e) {
      st.error = problem(e, 'The data could not be saved in this browser just now. It is still in this page; it will be tried again after the next change.');
      dirty = true;
      changed = changed || withData;
    } finally { st.saving = false; }
    emit();
    if (dirty && !st.error && !st.conflict) scheduleSave(false); // a change made during the save (`changed` says if it was data)
    return status();
  }

  // Replace everything the demo API holds with a stored state (the same object stays the page's instance).
  function applyState(api, state) {
    for (const key of Object.keys(api)) delete api[key];
    Object.assign(api, state);
    if (typeof api._fillClientIds === 'function') api._fillClientIds(); // a log kept before every row had a client_id (note 39 §8.2)
    if (typeof api._separateSources === 'function') api._separateSources(); // foods an older app saved with both sources in them (js/mock/barcode.js)
  }

  // Called once by main.js before the first request, in the demo only.
  async function boot() {
    if (!allowed()) return status();
    try {
      const rec = await readRecord();
      const c = classify(rec);
      if (c.kind === 'ok') {
        applyState(M.instance, c.record.state);
        if (c.record.parts) { learnFor = c.record.parts; setTimeout(learnNow, LEARN_AFTER_MS); }
        st.on = true; st.rev = Number.isInteger(rec.rev) ? rec.rev : 0; st.savedAt = rec.savedAt || null; st.changedAt = st.savedAt;
        st.persisted = await knowPersistent();
      } else if (c.kind !== 'none') st.blocked = { code: c.kind, message: c.message };
      else if (device()) { // the first start on this phone: keep the empty account from now on
        const out = await writeRecord(buildRecord(M.instance), 'none');
        if (!out.conflict) { st.on = true; st.rev = out.rev; st.savedAt = new Date().toISOString(); st.changedAt = st.savedAt; }
        st.persisted = await askPersistent();
      }
    } catch (e) {
      st.unavailable = problem(e); // nothing stored is known; stay in memory and say so when asked
    }
    if (typeof document !== 'undefined' && document && document.addEventListener) {
      try {
        document.addEventListener('visibilitychange', () => {
          if (document.visibilityState !== 'hidden') return;
          if (st.on && !st.conflict && copiedSeq < changeSeq) safetyCopy(); // the app goes to the background: what waits is copied now
          flush();
        });
      } catch (e) { /* no document */ }
    }
    emit();
    return status();
  }

  // The sheet's probe: can this page store anything at all? (Opens without creating.) Sets `unavailable`.
  async function probe() {
    if (!allowed()) { st.unavailable = 'Keeping data in the browser is only offered in the demo.'; return status(); }
    try { await readRecord(); st.unavailable = null; } catch (e) { st.unavailable = problem(e); }
    emit();
    return status();
  }

  // Turn the mode on. fresh: start from an empty account (the person brings their own data) instead of the sample person; the
  // page then reloads (the caller) and starts from what was stored. Resolves { reload } or rejects with an Error holding a sentence.
  async function enable({ fresh = true } = {}) {
    if (!allowed()) throw unavailableError('Keeping data in the browser is only offered in the demo.');
    if (st.blocked) throw unavailableError(st.blocked.message);
    if (st.on) return { reload: false };
    st.persisted = await askPersistent();
    const api = M.instance;
    const source = fresh ? new M.MockApi({ foodsData: M.embeddedFoods ? M.embeddedFoods() : null, seed: false }) : api;
    let out;
    try { out = await writeRecord(buildRecord(source), 'none'); } catch (e) { st.unavailable = problem(e); emit(); throw unavailableError(problem(e)); }
    if (out.conflict) throw unavailableError('A copy is already stored in this browser by another tab of this demo. Reload this page to use it.');
    st.on = true; st.rev = out.rev; st.savedAt = new Date().toISOString(); st.changedAt = st.savedAt; st.error = null; st.unavailable = null; dirty = false;
    changed = false;
    emit();
    return { reload: fresh };
  }

  // Device mode: replace everything with an empty account or the sample data (the setup's "try it first", Settings → This device →
  // Start over). The setup's answer is kept. The caller reloads, and the page starts from what was stored.
  async function restart({ sample = false } = {}) {
    if (!device() || !st.on) throw unavailableError('Starting over is only offered in the iPhone app.');
    if (timer) { clearTimeout(timer); timer = null; }
    for (let waited = 0; st.saving && waited < 3000; waited += 25) await new Promise((r) => setTimeout(r, 25));
    // The safety copy keeps the log as it was: a change it does not hold yet is copied now, and the new start is not copied
    // until the person changes something in it (the next page's first change).
    if (copiedSeq < changeSeq) safetyCopy();
    const fresh = new M.MockApi({ foodsData: M.embeddedFoods ? M.embeddedFoods() : null, seed: sample });
    fresh._deviceSetup = M.instance && M.instance._deviceSetup ? { ...M.instance._deviceSetup } : undefined;
    const out = await writeRecord(buildRecord(fresh), st.rev);
    if (out.conflict) throw unavailableError('The data on this iPhone changed while starting over. Close the app fully and open it again.');
    st.rev = out.rev; st.savedAt = new Date().toISOString(); st.changedAt = st.savedAt; dirty = false; changed = false;
    if (copyTimer) { clearTimeout(copyTimer); copyTimer = null; }
    // Tell the iPhone app (its "phone" message handler, as Settings' "settings"): it starts Apple Health over and offers to remove
    // the keys it keeps.
    try { const phone = window.webkit.messageHandlers.phone; if (phone) phone.postMessage('startOver'); } catch (e) { /* outside the iPhone app */ }
    return { reload: true };
  }

  // Delete the stored copy and go back to the in-memory demo (the caller reloads: the sample demo starts again).
  async function disable() {
    if (timer) { clearTimeout(timer); timer = null; }
    dirty = false; changed = false;
    const wasOn = st.on;
    st.on = false; // no new save starts from here on; one already running is waited for (it could otherwise write after the delete)
    for (let waited = 0; st.saving && waited < 3000; waited += 25) await new Promise((r) => setTimeout(r, 25));
    try { await deleteDb(); } catch (e) { st.on = wasOn; throw unavailableError(problem(e, 'The stored copy could not be deleted just now.')); }
    st.rev = 0; st.savedAt = null; st.changedAt = null; st.error = null; st.conflict = false; st.persisted = null;
    forgetStored();
    emit();
    return { reload: true };
  }

  // A POST that only asks (the import's dry run changes nothing) is not a reason to save.
  // The kitchen scale (js/mock/scale.js) keeps nothing: weighing never writes to the phone's storage.
  const ASKS_ONLY = /^\/api\/(?:me\/import\?(?:[^#]*&)?dry_run=(?:1|true|yes|on|t|y)(?:&|$)|scale(?:\/|$|\?))/i;
  // The sync's own bookkeeping (js/mock/server_sync.js, server_changes.js, server_account.js, icloud_sync.js): saved, but it is no change of the
  // person's data, so it makes no safety copy and does not start another sync. They save with '<path>/data' when it is one.
  const BOOKKEEPING = /^\/api\/device\/(?:server-(?:sync|changes|account)|icloud)$/;
  M.onWrite = (api, method, path) => { if (st.on && api === M.instance && !ASKS_ONLY.test(path)) scheduleSave(!BOOKKEEPING.test(path)); };
  M.local = {
    DB_NAME, STORE, KEY, FORMAT, SCHEMA, SAVE_DELAY_MS,
    allowed, device, on: () => st.on, status, boot, probe, enable, disable, flush, restart,
    subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); },
    // for the tests: a stand-in for window.indexedDB, and the pure parts
    _useIndexedDB(fake) { override = fake; },
    _classify: classify, _buildRecord: buildRecord, _applyState: applyState,
  };
})();
