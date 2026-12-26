/* Kidney Diet Log — an amount in another unit, turned into grams (owner, 2026-12-17: "should it have other measurements like fl.oz
   ml oz lb? for something like a smoothie").

   The log keeps grams, as it always has; this only fills in the grams field. So nothing else changes: the server, the totals
   and the warnings all still work from grams.

   units(food) → [{ id, label, grams }]: how many grams one of each unit is, for this food.
   * Weight, for every food: oz (28.349523125 g) and lb (453.59237 g), exact by definition.
   * Volume only when the food's own serving says how much a volume weighs, because guessing a density would make the carbs
     wrong. A serving in millilitres ("1 bottle (500 mL)") is already counted as 1 g per mL by the app (app/foods.py), so it
     gets mL, fl oz, cup, tbsp and tsp at that rate. A serving in cups, tablespoons, teaspoons or fluid ounces with grams
     ("1 cup (244 g)") gets that measure and the others worked out from it by volume.
   US customary volumes: fl oz 29.5735295625 mL, cup 236.5882365 mL (8 fl oz), tbsp 14.78676478125 mL, tsp 4.92892159375 mL.

   toGrams(value, unitId, food) → grams to 0.1 g, or null.  fromGrams(grams, unitId, food) → the amount to 0.01, or null. */
(() => {
  'use strict';
  const KH = (window.KH = window.KH || {});
  const OZ = 28.349523125;
  const LB = 453.59237;
  const ML = { ml: 1, floz: 29.5735295625, cup: 236.5882365, tbsp: 14.78676478125, tsp: 4.92892159375 };
  const LABEL = { g: 'g', oz: 'oz', lb: 'lb', ml: 'mL', floz: 'fl oz', cup: 'cup', tbsp: 'tbsp', tsp: 'tsp' };
  // The measure at the start of the words after the number ("cup dry", "fl oz", "tbsp").
  const WORD = [
    [/^(fl\.? ?oz|fluid ounces?)\b/i, 'floz'], [/^(cups?|c)\b/i, 'cup'], [/^(tablespoons?|tbsps?|tbs|tbl)\b/i, 'tbsp'],
    [/^(teaspoons?|tsps?)\b/i, 'tsp'],
  ];

  function qty(text) {
    const t = String(text).trim();
    let m = /^(\d+)\s+(\d+)\/(\d+)$/.exec(t);
    if (m) return Number(m[1]) + Number(m[2]) / Number(m[3]);
    m = /^(\d+)\/(\d+)$/.exec(t);
    if (m) return Number(m[1]) / Number(m[2]);
    const n = Number(t);
    return Number.isFinite(n) ? n : null;
  }

  // A drink measured in millilitres: it is shown in mL, not grams (owner, 2026-12-26: 11 fl oz read "325 g" and "11.46 oz").
  function isDrink(food) {
    return !!food && (food.flags || []).includes('counts_as_fluid') && food.serving_g > 0
      && ((food.quality || []).some((q) => (q && q.code) === 'ml_as_g' || q === 'ml_as_g') || /\bm[lL]\s*\)?\s*$/.test(String(food.serving_desc || '')));
  }
  // Grams in one millilitre for this food, from its serving; null when the serving says nothing about volume.
  function gramsPerMl(food) {
    const desc = String((food && food.serving_desc) || '');
    if (/\(\s*[\d.]+\s*m[lL]\s*\)\s*$/.test(desc) || isDrink(food)) return 1; // counted as 1 g per mL (app/foods.py)
    const m = /^\s*(\d+\s+\d+\/\d+|\d+\/\d+|\d+(?:\.\d+)?)?\s*([^(]*)\(\s*([\d.]+)\s*(g|m[lL])\s*\)\s*$/.exec(desc);
    if (!m) return null;
    const word = WORD.find(([re]) => re.test(m[2].trim()));
    if (!word) return null;
    const n = m[1] ? qty(m[1]) : 1;
    const grams = Number(m[3]);
    if (!n || !(grams > 0) || !(n > 0)) return null;
    return grams / (n * ML[word[1]]);
  }

  function units(food) {
    const out = [{ id: 'g', label: LABEL.g, grams: 1 }, { id: 'oz', label: LABEL.oz, grams: OZ }, { id: 'lb', label: LABEL.lb, grams: LB }];
    const perMl = gramsPerMl(food);
    if (perMl && perMl > 0 && Number.isFinite(perMl)) {
      for (const id of ['ml', 'floz', 'cup', 'tbsp', 'tsp']) out.push({ id, label: LABEL[id], grams: ML[id] * perMl });
    }
    return out;
  }

  function factor(unitId, food) {
    const u = units(food).find((x) => x.id === unitId);
    return u ? u.grams : null;
  }
  function toGrams(value, unitId, food) {
    const v = Number(value);
    const f = factor(unitId, food);
    if (!Number.isFinite(v) || v < 0 || !f) return null;
    return Math.round(v * f * 10) / 10;
  }
  function fromGrams(grams, unitId, food) {
    const g = Number(grams);
    const f = factor(unitId, food);
    if (!Number.isFinite(g) || g < 0 || !f) return null;
    const v = Math.round((g / f) * 100) / 100;
    const whole = Math.round(v);
    return ML[unitId] && whole > 0 && Math.abs(v - whole) <= 0.02 ? whole : v; // 325 mL is 10.99 fl oz; the package says 11
  }

  KH.amount = { isDrink, units, toGrams, fromGrams, gramsPerMl, OZ, LB, ML };
})();
