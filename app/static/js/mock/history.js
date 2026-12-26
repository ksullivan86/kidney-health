/* Kidney Diet Log — demo API: the health history (twin of app/history.py, design notes 64 and 66).

   GET /api/history answers one number a day for everything recorded: [day number from start, value, foods not listing it?].
   A day with nothing recorded is left out, never a zero.
   GET /api/history/years answers the same by month, and GET /api/history/habits the foods eaten most, calories by meal and by the hour
   they were logged, and workouts by sport.

   Device mode (the iPhone app): while the phone is paired both ways the server's history is asked for too, because Whoop and Withings
   may be connected there. The phone's own days win; the server fills in the rest: day by day, and for a month the side with more days. Without a server the phone's own log is the answer.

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
    ['sleep_performance_pct', 'sleep_performance_pct'], ...['light_minutes', 'deep_minutes', 'rem_minutes', 'awake_minutes', 'sleep_need_minutes',
      'sleep_efficiency_pct', 'sleep_consistency_pct', 'respiratory_rate', 'spo2_pct', 'skin_temp_c'].map((k) => [k, k])];
  const WHOOP_FINISHED = [['kcal', 'burned_kcal'], ['strain', 'strain'], ['avg_hr', 'avg_hr']];
  const BODY = [['fat_pct', 'body_fat_pct'], ['muscle_kg', 'muscle_kg'], ['water_kg', 'water_kg'], ['bone_kg', 'bone_kg']];
  const ACTIVE_STRAIN = 10; // where WHOOP's "moderate" begins
  const MOST_EATEN = 30;
  const MEALS = ['breakfast', 'lunch', 'dinner', 'snack'];
  const JOURNAL = { mood: 'mood', energy: 'energy', sleep: 'sleep_level' };
  const SYMPTOMS = ['swelling', 'itching', 'tiredness', 'cramps', 'nausea', 'breathlessness', 'poor_appetite', 'other'];

  const round2 = (x) => Math.floor(Number(x) * 100 + 0.5) / 100; // app/history.py round2
  const mean = (values) => values.reduce((a, b) => a + b, 0) / values.length;
  function groupBy(rows, keyOf) {
    const out = new Map();
    for (const r of rows) { const k = keyOf(r); if (!out.has(k)) out.set(k, []); out.get(k).push(r); }
    return out;
  }

  const monthsBetween = (a, b) => (Number(b.slice(0, 4)) - Number(a.slice(0, 4))) * 12 + Number(b.slice(5, 7)) - Number(a.slice(5, 7));
  /** A moment (ms) as [YYYY-MM-DD, hour] on the clock of `zone`; a zone nobody has is refused. */
  function clockOf(zone) {
    let f = null;
    try { f = new Intl.DateTimeFormat('en-CA', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', hourCycle: 'h23' }); } catch (e) {
      fail(400, 'zone must be a time zone name, such as America/Los_Angeles');
    }
    return (ms) => { const p = Object.fromEntries(f.formatToParts(new Date(ms)).map((x) => [x.type, x.value])); return [`${p.year}-${p.month}-${p.day}`, Number(p.hour) % 24]; };
  }

  Object.assign(MockApi.prototype, {
    _historyFirst(userId, end) {
      const days = [this._entries.filter((e) => e.status === 'eaten'), this._weightsOf(userId), this._readingsOf(userId), this._activity().days, this._glucoseOf(userId),
        this._symptomsOf(userId), this._activity().workouts, this._activity().body || []].flatMap((rows) => rows.map((r) => r.date)).concat(this._labsOf(userId).map((r) => r.taken_on));
      return days.reduce((a, d) => (d <= end && (a == null || d < a) ? d : a), null);
    },
    _historySeries(userId, start, end) {
      const out = {};
      const put = (key, day, value, missing = 0) => {
        if (value == null) return;
        (out[key] || (out[key] = [])).push(missing ? [daysBetween(start, day), round2(value), missing] : [daysBetween(start, day), round2(value)]);
      };
      const inRange = (rows) => rows.filter((r) => r.date >= start && r.date <= end);
      const act = this._activity();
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
      for (const [day, rows] of groupBy(inRange(act.body || []), (r) => r.date)) {
        for (const [column, key] of BODY) {
          const values = rows.map((r) => r[column]).filter((v) => v != null);
          if (values.length) put(key, day, mean(values));
        }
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
      const trained = new Map([...groupBy(inRange(act.workouts), (r) => r.date)].map(([day, rows]) => [day, rows.some((r) => r.minutes != null) ? rows.reduce((a, r) => a + (r.minutes || 0), 0) : null]));
      const active = new Map([...trained.keys(), ...inRange(this._activitySource().more || []).map((m) => m.date)].map((day) => [day, 1]));
      const seen = new Set();
      for (const d of inRange(act.days)) {
        if (seen.has(d.date)) continue;
        seen.add(d.date);
        for (const [column, key] of [...WHOOP_DAY, ...(d.finished ? WHOOP_FINISHED : [])]) put(key, d.date, d[column]);
        if (!d.finished) continue;
        if (!trained.has(d.date)) trained.set(d.date, 0);
        if ((d.strain || 0) >= ACTIVE_STRAIN) active.set(d.date, 1);
        if (!active.has(d.date)) active.set(d.date, 0);
      }
      for (const [day, on] of active) put('active_day', day, on);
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
    _historyYears(userId, endParam) {
      const end = endParam ? this._dateParam(endParam, 'end') : todayStr();
      const first = this._historyFirst(userId, end);
      const oldest = addDays(end, -(MAX_HISTORY_DAYS - 1));
      const start = first && first > oldest ? first : first ? oldest : end;
      const series = {};
      for (const [key, points] of Object.entries(this._historySeries(userId, start, end))) {
        series[key] = [...groupBy(points.map(([n, value]) => ({ month: monthsBetween(start, addDays(start, n)), value })), (p) => p.month)]
          .map(([month, rows]) => [month, round2(mean(rows.map((r) => r.value))), rows.length]);
      }
      return { first, end, start: start.slice(0, 7), months: monthsBetween(start, end) + 1, series };
    },
    _historyHabits(userId, start, end, zone) {
      const eaten = this._entries.filter((e) => e.status === 'eaten' && e.date >= start && e.date <= end);
      const kcalOf = (rows) => { const v = rows.map((e) => e.nutrients.calories_kcal).filter((q) => q != null); return v.length ? v.reduce((a, b) => a + b, 0) : null; };
      const daysOf = (rows) => new Set(rows.map((e) => e.date)).size;
      const foods = [...groupBy(eaten, (e) => e.food_id)].map(([food_id, rows]) => {
        const kcal = kcalOf(rows), last = rows.reduce((a, b) => (b.id > a.id ? b : a));
        return { food_id, name: last.food_name, times: rows.length, days: daysOf(rows), kcal: kcal == null ? null : round2(kcal) };
      });
      const often = [...foods].sort((a, b) => b.times - a.times || (b.kcal || 0) - (a.kcal || 0) || a.food_id - b.food_id);
      const most = new Set([...often.slice(0, MOST_EATEN), ...[...foods].sort((a, b) => (b.kcal || 0) - (a.kcal || 0) || a.food_id - b.food_id).slice(0, MOST_EATEN)].map((f) => f.food_id));
      const byMeal = groupBy(eaten, (e) => e.meal);
      const clock = clockOf(zone);
      const hours = new Map();
      for (const e of eaten) {
        const kcal = e.nutrients.calories_kcal, at = Date.parse(e.created_at);
        if (!(kcal > 0) || !Number.isFinite(at)) continue;
        const [day, hour] = clock(at);
        if (day === e.date) hours.set(hour, (hours.get(hour) || 0) + kcal);
      }
      const workouts = this._activity().workouts.filter((w) => w.date >= start && w.date <= end);
      const add = (rows, key) => rows.reduce((a, r) => a + (r[key] || 0), 0);
      const sports = [...groupBy(workouts, (w) => w.sport)].map(([sport, rows]) => {
        const strain = rows.map((w) => w.strain).filter((v) => v != null);
        return { sport, times: rows.length, minutes: add(rows, 'minutes'), kcal: add(rows, 'kcal'), strain: strain.length ? round2(mean(strain)) : null };
      }).sort((a, b) => b.times - a.times || (a.sport < b.sport ? -1 : 1));
      const zoned = workouts.filter((w) => w.zones).map((w) => w.zones.split(',').map(Number));
      return { start, end, food_days: daysOf(eaten), kcal: round2(foods.reduce((a, f) => a + (f.kcal || 0), 0)), foods: often.filter((f) => most.has(f.food_id)),
        meals: MEALS.filter((k) => byMeal.has(k)).map((meal) => ({ meal, kcal: round2(kcalOf(byMeal.get(meal)) || 0), days: daysOf(byMeal.get(meal)) })),
        hours: [...hours].sort((a, b) => a[0] - b[0]).map(([hour, kcal]) => [hour, round2(kcal)]), sports,
        zone_minutes: zoned.length ? [0, 1, 2, 3, 4, 5].map((i) => zoned.reduce((a, z) => a + z[i], 0)) : null };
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
  // Years: each month from the side that has more days of it, the phone's own when they are equal.
  function mergedYears(here, there) {
    const start = here.start < there.start ? here.start : there.start;
    const series = {};
    for (const part of [there, here]) {
      const shift = monthsBetween(start, part.start);
      for (const [key, points] of Object.entries(part.series || {})) {
        const months = series[key] || (series[key] = new Map());
        for (const [n, value, days] of points) if (!months.has(n + shift) || days >= months.get(n + shift)[2]) months.set(n + shift, [n + shift, value, days]);
      }
    }
    return { first: [here.first, there.first].filter(Boolean).sort()[0] || null, end: here.end, start, months: monthsBetween(start, here.end) + 1,
      series: Object.fromEntries(Object.entries(series).map(([k, months]) => [k, [...months.values()].sort((a, b) => a[0] - b[0])])) };
  }
  // Habits: food from the side with more logged days, workouts from the side with more of them.
  function mergedHabits(here, there) {
    const count = (x) => x.sports.reduce((a, s) => a + s.times, 0);
    const food = there.food_days > here.food_days ? there : here, sport = count(there) > count(here) ? there : here;
    return { ...food, sports: sport.sports, zone_minutes: sport.zone_minutes };
  }
  async function fromServer(query, path = '') {
    const S = M.serverApi;
    if (!S || !(await S.offers('history'))) return null;
    const res = await S.call('GET', `/api/history${path}${query ? `?${query}` : ''}`);
    return !res.offline && !res.error && res.status === 200 && res.json && typeof res.json.start === 'string' ? res.json : null;
  }

  route('GET', '/api/history', function ({ qp }) {
    const user = this._currentUser();
    const here = this._history(user.id, qp('start'), qp('end'));
    if (!DEVICE) return here;
    const query = KH.util.qs({ start: qp('start') || undefined, end: here.end });
    return fromServer(query).then((there) => (there ? merged(here, there) : here), () => here);
  });
  route('GET', '/api/history/years', function ({ qp }) {
    const user = this._currentUser();
    const here = this._historyYears(user.id, qp('end'));
    if (!DEVICE) return here;
    return fromServer(KH.util.qs({ end: here.end }), '/years').then((there) => (there && there.first ? (here.first ? mergedYears(here, there) : there) : here), () => here);
  });
  route('GET', '/api/history/habits', function ({ qp }) {
    const user = this._currentUser();
    const start = this._dateParam(qp('start'), 'start'), end = this._dateParam(qp('end'), 'end');
    if (end < start) fail(400, 'end must not be before start');
    if (daysBetween(start, end) >= MAX_HISTORY_DAYS) fail(400, `range too large (max ${MAX_HISTORY_DAYS} days)`);
    const zone = qp('zone') || 'UTC';
    const here = this._historyHabits(user.id, start, end, zone);
    if (!DEVICE) return here;
    return fromServer(KH.util.qs({ start, end, zone }), '/habits').then((there) => (there ? mergedHabits(here, there) : here), () => here);
  });
  M.mergedHistory = merged;
  M.mergedYears = mergedYears;
  M.mergedHabits = mergedHabits;
})();
