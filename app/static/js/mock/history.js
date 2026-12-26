/* Kidney Diet Log — demo API: the health history (twin of app/history.py, design note 64).

   GET /api/history answers one number a day for everything recorded: [day number from start, value, foods not listing it?].
   A day with nothing recorded is left out, never a zero.

   Device mode (the iPhone app): while the phone is paired both ways the server's history is asked for too, because Whoop and Withings
   may be connected there. The phone's own days win; the server fills in the rest. Without a server the phone's own log is the answer.

   Parity: tests/data/history_vectors.json (node tests/js/run_vectors.mjs). */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  const { route, MockApi, fail } = M;
  const { addDays, daysBetween, todayStr } = KH.util;
  const { NUTRIENT_KEYS } = KH.rules;
  const DEVICE = !!(KH.flags && KH.flags.DEVICE === true);

  const MAX_HISTORY_DAYS = 3660;
  const DEFAULT_DAYS = 30;
  const WEIGHT_KEYS = { before_dialysis: 'weight_before_kg', after_dialysis: 'weight_after_kg' };
  const WHOOP_DAY = [['recovery_pct', 'recovery_pct'], ['hrv_ms', 'hrv_ms'], ['resting_hr', 'resting_hr'], ['sleep_minutes', 'sleep_minutes'],
    ['sleep_performance_pct', 'sleep_performance_pct']];
  const WHOOP_FINISHED = [['kcal', 'burned_kcal'], ['strain', 'strain']];
  const JOURNAL = { mood: 'mood', energy: 'energy', sleep: 'sleep_level' };
  const SYMPTOMS = ['swelling', 'itching', 'tiredness', 'cramps', 'nausea', 'breathlessness', 'poor_appetite', 'other'];

  const round2 = (x) => Math.floor(Number(x) * 100 + 0.5) / 100; // app/history.py round2
  const mean = (values) => values.reduce((a, b) => a + b, 0) / values.length;
  function groupBy(rows, keyOf) {
    const out = new Map();
    for (const r of rows) { const k = keyOf(r); if (!out.has(k)) out.set(k, []); out.get(k).push(r); }
    return out;
  }

  Object.assign(MockApi.prototype, {
    _historyFirst(userId, end) {
      const days = [this._entries.filter((e) => e.status === 'eaten'), this._weightsOf(userId), this._readingsOf(userId), this._activity().days, this._glucoseOf(userId),
        this._symptomsOf(userId)].flatMap((rows) => rows.map((r) => r.date)).concat(this._labsOf(userId).map((r) => r.taken_on));
      return days.reduce((a, d) => (d <= end && (a == null || d < a) ? d : a), null);
    },
    _historySeries(userId, start, end) {
      const out = {};
      const put = (key, day, value, missing = 0) => {
        if (value == null) return;
        (out[key] || (out[key] = [])).push(missing ? [daysBetween(start, day), round2(value), missing] : [daysBetween(start, day), round2(value)]);
      };
      const inRange = (rows) => rows.filter((r) => r.date >= start && r.date <= end);
      const totals = this._eatenDayTotals(start, end);
      const unknown = this._eatenDayUnknown(start, end);
      const foods = groupBy(this._entries.filter((e) => e.status === 'eaten' && e.date >= start && e.date <= end), (e) => e.date);
      for (const [day, sums] of Object.entries(totals)) {
        for (const k of NUTRIENT_KEYS) {
          const missing = Number((unknown[day] || {})[k] || 0);
          if (missing < foods.get(day).length) put(k, day, sums[k], missing);
        }
      }
      for (const [, rows] of groupBy(inRange(this._weightsOf(userId)), (r) => `${r.date} ${WEIGHT_KEYS[r.context] || ''}`)) {
        put(WEIGHT_KEYS[rows[0].context] || 'weight_kg', rows[0].date, mean(rows.map((r) => r.kg)));
      }
      for (const [day, rows] of groupBy(inRange(this._readingsOf(userId)), (r) => r.date)) {
        for (const k of ['systolic', 'diastolic', 'pulse']) {
          const values = rows.map((r) => r[k]).filter((v) => v != null);
          if (values.length) put(k, day, mean(values));
        }
      }
      for (const [day, rows] of groupBy(inRange(this._glucoseOf(userId)), (r) => r.date)) {
        const values = rows.map((r) => r.mg_dl);
        put('glucose_avg', day, mean(values));
        put('glucose_min', day, Math.min(...values));
        put('glucose_max', day, Math.max(...values));
      }
      const act = this._activity();
      const trained = new Map([...groupBy(inRange(act.workouts), (r) => r.date)].map(([day, rows]) => [day, rows.reduce((a, r) => a + (r.minutes || 0), 0)]));
      const seen = new Set();
      for (const d of inRange(act.days)) {
        if (seen.has(d.date)) continue;
        seen.add(d.date);
        for (const [column, key] of [...WHOOP_DAY, ...(d.finished ? WHOOP_FINISHED : [])]) put(key, d.date, d[column]);
        if (d.finished && !trained.has(d.date)) trained.set(d.date, 0);
      }
      for (const [day, minutes] of trained) put('workout_minutes', day, minutes);
      for (const [, rows] of groupBy(inRange(this._symptomsOf(userId)), (r) => `${r.date} ${r.symptom}`)) {
        const { symptom, date } = rows[0];
        const levels = rows.map((r) => r.severity);
        if (JOURNAL[symptom]) put(JOURNAL[symptom], date, mean(levels));
        else if (SYMPTOMS.includes(symptom)) put(`symptom_${symptom}`, date, Math.max(...levels));
      }
      for (const [, rows] of groupBy(this._labsOf(userId).filter((r) => r.taken_on >= start && r.taken_on <= end), (r) => `${r.taken_on} ${r.analyte}`)) {
        if (KH.kidney.ANALYTE_KEYS.includes(rows[0].analyte)) put(`lab_${rows[0].analyte}`, rows[0].taken_on, mean(rows.map((r) => r.value)));
      }
      return Object.fromEntries(Object.keys(out).sort().map((k) => [k, out[k].sort((a, b) => a[0] - b[0])]));
    },
    _history(userId, startParam, endParam) {
      const end = endParam ? this._dateParam(endParam, 'end') : todayStr();
      const first = this._historyFirst(userId, end);
      let start;
      if (startParam) {
        start = this._dateParam(startParam, 'start');
        if (end < start) fail(400, 'end must not be before start');
        if (daysBetween(start, end) >= MAX_HISTORY_DAYS) fail(400, `range too large (max ${MAX_HISTORY_DAYS} days)`);
      } else {
        const oldest = addDays(end, -(MAX_HISTORY_DAYS - 1));
        start = first ? (first > oldest ? first : oldest) : addDays(end, -(DEFAULT_DAYS - 1));
      }
      return { start, end, first, series: this._historySeries(userId, start, end) };
    },
  });

  // Two answers as one: every day of either, and this phone's own number where both have one.
  function merged(here, there) {
    const start = here.start < there.start ? here.start : there.start;
    const series = {};
    for (const part of [there, here]) {
      const shift = daysBetween(start, part.start);
      for (const [key, points] of Object.entries(part.series || {})) {
        const days = series[key] || (series[key] = new Map());
        for (const [n, ...rest] of points) days.set(n + shift, [n + shift, ...rest]);
      }
    }
    const firsts = [here.first, there.first].filter(Boolean).sort();
    return { start, end: here.end, first: firsts[0] || null,
      series: Object.fromEntries(Object.entries(series).map(([k, days]) => [k, [...days.values()].sort((a, b) => a[0] - b[0])])) };
  }
  async function fromServer(query) {
    const S = M.serverApi;
    if (!S || !(await S.offers('history'))) return null;
    const res = await S.call('GET', `/api/history${query ? `?${query}` : ''}`);
    return !res.offline && !res.error && res.status === 200 && res.json && res.json.series && typeof res.json.start === 'string' ? res.json : null;
  }

  route('GET', '/api/history', function ({ qp }) {
    const user = this._currentUser();
    const here = this._history(user.id, qp('start'), qp('end'));
    if (!DEVICE) return here;
    const query = KH.util.qs({ start: qp('start') || undefined, end: here.end });
    return fromServer(query).then((there) => (there ? merged(here, there) : here), () => here);
  });
  M.mergedHistory = merged;
})();
