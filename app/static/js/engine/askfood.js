/* Kidney Diet Log — how Ask reads amounts and tastes when no server answers (design note 59): the browser twins of
   app/mcp/measures.py and app/guidance/taste.py. Python is the reference and explains the rules.

   * splitAmount: "2 slices of toast" -> toast, 2, slices. foodMeasures and servingsPerUnit: "2 cups" of a food served as "1/2 cup"
     is 4 servings. A measure the food does not list is a question for the person, never a guess.
   * foodTastes and mealTastes: savory, sweet or fruity, worked out from the name, the food group and the sugar.

   Pure. tests/data/ask_vectors.json pins this file. Needs textclean.js, aijudge.js and guidance/messages.js first.
   Exposes KH.askFood. */
(() => {
  'use strict';
  const root = typeof window !== 'undefined' ? window : globalThis;
  const KH = root.KH || (root.KH = {});
  const T = KH.textclean;
  const J = KH.aiJudge;
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o, k);

  // ---- amounts (app/mcp/measures.py) --------------------------------------------------------------
  const FRACTIONS = { '½': 0.5, '¼': 0.25, '¾': 0.75, '⅓': 1 / 3, '⅔': 2 / 3, '⅛': 0.125 };
  const QUANTITY = String.raw`(?:\d+(?:[.,]\d+)?(?:(?:\s*-\s*|\s+)\d+/\d+|/\d+)?[½¼¾⅓⅔⅛]?|[½¼¾⅓⅔⅛])`;
  const TEXT_UNITS = String.raw`g|grams?|gr|oz|ounces?|fl\.?\s?oz|fluid ounces?|cups?|tbsps?|tbs|tablespoons?|tsps?|teaspoons?|slices?|`
    + String.raw`pieces?|servings?|portions?|cans?|bowls?|glass(?:es)?|bottles?|containers?|small|medium|large|whole`;
  const SYNONYMS = {
    tablespoon: 'tbsp', tbs: 'tbsp', tbl: 'tbsp', tbsp: 'tbsp', teaspoon: 'tsp', tsp: 'tsp', ounce: 'oz', oz: 'oz',
    'fluid ounce': 'fl oz', 'fl oz': 'fl oz', 'fl. oz': 'fl oz', 'fl.oz': 'fl oz', floz: 'fl oz', gram: 'g', gr: 'g', g: 'g',
    serving: 'serving', portion: 'serving', serve: 'serving',
  };
  const SECONDARY = new Set(['oz', 'fl oz', 'cup', 'tbsp', 'tsp']);
  const SIZE_WORDS = ['small', 'medium', 'large', 'extra large', 'whole', 'jumbo'];
  const WORD_NUMBERS = { a: 1, an: 1, one: 1, two: 2, three: 3 };
  const FILLER = new Set(['a', 'an', 'the', 'some', 'of', 'my']);
  const RX = {
    QUANTITY: J.pyRe(String.raw`^\s*(${QUANTITY})\s*(.*?)\s*$`),
    WHOLE_QUANTITY: J.pyRe(`^${QUANTITY}$`),
    LEADING: J.pyRe(String.raw`^\s*(${QUANTITY}|an?|one|two|three)(?:\s*(${TEXT_UNITS})\b\.?)?\s+(?:of\s+)?(.+?)\s*$`, 'i'),
    TRAILING: J.pyRe(String.raw`^\s*(.+?)[\s,]+(${QUANTITY})(?:\s*(${TEXT_UNITS})\b\.?)?\s*$`, 'i'),
    SPACES: J.pyRe(String.raw`\s+`, 'g'), DASH: J.pyRe(String.raw`\s*-\s*`, 'g'),
  };
  const WORD = /[a-z0-9]+(?:['-][a-z0-9]+)*/g;
  const oneSpace = (text) => T.pyStrip(String(text || '').replace(RX.SPACES, ' ')); // " ".join(text.split())

  function parseQuantity(text) {
    let raw = T.pyStrip(String(text || '')).replace(/,/g, '.');
    if (!raw) return null;
    if (own(WORD_NUMBERS, raw.toLowerCase())) return WORD_NUMBERS[raw.toLowerCase()];
    let glyph = 0;
    if (own(FRACTIONS, raw[raw.length - 1])) {
      glyph = FRACTIONS[raw[raw.length - 1]];
      raw = T.pyStrip(raw.slice(0, -1));
      if (!raw) return glyph;
    }
    const spaced = raw.replace(RX.DASH, ' ');
    const cut = spaced.indexOf(' ');
    const whole = cut < 0 ? spaced : spaced.slice(0, cut);
    const fraction = cut < 0 ? '' : spaced.slice(cut + 1);
    const ratio = (part) => {
      const at = part.indexOf('/');
      const bottom = at < 0 ? 0 : J.pyFloat(part.slice(at + 1));
      if (!bottom) throw new Error('not a fraction');
      return J.pyFloat(part.slice(0, at)) / bottom;
    };
    let value;
    try {
      if (whole.includes('/') && !fraction) value = ratio(whole);
      else value = J.pyFloat(whole) + (fraction ? ratio(fraction) : 0);
    } catch (e) { return null; }
    value += glyph;
    return value > 0 ? value : null;
  }
  function singular(word) {
    const w = word.toLowerCase();
    if (/(?:oes|xes|zes|ches|shes|sses)$/.test(w)) return w.slice(0, -2);
    return w.length > 3 && w.endsWith('s') && !/(?:ss|us|is)$/.test(w) ? w.slice(0, -1) : w;
  }
  // One key for a word's singular and plural. A key, never shown.
  function wordKey(word) {
    const w = singular(word);
    if (w.endsWith('ie')) return `${w.slice(0, -2)}y`;
    return w.length > 3 && w.endsWith('e') ? w.slice(0, -1) : w;
  }
  function normalizeUnit(text) {
    const unit = oneSpace(String(text || '').toLowerCase()).replace(/\.+$/, '');
    if (!unit) return '';
    if (own(SYNONYMS, unit)) return SYNONYMS[unit];
    const words = unit.split(' ');
    const last = words.length - 1;
    words[last] = singular(words[last]);
    if (own(SYNONYMS, words.join(' '))) return SYNONYMS[words.join(' ')];
    words[last] = wordKey(words[last]);
    return words.join(' ');
  }
  const SIZE_KEYS = new Set(SIZE_WORDS.map(normalizeUnit));
  // Map of measure -> { servings, label } from a serving description: "1/2 cup, 4 fl oz (124 g)" -> cup is 2 servings.
  function foodMeasures(servingDesc) {
    const measures = new Map();
    KH.guidanceEngine.M.shortServing(servingDesc || '').split(',').forEach((part, index) => {
      const m = RX.QUANTITY.exec(T.pyStrip(part));
      if (!m) return;
      const quantity = parseQuantity(m[1]);
      const unit = normalizeUnit(m[2]);
      if (quantity === null || !/^[a-z][a-z .-]*$/.test(unit) || (index > 0 && !SECONDARY.has(unit)) || unit === 'g' || unit === 'serving') return;
      if (!measures.has(unit)) measures.set(unit, { servings: 1 / quantity, label: oneSpace(m[2]).replace(/\.+$/, '') });
    });
    return measures;
  }
  const words = (text) => String(text || '').toLowerCase().match(WORD) || [];
  function servingsPerUnit(unit, measures, foodName) {
    const wanted = normalizeUnit(unit);
    if (!wanted) return null;
    if (measures.has(wanted)) return measures.get(wanted).servings;
    const ends = [...measures].filter(([name]) => name.split(' ').pop() === wanted && name !== 'fl oz');
    if (ends.length === 1) return ends[0][1].servings;
    if (words(foodName).some((w) => normalizeUnit(w) === wanted)) {
      const sized = [...measures].filter(([name]) => SIZE_KEYS.has(name));
      if (sized.length === 1) return sized[0][1].servings;
    }
    return null;
  }
  // [food words, amount or null, measure or null]
  function splitAmount(text) {
    const phrase = oneSpace(text);
    let m = RX.LEADING.exec(phrase);
    if (m && m[3] && !RX.WHOLE_QUANTITY.test(m[3])) return [m[3], parseQuantity(m[1]), m[2] || null];
    m = RX.TRAILING.exec(phrase);
    if (m && m[1]) return [m[1], parseQuantity(m[2]), m[3] || null];
    return [phrase, null, null];
  }
  const searchWords = (text) => words(text).filter((w) => !FILLER.has(w));

  // ---- tastes (app/guidance/taste.py) -------------------------------------------------------------
  const TASTES = ['savory', 'sweet', 'fruity'];
  const SWEET_SUGAR_SHARE = 0.3;
  const MEAL_SHARE = 0.4;
  const NEVER_SWEET_BY_SUGAR = new Set(['Vegetables', 'Meat, Poultry & Eggs', 'Fish & Seafood', 'Legumes, Nuts & Seeds', 'Dairy & Alternatives',
    'Condiments & Sauces']);
  const SWEET_WORDS = ['cookie', 'cake', 'candy', 'chocolate', 'brownie', 'donut', 'doughnut', 'pie', 'pudding', 'ice cream', 'syrup', 'honey', 'jam',
    'jelly', 'marshmallow', 'caramel', 'dessert', 'frosting', 'gummy', 'smoothie', 'milkshake', 'cocoa', 'sorbet', 'custard', 'fudge', 'pastry',
    'cinnamon roll', 'waffle', 'pancake'];
  const SAVORY_WORDS = ['tomato', 'vegetable', 'broth', 'soup', 'salsa', 'rice cake', 'sweet potato', 'corn, sweet'];
  const FRUIT_WORDS = ['fruit', 'berry', 'berries', 'blueberr', 'strawberr', 'raspberr', 'blackberr', 'apple', 'banana', 'mango', 'peach', 'pear',
    'cherry', 'cherries', 'orange', 'lemon', 'lime', 'pineapple', 'grape', 'melon', 'kiwi', 'plum', 'apricot', 'papaya', 'raisin', 'date', 'fig',
    'pomegranate', 'cranberr', 'tangerine', 'clementine', 'nectarine', 'coconut', 'passion'];
  const startsWord = (list) => J.pyRe(String.raw`\b(?:${list.join('|')})`);
  const HAS = { sweet: startsWord(SWEET_WORDS), savory: startsWord(SAVORY_WORDS), fruit: startsWord(FRUIT_WORDS) };
  function foodTastes(name, category, nutrients) {
    const text = String(name || '').toLowerCase();
    const cat = category || '';
    const kcal = nutrients.calories_kcal;
    const sugary = kcal > 0 && nutrients.sugar_g != null && (nutrients.sugar_g * 4) / kcal >= SWEET_SUGAR_SHARE;
    const fruit = HAS.fruit.test(text);
    const sweet = !HAS.savory.test(text) && (HAS.sweet.test(text) || (sugary && (!NEVER_SWEET_BY_SUGAR.has(cat) || fruit)));
    const out = [];
    if (sweet && (cat === 'Fruits' || fruit)) out.push('fruity');
    if (!sweet && cat !== 'Beverages' && kcal > 0) out.push('savory');
    if (sweet) out.push('sweet');
    return out;
  }
  // items: [tastes, kcal] of each food as eaten. A taste counts when it gives at least 40% of the calories.
  function mealTastes(items) {
    const by = { fruity: 0, savory: 0, sweet: 0 };
    let total = 0;
    for (const [tastes, kcal] of items) {
      if (!(kcal > 0)) continue;
      total += kcal;
      tastes.forEach((t) => { by[t] += kcal; });
    }
    return total > 0 ? Object.keys(by).filter((t) => by[t] / total >= MEAL_SHARE) : [];
  }
  const tastesMatch = (tastes, wanted) => wanted.every((w) => tastes.includes(w));

  KH.askFood = { parseQuantity, singular, wordKey, normalizeUnit, foodMeasures, servingsPerUnit, splitAmount, searchWords, TASTES, foodTastes, mealTastes,
    tastesMatch };
})();
