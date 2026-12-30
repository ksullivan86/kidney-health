/* Kidney Diet Log — demo API: Cook together (twin of app/cooks.py, design note 57).

   /api/cooks and its items, with the server's checks and texts, checked by the request script in tests/data/cook_vectors.json. The
   demo has one person, so everything put in is by "You". Pots live in `_cooks` (made on first use) and are kept with the rest.
   While the iPhone app is paired both ways, js/mock/server_kitchen.js uses the server's pots instead. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  const { route, MockApi, Check, fail } = M;
  const B = KH.batch;

  const MAX_COOKS = 10, MAX_ITEMS = 100, NAME_MAX = 120, MAX_SERVINGS = 1000, MAX_BATCHES = 50;
  const only = (c, keys) => { for (const k of Object.keys(c.body)) if (!keys.includes(k)) c.err(k, 'Extra inputs are not permitted'); };

  function cookBody(body) {
    const c = new Check(body);
    c.str('name', { required: true, min: 1, max: NAME_MAX, nullable: false });
    c.num('meal_id', { int: true, ge: 1, maxId: true });
    if (c.has('items') && body.items !== null) c.models('items', (ic) => {
      ic.num('food_id', { required: true, ge: 1, int: true, nullable: false, maxId: true });
      ic.num('servings', { required: true, gt: 0, le: MAX_SERVINGS, nullable: false });
      only(ic, ['food_id', 'servings']);
    });
    if (c.out.items && c.out.items.length > MAX_ITEMS) c.err('items', `List should have at most ${MAX_ITEMS} items after validation, not ${c.out.items.length}`);
    M.checkClientId(c);
    only(c, ['name', 'meal_id', 'items', 'client_id']);
    return c.done();
  }
  function itemBody(body) {
    const c = new Check(body);
    c.num('food_id', { required: true, ge: 1, int: true, nullable: false, maxId: true });
    c.num('servings', { required: true, gt: 0, le: MAX_SERVINGS, nullable: false });
    only(c, ['food_id', 'servings']);
    return c.done();
  }
  function changeBody(body) {
    const c = new Check(body);
    c.num('servings', { required: true, gt: 0, le: MAX_SERVINGS, nullable: false });
    c.out.adding = false;
    if (c.has('adding')) {
      if (typeof body.adding === 'boolean') c.out.adding = body.adding;
      else c.err('adding', typeof body.adding === 'string' ? 'Input should be a valid boolean, unable to interpret input' : 'Input should be a valid boolean');
    }
    only(c, ['servings', 'adding']);
    return c.done();
  }
  function finishBody(body) {
    const c = new Check(body);
    c.num('total_g', { required: true, ge: B.MIN_GRAMS, le: B.MAX_GRAMS, nullable: false });
    only(c, ['total_g']);
    return c.done();
  }

  Object.assign(MockApi.prototype, {
    _cookState() { return this._cooks || (this._cooks = { rows: [], nextId: 1 }); },
    _cookMine() { const me = this._currentUser().id; return this._cookState().rows.filter((x) => x.user_id === me); },
    _cook(id) {
      const row = this._cookMine().find((x) => x.id === Number(id));
      if (!row) fail(404, 'That pot was not found. Someone may have finished it.');
      return row;
    },
    _cookView(row) {
      const me = this._currentUser().id;
      const v = this._templateView({ id: 0, name: row.name, note: null, items: row.items, servings_made: null });
      return { id: row.id, name: row.name, meal_id: row.meal_id,
        items: v.items.map((it, i) => ({ ...it, serving_g: it.serving_g ?? null, id: row.items[i].id, added: row.items[i].by != null, by: row.items[i].by === me ? 'You' : null })),
        created_at: row.created_at, updated_at: row.updated_at };
    },
    _cookSaved(row) { row.updated_at = this._stamp(); return this._cookView(row); },
  });

  // The demo has no household, so there is nobody to share a meal with (design note 61).
  if (!(KH.flags && KH.flags.DEVICE)) route('GET', '/api/household/meal-offers', () => ({ people: [], offers: [], sent: [] }));

  // The demo sends nothing to Open Food Facts (design note 62). The iPhone app asks its server (js/mock/server_kitchen.js).
  if (!(KH.flags && KH.flags.DEVICE)) route('GET', '/api/foods/off/send', () => ({ on: false, account: null }));

  route('GET', '/api/cooks', function () {
    return { cooks: this._cookMine().sort((a, b) => (a.created_at < b.created_at ? 1 : a.created_at > b.created_at ? -1 : b.id - a.id)).map((r) => this._cookView(r)), shared: false };
  });
  route('POST', '/api/cooks', function ({ body }) {
    const b = cookBody(body);
    this._phoneKnown('cook', b.client_id);
    let listed = [];
    if (b.meal_id != null) {
      const meal = this._templates.find((t) => t.id === b.meal_id);
      if (!meal) fail(404, 'That recipe was not found.');
      listed = meal.items.slice(0, MAX_ITEMS);
    }
    if (b.items) { for (const it of b.items) this._foodOr404(it.food_id); listed = b.items; }
    const items = listed.map((it, i) => ({ id: i + 1, food_id: it.food_id, servings: Number(it.servings), by: null }));
    if (this._cookMine().length >= MAX_COOKS) fail(409, `You can cook at most ${MAX_COOKS} pots at once. Finish or remove one first.`);
    const st = this._cookState();
    const now = this._stamp();
    const row = { id: st.nextId++, user_id: this._currentUser().id, name: b.name, meal_id: b.meal_id ?? null, items, next_item: items.length + 1, created_at: now, updated_at: now };
    st.rows.push(row);
    this._phoneNote('cook', b.client_id, row.id);
    return this._cookView(row);
  });
  route('POST', '/api/cooks/{id}/items', function ({ id, body }) {
    const b = itemBody(body);
    const row = this._cook(id);
    this._foodOr404(b.food_id);
    if (row.items.length >= MAX_ITEMS) fail(409, `A pot can hold at most ${MAX_ITEMS} ingredients.`);
    row.items.push({ id: row.next_item++, food_id: b.food_id, servings: Number(b.servings), by: this._currentUser().id });
    return this._cookSaved(row);
  });
  route('*', /^\/api\/cooks\/([0-9]+)\/items\/([0-9]+)$/, function ({ method, path, body }) {
    const [, id, itemId] = path.split('?')[0].match(/^\/api\/cooks\/([0-9]+)\/items\/([0-9]+)$/);
    if (method !== 'PUT' && method !== 'DELETE') fail(405, 'Method Not Allowed');
    const b = method === 'PUT' ? changeBody(body) : null;
    const row = this._cook(id);
    const item = row.items.find((x) => x.id === Number(itemId));
    if (!item) fail(404, 'That is no longer on the list.');
    if (method === 'DELETE') { row.items.splice(row.items.indexOf(item), 1); return this._cookSaved(row); }
    if (b.adding && item.by != null) fail(409, `${item.by === this._currentUser().id ? 'You' : 'Someone'} already added this.`);
    item.servings = Number(b.servings);
    if (b.adding) item.by = this._currentUser().id;
    return this._cookSaved(row);
  });
  route('POST', '/api/cooks/{id}/finish', function ({ id, body }) {
    const b = finishBody(body);
    const row = this._cook(id);
    const amounts = new Map();
    for (const it of row.items) if (it.by != null) amounts.set(it.food_id, (amounts.get(it.food_id) || 0) + it.servings);
    if (!amounts.size) fail(422, 'Nothing is in the pot yet.');
    for (const foodId of amounts.keys()) {
      const food = this._food(foodId);
      if (!food || !this._foodVisible(food)) fail(404, 'A food in this pot no longer exists. Take it out first.');
    }
    if (this._batchMine().length >= MAX_BATCHES) fail(409, `You can keep at most ${MAX_BATCHES} batches. Remove one you have finished first.`);
    const st = this._batchState();
    const now = this._stamp();
    const total = B.tenths(b.total_g) / 10;
    const batch = { id: st.nextId++, user_id: row.user_id, name: row.name, meal_id: row.meal_id != null && this._templates.some((t) => t.id === row.meal_id) ? row.meal_id : null,
      items: [...amounts].map(([food_id, servings]) => ({ food_id, servings })), total_g: total, left_g: total, created_at: now, updated_at: now };
    if (row.client_id && M.icloudKitchen) batch.client_id = M.icloudKitchen.derived(row.client_id, 'batch'); // finished on two devices: one batch
    st.rows.push(batch);
    const pots = this._cookState();
    pots.rows.splice(pots.rows.indexOf(row), 1);
    return this._batchView(batch);
  });
  route('*', '/api/cooks/{id}', function ({ method, id }) {
    if (method === 'GET') return this._cookView(this._cook(id));
    if (method === 'DELETE') {
      const row = this._cook(id);
      const st = this._cookState();
      st.rows.splice(st.rows.indexOf(row), 1);
      return null;
    }
    return fail(405, 'Method Not Allowed');
  });
})();
