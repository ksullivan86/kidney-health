/* Kidney Diet Log — Cook a batch: a bowl's share of a pot, by weight (design note 43).

   Twin of app/batches.py (share, left_after), checked by tests/data/batch_vectors.json. Pure functions, no DOM and no network.
   Grams are worked in whole tenths, rounded half up the same way on both sides, as the pantry does.

   * share(servings, grams, totalG): the servings of one food in `grams` of a pot that weighs `totalG` and holds `servings` of it.
   * leftAfter(leftG, grams): grams left once `grams` are served, never below 0.
   * bowl(per100g, grams): what `grams` of the batch holds, from its `per_100g`, for showing before it is logged. A nutrient the
     batch does not know stays null. */
(() => {
  'use strict';
  const KH = (window.KH = window.KH || {});
  const tenths = (g) => (g == null ? null : Math.floor(Number(g) * 10 + 0.5));

  function share(servings, grams, totalG) {
    return Number(servings) * (tenths(grams) || 0) / (tenths(totalG) || 1);
  }

  function leftAfter(leftG, grams) {
    return Math.max((tenths(leftG) || 0) - (tenths(grams) || 0), 0) / 10;
  }

  function bowl(per100g, grams) {
    const out = {};
    const t = tenths(grams) || 0;
    for (const [key, value] of Object.entries(per100g || {})) out[key] = value == null ? null : Number(value) * t / 1000;
    return out;
  }

  KH.batch = { tenths, share, leftAfter, bowl, MAX_GRAMS: 50000, MIN_GRAMS: 0.1, NAME_MAX: 120 };
})();
