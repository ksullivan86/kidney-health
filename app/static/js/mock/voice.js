/* Kidney Diet Log — device mode only: what Siri may do on the log of this phone (owner, 2026-12-26; design note 67).

   The iPhone app's Siri actions (ios/KidneyHealth/Phone/VoiceIntents.swift) hold no rules. Each one sends a request to
   window.KHDevice.voice(json) and says what comes back:
       { op: 'log' | 'left' | 'water' | 'measure' | 'list' | 'undo' | 'names', key, text?, item?, topic?, kind?, locked, answers }
         → { state: 'done', say, changed }                              said aloud; the log is saved before this answer
         → { state: 'ask', slot, how: 'pick' | 'confirm' | 'text', ask, options? }   asked aloud, then sent again with answers[slot]
         → { state: 'stop', say }                                       nothing was saved
   Nothing is saved while a question is open. `key` is one per spoken request: the same key never saves twice.

   Rules:
   * Every read and write goes through the app's own routes, so limits, sync and the safety copy work as they do for a tap.
   * A food is saved without a question only when the words name one food for certain (js/mock/ask_here.js findFood) and the amount was
     said or is what the person had last time. Anything else is asked. What was saved is always said back.
   * The person's own foods come first, then USDA when it is on. No AI is used. Open Food Facts is not searched.
   * A food that treats a low is never held up by a question about it, and never warned about. When the person says it was for a low,
     nothing is asked at all: the low-treatment food that fits is saved, said back, and can be undone.
   * No advice: "left" says the numbers and the person's own targets. Nothing here speaks of insulin or medicine.
   * `locked` (the phone is locked, or the app's Face ID lock is on): nothing already in the log is read out.
   * The last thing Siri saved is kept with the log in _voiceLast, so "undo" can take it back. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  if (!KH.flags || KH.flags.DEVICE !== true || !M || !window.KHDevice) return;
  const V = KH.voiceText;
  const F = KH.askFood;
  const A = M.askHere;
  const R = KH.rules;
  const { NUT, NUTRIENT_KEYS, MEAL_KEYS } = R;
  const { todayStr, addDays, defaultMealForNow } = KH.util;
  const shortServing = (desc) => KH.guidanceEngine.M.shortServing(desc);

  const HISTORY_DAYS = 90;
  const USUAL_DAYS = 28;
  const MAX_ITEMS = 8;
  const MAX_PICKS = 5;
  const LARGE_SERVINGS = 10;
  const LARGE_GRAMS = 2000;
  const NAMES = 40;
  const NONE = 'none';
  const UNIT_WORD = { kcal: 'calories', g: 'grams', mg: 'milligrams', mL: 'milliliters' };
  const WATER = { sip: 4, glass: 8, large_glass: 12, bottle: 16.9 }; // US fluid ounces
  const app = () => KH.brand.name;
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o, k);

  class Ask extends Error { constructor(q) { super('ask'); this.q = q; } }
  class Stop extends Error {}
  const stop = (say) => { throw new Stop(say); };
  const joinAnd = (list) => (list.length < 2 ? list.join('') : `${list.slice(0, -1).join(', ')} and ${list[list.length - 1]}`);

  // ---- questions: each has a slot, and its answer comes back in `answers`
  function answer(req, slot, question) {
    if (own(req.answers, slot)) return req.answers[slot];
    throw new Ask({ slot, ...question });
  }
  function confirm(req, slot, ask) {
    if (answer(req, slot, { how: 'confirm', ask }) !== true) stop('OK. Nothing was saved.');
  }
  function pick(req, slot, ask, options) {
    const used = new Set();
    const shown = options.map((o) => { // two foods can have one name: every choice must sound different
      let name = o.name;
      for (const extra of [o.detail, ...Array.from({ length: options.length }, (_, i) => String(i + 2))]) {
        if (!used.has(name.toLowerCase())) break;
        if (extra) name = `${o.name}, ${extra}`;
      }
      used.add(name.toLowerCase());
      return { id: o.id, name };
    });
    const chosen = answer(req, slot, { how: 'pick', ask, options: [...shown, { id: NONE, name: 'None of these' }] });
    if (chosen === NONE || !options.some((o) => o.id === chosen)) stop(`OK. Nothing was saved. You can look it up in ${app()}.`);
    return chosen;
  }

  // ---- the log the person already has
  function history(api) {
    const from = addDays(todayStr(), -HISTORY_DAYS);
    const by = new Map();
    for (const e of api._fetchEntries({ start: from, end: todayStr(), status: 'eaten' })) {
      const row = by.get(e.food_id) || { count: 0, last: null };
      row.count += 1;
      if (!e.left_g) row.last = e; // "Left some" is not the usual amount
      by.set(e.food_id, row);
    }
    return by;
  }
  // The foods of one meal, on the day the person last had the set they have most often. null without two such days.
  function usualMeal(api, meal) {
    const today = todayStr();
    const days = new Map();
    for (const e of api._fetchEntries({ start: addDays(today, -USUAL_DAYS), end: addDays(today, -1), status: 'eaten', meal })) {
      if (e.purpose === 'hypo' || !api._food(e.food_id)) continue;
      if (!days.has(e.date)) days.set(e.date, []);
      days.get(e.date).push(e);
    }
    const sets = new Map();
    for (const rows of days.values()) { // oldest first, so the newest day's amounts stay
      const sign = rows.map((e) => e.food_id).sort((a, b) => a - b).join(',');
      sets.set(sign, { n: (sets.has(sign) ? sets.get(sign).n : 0) + 1, rows });
    }
    const best = [...sets.values()].filter((s) => s.n > 1).sort((a, b) => b.n - a.n || (a.rows[0].date < b.rows[0].date ? 1 : -1))[0];
    return best ? best.rows : null;
  }

  // ---- saying an amount
  const plain = (n) => { const r = Math.round(n * 100) / 100; return { 0.25: '1/4', 0.5: '1/2', 0.75: '3/4', 0.33: '1/3', 0.67: '2/3' }[r] || String(r); };
  // "1/2 cup" → { n: 0.5, unit: 'cup' }; null for a serving with no number.
  function measure(food) {
    const m = /^((?:\d+[ -])?\d+\/\d+|\d+(?:\.\d+)?)\s+(.+)$/.exec(shortServing(food.serving_desc).split(',')[0].trim());
    const n = m ? F.parseQuantity(m[1]) : null;
    return n ? { n, unit: m[2], bulk: /^(?:cups?|oz|ounces?|fl\.? ?oz|tbsps?|tsps?|tablespoons?|teaspoons?|g|ml|mL)\b/.test(m[2]) } : null;
  }
  // Siri reads "tbsp" letter by letter.
  const WORDS = [[/\bfl\.? ?oz\b/g, 'fluid ounce'], [/\boz\b/g, 'ounce'], [/\btbsp\b/g, 'tablespoon'], [/\btsp\b/g, 'teaspoon'], [/\bin\b(?=$|,)/g, 'inches']];
  const SINGLE = /(?:s|small|medium|large|regular|whole)$/;
  function aloud(text) {
    let t = String(text);
    for (const [re, word] of WORDS) t = t.replace(re, word);
    return t.replace(/(^|, )([\d.]+)( [a-z][a-z -]*?)(?=$|,)/g, (m, a, n, unit) => (Number(n) > 1 && !SINGLE.test(unit) ? `${a}${n}${unit}${/(?:ch|sh|x)$/.test(unit) ? 'es' : 's'}` : m));
  }
  function amountText(food, servings, grams) {
    if (grams != null) return KH.amount.isDrink(food) ? `${Math.round(grams)} milliliters` : `${plain(R.pyRound(grams, 1))} grams`;
    if (Math.abs(servings - 1) < 1e-9) return shortServing(food.serving_desc);
    const m = measure(food);
    return m ? `${plain(servings * m.n)} ${m.unit}` : R.fmtServings(servings);
  }
  const itemText = (it) => `${it.food.name}, ${aloud(it.amount || amountText(it.food, it.servings, it.grams))}`;
  const listText = (items) => items.map(itemText).join('; and ');

  // ---- finding the food
  async function usda(text) {
    try {
      const res = await KH.request('GET', `/api/foods/usda/search?q=${encodeURIComponent(text)}`);
      return (res.foods || []).slice(0, 4).map((f) => ({ id: `usda:${f.fdc_id}`, name: f.description, detail: f.brand || null }));
    } catch (e) { return []; } // off, no key, or no connection: the app's own foods only
  }
  async function findFood(api, req, i, text, past, low) {
    const slot = `food${i}`;
    if (own(req.answers, slot)) return chosenFood(api, req.answers[slot], text);
    const found = A.findFood(api, text);
    if (found.row) return { food: found.row, sure: found.how === 'name' || past.has(found.row.id) }; // "salad" is not surely potato salad
    const all = [...api._searchFoods(F.searchWords(text).join(' '), null, null, 25)];
    const wanted = A.keysOf(text);
    const had = all.filter((f) => past.has(f.id));
    // "Milk" is the one milk this person drinks. "Chocolate milk" is not: the words must be the food's own name.
    const mine = had.filter((f) => A.namedAs(f.name).some((n) => A.same(n, wanted)));
    if (mine.length === 1) return { food: api._food(mine[0].id), sure: true };
    const close = all.length ? [...had.sort((a, b) => past.get(b.id).count - past.get(a.id).count), ...all.filter((f) => !past.has(f.id))] : [];
    const treats = close.filter(isLowFood);
    if (low && close.length) return { food: api._food((treats[0] || close[0]).id), sure: true };
    if (treats.length && treats.length === close.length) return { food: api._food(treats[0].id), sure: true }; // "glucose"
    if (low) stop(`I could not find ${text} in your foods. Nothing was saved. Treat the low first and log it later.`);
    const options = close.slice(0, MAX_PICKS).map((f) => ({ id: `food:${f.id}`, name: f.name, detail: f.brand || shortServing(f.serving_desc) }));
    if (!options.length) {
      options.push(...await usda(text));
      for (const f of found.alternatives || []) if (options.length < 3) options.push({ id: `food:${f.food_id}`, name: f.name, detail: f.brand });
    }
    if (!options.length) stop(`I could not find ${text} in your foods. Nothing was saved. You can add it in ${app()}.`);
    pick(req, slot, `Which ${text} did you have?`, options);
    return null;
  }
  async function chosenFood(api, id, text) {
    const [kind, value] = String(id).split(':');
    if (kind === 'usda' && /^\d+$/.test(value)) {
      const here = api._foods.find((f) => f.source === 'usda' && f.fdc_id === Number(value) && api._foodVisible(f)); // fetched for the question before
      if (here) return { food: here, sure: true };
      const food = await KH.request('POST', '/api/foods/usda/import', { fdc_id: Number(value) });
      return { food: api._food(food.id), sure: true };
    }
    const food = kind === 'food' ? api._food(value) : null;
    if (!food || !api._foodVisible(food)) stop(`OK. Nothing was saved. You can look up ${text} in ${app()}.`);
    return { food, sure: true };
  }

  // ---- how much of it. { servings, grams } or { ask }
  const SCALED = { kilogram: ['g', 1000], kilo: ['g', 1000], kg: ['g', 1000], liter: ['ml', 1000], litre: ['ml', 1000], milliliter: ['ml', 1], millilitre: ['ml', 1],
    ml: ['ml', 1], pound: ['lb', 1], lb: ['lb', 1], lbs: ['lb', 1] };
  function amountOf(food, n, unit) {
    let word = F.normalizeUnit(unit || '');
    const m = measure(food);
    if (!word) {
      // "2 eggs" of "1 large", "4 crackers" of "5 crackers". "2 blueberries" of "1/2 cup" is a question, not a guess.
      if (!m) return /^\s*serving/i.test(food.serving_desc) || !/\d/.test(shortServing(food.serving_desc)) ? { servings: n, grams: null } : { ask: true };
      if (m.bulk) return m.n === 1 && KH.amount.gramsPerMl(food) && (food.flags || []).includes('counts_as_fluid') ? { servings: n, grams: null } : { ask: true };
      return { servings: n / m.n, grams: null };
    }
    if (word === 'oz' && (food.flags || []).includes('counts_as_fluid')) word = 'fl oz'; // 8 ounces of coffee
    if (own(SCALED, word)) { n *= SCALED[word][1]; word = SCALED[word][0]; }
    const grams = (id) => { const g = KH.off.weightKnown(food) ? KH.amount.toGrams(n, id, food) : null; return g ? { servings: g / food.serving_g, grams: g } : null; };
    if (word === 'g') return grams('g') || { ask: true };
    if (word === 'lb' || word === 'ml') return grams(word) || { ask: true };
    const size = A.itemAmount(food, n, word);
    if (!size.reason) return { servings: size.servings, grams: null };
    if (size.reason === 'amount_too_large') return { ask: true };
    return grams({ oz: 'oz', 'fl oz': 'floz', cup: 'cup', tbsp: 'tbsp', tsp: 'tsp' }[word]) || { ask: true };
  }
  function howMuch(api, req, i, food, asked, past, low) {
    const slot = `amount${i}`;
    let size = null, sure = true, said = null;
    if (asked.amount != null && !(asked.article && (!measure(food) || measure(food).n === 1))) {
      size = amountOf(food, asked.amount, asked.unit);
      said = asked;
    } else {
      const last = past.get(food.id) && past.get(food.id).last;
      if (last) size = { servings: last.servings, grams: last.grams };
      else { size = { servings: 1, grams: null }; sure = false; }
    }
    if (size.ask && (low || isLowFood(food))) { size = { servings: 1, grams: null }; said = null; } // never a question while a low is treated; said back
    if (size.ask) {
      const text = answer(req, slot, { how: 'text', ask: `How much ${food.name}? One serving is ${aloud(shortServing(food.serving_desc))}.` });
      const again = V.amountOnly(text);
      size = again ? (/^serving/.test(String(again.unit || 'serving')) ? { servings: again.amount, grams: null } : amountOf(food, again.amount, again.unit)) : { ask: true };
      if (size.ask) stop(`I did not get the amount of ${food.name}. Nothing was saved.`);
      said = again;
    }
    if (!(size.servings > 0) || size.servings > 1000) stop('That amount does not look right. Nothing was saved.');
    const unit = said && said.unit && said.amount ? `${plain(said.amount)} ${said.unit}` : null; // their own words back
    return { food, servings: size.servings, grams: size.grams, amount: unit, sure, large: size.servings > LARGE_SERVINGS || size.servings * food.serving_g > LARGE_GRAMS };
  }

  // ---- saving
  // Every write goes through here, so an error halfway never says that nothing was saved.
  async function write(req, method, path, body) {
    const res = await KH.request(method, path, body);
    req.wrote = true;
    return res;
  }
  // Saves the log on the phone, and only then answers that it is done.
  async function kept(say) {
    const saved = await M.local.flush();
    if (saved && (saved.error || saved.conflict)) stop(`I could not save that on this phone. Open ${app()} and check Today.`);
    if (KH.app && KH.app.logChanged) KH.app.logChanged(); // an open screen shows it
    return { state: 'done', say, changed: true };
  }
  const remember = (api, req, say, what, items) => { api._voiceLast = { key: req.key, at: new Date().toISOString(), say, what, items }; };
  // What the food's own warnings say when it should never be eaten with kidney disease (star fruit), in the app's words.
  function neverText(entries) {
    const out = new Set();
    for (const e of entries) if (e.purpose !== 'hypo') for (const w of e.warnings || []) if (w.flag === 'avoid_ckd') out.add(w.message);
    return out.size ? ` ${[...out].join(' ')}` : '';
  }
  async function saveFoods(api, req, meal, items, low) {
    const date = todayStr();
    const res = await write(req, 'POST', '/api/log/batch', { entries: items.map((it) => ({ date, meal, food_id: it.food.id, status: 'eaten', ...(low ? { purpose: 'hypo' } : {}),
      ...(it.grams != null ? { grams: it.grams } : { servings: it.servings }) })) });
    const say = `${low ? 'Logged as a low treatment' : `Logged for ${meal}`}: ${listText(items)}.${neverText(res.entries)}`;
    remember(api, req, say, `${joinAnd(items.map((it) => it.food.name))} from ${meal}`, res.entries.map((e) => ({ type: 'entry', id: e.id, version: e.version, was: null })));
    return kept(say);
  }
  const needsUnlock = () => stop(`Your log is private while this is locked. Open ${app()} and try again.`);

  async function log(api, req) {
    let said = V.heard(req.text || '', app());
    let whole = null; // a food or a saved meal chosen by name in the phrase itself
    const id = String(req.item || '');
    let m = /^(usual|planned):(\w+)$/.exec(id);
    if (m) said = { text: '', meal: MEAL_KEYS.includes(m[2]) ? m[2] : null, special: { kind: m[1], meal: MEAL_KEYS.includes(m[2]) ? m[2] : null } };
    m = /^(food|meal):(\d+)\|(.*)$/.exec(id);
    if (m) { // the name goes with the number: after Start over the same number can be another food
      const rows = (m[1] === 'food' ? api._foods : api._templates).filter((x) => x.name === m[3] && (m[1] === 'meal' || (!x.hidden && api._foodVisible(x))));
      const row = rows.find((x) => x.id === Number(m[2])) || (rows.length === 1 ? rows[0] : null);
      if (row) whole = { kind: m[1], row };
      else said = { text: m[3].toLowerCase().replace(/,/g, ' ').replace(/\s+/g, ' '), meal: null, special: null };
    }
    const meal = said.meal || defaultMealForNow();
    const past = history(api);

    if (said.special) {
      if (req.locked) needsUnlock();
      const which = said.special.meal || meal;
      if (said.special.kind === 'planned') return logPlanned(api, req, which);
      const rows = usualMeal(api, which);
      if (!rows) stop(`I do not know your usual ${which} yet. I look for the same foods on two days in the last four weeks. Nothing was saved.`);
      const items = rows.map((e) => ({ food: api._food(e.food_id), servings: e.servings, grams: e.grams != null && KH.off.weightKnown(api._food(e.food_id)) ? e.grams : null }));
      confirm(req, 'ok', `Your usual ${which} is ${listText(items)}. Log it?`);
      return saveFoods(api, req, which, items);
    }
    if (whole && whole.kind === 'meal') return logSaved(api, req, meal, whole.row);
    if (whole) {
      const one = howMuch(api, req, 0, whole.row, { amount: null }, past);
      if (!one.sure && !isLowFood(one.food)) confirm(req, 'ok', `Log ${itemText(one)} for ${meal}?`);
      return saveFoods(api, req, meal, [one]);
    }
    if (!said.text) stop('I did not hear a food. Nothing was saved.');
    if (/\b(?:insulin|humalog|novolog|lantus)\b/.test(said.text)) stop('I only log food and drink. Nothing was saved.');

    const saved = api._templates.filter((t) => t.items.length && A.same(A.keysOf(t.name), A.keysOf(said.text)));
    if (saved.length === 1 && !A.findFood(api, said.text).row) return logSaved(api, req, meal, saved[0]);

    // "Mac and cheese" is one food when some food has all its words; "eggs and toast" is two.
    let texts = V.parts(said.text);
    if (texts.length > 1) {
      const one = V.portion(said.text);
      if (/\b(?:and|with)\b/.test(said.text) && (V.oneDish(said.text) || api._searchFoods(one.food, null, null, 1).length)) texts = [said.text];
    }
    if (texts.length > MAX_ITEMS) stop(`That is more than ${MAX_ITEMS} foods at once. Nothing was saved. Try a few at a time.`);
    const items = [];
    for (const [i, text] of texts.entries()) {
      const asked = V.portion(text);
      if (!asked.food) stop('I did not hear a food. Nothing was saved.');
      const { food, sure } = await findFood(api, req, i, asked.food, past, said.low); // eslint-disable-line no-await-in-loop -- one question at a time
      const one = howMuch(api, req, i, food, asked, past, said.low);
      items.push({ ...one, sure: one.sure && sure });
    }
    if (!said.low && items.some((it) => (!it.sure || it.large) && !isLowFood(it.food))) confirm(req, 'ok', `Log ${listText(items)} for ${meal}?`);
    return saveFoods(api, req, meal, items, said.low);
  }
  const isLowFood = (food) => M.resolvePurpose(food, null) === 'hypo';

  async function logSaved(api, req, meal, saved) {
    const n = saved.items.length;
    confirm(req, 'ok', `Log your saved meal ${saved.name}, ${n} ${n === 1 ? 'food' : 'foods'}, for ${meal}?`);
    const { entries } = await write(req, 'POST', `/api/meals/${saved.id}/apply`, { date: todayStr(), meal, status: 'eaten', scale: 1 });
    const say = `Logged for ${meal}: ${saved.name}, ${n} ${n === 1 ? 'food' : 'foods'}.${neverText(entries)}`;
    remember(api, req, say, `${saved.name} from ${meal}`, entries.map((e) => ({ type: 'entry', id: e.id, version: e.version, was: null })));
    return kept(say);
  }
  async function logPlanned(api, req, meal) {
    const rows = api._fetchEntries({ start: todayStr(), end: todayStr(), status: 'planned', meal });
    if (!rows.length) stop(`Nothing is planned for ${meal} today. Nothing was saved.`);
    const names = joinAnd(rows.map((e) => e.food_name));
    confirm(req, 'ok', `Your planned ${meal} is ${names}. Mark it as eaten?`);
    const done = [];
    for (const e of rows) done.push(await write(req, 'PUT', `/api/log/${e.id}`, { status: 'eaten' })); // eslint-disable-line no-await-in-loop
    const say = `Marked as eaten for ${meal}: ${names}.${neverText(done)}`;
    remember(api, req, say, `the eaten mark on your planned ${meal}`, done.map((e) => ({ type: 'entry', id: e.id, version: e.version, was: 'planned' })));
    return kept(say);
  }

  async function water(api, req) {
    const food = api._foods.find((f) => f.source === 'builtin' && f.name === 'Water, tap');
    if (!food || !own(WATER, req.item)) stop('I did not get how much water. Nothing was saved.');
    const ounces = WATER[req.item];
    const grams = KH.amount.toGrams(ounces, 'floz', food);
    const meal = defaultMealForNow();
    const { entries } = await write(req, 'POST', '/api/log/batch', { entries: [{ date: todayStr(), meal, food_id: food.id, grams, status: 'eaten' }] });
    const say = `Logged ${ounces} fluid ounces of water, ${Math.round(grams)} milliliters.`;
    remember(api, req, say, `${ounces} fluid ounces of water`, entries.map((e) => ({ type: 'entry', id: e.id, version: e.version, was: null })));
    return kept(say);
  }

  // ---- weight and blood pressure
  async function measured(api, req) {
    const user = api._currentUser();
    const now = new Date();
    const time = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
    const onDialysis = api._profileView().dialysis === 'hemodialysis';
    const bp = req.kind === 'pressure';
    const byClock = now.getHours() < 12 ? 'morning' : bp && now.getHours() >= 17 ? 'evening' : 'other';
    const when = () => (onDialysis ? pick(req, 'when', 'When was this taken?', KH.bodyUi.contextChoices(bp ? 'bp' : 'weight', true).map(([id, name]) => ({ id, name }))) : byClock);
    if (bp) {
      const got = V.pressure(req.text || '');
      if (!got) stop('I did not get two numbers, such as 120 over 80. Nothing was saved.');
      const context = when();
      const row = await write(req, 'POST', '/api/body/blood-pressure', { date: todayStr(), time, ...got, context, note: '' });
      const flag = KH.bodyRules.bpFlag(got.systolic, got.diastolic);
      const read = `${got.systolic} over ${got.diastolic}${got.pulse ? `, pulse ${got.pulse}` : ''}`;
      const say = `Logged blood pressure ${read}.${flag ? ` ${flag.text}` : ''}`;
      remember(api, req, say, `blood pressure ${read}`, [{ type: 'blood-pressure', id: row.id, updated: row.updated_at }]);
      return kept(say);
    }
    const unit = api._effectiveSetting('user.units.weight', user.id).value;
    const got = V.weight(req.text || '', unit);
    const L = KH.bodyRules.LIMITS;
    if (!got || got.kg < L.min_kg || got.kg > L.max_kg) stop('I did not get a weight. Nothing was saved.');
    const read = `${plainOne(got.said)} ${got.unit === 'lb' ? 'pounds' : 'kilograms'}`;
    const last = api._weightsOf(user.id).slice().sort(KH.bodyRules.compareRows).pop();
    // A misheard number or unit: far from the last one. The last weight itself is not read out.
    if (last && Math.abs(got.kg - last.kg) / last.kg > 0.05) confirm(req, 'ok', `I heard ${read}. That is quite different from last time. Is it right?`);
    else if (!last) confirm(req, 'ok', `Log your weight as ${read}?`);
    const context = when();
    const row = await write(req, 'POST', '/api/body/weights', { date: todayStr(), time, kg: got.kg, context, note: '' });
    const summary = req.locked ? null : await KH.request('GET', `/api/body/summary?date=${todayStr()}`).catch(() => null); // the weight is saved by now
    const flag = summary && summary.weight && summary.weight.alarm && summary.weight.alarm.flag;
    const say = `Logged weight ${read}.${flag ? ` ${flag.text}` : ''}`;
    remember(api, req, say, `weight ${read}`, [{ type: 'weights', id: row.id, updated: row.updated_at }]);
    return kept(say);
  }
  const plainOne = (n) => String(Math.round(n * 10) / 10);

  // ---- the shopping list
  async function list(api, req) {
    const text = V.digits(req.text || '').replace(/[.!?]+$/, '').replace(/^(?:please )?(?:add|put|buy|get) /, '');
    const names = (/\b(?:mac|macaroni) and cheese\b|\bhalf and half\b|\bsalt and pepper\b/.test(text) ? text.split(/\s*,\s*/) : V.parts(text)).slice(0, 20);
    if (!names.length) stop('I did not hear what to add. Nothing was saved.');
    const { lists } = await KH.request('GET', '/api/shopping-lists');
    const to = lists[0];
    const there = (await KH.request('GET', `/api/shopping-lists/${to.id}`)).items; // the server's while paired (js/mock/server_shopping.js)
    const items = [];
    for (const name of names) {
      const before = there.find((i) => !i.ticked && KH.shoppingRules.nameKey(i.name) === KH.shoppingRules.nameKey(name));
      const amount = before ? before.amount : null;
      const { item, merged } = await write(req, 'POST', `/api/shopping-lists/${to.id}/items`, { name }); // eslint-disable-line no-await-in-loop
      items.push({ type: 'list', list: to.id, id: item.id, was: merged ? amount : null, merged, updated: item.updated_at });
    }
    const say = `Added to ${to.name}: ${joinAnd(names)}.`;
    remember(api, req, say, `${joinAnd(names)} from ${to.name}`, items);
    return kept(say);
  }

  // ---- what is left today
  // The number Today shows for a nutrient, and whether it is an amount to reach or one to stay under. `range`: the person set a min
  // and a max, so both are said. Without kidney disease the min is then what there is to reach; sodium, saturated fat and sugars stay limits.
  function goalOf(api, key, item) {
    const kidney = KH.activityRules.hasKidneyDisease(api._profileView());
    const range = KH.ui.showsRange(key, item.min, item.target, kidney);
    const reach = range ? !kidney && !['sodium_mg', 'sat_fat_g', 'sugar_g'].includes(key) && Number(item.value || 0) <= item.target : R.isToReach(key, item, kidney);
    return { goal: reach ? item.min : item.target, reach, range };
  }
  function leftLine(api, day, key) {
    const n = NUT[key];
    const item = day.status[key];
    const unit = UNIT_WORD[n.unit];
    const num = (v) => R.fmtNum(v, key);
    const label = n.label;
    if (!item) return `${label}: ${num(day.totals[key])} ${unit} so far. You have no target for it.`;
    const { goal, reach, range } = goalOf(api, key, item);
    const word = range ? 'max' : reach ? 'target' : R.statusWord(key, item);
    const gap = R.roundValue(key, goal - item.value);
    const start = `${label}: ${num(item.value)} of ${range ? `${num(item.min)} to ${num(item.target)}` : num(goal)} ${unit}.`;
    if (gap <= 0 && reach) return `${start} ${range ? 'You are on target' : 'You have reached your target'}.`;
    if (gap < 0) return `${start} That is ${num(-gap)} over your ${word}.`;
    return gap === 0 ? `${start} That is your ${word}.` : `${start} ${num(gap)} left${range ? ` to your ${reach ? 'min' : 'max'}` : ''}.`;
  }
  function left(api, req) {
    if (req.locked) needsUnlock();
    const day = api._day(todayStr());
    const planned = day.counts.planned ? ' Planned food is not counted.' : '';
    const missing = (keys) => {
      const n = keys.filter((k) => day.unknown[k]);
      return n.length ? ` Some foods did not list ${joinAnd(n.map((k) => NUT[k].label.toLowerCase()))}, so the real ${n.length > 1 ? 'numbers are' : 'number is'} higher.` : '';
    };
    if (NUTRIENT_KEYS.includes(req.topic)) return { state: 'done', say: `${leftLine(api, day, req.topic)}${missing([req.topic])}${planned}`, changed: false };
    const keys = NUTRIENT_KEYS.filter((k) => day.status[k]);
    if (!keys.length) stop(`You have no daily targets yet. Set them in Profile in ${app()}.`);
    const goals = Object.fromEntries(keys.map((k) => [k, goalOf(api, k, day.status[k])]));
    const gap = (k) => R.roundValue(k, goals[k].goal - day.status[k].value);
    const reached = keys.filter((k) => goals[k].reach && gap(k) <= 0);
    const over = keys.filter((k) => !goals[k].reach && gap(k) < 0);
    const rest = keys.filter((k) => !over.includes(k) && !reached.includes(k));
    const remains = (k) => `${R.fmtNum(gap(k), k)} ${k === 'calories_kcal' ? 'calories' : `${UNIT_WORD[NUT[k].unit]} of ${NUT[k].label.toLowerCase()}`}`;
    const says = [];
    if (rest.length) says.push(`Left today: ${joinAnd(rest.map(remains))}.`);
    if (reached.length) says.push(`Target reached: ${joinAnd(reached.map((k) => NUT[k].label.toLowerCase()))}.`);
    if (over.length) says.push(`Over your target: ${joinAnd(over.map((k) => `${NUT[k].label.toLowerCase()} by ${R.fmtNum(-gap(k), k)} ${UNIT_WORD[NUT[k].unit]}`))}.`);
    const next = day.entries.filter((e) => e.status === 'planned');
    const order = ['breakfast', 'lunch', 'snack', 'dinner'];
    const meal = order.slice(order.indexOf(defaultMealForNow())).find((k) => next.some((e) => e.meal === k));
    if (meal) says.push(`Next on your plan: ${meal}, ${joinAnd(next.filter((e) => e.meal === meal).map((e) => e.food_name))}.`);
    return { state: 'done', say: `${says.join(' ')}${missing(keys)}${planned}`, changed: false };
  }

  // ---- taking back the last thing Siri saved
  async function undo(api, req) {
    if (req.locked) needsUnlock();
    const last = api._voiceLast;
    if (!last || !Array.isArray(last.items) || !last.items.length) stop('There is nothing from Siri to undo.');
    const changed = `You changed that after Siri saved it, so I left it as it is. You can change it in ${app()}.`;
    const lists = new Map(); // the lists as they are now, the server's while paired
    for (const id of new Set(last.items.filter((it) => it.type === 'list').map((it) => it.list))) {
      lists.set(id, (await KH.request('GET', `/api/shopping-lists/${id}`).catch(() => ({ items: [] }))).items); // eslint-disable-line no-await-in-loop -- one list, as a rule
    }
    const rowOf = (it) => (it.type === 'entry' ? api._entry(it.id) : it.type === 'weights' ? api._weights.find((r) => r.id === it.id)
      : it.type === 'blood-pressure' ? api._readings.find((r) => r.id === it.id) : lists.get(it.list).find((r) => r.id === it.id));
    if (last.items.some((it) => !rowOf(it))) stop(changed);
    if (last.items.some((it) => (it.type === 'entry' && api._entryView(rowOf(it)).version !== it.version) || (it.type !== 'entry' && rowOf(it).updated_at !== it.updated))) stop(changed);
    confirm(req, 'ok', `Take off ${last.what}?`);
    for (const it of [...last.items].reverse()) { /* eslint-disable no-await-in-loop -- in order, one at a time */
      if (it.type === 'entry') await (it.was ? write(req, 'PUT', `/api/log/${it.id}`, { status: it.was }) : write(req, 'DELETE', `/api/log/${it.id}`));
      else if (it.type === 'list') await (it.merged ? write(req, 'PATCH', `/api/shopping-lists/${it.list}/items/${it.id}`, { amount: it.was || '' }) : write(req, 'DELETE', `/api/shopping-lists/${it.list}/items/${it.id}`));
      else await write(req, 'DELETE', `/api/body/${it.type}/${it.id}`);
    } /* eslint-enable no-await-in-loop */
    const say = `Done. I took off ${last.what}.`;
    remember(api, req, say, '', []);
    return kept(say);
  }

  // The names Siri may hear in one sentence ("Log coffee in …"): saved meals, the usual and planned meals, and the foods logged most.
  // `name` is what a person says; two foods never get the same one. Empty while the app's lock is on.
  function names(api, req) {
    if (req.locked) return { state: 'done', say: '', changed: false, names: [] };
    const out = [];
    const used = new Set();
    const add = (id, name, full) => { const k = name.toLowerCase(); if (name && !used.has(k)) { used.add(k); out.push({ id, name, full: full || name }); return true; } return false; };
    for (const meal of ['breakfast', 'lunch', 'dinner']) { add(`usual:${meal}`, `my usual ${meal}`); add(`planned:${meal}`, `my planned ${meal}`); }
    for (const t of api._templates.filter((x) => x.items.length).slice(-15)) add(`meal:${t.id}|${t.name}`, t.name);
    const foods = [...history(api)].sort((a, b) => b[1].count - a[1].count).map(([id]) => api._food(id)).filter((f) => f && !f.hidden && api._foodVisible(f));
    for (const f of foods) {
      if (out.length >= NAMES) break;
      const p = f.name.split(',').map((x) => x.trim()).filter(Boolean);
      const id = `food:${f.id}|${f.name}`;
      // "Coffee, brewed" → "Coffee"; a second milk → "skim milk"; else the whole name
      if (!add(id, p[0], f.name) && !(p[1] && add(id, `${p[1]} ${p[0]}`.toLowerCase(), f.name))) add(id, f.name, f.name);
    }
    return { state: 'done', say: '', changed: false, names: out };
  }

  const OPS = { log, left, water, measure: measured, list, undo, names };

  async function ready() {
    for (let waited = 0; waited < 12000; waited += 50) {
      if (M.local && M.local.on()) return true;
      await new Promise((r) => { setTimeout(r, 50); });
    }
    return false;
  }
  let turn = Promise.resolve(); // one request at a time
  async function run(json) {
    let req;
    try { req = JSON.parse(String(json)); } catch (e) { return { state: 'stop', say: 'I did not get that. Nothing was saved.' }; }
    if (!req || !own(OPS, req.op) || typeof req.key !== 'string' || !req.key) return { state: 'stop', say: 'I did not get that. Nothing was saved.' };
    req.answers = req.answers && typeof req.answers === 'object' ? req.answers : {};
    if (!(await ready())) return { state: 'stop', say: `I could not open your log. Nothing was saved. Open ${app()} once, then try again.` };
    const api = M.instance;
    if (!(api._deviceSetup && api._deviceSetup.done === true) && !api._entries.length) return { state: 'stop', say: `Open ${app()} and finish the setup first. Nothing was saved.` };
    if (M.local.status().conflict) return { state: 'stop', say: `Close ${app()} fully and open it again. Nothing was saved.` };
    if (api._voiceLast && api._voiceLast.key === req.key) return kept(api._voiceLast.say).catch((e) => ({ state: 'stop', say: e.message })); // asked again after a lost answer
    try { return await OPS[req.op](api, req); } catch (e) {
      if (e instanceof Ask) return { state: 'ask', ...e.q };
      if (e instanceof Stop) return { state: 'stop', say: e.message };
      if (req.wrote) return { state: 'stop', say: `Something went wrong and only part of that was saved. Open ${app()} to check.` };
      return { state: 'stop', say: `That did not work, so nothing was saved. Try it in ${app()}.` };
    }
  }
  function voice(json) {
    const mine = turn.then(() => run(json), () => run(json));
    turn = mine;
    return mine.then((out) => JSON.stringify(out));
  }
  window.KHDevice.voice = voice;
  M.voice = { usualMeal, amountOf };
})();
