/* Kidney Diet Log — Ask on this device's own data (design note 59): the tools, and the cards that ask before anything is saved.

   When no server answers, js/engine/askjudge.js runs the loop and js/mock/ai.js asks the AI. This file is what the AI may look up
   or offer, over the log this device holds. Twins (Python is the reference and explains each rule):

   * getToday, searchFoods, checkMeal: app/mcp/tools.py. A food is found only when the words name one food for certain, and a measure
     is used only when the food lists it; anything else is a question for the person.
   * findMeals, getPantry, planDays, ideas and plans: app/mcp/planner_tools.py.
   * The cards: app/ai/chat_save.py, chat_entry.py, chat_shopping.py and chat_preference.py. Making a card writes nothing. The Ask
     screen saves with the app's own routes when the person presses the button.

   Every number is worked out by the same functions Today and Plan use. tests/test_ask_here.py runs the same calls on the server and
   here and compares the answers. No DOM. Exposes KH.mock.askHere = { runTool, propose }. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  const A = KH.askJudge;
  const F = KH.askFood;
  const J = KH.aiJudge;
  const T = KH.textclean;
  const S = KH.shoppingRules;
  const GE = KH.guidanceEngine;
  const { NUT, NUTRIENT_KEYS, MEAL_KEYS, pyRound, roundValue, roundNutrients, scaleNutrients, addTotals, countUnknown, emptyTotals, evaluateWarnings,
    ratingFromWarnings, isAbout, statusWord, targetBounds, pyG, pyRepr, pyFsum } = KH.rules;
  const { addDays, todayStr } = KH.util;

  const SEARCH_CANDIDATES = 8;
  const MAX_ALTERNATIVES = 5;
  const MAX_PARTIAL_WORDS = 6;
  const NO_MEAL = 'unassigned';
  const MAX_SERVINGS = 1000;
  const MAX_GRAMS = 100000;
  const MAX_RECIPE_SERVINGS = 100;
  const RECIPE_NAME_MAX = 60;
  const GROUP_NAME_MAX = 80;
  const SOURCE_URL_MAX = 900;
  const MAX_IDEAS = 5;
  const MAX_PANTRY = 60;
  const PLAN_DAYS_MAX = 7;
  const MAX_PLAN_ENTRIES = 120;
  const MAX_LISTED = 12;
  const MAX_LIST_ITEMS = 30;
  const MAX_GROUP_NAMES = 50;
  const CATEGORY_NAMES_SHOWN = 20;
  const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
  const IDEA = /^(meal:\d{1,18}:\d{1,2}(\.\d{1,3})?|foods:\d{1,18}x\d{1,3}(\.\d{1,3})?(\+\d{1,18}x\d{1,3}(\.\d{1,3})?){0,19})$/;
  const PLAN = /^plan:\d{4}-\d{2}-\d{2}:[1-7]:[0-4]:(all|(breakfast|lunch|dinner|snack)(,(breakfast|lunch|dinner|snack)){0,3})$/;
  const IDEA_SHOWN = ['calories_kcal', 'protein_g', 'carbs_g', 'sodium_mg', 'potassium_mg', 'phosphorus_mg'];
  const GROUP_LISTS = { like: 'like_categories', less: 'less_categories', not_for_me: 'exclude_categories' };

  // A short message for the AI: tools.ToolError.
  class ToolError extends Error {}
  const refuse = (message) => { throw new ToolError(message); };

  // ---------------------------------------------------------------------------
  // Arguments: the server's pydantic models, with M.Check's messages
  // ---------------------------------------------------------------------------
  const mealArg = (c, options = {}) => c.choice('meal', MEAL_KEYS, options);
  function read(c, allowed) {
    for (const k of Object.keys(c.body)) if (!allowed.includes(k)) c.err(k, 'Extra inputs are not permitted');
  }
  function argsOf(body, allowed, checks) {
    const c = new M.Check(M.isDict(body) ? body : {});
    checks(c);
    read(c, allowed);
    if (c.errors.length) refuse(`Invalid arguments: ${c.errors.slice(0, 4).join('; ')}.`);
    return c.out;
  }
  const FOOD_KEYS = ['food', 'amount', 'unit', 'food_id', 'fdc_id'];
  const foodArgs = (c) => {
    c.num('amount', { gt: 0, le: MAX_GRAMS });
    c.str('unit', { min: 1, max: 40 });
    c.num('food_id', { ge: 1, int: true, maxId: true });
    c.num('fdc_id', { ge: 1, int: true, maxId: true });
  };
  function itemsArg(c, key, max) {
    c.models(key, (item) => {
      item.str('food', { required: true, min: 1, max: 100, nullable: false });
      foodArgs(item);
      read(item, FOOD_KEYS);
    }, { minLength: 1 });
    if (c.out[key] && c.out[key].length > max) c.err(key, `List should have at most ${max} items after validation, not ${c.out[key].length}`);
  }

  // ---------------------------------------------------------------------------
  // Shared views (app/mcp/tools.py)
  // ---------------------------------------------------------------------------
  const amount = (value, missing) => ({ value: missing && !value ? null : value, not_listed_by: Number(missing || 0) });
  function targetView(key, item) {
    const lo = item.min ?? null, hi = item.target ?? null;
    return { max: hi, min: lo, about: lo !== null && hi !== null && isAbout(key, lo, hi), kind: statusWord(key, item) };
  }
  function judged(key, item) {
    const fraction = item.fraction ?? null;
    const out = { level: item.level ?? null, percent: fraction === null ? null : pyRound(fraction * 100, 0), left: null, over_by: null };
    if (item.target != null && item.value != null) {
      if (fraction !== null && fraction > 1) {
        out.over_by = roundValue(key, item.value - item.target);
        if (item.level !== 'over') out.within_tolerance = true;
      } else if (!item.unknown) out.left = roundValue(key, item.target - item.value);
    }
    return out;
  }
  function nutrientViews(day, withPlanned) {
    const out = {};
    for (const key of NUTRIENT_KEYS) {
      const view = { name: NUT[key].label, unit: NUT[key].unit, eaten: amount(day.totals[key], day.unknown[key]),
        planned: amount(day.planned_totals[key], day.planned_unknown[key]),
        eaten_and_planned: amount(day.projected_totals[key], day.projected_unknown[key]) };
      if (day.status[key]) {
        view.target = targetView(key, day.status[key]);
        view.eaten_vs_target = judged(key, day.status[key]);
        if (withPlanned) view.eaten_and_planned_vs_target = judged(key, day.projected_status[key]);
      }
      out[key] = view;
    }
    return out;
  }
  const carbsOf = (nutrients) => { const n = Number(nutrients.carbs_g || 0); return Number.isFinite(n) ? n : 0; };
  // Whether this person has carbohydrate goals per meal (log.has_meal_carb_goals): not with "no diabetes".
  const mealCarbsApply = (api) => (api._profileView().diabetes || 'type1') !== 'none';
  function carbGoals(targets) {
    const [, perMeal] = targetBounds(targets.carbs_per_meal_g);
    const [, snack] = targetBounds(targets.carbs_per_snack_g);
    return Object.fromEntries(MEAL_KEYS.map((m) => [m, (m === 'snack' && snack) || perMeal]).filter(([, goal]) => goal));
  }
  // An alert that is not about a meal says nothing of one, as on the server.
  const plainAlerts = (alerts) => alerts.map((a) => Object.fromEntries(Object.entries(a).filter(([k, v]) => k !== 'meal' || v != null)));
  const overMeals = (alerts) => new Set(alerts.map((a) => a.meal).filter(Boolean));
  function mealCarbohydrate(day, low) {
    const goals = carbGoals(day.targets);
    const over = overMeals(day.alerts), overPlanned = overMeals(day.projected_alerts);
    const meals = {};
    for (const meal of MEAL_KEYS) {
      const eaten = carbsOf(day.meals[meal]);
      const missing = Number(day.meal_unknown[meal].carbs_g || 0);
      const lowCarbs = low[meal] || 0;
      const goal = goals[meal] ?? null;
      meals[meal] = { goal_g: roundValue('carbs_g', goal), eaten_g: amount(roundValue('carbs_g', eaten), missing).value, not_listed_by: missing,
        treating_a_low_g: roundValue('carbs_g', lowCarbs), planned_g: roundValue('carbs_g', carbsOf(day.planned_meals[meal])),
        left_g: goal === null || missing ? null : roundValue('carbs_g', Math.max(0, goal - (eaten - lowCarbs))),
        over: over.has(meal), over_if_planned_food_is_eaten: overPlanned.has(meal) };
    }
    const set = Object.keys(goals).length > 0;
    return { goals_set: set, tolerance_g: day.carb_tolerance_g, meals,
      note: 'Carbohydrate eaten to treat a low counts in the day\'s totals but never toward a meal\'s goal. A meal counts as over only when it is '
        + `more than tolerance_g above its goal.${set ? '' : ' No per-meal carbohydrate goal is set yet (the person sets it in Profile).'}` };
  }
  function dialysisInfo(api, day) {
    const p = api._profileView();
    const mode = p.dialysis || 'none';
    if (mode === 'none') return null;
    if (mode !== 'hemodialysis') return { type: mode };
    const days = p.dialysis_days || [];
    const info = { type: mode, dialysis_days: days.map((d) => WEEKDAYS[d]) };
    if (!days.length) return { ...info, notes: [M.NOTE_NO_DIALYSIS_DAYS] };
    info.is_dialysis_day = days.includes((new Date(`${day}T00:00:00Z`).getUTCDay() + 6) % 7);
    const interval = api._interdialyticInterval(day, days);
    if (interval) {
      info.since_last_dialysis = api._interdialyticBlock(interval, api._eatenDayTotals(interval.since, day), api._eatenDayUnknown(interval.since, day));
      info.notes = [M.NOTE_INTERDIALYTIC, ...(interval.capped ? [M.NOTE_CAPPED] : [])];
    }
    return info;
  }

  function getToday(api, body) {
    const args = argsOf(body, ['date'], (c) => c.date('date', { required: false }));
    const today = todayStr();
    const date = args.date || today;
    const day = api._day(date);
    const result = { date, is_today: date === today, entries: { eaten: day.counts.eaten, planned: day.counts.planned },
      targets_set: Object.keys(day.status).length > 0, nutrients: nutrientViews(day, day.counts.planned > 0), alerts: plainAlerts(day.alerts),
      alerts_if_planned_food_is_eaten: plainAlerts(day.projected_alerts), pattern_alerts: day.pattern_alerts };
    if (!result.targets_set) result.note = 'No targets are set yet: the person sets them in the app (Profile).';
    const tolerance = api._profileView().about_tolerance_pct;
    if (tolerance) result.about_tolerance_pct = tolerance;
    if (mealCarbsApply(api)) {
      const low = {};
      for (const e of day.entries) if (e.status !== 'planned' && e.purpose === 'hypo') low[e.meal] = (low[e.meal] || 0) + carbsOf(e.nutrients);
      result.meal_carbohydrate = mealCarbohydrate(day, low);
    }
    const dialysis = dialysisInfo(api, date);
    if (dialysis) result.dialysis = dialysis;
    return result;
  }

  // ---------------------------------------------------------------------------
  // Foods: the app's list, then USDA with this device's own key when that is on
  // ---------------------------------------------------------------------------
  const unitsFor = (desc, weightOk) => (weightOk ? ['serving', 'g', ...[...F.foodMeasures(desc).values()].map((m) => m.label)] : ['serving']);
  function foodResult(row, inApp) {
    const warnings = evaluateWarnings(row.nutrients, row.flags, row.kidney_notes, 'per serving');
    return { id: row.id, fdc_id: row.fdc_id ?? null, name: row.name, brand: row.brand, source: row.source, in_app: inApp,
      serving: { description: row.serving_desc, grams: pyRound(row.serving_g, 1) }, units: unitsFor(row.serving_desc, KH.off.weightKnown(row)),
      nutrients_per_serving: roundNutrients(row.nutrients), warnings_per_serving: warnings, kidney_rating: ratingFromWarnings(warnings),
      notes: row.kidney_notes };
  }
  // foods.usda_unsaved_row: the food an import would store, without storing it.
  function usdaRow(api, record, fdcId) {
    const row = KH.usda.row(KH.usda.mapRecord(record, fdcId), fdcId);
    const [servingG, nutrients] = api._storedFoodValues(row.nutrients, row.flags, row.serving_g);
    return { ...row, id: null, serving_g: servingG, nutrients };
  }
  // { data } or { error, detail } from the iPhone app's USDA look-up.
  async function askUsda(request) {
    if (!(KH.flags && KH.flags.DEVICE && M.device)) return { error: 'off', detail: 'USDA food search is off on this device.' };
    const answer = await M.device.lookup(request);
    if (answer.error) return { error: answer.error, detail: answer.message || 'USDA food search is off on this device.' };
    try { return { data: JSON.parse(answer.json) }; } catch (e) { return { error: 'bad_answer', detail: 'USDA returned an unexpected record' }; }
  }
  async function usdaResults(api, query, room, seen) {
    if (room <= 0) return [[], { searched: false, detail: 'The app\'s own foods filled the results.' }];
    const answer = await askUsda({ kind: 'usdaSearch', q: query });
    if (answer.error) return [[], { searched: false, detail: answer.detail }];
    const out = [];
    for (const record of Array.isArray(answer.data && answer.data.foods) ? answer.data.foods : []) {
      const fdcId = Number(record && record.fdcId);
      if (!Number.isSafeInteger(fdcId) || fdcId <= 0 || seen.has(fdcId)) continue;
      seen.add(fdcId);
      try { out.push(foodResult(usdaRow(api, record, fdcId), false)); } catch (e) { continue; } // one odd record never costs the others
      if (out.length >= room) break;
    }
    return [out, { searched: true, found: out.length }];
  }
  async function searchFoods(api, body) {
    const args = argsOf(body, ['query', 'limit'], (c) => {
      c.str('query', { required: true, min: 1, max: 100, nullable: false });
      c.num('limit', { def: 5, ge: 1, le: 10, int: true, nullable: false });
    });
    const own = api._searchFoods(args.query, null, null, args.limit).map((f) => api._food(f.id));
    const [extra, usda] = await usdaResults(api, args.query, args.limit - own.length, new Set(own.map((f) => f.fdc_id).filter(Boolean)));
    const results = [...own.map((f) => foodResult(f, true)), ...extra];
    const result = { query: args.query, results, usda };
    if (extra.length) {
      result.note = 'Results with in_app false come from USDA FoodData Central and are not in the person\'s food list yet: give their fdc_id (not a '
        + 'food_id) to check_meal, log_food or save_recipe. check_meal only reads them; log_food and save_recipe add the food to the person\'s list '
        + 'when they save.';
    }
    if (!results.length) result.note = 'Nothing matched. Try fewer or simpler words (the app searches every word in the name).';
    return result;
  }

  // ---------------------------------------------------------------------------
  // Finding the food a person means, and its amount
  // ---------------------------------------------------------------------------
  const keysOf = (text) => F.searchWords(text || '').map(F.wordKey);
  const partsOf = (name) => String(name || '').split(',').map((p) => T.pyStrip(p)).filter(Boolean);
  const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
  // "Apple, raw, with skin" is called apple; "Juice, apple" is apple juice; "Chocolate, milk" is never chocolate milk.
  function namedAs(name) {
    const parts = partsOf(name);
    return parts.length <= 1 ? [keysOf(name)] : [keysOf(parts[0]), keysOf(`${parts[1]} ${parts[0]}`)];
  }
  function wordOrders(food) {
    const parts = partsOf(food.name);
    const natural = keysOf([...parts.slice(1, 2), ...parts.slice(0, 1), ...parts.slice(2)].join(' '));
    const brand = keysOf(food.brand);
    return [natural, [...brand, ...natural], [...natural, ...brand]];
  }
  function inOrder(wanted, keys) {
    let at = 0;
    for (const key of keys) if (key === wanted[at]) at += 1;
    return wanted.length > 0 && at === wanted.length;
  }
  /** The foods people eat as they are: without those that only go into other food (twin of app/mcp/tools.py _eaten). */
  const eaten = (found) => found.filter((f) => !(f.flags || []).includes('ingredient'));
  function candidates(api, queries) {
    const out = new Map();
    for (const words of queries) {
      if (words.length) for (const food of api._searchFoods(words.join(' '), null, null, SEARCH_CANDIDATES)) if (!out.has(food.id)) out.set(food.id, food);
    }
    return [...out.values()];
  }
  // { row, how } when the words name one food for certain, else { reason, question, alternatives }.
  function findFood(api, text) {
    const words = F.searchWords(text);
    const singular = words.map(F.singular);
    let found = candidates(api, same(singular, words) ? [words] : [words, singular]);
    let partial = false;
    if (!found.length && words.length > 1 && words.length <= MAX_PARTIAL_WORDS) {
      partial = true; // "grilled chicken breast": try without one word at a time
      found = candidates(api, singular.map((_, skip) => singular.filter((w, i) => i !== skip)));
    }
    if (!found.length) {
      return { reason: 'no_match', question: `No food in the app matches "${text}". Ask the person for another name for it, or to add it in the app `
        + '(search_foods also shows foods from USDA FoodData Central).' };
    }
    const wanted = keysOf(text);
    const typed = partsOf(text).map(keysOf);
    const exact = (name) => { const parts = partsOf(name).map(keysOf); return parts.length === typed.length && parts.every((p, i) => same(p, typed[i])); };
    let named = partial ? [] : found.filter((f) => namedAs(f.name).some((n) => same(n, wanted)) || exact(f.name));
    if (eaten(named).length) named = eaten(named); // "coffee" is the brewed one, not instant powder for a recipe
    if (!partial && !named.length && eaten(found).length === 1) found = eaten(found); // "pork chop": every other match is raw, for cooking with
    if (named.length === 1) return { row: api._food(named[0].id), how: 'name' };
    if (!partial && found.length === 1 && wordOrders(found[0]).some((order) => inOrder(wanted, order))) return { row: api._food(found[0].id), how: 'only_match' };
    const shown = [...named, ...found.filter((f) => !named.includes(f))].slice(0, MAX_ALTERNATIVES);
    return { reason: 'several_matches', alternatives: shown.map((f) => ({ food_id: f.id, name: f.name, brand: f.brand, serving: f.serving_desc })),
      question: `Which food is "${text}"? For example: ${shown.map((f) => f.name).join('; ')}. Then check again with its food_id.` };
  }
  const usable = (api, id) => { const row = api._food(id); return row && api._foodVisible(row) ? row : null; }; // foods.fetch_user_food
  async function usdaFound(api, fdcId, cache) {
    if (cache.has(fdcId)) return cache.get(fdcId);
    const mine = api._foods.filter((f) => (f.source === 'usda' || f.source === 'builtin') && f.fdc_id === fdcId && api._foodVisible(f)).sort((a, b) => a.id - b.id)[0];
    let found = mine ? { row: mine, how: 'fdc_id' } : null;
    if (!found) {
      const answer = await askUsda({ kind: 'usdaFood', fdcId });
      if (answer.error === 'not_found') found = { reason: 'unknown_fdc_id', question: 'USDA has no food with that fdc_id. Use search_foods to find the food again.' };
      else if (answer.error) found = { reason: 'usda_unavailable', question: `${answer.detail} Ask the person to add this food in the app, or to choose another food.` };
      else {
        try { found = { row: usdaRow(api, answer.data, fdcId), how: 'fdc_id' }; } catch (e) {
          found = { reason: 'usda_unavailable', question: 'That USDA record could not be read. Ask the person to choose another food.' };
        }
      }
    }
    cache.set(fdcId, found);
    return found;
  }
  // { servings, grams } for servings, grams or a measure the food lists, else { reason, question, units }.
  function itemAmount(row, quantity, unit) {
    const desc = row.serving_desc;
    const weightOk = KH.off.weightKnown(row);
    const wanted = F.normalizeUnit(unit);
    const units = unitsFor(desc, weightOk);
    let servings = quantity;
    if (wanted !== '' && wanted !== 'serving') {
      if (!weightOk) return { reason: 'servings_only', units, question: `This food's values are per serving as prepared (${desc}). How many servings?` };
      if (wanted === 'g') servings = quantity / row.serving_g;
      else {
        const per = F.servingsPerUnit(unit, F.foodMeasures(desc), row.name);
        if (per === null) {
          return { reason: 'unknown_unit', units,
            question: `How much is that in grams, or in servings of ${desc}? The app does not convert "${unit}" for this food.` };
        }
        servings = quantity * per;
      }
    }
    const grams = weightOk ? servings * row.serving_g : null;
    if (servings > MAX_SERVINGS || (grams !== null && grams > MAX_GRAMS)) {
      return { reason: 'amount_too_large', question: 'That amount looks too large. Ask the person to check it.' };
    }
    return { servings, grams };
  }
  function asAsked(asked, unit) {
    if (asked === null && !unit) return '1 serving';
    const quantity = asked === null ? 1 : asked;
    return `${pyG(quantity)} ${unit || (quantity === 1 ? 'serving' : 'servings')}`;
  }
  async function placeItem(api, item, cache) {
    const [name, readAmount, readUnit] = F.splitAmount(item.food);
    let asked = item.amount ?? null, unit = item.unit ?? null;
    if (asked === null && unit === null) { asked = readAmount; unit = readUnit; } // an explicit amount wins over words in the food
    let found;
    if (item.food_id != null) {
      const row = usable(api, item.food_id);
      found = row ? { row, how: 'food_id' }
        : { reason: 'unknown_food_id', question: 'That food_id is not in the person\'s foods. Use search_foods to find the food again.' };
    } else if (item.fdc_id != null) found = await usdaFound(api, item.fdc_id, cache);
    else found = findFood(api, name || item.food);
    if (!found.row) return { food: item.food, ...found };
    const { row, how } = found;
    const quantity = asked === null ? 1 : asked;
    const size = itemAmount(row, quantity, unit);
    if (size.reason) return { food: item.food, food_id: row.id, name: row.name, ...size };
    return { item, row, how, ...size, byGrams: F.normalizeUnit(unit) === 'g' && KH.off.weightKnown(row), quantity, asked, unit };
  }
  async function placeItems(api, items) {
    const cache = new Map();
    const placed = [], unresolved = [];
    for (const item of items) {
      const one = await placeItem(api, item, cache); // eslint-disable-line no-await-in-loop -- one USDA question at a time, each food once
      if (one.reason) unresolved.push(one); else placed.push(one);
    }
    return [placed, unresolved];
  }
  const isNew = (one) => one.row.id === null; // a USDA food that is not in the person's list yet

  // ---------------------------------------------------------------------------
  // check_meal
  // ---------------------------------------------------------------------------
  function totalsOf(rows, divisor = 1) {
    const totals = emptyTotals(), missing = {};
    for (const nutrients of rows) { addTotals(totals, nutrients); countUnknown(missing, nutrients); }
    const rounded = roundNutrients(Object.fromEntries(Object.entries(totals).map(([k, v]) => [k, v / divisor])));
    return Object.fromEntries(NUTRIENT_KEYS.map((k) => [k, amount(rounded[k], missing[k])]));
  }
  function checkItem(one) {
    const { row } = one;
    const nutrients = scaleNutrients(row.nutrients, one.servings);
    const warnings = evaluateWarnings(nutrients, row.flags, row.kidney_notes, 'in this amount');
    const purpose = M.resolvePurpose(row, null);
    const view = { food: one.item.food, matched: { food_id: row.id, name: row.name, brand: row.brand, source: row.source, in_app: !isNew(one) },
      how_matched: one.how, amount: { as_asked: asAsked(one.asked, one.unit), servings: pyRound(one.servings, 3), grams: one.grams === null ? null : pyRound(one.grams, 1) },
      serving: { description: row.serving_desc, grams: pyRound(row.serving_g, 1) }, nutrients: roundNutrients(nutrients), warnings,
      kidney_rating: ratingFromWarnings(warnings), counted_as_treating_a_low: purpose === 'hypo' };
    if (isNew(one)) {
      view.matched.fdc_id = row.fdc_id;
      view.note = 'A USDA food that is not in the person\'s food list yet; nothing was added. log_food and save_recipe add it to the list when they save.';
    }
    return [view, { nutrients, food_name: row.name, status: 'planned', purpose }];
  }
  function projectedViews(figures) {
    return Object.fromEntries(NUTRIENT_KEYS.map((key) => {
      const item = figures.projected_status[key];
      return [key, { name: NUT[key].label, unit: NUT[key].unit, total: amount(figures.projected_totals[key], figures.projected_unknown[key]),
        ...(item ? { target: targetView(key, item), ...judged(key, item) } : {}) }];
    }));
  }
  function projectedMealCarbs(figures, targets, dayRows, virtual, meal) {
    const goal = carbGoals(targets)[meal] ?? null;
    const inMeal = [...dayRows, ...virtual].filter((r) => r.meal === meal);
    const sum = (rows) => pyFsum(rows.map((r) => carbsOf(r.nutrients)));
    const low = sum(inMeal.filter((r) => r.purpose === 'hypo'));
    const counted = sum(inMeal) - low;
    const missing = inMeal.filter((r) => r.nutrients.carbs_g == null).length;
    return { meal, goal_g: roundValue('carbs_g', goal), these_items_g: roundValue('carbs_g', sum(virtual)), meal_with_these_items_g: roundValue('carbs_g', counted),
      treating_a_low_g: roundValue('carbs_g', low), not_listed_by: missing, left_g: goal === null || missing ? null : roundValue('carbs_g', Math.max(0, goal - counted)),
      over: overMeals(figures.projected_alerts).has(meal), tolerance_g: figures.carb_tolerance_g };
  }
  async function checkMeal(api, body) {
    const args = argsOf(body, ['items', 'date', 'meal'], (c) => {
      itemsArg(c, 'items', 20);
      c.date('date', { required: false });
      mealArg(c, { nullable: true });
    });
    const today = todayStr();
    const day = args.date || today;
    const meal = args.meal ?? null;
    const [placed, unresolved] = await placeItems(api, args.items);
    const checked = placed.map(checkItem);
    const virtual = checked.map(([, row]) => ({ ...row, date: day, meal: meal || NO_MEAL }));
    const result = { date: day, meal, saved: false, items: checked.map(([view]) => view), unresolved,
      totals: virtual.length ? totalsOf(virtual.map((r) => r.nutrients)) : null };
    const notes = [];
    if (unresolved.length) {
      notes.push('Ask the person the questions in unresolved, then call check_meal again (with food_id where alternatives are listed). Items in '
        + 'unresolved are not in the totals.');
    }
    if (virtual.length) {
      const profile = { ...api._profile, ...api._profileView() };
      if (api._dayTargets) profile.targets = api._dayTargets(day, profile)[0]; // that day's, as get_today
      const window_ = api._fetchEntries({ start: day >= today ? addDays(day, -6) : day, end: day });
      const dayRows = window_.filter((r) => r.date === day);
      const figures = M.dayFigures(profile, [...dayRows, ...virtual], api._carbTolerance());
      result.day_with_these_items = projectedViews(figures);
      result.alerts = plainAlerts(figures.projected_alerts);
      result.pattern_alerts = M.dayPatternAlerts(day, M.patternInputs([...window_, ...virtual], today), profile, today);
      notes.push('day_with_these_items counts what is eaten, what is planned and these items as if they were planned; alerts say "If you eat what\'s '
        + 'planned" in that sense.');
      if (mealCarbsApply(api)) {
        if (meal) result.meal_carbohydrate = projectedMealCarbs(figures, profile.targets, dayRows, virtual, meal);
        else notes.push('Say which meal (breakfast, lunch, dinner or snack) to compare these items with that meal\'s carbohydrate goal.');
      }
    }
    result.notes = notes;
    return result;
  }

  // ---------------------------------------------------------------------------
  // Ideas, the pantry and plans (app/mcp/planner_tools.py)
  // ---------------------------------------------------------------------------
  const shortNumber = (n) => pyG(pyRound(Number(n), 3));
  const foodTaste = (row, servings) => [F.foodTastes(row.name, row.category, row.nutrients), (row.nutrients.calories_kcal || 0) * servings];
  function ideaView(api, { idea, name, kind, parts, note, inPantry }) {
    const rows = parts.map(([id, servings]) => [usable(api, id), servings]);
    if (rows.some(([row]) => !row)) return null;
    const totals = Object.fromEntries(IDEA_SHOWN.map((key) => {
      const listed = rows.filter(([row]) => row.nutrients[key] != null);
      return [key, listed.length ? pyRound(listed.reduce((sum, [row, s]) => sum + row.nutrients[key] * s, 0), 1) : null];
    }));
    return { idea, name, kind, tastes: F.mealTastes(rows.map(([row, s]) => foodTaste(row, s))), in_pantry: rows.every(([row]) => inPantry.has(row.id)),
      foods: rows.map(([row, s]) => ({ name: row.name, servings: pyRound(s, 3), serving: row.serving_desc })), totals, note: note ?? null };
  }
  function findMeals(api, body) {
    const args = argsOf(body, ['meal', 'date', 'taste', 'limit'], (c) => {
      mealArg(c, { required: true });
      c.date('date', { required: false });
      c.choiceList('taste', F.TASTES);
      c.num('limit', { def: MAX_IDEAS, ge: 1, le: MAX_IDEAS, int: true, nullable: false });
    });
    const taste = args.taste || [];
    const day = args.date || todayStr();
    const off = api._guidanceGate();
    if (off) refuse(`Meal ideas are off: ${off.message}`);
    const ctx = api._guidanceContext(day);
    if (!api._guidanceHasTargets(ctx.profile)) refuse('Meal ideas need the person\'s daily targets first (Profile → Daily targets).');
    const found = GE.whatFits(ctx, args.meal, GE.R.MAX_LIMIT);
    const inPantry = new Set(api._pantrySorted().filter((i) => i.food_id != null && (i.packs || i.open_g)).map((i) => i.food_id));
    const ideas = [];
    const add = (rank, score, fields) => { const view = ideaView(api, { ...fields, inPantry }); if (view) ideas.push([rank, Number(score || 0), view]); };
    for (const option of found.saved_meals || []) {
      const parts = (option.items || []).map((i) => [i.food_id, i.servings]);
      if (!parts.length) continue;
      const saved = option.source === 'saved' && option.template_id;
      add(0, option.score, { name: option.name || 'Meal', kind: String(option.source), parts, note: option.note,
        idea: saved ? `meal:${option.template_id}:${shortNumber(option.scale || 1)}` : `foods:${parts.map(([id, s]) => `${id}x${shortNumber(s)}`).join('+')}` });
    }
    for (const food of found.foods || []) {
      add(1, food.score, { name: food.name, kind: 'food', parts: [[food.food_id, food.servings]], note: food.fit_text, idea: `foods:${food.food_id}x${shortNumber(food.servings)}` });
    }
    const chosen = ideas.filter(([, , v]) => v.totals.calories_kcal && F.tastesMatch(v.tastes, taste)) // a drink with no energy is not a meal
      .sort((a, b) => (Number(b[2].in_pantry) - Number(a[2].in_pantry)) || (a[0] - b[0]) || (b[1] - a[1])).slice(0, args.limit).map(([, , v]) => v);
    const notes = ['Every idea already fits the person\'s day; the numbers are the app\'s. Add one with add_idea and its idea id.'];
    if (taste.length && !chosen.length) notes.push('Nothing that fits now has that taste. Say so, and offer ideas without the taste or for another meal.');
    return { date: day, meal: args.meal, taste, ideas: chosen, room: found.room_text ?? null, notes };
  }
  function getPantry(api, body) {
    argsOf(body, [], () => {});
    const items = api._pantrySorted().map((i) => api._pantryView(i));
    return { items: items.slice(0, MAX_PANTRY).map((i) => ({ name: i.name || i.food_name, food_id: i.food_id, place: i.place, home: i.home, on_hand_g: i.on_hand_g,
      packs: i.packs, best_before: i.best_before })), count: items.length,
    notes: items.length <= MAX_PANTRY ? [] : [`Only the first ${MAX_PANTRY} of ${items.length} items are listed.`] };
  }
  const planIdOf = (start, days, variant, meals) => `plan:${start}:${days}:${variant}:${meals ? MEAL_KEYS.filter((m) => meals.includes(m)).join(',') : 'all'}`;
  async function runPlanner(api, start, days, variant, meals) {
    const result = await api.handle('POST', '/api/guidance/plan-days', { start, days, variant, meals });
    if (result.status !== 'ok') refuse(`The app could not plan: ${result.message || 'meal planning is off'}`);
    return result;
  }
  function planMealView(api, meal) {
    const rows = meal.items.map((i) => [usable(api, i.food_id), Number(i.servings)]).filter(([row]) => row);
    return { meal: meal.meal, name: meal.name || meal.items.slice(0, 3).map((i) => i.name).join(', ') || null,
      tastes: F.mealTastes(rows.map(([row, s]) => foodTaste(row, s))), foods: meal.items.map((i) => `${i.name} (${i.portion_text})`), fits: meal.status ?? null };
  }
  const filled = (day) => day.meals.filter((m) => m.items && m.items.length);
  async function planDays(api, body) {
    const args = argsOf(body, ['start', 'days', 'meals', 'variant'], (c) => {
      c.date('start', { required: false });
      c.num('days', { def: PLAN_DAYS_MAX, ge: 1, le: PLAN_DAYS_MAX, int: true, nullable: false });
      c.choiceList('meals', MEAL_KEYS, { nonEmpty: 'List should have at least 1 item after validation, not 0' });
      c.num('variant', { def: 0, ge: 0, le: 4, int: true, nullable: false });
    });
    const start = args.start || todayStr();
    const meals = args.meals || null;
    const result = await runPlanner(api, start, args.days, args.variant, meals);
    const notes = ['Every meal fits its day; the numbers are the app\'s. Show the person the plan in short words; if they want it, call add_plan with the '
      + 'plan id. variant 1 to 4 gives another plan for the same days.'];
    if (result.days.some((d) => filled(d).length < d.meals.length)) notes.push('Some meals had nothing that fits; they are left out.');
    return { plan: planIdOf(start, args.days, args.variant, meals), start: result.start, end: result.end,
      days: result.days.map((d) => ({ date: d.date, meals: filled(d).map((m) => planMealView(api, m)) })),
      shopping_items: (((result.shopping || {}).items) || []).length, notes };
  }

  const TOOLS = { get_today: getToday, search_foods: searchFoods, check_meal: checkMeal, find_meals: findMeals, get_pantry: getPantry, plan_days: planDays };

  // ---------------------------------------------------------------------------
  // The cards (app/ai/chat_save.py). Nothing here writes.
  // ---------------------------------------------------------------------------
  // The same ID for the same request, so pressing Save twice adds nothing twice.
  function stableId(...parts) {
    const hash = KH.appleHealth.sha256Js(new TextEncoder().encode(`ask:${parts.join(':')}`)).slice(0, 16);
    hash[6] = (hash[6] & 0x0f) | 0x80; // eslint-disable-line no-bitwise -- a version 8 UUID (RFC 9562)
    hash[8] = (hash[8] & 0x3f) | 0x80; // eslint-disable-line no-bitwise
    const hex = Array.from(hash, (b) => b.toString(16).padStart(2, '0')).join('');
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  }
  function personQuestions(unresolved) {
    return unresolved.map((item) => {
      const food = J.clean(item.food || '', 100);
      const names = (item.alternatives || []).map((a) => J.clean(a.name || '', 80)).join('; ');
      const question = {
        no_match: `I could not find "${food}" in your foods. Try another name, or add it in Foods.`,
        several_matches: `Which one is "${food}"? ${names}`,
        unknown_food_id: `I could not use "${food}". Try another name.`,
        unknown_fdc_id: `I could not use "${food}". Try another name.`,
        usda_unavailable: `I could not look up "${food}" just now. Try again later, or add it in Foods.`,
        amount_too_large: `That amount of "${food}" looks too large. Check it.`,
        servings_only: J.clean(item.question || '', 300), unknown_unit: J.clean(item.question || '', 300),
      }[item.reason] || `I could not place "${food}".`;
      return { food, question };
    });
  }
  const unresolvedStep = (unresolved, tool, fields) => ({ questions: personQuestions(unresolved), result: { saved: false, ...fields, unresolved,
    notes: [`Nothing was saved, not even the items the app did find. Ask the person the questions in unresolved, then call ${tool} again with all the `
      + 'items (food_id, or fdc_id for a USDA food, where alternatives are listed).'] } });
  const card = (pending) => ({ pending, questions: [] });
  const itemView = (one, purpose) => ({ name: one.row.name, brand: one.row.brand, as_asked: asAsked(one.asked, one.unit), servings: pyRound(one.servings, 3),
    grams: one.grams === null ? null : pyRound(one.grams, 1), food_id: one.row.id, fdc_id: isNew(one) ? one.row.fdc_id : null, new_food: isNew(one),
    counted_as_treating_a_low: M.resolvePurpose(one.row, purpose) === 'hypo' });
  const importsOf = (placed) => [...new Set(placed.filter(isNew).map((one) => one.row.fdc_id))].sort((a, b) => a - b);
  const scaledOf = (placed) => placed.map((one) => scaleNutrients(one.row.nutrients, one.servings));
  const labelText = (text, max) => (text ? T.cleanText(text, { maxLen: max }) : null);

  function logArgs(body) {
    return argsOf(body, ['items', 'meal', 'date', 'status', 'purpose', 'group_name'], (c) => {
      itemsArg(c, 'items', 20);
      mealArg(c, { required: true });
      c.date('date', { required: false });
      c.choice('status', ['planned', 'eaten'], { def: 'eaten' });
      c.choice('purpose', ['hypo', 'none'], { nullable: true });
      c.str('group_name', { min: 1, max: GROUP_NAME_MAX });
    });
  }
  async function proposeLog(api, body, requestId) {
    const args = logArgs(body);
    const day = args.date || todayStr();
    const purpose = args.purpose ?? null;
    const [placed, unresolved] = await placeItems(api, args.items);
    if (unresolved.length) return unresolvedStep(unresolved, 'log_food', { date: day, meal: args.meal, status: args.status });
    const groupName = placed.length > 1 ? labelText(args.group_name, GROUP_NAME_MAX) : null;
    const entries = placed.map((one, i) => ({ date: day, meal: args.meal, food_id: one.row.id, status: args.status, client_id: stableId(requestId, i),
      ...(groupName ? { group_id: stableId(requestId, 'group'), group_name: groupName } : {}),
      ...(one.byGrams ? { grams: one.quantity } : { servings: one.servings }),
      ...(purpose ? { purpose } : {}), ...(isNew(one) ? { fdc_id: one.row.fdc_id } : {}) }));
    return card({ tool: 'log_food', date: day, meal: args.meal, status: args.status, purpose, group_name: groupName,
      items: placed.map((one) => itemView(one, purpose)), imports: importsOf(placed),
      numbers: [{ title: 'This adds', rows: A.totalsRows(totalsOf(scaledOf(placed))) }], payload: { entries } });
  }
  // models.check_source_url: an http(s) link with a host and no password. Kept as text; nothing opens it.
  function sourceUrl(c) {
    c.str('source_url', { min: 1, max: SOURCE_URL_MAX });
    if (!c.out.source_url) return;
    let url = null;
    try { url = new URL(c.out.source_url); } catch (e) { url = null; }
    if (/[\s\p{C}]/u.test(c.out.source_url) || !url || !['http:', 'https:'].includes(url.protocol) || !url.hostname || url.username || url.password) {
      c.err('source_url', 'Value error, source_url must be an http or https link');
    }
  }
  async function proposeRecipe(api, body) {
    const args = argsOf(body, ['name', 'ingredients', 'servings', 'source_url'], (c) => {
      c.str('name', { required: true, min: 1, max: RECIPE_NAME_MAX, nullable: false });
      itemsArg(c, 'ingredients', 30);
      c.num('servings', { required: true, gt: 0, le: MAX_RECIPE_SERVINGS });
      sourceUrl(c);
    });
    const name = labelText(args.name, RECIPE_NAME_MAX);
    if (!name) refuse('Give the recipe a name.');
    const [placed, unresolved] = await placeItems(api, args.ingredients);
    if (unresolved.length) return unresolvedStep(unresolved, 'save_recipe', { name });
    const scaled = scaledOf(placed);
    const url = args.source_url ?? null;
    return card({ tool: 'save_recipe', name, servings_made: args.servings, source_url: url, items: placed.map((one) => itemView(one, null)), imports: importsOf(placed),
      numbers: [{ title: 'Whole recipe', rows: A.totalsRows(totalsOf(scaled)) }, { title: 'Per serving', rows: A.totalsRows(totalsOf(scaled, args.servings)) }],
      payload: { name, items: placed.map((one) => ({ food_id: one.row.id, servings: one.servings, ...(isNew(one) ? { fdc_id: one.row.fdc_id } : {}) })),
        servings_made: args.servings, ...(url ? { source_url: url } : {}) } });
  }

  // planner_tools.log_args_for: an idea as the log_food call that adds it. A saved meal or two foods or more are one item.
  function ideaAsLog(api, body) {
    const args = argsOf(body, ['idea', 'meal', 'date', 'status', 'name'], (c) => {
      c.str('idea', { required: true, min: 6, max: 400, nullable: false });
      if (c.out.idea && !IDEA.test(c.out.idea)) c.err('idea', 'use an idea id exactly as find_meals gave it');
      mealArg(c, { required: true });
      c.date('date', { required: false });
      c.choice('status', ['planned', 'eaten'], { def: 'planned' });
      c.str('name', { min: 1, max: GROUP_NAME_MAX });
    });
    let name = args.name || null;
    let items;
    const rest = args.idea.slice(args.idea.indexOf(':') + 1);
    if (args.idea.startsWith('meal:')) {
      const [id, scale] = rest.split(':').map(Number);
      if (!(scale > 0 && scale <= 4)) refuse('That idea\'s size is not one the app offers.');
      const meal = api._templates.find((t) => t.id === id);
      if (!meal) refuse('That saved meal is not there any more. Call find_meals again.');
      name = name || meal.name;
      items = meal.items.map((i) => ({ food_id: i.food_id, amount: pyRound(i.servings * scale, 3), unit: 'serving' }));
    } else {
      items = rest.split('+').map((part) => part.split('x').map(Number)).map(([id, servings]) => {
        if (!(servings > 0 && servings <= MAX_SERVINGS)) refuse('That idea\'s amount is not one the app offers.');
        return { food_id: id, amount: servings, unit: 'serving' };
      });
    }
    if (!items.length) refuse('That idea has no foods. Call find_meals again.');
    for (const item of items) {
      const row = usable(api, item.food_id);
      if (!row) refuse('A food in that idea is not in the person\'s list any more. Call find_meals again.');
      item.food = T.cpSlice(row.name, 0, 100);
    }
    return { items, meal: args.meal, status: args.status, ...(args.date ? { date: args.date } : {}),
      ...(items.length > 1 && name ? { group_name: T.cpSlice(name, 0, GROUP_NAME_MAX) } : {}) };
  }

  async function proposePlan(api, body, requestId) {
    const args = argsOf(body, ['plan'], (c) => {
      c.str('plan', { required: true, min: 10, max: 80, nullable: false });
      if (c.out.plan && !PLAN.test(c.out.plan)) c.err('plan', 'use a plan id exactly as plan_days gave it');
    });
    const [, start, days, variant, meals] = args.plan.split(':');
    if (M.validDate(start)) refuse('Use a plan id exactly as plan_days gave it.');
    const result = await runPlanner(api, start, Number(days), Number(variant), meals === 'all' ? null : meals.split(','));
    const entries = [];
    let index = 0;
    for (const day of result.days) {
      for (const meal of filled(day)) {
        const name = T.cpSlice(String(meal.name || ''), 0, GROUP_NAME_MAX);
        const group = meal.items.length > 1 && name ? { group_id: stableId(requestId, 'plan', 'group', index), group_name: name } : {};
        index += 1;
        for (const item of meal.items) entries.push({ date: day.date, meal: meal.meal, food_id: item.food_id, servings: Number(item.servings), status: 'planned', ...group });
      }
    }
    if (!entries.length) refuse('Nothing in that plan fits. Call plan_days again with other choices.');
    if (entries.length > MAX_PLAN_ENTRIES) refuse(`That plan has more than ${MAX_PLAN_ENTRIES} foods. Plan fewer days or meals.`);
    const view = new Map();
    entries.forEach((entry, i) => {
      entry.client_id = stableId(requestId, 'plan', i);
      if (!view.has(entry.date)) view.set(entry.date, new Map());
      const ofDay = view.get(entry.date);
      if (!ofDay.has(entry.meal)) ofDay.set(entry.meal, { meal: entry.meal, name: entry.group_name ?? null, items: [] });
      ofDay.get(entry.meal).items.push({ name: api._food(entry.food_id).name, servings: pyRound(entry.servings, 3), grams: null });
    });
    const shown = [...view].sort(([a], [b]) => (a < b ? -1 : 1))
      .map(([date, ofDay]) => ({ date, meals: [...ofDay.values()].sort((a, b) => MEAL_KEYS.indexOf(a.meal) - MEAL_KEYS.indexOf(b.meal)) }));
    const scaled = entries.map((e) => scaleNutrients(api._food(e.food_id).nutrients, e.servings));
    return card({ tool: 'add_plan', start: shown[0].date, end: shown[shown.length - 1].date, status: 'planned', days: shown,
      items: shown.flatMap((d) => d.meals.flatMap((m) => m.items)), imports: [],
      numbers: [{ title: shown.length > 1 ? `These ${shown.length} days add` : 'This day adds', rows: A.totalsRows(totalsOf(scaled)) }], payload: { entries } });
  }

  // ---- change_entry (app/ai/chat_entry.py) --------------------------------------------------------
  const nameWords = (text) => String(text).toLowerCase().match(/[a-z0-9]+/g) || [];
  function entryScore(asked, name) {
    const have = nameWords(name);
    if (same(asked, have)) return 3;
    if (asked.every((w) => have.includes(w))) return 2;
    return asked.some((w) => have.includes(w)) ? 1 : 0;
  }
  function entryLine(row) {
    const size = row.grams != null ? `${pyRound(row.grams, 0)} g` : `${pyRepr(pyRound(row.servings, 2))} serving(s)`;
    return `${row.food_name} (${row.meal}, ${size}, ${row.status})`;
  }
  function findEntry(api, day, meal, asked) {
    const rows = api._fetchEntries({ start: day, end: day, meal });
    const where = `${day}${meal ? ` (${meal})` : ''}`;
    if (!rows.length) refuse(`There is nothing in the log on ${where}. Ask the person which day it was.`);
    const scores = rows.map((r) => entryScore(nameWords(asked), r.food_name));
    const best = Math.max(...scores);
    const found = best > 0 ? rows.filter((r, i) => scores[i] === best) : [];
    if (found.length === 1) return found[0];
    const listed = (found.length ? found : rows).slice(0, MAX_LISTED).map(entryLine).join('; ');
    if (!found.length) {
      refuse(`No entry on ${where} is called "${asked}". The entries there are: ${listed}. Call again with one of these names, or ask the person.`);
    }
    return refuse(`Several entries on ${where} fit "${asked}": ${listed}. Call again with the meal or the full name, or ask the person which one.`);
  }
  async function proposeEntry(api, body) {
    const args = argsOf(body, ['entry', 'date', 'meal', 'food', 'food_id', 'fdc_id', 'amount', 'unit'], (c) => {
      c.str('entry', { required: true, min: 1, max: 100, nullable: false });
      c.date('date', { required: false });
      mealArg(c, { nullable: true });
      c.str('food', { min: 1, max: 100 });
      foodArgs(c);
    });
    const newFood = args.food ?? null, newAmount = args.amount ?? null;
    if (newFood === null && newAmount === null) refuse('Say the new food, the new amount, or both.');
    if (newAmount === null && args.unit != null) refuse('A unit needs an amount.');
    const day = args.date || todayStr();
    const row = findEntry(api, day, args.meal ?? null, args.entry);
    const oldFood = api._food(row.food_id);
    if (!oldFood) refuse('That entry\'s food is gone. Ask the person to change it in the app.');
    const keepGrams = newAmount === null && row.grams != null;
    const item = newFood === null ? { food: row.food_name, food_id: row.food_id, amount: newAmount, unit: args.unit }
      : { food: newFood, food_id: args.food_id, fdc_id: args.fdc_id, amount: keepGrams ? row.grams : newAmount, unit: keepGrams ? 'g' : args.unit };
    let [placed, unresolved] = await placeItems(api, [item]);
    if (unresolved.length && keepGrams && ['servings_only', 'unknown_unit'].includes(unresolved[0].reason)) { // no usable weight: keep the servings
      [placed, unresolved] = await placeItems(api, [{ ...item, amount: null, unit: null }]);
      if (placed.length) placed[0].servings = row.servings;
    }
    if (unresolved.length) return unresolvedStep(unresolved, 'change_entry', { date: day, entry: row.food_name });
    const one = placed[0];
    const sameFood = !isNew(one) && one.row.id === row.food_id;
    if (sameFood && newFood !== null && newAmount === null) refuse('That is the food the entry already has. Say what to change.');
    const view = (name, brand, servings, grams) => ({ name, brand, servings: pyRound(servings, 3), grams: grams == null ? null : pyRound(grams, 1) });
    return card({ tool: 'change_entry', entry_id: row.id, date: row.date, meal: row.meal, status: row.status,
      before: view(row.food_name, oldFood.brand, row.servings, row.grams),
      after: { ...view(one.row.name, one.row.brand, one.servings, one.grams), food_id: one.row.id, fdc_id: isNew(one) ? one.row.fdc_id : null, new_food: isNew(one) },
      imports: importsOf(placed),
      numbers: [{ title: 'Before', rows: A.totalsRows(totalsOf([row.nutrients])) }, { title: 'After', rows: A.totalsRows(totalsOf(scaledOf([one]))) }],
      payload: { ...(sameFood ? {} : { food_id: one.row.id }),
        ...(one.grams !== null && one.byGrams ? { grams: pyRound(one.grams, 1) } : { servings: pyRound(one.servings, 4) }) },
      undo_payload: { food_id: row.food_id, ...(row.grams != null ? { grams: row.grams } : { servings: row.servings }) } });
  }

  // ---- add_to_list (app/ai/chat_shopping.py) ------------------------------------------------------
  const printable = (text) => S.cleanName(String(text).replace(/[\p{C}\p{Zl}\p{Zp}]|(?! )\p{Zs}/gu, ''));
  async function proposeList(api, body) {
    const args = argsOf(body, ['list', 'items'], (c) => {
      c.str('list', { min: 1, max: S.LIMITS.name });
      c.models('items', (item) => {
        item.str('name', { required: true, min: 1, max: S.LIMITS.item, nullable: false });
        item.str('amount', { def: '', max: S.LIMITS.amount, nullable: false });
        read(item, ['name', 'amount']);
      }, { minLength: 1 });
      if (c.out.items && c.out.items.length > MAX_LIST_ITEMS) c.err('items', `List should have at most ${MAX_LIST_ITEMS} items after validation, not ${c.out.items.length}`);
    });
    const items = args.items.map((i) => ({ name: printable(i.name), amount: printable(i.amount) })).filter((i) => i.name);
    if (!items.length) refuse('Give each item a name.');
    const { lists } = await api.handle('GET', '/api/shopping-lists');
    const choices = lists.map((l) => ({ id: l.id, name: l.name, shared: l.shared }));
    const wanted = args.list ? S.nameKey(args.list) : null;
    const found = (wanted ? choices.find((l) => S.nameKey(l.name) === wanted) : choices[0]) || null;
    return card({ tool: 'add_to_list', list_id: found ? found.id : null, new_list: found ? null : S.cleanName(args.list || 'My list').slice(0, S.LIMITS.name),
      lists: choices, items });
  }

  // ---- set_food_preference (app/ai/chat_preference.py) --------------------------------------------
  function proposePreference(api, body) {
    const args = argsOf(body, ['food_id', 'category', 'preference'], (c) => {
      c.num('food_id', { ge: 1, int: true, maxId: true });
      c.str('category', { min: 1, max: 100 });
      c.choice('preference', ['like', 'less', 'not_for_me', 'clear'], { required: true });
      if (!c.errors.length && (c.out.food_id == null) === (c.out.category == null)) c.err('', 'Value error, give exactly one of food_id and category');
    });
    const want = args.preference;
    const settled = (name, previous) => ((want === 'clear' ? ['none', 'neutral'].includes(previous) : previous === want)
      ? { result: { saved: false, changed: false, note: `The person ${want === 'clear' ? 'has nothing saved' : 'already has this choice'} for ${name}, so nothing `
        + 'needs confirming. Tell them so.' } } : null);
    if (args.food_id != null) {
      const row = usable(api, args.food_id);
      if (!row) refuse(`food_id ${args.food_id} is not one of the person's foods. Use search_foods and give the id of a result with in_app true, or use a category.`);
      const prefs = api._foodPreferences();
      const held = prefs.get(row.id) || null;
      const previous = held ? held.preference : 'none';
      const done = settled(row.name, previous);
      if (done) return done;
      if (want !== 'clear') {
        if (!held && prefs.size >= M.MAX_FOOD_PREFERENCES) {
          refuse(`The person's food preferences are full (${M.MAX_FOOD_PREFERENCES} foods), so nothing can be added. Tell them to remove one in Settings.`);
        }
        if (want === 'not_for_me' && [...prefs.values()].filter((p) => p.preference === want).length >= M.MAX_NOT_FOR_ME) {
          refuse(`The person's "Not for me" list is full (${M.MAX_NOT_FOR_ME} foods), so nothing can be added. Tell them to remove one in Settings.`);
        }
      }
      return card({ tool: 'set_food_preference', target: { kind: 'food', food_id: row.id, name: row.name, category: row.category }, preference: want, previous,
        previous_source: held ? held.source || 'person' : null, payload: want === 'clear' ? null : { preference: want, source: 'ask' } });
    }
    const known = api.handle('GET', '/api/foods/categories').categories;
    const key = (text) => T.casefold(text.split(/\s+/).filter(Boolean).join(' '));
    const name = known.includes(args.category) ? args.category : known.find((c) => key(c) === key(args.category));
    if (!name) refuse(`category must be one of the person's food groups: ${known.slice(0, CATEGORY_NAMES_SHOWN).map((c) => J.clean(c, 60)).join(', ')}.`);
    const setting = api._guidanceSetting('guidance') || {};
    const listed = (kind) => setting[GROUP_LISTS[kind]] || [];
    const previous = Object.keys(GROUP_LISTS).find((kind) => listed(kind).includes(name)) || 'none';
    const done = settled(name, previous);
    if (done) return done;
    if (want !== 'clear' && listed(want).length >= MAX_GROUP_NAMES) {
      refuse(`The person's list of food groups is full (${MAX_GROUP_NAMES}), so nothing can be added. Tell them to remove one in Settings.`);
    }
    return card({ tool: 'set_food_preference', target: { kind: 'group', name }, preference: want, previous, previous_source: null, payload: null });
  }

  const CARDS = { log_food: proposeLog, save_recipe: proposeRecipe, add_plan: proposePlan, change_entry: proposeEntry, add_to_list: proposeList,
    set_food_preference: proposePreference, add_idea: (api, body, requestId) => proposeLog(api, ideaAsLog(api, body), requestId) };

  // ---------------------------------------------------------------------------
  // What the loop calls. A refusal is a short message for the AI; anything else that goes wrong never ends the conversation.
  // ---------------------------------------------------------------------------
  async function guarded(work) {
    try { return await work(); } catch (e) {
      if (e instanceof ToolError) return { error: e.message };
      if (e instanceof M.ApiError) return { error: `${e.detail || e.message}` };
      if (KH.flags && KH.flags.DEBUG) console.error(e); // eslint-disable-line no-console
      return { error: A.PROMPT.CHAT_TOOL_FAILED };
    }
  }
  const runTool = (api, name, args) => guarded(async () => ({ result: await TOOLS[name](api, args) }));
  const propose = (api, name, args, requestId) => guarded(() => CARDS[name](api, Object.fromEntries(Object.entries(args).filter(([k]) => k !== 'request_key')), requestId));

  M.askHere = { runTool, propose, findFood, itemAmount, namedAs, keysOf, same }; // the last five: js/mock/voice.js
})();
