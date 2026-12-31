/* Kidney Diet Log — demo API: meal guidance (twin of app/guidance/api.py and context.py over the browser
   twin of the engine, js/engine/guidance/*.js).

   Routes (ARCHITECTURE.md "M2 API: guidance"): GET /api/guidance/next-meal, /swaps, /hypo-options,
   /insights/day, /insights/period, /rules, /preferences, /learned, /not-for-me; POST /plan-day, /plan-days; PUT and DELETE
   /preferences/{food_id} and, as aliases of its not_for_me rows, /not-for-me/{food_id}. Query and body validation give the server's 400 texts (FastAPI query
   parameters in signature order, then the route's own checks); the answers are serialised like the
   server's response models (optional fields present as null). The demo person's context is loaded the
   way app/guidance/context.py loads it: the day's entries in log order, eaten history of the previous
   14 and 60 days, saved meals by name, the starter combos of data/combos.json (a copy below; pytest
   checks it), the food preferences (like, less often, "Not for me", neutral: a Map of food id → row, as food_preferences),
   the entries still planned on the last 30 days and the guidance settings. AI is never available in the demo.

   Parity: tools/e2e/parity.py section 12 compares every route with a real server. */
(() => {
  'use strict';
  const KH = window.KH;
  const GE = KH.guidanceEngine;
  const R = GE.R;
  const { MEAL_KEYS } = KH.rules;
  const { todayStr } = KH.util;
  const M = KH.mock;
  const { route, MockApi, Check, fail, failFields, validDate, pydanticInt, pydanticFloat, nocaseCompare, MEAL_RANK } = M;

  const MAX_NOT_FOR_ME = 500;
  const MAX_FOOD_PREFERENCES = 1000;
  const PREFERENCES = ['like', 'less', 'not_for_me', 'neutral'];
  const PREFERENCE_SOURCES = ['person', 'ask', 'assistant'];
  const MAX_ID = 9223372036854775807n;
  const MAX_ID_TEXT = '9223372036854775807';
  const DISABLED_BY_USER = 'Meal guidance is switched off in your settings.';
  const PLAN_OFF = 'The plan builder is switched off in your settings.';
  const INSIGHTS_OFF = 'Insights are switched off in your settings.';
  const TARGET_KEYS_SHOWN = [R.K, R.P, R.NA, R.FLUID, R.PROTEIN, R.CARBS, 'carbs_per_meal_g', 'carbs_per_snack_g', R.KCAL];
  const MEAL_CHOICE = "Input should be 'breakfast', 'lunch', 'dinner' or 'snack'";

  // data/combos.json (starter meals: diet-guide §6 sample day), items as [fdc_id, servings].
  // tests/test_guidance_ui.py fails when this copy and the file differ.
  const COMBOS = [
    { id: 'sample-day-breakfast', name: 'Sample-day breakfast: cream of wheat, blueberries, egg, toast and coffee', meal: 'breakfast',
      source: 'diet-guide §6', items: [[171657, 0.75], [171711, 1], [173424, 1], [174924, 1], [173430, 0.25], [171890, 1], [171255, 1]] },
    { id: 'sample-day-snack', name: 'Sample-day snack: applesauce and peanut butter', meal: 'snack', source: 'diet-guide §6',
      items: [[171695, 1], [174266, 0.5]] },
    { id: 'sample-day-lunch', name: 'Sample-day lunch: turkey sandwich, salad and pineapple', meal: 'lunch', source: 'diet-guide §6',
      items: [[174924, 2], [171496, 0.5], [171009, 1], [169248, 1], [168409, 1], [169126, 0.67]] },
    { id: 'sample-day-dinner', name: 'Sample-day dinner: chicken, rice, green beans and cauliflower', meal: 'dinner', source: 'diet-guide §6',
      items: [[171477, 0.66], [168878, 0.67], [169141, 2], [170397, 1], [171413, 1]] },
  ];

  // ---- query parameters (FastAPI + pydantic lax mode, as the server parses them) ------------------
  const BOOL_TRUE = ['1', 'on', 't', 'true', 'y', 'yes'];
  const BOOL_FALSE = ['0', 'off', 'f', 'false', 'n', 'no'];
  class Query {
    constructor(qp) { this.qp = qp; this.errors = []; this.out = {}; }
    err(name, msg) { this.errors.push(`${name}: ${msg}`); }
    meal(name, { required = false } = {}) {
      const v = this.qp(name);
      if (v == null) { if (required) this.err(name, 'Field required'); else this.out[name] = null; return; }
      if (!MEAL_KEYS.includes(v)) this.err(name, MEAL_CHOICE); else this.out[name] = v;
    }
    choice(name, options) {
      const v = this.qp(name);
      if (v == null) { this.out[name] = null; return; }
      if (!options.includes(v)) this.err(name, M.choiceMessage(options)); else this.out[name] = v;
    }
    int(name, { def = null, ge = null, le = null, id = false } = {}) {
      const v = this.qp(name);
      if (v == null) { this.out[name] = def; return; }
      const n = pydanticInt(v);
      if (n === undefined) { this.err(name, 'Input should be a valid integer, unable to parse string as an integer'); return; }
      if (ge != null && n < ge) { this.err(name, `Input should be greater than or equal to ${ge}`); return; }
      if (id && bigOf(v) > MAX_ID) { this.err(name, `Input should be less than or equal to ${MAX_ID_TEXT}`); return; }
      if (le != null && n > le) { this.err(name, `Input should be less than or equal to ${le}`); return; }
      this.out[name] = n;
    }
    num(name, { gt = null, le = null } = {}) {
      const v = this.qp(name);
      if (v == null) { this.out[name] = null; return; }
      const n = pydanticFloat(v);
      if (n === undefined) { this.err(name, 'Input should be a valid number, unable to parse string as a number'); return; }
      if (!Number.isFinite(n)) { this.err(name, 'Input should be a finite number'); return; }
      if (gt != null && !(n > gt)) { this.err(name, `Input should be greater than ${gt}`); return; }
      if (le != null && !(n <= le)) { this.err(name, `Input should be less than or equal to ${le}`); return; }
      this.out[name] = n;
    }
    bool(name, def = false) {
      const v = this.qp(name);
      if (v == null) { this.out[name] = def; return; }
      const low = v.trim().toLowerCase();
      if (BOOL_TRUE.includes(low)) this.out[name] = true;
      else if (BOOL_FALSE.includes(low)) this.out[name] = false;
      else this.err(name, 'Input should be a valid boolean, unable to interpret input');
    }
    str(name) { this.out[name] = this.qp(name); }
    done() { if (this.errors.length) failFields(this.errors); return this.out; }
  }
  // Python int() of a pydantic integer string, exactly (ids beyond 2**53 included).
  function bigOf(text) {
    const t = String(text).trim().replace(/_/g, '').replace(/\.0+$/, '');
    try { return BigInt(t); } catch (e) { return 0n; }
  }
  // app.guidance.api.parse_day: empty → today; else validate_date with the parameter's name.
  // "exclude=12,40,7": the food ids already shown (parse_exclude in app/guidance/api.py).
  const MAX_EXCLUDE = 60;
  function parseExclude(value) {
    if (value == null || value === '') return new Set();
    const parts = value.split(',');
    if (value.length > 13 * MAX_EXCLUDE || parts.length > MAX_EXCLUDE || !parts.every((p) => /^[0-9]{1,12}$/.test(p))) {
      fail(400, `exclude: a comma list of at most ${MAX_EXCLUDE} food ids`);
    }
    return new Set(parts.map(Number));
  }
  function parseDay(value, name = 'date') {
    if (value == null || value === '') return todayStr();
    const e = validDate(value);
    if (e) fail(400, `${name}: ${e}`);
    return value;
  }

  // ---- response models: optional fields the server always sends (as null) --------------------------
  function withNulls(obj, keys) { for (const k of keys) if (!(k in obj)) obj[k] = null; return obj; }
  function statusModel(status) {
    const out = {};
    for (const [k, v] of Object.entries(status)) out[k] = { value: v.value, target: v.target, min: v.min === undefined ? null : v.min, fraction: v.fraction, level: v.level, unknown: v.unknown || 0 };
    return out;
  }
  function planModel(result) {
    withNulls(result, ['explain']);
    for (const meal of result.meals) withNulls(meal, ['message', 'closest', 'apply_saved']);
    result.day_after.projected_status = statusModel(result.day_after.projected_status);
    result.day_after.new_alerts = result.day_after.new_alerts.map((a) => ({ level: a.level, nutrient: a.nutrient, meal: null, message: a.message }));
    return result;
  }

  Object.assign(MockApi.prototype, {
    _guidanceSetting(key) { return this._effectiveSetting(key, this._currentUser().id).value; },
    // food_preferences: a Map of food id → { preference, source, created_at, updated_at }, created lazily (so a copy saved by the
    // demo needs no schema step). A copy saved before the preference profile held "Not for me" foods as id → creation time in
    // `_notForMe`; they become rows of the person's own, last changed when they were made.
    _foodPreferences() {
      if (!this._foodPrefs) {
        this._foodPrefs = new Map();
        if (this._notForMe) {
          for (const [id, v] of this._notForMe) {
            this._foodPrefs.set(id, typeof v === 'string' ? { preference: 'not_for_me', source: 'person', created_at: v, updated_at: v } : v);
          }
          delete this._notForMe;
        }
      }
      return this._foodPrefs;
    },
    // PUT /preferences/{food_id} and its alias: one row, the limits checked first (api._store_preference). The same value again changes nothing.
    _storePreference(foodId, preference, source) {
      const prefs = this._foodPreferences();
      const row = prefs.get(foodId);
      if (row && row.preference === preference) return;
      let never = 0;
      for (const v of prefs.values()) if (v.preference === 'not_for_me') never += 1;
      if (preference === 'not_for_me' && never >= MAX_NOT_FOR_ME) fail(409, `the "Not for me" list is full (${MAX_NOT_FOR_ME} foods); remove one first`);
      const now = this._stamp();
      if (!row) {
        if (prefs.size >= MAX_FOOD_PREFERENCES) fail(409, `your food preferences are full (${MAX_FOOD_PREFERENCES} foods); remove one first`);
        prefs.set(foodId, { preference, source, created_at: now, updated_at: now });
      } else prefs.set(foodId, { ...row, preference, source, updated_at: now });
    },
    // The engine's food vectors, rebuilt only when a food changed (the server keys its cache by meta.foods_rev).
    _guidanceFoods() {
      let latest = '';
      for (const f of this._foods) if (f.updated_at > latest) latest = f.updated_at;
      const rev = `${this._foods.length}|${latest}`;
      if (this._guidanceVectors && this._guidanceVectors.rev === rev) return this._guidanceVectors.foods;
      const roles = this._builtinRoles || new Map();
      const foods = new Map();
      for (const f of this._foods) {
        const role = f.source === 'builtin' && f.fdc_id != null ? roles.get(f.fdc_id) || null : null;
        foods.set(f.id, GE.makeFood({ id: f.id, name: f.name, category: f.category, serving_desc: f.serving_desc, serving_g: f.serving_g,
          nutrients: f.nutrients, flags: f.flags, source: f.source, fdc_id: f.fdc_id, kidney_notes: f.kidney_notes, hidden: f.hidden, role }));
      }
      this._guidanceVectors = { rev, foods };
      return foods;
    },
    // app.guidance.context: the entries of start…end in log order (date, meal, created_at, id).
    _guidanceRows(start, end, eatenOnly) {
      return this._entries.filter((e) => e.date >= start && e.date <= end && (!eatenOnly || e.status === 'eaten'))
        .sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0) || (MEAL_RANK[a.meal] ?? 3) - (MEAL_RANK[b.meal] ?? 3)
          || (a.created_at < b.created_at ? -1 : a.created_at > b.created_at ? 1 : 0) || a.id - b.id);
    },
    _guidanceHistory(foods, start, end) {
      return this._guidanceRows(start, end, true).map((e) => GE.historyEntry({ date: e.date, meal: e.meal, food_id: e.food_id, name: e.food_name,
        servings: e.servings, nutrients: { ...e.nutrients }, purpose: e.purpose || null, flags: (foods.get(e.food_id) || { flags: new Set() }).flags }));
    },
    // context.load_profile: with a day, that day's calorie target (the active-day extra, design note 28); nothing else changes.
    _guidanceProfile(day = null) {
      const p = this._profileView();
      if (day != null && this._dayTargets) p.targets = this._dayTargets(day, p)[0];
      let warn = Number(p.warn_fraction);
      if (!Number.isFinite(warn) || !(warn > 0 && warn <= 1)) warn = 0.8;
      return { targets: { ...(p.targets || {}) }, warn_fraction: warn, dialysis: p.dialysis || 'none', dialysis_days: [...(p.dialysis_days || [])],
        diabetes: p.diabetes || 'none', targets_updated_at: p.updated_at || null };
    },
    _guidancePrefs() {
      const s = this._guidanceSetting('guidance') || {};
      const never = [], soft = [];
      for (const [id, row] of this._foodPreferences()) {
        if (row.preference === 'not_for_me') never.push(id); else soft.push([id, row.preference]);
      }
      return { carb_tolerance_g: Number(s.carb_tolerance_g == null ? R.CARB_TOLERANCE_G : s.carb_tolerance_g),
        hypo_dose_g: Number(s.hypo_dose_g == null ? R.HYPO_DOSE_G : s.hypo_dose_g),
        exclude_food_ids: never, exclude_categories: [...(s.exclude_categories || [])], food_pref: new Map(soft),
        like_categories: [...(s.like_categories || [])], less_categories: [...(s.less_categories || [])],
        learn_from_log: s.learn_from_log !== false, hidden_usual_meals: [...(s.hidden_usual_meals || [])],
        repeat_ok_food_ids: [...(s.repeat_ok_foods || [])], repeat_ok_meal_ids: [...(s.repeat_ok_meals || [])] };
    },
    // context.load(conn, user_id, day, options)
    _guidanceContext(day, { history = true, history60 = true, savedMeals = true, combos = true } = {}) {
      const foods = this._guidanceFoods();
      const entries = this._guidanceRows(day, day, false).map((e) => GE.dayEntry({ id: e.id, meal: e.meal, status: e.status, food: foods.get(e.food_id),
        name: e.food_name, servings: e.servings, nutrients: { ...e.nutrients }, purpose: e.purpose || null }));
      let hist = [], hist60 = [];
      if (history || history60) {
        const span = history60 ? R.USUAL_HISTORY_DAYS : R.HISTORY_DAYS;
        const all = this._guidanceHistory(foods, R.addDays(day, -span), R.addDays(day, -1));
        const start14 = R.addDays(day, -R.HISTORY_DAYS);
        hist = history ? all.filter((h) => h.date >= start14) : [];
        hist60 = history60 ? all : [];
      }
      const saved = !savedMeals ? [] : [...this._templates].sort((a, b) => nocaseCompare(a.name, b.name) || a.id - b.id)
        .map((t) => ({ id: t.id, name: t.name, meal_hint: R.SLOT_ORDER.includes(t.meal_hint) ? t.meal_hint : null,
          // A recipe's items are for the whole pot: one serving is judged (load_saved_meals).
          items: t.items.map((it) => [Number(it.food_id), Number(it.servings) / Number(t.servings_made || 1)]) }));
      let starters = [];
      if (combos) {
        const byFdc = new Map();
        for (const f of foods.values()) if (f.source === 'builtin' && f.fdc_id != null) byFdc.set(f.fdc_id, f.id);
        starters = COMBOS.filter((c) => c.items.every(([fdc]) => byFdc.has(fdc)))
          .map((c) => ({ id: c.id, name: c.name, meal: c.meal, source: c.source, items: c.items.map(([fdc, q]) => [byFdc.get(fdc), Number(q)]) }));
      }
      // "Planned but not eaten" (note 09 §4.4): the entries still planned on the last 30 days, and the eaten rows of the same days
      // only when something is planned and the 60 days were not loaded (context.load).
      const prefs = this._guidancePrefs();
      const eats = this._guidanceSetting('guidance') || {};
      prefs.exclude_food_ids.push(...GE.pattern.skippedIds(eats.eating_pattern, eats.no_grapefruit, foods.values(), eats.spice, eats.acid));
      prefs.nudge = GE.pattern.nudges(eats.spice, eats.acid, !!this._profileView().gout, foods.values());
      let planned30 = [], eaten30 = null;
      if (prefs.learn_from_log && (history || history60)) {
        const start30 = R.addDays(day, -R.SKIP_WINDOW_DAYS), yesterday = R.addDays(day, -1);
        planned30 = this._guidanceRows(start30, yesterday, false).filter((e) => e.status === 'planned' && e.purpose !== 'hypo')
          .map((e) => ({ food_id: e.food_id, date: e.date, meal: e.meal }));
        if (planned30.length && !history60) eaten30 = this._guidanceHistory(foods, start30, yesterday);
      }
      return GE.makeContext({ date: day, profile: this._guidanceProfile(day), prefs, foods, day: entries, history: hist,
        history60: hist60, planned30, eaten30, saved_meals: saved, combos: starters,
        tunables: { pool_per_role: this._effectiveSetting('guidance.pool_per_role', null).value, beam_width: this._effectiveSetting('guidance.beam_width', null).value } });
    },
    // api.plan_days_limits: PLAN_DAYS_MAX and PLAN_DAYS_AI_MAX (never above it).
    _planDaysLimits() {
      const daysMax = Number(this._effectiveSetting('guidance.plan_days_max', null).value);
      return { days_max: daysMax, ai_days_max: Math.min(Number(this._effectiveSetting('guidance.plan_days_ai_max', null).value), daysMax) };
    },
    // api.gate: the server switch first, then the person's own switches.
    _guidanceGate(feature = null) {
      if (!this._effectiveSetting('guidance.enabled', null).value) return this._guidanceUnavailable('disabled', GE.M.DISABLED);
      const s = this._guidanceSetting('guidance') || {};
      if (s.enabled === false) return this._guidanceUnavailable('disabled', DISABLED_BY_USER);
      if (feature === 'plan' && s.show_plan_builder === false) return this._guidanceUnavailable('disabled', PLAN_OFF);
      if (feature === 'insights' && s.show_insights === false) return this._guidanceUnavailable('disabled', INSIGHTS_OFF);
      return null;
    },
    _guidanceUnavailable(status, message) { return { status, rules_version: R.RULES_VERSION, message }; },
    _guidanceHasTargets(profile) {
      const t = profile.targets;
      if (KH.rules.EDITION === 'general' && [R.KCAL, R.PROTEIN, R.FLUID, R.CARBS].some((k) => R.targetMax(t[k]) != null || R.targetMin(t[k]) != null)) return true;
      return [R.K, R.P, R.NA, 'carbs_per_meal_g'].some((k) => R.targetMax(t[k]) != null);
    },
    _guidanceTargets(ctx) {
      const values = {};
      for (const k of TARGET_KEYS_SHOWN) if (ctx.profile.targets[k] != null) values[k] = ctx.profile.targets[k];
      return { values, profile_updated_at: ctx.profile.targets_updated_at };
    },
    _notForMeList() {
      const rows = [];
      for (const [foodId, row] of this._foodPreferences()) {
        const f = row.preference === 'not_for_me' ? this._food(foodId) : null;
        if (f) rows.push({ food_id: foodId, name: f.name, category: f.category, created_at: row.created_at });
      }
      rows.sort((a, b) => nocaseCompare(a.name, b.name) || a.food_id - b.food_id);
      return { rules_version: R.RULES_VERSION, foods: rows, limit: MAX_NOT_FOR_ME };
    },
    _preferenceRow(foodId, row, f) {
      return { food_id: foodId, name: f.name, category: f.category, preference: row.preference, source: row.source || 'person',
        created_at: row.created_at, updated_at: row.updated_at || row.created_at };
    },
    // GET /api/guidance/preferences
    _preferenceList() {
      const rows = [];
      for (const [foodId, row] of this._foodPreferences()) {
        const f = this._food(foodId);
        if (f) rows.push(this._preferenceRow(foodId, row, f));
      }
      rows.sort((a, b) => nocaseCompare(a.name, b.name) || a.food_id - b.food_id);
      const s = this._guidanceSetting('guidance') || {};
      return { rules_version: R.RULES_VERSION, limit: MAX_FOOD_PREFERENCES, not_for_me_limit: MAX_NOT_FOR_ME, foods: rows,
        groups: { like: [...(s.like_categories || [])], less: [...(s.less_categories || [])], never: [...(s.exclude_categories || [])] },
        learn_from_log: s.learn_from_log !== false };
    },
  });

  // ---- routes ----------------------------------------------------------------------------------
  route('GET', '/api/guidance/next-meal', function ({ qp }) {
    this._currentUser();
    const q = new Query(qp);
    q.meal('meal', { required: true }); q.str('date'); q.int('limit', { def: R.DEFAULT_LIMIT, ge: 1, le: R.MAX_LIMIT }); q.bool('explain'); q.str('exclude');
    const a = q.done();
    const day = parseDay(a.date);
    const skip = parseExclude(a.exclude);
    const off = this._guidanceGate();
    if (off) return off;
    const ctx = this._guidanceContext(day);
    if (!this._guidanceHasTargets(ctx.profile)) return this._guidanceUnavailable('no_targets', GE.M.NO_TARGETS);
    const result = GE.whatFits(ctx, a.meal, a.limit, a.explain, null, skip);
    for (const food of result.foods) withNulls(food, ['explain']);
    result.ai = { available: false, provider_label: null };
    result.targets = this._guidanceTargets(ctx);
    const out = withNulls(result, ['explain']);
    // The iPhone app (device mode): the phone's AI for AI order and AI ideas, as the server's status_provider (js/mock/ai.js).
    if (KH.flags && KH.flags.DEVICE === true && typeof KH.mock.aiGuidance === 'function') return KH.mock.aiGuidance(this).then((ai) => ({ ...out, ai }));
    return out;
  });

  route('GET', '/api/guidance/swaps', function ({ qp }) {
    this._currentUser();
    const q = new Query(qp);
    q.str('date'); q.meal('meal'); q.int('food_id', { ge: 1, id: true }); q.num('servings', { gt: 0, le: 1000 }); q.num('grams', { gt: 0, le: 100000 });
    q.int('entry_id', { ge: 1, id: true }); q.choice('purpose', ['hypo', 'none']); q.bool('explain');
    const a = q.done();
    if ((a.food_id == null) === (a.entry_id == null)) fail(400, 'give either food_id (with servings or grams) or entry_id');
    const off = this._guidanceGate();
    if (off) return off;
    let day, slot, fid, amount, wanted;
    if (a.entry_id != null) {
      const row = this._entry(a.entry_id);
      if (!row) fail(404, `log entry ${a.entry_id} not found`);
      [day, slot, fid, amount] = [row.date, row.meal, row.food_id, Number(row.servings)];
      wanted = a.purpose || (row.purpose === 'hypo' ? 'hypo' : 'none');
    } else {
      if (a.meal == null) fail(400, 'meal is required with food_id');
      [day, slot, fid, amount, wanted] = [parseDay(a.date), a.meal, a.food_id, 1.0, a.purpose];
    }
    let ctx = this._guidanceContext(day, { history60: false, savedMeals: true, combos: false });
    const food = ctx.foods.get(fid);
    if (food == null) fail(404, `food ${fid} not found`);
    if (a.entry_id == null) {
      if (a.grams != null) {
        const row = this._food(fid); // guidance.api.swaps: grams only when the serving weight describes the values
        if (row && !KH.off.weightKnown(row)) fail(400, KH.off.WEIGHT_UNKNOWN_DETAIL);
        amount = food.serving_g > 0 ? a.grams / food.serving_g : 1.0;
      }
      else if (a.servings != null) amount = a.servings;
      if (wanted == null) wanted = food.hypo ? 'hypo' : 'none';
    }
    if (!this._guidanceHasTargets(ctx.profile)) return this._guidanceUnavailable('no_targets', GE.M.NO_TARGETS);
    if (a.entry_id != null) ctx = R.withDay(ctx, ctx.day.filter((e) => e.id !== a.entry_id));
    const result = GE.findSwaps(ctx, slot, food, amount, wanted, R.SWAP_MAX, a.explain);
    if (a.entry_id != null) result.entry_id = a.entry_id;
    return withNulls(result, ['reason', 'card', 'entry_id', 'explain']);
  });

  route('GET', '/api/guidance/hypo-options', function () {
    this._currentUser();
    return GE.hypoOptions(this._guidanceContext(todayStr(), { history: false, history60: false, savedMeals: false, combos: false }));
  });

  // Recipes that fit (note 16 §7): api.fit_a_recipe with the twin of app/guidance/recipes.py.
  const RECIPE_UNAVAILABLE = 'A food in this recipe is no longer in your food list. Edit the recipe first.';
  route('POST', '/api/guidance/fit-recipe', function ({ body }) {
    this._currentUser();
    const c = new Check(body);
    c.num('meal_id', { ge: 1, int: true, maxId: true });
    if (c.has('items') && body.items != null) {
      c.models('items', (ic) => {
        ic.num('food_id', { required: true, ge: 1, int: true, nullable: false, maxId: true });
        ic.num('servings', { required: true, gt: 0, le: 40, nullable: false });
        for (const k of Object.keys(ic.body)) if (!['food_id', 'servings'].includes(k)) ic.err(k, 'Extra inputs are not permitted');
      }, { minLength: 1 });
      if (Array.isArray(body.items) && body.items.length > R.RECIPE_MAX_ITEMS) c.err('items', `List should have at most ${R.RECIPE_MAX_ITEMS} items after validation, not ${body.items.length}`);
    } else c.out.items = null;
    c.num('servings_made', { gt: 0, le: 100 });
    let target = { kind: 'meal', meal: null, date: null };
    if (c.has('target') && body.target != null) {
      const t = new Check(body.target);
      t.choice('kind', ['meal', 'day'], { def: 'meal' });
      t.choice('meal', MEAL_KEYS, { nullable: true });
      if (t.has('date') && body.target.date != null) t.date('date');
      for (const k of Object.keys(t.body)) if (!['kind', 'meal', 'date'].includes(k)) t.err(k, 'Extra inputs are not permitted');
      for (const e of t.errors) c.errors.push(`target.${e}`);
      target = { ...target, ...t.out };
    }
    for (const k of Object.keys(c.body)) if (!['meal_id', 'items', 'servings_made', 'target'].includes(k)) c.err(k, 'Extra inputs are not permitted');
    const b = c.done();
    if ((b.meal_id == null) === (b.items == null)) fail(400, 'give either meal_id or items');
    const off = this._guidanceGate();
    if (off) return off;
    let wanted, servingsMade;
    if (b.meal_id != null) {
      const t = this._template(b.meal_id);
      wanted = t.items.map((it) => [Number(it.food_id), Number(it.servings)]);
      servingsMade = t.servings_made ?? null;
    } else {
      for (const it of b.items) this._foodOr404(it.food_id);
      wanted = b.items.map((it) => [it.food_id, it.servings]);
      servingsMade = b.servings_made ?? null;
    }
    if (wanted.length > R.RECIPE_MAX_ITEMS) fail(400, `a recipe can have at most ${R.RECIPE_MAX_ITEMS} foods`);
    const day = target.date || todayStr();
    const ctx = this._guidanceContext(day, { history60: false, savedMeals: false, combos: false });
    if (!this._guidanceHasTargets(ctx.profile)) return this._guidanceUnavailable('no_targets', GE.M.NO_TARGETS);
    const meal = target.kind === 'day' ? null : (target.meal || GE.nextOpenMeal(ctx));
    const head = { rules_version: R.RULES_VERSION, target: { kind: target.kind, meal, date: day }, servings_made: Number(servingsMade || 1) };
    const recipe = wanted.map(([id, q]) => [ctx.foods.get(id), q]);
    if (!recipe.length || recipe.some(([f]) => f == null)) return { ...head, status: 'unavailable', message: RECIPE_UNAVAILABLE };
    return { ...head, ...GE.fitRecipe(ctx, recipe, servingsMade, { kind: target.kind, meal }) };
  });

  route('POST', '/api/guidance/plan-day', function ({ body }) {
    this._currentUser();
    const c = new Check(body);
    if (!c.has('date')) c.err('date', 'Field required');
    else if (typeof body.date !== 'string') c.err('date', 'Input should be a valid string');
    else { const e = validDate(body.date); if (e) c.err('date', e); else c.out.date = body.date; }
    if (c.has('meals') && body.meals != null) {
      const raw = body.meals;
      if (!Array.isArray(raw)) c.err('meals', 'Input should be a valid list');
      else {
        const n = c.errors.length;
        raw.forEach((x, i) => { if (!MEAL_KEYS.includes(x)) c.err(`meals.${i}`, MEAL_CHOICE); });
        if (c.errors.length === n) {
          if (raw.length < 1) c.err('meals', 'List should have at least 1 item after validation, not 0');
          else if (raw.length > 4) c.err('meals', `List should have at most 4 items after validation, not ${raw.length}`);
          else if (new Set(raw).size !== raw.length) c.err('meals', 'each meal may be listed once');
          else c.out.meals = [...raw];
        }
      }
    } else c.out.meals = null;
    for (const name of ['use_saved_meals', 'use_usual', 'use_starters']) {
      if (!c.has(name)) { c.out[name] = true; continue; }
      const r = KH.settings.validate({ type: 'bool' }, body[name]);
      if (r.error) c.err(name, r.error); else c.out[name] = r.value;
    }
    c.num('variant', { def: 0, ge: 0, le: 4, int: true, nullable: false });
    if (c.has('explain')) { const r = KH.settings.validate({ type: 'bool' }, body.explain); if (r.error) c.err('explain', r.error); else c.out.explain = r.value; }
    else c.out.explain = false;
    const known = ['date', 'meals', 'use_saved_meals', 'use_usual', 'use_starters', 'variant', 'explain'];
    for (const k of Object.keys(c.body)) if (!known.includes(k)) c.err(k, 'Extra inputs are not permitted');
    const b = c.done();
    const off = this._guidanceGate('plan');
    if (off) return off;
    const ctx = this._guidanceContext(b.date);
    if (!this._guidanceHasTargets(ctx.profile)) return this._guidanceUnavailable('no_targets', GE.M.NO_TARGETS);
    const counter = { foods: 0, meals: 0 };
    const result = GE.planDay(ctx, b.meals, { useSavedMeals: b.use_saved_meals, useUsual: b.use_usual, useStarters: b.use_starters,
      variant: b.variant, counter });
    result.targets = this._guidanceTargets(ctx);
    if (b.explain) {
      result.explain = { evaluations: counter.foods, meal_evaluations: counter.meals, pool_per_role: ctx.tunables.pool_per_role,
        beam_width: ctx.tunables.beam_width };
    }
    return planModel(result);
  });

  // Several days at once (design note 23; api.plan_several_days): validated as PlanDaysRequest, then planDays over each day's
  // logged entries (context.load_days).
  route('POST', '/api/guidance/plan-days', function ({ body }) {
    this._currentUser();
    const c = new Check(body);
    if (!c.has('start')) c.err('start', 'Field required');
    else if (typeof body.start !== 'string') c.err('start', 'Input should be a valid string');
    else { const e = validDate(body.start); if (e) c.err('start', e); else c.out.start = body.start; }
    c.num('days', { def: 7, ge: 1, le: R.PLAN_DAYS_CEILING, int: true, nullable: false });
    // A list of meals: `meals` (null or 1 to 4), `repeat_meals` (null or 0 to 4), `skip_first_day` (0 to 4, default []); each meal once.
    const mealList = (name, { def, min, nullable }) => {
      if (!c.has(name) || (nullable && body[name] === null)) { c.out[name] = def; return; }
      const raw = body[name];
      if (!Array.isArray(raw)) { c.err(name, 'Input should be a valid list'); return; }
      // pydantic-core stops at the fifth item: a list that is too long says only that, whatever its items are.
      if (raw.length > 4) { c.err(name, `List should have at most 4 items after validation, not ${raw.length}`); return; }
      const n = c.errors.length;
      raw.forEach((x, i) => { if (!MEAL_KEYS.includes(x)) c.err(`${name}.${i}`, MEAL_CHOICE); });
      if (c.errors.length !== n) return;
      if (raw.length < min) c.err(name, `List should have at least ${min} item after validation, not 0`);
      else if (new Set(raw).size !== raw.length) c.err(name, 'each meal may be listed once');
      else c.out[name] = [...raw];
    };
    mealList('meals', { def: null, min: 1, nullable: true });
    for (const name of ['use_saved_meals', 'use_usual', 'use_starters']) {
      if (!c.has(name)) { c.out[name] = true; continue; }
      const r = KH.settings.validate({ type: 'bool' }, body[name]);
      if (r.error) c.err(name, r.error); else c.out[name] = r.value;
    }
    c.num('variant', { def: 0, ge: 0, le: 4, int: true, nullable: false });
    mealList('repeat_meals', { def: null, min: 0, nullable: true });
    if (!c.has('snack') || body.snack === null) c.out.snack = null;
    else { const r = KH.settings.validate({ type: 'bool' }, body.snack); if (r.error) c.err('snack', r.error); else c.out.snack = r.value; }
    mealList('skip_first_day', { def: [], min: 0, nullable: false });
    const known = ['start', 'days', 'meals', 'use_saved_meals', 'use_usual', 'use_starters', 'variant', 'repeat_meals', 'snack', 'skip_first_day'];
    for (const k of Object.keys(c.body)) if (!known.includes(k)) c.err(k, 'Extra inputs are not permitted');
    const b = c.done();
    const limits = this._planDaysLimits();
    if (b.days > limits.days_max) fail(400, `days: at most ${limits.days_max} days at a time`);
    const off = this._guidanceGate('plan');
    if (off) return off;
    const ctx = this._guidanceContext(b.start);
    if (!this._guidanceHasTargets(ctx.profile)) return this._guidanceUnavailable('no_targets', GE.M.NO_TARGETS);
    const s = this._guidanceSetting('guidance') || {};
    const wanted = new Set(b.repeat_meals != null ? b.repeat_meals : (s.plan_repeat_meals || []));
    const repeat = R.SLOT_ORDER.filter((m) => wanted.has(m));
    const snack = b.snack == null ? !!s.plan_snack : b.snack;
    const skip = R.SLOT_ORDER.filter((m) => b.skip_first_day.includes(m));
    const days = [];
    for (let i = 0; i < b.days; i++) {
      const day = R.addDays(b.start, i);
      days.push(this._guidanceRows(day, day, false).map((e) => GE.dayEntry({ id: e.id, meal: e.meal, status: e.status, food: ctx.foods.get(e.food_id),
        name: e.food_name, servings: e.servings, nutrients: { ...e.nutrients }, purpose: e.purpose || null })));
    }
    const own = days.map((_, i) => this._guidanceProfile(R.addDays(b.start, i)).targets);
    const result = GE.planDays(ctx, days, b.meals, { useSavedMeals: b.use_saved_meals, useUsual: b.use_usual, useStarters: b.use_starters,
      variant: b.variant, repeatMeals: repeat, snack, skipFirstDay: skip, targets: own });
    // No one set holds for every day: the usual ones, and each day says its own.
    result.targets = this._guidanceTargets(own.some((t) => JSON.stringify(t) !== JSON.stringify(own[0])) ? { ...ctx, profile: this._guidanceProfile() } : ctx);
    result.limits = limits;
    result.choices = { repeat_meals: repeat, snack, skip_first_day: skip };
    for (const day of result.days) {
      for (const meal of day.meals) withNulls(meal, ['message', 'closest', 'apply_saved']);
      day.day_after.projected_status = statusModel(day.day_after.projected_status);
      day.day_after.new_alerts = day.day_after.new_alerts.map((a) => ({ level: a.level, nutrient: a.nutrient, meal: null, message: a.message }));
    }
    return result;
  });

  route('GET', '/api/guidance/insights/day', function ({ qp }) {
    this._currentUser();
    const day = parseDay(qp('date'));
    const off = this._guidanceGate('insights');
    if (off) return off;
    const ctx = this._guidanceContext(day, { history60: false, savedMeals: false, combos: false });
    if (!this._guidanceHasTargets(ctx.profile)) return this._guidanceUnavailable('no_targets', GE.M.NO_TARGETS);
    return GE.dayInsights(ctx);
  });

  route('GET', '/api/guidance/insights/period', function ({ qp }) {
    this._currentUser();
    const start = qp('start') ? parseDay(qp('start'), 'start') : null;
    const end = qp('end') ? parseDay(qp('end'), 'end') : null;
    const [s, e, prevS, prevE] = GE.periodBounds(start, end, todayStr());
    if (e < s) fail(400, 'end must not be before start');
    if (R.daysBetween(s, e) + 1 > R.PERIOD_MAX_DAYS) fail(400, `range too large (max ${R.PERIOD_MAX_DAYS} days)`);
    const off = this._guidanceGate('insights');
    if (off) return off;
    const profile = this._guidanceProfile();
    if (!this._guidanceHasTargets(profile)) return this._guidanceUnavailable('no_targets', GE.M.NO_TARGETS);
    const ctx = GE.makeContext({ date: todayStr(), profile, prefs: this._guidancePrefs(), foods: new Map() });
    const foods = this._guidanceFoods();
    const result = GE.periodInsights(ctx.profile, ctx.prefs, s, e, this._guidanceHistory(foods, s, e), this._guidanceHistory(foods, prevS, prevE));
    result.previous = { start: prevS, end: prevE };
    return result;
  });

  route('GET', '/api/guidance/rules', function () {
    this._currentUser();
    return { rules_version: R.RULES_VERSION, rules_hash: R.RULES_HASH, rules: R.rulesTable(), notes: R.ruleNotes(), topic_pages: GE.T.TOPIC_PAGES,
      tips: GE.T.ALL_TIPS.map((t) => ({ code: t.code, handbook: t.slug, text: t.text })) };
  });

  // GET /api/guidance/learned: what the ranking learned from the log, each with a plain reason (fits.learned); computed, never stored.
  route('GET', '/api/guidance/learned', function () {
    this._currentUser();
    const result = GE.learned(this._guidanceContext(todayStr(), { savedMeals: false, combos: false }));
    for (const item of result.items) withNulls(item, ['food_id', 'meal', 'key']);
    return result;
  });

  route('GET', '/api/guidance/preferences', function () { this._currentUser(); return this._preferenceList(); });
  // The path int of /preferences/{food_id} and /not-for-me/{food_id}: any sign, parsed like FastAPI; an id beyond SQLite's is not found.
  function pathFoodId(raw) {
    const big = bigOf(raw);
    return { big, foodId: big <= MAX_ID && big >= -MAX_ID ? Number(big) : NaN };
  }
  const PATH_INT = 'food_id: Input should be a valid integer, unable to parse string as an integer';
  // PUT / DELETE /api/guidance/preferences/{food_id}: the body of a PUT is { preference, source? } (PreferenceBody, extra fields refused).
  route('*', /^\/api\/guidance\/preferences\/([^/]+)$/, function ({ method, id, body }) {
    this._currentUser();
    if (method !== 'PUT' && method !== 'DELETE') fail(405, 'Method Not Allowed');
    const raw = decodeURIComponent(id);
    const errors = pydanticInt(raw) === undefined ? [PATH_INT] : [];
    let out = null;
    if (method === 'PUT') {
      // FastAPI collects the path error and the body errors together; Check fails at once for a body that is no object.
      if (body == null) errors.push('Field required');
      else if (!M.isDict(body)) errors.push('Input should be a valid dictionary or object to extract fields from');
      else {
        const c = new Check(body);
        c.choice('preference', PREFERENCES, { required: true });
        c.choice('source', PREFERENCE_SOURCES, { def: 'person' });
        for (const k of Object.keys(c.body)) if (k !== 'preference' && k !== 'source') c.err(k, 'Extra inputs are not permitted');
        errors.push(...c.errors);
        out = c.out;
      }
    }
    if (errors.length) failFields(errors);
    const { big, foodId } = pathFoodId(raw);
    const prefs = this._foodPreferences();
    if (method === 'PUT') {
      const food = Number.isSafeInteger(foodId) ? this._food(foodId) : null;
      if (!food) fail(404, `food ${big} not found`);
      this._storePreference(foodId, out.preference, out.source);
      return this._preferenceRow(foodId, prefs.get(foodId), food);
    }
    if (!Number.isSafeInteger(foodId) || !prefs.has(foodId)) fail(404, `food ${big} has no preference of yours`);
    prefs.delete(foodId);
    return null;
  });

  // The older routes stay as aliases of the not_for_me rows (GET returns only those; PUT replaces another preference on the food;
  // DELETE leaves a like or a less often alone).
  route('GET', '/api/guidance/not-for-me', function () { this._currentUser(); return this._notForMeList(); });
  route('*', /^\/api\/guidance\/not-for-me\/([^/]+)$/, function ({ method, id }) {
    this._currentUser();
    if (method !== 'PUT' && method !== 'DELETE') fail(405, 'Method Not Allowed');
    const raw = decodeURIComponent(id);
    if (pydanticInt(raw) === undefined) failFields([PATH_INT]);
    const { big, foodId } = pathFoodId(raw);
    const prefs = this._foodPreferences();
    if (method === 'PUT') {
      if (!Number.isSafeInteger(foodId) || !this._food(foodId)) fail(404, `food ${big} not found`);
      this._storePreference(foodId, 'not_for_me', 'person');
      return this._notForMeList();
    }
    const row = Number.isSafeInteger(foodId) ? prefs.get(foodId) : null;
    if (!row || row.preference !== 'not_for_me') fail(404, `food ${big} is not on your list`);
    prefs.delete(foodId);
    return null;
  });

  // "OK to repeat" (design note 23 §12.2; api.list_repeat_ok, put_repeat_ok, delete_repeat_ok): marks in the person's guidance
  // settings object. Only the demo person's own saved meals and the foods they can use are listed or may be marked.
  const REPEAT_KINDS = { foods: ['repeat_ok_foods', 200], meals: ['repeat_ok_meals', 100] };
  Object.assign(MockApi.prototype, {
    _repeatOkList() {
      const s = this._guidanceSetting('guidance') || {};
      const foods = [], meals = [];
      for (const id of s.repeat_ok_foods || []) { const f = this._food(id); if (f && this._foodVisible(f)) foods.push({ food_id: Number(id), name: f.name }); }
      for (const id of s.repeat_ok_meals || []) { const m = this._templates.find((x) => x.id === Number(id)); if (m) meals.push({ meal_id: m.id, name: m.name }); }
      return { foods, meals, foods_limit: REPEAT_KINDS.foods[1], meals_limit: REPEAT_KINDS.meals[1] };
    },
  });
  route('GET', '/api/guidance/repeat-ok', function () { this._currentUser(); return this._repeatOkList(); });
  route('*', /^\/api\/guidance\/repeat-ok\/([^/]+\/[^/]+)$/, function ({ method, id }) {
    const u = this._currentUser();
    if (method !== 'PUT' && method !== 'DELETE') fail(405, 'Method Not Allowed');
    const [kind, raw] = id.split('/').map(decodeURIComponent);
    const errors = [];
    if (!REPEAT_KINDS[kind]) errors.push("kind: Input should be 'foods' or 'meals'");
    const n = pydanticInt(raw);
    if (n === undefined) errors.push('item_id: Input should be a valid integer, unable to parse string as an integer');
    else if (n < 1) errors.push('item_id: Input should be greater than or equal to 1');
    else if (n > 2147483647) errors.push('item_id: Input should be less than or equal to 2147483647');
    if (errors.length) failFields(errors);
    const itemId = Number(n);
    if (kind === 'foods') { const f = this._food(itemId); if (!f || !this._foodVisible(f)) fail(404, `food ${itemId} not found`); }
    if (kind === 'meals' && !this._templates.some((x) => x.id === itemId)) fail(404, `saved meal ${itemId} not found`);
    const [field, limit] = REPEAT_KINDS[kind];
    const value = { ...(this._guidanceSetting('guidance') || {}) };
    let ids = [...(value[field] || [])];
    if (method === 'PUT' && !ids.includes(itemId)) {
      if (ids.length >= limit) fail(409, `the "OK to repeat" list is full (${limit}); remove one first`);
      ids.push(itemId);
    } else if (method === 'DELETE') ids = ids.filter((x) => x !== itemId);
    value[field] = ids;
    this._patchSettings({ guidance: value }, { admin: false, userId: u.id });
    return this._repeatOkList();
  });

  Object.assign(M, { GUIDANCE_COMBOS: COMBOS, MAX_NOT_FOR_ME, MAX_FOOD_PREFERENCES });
})();
