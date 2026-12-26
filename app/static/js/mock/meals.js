/* Kidney Diet Log — demo API: saved meals and the shopping list (twin of app/meals.py).

   v0.3 (ARCHITECTURE.md "Log changes"): a saved meal has `meal_hint`, the slot it is for (a meal or
   null). POST accepts it, PUT keeps the stored one when the field is left out (a v0.2 client) and
   clears it on null, POST /from-log sets it to the source meal and leaves low-treatment entries out.
   v0.7 (note 16 §5.1): a recipe also has servings_made, steps and source_url, kept the same way, and every saved meal
   gives per_serving and unknown.
   Make it (note 40, twin of app/making.py): a saved meal's photo (base64 JPEG in `_mealMaking`), its making order, item
   serving_g, and apply with `amounts`. The photo's short id is a hash of its own here (the server's is SHA-256): a page only
   compares it with the one it had. */
(() => {
  'use strict';
  const KH = window.KH;
  const { MEAL_KEYS, NUTRIENT_KEYS, pyRound, sqliteSum, roundNutrients, evaluateWarnings, ratingFromWarnings, emptyTotals, addTotals, scaleNutrients } = KH.rules;
  const MAX_RECIPE_SERVINGS = 100, SOURCE_URL_MAX = 900, MAX_RECIPE_STEPS = 20, MAX_RECIPE_STEP_CHARS = 500;

  // Twin of models.check_source_url.
  function checkSourceUrl(v) {
    if ([...v].some((ch) => /\s/.test(ch) || ch.charCodeAt(0) < 32 || ch.charCodeAt(0) === 127)) return 'source_url must be one http or https link without spaces';
    let u;
    try { u = new URL(v); } catch { return 'source_url must be an http or https link'; }
    if (!['http:', 'https:'].includes(u.protocol) || !u.hostname || u.username || u.password || u.port === '0') return 'source_url must be an http or https link with a host and no password in it';
    return null;
  }
  const M = KH.mock;
  M.checkSourceUrl = checkSourceUrl;
  const { route, MockApi, Check, fail, nocaseCompare } = M;

  Object.assign(MockApi.prototype, {
    _templateView(t) {
      const items = [];
      const totals = emptyTotals();
      const unknown = {};
      let counted = 0;
      for (const it of t.items) {
        const food = this._food(it.food_id);
        if (!food) {
          items.push({ food_id: it.food_id, food_name: 'Deleted food', servings: pyRound(it.servings, 3), serving_desc: 'unknown',
            nutrients: roundNutrients({}), kidney_rating: 'green', hidden: true });
          continue;
        }
        const scaled = scaleNutrients(food.nutrients, it.servings);
        const warnings = evaluateWarnings(scaled, food.flags, food.kidney_notes, 'in this meal');
        addTotals(totals, scaled);
        for (const key of NUTRIENT_KEYS) if (scaled[key] == null) unknown[key] = (unknown[key] || 0) + 1;
        counted += 1;
        items.push({ food_id: food.id, food_name: food.name, servings: pyRound(it.servings, 3), serving_desc: food.serving_desc,
          serving_g: food.serving_g == null ? null : Number(food.serving_g),
          nutrients: roundNutrients(scaled), kidney_rating: ratingFromWarnings(warnings), hidden: food.hidden });
      }
      const rank = { green: 0, yellow: 1, red: 2 };
      let worst = 'green';
      for (const it of items) if (rank[it.kidney_rating] > rank[worst]) worst = it.kidney_rating;
      const divide = t.servings_made || 1;
      const perServing = {};
      for (const key of NUTRIENT_KEYS) perServing[key] = counted && (unknown[key] || 0) >= counted ? null : (totals[key] || 0) / divide;
      return { id: t.id, name: t.name, note: t.note, meal_hint: t.meal_hint || null, items, totals: roundNutrients(totals), kidney_rating: worst,
        servings_made: t.servings_made ?? null, steps: t.steps && t.steps.length ? [...t.steps] : null, source_url: t.source_url ?? null,
        per_serving: roundNutrients(perServing), unknown,
        photo: (this._mealMaking && this._mealMaking[t.id] && this._mealMaking[t.id].sha) || null,
        make_order: (this._mealMaking && this._mealMaking[t.id] && this._mealMaking[t.id].make_order) || null, created_at: t.created_at, updated_at: t.updated_at };
    },
    _templateBody(body) {
      const c = new Check(body);
      c.str('name', { required: true, min: 1, max: 200, nullable: false });
      c.str('note', { max: 1000, def: null, emptyToNull: true });
      c.models('items', (ic) => {
        ic.num('food_id', { required: true, ge: 1, int: true, nullable: false, maxId: true });
        ic.num('servings', { required: true, gt: 0, le: 1000, nullable: false });
      }, { minLength: 1 });
      c.choice('meal_hint', MEAL_KEYS, { nullable: true });
      c.num('servings_made', { gt: 0, le: MAX_RECIPE_SERVINGS });
      if (c.has('steps')) {
        const raw = c.body.steps;
        if (raw == null) c.out.steps = null;
        else if (!Array.isArray(raw)) c.err('steps', 'Input should be a valid list');
        else if (raw.length > MAX_RECIPE_STEPS) c.err('steps', `List should have at most ${MAX_RECIPE_STEPS} items after validation, not ${raw.length}`);
        else if (raw.some((x) => typeof x !== 'string')) c.err('steps', 'Input should be a valid string');
        else {
          const steps = raw.map((x) => x.trim()).filter(Boolean);
          if (steps.some((x) => x.length > MAX_RECIPE_STEP_CHARS)) c.err('steps', `a step can have at most ${MAX_RECIPE_STEP_CHARS} characters`);
          else if (steps.some((x) => /[\u0000-\u001f\u007f]/.test(x))) c.err('steps', 'a step cannot contain control characters');
          else c.out.steps = steps.length ? steps : null;
        }
      }
      if (c.has('source_url')) {
        const raw = c.body.source_url;
        if (raw == null || raw === '') c.out.source_url = null;
        else if (typeof raw !== 'string') c.err('source_url', 'Input should be a valid string');
        else if (raw.length > SOURCE_URL_MAX) c.err('source_url', `String should have at most ${SOURCE_URL_MAX} characters`);
        else { const e = checkSourceUrl(raw); if (e) c.err('source_url', e); else c.out.source_url = raw; }
      }
      return c.done();
    },
    _insertTemplate({ name, note, items, mealHint = null, createdAt = null, servingsMade = null, steps = null, sourceUrl = null, clientId = null }) {
      const now = createdAt || this._stamp();
      const t = { id: this._nextTemplateId++, name, note: note == null ? null : note, meal_hint: mealHint || null, items: items.map((it) => ({ food_id: Number(it.food_id), servings: Number(it.servings) })),
        servings_made: servingsMade ?? null, steps: steps && steps.length ? [...steps] : null, source_url: sourceUrl ?? null,
        created_at: now, updated_at: now, client_id: clientId || M.newClientId() }; // schema step 38 (design note 39 §8.2)
      this._templates.push(t);
      return t;
    },
    _template(id) { const t = this._templates.find((x) => x.id === Number(id)); if (!t) fail(404, `saved meal ${id} not found`); return t; },
    _shopping(start, end) {
      start = this._dateParam(start, 'start'); end = this._dateParam(end, 'end');
      this._checkRange(start, end);
      const groups = new Map();
      for (const e of [...this._entries].sort((a, b) => a.id - b.id)) {
        if (e.status !== 'planned' || e.date < start || e.date > end) continue;
        if (!groups.has(e.food_id)) groups.set(e.food_id, []);
        groups.get(e.food_id).push(e);
      }
      const items = [];
      for (const [foodId, rows] of groups) {
        const food = this._food(foodId);
        const servings = Number(sqliteSum(rows.map((r) => r.servings)));
        items.push({ food_id: foodId, food_name: food.name, serving_desc: food.serving_desc, servings: pyRound(servings, 3),
          grams: pyRound(servings * Number(food.serving_g), 1), days: new Set(rows.map((r) => r.date)).size });
      }
      items.sort((a, b) => nocaseCompare(a.food_name, b.food_name) || a.food_id - b.food_id);
      return { items };
    },
  });

  // ---- routes ----
  route('GET', '/api/meals', function () {
    return { meals: [...this._templates].sort((a, b) => nocaseCompare(a.name, b.name) || a.id - b.id).map((t) => this._templateView(t)) };
  });
  route('POST', '/api/meals', function ({ body }) {
    const b = this._templateBody(body);
    for (const it of b.items) this._foodOr404(it.food_id);
    return this._templateView(this._insertTemplate({ ...b, mealHint: b.meal_hint, servingsMade: b.servings_made, sourceUrl: b.source_url }));
  });
  route('POST', '/api/meals/from-log', function ({ body }) {
    const c = new Check(body);
    c.date('date'); c.choice('meal', MEAL_KEYS, { required: true });
    c.str('name', { required: true, min: 1, max: 200, nullable: false });
    c.str('note', { max: 1000, def: null, emptyToNull: true });
    const b = c.done();
    // Entries that treated a low (purpose "hypo") are not part of the meal.
    const rows = this._fetchEntries({ start: b.date, end: b.date, meal: b.meal }).filter((r) => r.purpose !== 'hypo');
    if (!rows.length) fail(400, `nothing logged for ${b.meal} on ${b.date}`);
    return this._templateView(this._insertTemplate({ name: b.name, note: b.note, mealHint: b.meal,
      items: rows.map((r) => ({ food_id: r.food_id, servings: r.servings })) }));
  });
  route('POST', '/api/meals/{id}/apply', function ({ id, body }) {
    const c = new Check(body);
    c.date('date'); c.choice('meal', MEAL_KEYS, { required: true });
    c.choice('status', ['eaten', 'planned'], { def: 'planned' });
    c.num('scale', { def: 1, gt: 0, le: 100, nullable: false });
    let amounts = null;
    if (c.has('amounts') && body.amounts != null) {
      if (!Array.isArray(body.amounts)) c.err('amounts', 'Input should be a valid list');
      else if (body.amounts.length > 200) c.err('amounts', 'List should have at most 200 items after validation, not ' + body.amounts.length);
      else if (body.amounts.some((a) => a != null && (typeof a !== 'number' || !Number.isFinite(a) || a < 0 || a > 1000))) c.err('amounts', 'Input should be a number from 0 to 1000');
      else amounts = body.amounts;
    }
    const b = c.done();
    const t = this._template(id);
    if (!t.items.length) fail(400, 'this saved meal has no items');
    if (amounts) {
      if (amounts.length !== t.items.length) fail(422, `amounts must have one value for each of the ${t.items.length} items`);
      if (!amounts.some((a) => a)) fail(422, 'amounts leave out every item');
    }
    const created = [];
    // Design note 49: two or more foods logged from one saved meal are one item, named after the meal.
    const used = t.items.filter((_, i) => !amounts || amounts[i]).length;
    const groupName = (t.name || '').trim().slice(0, 80) || null;
    const groupId = used > 1 && groupName ? M.newClientId() : null;
    for (const [index, it] of t.items.entries()) {
      let servings = it.servings * b.scale;
      if (amounts) { if (!amounts[index]) continue; servings = Number(amounts[index]); }
      const food = this._food(it.food_id);
      if (!food) fail(404, `food ${it.food_id} used by this saved meal no longer exists; edit the meal first`);
      created.push(this._insertEntry({ date: b.date, meal: b.meal, food, servings, grams: null, note: null, status: b.status, purpose: KH.mock.resolvePurpose(food, null),
        groupId, groupName: groupId ? groupName : null, groupMealId: groupId ? t.id : null }));
    }
    return { entries: created.map((r) => this._entryView(r)) };
  });
  // ---- Make it (twin of app/making.py) ----
  const MAX_PHOTO_BYTES = 400000;
  function shortHash(text) { // FNV-1a, twice, as 16 hex characters
    let a = 0x811c9dc5, b = 0x01000193 ^ text.length;
    for (let i = 0; i < text.length; i += 1) { const ch = text.charCodeAt(i); a = Math.imul(a ^ ch, 0x01000193) >>> 0; b = Math.imul(b ^ ch, 0x01000193 + 2) >>> 0; }
    return (a.toString(16).padStart(8, '0') + b.toString(16).padStart(8, '0')).slice(0, 16);
  }
  function making(api, id) { api._mealMaking = api._mealMaking || {}; return api._mealMaking[id] || (api._mealMaking[id] = {}); }
  function tidy(api, id) { const m = api._mealMaking && api._mealMaking[id]; if (m && !m.photo && !m.make_order) delete api._mealMaking[id]; }
  // The checks of a photo sent as base64 (app/imagecheck.py reads the whole file on the server): { jpeg, sha }.
  // `found` looks the row up: after the body's own checks and before the picture's, as on the server.
  M.photoBody = function photoBody(body, maxBytes, found = () => {}) {
    const c = new Check(body);
    c.str('jpeg', { required: true, max: Math.floor(maxBytes * 4 / 3) + 8, nullable: false });
    for (const k of Object.keys(c.body)) if (k !== 'jpeg') c.err(k, 'Extra inputs are not permitted');
    const b = c.done();
    found();
    let raw;
    try { raw = atob(b.jpeg); } catch (e) { fail(422, 'The photo could not be read.'); }
    if (raw.length > maxBytes) fail(413, `The photo is larger than ${Math.floor(maxBytes / 1024)} KiB.`);
    if (!raw.startsWith('\xff\xd8\xff')) fail(415, 'Send the photo as a JPEG (image/jpeg).');
    return { jpeg: b.jpeg, sha: shortHash(b.jpeg) };
  };
  route('*', '/api/meals/{id}/photo', function ({ method, id, body }) {
    const t = this._template(id);
    const m = this._mealMaking && this._mealMaking[t.id];
    if (method === 'GET') {
      if (!m || !m.photo) fail(404, 'This saved meal has no photo.');
      return { jpeg: m.photo, sha: m.sha };
    }
    if (method === 'DELETE') { if (m) { delete m.photo; delete m.sha; tidy(this, t.id); } return null; }
    if (method !== 'PUT') return fail(405, 'Method Not Allowed');
    const photo = M.photoBody(body, MAX_PHOTO_BYTES);
    const slot = making(this, t.id);
    slot.photo = photo.jpeg; slot.sha = photo.sha;
    return this._templateView(t);
  });
  route('PUT', '/api/meals/{id}/make-order', function ({ id, body }) {
    const t = this._template(id);
    const ids = body && body.food_ids;
    if (body && typeof body === 'object' && Object.keys(body).some((k) => k !== 'food_ids')) fail(422, 'Extra inputs are not permitted');
    if (ids != null && (!Array.isArray(ids) || ids.length > 200 || ids.some((v) => !Number.isInteger(v)))) fail(422, 'food_ids must be a list of food ids');
    if (ids && ids.length) {
      const inMeal = new Set(t.items.map((it) => Number(it.food_id)));
      if (ids.some((v) => !inMeal.has(v))) fail(422, 'Every food in the order must be in the saved meal.');
      making(this, t.id).make_order = [...new Set(ids)];
    } else if (this._mealMaking && this._mealMaking[t.id]) {
      delete this._mealMaking[t.id].make_order; tidy(this, t.id);
    }
    return this._templateView(t);
  });
  route('*', '/api/meals/{id}', function ({ method, id, body, header }) {
    const b = method === 'PUT' ? this._templateBody(body) : null;
    const t = this._template(id);
    if (method === 'GET') return this._templateView(t);
    // meals.row_to_template as the 412 shows it: with its client_id (the API's MealTemplate leaves the ID out). After the 404,
    // before the foods are checked (design note 39 §8.3).
    if (method === 'PUT' || method === 'DELETE') M.checkIfMatch('meal', header('If-Match'), { ...this._templateView(t), client_id: t.client_id || null });
    if (method === 'PUT') {
      for (const it of b.items) this._foodOr404(it.food_id);
      // A body without meal_hint (a v0.2 screen) keeps the stored one; null clears it.
      const mealHint = 'meal_hint' in b ? b.meal_hint : t.meal_hint || null;
      // The same for the recipe fields.
      for (const k of ['servings_made', 'steps', 'source_url']) if (k in b) t[k] = b[k];
      Object.assign(t, { name: b.name, note: b.note, meal_hint: mealHint, items: b.items.map((it) => ({ food_id: Number(it.food_id), servings: Number(it.servings) })), updated_at: this._stamp() });
      return this._templateView(t);
    }
    if (method === 'DELETE') { this._templates.splice(this._templates.indexOf(t), 1); if (this._mealMaking) delete this._mealMaking[t.id]; return null; }
    return fail(404, 'Not Found');
  });
  route('GET', '/api/plan/shopping', function ({ qp }) { return this._shopping(qp('start'), qp('end')); });
})();
