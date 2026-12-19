/* Kidney Diet Log — demo API: what food costs (twin of app/prices.py, design note 53 step 3; schema step 59).

   Prices live in memory with their owner's id: another person's row is a 404, as on the server, and a food the person cannot
   see is a 404 on save. On the iPhone they stay on the phone. The rules come from js/engine/prices.js (KH.priceRules).

   Parity: tests/data/prices_vectors.json replays one request script against the server and against this file
   (node tests/js/run_vectors.mjs). */
(() => {
  'use strict';
  const KH = window.KH;
  const P = KH.priceRules;
  const M = KH.mock;
  const { route, MockApi, fail, failFields, pydanticInt } = M;
  const L = P.LIMITS;
  const UNITS = ['g', 'kg', 'lb', 'oz', 'ml', 'l', 'pcs'];
  const byNewest = (a, b) => (a.bought_on < b.bought_on ? 1 : a.bought_on > b.bought_on ? -1 : b.id - a.id);

  Object.assign(MockApi.prototype, {
    _priceState() {
      if (!this._prices) this._prices = { rows: [], next: 1 };
      return this._prices;
    },
    _pricesOf(userId) { return this._priceState().rows.filter((r) => r.user_id === userId); },
    _priceView(r) {
      const food = r.food_id == null ? null : this._food(r.food_id);
      const foodId = food && this._foodVisible(food) ? r.food_id : null;
      return { id: r.id, food_id: foodId, name: r.name, price_cents: r.price_cents, amount: r.amount, unit: r.unit, store: r.store,
        bought_on: r.bought_on, source: r.source, per_unit: P.perUnit(r.price_cents, r.amount, r.unit) };
    },
  });

  route('GET', '/api/prices', function ({ qp }) {
    const user = this._currentUser();
    const raw = qp('food_id');
    const foodId = raw == null ? null : pydanticInt(raw);
    if (foodId === undefined) failFields(['food_id: Input should be a valid integer, unable to parse string as an integer']);
    const limitRaw = qp('limit');
    const limit = limitRaw == null ? 100 : pydanticInt(limitRaw);
    if (limit === undefined || limit < 1 || limit > 500) failFields(['limit: Input should be a valid integer from 1 to 500']);
    const rows = this._pricesOf(user.id).filter((r) => foodId == null || r.food_id === foodId).sort(byNewest).slice(0, limit);
    return { prices: rows.map((r) => this._priceView(r)) };
  });

  route('GET', '/api/prices/latest', function () {
    const user = this._currentUser();
    const last = P.latest(this._pricesOf(user.id));
    const foods = {};
    for (const r of Object.values(last)) {
      const view = this._priceView(r);
      if (view.food_id != null) foods[String(view.food_id)] = view;
    }
    return { foods };
  });

  route('POST', '/api/prices', function ({ body }) {
    const user = this._currentUser();
    if (!body || typeof body !== 'object' || Array.isArray(body)) failFields(['Input should be a valid dictionary or object to extract fields from']);
    const extra = Object.keys(body).filter((k) => !['store', 'bought_on', 'source', 'items'].includes(k));
    if (extra.length) failFields(extra.map((k) => `${k}: Extra inputs are not permitted`));
    const source = body.source == null ? 'manual' : body.source;
    if (!['receipt', 'manual'].includes(source)) failFields(["source: Input should be 'receipt' or 'manual'"]);
    if (!Array.isArray(body.items) || body.items.length < 1 || body.items.length > L.items) failFields([`items: give from 1 to ${L.items} prices`]);
    const today = KH.util.todayStr();
    const day = body.bought_on == null ? today : P.cleanDay(body.bought_on, today);
    if (day == null) fail(422, 'The day must be a date from 2000 to today, written YYYY-MM-DD.', { reason: 'bad_day' });
    const store = body.store == null ? null : P.cleanText(body.store, L.store);
    const made = [];
    for (const item of body.items) {
      if (!item || typeof item !== 'object') failFields(['items: each price is an object']);
      const name = P.cleanText(item.name, L.name);
      if (name == null) fail(422, 'Each price needs a name.', { reason: 'no_name' });
      const cents = P.toCents(item.price);
      if (cents == null) fail(422, 'A price must be from 0 to 100,000.', { reason: 'bad_price' });
      if (item.food_id != null) this._foodOr404(item.food_id);
      if (item.unit != null && !UNITS.includes(item.unit)) failFields([`unit: Input should be one of ${UNITS.join(', ')}`]);
      const [amount, unit] = P.toAmount(item.amount ?? null, item.unit ?? null);
      made.push({ user_id: user.id, food_id: item.food_id ?? null, name, price_cents: cents, amount, unit, store, bought_on: day, source });
    }
    const st = this._priceState();
    const rows = made.map((r) => { const row = { id: st.next++, ...r }; st.rows.push(row); return row; });
    const keep = new Set(this._pricesOf(user.id).sort(byNewest).slice(0, L.keep).map((r) => r.id));
    st.rows = st.rows.filter((r) => r.user_id !== user.id || keep.has(r.id));
    return { prices: rows.filter((r) => keep.has(r.id)).map((r) => this._priceView(r)) };
  });

  route('DELETE', /^\/api\/prices\/([^/]+)$/, function ({ id }) {
    const user = this._currentUser();
    const n = pydanticInt(id);
    if (n === undefined) failFields(['price_id: Input should be a valid integer, unable to parse string as an integer']);
    const st = this._priceState();
    const at = st.rows.findIndex((r) => r.id === n && r.user_id === user.id);
    if (at < 0) fail(404, 'This price was not found.', { reason: 'not_found' });
    st.rows.splice(at, 1);
    return null;
  });
})();
