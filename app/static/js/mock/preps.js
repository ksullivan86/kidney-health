/* Kidney Diet Log — demo API: Meal prep (twin of app/preps.py, design note 56).

   GET/POST /api/preps, PUT/DELETE /api/preps/{id}, POST /api/preps/{id}/plan and /eat, with the server's checks and texts,
   checked by the request script in tests/data/prep_vectors.json. A container on a day is a use: { id, client_ids } of its log
   entries, and whether it is planned or eaten is read from them. Preps live in `_preps` (made on first use), so "Keep my data in
   this browser" and the iPhone app keep them with the rest. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  const { route, MockApi, Check, fail, validDate } = M;
  const { MEAL_KEYS } = KH.rules;

  const MAX_PREPS = 50, MAX_CONTAINERS = 60, MAX_ITEMS = 100, MAX_DATES = 31, NAME_MAX = 120, MAX_SERVINGS = 1000;
  const PLACES = ['fridge', 'freezer', 'cupboard'];
  const only = (c, keys) => { for (const k of Object.keys(c.body)) if (!keys.includes(k)) c.err(k, 'Extra inputs are not permitted'); };
  const tooMany = (max, n) => `List should have at most ${max} items after validation, not ${n}`;
  function bool(c, k) {
    if (!c.has(k)) { c.out[k] = false; return; }
    const v = c.body[k];
    if (typeof v === 'boolean') c.out[k] = v;
    else c.err(k, typeof v === 'string' ? 'Input should be a valid boolean, unable to interpret input' : 'Input should be a valid boolean');
  }

  function prepBody(body, extra) {
    const c = new Check(body);
    c.str('name', { required: true, min: 1, max: NAME_MAX, nullable: false });
    c.models('items', (ic) => {
      ic.num('food_id', { required: true, ge: 1, int: true, nullable: false, maxId: true });
      ic.num('servings', { required: true, gt: 0, le: MAX_SERVINGS, nullable: false });
      bool(ic, 'later');
      only(ic, ['food_id', 'servings', 'later']);
    }, { minLength: 1 });
    if (c.out.items && c.out.items.length > MAX_ITEMS) c.err('items', tooMany(MAX_ITEMS, c.out.items.length));
    c.num('containers', { required: true, ge: 1, le: MAX_CONTAINERS, int: true, nullable: false });
    c.choice('meal', MEAL_KEYS, { def: 'breakfast' });
    c.choice('place', PLACES, { def: 'fridge' });
    for (const k of ['prep_on', 'best_before']) { c.date(k, { required: false }); if (!c.has(k)) c.out[k] = null; }
    bool(c, 'made');
    if (extra === 'gone') c.num('gone', { def: 0, ge: 0, le: MAX_CONTAINERS, int: true, nullable: false });
    else { c.num('meal_id', { int: true, ge: 1, maxId: true }); M.checkClientId(c); }
    only(c, ['name', 'items', 'containers', 'meal', 'place', 'prep_on', 'best_before', 'made', extra, ...(extra === 'gone' ? [] : ['client_id'])]);
    return c.done();
  }
  function planBody(body) {
    const c = new Check(body);
    if (!c.has('dates')) c.err('dates', 'Field required');
    else if (!Array.isArray(body.dates)) c.err('dates', 'Input should be a valid list');
    else {
      const wrong = body.dates.findIndex((d) => typeof d !== 'string');
      if (wrong >= 0) c.err(`dates.${wrong}`, 'Input should be a valid string');
      else if (!body.dates.length) c.err('dates', 'List should have at least 1 item after validation, not 0');
      else if (body.dates.length > MAX_DATES) c.err('dates', tooMany(MAX_DATES, body.dates.length));
      else {
        const bad = body.dates.map((d) => validDate(d)).find(Boolean);
        if (bad) c.err('dates', bad); else c.out.dates = [...new Set(body.dates)].sort();
      }
    }
    c.choice('meal', MEAL_KEYS, { required: true });
    only(c, ['dates', 'meal']);
    return c.done();
  }
  function eatBody(body) {
    const c = new Check(body);
    c.date('date');
    c.choice('meal', MEAL_KEYS, { required: true });
    c.out.amounts = null;
    if (c.has('amounts') && body.amounts != null) {
      const a = body.amounts;
      if (!Array.isArray(a)) c.err('amounts', 'Input should be a valid list');
      else if (a.some((x) => x != null && (typeof x !== 'number' || !Number.isFinite(x)))) c.err(`amounts.${a.findIndex((x) => x != null && typeof x !== 'number')}`, 'Input should be a valid number');
      else if (a.length > MAX_ITEMS) c.err('amounts', tooMany(MAX_ITEMS, a.length));
      else if (a.some((x) => x != null && (x < 0 || x > MAX_SERVINGS))) c.err('amounts', `each amount must be from 0 to ${MAX_SERVINGS} servings`);
      else c.out.amounts = a;
    }
    only(c, ['date', 'meal', 'amounts']);
    return c.done();
  }

  Object.assign(MockApi.prototype, {
    _prepState() { return this._preps || (this._preps = { rows: [], nextId: 1, nextUse: 1 }); },
    _prepMine() { const me = this._currentUser().id; return this._prepState().rows.filter((x) => x.user_id === me); },
    _prep(id) {
      const row = this._prepMine().find((x) => x.id === Number(id));
      if (!row) fail(404, 'That prep was not found.');
      return row;
    },
    _prepUses(row) {
      const out = [];
      for (const use of row.uses) {
        const entries = use.client_ids.map((c) => this._entryByClientId(c)).filter(Boolean);
        if (entries.length) {
          out.push({ use, entries, date: entries[0].date, meal: entries[0].meal, status: entries.some((e) => e.status === 'eaten') ? 'eaten' : 'planned' });
        }
      }
      return out.sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : a.use.id - b.use.id));
    },
    _prepView(row) {
      const v = this._templateView({ id: 0, name: row.name, note: null, items: row.items, servings_made: null });
      const uses = this._prepUses(row);
      const eaten = uses.filter((u) => u.status === 'eaten').length;
      return { id: row.id, name: row.name, meal_id: row.meal_id, items: v.items.map((it, i) => ({ ...it, serving_g: it.serving_g ?? null, later: row.items[i].later })),
        containers: row.containers, gone: row.gone, eaten, planned: uses.length - eaten, left: Math.max(row.containers - row.gone - eaten, 0),
        meal: row.meal, place: row.place, prep_on: row.prep_on, best_before: row.best_before, made_at: row.made_at,
        totals: v.totals, unknown: v.unknown, kidney_rating: v.kidney_rating, days: uses.map((u) => ({ date: u.date, meal: u.meal, status: u.status })),
        created_at: row.created_at, updated_at: row.updated_at };
    },
    // One container in the log, as one item named after the prep.
    _prepLog(row, { date, meal, status, amounts = null }) {
      const list = amounts || row.items.map((it) => it.servings);
      if (list.length !== row.items.length) fail(422, `amounts must have one value for each of the ${row.items.length} items`);
      const used = row.items.map((it, i) => [it, list[i]]).filter(([, a]) => a);
      if (!used.length) fail(422, 'amounts leave out every item');
      const foods = used.map(([it]) => {
        const food = this._food(it.food_id);
        if (!food || !this._foodVisible(food)) fail(404, 'A food in this prep no longer exists. Change the prep first.');
        return food;
      });
      const groupId = used.length > 1 ? M.newClientId() : null;
      const rows = used.map(([, servings], i) => this._insertEntry({ date, meal, food: foods[i], servings, grams: null, note: groupId ? null : `From ${row.name}`,
        status, purpose: M.resolvePurpose(foods[i], null), groupId, groupName: groupId ? row.name.slice(0, 80).trim() : null, groupMealId: groupId ? row.meal_id : null }));
      row.uses.push({ id: this._prepState().nextUse++, client_ids: rows.map((r) => r.client_id) });
      return rows;
    },
    _prepResult(row, entries) { return { entries: entries.map((e) => this._entryView(e)), prep: this._prepView(row) }; },
  });

  const itemsOf = (b) => b.items.map((it) => ({ food_id: it.food_id, servings: Number(it.servings), later: it.later }));

  route('GET', '/api/preps', function () {
    return { preps: this._prepMine().sort((a, b) => (a.created_at < b.created_at ? 1 : a.created_at > b.created_at ? -1 : b.id - a.id)).map((r) => this._prepView(r)) };
  });
  route('POST', '/api/preps', function ({ body }) {
    const b = prepBody(body, 'meal_id');
    this._phoneKnown('prep', b.client_id);
    for (const it of b.items) this._foodOr404(it.food_id);
    if (this._prepMine().length >= MAX_PREPS) fail(409, `You can keep at most ${MAX_PREPS} preps. Remove one you have finished first.`);
    const st = this._prepState();
    const now = this._stamp();
    const row = { id: st.nextId++, user_id: this._currentUser().id, name: b.name, items: itemsOf(b), containers: b.containers, gone: 0, meal: b.meal, place: b.place,
      meal_id: b.meal_id != null && this._templates.some((t) => t.id === b.meal_id) ? b.meal_id : null,
      prep_on: b.prep_on, best_before: b.best_before, made_at: b.made ? now : null, uses: [], created_at: now, updated_at: now };
    st.rows.push(row);
    this._phoneNote('prep', b.client_id, row.id);
    return this._prepView(row);
  });
  route('POST', '/api/preps/{id}/plan', function ({ id, body }) {
    const b = planBody(body); // the body is checked before the prep is looked up, as FastAPI does
    const row = this._prep(id);
    const v = this._prepView(row);
    const free = Math.max(v.left - v.planned, 0);
    if (b.dates.length > free) fail(409, `${free || 'None'} of the containers ${free === 1 ? 'is' : 'are'} free to plan.`);
    return this._prepResult(row, b.dates.flatMap((date) => this._prepLog(row, { date, meal: b.meal, status: 'planned' })));
  });
  route('POST', '/api/preps/{id}/eat', function ({ id, body }) {
    const b = eatBody(body);
    const row = this._prep(id);
    if (row.made_at == null) fail(409, 'This is not prepped yet.');
    if (this._prepView(row).left === 0) fail(409, 'There are no containers left.');
    const planned = this._prepUses(row).find((u) => u.status === 'planned' && u.date === b.date && u.meal === b.meal);
    if (planned && !b.amounts) {
      const now = this._stamp();
      for (const e of planned.entries) { e.status = 'eaten'; e.updated_at = now; }
      return this._prepResult(row, planned.entries);
    }
    const made = this._prepLog(row, { date: b.date, meal: b.meal, status: 'eaten', amounts: b.amounts });
    if (planned) { // what was really in it takes the place of the plan
      for (const e of planned.entries) this._entries.splice(this._entries.indexOf(e), 1);
      row.uses.splice(row.uses.indexOf(planned.use), 1);
    }
    return this._prepResult(row, made);
  });
  route('*', '/api/preps/{id}', function ({ method, id, body }) {
    if (method === 'PUT') {
      const b = prepBody(body, 'gone');
      const row = this._prep(id);
      for (const it of b.items) this._foodOr404(it.food_id);
      const now = this._stamp();
      Object.assign(row, { name: b.name, items: itemsOf(b), containers: b.containers, gone: b.gone, meal: b.meal, place: b.place, prep_on: b.prep_on,
        best_before: b.best_before, made_at: b.made ? row.made_at || now : null, updated_at: now });
      return this._prepView(row);
    }
    if (method === 'DELETE') {
      const row = this._prep(id);
      const st = this._prepState();
      st.rows.splice(st.rows.indexOf(row), 1);
      return null;
    }
    return fail(405, 'Method Not Allowed');
  });
})();
