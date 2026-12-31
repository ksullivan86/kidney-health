/* Kidney Diet Log — demo API: the food log, day / range / period summaries and CSV export
   (twins of app/log.py and app/periods.py).

   v0.3 (ARCHITECTURE.md "M2 API: guidance", "Log changes"): every entry carries `purpose` ("hypo" = it
   treated a low, else null) and `client_id` (the offline outbox's UUID, lower-case, unique per person);
   a repeated client_id answers with the entry already created; POST /api/log/batch adds 1–40 entries all
   or nothing. A hypo_treatment food defaults to purpose "hypo" unless the request says "none". Quick add takes
   gtin and ingredients_text (barcodes): the new custom food keeps the barcode and gets the additive scan.

   Offline edits and deletes (ARCHITECTURE.md "Offline edits and deletes"): every entry carries `version`, a hash of its
   content (`entryVersion`, the twin of log.entry_version, checked by tests/data/entry_version_vectors.json), and
   PUT / DELETE /api/log/{id} take If-Match: a version that is not the entry's now answers 412 with
   {detail, current: the entry} and changes nothing. No header, no check. */
(() => {
  'use strict';
  const KH = window.KH;
  const { NUT, NUTRIENT_KEYS, MEAL_KEYS, ASSESSMENT, pyRound, pyRepr, pyFmt, pyFsum, sqliteSum, roundValue, roundNutrients, isIntUnit,
    evaluateWarnings, ratingFromWarnings, emptyTotals, addTotals, countUnknown, mergeUnknown, markUnknown, scaleNutrients, statusLevel,
    dailyStatus, buildAlerts, mealCarbAlerts, summaryTarget, targetBounds, overAt, carbTolerance } = KH.rules;
  const { todayStr, addDays, daysBetween, weekdayMon } = KH.util;
  const M = KH.mock;
  const { route, MockApi, Check, fail, failFields, MEAL_RANK, MAX_INTERDIALYTIC_DAYS } = M;

  const INTERDIALYTIC_KEYS = ['potassium_mg', 'sodium_mg', 'fluid_ml'];
  const CLEAR_PLANNED_MAX_DAYS = 90; // models.CLEAR_PLANNED_MAX_DAYS: the most PLAN_DAYS_MAX may be (the route applies the setting itself)
  const NOTE_DAILY = 'Potassium, sodium and fluid are judged day by day: a day well over the limit is a risk on its own, '
    + 'and a low day does not bank against a high one.';
  const NOTE_WEEKLY = 'Phosphorus and protein are judged on the weekly average: blood phosphate and nutritional status '
    + 'reflect weeks of intake, so an average above target matters more than one high day.';
  const NOTE_CARBS = 'Carbohydrate is counted per meal and per day for insulin; its weekly average is informational.';
  const NOTE_GENERAL = 'Each number is set against your own goals and limits in Profile. An average counts only the days with food logged.';
  const NOTE_INTERDIALYTIC = 'Between hemodialysis sessions potassium, sodium and fluid accumulate until the next session; '
    + "the 'since last dialysis' totals cover the current interval (the long weekend gap is the one to watch).";
  const NOTE_NO_DIALYSIS_DAYS = 'Set your dialysis days in the profile to see potassium, sodium and fluid totals since your last session.';
  const NOTE_CAPPED = `No dialysis day fell within the last ${MAX_INTERDIALYTIC_DAYS} days, so the interval is capped at ${MAX_INTERDIALYTIC_DAYS} days.`;
  // log.CSV_COLUMNS: v0.3 adds purpose (guidance) and the food's source and licence (barcodes, ODbL notice).
  const CSV_COLUMNS = ['id', 'date', 'meal', 'status', 'food_id', 'food_name', 'servings', 'grams', 'note', ...NUTRIENT_KEYS, 'created_at', 'updated_at',
    'purpose', 'source', 'source_license'];
  const HYPO_PURPOSE = 'hypo';
  const MAX_LOG_BATCH = 40;
  const CLIENT_ID_RE = /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/;
  // log.resolve_purpose: "hypo" / "none" as asked; left out, "hypo" for a hypo_treatment food.
  function resolvePurpose(food, requested) {
    if (requested === HYPO_PURPOSE) return HYPO_PURPOSE;
    if (requested === 'none') return null;
    return (food.flags || []).includes('hypo_treatment') ? HYPO_PURPOSE : null;
  }
  // models.validate_client_id (a field validator on `str | None`).
  function checkClientId(c, key = 'client_id') {
    if (!c.has(key)) { c.out[key] = null; return; }
    const v = c.body[key];
    if (v == null) { c.out[key] = null; return; }
    if (typeof v !== 'string') { c.err(key, 'Input should be a valid string'); return; }
    const t = v.trim();
    if (!CLIENT_ID_RE.test(t)) { c.err(key, 'must be a UUID such as 0f8fad5b-d9cb-469f-a165-70867728950e'); return; }
    c.out[key] = t.toLowerCase();
  }
  // models.LogCreate's group (design note 49): a UUID and a name of 1 to 80 characters, both or neither.
  function checkGroup(c) {
    const id = c.body.group_id, name = c.body.group_name;
    c.out.group_id = null; c.out.group_name = null;
    if (id == null && name == null) return;
    if (id != null && (typeof id !== 'string' || !CLIENT_ID_RE.test(id.trim()))) { c.err('group_id', 'must be a UUID such as 0f8fad5b-d9cb-469f-a165-70867728950e'); return; }
    if (name != null && (typeof name !== 'string' || !name.trim() || name.trim().length > 80)) { c.err('group_name', 'String should have 1 to 80 characters'); return; }
    if ((id == null) !== (name == null)) { c.err('group_id', 'group_id and group_name go together: give both or neither'); return; }
    c.out.group_id = id.trim().toLowerCase(); c.out.group_name = name.trim();
  }

  // log.entry_version: FNV-1a (64 bit) over the canonical text of what a person sees and edits of an entry. Written
  // without TextEncoder so it also runs where the page has none; the same text and the same hash as the server's.
  const VERSION_FIELDS = ['date', 'meal', 'food_name', 'servings', 'grams', 'note', 'status', 'purpose'];
  const FNV_OFFSET = 0xcbf29ce484222325n, FNV_PRIME = 0x100000001b3n, FNV_MASK = 0xffffffffffffffffn;
  function utf8(text) {
    const out = [];
    for (const ch of String(text)) {
      const c = ch.codePointAt(0);
      if (c < 0x80) out.push(c);
      else if (c < 0x800) out.push(0xc0 | (c >> 6), 0x80 | (c & 63));
      else if (c < 0x10000) out.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
      else out.push(0xf0 | (c >> 18), 0x80 | ((c >> 12) & 63), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
    }
    return out;
  }
  function versionPiece(value) {
    if (value == null) return '~';
    if (typeof value === 'string') return `s${utf8(value).length}:${value}`;
    return `n${String(Number(value))};`;
  }
  function entryVersion(entry) {
    let text = VERSION_FIELDS.map((name) => versionPiece(entry[name])).join('');
    text += NUTRIENT_KEYS.map((key) => versionPiece(entry.nutrients[key])).join('');
    let digest = FNV_OFFSET;
    for (const byte of utf8(text)) digest = ((digest ^ BigInt(byte)) * FNV_PRIME) & FNV_MASK;
    return digest.toString(16).padStart(16, '0');
  }
  // log.version_matches: RFC 9110 strong comparison of an If-Match header (null = none sent) with an entry's version.
  function versionMatches(header, version) {
    if (header == null) return true;
    for (let tag of String(header).split(',')) {
      tag = tag.trim();
      if (tag === '*') return true;
      if (tag.startsWith('W/') || tag.startsWith('w/')) continue;
      if (tag.replace(/^"+|"+$/g, '') === version) return true;
    }
    return false;
  }

  // periods.pattern_alerts (v0.3.1, docs/dev/plans/v0.3.1.md item 4): the last few days joined with the plan. Display
  // rules, not clinical thresholds: every number compared is the person's own target (handbook/REVIEW.md).
  const RECENT_DAYS = 3, RECENT_HIGH_DAYS = 2, WEEKLY_DAYS = 7, WEEKLY_MIN_LOGGED_DAYS = 3, MAX_PATTERN_SOURCES = 2;
  const DAILY_PATTERN_KEYS = ['potassium_mg', 'sodium_mg', 'fluid_ml'];
  const WEEKLY_PATTERN_KEYS = ['phosphorus_mg', 'protein_g'];
  const WEEKDAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
  // Left some (design note 52): the twin of app/left.py. `food` and `leftFood` are per serving; no leftFood means the same food.
  function afterLeftover(food, foodServingG, weighedG, leftG, leftFood = null, leftServingG = null) {
    if (!(weighedG > 0 && leftG > 0)) throw new RangeError('weights must be more than 0');
    if (leftG >= weighedG) throw new RangeError('the leftover must weigh less than what was logged');
    if (leftFood == null) return scaleNutrients(food, (weighedG - leftG) / foodServingG);
    if (!(leftServingG > 0)) throw new RangeError('the leftover food needs a serving weight');
    const whole = scaleNutrients(food, weighedG / foodServingG);
    const off = scaleNutrients(leftFood, leftG / leftServingG);
    return Object.fromEntries(NUTRIENT_KEYS.map((k) => [k, whole[k] == null || off[k] == null ? whole[k] : Math.max(0, whole[k] - off[k])]));
  }
  const LEFT_NEEDS_WEIGHT = 'This food has no usable weight, so a leftover cannot be taken off. Change the servings instead.';
  const LEFT_TOO_MUCH = 'The leftover must weigh less than what was logged.';

  function dayValue(dayValues, d, key) { const v = Number((dayValues[d] || {})[key] || 0); return Number.isFinite(v) ? v : 0; }
  function sourcesText(key, sources) {
    const byName = new Map();
    for (const [name, nutrients] of sources) {
      const v = Number((nutrients || {})[key] || 0);
      if (v > 0 && Number.isFinite(v)) byName.set(name, (byName.get(name) || 0) + v);
    }
    const top = [...byName.entries()].sort((a, b) => (b[1] - a[1]) || (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0)).slice(0, MAX_PATTERN_SOURCES);
    if (!top.length) return '';
    const parts = top.map(([name, v]) => `${name} (${pyFmt(key, v)} ${NUT[key].unit})`);
    return parts.length === 1 ? ` The planned food adding the most: ${parts[0]}.` : ` The planned foods adding the most: ${parts[0]} and ${parts[1]}.`;
  }
  function patternAlerts(day, dayValues, plannedTotals, plannedSources, targets, { dialysis = 'none', dialysisDays = null, aboutPct = 0 } = {}) {
    const out = [];
    const sources = [...plannedSources];
    const interval = dialysis === 'hemodialysis' ? MockApi.prototype._interdialyticInterval(day, dialysisDays) : null;
    for (const key of DAILY_PATTERN_KEYS) {
      const limit = summaryTarget(targets[key]);
      if (limit == null || !(Number(plannedTotals[key] || 0) > 0)) continue;
      const n = NUT[key];
      if (interval) {
        const days = Number(interval.days);
        if (days < 2) continue;
        const values = [];
        for (let i = 0; i < days; i++) values.push(dayValue(dayValues, addDays(interval.since, i), key));
        const total = pyFsum(values);
        const cap = limit * days;
        if (total > cap) {
          out.push({ level: 'over', nutrient: key, kind: 'interdialytic', message:
            `Since your last dialysis day (${WEEKDAY_NAMES[weekdayMon(interval.since)]}), ${n.label.toLowerCase()} adds up to `
            + `${pyFmt(key, total)} / ${pyFmt(key, cap)} ${n.unit} with what's planned (${days} days at ${pyFmt(key, limit)} ${n.unit}).`
            + sourcesText(key, sources) });
        }
        continue;
      }
      const total = dayValue(dayValues, day, key);
      if (!(total > limit)) continue;
      let high = 0;
      for (let back = 1; back <= RECENT_DAYS; back++) if (dayValue(dayValues, addDays(day, -back), key) > limit) high += 1;
      if (high >= RECENT_HIGH_DAYS) {
        const when = high === RECENT_DAYS ? `each of the last ${RECENT_DAYS} days` : `${high} of the last ${RECENT_DAYS} days`;
        out.push({ level: 'over', nutrient: key, kind: 'recent_days', message:
          `${n.label} was over your limit on ${when}, and with what's planned it goes over again: `
          + `${pyFmt(key, total)} / ${pyFmt(key, limit)} ${n.unit}.` + sourcesText(key, sources) });
      }
    }
    for (const key of WEEKLY_PATTERN_KEYS) {
      const target = summaryTarget(targets[key]);
      if (target == null || !(Number(plannedTotals[key] || 0) > 0)) continue;
      const limitAt = overAt(key, targetBounds(targets[key])[0], target, aboutPct);
      const logged = [];
      for (let back = 0; back < WEEKLY_DAYS; back++) {
        const d = addDays(day, -back);
        if (Object.prototype.hasOwnProperty.call(dayValues, d)) logged.push(d);
      }
      if (logged.length < WEEKLY_MIN_LOGGED_DAYS) continue;
      const average = pyFsum(logged.map((d) => dayValue(dayValues, d, key))) / logged.length;
      if (average / target > limitAt) {
        const n = NUT[key];
        out.push({ level: 'caution', nutrient: key, kind: 'weekly_average', message:
          `With what's planned, ${n.label.toLowerCase()} averages ${pyFmt(key, average)} ${n.unit} a day over `
          + `the ${logged.length} days you logged this past week, above your ${pyFmt(key, target)} ${n.unit} target. `
          + 'It is judged on the weekly average, so lighter days around it balance it out.' + sourcesText(key, sources) });
      }
    }
    return out;
  }
  // log.pattern_inputs: per date, the totals each day stands for (eaten before today, eaten + planned from today on),
  // the planned totals and the planned entries without low treatments; sums in row order.
  function patternInputs(rows, today) {
    const values = {}, planned = {}, sources = {};
    for (const row of rows) {
      const d = row.date;
      const isPlanned = row.status === 'planned';
      if (isPlanned) {
        addTotals(planned[d] || (planned[d] = emptyTotals()), row.nutrients);
        if (row.purpose !== HYPO_PURPOSE) (sources[d] || (sources[d] = [])).push([row.food_name, row.nutrients]);
      }
      if (!isPlanned || d >= today) addTotals(values[d] || (values[d] = emptyTotals()), row.nutrients);
    }
    return { values, planned, sources };
  }
  // log.day_pattern_alerts: only from today on, and only for a day with something planned.
  function dayPatternAlerts(day, inputs, profile, today) {
    if (day < today || !inputs.planned[day]) return [];
    return patternAlerts(day, inputs.values, inputs.planned[day], inputs.sources[day] || [], profile.targets,
      { dialysis: profile.dialysis, dialysisDays: profile.dialysis_days, aboutPct: profile.about_tolerance_pct || 0 });
  }

  function csvCell(v) {
    if (v == null) return '';
    const s = String(v);
    return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  }

  Object.assign(MockApi.prototype, {
    _insertEntry({ date, meal, food, servings, grams = null, note = null, status = 'eaten', createdAt = null, purpose = null, clientId = null,
      groupId = null, groupName = null, groupMealId = null }) {
      const now = createdAt || this._stamp();
      const row = { id: this._nextEntryId++, date, meal, food_id: food.id, food_name: food.name, servings: Number(servings),
        grams: grams == null ? null : Number(grams), note: note == null ? null : note, status,
        nutrients: scaleNutrients(food.nutrients, Number(servings)), purpose: purpose === HYPO_PURPOSE ? HYPO_PURPOSE : null,
        client_id: clientId || M.newClientId(), created_at: now, updated_at: now, // schema step 38: every entry has one (note 39 §8.2)
        group_id: groupId && groupName ? groupId : null, group_name: groupId && groupName ? groupName : null, // step 50, note 49
        group_meal_id: groupId && groupName && groupMealId ? Number(groupMealId) : null, // step 51: the saved meal it came from
        weighed_g: null, left_g: null, left_food_id: null, left_food_name: null }; // step 53: Left some (note 52)
      this._entries.push(row);
      return row;
    },
    _entry(id) { return this._entries.find((e) => e.id === Number(id)) || null; },
    _entryByClientId(clientId) { return clientId ? this._entries.find((e) => e.client_id === clientId) || null : null; },
    // log.entry_fields without the version and the Care helper's name: what the export holds of an entry (js/mock/export.js).
    _entryFields(row) {
      const food = this._food(row.food_id) || { flags: [], kidney_notes: null };
      const warnings = evaluateWarnings(row.nutrients, food.flags, food.kidney_notes, 'in this entry');
      return { id: row.id, date: row.date, meal: row.meal, food_id: row.food_id, food_name: row.food_name, servings: pyRound(row.servings, 3),
        grams: row.grams == null ? null : pyRound(row.grams, 1), note: row.note, status: row.status, nutrients: roundNutrients(row.nutrients),
        warnings, kidney_rating: ratingFromWarnings(warnings), purpose: row.purpose || null, client_id: row.client_id || null,
        group_id: row.group_id || null, group_name: row.group_name || null, group_meal_id: row.group_meal_id || null,
        weighed_g: row.weighed_g == null ? null : pyRound(row.weighed_g, 1), left_g: row.left_g == null ? null : pyRound(row.left_g, 1),
        left_food_id: row.left_food_id == null ? null : row.left_food_id, left_food_name: row.left_food_name == null ? null : row.left_food_name,
        created_at: row.created_at, updated_at: row.updated_at };
    },
    _entryView(row) {
      const view = this._entryFields(row);
      view.version = entryVersion(view);
      view.added_by = row.added_by || null; // schema step 27: the Care helper who planned it (not part of the version)
      return view;
    },
    // fetch_entries: ORDER BY date, meal, status (eaten first), created_at, id
    _fetchEntries({ start = null, end = null, status = null, meal = null } = {}) {
      return this._entries.filter((e) => (!start || e.date >= start) && (!end || e.date <= end) && (!status || e.status === status) && (!meal || e.meal === meal))
        .sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0)
          || (MEAL_RANK[a.meal] ?? 3) - (MEAL_RANK[b.meal] ?? 3)
          || (a.status === 'eaten' ? 0 : 1) - (b.status === 'eaten' ? 0 : 1)
          || (a.created_at < b.created_at ? -1 : a.created_at > b.created_at ? 1 : 0)
          || a.id - b.id);
    },
    // log.carb_tolerance_for: the person's guidance.carb_tolerance_g (the registry default is 10 g).
    _carbTolerance() {
      const s = (this._effectiveSetting('guidance', this._currentUser().id).value) || {};
      return carbTolerance(s.carb_tolerance_g);
    },
    _dayFigures(rows, carbToleranceG = 0) {
      const p = this._profile;
      const eaten = emptyTotals(), planned = emptyTotals();
      const meals = Object.fromEntries(MEAL_KEYS.map((m) => [m, emptyTotals()]));
      const plannedMeals = Object.fromEntries(MEAL_KEYS.map((m) => [m, emptyTotals()]));
      // log.day_figures (v0.3.1): carbohydrate eaten to treat a low, per meal, is left out of the meal's alert.
      const hypoMeals = {}, projectedHypoMeals = {};
      const LOW_KEYS = ['carbs_g', 'sugar_g']; // log.LOW_KEYS
      const lowEaten = { carbs_g: 0, sugar_g: 0 }, lowProjected = { carbs_g: 0, sugar_g: 0 };
      const counts = { eaten: 0, planned: 0 };
      // log.day_figures: every total says how many entries it misses (values not listed).
      const unknown = {}, plannedUnknown = {};
      const mealUnknown = Object.fromEntries(MEAL_KEYS.map((m) => [m, {}]));
      const plannedMealUnknown = Object.fromEntries(MEAL_KEYS.map((m) => [m, {}]));
      for (const row of rows) {
        if (row.purpose === HYPO_PURPOSE) {
          const carbs = Number((row.nutrients || {}).carbs_g || 0);
          projectedHypoMeals[row.meal] = (projectedHypoMeals[row.meal] || 0) + carbs;
          for (const k of LOW_KEYS) {
            const v = Number((row.nutrients || {})[k] || 0);
            lowProjected[k] += v;
            if (row.status !== 'planned') lowEaten[k] += v;
          }
          if (row.status !== 'planned') hypoMeals[row.meal] = (hypoMeals[row.meal] || 0) + carbs;
        }
        if (row.status === 'planned') {
          addTotals(planned, row.nutrients); addTotals(plannedMeals[row.meal] || (plannedMeals[row.meal] = emptyTotals()), row.nutrients);
          countUnknown(plannedUnknown, row.nutrients); countUnknown(plannedMealUnknown[row.meal] || (plannedMealUnknown[row.meal] = {}), row.nutrients);
          counts.planned += 1;
        } else {
          addTotals(eaten, row.nutrients); addTotals(meals[row.meal] || (meals[row.meal] = emptyTotals()), row.nutrients);
          countUnknown(unknown, row.nutrients); countUnknown(mealUnknown[row.meal] || (mealUnknown[row.meal] = {}), row.nutrients);
          counts.eaten += 1;
        }
      }
      const projected = addTotals({ ...eaten }, planned);
      const projectedUnknown = mergeUnknown(unknown, plannedUnknown);
      const about = p.about_tolerance_pct || 0;
      const tol = carbTolerance(carbToleranceG);
      const status = markUnknown(dailyStatus(eaten, p.targets, p.warn_fraction, about), unknown);
      const projectedStatus = markUnknown(dailyStatus(projected, p.targets, p.warn_fraction, about), projectedUnknown);
      // log.has_meal_carb_goals: a kidney-only profile (diabetes "none") has no per-meal carbohydrate alert (v0.3.1).
      const mealCarbs = (p.diabetes || 'type1') !== 'none';
      // log.day_figures judged(): carbohydrate and sugars without what treated a low, when that changes their level.
      const judged = (values, shown, low) => {
        if (!LOW_KEYS.some((k) => low[k])) return shown;
        const rest = dailyStatus({ ...values, ...Object.fromEntries(LOW_KEYS.map((k) => [k, values[k] - low[k]])) }, p.targets, p.warn_fraction, about);
        return Object.fromEntries(Object.entries(shown).map(([k, v]) => [k, LOW_KEYS.includes(k) && rest[k] && rest[k].level !== v.level ? rest[k] : v]));
      };
      const alerts = [...buildAlerts(judged(eaten, status, lowEaten)), ...(mealCarbs ? mealCarbAlerts(meals, p.targets.carbs_per_meal_g, false, p.targets.carbs_per_snack_g, tol, hypoMeals) : [])];
      let projectedAlerts = [];
      if (counts.planned) {
        const projectedMeals = Object.fromEntries(Object.keys(meals).map((m) => [m, addTotals({ ...meals[m] }, plannedMeals[m] || {})]));
        projectedAlerts = [...buildAlerts(judged(projected, projectedStatus, lowProjected), true),
          ...(mealCarbs ? mealCarbAlerts(projectedMeals, p.targets.carbs_per_meal_g, true, p.targets.carbs_per_snack_g, tol, projectedHypoMeals) : [])];
      }
      return { totals: roundNutrients(eaten), planned_totals: roundNutrients(planned), projected_totals: roundNutrients(projected),
        status, projected_status: projectedStatus,
        meals: Object.fromEntries(Object.entries(meals).map(([m, v]) => [m, roundNutrients(v)])),
        planned_meals: Object.fromEntries(Object.entries(plannedMeals).map(([m, v]) => [m, roundNutrients(v)])),
        alerts, projected_alerts: projectedAlerts, counts,
        unknown, planned_unknown: plannedUnknown, projected_unknown: projectedUnknown, meal_unknown: mealUnknown, planned_meal_unknown: plannedMealUnknown,
        carb_tolerance_g: tol };
    },
    _day(date) {
      const today = todayStr();
      // log.get_day: from today on, the week before as well (v0.3.1's "running high" warnings).
      const window = this._fetchEntries({ start: date >= today ? addDays(date, -(WEEKLY_DAYS - 1)) : date, end: date });
      const rows = window.filter((r) => r.date === date);
      // activity.day_targets (design note 28): an active day raises the targets of this day only.
      const profile = this._profileView();
      const [targets, calorieExtra, activeDay] = this._dayTargets ? this._dayTargets(date, profile) : [profile.targets, null, null];
      const f = MockApi.prototype._dayFigures.call({ _profile: { ...this._profile, targets } }, rows, this._carbTolerance());
      return { date, entries: rows.map((r) => this._entryView(r)), totals: f.totals, planned_totals: f.planned_totals, projected_totals: f.projected_totals,
        targets, status: f.status, projected_status: f.projected_status, meals: f.meals, planned_meals: f.planned_meals,
        alerts: f.alerts, projected_alerts: f.projected_alerts, counts: f.counts,
        unknown: f.unknown, planned_unknown: f.planned_unknown, projected_unknown: f.projected_unknown,
        meal_unknown: f.meal_unknown, planned_meal_unknown: f.planned_meal_unknown, carb_tolerance_g: f.carb_tolerance_g,
        pattern_alerts: dayPatternAlerts(date, patternInputs(window, today), { ...this._profile, targets }, today), calorie_extra: calorieExtra, active_day: activeDay };
    },
    // activity.targets_by_day: the targets a day has on Today (an active day, a day of the weekly planner).
    _targetsOn(date) { return this._dayTargets ? this._dayTargets(date, this._profileView())[0] : this._profile.targets; },
    _range(start, end) {
      start = this._dateParam(start, 'start'); end = this._dateParam(end, 'end');
      this._checkRange(start, end);
      const today = todayStr();
      const window = this._fetchEntries({ start: end >= today ? addDays(start, -(WEEKLY_DAYS - 1)) : start, end });
      const inputs = patternInputs(window, today);
      const byDate = new Map();
      for (const row of window) { if (!byDate.has(row.date)) byDate.set(row.date, []); byDate.get(row.date).push(row); }
      const days = [];
      for (let d = start; d <= end; d = addDays(d, 1)) {
        const own = { ...this._profile, targets: this._targetsOn(d) };
        const f = MockApi.prototype._dayFigures.call({ _profile: own }, byDate.get(d) || []);
        days.push({ date: d, totals: f.totals, planned_totals: f.planned_totals, projected_totals: f.projected_totals, status: f.status,
          projected_status: f.projected_status, counts: f.counts,
          unknown: f.unknown, planned_unknown: f.planned_unknown, projected_unknown: f.projected_unknown,
          pattern_alerts: dayPatternAlerts(d, inputs, own, today) });
      }
      return { days, targets: { ...this._profile.targets } };
    },
    // eaten_day_totals: SQL SUM per date (only days with an eaten entry are present)
    _eatenDayTotals(start, end) {
      const groups = new Map();
      for (const e of [...this._entries].sort((a, b) => a.id - b.id)) {
        if (e.status !== 'eaten' || e.date < start || e.date > end) continue;
        if (!groups.has(e.date)) groups.set(e.date, []);
        groups.get(e.date).push(e);
      }
      const out = {};
      for (const [date, rows] of groups) out[date] = Object.fromEntries(NUTRIENT_KEYS.map((k) => [k, Number(sqliteSum(rows.map((r) => r.nutrients[k])) || 0)]));
      return out;
    },
    // log.eaten_day_unknown: {date: {key: eaten entries without a value}}, only days and keys with a count.
    _eatenDayUnknown(start, end) {
      const out = {};
      for (const e of this._entries) {
        if (e.status !== 'eaten' || e.date < start || e.date > end) continue;
        for (const k of NUTRIENT_KEYS) {
          if (e.nutrients[k] != null) continue;
          const day = out[e.date] || (out[e.date] = {});
          day[k] = (day[k] || 0) + 1;
        }
      }
      return out;
    },
    _summary(start, end) {
      const span = 6;
      let s, e;
      if (start == null && end == null) { e = todayStr(); s = addDays(e, -span); }
      else if (end == null) { s = this._dateParam(start, 'start'); e = addDays(s, span); }
      else if (start == null) { e = this._dateParam(end, 'end'); s = addDays(e, -span); }
      else { s = this._dateParam(start, 'start'); e = this._dateParam(end, 'end'); }
      this._checkRange(s, e);
      const p = this._profile;
      const targets = p.targets, wf = p.warn_fraction;
      let interval = null;
      if (p.dialysis === 'hemodialysis') interval = this._interdialyticInterval(e, p.dialysis_days);
      const days = daysBetween(s, e) + 1;
      let fetchFrom = addDays(s, -days);
      if (interval && interval.since < fetchFrom) fetchFrom = interval.since;
      const dayTotals = this._eatenDayTotals(fetchFrom, e);
      const dayUnknown = this._eatenDayUnknown(fetchFrom, e);
      const unknownOn = (d, key) => Number((dayUnknown[d] || {})[key] || 0);
      const val = (d, key) => { const v = Number((dayTotals[d] || {})[key] || 0); return Number.isFinite(v) ? v : 0; };
      const avg = (vals) => (vals.length ? pyFsum(vals) / vals.length : null);
      const current = [], previous = [];
      for (let d = s; d <= e; d = addDays(d, 1)) if (dayTotals[d]) current.push(d);
      for (let d = addDays(s, -days); d <= addDays(s, -1); d = addDays(d, 1)) if (dayTotals[d]) previous.push(d);
      const nutrients = {};
      const goals = {};
      // Averages compare with the usual targets; a day is over, or has reached a goal, against its own (periods.summarize_period).
      const own = Object.fromEntries(current.map((d) => [d, this._targetsOn(d)]));
      const isOver = (d, key, v) => {
        const most = summaryTarget(own[d][key]);
        if (most == null) return false;
        const at = overAt(key, targetBounds(own[d][key])[0], most, p.about_tolerance_pct || 0);
        return at === 1 ? v > most : v / most > at;
      };
      for (const key of NUTRIENT_KEYS) {
        const target = summaryTarget(targets[key]);
        if (target == null) {
          const goal = targetBounds(targets[key])[0];
          if (goal != null && goal > 0) {
            const reached = current.map((d) => val(d, key));
            const mean = avg(reached);
            goals[key] = { target: roundValue(key, goal), average: mean == null ? null : roundValue(key, mean),
              fraction: mean == null ? null : pyRound(mean / goal, 2), days_reached: reached.filter((v, i) => v >= (targetBounds(own[current[i]][key])[0] || goal)).length,
              unknown_days: current.filter((d) => unknownOn(d, key) > 0).length };
          }
          continue;
        }
        // periods.summarize_period (v0.3.1): an "about" target is over only above the person's tolerance.
        const limitAt = overAt(key, targetBounds(targets[key])[0], target, p.about_tolerance_pct || 0);
        const values = current.map((d) => [d, val(d, key)]);
        const total = values.length ? pyFsum(values.map((x) => x[1])) : 0;
        const average = avg(values.map((x) => x[1]));
        const fraction = average == null ? null : pyRound(average / target, 2);
        let maxDay = null;
        for (const v of values) if (!maxDay || v[1] > maxDay[1]) maxDay = v;
        const previousAverage = avg(previous.map((d) => val(d, key)));
        const changePct = average != null && previousAverage ? pyRound(((average - previousAverage) / previousAverage) * 100, 1) : null;
        nutrients[key] = { role: NUT[key].role, target: roundValue(key, target), total: roundValue(key, total),
          average: average == null ? null : roundValue(key, average), fraction, level: statusLevel(fraction, wf, limitAt),
          days_over: values.filter((x) => isOver(x[0], key, x[1])).length,
          max_day: maxDay ? { date: maxDay[0], value: roundValue(key, maxDay[1]) } : null,
          previous_average: previousAverage == null ? null : roundValue(key, previousAverage), change_pct: changePct,
          assessment: ASSESSMENT[key] || 'weekly_average',
          unknown_entries: current.reduce((n, d) => n + unknownOn(d, key), 0),
          unknown_days: current.filter((d) => unknownOn(d, key) > 0).length };
      }
      const interdialytic = interval ? this._interdialyticBlock(interval, dayTotals, dayUnknown) : null;
      const notes = KH.rules.EDITION === 'general' ? [NOTE_GENERAL] : [NOTE_DAILY, NOTE_WEEKLY, NOTE_CARBS];
      if (KH.rules.EDITION !== 'general' && p.dialysis === 'hemodialysis') {
        if (interval) { notes.push(NOTE_INTERDIALYTIC); if (interval.capped) notes.push(NOTE_CAPPED); }
        else if (!(p.dialysis_days || []).length) notes.push(NOTE_NO_DIALYSIS_DAYS);
      }
      return { start: s, end: e, days, logged_days: current.length, nutrients, goals, interdialytic, notes };
    },
    // periods.interdialytic_block: what was eaten since the last session, against the daily limit times the days.
    _interdialyticBlock(interval, dayTotals, dayUnknown) {
      const p = this._profile;
      const nutrients = {};
      for (const key of INTERDIALYTIC_KEYS) {
        const target = summaryTarget(p.targets[key]);
        if (target == null) continue;
        const window = [];
        let missing = 0;
        for (let d = interval.since; d <= interval.end; d = addDays(d, 1)) {
          const v = Number((dayTotals[d] || {})[key] || 0);
          window.push(Number.isFinite(v) ? v : 0);
          missing += Number((dayUnknown[d] || {})[key] || 0);
        }
        const total = pyFsum(window);
        const limit = target * interval.days;
        const fraction = pyRound(total / limit, 2);
        nutrients[key] = { total: roundValue(key, total), limit: roundValue(key, limit), fraction, level: statusLevel(fraction, p.warn_fraction), unknown_entries: missing };
      }
      return { since: interval.since, days: interval.days, next: interval.next, nutrients };
    },
    _interdialyticInterval(end, dialysisDays) {
      const weekdays = new Set((dialysisDays || []).map(Number).filter((d) => d >= 0 && d <= 6));
      if (!weekdays.size) return null;
      let since = null;
      for (let back = 0; back < MAX_INTERDIALYTIC_DAYS; back++) { const c = addDays(end, -back); if (weekdays.has(weekdayMon(c))) { since = c; break; } }
      const capped = since == null;
      if (since == null) since = addDays(end, -(MAX_INTERDIALYTIC_DAYS - 1));
      let next = null;
      for (let ahead = 1; ahead < 8; ahead++) { const c = addDays(end, ahead); if (weekdays.has(weekdayMon(c))) { next = c; break; } }
      return { since, end, days: daysBetween(since, end) + 1, next, capped };
    },
    _csv(start, end) {
      const s = start ? this._dateParam(start, 'start') : null;
      const e = end ? this._dateParam(end, 'end') : null;
      if (s && e && e < s) fail(400, 'end must not be before start');
      const lines = [CSV_COLUMNS.join(',')];
      for (const row of this._fetchEntries({ start: s, end: e })) {
        const values = [row.id, row.date, row.meal, row.status, row.food_id, row.food_name, pyRepr(pyRound(row.servings, 3)),
          row.grams == null ? null : pyRepr(pyRound(row.grams, 1)), row.note,
          ...NUTRIENT_KEYS.map((k) => { const v = roundValue(k, row.nutrients[k]); return v == null ? null : isIntUnit(k) ? String(v) : pyRepr(v); }),
          row.created_at, row.updated_at, row.purpose || null];
        const food = this._food(row.food_id) || {};
        values.push(food.source || null, food.source_license || null);
        lines.push(values.map(csvCell).join(','));
      }
      return `${lines.join('\r\n')}\r\n`;
    },
    _logBody(body, { update = false } = {}) {
      const c = new Check(body);
      if (update) { c.date('date', { required: false }); c.choice('meal', MEAL_KEYS, { nullable: true }); }
      else { c.date('date'); c.choice('meal', MEAL_KEYS, { required: true }); c.num('food_id', { required: true, ge: 1, int: true, nullable: false, maxId: true }); }
      c.num('servings', { gt: 0, le: 1000 });
      c.num('grams', { gt: 0, le: 100000 });
      c.str('note', { max: 500 });
      if (update) c.choice('status', ['eaten', 'planned'], { nullable: true }); else c.choice('status', ['eaten', 'planned'], { def: 'eaten' });
      c.choice('purpose', ['hypo', 'none'], { nullable: true });
      if (update) c.num('food_id', { ge: 1, int: true, maxId: true }); // another food in its place (Ask's "change this entry")
      if (!update) { checkClientId(c); checkGroup(c); }
      return c.done();
    },
    // POST /api/log body after validation: the entry it creates (or the one its client_id already made).
    _createLogged(b, where = '') {
      const existing = this._entryByClientId(b.client_id);
      if (existing) return [existing, 'existing'];
      const food = this._food(b.food_id);
      if (!food || !this._foodVisible(food)) fail(404, `${where}food ${b.food_id} not found`);
      // log.resolve_servings: grams only for a food whose serving weight describes its values (no entries[i] prefix).
      if (b.grams != null && !KH.off.weightKnown(food)) fail(400, KH.off.WEIGHT_UNKNOWN_DETAIL);
      const [servings, grams] = b.grams != null ? [b.grams / food.serving_g, b.grams] : [b.servings != null ? b.servings : 1, null];
      return [this._insertEntry({ date: b.date, meal: b.meal, food, servings, grams, note: b.note ?? null, status: b.status,
        purpose: resolvePurpose(food, b.purpose), clientId: b.client_id, groupId: b.group_id, groupName: b.group_name }), 'created'];
    },
  });

  // ---- routes ----
  route('GET', '/api/log', function ({ qp }) {
    const date = qp('date');
    return this._day(date ? this._dateParam(date, 'date') : todayStr());
  });
  route('POST', '/api/log', function ({ body }) {
    const b = this._logBody(body);
    return this._entryView(this._createLogged(b)[0]);
  });
  // log.create_batch: each item validated as POST /api/log ("entries.<i>.<field>: …"), then all or nothing.
  route('POST', '/api/log/batch', function ({ body }) {
    const c = new Check(body);
    const items = [];
    if (!c.has('entries')) c.err('entries', 'Field required');
    else if (!Array.isArray(body.entries)) c.err('entries', 'Input should be a valid list');
    else {
      body.entries.forEach((it, i) => {
        if (!M.isDict(it)) { c.err(`entries.${i}`, 'Input should be a valid dictionary or object to extract fields from'); return; }
        try { items.push(this._logBody(it)); } catch (e) {
          if (!(e instanceof M.ApiError) || e.status !== 400) throw e;
          for (const part of String(e.detail).split('; ')) c.errors.push(`entries.${i}.${part}`); // "entries.0.date: Field required"
        }
      });
      const n = body.entries.length;
      if (c.errors.length === 0 && n < 1) c.err('entries', 'List should have at least 1 item after validation, not 0');
      if (c.errors.length === 0 && n > MAX_LOG_BATCH) c.err('entries', `List should have at most ${MAX_LOG_BATCH} items after validation, not ${n}`);
    }
    for (const k of Object.keys(c.body)) if (k !== 'entries') c.err(k, 'Extra inputs are not permitted');
    c.done();
    const seen = new Map();
    items.forEach((it, index) => {
      if (it.client_id == null) return;
      if (seen.has(it.client_id)) failFields([`entries[${index}].client_id repeats entries[${seen.get(it.client_id)}].client_id`]); // a model validator: no field prefix
      seen.set(it.client_id, index);
    });
    // One transaction: check every food first, so a failing item leaves nothing behind.
    items.forEach((it, index) => {
      const food = this._food(it.food_id);
      if (!this._entryByClientId(it.client_id) && !(food && this._foodVisible(food))) fail(404, `entries[${index}]: food ${it.food_id} not found`);
    });
    const results = items.map((it) => this._createLogged(it));
    return { entries: results.map(([row]) => this._entryView(row)),
      results: results.map(([row, state], index) => ({ index, id: row.id, result: state })) };
  });
  route('GET', '/api/log/range', function ({ qp }) { return this._range(qp('start'), qp('end')); });
  route('GET', '/api/log/summary', function ({ qp }) { return this._summary(qp('start'), qp('end')); });
  route('GET', '/api/log/export.csv', function ({ qp }) { return this._csv(qp('start'), qp('end')); });
  route('POST', '/api/log/quick', function ({ body }) {
    const c = new Check(body);
    c.date('date'); c.choice('meal', MEAL_KEYS, { required: true });
    c.str('name', { required: true, min: 1, max: 200, nullable: false });
    c.str('serving_desc', { def: '1 serving', min: 1, max: 200, nullable: false });
    c.num('serving_g', { def: 100, ge: 0.1, le: 100000, nullable: false });
    c.nutrients();
    c.num('servings', { def: 1, gt: 0, le: 1000, nullable: false });
    c.flags();
    c.str('note', { max: 500, def: null });
    c.choice('status', ['eaten', 'planned'], { def: 'eaten' });
    c.choice('purpose', ['hypo', 'none'], { nullable: true });
    checkClientId(c);
    M.checkGtin(c); // v0.3 barcodes: the food is found by this barcode next time
    c.str('ingredients_text', { max: KH.additives.MAX_INGREDIENTS_CHARS, def: null }); // v0.3: the additive scan reads it
    const b = c.done();
    const existing = this._entryByClientId(b.client_id);
    if (existing) return this._entryView(existing); // a repeat creates no second food
    const scanned = this._scanCustomFood(b.name, b.flags, null, b.ingredients_text);
    const food = this._food(this._insertFood({ source: 'custom', name: b.name, serving_desc: b.serving_desc, serving_g: b.serving_g, nutrients: b.nutrients,
      ...scanned, gtin: b.gtin || null }));
    return this._entryView(this._insertEntry({ date: b.date, meal: b.meal, food, servings: b.servings, grams: null, note: b.note, status: b.status,
      purpose: resolvePurpose(food, b.purpose), clientId: b.client_id }));
  });
  route('POST', '/api/log/mark-eaten', function ({ body }) {
    const c = new Check(body);
    c.date('date'); c.choice('meal', MEAL_KEYS, { nullable: true });
    const b = c.done();
    const now = this._stamp();
    let n = 0;
    for (const e of this._entries) {
      if (e.date === b.date && e.status === 'planned' && (!b.meal || e.meal === b.meal)) { e.status = 'eaten'; e.updated_at = now; n += 1; }
    }
    return { updated: n };
  });
  // log.clear_planned (design note 23 §5): the planned food of start…end (at most PLAN_DAYS_MAX days), or only the entries in ids; eaten
  // food and planned low treatments always stay; an id that is not one of the person's entries is 404 and nothing is deleted.
  route('POST', '/api/log/clear-planned', function ({ body }) {
    const c = new Check(body);
    c.date('start'); c.date('end');
    if (c.has('ids') && c.body.ids != null) {
      const raw = c.body.ids;
      if (!Array.isArray(raw)) c.err('ids', 'Input should be a valid list');
      else {
        const n = c.errors.length;
        raw.forEach((x, i) => {
          if (typeof x !== 'number' || !Number.isInteger(x)) c.err(`ids.${i}`, 'Input should be a valid integer');
          else if (x < 1) c.err(`ids.${i}`, 'Input should be greater than or equal to 1');
          else if (x >= 2 ** 63) c.err(`ids.${i}`, 'Input should be less than or equal to 9223372036854775807');
        });
        if (c.errors.length === n) {
          if (raw.length < 1) c.err('ids', 'List should have at least 1 item after validation, not 0');
          else if (raw.length > 2500) c.err('ids', `List should have at most 2500 items after validation, not ${raw.length}`);
          else c.out.ids = [...raw];
        }
      }
    } else c.out.ids = null;
    for (const k of Object.keys(c.body)) if (!['start', 'end', 'ids'].includes(k)) c.err(k, 'Extra inputs are not permitted');
    const b = c.done();
    const span = Math.round((Date.parse(`${b.end}T00:00:00Z`) - Date.parse(`${b.start}T00:00:00Z`)) / 86400000);
    if (span < 0) failFields(['end must not be before start']);
    if (span >= CLEAR_PLANNED_MAX_DAYS) failFields([`at most ${CLEAR_PLANNED_MAX_DAYS} days at a time`]);
    const limit = Number(this._effectiveSetting('guidance.plan_days_max', null).value);
    if (span >= limit) fail(400, `at most ${limit} days at a time`);
    let wanted = null;
    if (b.ids) {
      wanted = new Set(b.ids);
      const mine = new Set(this._entries.map((e) => e.id)); // the demo's log is the demo person's
      const missing = [...wanted].sort((x, y) => x - y).find((id) => !mine.has(id));
      if (missing != null) fail(404, `log entry ${missing} not found`);
    }
    let deleted = 0;
    for (let i = this._entries.length - 1; i >= 0; i--) {
      const e = this._entries[i];
      if (e.date >= b.start && e.date <= b.end && e.status === 'planned' && e.purpose !== 'hypo' && (!wanted || wanted.has(e.id))) {
        this._entries.splice(i, 1);
        deleted += 1;
      }
    }
    return { deleted };
  });
  route('POST', '/api/log/copy-day', function ({ body }) {
    const c = new Check(body);
    c.date('from_date'); c.date('to_date');
    c.choiceList('meals', MEAL_KEYS, { nonEmpty: 'meals must not be empty; omit it to copy every meal' });
    c.choice('include', ['all', 'eaten', 'planned'], { def: 'all' });
    c.choice('status', ['eaten', 'planned'], { def: 'planned' });
    const b = c.done();
    const meals = b.meals || null;
    if (b.from_date === b.to_date) failFields(['from_date and to_date must differ']);
    let rows = this._fetchEntries({ start: b.from_date, end: b.from_date, status: b.include === 'all' ? null : b.include });
    if (meals) rows = rows.filter((r) => meals.includes(r.meal));
    if (!rows.length) fail(400, `no ${b.include === 'all' ? 'entries' : `${b.include} entries`} on ${b.from_date} to copy`);
    const created = [];
    const groups = new Map(); // a copied group gets its own id (design note 49)
    for (const row of rows) {
      const food = this._food(row.food_id);
      if (!food) continue;
      if (row.group_id && !groups.has(row.group_id)) groups.set(row.group_id, M.newClientId());
      // An old by-weight entry of a food whose weight is no longer usable is copied by servings.
      const byWeight = row.grams != null && KH.off.weightKnown(food);
      const [servings, grams] = byWeight ? [row.grams / food.serving_g, row.grams] : [row.servings, null];
      created.push(this._insertEntry({ date: b.to_date, meal: row.meal, food, servings, grams, note: row.note, status: b.status, purpose: row.purpose,
        groupId: row.group_id ? groups.get(row.group_id) : null, groupName: row.group_name || null, groupMealId: row.group_meal_id || null }));
    }
    const entries = created.map((r) => this._entryView(r));
    return { created: entries.length, entries };
  });
  // log.left_some / log.undo_left (design note 52): what was not eaten comes off a logged food; DELETE puts it back.
  route('*', '/api/log/{id}/left', function ({ method, id, body, header }) {
    if (method !== 'POST' && method !== 'DELETE') return fail(405, 'Method Not Allowed');
    let data = null;
    if (method === 'POST') {
      const c = new Check(body);
      c.num('grams', { required: true, nullable: false, gt: 0, le: 100000 });
      c.num('food_id', { ge: 1, int: true, maxId: true });
      data = c.done();
    }
    const row = this._entry(id);
    if (!row) fail(404, `log entry ${id} not found`);
    const current = this._entryView(row);
    if (!versionMatches(header('If-Match'), current.version)) fail(412, 'This entry was changed on another device', { current });
    const food = this._food(row.food_id);
    if (method === 'DELETE') {
      if (row.weighed_g == null) return current;
      if (!food || !KH.off.weightKnown(food)) fail(400, LEFT_NEEDS_WEIGHT);
      const servings = row.weighed_g / food.serving_g;
      Object.assign(row, { servings, grams: row.weighed_g, nutrients: scaleNutrients(food.nutrients, servings),
        weighed_g: null, left_g: null, left_food_id: null, left_food_name: null, updated_at: this._stamp() });
      return this._entryView(row);
    }
    if (!food) fail(404, "the entry's food no longer exists");
    if (!KH.off.weightKnown(food)) fail(400, LEFT_NEEDS_WEIGHT);
    const weighed = row.weighed_g != null ? row.weighed_g : row.grams != null ? row.grams : row.servings * food.serving_g;
    let leftFood = null;
    if (data.food_id != null && Number(data.food_id) !== Number(row.food_id)) {
      leftFood = this._food(data.food_id);
      if (!leftFood || !this._foodVisible(leftFood)) fail(404, 'food not found');
      if (!KH.off.weightKnown(leftFood)) fail(400, LEFT_NEEDS_WEIGHT);
    }
    let nutrients;
    try {
      nutrients = afterLeftover(food.nutrients, food.serving_g, weighed, data.grams, leftFood ? leftFood.nutrients : null, leftFood ? leftFood.serving_g : null);
    } catch (e) { if (e instanceof RangeError) fail(422, LEFT_TOO_MUCH); throw e; }
    const eaten = weighed - data.grams;
    Object.assign(row, { servings: eaten / food.serving_g, grams: eaten, nutrients, weighed_g: weighed, left_g: data.grams,
      left_food_id: leftFood ? leftFood.id : null, left_food_name: leftFood ? leftFood.name : null, updated_at: this._stamp() });
    return this._entryView(row);
  });
  route('*', '/api/log/{id}', function ({ method, id, body, header }) {
    const data = method === 'PUT' ? this._logBody(body, { update: true }) : null;
    const row = this._entry(id);
    if (!row) fail(404, `log entry ${id} not found`);
    // log.require_current_version: after the 404 and the body checks, a version that is not the entry's now is a 412.
    if (method === 'PUT' || method === 'DELETE') {
      const current = this._entryView(row);
      if (!versionMatches(header('If-Match'), current.version)) fail(412, 'This entry was changed on another device', { current });
    }
    if (method === 'DELETE') { this._entries.splice(this._entries.indexOf(row), 1); this._pantryFollow(row.client_id); return null; }
    if (method === 'PUT') {
      let food = this._food(row.food_id);
      if (!food) fail(404, "the entry's food no longer exists");
      const newFood = data.food_id != null && Number(data.food_id) !== Number(row.food_id);
      if (newFood) { // log.update_entry: a food the person may use, or not found
        food = this._food(data.food_id);
        if (!food || !this._foodVisible(food)) fail(404, `food ${data.food_id} not found`);
      }
      const date = data.date || row.date;
      const meal = data.meal || row.meal;
      const status = data.status || row.status;
      const note = 'note' in data ? data.note : row.note;
      const purpose = data.purpose == null ? row.purpose || null : data.purpose === HYPO_PURPOSE ? HYPO_PURPOSE : null;
      let servings = row.servings, grams = row.grams;
      const weightKnown = KH.off.weightKnown(food);
      // Left some: a new amount means the person weighed again, so the leftover is cleared; otherwise it stays as it is.
      const amountChanged = newFood || data.grams != null || data.servings != null || 'grams' in data;
      const keepLeft = row.left_g != null && !amountChanged;
      if (newFood && data.grams == null && data.servings == null) {
        // Keep the amount eaten: the weight when the new food has one, else the servings.
        if (grams != null && weightKnown) servings = grams / food.serving_g;
        else grams = null;
      } else if (data.grams != null) {
        if (!weightKnown) fail(400, KH.off.WEIGHT_UNKNOWN_DETAIL);
        [servings, grams] = [data.grams / food.serving_g, data.grams];
      } else if (data.servings != null) [servings, grams] = [data.servings, null];
      else if ('grams' in data) grams = null;
      else if (keepLeft) { /* the leftover stays, and the values with it */ }
      else if (grams != null && weightKnown) servings = grams / food.serving_g; // weight-based entry follows the food's serving size
      else if (grams != null) grams = null; // the food's weight is no longer usable: keep the servings, drop the grams
      Object.assign(row, { date, meal, status, food_id: food.id, food_name: food.name, servings, grams, note, purpose,
        nutrients: keepLeft ? row.nutrients : scaleNutrients(food.nutrients, servings), updated_at: this._stamp() });
      if (amountChanged) {
        Object.assign(row, { weighed_g: null, left_g: null, left_food_id: null, left_food_name: null });
        this._pantryFollow(row.client_id, food.id, grams != null ? grams : weightKnown ? servings * food.serving_g : null); // log.update_entry
      }
      return this._entryView(row);
    }
    return fail(404, 'Not Found');
  });

  // The day figures (totals, status, alerts, projections) for any entry rows and targets: js/offline.js draws a
  // day with the entries still waiting to sync with the same twin of app/log.py the demo uses.
  function dayFigures(profile, rows, carbToleranceG = 0) { return MockApi.prototype._dayFigures.call({ _profile: profile }, rows, carbToleranceG); }

  Object.assign(M, { checkClientId, NOTE_INTERDIALYTIC, NOTE_NO_DIALYSIS_DAYS, NOTE_CAPPED, afterLeftover, LEFT_NEEDS_WEIGHT, LEFT_TOO_MUCH, csvCell, CSV_COLUMNS, resolvePurpose, dayFigures, patternAlerts, patternInputs, dayPatternAlerts, entryVersion, versionMatches, VERSION_FIELDS });
})();
