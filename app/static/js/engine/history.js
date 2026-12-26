/* Kidney Diet Log — the arithmetic of the Health history page (design note 64). Pure functions: no DOM, no network, no storage.

   Input: GET /api/history (app/history.py), one number a day per measure. Here each measure is a column: an array with one place per
   day, null where nothing was recorded. A gap is never a zero, and every answer says how many days it rests on.

   What the numbers may claim:
   * A comparison needs enough days (LIMITS), else it is null and the page says so.
   * "Bigger than the usual ups and downs" compares a difference with how much the measure moves from day to day anyway. Days next to
     each other are alike, so the number of days counted is cut down for that first (effectiveN).
   * "Moves with" uses rank correlation (Spearman), the same cut, and a limit on chance finds over all the pairs tried
     (Benjamini and Hochberg 1995). Two things moving together is never called a cause.
   The limits are this project's own choices, not clinical numbers. Nothing here changes a target or gives advice.

   Checked by tests/js/history_engine.test.mjs with worked examples. */
(() => {
  'use strict';
  const KH = (window.KH = window.KH || {});

  const LIMITS = { compare: 5, pairs: 21, slopeDays: 5, slopeSpan: 14, rolling: 3, strongest: 8, chance: 0.05, minStrength: 0.2, yearDays: 10 };

  // One line per measure: [key, name, unit, group, decimals, family, sum]. `family`: measures worked out from each other are never
  // offered as a finding. `detail`: no tile of its own on the overview. `sum`: today's number is still growing, so today is left out of every average.
  const FOOD = [['calories_kcal', 'Calories', 'kcal', 0], ['protein_g', 'Protein', 'g', 0], ['carbs_g', 'Carbohydrate', 'g', 0], ['fat_g', 'Fat', 'g', 0],
    ['sat_fat_g', 'Saturated fat', 'g', 1], ['fiber_g', 'Fiber', 'g', 1], ['sugar_g', 'Sugars', 'g', 0], ['sodium_mg', 'Sodium', 'mg', 0],
    ['potassium_mg', 'Potassium', 'mg', 0], ['phosphorus_mg', 'Phosphorus', 'mg', 0], ['calcium_mg', 'Calcium', 'mg', 0], ['fluid_ml', 'Fluid', 'mL', 0]];
  const LABS = [['potassium', 'Blood potassium', 'mmol/L', 1], ['phosphate', 'Blood phosphate', 'mg/dL', 1], ['albumin', 'Blood albumin', 'g/dL', 1],
    ['bicarbonate', 'Bicarbonate', 'mmol/L', 1], ['creatinine', 'Creatinine', 'mg/dL', 2], ['cystatin_c', 'Cystatin C', 'mg/L', 2],
    ['egfr', 'eGFR', 'mL/min/1.73 m²', 0], ['uacr', 'Urine albumin-to-creatinine ratio', 'mg/g', 0], ['a1c', 'HbA1c', '%', 1]];
  const SYMPTOMS = [['swelling', 'Swelling'], ['itching', 'Itching'], ['tiredness', 'Tiredness'], ['cramps', 'Cramps'], ['nausea', 'Nausea'],
    ['breathlessness', 'Breathlessness'], ['poor_appetite', 'Poor appetite'], ['other', 'Other symptom']];
  const m = (key, label, unit, group, digits, family, more = {}) => ({ key, label, unit, group, digits, family, ...more });
  const GROUPS = [['food', 'Food'], ['body', 'Body and blood pressure'], ['recovery', 'Sleep and recovery'], ['activity', 'Activity'],
    ['sugar', 'Blood sugar'], ['journal', 'Journal'], ['peptides', 'Peptides'], ['labs', 'Lab results']];
  const MEASURES = [
    ...FOOD.map(([key, label, unit, digits]) => m(key, label, unit, 'food', digits, 'food', { sum: true })),
    m('weight_kg', 'Weight', 'kg', 'body', 1, 'weight', { weight: true }),
    m('weight_before_kg', 'Weight before dialysis', 'kg', 'body', 1, 'weight', { weight: true }),
    m('weight_after_kg', 'Weight after dialysis', 'kg', 'body', 1, 'weight', { weight: true }),
    m('body_fat_pct', 'Body fat', '%', 'body', 1, 'weight'),
    m('muscle_kg', 'Muscle', 'kg', 'body', 1, 'weight', { weight: true, detail: true }),
    m('water_kg', 'Body water', 'kg', 'body', 1, 'weight', { weight: true, detail: true }),
    m('bone_kg', 'Bone', 'kg', 'body', 1, 'weight', { weight: true, detail: true }),
    m('systolic', 'Blood pressure, top number', 'mmHg', 'body', 0, 'bp'),
    m('diastolic', 'Blood pressure, bottom number', 'mmHg', 'body', 0, 'bp'),
    m('pulse', 'Pulse', 'bpm', 'body', 0, 'heart'),
    m('sleep_minutes', 'Sleep', 'h', 'recovery', 0, 'recovery', { duration: true }),
    m('sleep_performance_pct', 'Sleep performance', '%', 'recovery', 0, 'recovery'),
    m('recovery_pct', 'Recovery', '%', 'recovery', 0, 'recovery'),
    m('hrv_ms', 'Heart rate variability (HRV)', 'ms', 'recovery', 0, 'recovery'),
    m('resting_hr', 'Resting heart rate', 'bpm', 'recovery', 0, 'recovery'),
    ...[['deep_minutes', 'Deep sleep'], ['rem_minutes', 'REM sleep'], ['light_minutes', 'Light sleep'], ['awake_minutes', 'Awake in bed'], ['sleep_need_minutes', 'Sleep needed']]
      .map(([key, label]) => m(key, label, 'h', 'recovery', 0, 'recovery', { duration: true, detail: true })),
    m('sleep_efficiency_pct', 'Sleep efficiency', '%', 'recovery', 0, 'recovery', { detail: true }),
    m('sleep_consistency_pct', 'Sleep consistency', '%', 'recovery', 0, 'recovery', { detail: true }),
    m('respiratory_rate', 'Breathing rate asleep', 'breaths a minute', 'recovery', 1, 'recovery', { detail: true }),
    m('spo2_pct', 'Blood oxygen', '%', 'recovery', 1, 'recovery', { detail: true }),
    m('skin_temp_c', 'Skin temperature', '°C', 'recovery', 1, 'recovery', { temperature: true, detail: true }),
    m('strain', 'Strain', 'of 21', 'activity', 1, 'activity', { sum: true }),
    m('burned_kcal', 'Calories burned', 'kcal', 'activity', 0, 'activity', { sum: true }),
    m('avg_hr', 'Average heart rate', 'bpm', 'activity', 0, 'activity', { sum: true, detail: true }),
    m('workout_minutes', 'Workouts', 'min', 'activity', 0, 'activity', { sum: true }),
    m('eaten_minus_burned', 'Calories eaten minus burned', 'kcal', 'activity', 0, 'energy', { sum: true, signed: true, from: ['food', 'activity'] }),
    m('glucose_avg', 'Blood sugar, average', 'mg/dL', 'sugar', 0, 'sugar', { glucose: true }),
    m('glucose_min', 'Blood sugar, lowest', 'mg/dL', 'sugar', 0, 'sugar', { glucose: true }),
    m('glucose_max', 'Blood sugar, highest', 'mg/dL', 'sugar', 0, 'sugar', { glucose: true }),
    m('mood', 'Mood', 'of 3', 'journal', 1, 'mood'),
    m('energy', 'Energy', 'of 3', 'journal', 1, 'energy_level'),
    m('sleep_level', 'How you slept', 'of 3', 'journal', 1, 'recovery'),
    ...SYMPTOMS.map(([key, label]) => m(`symptom_${key}`, label, 'of 3', 'journal', 0, `symptom_${key}`, { sparse: true })),
    ...LABS.map(([key, label, unit, digits]) => m(`lab_${key}`, label, unit, 'labs', digits, `lab_${key}`, { sparse: true, lab: key })),
  ];
  const BY_KEY = Object.fromEntries(MEASURES.map((x) => [x.key, x]));
  // 1 or 0 a day: only counted (days a week), on the Activity page. Not a measure to pick, so not in MEASURES.
  BY_KEY.active_day = m('active_day', 'Active days', 'days a week', 'activity', 1, 'activity', { sum: true });

  // ---- peptides (design note 65) --------------------------------------------------------------------------------------------
  // Each peptide the person logged is a measure of its own: the amount logged that day, as typed. Never an estimated level.
  const peptideKey = (name) => `pep_${encodeURIComponent(name.toLowerCase())}`;
  /** Puts the logs of GET /api/peptides (oldest first) into a table as columns, and their names into MEASURES. A peptide's unit is the
      one logged last; `t.otherUnits[key]` counts the logs in another unit, which are left out because the app does not convert. */
  function addPeptides(t, logs) {
    for (let i = MEASURES.length - 1; i >= 0; i -= 1) if (MEASURES[i].group === 'peptides') delete BY_KEY[MEASURES.splice(i, 1)[0].key];
    const by = new Map();
    for (const r of logs) { const key = peptideKey(r.name); if (!by.has(key)) by.set(key, []); by.get(key).push(r); }
    t.otherUnits = {};
    for (const [key, rows] of by) {
      const { name, unit } = rows[rows.length - 1];
      const mine = rows.filter((r) => r.unit === unit), column = new Array(t.days).fill(null);
      let digits = 0;
      for (const r of mine) {
        const n = dayNumber(r.date) - t.origin;
        if (n < 0 || n >= t.days) continue;
        column[n] = Math.round(((column[n] || 0) + r.amount) * 10000) / 10000;
        digits = Math.max(digits, (String(column[n]).split('.')[1] || '').length);
      }
      if (!column.some((v) => v != null)) continue;
      const meta = m(key, name, unit, 'peptides', digits, key, { sparse: true, peptide: true });
      MEASURES.push(meta);
      BY_KEY[key] = meta;
      t.columns[key] = column;
      if (rows.length > mine.length) t.otherUnits[key] = rows.length - mine.length;
    }
    return t;
  }
  /** The days something changed: a first log, and an amount that differs from the one before and was not a single odd day.
      [{ date, name, text }], oldest first. The text only repeats what was typed. */
  function changes(logs) {
    const by = new Map(), out = [];
    for (const r of logs) { const k = r.name.toLowerCase(); if (!by.has(k)) by.set(k, []); by.get(k).push(r); }
    const same = (a, b) => a.amount === b.amount && a.unit === b.unit;
    for (const rows of by.values()) {
      out.push({ date: rows[0].date, name: rows[0].name, text: `${rows[0].name}: first log` });
      let now = rows[0];
      for (let i = 1; i < rows.length; i += 1) {
        const r = rows[i], next = rows[i + 1];
        if (same(r, now) || (next && !same(next, r))) continue;
        out.push({ date: r.date, name: r.name, text: `${r.name}: ${plainNumber(now.amount)}${now.unit === r.unit ? '' : ` ${now.unit}`} to ${plainNumber(r.amount)} ${r.unit}` });
        now = r;
      }
    }
    return out.sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
  }
  const plainNumber = (v) => new Intl.NumberFormat('en-US', { maximumFractionDigits: 4 }).format(v);
  /** The days between logs that come up most (the middle one), or null with fewer than 4 logged days. */
  function usualGap(marks) {
    const at = [];
    marks.forEach((v, i) => { if (v != null) at.push(i); });
    if (at.length < 4) return null;
    return Math.round(quantile(at.slice(1).map((n, i) => n - at[i]).sort((a, b) => a - b), 0.5));
  }
  /** A measure's average on the day of a log, one day after it, and so on up to `last`: [{ since, mean, n }]. Later days are left out. */
  function daysSince(col, marks, last) {
    const groups = Array.from({ length: last + 1 }, () => []);
    let since = null;
    for (let i = 0; i < col.length; i += 1) {
      since = marks[i] != null ? 0 : since == null ? null : since + 1;
      if (since != null && since <= last && col[i] != null) groups[since].push(col[i]);
    }
    return groups.map((v, i) => ({ since: i, mean: mean(v), n: v.length }));
  }

  // ---- days ---------------------------------------------------------------------------------------------------------------
  const DAY_MS = 86400000;
  const dayNumber = (iso) => Math.round(Date.UTC(Number(iso.slice(0, 4)), Number(iso.slice(5, 7)) - 1, Number(iso.slice(8, 10))) / DAY_MS);
  const isoOf = (n) => new Date(n * DAY_MS).toISOString().slice(0, 10);
  const weekdayOf = (n) => (((n + 3) % 7) + 7) % 7; // 0 = Monday (1970-01-01 was a Thursday)

  /** The answer of GET /api/history as columns. `today` (ISO): its running totals are left out of the columns' numbers.
      → { origin, days, columns: { key: [number | null, …] }, missing: { key: Map(day → foods) } } */
  function table(answer, today) {
    const origin = dayNumber(answer.start);
    const days = dayNumber(answer.end) - origin + 1;
    const now = dayNumber(today) - origin;
    const columns = {}, missing = {};
    for (const [key, points] of Object.entries(answer.series || {})) {
      const meta = BY_KEY[key];
      if (!meta) continue; // a measure from a newer server
      const col = new Array(days).fill(null);
      let any = false;
      for (const [n, value, without] of points) {
        if (n < 0 || n >= days || (meta.sum && n >= now)) continue;
        col[n] = value;
        any = true;
        if (without) (missing[key] || (missing[key] = new Map())).set(n, without);
      }
      if (any) columns[key] = col;
    }
    const eaten = columns.calories_kcal, burned = columns.burned_kcal;
    if (eaten && burned) {
      const col = eaten.map((v, i) => (v == null || burned[i] == null ? null : v - burned[i]));
      if (col.some((v) => v != null)) columns.eaten_minus_burned = col;
    }
    return { origin, days, columns, missing };
  }

  // ---- one measure --------------------------------------------------------------------------------------------------------
  const present = (col, from = 0, to = col.length) => { const out = []; for (let i = Math.max(0, from); i < Math.min(col.length, to); i += 1) if (col[i] != null) out.push(col[i]); return out; };
  const mean = (v) => (v.length ? v.reduce((a, b) => a + b, 0) / v.length : null);
  const variance = (v) => { if (v.length < 2) return null; const a = mean(v); return v.reduce((s, x) => s + (x - a) * (x - a), 0) / (v.length - 1); };
  // Quantile of sorted values, between the two nearest.
  function quantile(sorted, q) {
    if (!sorted.length) return null;
    const at = (sorted.length - 1) * q, low = Math.floor(at);
    return sorted[low] + (sorted[Math.min(low + 1, sorted.length - 1)] - sorted[low]) * (at - low);
  }
  /** Days counted, average, median, the middle half, the lowest and highest with their day (the latest of equals), for [from, to). */
  function stats(col, from = 0, to = col.length) {
    const v = present(col, from, to);
    if (!v.length) return null;
    const sorted = [...v].sort((a, b) => a - b);
    let low = null, high = null;
    for (let i = Math.max(0, from); i < Math.min(col.length, to); i += 1) {
      if (col[i] == null) continue;
      if (low == null || col[i] <= col[low]) low = i;
      if (high == null || col[i] >= col[high]) high = i;
    }
    return { n: v.length, mean: mean(v), median: quantile(sorted, 0.5), q1: quantile(sorted, 0.25), q3: quantile(sorted, 0.75), low, high };
  }
  /** The average of each day and the six before it, where at least LIMITS.rolling of those seven were recorded and at least one of the
      last four was (a long gap stays a gap). */
  function rolling(col, span = 7) {
    return col.map((_, i) => {
      const v = present(col, i - span + 1, i + 1);
      return v.length >= LIMITS.rolling && present(col, i - 3, i + 1).length ? mean(v) : null;
    });
  }
  /** Change a week along the straight line that fits best, or null with too few days or too short a stretch. */
  function slopePerWeek(col, from = 0, to = col.length) {
    const xs = [], ys = [];
    for (let i = Math.max(0, from); i < Math.min(col.length, to); i += 1) if (col[i] != null) { xs.push(i); ys.push(col[i]); }
    if (xs.length < LIMITS.slopeDays || xs[xs.length - 1] - xs[0] < LIMITS.slopeSpan) return null;
    const mx = mean(xs), my = mean(ys);
    let top = 0, bottom = 0;
    xs.forEach((x, i) => { top += (x - mx) * (ys[i] - my); bottom += (x - mx) * (x - mx); });
    return (top / bottom) * 7;
  }
  /** Averages by 'week' (from Monday) or 'month': [{ from, to, mean, n }], `from` and `to` being day places; empty ones have mean null. */
  function buckets(col, origin, by, from = 0) {
    const out = [];
    let key = null;
    for (let i = from; i < col.length; i += 1) {
      const k = by === 'week' ? Math.floor((origin + i + 3) / 7) : isoOf(origin + i).slice(0, 7);
      if (k !== key) { out.push({ from: i, to: i, v: [] }); key = k; }
      const b = out[out.length - 1];
      b.to = i;
      if (col[i] != null) b.v.push(col[i]);
    }
    return out.map((b) => ({ from: b.from, to: b.to, mean: mean(b.v), n: b.v.length }));
  }
  /** Seven averages, Monday first. */
  function weekdays(col, origin, from = 0) {
    const days = Array.from({ length: 7 }, () => []);
    for (let i = from; i < col.length; i += 1) if (col[i] != null) days[weekdayOf(origin + i)].push(col[i]);
    return days.map((v) => ({ mean: mean(v), n: v.length }));
  }

  // ---- years (design note 66) -----------------------------------------------------------------------------------------------
  /** The answer of GET /api/history/years as columns: { start: 'YYYY-MM', months, columns: { key: [{ mean, n } | null, …] } }. */
  function monthTable(answer) {
    const columns = {};
    for (const [key, points] of Object.entries(answer.series || {})) {
      if (!BY_KEY[key]) continue;
      const col = new Array(answer.months).fill(null);
      for (const [i, value, n] of points) if (i >= 0 && i < col.length) col[i] = { mean: value, n };
      columns[key] = col;
    }
    return { start: answer.start, months: answer.months, columns };
  }
  /** 'YYYY-MM', `n` months after `start`. */
  function monthAt(start, n) {
    const at = Number(start.slice(0, 4)) * 12 + Number(start.slice(5, 7)) - 1 + n;
    return `${Math.floor(at / 12)}-${String((at % 12) + 1).padStart(2, '0')}`;
  }
  // Months as one average, each counted by its days.
  function together(months) {
    const some = months.filter(Boolean), n = some.reduce((a, q) => a + q.n, 0);
    return n ? { mean: some.reduce((a, q) => a + q.mean * q.n, 0) / n, n } : null;
  }
  /** Averages by calendar year: [{ year, mean, n }], years with nothing left out. */
  function byYear(col, start) {
    const years = new Map();
    col.forEach((q, i) => { const y = monthAt(start, i).slice(0, 4); if (!years.has(y)) years.set(y, []); years.get(y).push(q); });
    return [...years].map(([year, months]) => ({ year: Number(year), ...together(months) })).filter((y) => y.n);
  }
  /** The last 12 months and the 12 before them: { now, before }, either null with fewer than LIMITS.yearDays days. */
  function lastYears(col) {
    const enough = (q) => (q && q.n >= LIMITS.yearDays ? q : null);
    return { now: enough(together(col.slice(-12))), before: enough(together(col.slice(-24, -12))) };
  }
  /** The recorded days of each week or month as shares (0 to 1) of `edges.length + 1` bands, low to high: a value on an edge is in the
      upper band. [{ from, to, n, shares | null }]. */
  function bands(col, origin, by, from, edges) {
    return buckets(col, origin, by, from).map((b) => {
      const counts = new Array(edges.length + 1).fill(0);
      for (const v of present(col, b.from, b.to + 1)) counts[edges.filter((e) => v >= e).length] += 1;
      return { from: b.from, to: b.to, n: b.n, shares: b.n ? counts.map((c) => c / b.n) : null };
    });
  }
  /** The `span` hours in a row (past midnight too) with the largest share: { from, to, share }, or null with nothing. `hours`: 24 numbers. */
  function busiest(hours, span = 3) {
    const total = hours.reduce((a, v) => a + v, 0);
    if (!total) return null;
    const sums = hours.map((_, i) => Array.from({ length: span }, (__, k) => hours[(i + k) % 24]).reduce((a, v) => a + v, 0));
    const from = sums.indexOf(Math.max(...sums));
    return { from, to: (from + span) % 24, share: sums[from] / total };
  }

  // ---- two stretches of one measure ---------------------------------------------------------------------------------------
  // How alike a day and the next recorded day are (0 to 0.95): neighbours that repeat each other are not separate evidence.
  function lag1(v) {
    if (v.length < 4) return 0;
    const a = mean(v);
    let top = 0, bottom = 0;
    v.forEach((x, i) => { bottom += (x - a) * (x - a); if (i) top += (x - a) * (v[i - 1] - a); });
    return bottom ? Math.min(0.95, Math.max(0, top / bottom)) : 0;
  }
  const effectiveN = (n, r) => Math.max(2, (n * (1 - r)) / (1 + r));

  /** Two groups of values: { a: {n, mean}, b: {n, mean}, change, clear }. null with fewer than LIMITS.compare in either. `clear`: the
      difference is more than twice what the measure's own ups and downs would give. */
  function compare(before, after) {
    if (before.length < LIMITS.compare || after.length < LIMITS.compare) return null;
    const a = mean(before), b = mean(after);
    const spread = Math.sqrt(variance(before) / effectiveN(before.length, lag1(before)) + variance(after) / effectiveN(after.length, lag1(after)));
    const change = b - a;
    return { a: { n: before.length, mean: a }, b: { n: after.length, mean: b }, change, clear: spread ? Math.abs(change) > 2 * spread : change !== 0,
      size: spread ? Math.abs(change) / spread : 0 };
  }
  /** `days` days up to the one before `day`, against `days` days from `day` on. */
  const beforeAfter = (col, day, days) => compare(present(col, day - days, day), present(col, day, day + days));
  /** Days where `mark` is set against recorded days where it is not. mark: array of booleans (null: the day does not count). */
  function split(col, mark) {
    const yes = [], no = [];
    col.forEach((v, i) => { if (v == null || mark[i] == null) return; (mark[i] ? yes : no).push(v); });
    return compare(no, yes);
  }

  // ---- two measures -------------------------------------------------------------------------------------------------------
  function ranks(v) {
    const order = v.map((x, i) => [x, i]).sort((p, q) => p[0] - q[0]);
    const out = new Array(v.length);
    for (let i = 0; i < order.length;) {
      let j = i;
      while (j + 1 < order.length && order[j + 1][0] === order[i][0]) j += 1;
      for (let k = i; k <= j; k += 1) out[order[k][1]] = (i + j) / 2 + 1; // equal values share a rank
      i = j + 1;
    }
    return out;
  }
  function pearson(x, y) {
    const mx = mean(x), my = mean(y);
    let xy = 0, xx = 0, yy = 0;
    x.forEach((v, i) => { xy += (v - mx) * (y[i] - my); xx += (v - mx) * (v - mx); yy += (y[i] - my) * (y[i] - my); });
    return xx && yy ? xy / Math.sqrt(xx * yy) : null;
  }
  // The chance of a value this far from 0 on the normal curve, both sides (Abramowitz and Stegun 7.1.26, good to 1.5e-7).
  function twoSided(z) {
    const x = Math.abs(z) / Math.SQRT2, t = 1 / (1 + 0.3275911 * x);
    return Math.min(1, ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x));
  }
  const strengthWord = (r) => (Math.abs(r) >= 0.6 ? 'strong' : Math.abs(r) >= 0.4 ? 'moderate' : 'weak');

  /** The days where `a` has a number and `b` has one `lag` days later: [[a, b, day of a], …]. */
  function pairs(a, b, lag = 0) {
    const out = [];
    for (let i = 0; i < a.length; i += 1) { const j = i + lag; if (a[i] != null && j >= 0 && j < b.length && b[j] != null) out.push([a[i], b[j], i]); }
    return out;
  }
  /** Rank correlation of `a` with `b` `lag` days later: { r, n, p, strength }, or null with fewer than LIMITS.pairs days or a measure
      that never changes. */
  function correlate(a, b, lag = 0) {
    const both = pairs(a, b, lag);
    if (both.length < LIMITS.pairs) return null;
    const x = ranks(both.map((q) => q[0])), y = ranks(both.map((q) => q[1]));
    const r = pearson(x, y);
    if (r == null) return null;
    const n = Math.max(4, effectiveN(both.length, lag1(x) * lag1(y)));
    const capped = Math.max(-0.9999, Math.min(0.9999, r));
    return { r, n: both.length, p: twoSided(Math.atanh(capped) * Math.sqrt(Math.max(0.5, n - 3))), strength: strengthWord(r) };
  }
  const related = (a, b) => a.family === b.family || (a.from || []).includes(b.family) || (b.from || []).includes(a.family)
    || (a.family === 'heart' && b.key === 'resting_hr') || (b.family === 'heart' && a.key === 'resting_hr');
  /** What moved together with one measure: [{ key, lag, r, n, strength }], strongest first. lag 0: the same day; -1: the other measure
      the day before; 1: the day after. Every pair tried counts towards the limit on chance finds. */
  function movesWith(columns, key) {
    const me = BY_KEY[key];
    const tried = [];
    if (!me || me.sparse) return [];
    for (const other of MEASURES) {
      if (other.sparse || !columns[other.key] || related(me, other)) continue;
      for (const lag of [0, 1, -1]) {
        const c = correlate(columns[key], columns[other.key], lag);
        if (c) tried.push({ key: other.key, lag, ...c });
      }
    }
    tried.sort((a, b) => a.p - b.p);
    let last = -1;
    tried.forEach((c, i) => { if (c.p <= (LIMITS.chance * (i + 1)) / tried.length) last = i; });
    const best = new Map();
    for (const c of tried.slice(0, last + 1)) {
      if (Math.abs(c.r) < LIMITS.minStrength) continue;
      const had = best.get(c.key);
      if (!had || Math.abs(c.r) > Math.abs(had.r)) best.set(c.key, c);
    }
    return [...best.values()].sort((a, b) => Math.abs(b.r) - Math.abs(a.r)).slice(0, LIMITS.strongest);
  }

  // ---- how a number reads -------------------------------------------------------------------------------------------------
  const KG_PER_LB = 0.45359237, MG_PER_MMOL = 18;
  const COUNT = new Intl.NumberFormat('en-US');
  /** The unit shown. units: { weight: 'lb' | 'kg', glucose: 'mg' | 'mmol' }. */
  function unitOf(meta, units = {}) {
    if (meta.weight) return units.weight === 'kg' ? 'kg' : 'lb';
    if (meta.glucose) return units.glucose === 'mmol' ? 'mmol/L' : 'mg/dL';
    if (meta.temperature) return units.weight === 'kg' ? '°C' : '°F'; // the weight unit says which system the person uses
    return meta.unit;
  }
  /** The stored number in the unit shown (sleep in hours): what the charts draw. diff: the value is a change, which matters for °F. */
  function shown(meta, value, units = {}, diff = false) {
    if (value == null) return null;
    if (meta.weight) return units.weight === 'kg' ? value : value / KG_PER_LB;
    if (meta.glucose) return units.glucose === 'mmol' ? value / MG_PER_MMOL : value;
    if (meta.temperature && units.weight !== 'kg') return value * 1.8 + (diff ? 0 : 32);
    return meta.duration ? value / 60 : value;
  }
  const digitsOf = (meta, units = {}) => (meta.glucose && units.glucose === 'mmol' ? 1 : meta.digits);
  /** "1,840 kcal", "172.4 lb", "7 h 05 min". diff: a change, with its sign ("+120 kcal", "−0.4 lb"). */
  function format(meta, value, units = {}, { diff = false, unit = true, extra = 0 } = {}) {
    if (value == null) return '–';
    const sign = value < 0 ? '−' : diff ? '+' : '';
    if (meta.duration) {
      const min = Math.round(Math.abs(value));
      const text = min >= 60 ? `${Math.floor(min / 60)} h ${String(min % 60).padStart(2, '0')} min` : `${min} min`;
      return min === 0 ? '0 min' : `${sign}${text}`;
    }
    const digits = digitsOf(meta, units) + extra;
    const x = Math.abs(shown(meta, value, units, diff)).toFixed(digits);
    const [whole, part] = x.split('.');
    const text = `${COUNT.format(Number(whole))}${part ? `.${part}` : ''}`;
    const u = unitOf(meta, units);
    return `${Number(x) === 0 ? '' : sign}${text}${unit ? (u === '%' ? '%' : ` ${u}`) : ''}`;
  }

  KH.healthHistory = { peptideKey, addPeptides, changes, usualGap, daysSince, LIMITS, GROUPS, MEASURES, BY_KEY, dayNumber, isoOf, weekdayOf, table, present, mean, quantile, stats, rolling, slopePerWeek, buckets, weekdays,
    monthTable, monthAt, together, byYear, lastYears, bands, busiest,
    lag1, effectiveN, compare, beforeAfter, split, ranks, pearson, twoSided, pairs, correlate, related, movesWith, strengthWord, unitOf, shown, digitsOf, format };
})();
