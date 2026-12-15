/* Kidney Diet Log — Cook a batch: a bowl's share of a pot, by weight (design note 43).

   Twin of app/batches.py (share, left_after), checked by tests/data/batch_vectors.json. Pure functions, no DOM and no network.
   Grams are worked in whole tenths, rounded half up the same way on both sides, as the pantry does.

   * share(servings, grams, totalG): the servings of one food in `grams` of a pot that weighs `totalG` and holds `servings` of it.
   * leftAfter(leftG, grams): grams left once `grams` are served, never below 0.
   * bowl(batch, grams): what `grams` of the batch holds, from its `totals`, for showing before it is logged. A nutrient no
     food in the batch lists (null in `per_100g`) stays null. */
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

  function bowl(batch, grams) {
    const out = {};
    const t = tenths(grams) || 0;
    const total = tenths(batch.total_g) || 1;
    for (const [key, value] of Object.entries(batch.totals || {})) {
      out[key] = value == null || (batch.per_100g || {})[key] == null ? null : Number(value) * t / total;
    }
    return out;
  }

  KH.batch = { tenths, share, leftAfter, bowl, MAX_GRAMS: 50000, MIN_GRAMS: 0.1, NAME_MAX: 120 };
})();
