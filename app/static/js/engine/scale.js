/* Kidney Diet Log — the kitchen scale: when is the weight steady? (ROADMAP "A kitchen scale that fills in the grams")

   Every scale source answers the same shape (the server's GET /api/scale, the iPhone app's Bluetooth through js/mock/scale.js, and
   the demo's pretend scale): `recent` is the last 2 seconds of readings, [[age_ms, grams], ...], newest last. The Half Decent Scale
   has no reliable "steady" signal of its own, so the page decides here, and nowhere else: the server and the iPhone app only pass
   readings on.

   steady(recent) → { steady, grams }:
   * Look at the readings of the last WINDOW_MS. There must be at least MIN_READINGS of them, spanning at least SPAN_MS, and the
     newest must be fresh (at most FRESH_MS old): a scale that went quiet is not steady.
   * Steady when they all lie within the band: BAND_G, or BAND_SHARE of the weight for a heavy bowl, whichever is larger.
   * `grams` is the middle reading (the median), to 0.1 g. While not steady it is the newest reading, for the live number.
   fillable(grams): a steady weight worth filling in. Less than MIN_FILL_G is an empty scale.
   No DOM, no network. */
(() => {
  'use strict';
  const KH = (window.KH = window.KH || {});

  const WINDOW_MS = 1200;
  const SPAN_MS = 800;
  const MIN_READINGS = 3;
  const FRESH_MS = 700;
  const BAND_G = 0.3;
  const BAND_SHARE = 0.002;
  const MIN_FILL_G = 0.5;

  const round1 = (g) => Math.round(g * 10) / 10;

  function readings(recent) {
    if (!Array.isArray(recent)) return [];
    return recent.filter((r) => Array.isArray(r) && r.length === 2 && Number.isFinite(r[0]) && Number.isFinite(r[1]) && r[0] >= 0);
  }

  function steady(recent) {
    const all = readings(recent);
    if (!all.length) return { steady: false, grams: null };
    const newest = all[all.length - 1];
    const live = { steady: false, grams: round1(newest[1]) };
    if (newest[0] > FRESH_MS) return live;
    const window = all.filter((r) => r[0] <= WINDOW_MS);
    if (window.length < MIN_READINGS) return live;
    const ages = window.map((r) => r[0]);
    if (Math.max(...ages) - Math.min(...ages) < SPAN_MS) return live;
    const grams = window.map((r) => r[1]).sort((a, b) => a - b);
    const middle = grams.length % 2 ? grams[(grams.length - 1) / 2] : (grams[grams.length / 2 - 1] + grams[grams.length / 2]) / 2;
    const band = Math.max(BAND_G, Math.abs(middle) * BAND_SHARE);
    if (grams[grams.length - 1] - grams[0] > band) return live;
    return { steady: true, grams: round1(middle) };
  }

  const fillable = (grams) => Number.isFinite(grams) && grams >= MIN_FILL_G && grams <= 100000;

  // Which scale this page weighs on, when the server has several (GET /api/scale lists them as `scales`). Kept in memory only,
  // like everything about the scale; none means the first. The panel picks again each time it opens. `at(path)` adds it.
  let picked = null;
  function chosen() { return picked; }
  function choose(id) { picked = id ? String(id).slice(0, 8) : null; }
  function at(path) {
    const id = chosen();
    return id ? `${path}${path.includes('?') ? '&' : '?'}scale=${encodeURIComponent(id)}` : path;
  }

  KH.scaleEngine = { chosen, choose, at, steady, fillable, WINDOW_MS, SPAN_MS, MIN_READINGS, FRESH_MS, BAND_G, BAND_SHARE, MIN_FILL_G };
})();
