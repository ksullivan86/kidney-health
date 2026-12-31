/* Kidney Diet Log — Open Food Facts foods the person checked against the label: the rules (twin of app/food_checks.py).

   * KH.foodChecks.markOf(food): the numbers a check was made on: the serving weight and every nutrient as the API shows them, in
     thousandths, "-" for one that is not listed. New numbers give another mark, so an old check never vouches for them.
   * KH.foodChecks.fromOff(food): the food holds Open Food Facts' data. A food the person corrected is their own.
   * KH.foodChecks.newer(a, b): the later of two checks of one barcode, so two devices agree in any order. */
(() => {
  'use strict';
  const KH = window.KH;
  const { NUTRIENT_KEYS } = KH.rules;

  const part = (v) => (v == null ? '-' : String(Math.round(Number(v) * 1000)));
  const markOf = (food) => [food.serving_g, ...NUTRIENT_KEYS.map((k) => (food.nutrients || {})[k])].map(part).join('.');
  const fromOff = (food) => !!food && (food.source === 'off' || (food.source === 'usda' && String(food.source_license || '').includes('ODbL-1.0')));
  const time = (row) => { const t = row ? Date.parse(row.checked_at) : NaN; return Number.isFinite(t) ? t : 0; };
  const newer = (a, b) => (time(b) > time(a) ? b : a || b);

  KH.foodChecks = { markOf, fromOff, newer, time };
})();
