/* Kidney Diet Log — demo API: the recipe book (twin of app/recipes.py, design note 53 step 8).

   A recipe is a saved meal that makes more than one serving, or has steps (js/mock/meals.js keeps them). This file keeps the
   details (times, tags, rating, favourite) and the cooked days in memory, checks the pantry (js/mock/pantry.js) and puts what is
   missing on a shopping list (js/mock/shopping_lists.js). The rules come from js/engine/recipes.js (KH.recipeRules).

   Parity: tests/data/recipe_vectors.json replays one request script against the server and against this file
   (node tests/js/run_vectors.mjs). */
(() => {
  'use strict';
  const KH = window.KH;
  const R = KH.recipeRules;
  const P = KH.pantry;
  const M = KH.mock;
  const { route, MockApi, Check, fail, nocaseCompare } = M;
  const L = R.LIMITS;

  function extras(c, keys) {
    for (const k of Object.keys(c.body || {})) if (!keys.includes(k)) c.err(k, 'Extra inputs are not permitted');
  }
  function strictBool(c, k, nullable = false) {
    if (!c.has(k)) return;
    const v = c.body[k];
    if (v === null && nullable) c.out[k] = null;
    else if (typeof v !== 'boolean') c.err(k, 'Input should be a valid boolean');
    else c.out[k] = v;
  }
  const flag = (v) => ['1', 'true', 'yes', 'on'].includes(String(v || '').toLowerCase());

  Object.assign(MockApi.prototype, {
    _recipeState() { return this._recipeBook || (this._recipeBook = { details: {}, cooks: [], nextCook: 1 }); },
    _recipeOr404(id) {
      const t = this._template(id);
      if (!R.isRecipe(t.servings_made ?? null, t.steps)) fail(404, `recipe ${id} not found`);
      return t;
    },
    _recipeStock() {
      const grams = new Map();
      const present = new Set();
      for (const it of this._pantrySorted ? this._pantrySorted() : []) {
        if (it.food_id == null) continue;
        const fid = Number(it.food_id);
        const isG = (it.unit || 'g') === 'g';
        const on = isG ? P.onHand(Number(it.packs || 0), it.pack_g, it.open_g) : null;
        if (!isG || (on || 0) > 0 || Number(it.packs || 0) > 0) present.add(fid);
        if (on) grams.set(fid, (grams.get(fid) || 0) + on);
      }
      return { grams, present };
    },
    _recipeIngredients(t, servings, stock) {
      const made = t.servings_made ?? null;
      const want = servings != null ? servings : (made || 1);
      return (t.items || []).map((item) => {
        const f = this._food(item.food_id);
        const servingG = f && f.serving_g != null ? Number(f.serving_g) : null;
        const need = R.scaled(servingG != null ? item.servings * servingG : null, made, want);
        const have = stock.grams.has(item.food_id) ? stock.grams.get(item.food_id) : null;
        return {
          food_id: item.food_id, name: f ? f.name : 'Deleted food',
          servings: KH.rules.pyRound((item.servings * want) / (made || 1), 3),
          serving_desc: f ? f.serving_desc : 'unknown', grams: need,
          status: R.pantryStatus(need, have, stock.present.has(item.food_id)),
          to_buy_g: f ? R.toBuy(need, have) : null,
        };
      });
    },
    _recipeSummary(t, ingredients) {
      const st = this._recipeState();
      const d = st.details[t.id] || {};
      const cooks = st.cooks.filter((c) => c.meal_id === t.id);
      const count = (k) => ingredients.filter((i) => i.status === k).length;
      return {
        id: t.id, name: t.name, servings_made: t.servings_made ?? null,
        photo: (this._mealMaking && this._mealMaking[t.id] && this._mealMaking[t.id].sha) || null,
        steps: (t.steps || []).length, prep_min: d.prep_min ?? null, cook_min: d.cook_min ?? null, tags: [...(d.tags || [])],
        rating: d.rating ?? null, favourite: !!d.favourite, cooked_count: cooks.length,
        last_cooked: cooks.length ? cooks.map((c) => c.cooked_on).sort().pop() : null,
        items: ingredients.length, have: count('have'), some: count('some'), missing: count('missing'),
      };
    },
    _recipeDetail(t, servings) {
      const made = t.servings_made ?? null;
      const want = servings != null ? servings : (made || 1);
      const ingredients = this._recipeIngredients(t, want, this._recipeStock());
      const history = this._recipeState().cooks.filter((c) => c.meal_id === t.id)
        .sort((a, b) => (a.cooked_on < b.cooked_on ? 1 : a.cooked_on > b.cooked_on ? -1 : b.id - a.id)).slice(0, L.history)
        .map((c) => ({ id: c.id, cooked_on: c.cooked_on, servings: c.servings }));
      return { recipe: this._recipeSummary(t, ingredients), servings: want, ingredients,
        steps: (t.steps || []).map((s) => ({ text: s, timers: R.timersIn(s) })), source_url: t.source_url ?? null, note: t.note ?? null, history };
    },
    _servingsQuery(raw) {
      if (raw == null || raw === '') return null;
      const n = Number(raw);
      if (!Number.isFinite(n) || n <= 0 || n > L.servings) fail(400, 'servings: give a number above 0 and at most 100');
      return n;
    },
  });

  route('GET', '/api/recipes', function ({ qp }) {
    const stock = this._recipeStock();
    const rows = [...this._templates].filter((t) => R.isRecipe(t.servings_made ?? null, t.steps))
      .sort((a, b) => nocaseCompare(a.name, b.name) || a.id - b.id);
    const pairs = rows.map((t) => { const ing = this._recipeIngredients(t, null, stock); return [this._recipeSummary(t, ing), ing.map((i) => i.name)]; });
    const q = String(qp('q') || '');
    const tag = (R.cleanTags([String(qp('tag') || '')])[0]) || '';
    const fav = flag(qp('favourite'));
    const canMake = flag(qp('can_make'));
    const tags = [...new Set(pairs.flatMap(([s]) => s.tags))].sort();
    const recipes = pairs.filter(([s, names]) => (!q.trim() || R.matches(s, names, q)) && (!tag || s.tags.includes(tag)) && (!fav || s.favourite)
      && (!canMake || (s.items && s.have === s.items))).map(([s]) => s);
    return { recipes, tags };
  });

  route('GET', '/api/recipes/{id}', function ({ id, qp }) {
    const t = this._recipeOr404(id);
    return this._recipeDetail(t, this._servingsQuery(qp('servings')));
  });

  route('PATCH', '/api/recipes/{id}', function ({ id, body }) {
    const c = new Check(body);
    c.num('prep_min', { int: true, ge: 0, le: 1440 });
    c.num('cook_min', { int: true, ge: 0, le: 4320 });
    if (c.has('tags')) {
      const v = c.body.tags;
      if (v === null) c.out.tags = null;
      else if (!Array.isArray(v)) c.err('tags', 'Input should be a valid list');
      else if (v.length > 40) c.err('tags', `List should have at most 40 items after validation, not ${v.length}`);
      else if (v.some((x) => typeof x !== 'string')) c.err('tags', 'Input should be a valid string');
      else c.out.tags = v;
    }
    c.num('rating', { int: true, ge: 0, le: 5 });
    strictBool(c, 'favourite', true);
    extras(c, ['prep_min', 'cook_min', 'tags', 'rating', 'favourite']);
    const b = c.done();
    const t = this._recipeOr404(id);
    const st = this._recipeState();
    const d = st.details[t.id] || (st.details[t.id] = { prep_min: null, cook_min: null, tags: [], rating: null, favourite: false });
    if ('prep_min' in b) d.prep_min = b.prep_min;
    if ('cook_min' in b) d.cook_min = b.cook_min;
    if ('tags' in b) d.tags = R.cleanTags(b.tags || []);
    if ('rating' in b) d.rating = b.rating || null;
    if ('favourite' in b && b.favourite != null) d.favourite = b.favourite;
    return this._recipeDetail(t, null).recipe;
  });

  route('POST', /^\/api\/recipes\/([^/]+)\/cooked$/, function ({ ids, body }) {
    const c = new Check(body);
    c.num('servings', { required: true, gt: 0, le: L.servings });
    strictBool(c, 'use_pantry');
    extras(c, ['servings', 'use_pantry']);
    const b = c.done();
    const t = this._recipeOr404(ids[0]);
    const day = KH.util.todayStr();
    let used = { used: [], missing: [] };
    if (b.use_pantry && this._pantryUse) {
      const lines = this._recipeIngredients(t, b.servings, { grams: new Map(), present: new Set() }).filter((i) => i.grams).map((i) => [i.food_id, i.grams]);
      used = this._pantryUse(lines);
    }
    const st = this._recipeState();
    const cook = { id: st.nextCook++, meal_id: t.id, cooked_on: day, servings: b.servings };
    st.cooks.push(cook);
    return { recipe: this._recipeDetail(t, null).recipe, cooked: { id: cook.id, cooked_on: day, servings: b.servings }, used: used.used, missing: used.missing };
  });

  route('POST', /^\/api\/recipes\/([^/]+)\/to-list$/, function ({ ids, body }) {
    const c = new Check(body);
    c.num('list_id', { required: true, int: true });
    c.num('servings', { required: true, gt: 0, le: L.servings });
    extras(c, ['list_id', 'servings']);
    const b = c.done();
    const t = this._recipeOr404(ids[0]);
    const user = this._currentUser();
    const list = this._shopList(user.id, String(b.list_id));
    let added = 0, merged = 0, skipped = 0;
    for (const item of this._recipeIngredients(t, b.servings, this._recipeStock())) {
      if (item.name === 'Deleted food' || (item.grams != null && item.to_buy_g == null)) { skipped += 1; continue; }
      const [, was] = this._shopAdd(user.id, list, item.name, item.to_buy_g != null ? `${item.to_buy_g} g` : '', '', item.food_id);
      if (was) merged += 1; else added += 1;
    }
    return { added, merged, skipped };
  });
})();
