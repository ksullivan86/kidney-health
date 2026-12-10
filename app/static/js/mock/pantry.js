/* Kidney Diet Log — demo API: the pantry (twin of app/pantry.py, design note 41).

   GET/POST /api/pantry, PUT/DELETE /api/pantry/{id} and POST /api/pantry/use, with the server's checks and texts, checked by the
   request script in tests/data/pantry_vectors.json. Taking stock out is KH.pantry.take (js/engine/pantry.js). Items live in
   `_pantry` (made on first use), so "Keep my data in this browser" and the iPhone app keep them with the rest of the demo. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  const { route, MockApi, Check, fail, nocaseCompare } = M;
  const P = KH.pantry;

  const MAX_ITEMS = 1000, MAX_GRAMS = 100000, MAX_PACKS = 999, MAX_USE = 200, NAME_MAX = 120;
  const FIELDS = ['name', 'food_id', 'place', 'packs', 'pack_g', 'open_g', 'tare_g', 'best_before', 'barcode'];
  const BARCODE = /^\d{8,14}$/;
  const PLACE_RANK = { cupboard: 0, fridge: 1, freezer: 2 };
  const round1 = (g) => (g == null ? null : P.tenths(g) / 10);

  function itemBody(body) {
    const c = new Check(body);
    c.str('name', { required: true, min: 1, max: NAME_MAX, nullable: false });
    c.num('food_id', { int: true, ge: 1, maxId: true });
    c.choice('place', P.PLACES, { def: 'cupboard' });
    c.num('packs', { int: true, ge: 0, le: MAX_PACKS, def: 0, nullable: false });
    c.num('pack_g', { gt: 0, le: MAX_GRAMS });
    c.num('open_g', { ge: 0, le: MAX_GRAMS });
    c.num('tare_g', { ge: 0, le: MAX_GRAMS });
    c.date('best_before', { required: false });
    if (c.has('barcode')) {
      const v = c.body.barcode;
      if (v == null) c.out.barcode = null;
      else if (typeof v !== 'string') c.err('barcode', 'Input should be a valid string');
      else if (!BARCODE.test(v.trim())) c.err('barcode', "String should match pattern '^\\d{8,14}$'");
      else c.out.barcode = v.trim();
    }
    for (const k of Object.keys(c.body)) if (!FIELDS.includes(k)) c.err(k, 'Extra inputs are not permitted');
    const b = c.done();
    return { name: b.name, food_id: b.food_id ?? null, place: b.place, packs: b.packs ?? 0, pack_g: round1(b.pack_g ?? null),
      open_g: round1(b.open_g ?? null), tare_g: round1(b.tare_g ?? null), best_before: b.best_before ?? null, barcode: b.barcode ?? null };
  }

  Object.assign(MockApi.prototype, {
    _pantryState() { return this._pantry || (this._pantry = { items: [], nextId: 1 }); },
    _pantryMine() { const me = this._currentUser().id; return this._pantryState().items.filter((x) => x.user_id === me); },
    _pantryItem(id) {
      const me = this._currentUser().id;
      const it = this._pantryState().items.find((x) => x.id === Number(id) && x.user_id === me);
      if (!it) fail(404, 'That pantry item was not found.');
      return it;
    },
    _pantryView(it) {
      let foodName = null;
      if (it.food_id != null) { const f = this._food(it.food_id); if (f && this._foodVisible(f)) foodName = f.name; }
      return { id: it.id, name: it.name, food_id: it.food_id, food_name: foodName, place: it.place, packs: it.packs, pack_g: it.pack_g,
        open_g: it.open_g, tare_g: it.tare_g, on_hand_g: P.onHand(it.packs, it.pack_g, it.open_g), best_before: it.best_before,
        barcode: it.barcode, link_app: it.link_app || null, link_id: it.link_id || null, created_at: it.created_at, updated_at: it.updated_at };
    },
    _pantrySorted() {
      return this._pantryMine().sort((a, b) => (PLACE_RANK[a.place] - PLACE_RANK[b.place]) || nocaseCompare(a.name, b.name) || (a.id - b.id));
    },
    _pantryAdd(fields, link = {}) {
      if (this._pantryMine().length >= MAX_ITEMS) fail(409, `The pantry holds at most ${MAX_ITEMS} items. Remove some first.`);
      const st = this._pantryState();
      const now = this._stamp();
      const it = { id: st.nextId++, user_id: this._currentUser().id, ...fields, link_app: link.app || null, link_id: link.id || null,
        created_at: now, updated_at: now };
      st.items.push(it);
      return it;
    },
    // Twin of pantry.use_stock.
    _pantryUse(lines) {
      const rows = this._pantrySorted();
      const byId = new Map(rows.map((r) => [r.id, r]));
      const used = new Map();
      const missing = [], short = [];
      const unknown = new Map();
      const now = this._stamp();
      for (const [foodId, grams] of lines) {
        const mine = rows.filter((r) => r.food_id === foodId);
        if (!mine.length) { if (!missing.includes(foodId)) missing.push(foodId); continue; }
        const result = P.take(mine, grams);
        for (const ch of result.changes) {
          const row = byId.get(ch.id);
          row.packs = ch.packs; row.open_g = ch.open_g; row.updated_at = now;
          if (!used.has(row.id)) used.set(row.id, { id: row.id, name: row.name, food_id: foodId, grams: 0 });
          const slot = used.get(row.id);
          slot.grams = ((P.tenths(slot.grams) || 0) + (P.tenths(ch.taken) || 0)) / 10;
        }
        for (const id of result.unknown) if (!unknown.has(id)) unknown.set(id, { id, name: byId.get(id).name });
        if (result.short_g) short.push({ food_id: foodId, grams: result.short_g });
      }
      for (const slot of used.values()) { const row = byId.get(slot.id); slot.on_hand_g = P.onHand(row.packs, row.pack_g, row.open_g); }
      return { used: [...used.values()], missing, unknown: [...unknown.values()], short, grocy: null }; // the demo has no Grocy
    },
  });

  route('GET', '/api/pantry', function () { return { items: this._pantrySorted().map((it) => this._pantryView(it)) }; });
  route('POST', '/api/pantry', function ({ body }) {
    const fields = itemBody(body);
    if (fields.food_id != null) this._foodOr404(fields.food_id);
    return this._pantryView(this._pantryAdd(fields));
  });
  route('POST', '/api/pantry/use', function ({ body }) {
    const c = new Check(body);
    c.models('items', (ic) => {
      ic.num('food_id', { int: true, ge: 1, maxId: true, required: true, nullable: false });
      ic.num('grams', { gt: 0, le: MAX_GRAMS, required: true, nullable: false });
      for (const k of Object.keys(ic.body)) if (k !== 'food_id' && k !== 'grams') ic.err(k, 'Extra inputs are not permitted');
    }, { minLength: 1 });
    for (const k of Object.keys(c.body)) if (k !== 'items') c.err(k, 'Extra inputs are not permitted');
    const b = c.done();
    if (b.items.length > MAX_USE) fail(400, `items: List should have at most ${MAX_USE} items after validation, not ${b.items.length}`);
    return this._pantryUse(b.items.map((it) => [it.food_id, it.grams]));
  });
  // Links to the person's own Grocy and Tandoor go from the server (app/pantry_links.py): the demo and the iPhone app answer as a
  // server whose admin has not allowed them.
  route('GET', '/api/pantry/links', function () {
    this._currentUser();
    return { enabled: false, can_use: false, private_hosts: false, apps: [], links: [] };
  });
  route('*', /^\/api\/pantry\/links\/.+$/, function () { this._currentUser(); fail(404, 'Not Found'); });
  // Recipes from a recipe app (app/recipe_apps.py, design note 42): the demo has none, so it answers as the server does with the
  // switch off. Make it then shows no "Bring in a recipe" button.
  route('GET', '/api/recipe-apps', function () {
    this._currentUser();
    return { enabled: false, apps: [], help: null };
  });
  route('*', /^\/api\/recipe-apps\/.+$/, function () { this._currentUser(); fail(404, 'Not Found'); });
  route('*', '/api/pantry/{id}', function ({ method, id, body }) {
    if (method === 'PUT') {
      const fields = itemBody(body); // the body is checked before the item is looked up, as FastAPI does
      const it = this._pantryItem(id);
      if (fields.food_id != null) this._foodOr404(fields.food_id);
      Object.assign(it, fields, { updated_at: this._stamp() });
      return this._pantryView(it);
    }
    if (method === 'DELETE') {
      const it = this._pantryItem(id);
      const st = this._pantryState();
      st.items.splice(st.items.indexOf(it), 1);
      return null;
    }
    return fail(405, 'Method Not Allowed');
  });
})();
