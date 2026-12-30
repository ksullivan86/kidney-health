/* Kidney Diet Log — device mode only: the pantry, shopping lists, meal prep and prices for iCloud sync (design note 58, js/mock/icloud_sync.js).

   Kinds: pantry (an item, with its photo and what log entries took from it), list and item (shopping), batch, prep and cook (a pot),
   price, and activity (Feed Me's list of what went in and out of the pantry). A row is named by its `client_id`, made here when it is
   first needed.

   Nobody is asked anything. A row changed on two devices is merged field by field against the copy both knew (`m` below):
   * A field changed on one device takes that change. Changed on both: the later one.
   * How much is left is counted, not chosen. 100 g used on one device and 200 g on the other is 300 g used. What a log entry took is
     kept by the entry, so an entry deleted on two devices puts its food back once. When somebody said how much there is (`counted_at`:
     typed or weighed), the later count wins.
   * A delete wins over a tick or a smaller amount. It loses to a real change, such as a new name or more of it, so nothing a person
     wrote is lost.
   * The same thing added on two devices before they met is one row: a list of the same name, an open item of the same name on one list,
     a pantry item with the same name, place and pack.
   Nothing about a low treatment goes: what it took from the pantry, its container and its line in the activity stay on this device.

   The state is icloud_sync.js's: st.rows[kind][id] = { b: iCloud's version, m: that row, l?: this device's version of it when it differs },
   and st.sending[id] = [{ v, m }], a row sent whose answer was not heard yet. With a paired server these rows are the server's
   (js/mock/pantry.js, server_kitchen.js), and handedOver() says so: rows given to the server are not deletes.  No DOM. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  if (!KH.flags || KH.flags.DEVICE !== true || !M || !M.serverChanges) return;

  const E = M.serverChanges.engine;
  const P = KH.pantry;
  const KINDS = ['pantry', 'list', 'item', 'batch', 'prep', 'cook', 'price', 'activity']; // a list before its items
  const WHAT = { pantry: 'pantry item', list: 'shopping list', item: 'shopping item', batch: 'batch', prep: 'prep', cook: 'pot', price: 'price', activity: 'line' };
  const LEVEL = 1; // raise it when a kind is added: each device then reads iCloud from the start once
  const MAX_TAKES = 300; // log entries remembered for one pantry item; the newest are kept
  const FIRST_LIST = 'My list'; // the list the app makes by itself
  const isDict = (v) => v != null && typeof v === 'object' && !Array.isArray(v);
  const list = (v) => (Array.isArray(v) ? v : []);
  const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
  const str = (v) => (typeof v === 'string' ? v : null);
  const nameKey = (s) => KH.shoppingRules.nameKey(s || '');
  const uidOf = (api) => { try { return api._currentUser().id; } catch (e) { return 1; } };
  function text(v) { // equal whatever the order of an object's fields
    if (Array.isArray(v)) return `[${v.map(text).join(',')}]`;
    if (isDict(v)) return `{${Object.keys(v).sort().filter((k) => v[k] !== undefined).map((k) => `${JSON.stringify(k)}:${text(v[k])}`).join(',')}}`;
    return JSON.stringify(v === undefined ? null : v);
  }
  const same = (a, b) => text(a) === text(b);

  // ---- ids ----
  function shaped(hex) { return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-8${hex.slice(13, 16)}-a${hex.slice(17, 20)}-${hex.slice(20, 32)}`; }
  // The id of a row made from another, the same on every device: two devices that both finish one pot make one batch.
  function derived(id, what) { return shaped(KH.rowVersions.digest(`${what}:${id}`) + KH.rowVersions.digest(`${id}:${what}`)); }
  const idOf = (row) => row.client_id || (row.client_id = M.newClientId());

  // ---- this device's rows ----
  function rowsOf(api, kind) {
    const uid = uidOf(api);
    const mine = (state) => (state ? state.rows.filter((r) => r.user_id === uid) : []);
    if (kind === 'pantry') return api._pantry ? api._pantry.items.filter((r) => r.user_id === uid) : [];
    if (kind === 'activity') return api._pantry ? list(api._pantry.activity).filter((r) => r.user_id === uid) : [];
    if (kind === 'list') return api._shop ? api._shop.lists.filter((l) => l.user_id === uid) : [];
    if (kind === 'item') { const ids = new Set(rowsOf(api, 'list').map((l) => l.id)); return api._shop ? api._shop.items.filter((i) => ids.has(i.list_id)) : []; }
    if (kind === 'batch') return mine(api._batches);
    if (kind === 'prep') return mine(api._preps);
    if (kind === 'cook') return mine(api._cooks);
    return mine(api._prices);
  }
  function indexOf(api, { assign = true } = {}) {
    const out = {};
    for (const kind of KINDS) {
      out[kind] = new Map();
      for (const row of rowsOf(api, kind)) if (assign || row.client_id) out[kind].set(idOf(row), row);
    }
    return out;
  }
  // The entries that treated a low, by client_id.
  const lowsOf = (api) => new Set((api._entries || []).filter((e) => e.purpose).map((e) => e.client_id));
  // Whether a row may leave this device.
  const shareable = (ctx, kind, row) => !(kind === 'activity' && row.entry && ctx.low.has(row.entry));

  function takesOf(ctx, item) { // { <entry's client_id>: grams } taken from one item, without the lows
    const { api } = ctx;
    if (!ctx.takes) {
      ctx.takes = new Map();
      const head = `${uidOf(api)}:`;
      for (const [key, changes] of Object.entries((api._pantry && api._pantry.takes) || {})) {
        const entry = key.startsWith(head) ? key.slice(head.length) : null;
        if (!entry || ctx.low.has(entry)) continue;
        for (const ch of changes) { if (!ctx.takes.has(ch.id)) ctx.takes.set(ch.id, {}); const t = ctx.takes.get(ch.id); t[entry] = grams((t[entry] || 0) + ch.grams); }
      }
    }
    const all = ctx.takes.get(item.id) || {};
    const ids = Object.keys(all);
    if (ids.length <= MAX_TAKES) return all;
    if (!ctx.dates) ctx.dates = new Map(api._entries.map((e) => [e.client_id, e.date]));
    const day = (id) => ctx.dates.get(id) || '';
    return Object.fromEntries(ids.sort((a, b) => (day(a) < day(b) ? 1 : day(a) > day(b) ? -1 : a < b ? -1 : 1)).slice(0, MAX_TAKES).map((id) => [id, all[id]]));
  }
  const grams = (g) => Math.round(g * 10) / 10;

  // ---- a row as it is in iCloud ----
  function recipeOf(ctx, id) {
    if (id == null) return null;
    if (!ctx.recipes) ctx.recipes = new Map([...ctx.idx.meal].map(([cid, m]) => [m.id, cid]));
    return ctx.recipes.get(id) || null;
  }
  function foodFields(ctx, id, foods) {
    if (id == null) return { food: null, food_name: null };
    const food = ctx.api._foodById.get(Number(id));
    return { food: food ? ctx.foodIn(id, foods) : null, food_name: food ? food.name : null };
  }
  function lineFields(ctx, it, foods) { // one food of a batch, prep or pot
    const food = ctx.api._foodById.get(Number(it.food_id));
    const servings = Number(it.servings);
    return { ...foodFields(ctx, it.food_id, foods), servings,
      nutrients: Object.fromEntries(Object.entries((food && food.nutrients) || {}).map(([k, n]) => [k, n == null ? null : n * servings])) };
  }
  const when = (row) => ({ created_at: row.created_at || null, updated_at: row.updated_at || null });
  function record(ctx, kind, row, foods = []) {
    if (kind === 'pantry') {
      return { name: row.name, ...foodFields(ctx, row.food_id, foods), place: row.place, unit: row.unit || 'g', packs: Number(row.packs || 0), pack_g: row.pack_g ?? null,
        open_g: row.open_g ?? null, tare_g: row.tare_g ?? null, best_before: row.best_before || null, barcode: row.barcode || null, weighed_at: row.weighed_at || null,
        counted_at: row.counted_at || null, takes: takesOf(ctx, row), photo: row.photo ? { sha: row.photo.sha, jpeg: row.photo.jpeg } : null, ...when(row) };
    }
    if (kind === 'list') return { name: row.name, position: Number(row.position || 0), ...when(row) };
    if (kind === 'item') {
      const l = ctx.api._shop.lists.find((x) => x.id === row.list_id);
      return { list: l ? idOf(l) : null, name: row.name, amount: row.amount || '', note: row.note || '', ...foodFields(ctx, row.food_id, foods), aisle: row.aisle,
        ticked: !!row.ticked, ticked_at: row.ticked_at || null, cleared_at: row.cleared_at || null, ...when(row) };
    }
    if (kind === 'batch') {
      return { name: row.name, recipe: recipeOf(ctx, row.meal_id), items: row.items.map((it) => lineFields(ctx, it, foods)), total_g: row.total_g, left_g: row.left_g,
        counted_at: row.counted_at || null, ...when(row) };
    }
    if (kind === 'prep') {
      const uses = {};
      for (const u of row.uses) if (!lowUse(ctx, u)) uses[[...u.client_ids].sort().join(' ')] = true;
      return { name: row.name, recipe: recipeOf(ctx, row.meal_id), items: row.items.map((it) => ({ ...lineFields(ctx, it, foods), later: !!it.later })),
        containers: row.containers, gone: row.gone + row.uses.filter((u) => lowUse(ctx, u)).length, meal: row.meal, place: row.place, prep_on: row.prep_on || null,
        best_before: row.best_before || null, made_at: row.made_at || null, uses, ...when(row) };
    }
    if (kind === 'cook') {
      const lines = {};
      row.items.forEach((it, i) => { lines[it.key || (it.key = M.newClientId())] = { ...lineFields(ctx, it, foods), added: it.by != null, at: i }; });
      return { name: row.name, recipe: recipeOf(ctx, row.meal_id), lines, ...when(row) };
    }
    if (kind === 'price') {
      return { ...foodFields(ctx, row.food_id, foods), name: row.name, price_cents: row.price_cents, amount: row.amount ?? null, unit: row.unit || null, store: row.store || null,
        bought_on: row.bought_on, source: row.source };
    }
    const it = ctx.api._pantry.items.find((x) => x.id === row.item_id);
    return { item: it ? idOf(it) : null, name: row.name, kind: row.kind, amount: row.amount ?? null, unit: row.unit || null, why: row.why, meal: row.meal || null,
      entry: row.entry || null, at: row.at };
  }
  const lowUse = (ctx, use) => use.client_ids.some((c) => ctx.low.has(c));

  // What counts as the row's content. The names and numbers of its foods come with the foods, and a stamp is no change, except where
  // an amount is counted: there each change has its own, so two equal bowls eaten on two devices are not taken for one.
  const STAMPED = new Set(['pantry', 'batch', 'prep']);
  function slim(kind, R) {
    const { created_at, updated_at, food_name, ticked_at, ...out } = R; // eslint-disable-line no-unused-vars
    if (STAMPED.has(kind)) out.updated_at = R.updated_at;
    if (out.photo) out.photo = { sha: out.photo.sha };
    const line = ({ food_name: a, nutrients: b, at: c, ...rest }) => rest; // eslint-disable-line no-unused-vars
    if (Array.isArray(out.items)) out.items = out.items.map(line);
    if (isDict(out.lines)) out.lines = Object.fromEntries(Object.entries(out.lines).map(([k, l]) => [k, line(l)]));
    return out;
  }
  const digests = new WeakMap(); // a row's text and its version: most rows have not changed since the last look
  function versionOf(kind, R, row = null) {
    const t = `${kind}:${text(slim(kind, R))}`;
    const had = row && digests.get(row);
    if (had && had[0] === t) return had[1];
    const v = KH.rowVersions.digest(t);
    if (row) digests.set(row, [t, v]);
    return v;
  }

  // ---- reading a record ----
  const day = (v) => v === null || (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v));
  const linesOk = (a) => a.every((it) => isDict(it) && num(it.servings) > 0 && (it.food === null || isDict(it.food)) && typeof it.food_name === 'string');
  const amount = (v) => v === null || num(v) >= 0;
  // Whether the row another device sent can be used here.
  function valid(kind, R) {
    if (!isDict(R)) return false;
    if (kind === 'activity') return typeof R.name === 'string' && typeof R.kind === 'string' && typeof R.why === 'string' && !Number.isNaN(Date.parse(R.at));
    if (!(typeof R.name === 'string' && R.name)) return false;
    if (kind === 'pantry') {
      return P.PLACES.includes(R.place) && P.UNITS.includes(R.unit) && Number.isInteger(R.packs) && R.packs >= 0 && [R.pack_g, R.open_g, R.tare_g].every(amount) && day(R.best_before)
        && isDict(R.takes) && Object.values(R.takes).every((g) => num(g) > 0) && (R.photo === null || (isDict(R.photo) && /^[0-9a-f]+$/.test(R.photo.sha) && typeof R.photo.jpeg === 'string'));
    }
    if (kind === 'list') return num(R.position) !== null;
    if (kind === 'item') return typeof R.list === 'string' && typeof R.amount === 'string' && typeof R.note === 'string' && KH.shoppingRules.AISLES.includes(R.aisle) && typeof R.ticked === 'boolean';
    if (kind === 'batch') return Array.isArray(R.items) && linesOk(R.items) && num(R.total_g) > 0 && num(R.left_g) >= 0;
    if (kind === 'prep') {
      return Array.isArray(R.items) && linesOk(R.items) && Number.isInteger(R.containers) && R.containers > 0 && Number.isInteger(R.gone) && R.gone >= 0
        && KH.rules.MEAL_KEYS.includes(R.meal) && P.PLACES.includes(R.place) && day(R.prep_on) && day(R.best_before) && isDict(R.uses);
    }
    if (kind === 'cook') return isDict(R.lines) && linesOk(Object.values(R.lines));
    return Number.isInteger(R.price_cents) && R.price_cents >= 0 && amount(R.amount) && typeof R.bought_on === 'string';
  }

  // ---- merging: `base` is what both devices knew, or null when they never met on this row ----
  const later = (a, b) => (a || '') > (b || '');
  function pick(base, mine, theirs, mineLater) {
    if (same(mine, theirs)) return theirs;
    if (base !== undefined && same(mine, base)) return theirs;
    if (base !== undefined && same(theirs, base)) return mine;
    return mineLater ? mine : theirs;
  }
  // Maps such as what entries took: each key on its own; gone on one side and untouched on the other is gone.
  function pickEach(base, mine, theirs, mineLater, one = pick) {
    const out = {};
    for (const key of new Set([...Object.keys(theirs), ...Object.keys(mine)])) {
      const b = base ? base[key] : undefined;
      const [m, t] = [mine[key], theirs[key]];
      const v = m !== undefined && t !== undefined ? one(b, m, t, mineLater) : m === undefined ? (b !== undefined && same(b, t) ? undefined : t) : (b !== undefined && same(b, m) ? undefined : m);
      if (v !== undefined) out[key] = v;
    }
    return out;
  }
  const total = (takes) => Object.values(takes).reduce((a, g) => a + g, 0);
  // Pantry stock. `held` is what there would be had no entry taken any: it changes only when somebody adds, counts or cooks.
  function mergeStock(base, mine, theirs, mineLater) {
    const takes = pickEach(base && base.takes, mine.takes, theirs.takes, mineLater);
    const out = (x, extra = {}) => ({ packs: x.packs, open_g: x.open_g, counted_at: x.counted_at, takes, ...extra });
    const newest = mineLater ? mine : theirs;
    if (!base) return { ...out(newest), takes: newest.takes };
    const size = (x) => text([x.pack_g, x.unit]);
    const onHand = (x) => P.onHand(x.packs, x.pack_g, x.open_g);
    const known = [base, mine, theirs].every((x) => onHand(x) !== null) && size(mine) === size(base) && size(theirs) === size(base);
    const counted = (x) => !same(x.counted_at, base.counted_at);
    if (!known) {
      const stock = (x) => ({ packs: x.packs, open_g: x.open_g, counted_at: x.counted_at });
      const s = pick(stock(base), stock(mine), stock(theirs), counted(mine) === counted(theirs) ? mineLater : counted(mine));
      return { ...s, takes };
    }
    const held = (x) => onHand(x) + total(x.takes);
    let from = theirs;
    let target;
    if (counted(mine) || counted(theirs)) { // somebody said how much there is
      from = counted(mine) && (!counted(theirs) || later(mine.counted_at, theirs.counted_at)) ? mine : theirs;
      target = held(from);
      const other = from === mine ? theirs : mine;
      if (!counted(other)) target += held(other) - held(base); // cooked or taken on the other one
    } else target = held(theirs) + held(mine) - held(base);
    const left = grams(Math.max(0, target - total(takes)));
    for (const x of [from, theirs, mine]) if (grams(onHand(x)) === left) return out(x, { counted_at: from.counted_at });
    const diff = grams(left - onHand(from));
    if (diff < 0) { const [ch] = P.take([{ ...from, id: 1 }], -diff).changes; return out({ ...from, packs: ch.packs, open_g: ch.open_g }); }
    const open = grams((from.open_g || 0) + diff);
    const full = from.pack_g ? Math.floor(open / from.pack_g) : 0;
    const rest = grams(open - full * (from.pack_g || 0));
    return out({ ...from, packs: from.packs + full, open_g: rest > 0 ? rest : null });
  }
  function merge(kind, base, mine, theirs) {
    const mineLater = later(mine.updated_at, theirs.updated_at);
    const out = {};
    for (const key of Object.keys(theirs)) out[key] = pick(base ? base[key] : undefined, slimField(key, mine[key]), slimField(key, theirs[key]), mineLater);
    for (const key of ['photo', 'items', 'food_name']) if (key in out) out[key] = same(out[key], slimField(key, theirs[key])) ? theirs[key] : mine[key];
    if ('food' in out) out.food_name = same(out.food, theirs.food) ? theirs.food_name : mine.food_name;
    if ('ticked' in out) out.ticked_at = out.ticked === theirs.ticked ? theirs.ticked_at : mine.ticked_at;
    if (kind === 'pantry') Object.assign(out, mergeStock(base, mine, theirs, mineLater));
    if (kind === 'batch') {
      const counted = (x) => !same(x.counted_at, base.counted_at);
      if (base && !counted(mine) && !counted(theirs)) out.left_g = grams(Math.max(0, Math.min(out.total_g, theirs.left_g + mine.left_g - base.left_g)));
      else { const from = base ? (counted(mine) && (!counted(theirs) || later(mine.counted_at, theirs.counted_at)) ? mine : theirs) : mineLater ? mine : theirs; out.left_g = Math.min(out.total_g, from.left_g); out.counted_at = from.counted_at; }
    }
    if (kind === 'prep') {
      out.uses = pickEach(base && base.uses, mine.uses, theirs.uses, mineLater);
      if (base) out.gone = Math.max(0, theirs.gone + mine.gone - base.gone);
      out.gone = Math.min(out.gone, out.containers); // a planned one may be thrown out: the page then says more are planned than left
    }
    if (kind === 'cook') {
      const bare = ({ food_name, nutrients, at, ...l }) => l; // eslint-disable-line no-unused-vars
      const both = pickEach(base && base.lines, Object.fromEntries(Object.entries(mine.lines).map(([k, l]) => [k, bare(l)])),
        Object.fromEntries(Object.entries(theirs.lines).map(([k, l]) => [k, bare(l)])), mineLater,
        (b, m, t, ml) => ({ food: t.food, servings: pick(b && b.servings, m.servings, t.servings, ml), added: pick(b && b.added, m.added, t.added, ml) }));
      out.lines = Object.fromEntries(Object.entries(both).map(([k, l]) => [k, { ...(theirs.lines[k] || mine.lines[k]), ...l }]));
    }
    out.created_at = theirs.created_at;
    out.updated_at = theirs.updated_at;
    if (STAMPED.has(kind) && versionOf(kind, out) !== versionOf(kind, theirs)) out.updated_at = mineLater ? mine.updated_at : theirs.updated_at;
    return out;
  }
  const slimField = (key, v) => (key === 'photo' ? v && { sha: v.sha } : key === 'items' ? slim('batch', { items: v }).items : v);

  // Whether what changed since `base` is something a person wrote, which a delete elsewhere must not lose.
  const WRITTEN = { pantry: ['name', 'place', 'unit', 'pack_g', 'tare_g', 'best_before', 'barcode', 'photo'], list: ['name'], item: ['name', 'amount', 'note', 'aisle', 'list'],
    batch: ['name', 'total_g'], prep: ['name', 'items', 'meal', 'place', 'prep_on', 'best_before'], cook: [], price: [], activity: [] };
  function written(kind, base, R) {
    if (!base) return true;
    if (WRITTEN[kind].some((k) => !same(slimField(k, R[k]), base[k]))) return true;
    if (kind === 'prep') return R.containers > base.containers;
    if (kind !== 'pantry') return false;
    const [now, was] = [R, base].map((x) => P.onHand(x.packs, x.pack_g, x.open_g));
    return now === null || was === null ? R.packs > base.packs : now + total(R.takes) > was + total(base.takes);
  }

  // ---- writing a row here ----
  function foodHere(ctx, ref, like) {
    if (!isDict(ref)) return null;
    if (isDict(ref.builtin) && !like) { // of another version of the food list: better no food than one with no numbers
      const b = ref.builtin;
      if (!ctx.api._foods.some((f) => f.source === 'builtin' && ((b.fdc_id != null && f.fdc_id === b.fdc_id) || f.name === b.name))) return null;
    }
    return E.resolveFood(ctx, ref, like || {}).id;
  }
  const lineHere = (ctx, l) => ({ food_id: foodHere(ctx, l.food || {}, l), servings: l.servings });
  const recipeHere = (ctx, cid) => { const m = cid ? ctx.idx.meal.get(cid) : null; return m ? m.id : null; };
  function listHere(ctx, cid) {
    const { api, st, idx } = ctx;
    const have = idx.list.get(cid);
    if (have) return have;
    const known = st.rows.list[cid]; // deleted here, and an item was added to it on the other device: the list stays
    const l = put(ctx, 'list', cid, (known && known.m) || { name: FIRST_LIST, position: 0 }, null);
    if (!known) delete st.rows.list[cid];
    else l.updated_at = api._stamp();
    return l;
  }
  function put(ctx, kind, cid, R, row) {
    const { api } = ctx;
    const made = { client_id: cid, user_id: uidOf(api), created_at: R.created_at || api._stamp(), updated_at: R.updated_at || api._stamp() };
    const into = (rows, next, fields, extra = {}) => { // `next` gives the new row's id
      if (row) { Object.assign(row, fields, { updated_at: made.updated_at }); return row; }
      const r = { id: next(), ...made, ...extra, ...fields };
      rows.push(r);
      ctx.idx[kind].set(cid, r);
      return r;
    };
    ctx.changed += 1;
    if (kind === 'pantry') {
      const st = api._pantryState();
      const r = into(st.items, () => st.nextId++, { name: R.name, food_id: foodHere(ctx, R.food, null), place: R.place, unit: R.unit, packs: R.packs, pack_g: R.pack_g,
        open_g: R.open_g, tare_g: R.tare_g, best_before: R.best_before, barcode: R.barcode }, { link_app: null, link_id: null });
      for (const k of ['weighed_at', 'counted_at']) if (R[k]) r[k] = R[k]; else delete r[k];
      if (R.photo) { if (!r.photo || r.photo.sha !== R.photo.sha) r.photo = { sha: R.photo.sha, jpeg: R.photo.jpeg }; } else delete r.photo;
      putTakes(ctx, r, R.takes);
      return r;
    }
    if (kind === 'list') {
      const st = api._shopState();
      return into(st.lists, () => st.nextList++, { name: R.name, position: R.position });
    }
    if (kind === 'item') {
      const st = api._shopState();
      const l = listHere(ctx, R.list);
      const r = into(st.items, () => st.nextItem++, { list_id: l.id, name: R.name, amount: R.amount, note: R.note, food_id: foodHere(ctx, R.food, null), aisle: R.aisle,
        ticked: R.ticked, ticked_at: R.ticked ? R.ticked_at || made.updated_at : null, cleared_at: R.cleared_at || null }, { added_by: made.user_id });
      delete r.user_id;
      if (l.updated_at < made.updated_at) l.updated_at = made.updated_at;
      return r;
    }
    if (kind === 'batch') {
      const st = api._batchState();
      const r = into(st.rows, () => st.nextId++, { name: R.name, meal_id: recipeHere(ctx, R.recipe), items: R.items.map((l) => lineHere(ctx, l)), total_g: R.total_g, left_g: R.left_g });
      if (R.counted_at) r.counted_at = R.counted_at; else delete r.counted_at;
      return r;
    }
    if (kind === 'prep') {
      const st = api._prepState();
      const held = row ? row.uses.filter((u) => lowUse(ctx, u)) : []; // a low's container stays, and is counted, here only
      const uses = Object.keys(R.uses).map((key) => {
        const ids = key.split(' ');
        const have = row && row.uses.find((u) => [...u.client_ids].sort().join(' ') === key);
        return have || { id: st.nextUse++, client_ids: ids };
      });
      return into(st.rows, () => st.nextId++, { name: R.name, meal_id: recipeHere(ctx, R.recipe), items: R.items.map((l) => ({ ...lineHere(ctx, l), later: !!l.later })),
        containers: R.containers, gone: Math.max(0, R.gone - held.length), meal: R.meal, place: R.place, prep_on: R.prep_on, best_before: R.best_before, made_at: R.made_at || null,
        uses: [...uses, ...held].sort((a, b) => a.id - b.id) });
    }
    if (kind === 'cook') {
      const st = api._cookState();
      const old = new Map((row ? row.items : []).map((it) => [it.key, it]));
      let next = row ? row.next_item : 1;
      const items = Object.entries(R.lines).sort((a, b) => (a[1].at || 0) - (b[1].at || 0) || (a[0] < b[0] ? -1 : 1))
        .map(([key, l]) => ({ id: old.has(key) ? old.get(key).id : next++, key, ...lineHere(ctx, l), by: l.added ? made.user_id : null }));
      return into(st.rows, () => st.nextId++, { name: R.name, meal_id: recipeHere(ctx, R.recipe), items, next_item: next });
    }
    if (kind === 'price') {
      const st = api._priceState();
      const r = into(st.rows, () => st.next++, { food_id: foodHere(ctx, R.food, null), name: R.name, price_cents: R.price_cents, amount: R.amount, unit: R.unit, store: R.store,
        bought_on: R.bought_on, source: R.source });
      delete r.created_at; delete r.updated_at;
      return r;
    }
    const st = api._pantryState();
    if (!Array.isArray(st.activity)) st.activity = [];
    const item = R.item ? ctx.idx.pantry.get(R.item) : null;
    const r = into(st.activity, () => Math.max(0, ...st.activity.map((x) => x.id)) + 1, { item_id: item ? item.id : row ? row.item_id : null, name: R.name, kind: R.kind, amount: R.amount,
      unit: R.unit, why: R.why, meal: R.meal, entry: R.entry, at: R.at });
    delete r.created_at; delete r.updated_at;
    ctx.sortActivity = true;
    return r;
  }
  function putTakes(ctx, item, takes) {
    const st = ctx.api._pantryState();
    const head = `${uidOf(ctx.api)}:`;
    const all = st.takes || {};
    for (const [key, changes] of Object.entries(all)) {
      if (ctx.low.has(key.slice(head.length)) || !changes.some((c) => c.id === item.id)) continue;
      const rest = changes.filter((c) => c.id !== item.id);
      if (rest.length) all[key] = rest; else delete all[key];
    }
    for (const [entry, g] of Object.entries(takes)) (all[head + entry] = all[head + entry] || []).push({ id: item.id, grams: g });
    if (Object.keys(all).length) st.takes = all;
    ctx.takes = null;
  }
  function removeRow(ctx, kind, cid) {
    const { api, idx } = ctx;
    const row = idx[kind].get(cid);
    if (!row) return;
    const lists = { pantry: api._pantry && api._pantry.items, activity: api._pantry && api._pantry.activity, list: api._shop && api._shop.lists, item: api._shop && api._shop.items,
      batch: api._batches && api._batches.rows, prep: api._preps && api._preps.rows, cook: api._cooks && api._cooks.rows, price: api._prices && api._prices.rows };
    const rows = lists[kind] || [];
    const i = rows.indexOf(row);
    if (i >= 0) rows.splice(i, 1);
    if (kind === 'list') for (const [c, it] of [...idx.item]) if (it.list_id === row.id) removeRow(ctx, 'item', c);
    idx[kind].delete(cid);
    ctx.changed += 1;
  }

  // ---- one change from iCloud ----
  const agree = (ctx, kind, id, version, R, row) => {
    const rs = { b: version, m: slim(kind, R) };
    const here = versionOf(kind, record(ctx, kind, row), row);
    if (here !== version) rs.l = here; // a food this device knows by another name, say
    ctx.st.rows[kind][id] = rs;
  };
  const pending = (ctx, kind, id, row) => {
    const rs = ctx.st.rows[kind][id];
    return !rs || versionOf(kind, record(ctx, kind, row), row) !== (rs.l || rs.b);
  };
  // The same thing added on this device before the two met: it takes the other's id.
  function twin(ctx, kind, id, R) {
    const { st, idx, api } = ctx;
    let match = null;
    if (kind === 'list') match = (x) => nameKey(x.name) === nameKey(R.name);
    if (kind === 'item' && !R.ticked && !R.cleared_at) { const l = idx.list.get(R.list); match = (x) => l && x.list_id === l.id && !x.ticked && !x.cleared_at && nameKey(x.name) === nameKey(R.name); }
    if (kind === 'pantry') { const key = (x) => text([nameKey(x.name), x.place, x.unit || 'g', x.pack_g ?? null, x.barcode || null, x.best_before || null]); const k = key(R); match = (x) => key(x) === k; }
    if (!match) return null;
    for (const [cid, row] of idx[kind]) {
      if (st.rows[kind][cid] || st.held[cid] || ctx.names.has(`${kind}-${cid}`) || !match(row)) continue;
      idx[kind].delete(cid); idx[kind].set(id, row);
      delete st.sending[cid];
      row.client_id = id;
      if (kind === 'list') api._shopTouch(row);
      return row;
    }
    return null;
  }
  function take(ctx, change) {
    const { st, idx } = ctx;
    const { kind, id } = change;
    const row = idx[kind].get(id) || null;
    const rs = st.rows[kind][id] || null;
    const sending = list(st.sending[id]).find((s) => s.v === change.version) || null; // iCloud holds what this device sent: that is the base
    if (change.deleted) {
      delete st.sending[id];
      if (st.held[id]) return; // on its way back
      if (row && shareable(ctx, kind, row)) {
        const changed = !rs || pending(ctx, kind, id, row);
        const keeps = kind === 'list' ? [...idx.item].some(([c, it]) => it.list_id === row.id && (st.held[c] || !st.rows.item[c] || (pending(ctx, 'item', c, it) && written('item', st.rows.item[c].m, record(ctx, 'item', it)))))
          : false;
        if (keeps || (rs && changed && written(kind, rs.m, record(ctx, kind, row)))) st.held[id] = 1; // sent again
        else {
          if (kind === 'cook' && changed) notice(ctx, `This pot is no longer there, so your change was dropped: ${row.name}.`);
          removeRow(ctx, kind, id);
        }
      }
      delete st.rows[kind][id];
      return;
    }
    const R = change.row;
    delete st.held[id];
    ctx.foods = change.foods;
    if (!row) {
      if (sending || rs) { // deleted here, and that has not been sent yet
        const base = sending ? sending.m : rs.m;
        delete st.sending[id];
        if ((rs && rs.b === change.version) || !written(kind, base, R)) { st.rows[kind][id] = { b: change.version, m: slim(kind, R) }; return; }
      }
      const other = twin(ctx, kind, id, R);
      if (!other) { agree(ctx, kind, id, change.version, R, put(ctx, kind, id, R, null)); return; }
      join(ctx, kind, id, change, null, other);
      return;
    }
    delete st.sending[id];
    if (rs && rs.b === change.version) return; // nothing new there
    if (!shareable(ctx, kind, row)) { st.rows[kind][id] = { b: change.version, m: slim(kind, R) }; return; } // taken out of iCloud next
    if (!pending(ctx, kind, id, row)) { agree(ctx, kind, id, change.version, R, put(ctx, kind, id, R, row)); return; }
    join(ctx, kind, id, change, sending ? sending.m : rs ? rs.m : null, row);
  }
  function join(ctx, kind, id, change, base, row) {
    const R = change.row;
    const mine = record(ctx, kind, row, []);
    const theirs = { ...R };
    if (versionOf(kind, mine) === change.version) { agree(ctx, kind, id, change.version, R, row); return; }
    const out = merge(kind, base, mine, theirs);
    const equal = versionOf(kind, out) === versionOf(kind, theirs);
    const now = put(ctx, kind, id, out, row);
    if (equal) { agree(ctx, kind, id, change.version, R, now); return; }
    if (STAMPED.has(kind)) now.updated_at = ctx.api._stamp(); // a change of its own
    ctx.st.rows[kind][id] = { b: change.version, m: slim(kind, R) };
  }
  function notice(ctx, words) { ctx.st.notices.push({ text: words, at: new Date().toISOString() }); ctx.changed += 1; }

  // After everything was read: the empty list the app made by itself goes when the person's own lists arrived.
  function finish(ctx) {
    const { api, st, idx } = ctx;
    if (ctx.sortActivity) { // newest last, as this device writes it
      const log = api._pantry.activity;
      log.sort((a, b) => (a.at < b.at ? -1 : a.at > b.at ? 1 : a.id - b.id));
      log.forEach((r, i) => { r.id = i + 1; });
      ctx.sortActivity = false;
    }
    if (!Object.keys(st.rows.list).some((id) => idx.list.has(id))) return;
    for (const [id, l] of [...idx.list]) {
      if (st.rows.list[id] || st.held[id] || st.sending[id] || l.name !== FIRST_LIST || api._shop.items.some((i) => i.list_id === l.id)) continue;
      removeRow(ctx, 'list', id);
    }
  }

  // ---- what waits to be sent ----
  function waiting(ctx) {
    const { st, idx } = ctx;
    const out = [];
    for (const kind of KINDS) {
      for (const [id, row] of idx[kind]) {
        if (!shareable(ctx, kind, row)) continue;
        const rs = st.rows[kind][id] || null;
        const version = versionOf(kind, record(ctx, kind, row), row);
        if ((rs && version === (rs.l || rs.b)) || (st.refused[id] && st.refused[id].v === version)) continue;
        out.push({ kind, id, row, base: rs ? rs.b : st.held[id] ? 'deleted' : null, version });
      }
      for (const [id, rs] of Object.entries(st.rows[kind])) {
        const row = idx[kind].get(id);
        if (!row || !shareable(ctx, kind, row)) out.push({ kind, id, row: null, base: rs.b, version: null });
      }
    }
    return out;
  }
  // The JSON text to send, and a note of it until iCloud answers.
  function pack(ctx, w) {
    const foods = [];
    const R = record(ctx, w.kind, w.row, foods);
    const was = list(ctx.st.sending[w.id]).filter((s) => s.v !== w.version);
    ctx.st.sending[w.id] = [...was, { v: w.version, m: slim(w.kind, R) }].slice(-3);
    return JSON.stringify({ v: 1, row: R, foods });
  }
  function answered(ctx, w, r) {
    const { st } = ctx;
    const { kind, id } = w;
    const sent = list(st.sending[id]).find((s) => s.v === w.version);
    if (r.status === 'conflict') return false; // read like any change, with `sending` as it was: this copy never got there
    delete st.sending[id];
    if (r.status === 'refused') { if (w.version) st.refused[id] = { v: w.version, w: 'iCloud did not take it.' }; else delete st.rows[kind][id]; return true; }
    if (r.status === 'missing') { delete st.rows[kind][id]; delete st.held[id]; return true; }
    if (r.status === 'gone' && w.version) return false;
    delete st.refused[id]; delete st.held[id];
    if (w.version) st.rows[kind][id] = { b: w.version, m: sent.m }; else delete st.rows[kind][id];
    return true;
  }

  function open(st) { // the state's own parts for these kinds
    if (!isDict(st.rows)) st.rows = {};
    for (const kind of KINDS) if (!isDict(st.rows[kind])) st.rows[kind] = {};
    if (!isDict(st.sending)) st.sending = {};
    return st;
  }
  // The rows went to the paired server, which keeps them now (js/mock/pantry.js, server_kitchen.js). They were not deleted: should iCloud
  // sync go on later, this device reads iCloud from the start and takes them back.
  function handedOver(api) {
    const st = api._icloudSync;
    if (!isDict(st)) return;
    open(st);
    for (const kind of KINDS) st.rows[kind] = {};
    st.sending = {};
    st.level = 0;
  }

  M.icloudKitchen = { KINDS, WHAT, LEVEL, indexOf, lowsOf, valid, take, finish, waiting, pack, answered, open, handedOver, derived, idOf, merge };
})();
