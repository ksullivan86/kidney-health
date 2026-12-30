/* Kidney Diet Log — demo API: Cook a batch (twin of app/batches.py, design note 43).

   GET/POST /api/batches, PUT/DELETE /api/batches/{id} and POST /api/batches/{id}/serve, with the server's checks and texts,
   checked by the request script in tests/data/batch_vectors.json. The arithmetic is KH.batch (js/engine/batch.js). Batches live
   in `_batches` (made on first use), so "Keep my data in this browser" and the iPhone app keep them with the rest of the demo. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  const { route, MockApi, Check, fail } = M;
  const B = KH.batch;
  const { MEAL_KEYS } = KH.rules;

  const MAX_BATCHES = 50, MAX_ITEMS = 200, NOTE_MAX = 500;
  const round1 = (g) => B.tenths(g) / 10;
  const only = (c, keys) => { for (const k of Object.keys(c.body)) if (!keys.includes(k)) c.err(k, 'Extra inputs are not permitted'); };

  function batchBody(body) {
    const c = new Check(body);
    c.str('name', { required: true, min: 1, max: B.NAME_MAX, nullable: false });
    c.models('items', (ic) => {
      ic.num('food_id', { required: true, ge: 1, int: true, nullable: false, maxId: true });
      ic.num('servings', { required: true, gt: 0, le: 1000, nullable: false });
      only(ic, ['food_id', 'servings']);
    }, { minLength: 1 });
    if (c.out.items && c.out.items.length > MAX_ITEMS) c.err('items', `List should have at most ${MAX_ITEMS} items after validation, not ${c.out.items.length}`);
    c.num('total_g', { required: true, ge: B.MIN_GRAMS, le: B.MAX_GRAMS, nullable: false });
    c.num('meal_id', { int: true, ge: 1, maxId: true });
    M.checkClientId(c);
    only(c, ['name', 'items', 'total_g', 'meal_id', 'client_id']);
    return c.done();
  }
  function changeBody(body) {
    const c = new Check(body);
    c.str('name', { required: true, min: 1, max: B.NAME_MAX, nullable: false });
    c.num('total_g', { required: true, ge: B.MIN_GRAMS, le: B.MAX_GRAMS, nullable: false });
    c.num('left_g', { required: true, ge: 0, le: B.MAX_GRAMS, nullable: false });
    only(c, ['name', 'total_g', 'left_g']);
    return c.done();
  }
  function serveBody(body) {
    const c = new Check(body);
    c.num('grams', { required: true, ge: B.MIN_GRAMS, le: B.MAX_GRAMS, nullable: false });
    c.date('date');
    c.choice('meal', MEAL_KEYS, { required: true });
    c.choice('status', ['eaten', 'planned'], { def: 'eaten' });
    only(c, ['grams', 'date', 'meal', 'status']);
    return c.done();
  }

  Object.assign(MockApi.prototype, {
    _batchState() { return this._batches || (this._batches = { rows: [], nextId: 1 }); },
    _batchMine() { const me = this._currentUser().id; return this._batchState().rows.filter((x) => x.user_id === me); },
    _batch(id) {
      const me = this._currentUser().id;
      const row = this._batchState().rows.find((x) => x.id === Number(id) && x.user_id === me);
      if (!row) fail(404, 'That batch was not found.');
      return row;
    },
    // The items, totals and rating are a saved meal's (js/mock/meals.js _templateView); 100 g is 1000 tenths.
    _batchView(row) {
      const v = this._templateView({ id: 0, name: row.name, note: null, items: row.items, servings_made: B.tenths(row.total_g) / 1000 });
      return { id: row.id, name: row.name, meal_id: row.meal_id, items: v.items, total_g: row.total_g, left_g: row.left_g, totals: v.totals,
        per_100g: v.per_serving, unknown: v.unknown, kidney_rating: v.kidney_rating, created_at: row.created_at, updated_at: row.updated_at };
    },
  });

  route('GET', '/api/batches', function () {
    return { batches: this._batchMine().sort((a, b) => (a.created_at < b.created_at ? 1 : a.created_at > b.created_at ? -1 : b.id - a.id)).map((r) => this._batchView(r)) };
  });
  route('POST', '/api/batches', function ({ body }) {
    const b = batchBody(body);
    this._phoneKnown('batch', b.client_id);
    for (const it of b.items) this._foodOr404(it.food_id);
    const mealId = b.meal_id != null && this._templates.some((t) => t.id === b.meal_id) ? b.meal_id : null;
    if (this._batchMine().length >= MAX_BATCHES) fail(409, `You can keep at most ${MAX_BATCHES} batches. Remove one you have finished first.`);
    const st = this._batchState();
    const now = this._stamp();
    const total = round1(b.total_g);
    const row = { id: st.nextId++, user_id: this._currentUser().id, name: b.name, meal_id: mealId,
      items: b.items.map((it) => ({ food_id: it.food_id, servings: Number(it.servings) })), total_g: total, left_g: total, created_at: now, updated_at: now };
    st.rows.push(row);
    this._phoneNote('batch', b.client_id, row.id);
    return this._batchView(row);
  });
  route('POST', '/api/batches/{id}/serve', function ({ id, body }) {
    const b = serveBody(body); // the body is checked before the batch is looked up, as FastAPI does
    const row = this._batch(id);
    if (B.tenths(b.grams) > B.tenths(row.total_g)) fail(422, `That is more than the whole batch, which weighed ${row.total_g} g.`);
    const note = `From ${row.name}`.slice(0, NOTE_MAX);
    const foods = row.items.map((it) => {
      const food = this._food(it.food_id);
      if (!food || !this._foodVisible(food)) fail(404, 'A food in this batch no longer exists, so a bowl cannot be worked out. Remove the batch and log the bowl by hand.');
      return food;
    });
    const created = row.items.map((it, i) => this._insertEntry({ date: b.date, meal: b.meal, food: foods[i], servings: B.share(it.servings, b.grams, row.total_g),
      grams: null, note, status: b.status, purpose: M.resolvePurpose(foods[i], null) }));
    row.left_g = B.leftAfter(row.left_g, b.grams);
    row.updated_at = this._stamp();
    return { entries: created.map((r) => this._entryView(r)), batch: this._batchView(row) };
  });
  route('*', '/api/batches/{id}', function ({ method, id, body }) {
    if (method === 'PUT') {
      const b = changeBody(body);
      const row = this._batch(id);
      const total = round1(b.total_g), left = round1(b.left_g);
      if (left > total) fail(422, 'There cannot be more left than the whole batch weighed.');
      if (left !== row.left_g) row.counted_at = this._stamp(); // the person says how much there is (icloud_kitchen.js)
      Object.assign(row, { name: b.name, total_g: total, left_g: left, updated_at: this._stamp() });
      return this._batchView(row);
    }
    if (method === 'DELETE') {
      const row = this._batch(id);
      const st = this._batchState();
      st.rows.splice(st.rows.indexOf(row), 1);
      return null;
    }
    return fail(405, 'Method Not Allowed');
  });
})();
