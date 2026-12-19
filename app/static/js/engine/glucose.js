/* Kidney Diet Log — blood sugar rules (twin of app/glucose.py, design note 54).

   A reading is shown with the range it falls in, nothing more: never a dose, never advice, never a word against treating a low.
   The edges are the International Consensus on Time in Range (handbook source TIR19) and the ADA Standards of Care 2026,
   section 6 (A26-6): very low below 54 mg/dL, low below 70, in range up to 180, high up to 250, very high above 250.
   Parity: tests/data/glucose_vectors.json (node tests/js/run_vectors.mjs). */
(() => {
  'use strict';
  const KH = (window.KH = window.KH || {});

  const MG_PER_MMOL = 18.0;
  const LIMITS = { min_mg_dl: 20, max_mg_dl: 600, max_note: 200, max_per_day: 50 };
  // [key, words, upper edge in mg/dL, upper edge included]
  const BAND_EDGES = [['very_low', 'Very low', 54, false], ['low', 'Low', 70, false], ['in_range', 'In range', 180, true], ['high', 'High', 250, true]];
  const CONTEXTS = [['fasting', 'Fasting'], ['before_meal', 'Before a meal'], ['after_meal', 'After a meal'], ['bedtime', 'Bedtime'], ['other', 'Other']];
  const CONTEXT_KEYS = CONTEXTS.map(([k]) => k);
  const CONTEXT_NAMES = Object.fromEntries(CONTEXTS);

  const round1 = (x) => Math.floor(Number(x) * 10 + 0.5) / 10; // app/glucose.py round1: one decimal, halves up
  const toMmol = (mg) => round1(Number(mg) / MG_PER_MMOL);
  const toMgDl = (mmol) => round1(Number(mmol) * MG_PER_MMOL);

  function band(mg) {
    const v = Number(mg);
    for (const [key, words, upper, inclusive] of BAND_EDGES) if (v < upper || (inclusive && v <= upper)) return [key, words];
    return ['very_high', 'Very high'];
  }

  function rowToReading(row) {
    const [key, words] = band(row.mg_dl);
    return { id: row.id, date: row.date, time: row.time == null ? null : row.time, mg_dl: round1(row.mg_dl), mmol_l: toMmol(row.mg_dl),
      context: row.context, note: row.note || '', source: row.source, band: key, band_label: words, created_at: row.created_at };
  }

  // What the person sees: "112 mg/dL" or "6.2 mmol/L".
  function shown(reading, unit) {
    if (unit === 'mmol') return `${reading.mmol_l.toFixed(1)} mmol/L`;
    return `${Number.isInteger(reading.mg_dl) ? reading.mg_dl : reading.mg_dl.toFixed(1)} mg/dL`;
  }

  const isLow = (key) => key === 'low' || key === 'very_low';

  KH.glucoseRules = { MG_PER_MMOL, LIMITS, BAND_EDGES, CONTEXTS, CONTEXT_KEYS, CONTEXT_NAMES, round1, toMmol, toMgDl, band, rowToReading, shown, isLow };
})();
