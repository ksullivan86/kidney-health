/* Kidney Diet Log — Make it: the order a saved meal is made in, its pictures, and turning a weight into servings (design note 40).

   Pure functions, no DOM and no network (tests/js/make_engine.test.mjs).

   * kindOf(meal): 'blend' for a smoothie or shake (made in a blender: liquid first, ice last), 'jar' for everything else
     (overnight oats, a bowl: the dry things first, then the liquid, then what goes on top).
   * groupOf(name): what kind of ingredient a food is, from words in its name. Only used to choose an order and a picture.
   * steps(meal): the items in the order to add them. The person's own order (meal.make_order, a list of food ids) wins; foods
     it does not name follow in the app's order. Each step keeps `index`, its place in meal.items, which is what
     POST /api/meals/{id}/apply takes `amounts` in.
   * picture(name) and mealPicture(meal): the file name of a drawing in img/make/, for a food or a saved meal with no photo.
   * forLater(meal, item): whether Meal prep leaves the food for the day the container is eaten.
   * targetGrams(item), servingsFor(grams, item): grams of the saved amount, and servings for a weighed amount (3 decimals). */
(() => {
  'use strict';
  const KH = (window.KH = window.KH || {});

  // [group, words]. The first group with a matching word wins, so the more exact names come first.
  const GROUPS = [
    ['ice', [/\bice\b/, /\bice cubes?\b/]],
    ['liquid', [/\bmilk\b/, /\bwater\b/, /\bjuice\b/, /\bkefir\b/, /\bcoffee\b/, /\btea\b/, /protein (shake|drink)/, /\bpremier\b/, /\bshake\b/, /\bdrink\b/, /\bbroth\b/]],
    ['nutbutter', [/(peanut|almond|cashew|nut|seed|sunflower) butter/, /\bnutella\b/, /\btahini\b/]],
    ['creamy', [/\by[oa]gh?urt\b/, /\bskyr\b/, /cottage cheese/, /\bavocado\b/, /\bbanana\b/]],
    ['greens', [/\bspinach\b/, /\bkale\b/, /\bgreens\b/, /\bchard\b/]],
    ['dry', [/\boats?\b/, /\boatmeal\b/, /\bchia\b/, /\bflax/, /\bhemp\b/, /protein powder/, /\bpowder\b/, /\bcollagen\b/, /\bcocoa\b/, /\bcinnamon\b/, /\bpsyllium\b/, /\bbran\b/]],
    ['fruit', [/berr(y|ies)\b/, /\bmango\b/, /\bpineapple\b/, /\bpeach(es)?\b/, /\bcherr(y|ies)\b/, /\bapple\b/, /\bpear\b/, /\bfruit\b/, /\bkiwi\b/, /\bgrapes?\b/, /\bmelon\b/, /\bpapaya\b/]],
    ['topping', [/\bgranola\b/, /\bnuts?\b/, /\balmonds?\b/, /\bwalnuts?\b/, /\bpecans?\b/, /\bcashews?\b/, /\bhoney\b/, /\bsyrup\b/, /coconut (flakes|shreds)/, /chocolate chips/, /cacao nibs/, /\bseeds?\b/, /\braisins?\b/]],
  ];
  // Where each group goes. Lower is added first; a food in no group goes in the middle.
  const ORDER = {
    blend: { liquid: 0, creamy: 1, nutbutter: 2, greens: 2, dry: 3, other: 3, topping: 4, fruit: 5, ice: 6 },
    jar: { dry: 0, liquid: 1, creamy: 2, nutbutter: 3, greens: 3, other: 3, fruit: 4, topping: 5, ice: 6 },
  };
  const FROZEN = /\bfrozen\b/;

  function words(name) { return String(name || '').toLowerCase(); }

  function groupOf(name) {
    const text = words(name);
    // "Oat milk", "almond milk": a milk, whatever it is made from.
    if (/\bmilk\b/.test(text) && !/milk chocolate|powder/.test(text)) return 'liquid';
    for (const [group, patterns] of GROUPS) if (patterns.some((p) => p.test(text))) return group;
    return 'other';
  }

  function kindOf(meal) {
    const text = words(meal && meal.name);
    if (/smoothie|shake|blend|frapp|slushie/.test(text)) return 'blend';
    return 'jar';
  }

  function rankOf(item, kind) {
    const name = item.food_name;
    let rank = ORDER[kind][groupOf(name)];
    if (kind === 'blend' && FROZEN.test(words(name))) rank = Math.max(rank, ORDER.blend.fruit); // frozen things go in near the end
    return rank;
  }

  function steps(meal) {
    const items = (meal && meal.items) || [];
    const kind = kindOf(meal);
    const all = items.map((item, index) => ({ item, index, rank: rankOf(item, kind) }))
      .filter((s) => !s.item.hidden);
    const auto = all.slice().sort((a, b) => a.rank - b.rank || a.index - b.index);
    const order = Array.isArray(meal && meal.make_order) ? meal.make_order : null;
    if (!order || !order.length) return auto.map(({ item, index }) => ({ item, index }));
    const out = [];
    const used = new Set();
    for (const foodId of order) {
      const found = auto.find((s) => !used.has(s.index) && Number(s.item.food_id) === Number(foodId));
      if (found) { used.add(found.index); out.push(found); }
    }
    for (const s of auto) if (!used.has(s.index)) out.push(s);
    return out.map(({ item, index }) => ({ item, index }));
  }

  // Drawings in img/make/ (each one is the person's to replace with a photo of the meal).
  const PICTURES = [
    ['ice', /\bice\b/],
    ['protein-shake', /protein (shake|drink)|\bpremier\b|\bshake\b/],
    ['milk', /\bmilk\b|\bkefir\b/],
    ['juice', /\bjuice\b/],
    ['coffee', /\bcoffee\b|\btea\b/],
    ['water', /\bwater\b/],
    ['peanut-butter', /butter\b|\bnutella\b|\btahini\b/],
    ['protein-powder', /powder|\bcollagen\b/],
    ['yogurt', /y[oa]gh?urt|\bskyr\b|cottage cheese/],
    ['oats', /\boats?\b|oatmeal|granola|\bbran\b/],
    ['chia', /\bchia\b|\bflax|\bhemp\b|\bseeds?\b/],
    ['banana', /\bbanana\b/],
    ['strawberry', /strawberr/],
    ['berries', /berr(y|ies)\b|\bcherr/],
    ['spinach', /spinach|\bkale\b|greens|\bchard\b/],
    ['avocado', /avocado/],
    ['honey', /\bhoney\b|\bsyrup\b/],
    ['nuts', /\bnuts?\b|almonds?\b|walnuts?|pecans?|cashews?/],
    ['apple', /\bapple\b|\bpear\b/],
    ['fruit', /mango|pineapple|peach|\bkiwi\b|grapes?|melon|papaya|\bfruit\b|\braisins?\b/],
    ['egg', /\beggs?\b/],
  ];

  function picture(name) {
    const text = words(name);
    if (/\bmilk\b/.test(text) && !/powder/.test(text)) return 'milk';
    for (const [file, pattern] of PICTURES) if (pattern.test(text)) return file;
    return 'food';
  }

  function mealPicture(meal) {
    const text = words(meal && meal.name);
    if (kindOf(meal) === 'blend') return 'smoothie';
    if (/\boats?\b|overnight|\bjar\b|parfait|chia pudding/.test(text)) return 'oats-jar';
    if (/\bbowl\b|porridge|cereal|salad/.test(text)) return 'bowl';
    return 'plate';
  }

  const round3 = (x) => Math.round(x * 1000) / 1000;

  function targetGrams(item) {
    const g = Number(item && item.serving_g);
    const servings = Number(item && item.servings);
    if (!Number.isFinite(g) || g <= 0 || !Number.isFinite(servings)) return null;
    return Math.round(g * servings * 10) / 10;
  }

  function servingsFor(grams, item) {
    const g = Number(item && item.serving_g);
    const w = Number(grams);
    if (!Number.isFinite(g) || g <= 0 || !Number.isFinite(w) || w < 0) return null;
    return round3(w / g);
  }

  // What the pantry has for a saved meal (owner, 2026-12-17: a menu "sorted by what can be made with ingredients and what needs
  // items added to a shopping list"). pantry: GET /api/pantry's items. An ingredient is on hand when a pantry item is the same
  // food and has at least the grams the meal uses; an item counted in mL or pieces only has to have some, since its grams are
  // not known. → { ready, missing: [{ food_id, name }] }. Hidden ingredients are left out.
  function stock(meal, pantry) {
    const have = new Map();
    for (const it of pantry || []) {
      if (it == null || it.food_id == null) continue;
      const known = it.unit === 'g' && it.on_hand_g != null ? Number(it.on_hand_g) : null;
      const prev = have.get(it.food_id) || { grams: 0, some: false };
      have.set(it.food_id, { grams: prev.grams + (known || 0), some: prev.some || (known == null ? Number(it.packs) > 0 || Number(it.open_g) > 0 : known > 0) });
    }
    const missing = [];
    for (const item of (meal && meal.items) || []) {
      if (item.hidden || item.food_id == null) continue;
      const need = item.serving_g ? Number(item.servings || 0) * Number(item.serving_g) : null;
      const h = have.get(item.food_id);
      const ok = h && (need == null || h.grams >= need - 0.05 || (h.grams === 0 && h.some));
      if (!ok) missing.push({ food_id: item.food_id, name: item.food_name || 'An ingredient' });
    }
    return { ready: missing.length === 0, missing };
  }

  // Which of the menu's three groups a meal goes in (owner, 2026-12-20: "in stock, partially stocked and need full restock"):
  // 'ready' when nothing is missing, 'few' when one or two things are missing and that is at most half of its ingredients,
  // else 'shop'. `result` is stock(meal, pantry).
  function stockGroup(meal, result) {
    const counted = ((meal && meal.items) || []).filter((it) => !it.hidden && it.food_id != null).length;
    const missing = result ? result.missing.length : counted;
    if (!missing) return 'ready';
    return missing <= 2 && missing * 2 <= counted ? 'few' : 'shop';
  }

  // Meal prep (design note 56): does this food wait for the day the container is eaten? A guess the person can change. The milk,
  // yogurt and ice of oats in a jar or of a shake do; what is cooked together stays together.
  function forLater(meal, item) {
    if (kindOf(meal) !== 'blend' && mealPicture(meal) !== 'oats-jar') return false;
    return ['liquid', 'creamy', 'ice'].includes(groupOf(item && item.food_name));
  }

  KH.make = { forLater, kindOf, groupOf, steps, picture, mealPicture, targetGrams, servingsFor, stock, stockGroup };
})();
