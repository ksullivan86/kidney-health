/* Kidney Diet Log — demo API: activity and recovery from Whoop and higher targets on active days (app/activity.py, design note 28).

   The demo shows sample Whoop days for the last 45 days and a few workouts, kept in memory only (never saved by "Keep my data
   in this browser"), as if a Whoop strap had been connected. Today's figure is the day so far. The extra setting starts off,
   as on a real server; turned on, Today and "What fits now" use the same numbers as the server (js/engine/activity.js, pinned
   by tests/data/activity_vectors.json). A Care team view never sees it: the sample people share their food log only.

   Device mode (the iPhone app): no samples. The phone's own Whoop connection (js/mock/devices.js) adds its days here. Paired both
   ways with a server whose answer has Whoop days or the extra turned on, `GET /api/activity` is the server's (through its gateway),
   kept in `_activityServer` for when it cannot be reached, and Today's extra and `PUT /api/activity/extra` use the server's. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  const { route, MockApi, fail } = M;
  const A = KH.activityRules;
  const DEVICE = !!(KH.flags && KH.flags.DEVICE === true);
  const isDict = (v) => v != null && typeof v === 'object' && !Array.isArray(v);
  const UNREACHABLE = 'Your server cannot be reached right now. Try again when this device is online.';
  const DAY_COLUMNS = ['date', 'kcal', 'strain', 'recovery_pct', 'resting_hr', 'hrv_ms', 'sleep_minutes', 'sleep_performance_pct', 'finished', 'source'];
  const WORKOUT_COLUMNS = ['date', 'start_time', 'end_time', 'minutes', 'sport', 'kcal', 'strain', 'source'];
  // Only in the person's own export and Health history (app/activity.py DAY_DETAIL, WORKOUT_DETAIL; design note 66)
  const DAY_DETAIL = ['avg_hr', 'spo2_pct', 'skin_temp_c', 'respiratory_rate', 'light_minutes', 'deep_minutes', 'rem_minutes', 'awake_minutes',
    'sleep_need_minutes', 'sleep_efficiency_pct', 'sleep_consistency_pct'];
  const WORKOUT_DETAIL = ['avg_hr', 'max_hr', 'distance_m', 'zones'];
  const BODY_COLUMNS = ['date', 'time', 'fat_pct', 'muscle_kg', 'water_kg', 'bone_kg', 'source'];
  const SAMPLE_DAYS = 900; // about two and a half years, for Health history
  const SPORTS = [['walking', 45, 190, 6.8], ['cycling', 50, 420, 11.2], ['running', 35, 380, 12.4], ['yoga', 40, 120, 4.1]];

  function addDays(day, n) { return KH.util.addDays(day, n); }
  function today() { return KH.util.todayStr(); }

  // The same sample every time: a quiet week pattern with a workout every few days, today the day so far.
  function sampleDays() {
    const t = today();
    const days = [];
    const workouts = [];
    for (let n = SAMPLE_DAYS - 1; n >= 0; n -= 1) {
      const date = addDays(t, -n);
      const years = n / 365; // a slow change over the years
      const sport = n % 3 === 1 || (n < 400 && n % 7 === 2) ? SPORTS[(n / 3 | 0) % SPORTS.length] : null;
      const sleep = 380 + ((n * 11) % 90) - Math.round(years * 9);
      const quiet = 2150 + ((n * 37) % 160);
      const kcal = n === 0 ? 2780 : quiet + (sport ? sport[2] : 0);
      days.push({ date, kcal, strain: Math.round((sport ? sport[3] + (n % 4) / 10 : 5.2 + (n % 5) / 10) * 10) / 10, recovery_pct: 48 + ((n * 13) % 45) - Math.round(years * 5),
        resting_hr: 58 + (n % 6) + Math.round(years * 2), hrv_ms: 38 + ((n * 7) % 22) + 0.5 - Math.round(years * 3), sleep_minutes: sleep,
        sleep_performance_pct: 72 + ((n * 5) % 25), finished: n !== 0, source: 'whoop', avg_hr: 70 + (n % 7), spo2_pct: 95 + (n % 9) / 5, skin_temp_c: 33.4 + (n % 5) / 10,
        respiratory_rate: 15.2 + (n % 8) / 10, light_minutes: Math.round(sleep * 0.53), deep_minutes: Math.round(sleep * 0.21), rem_minutes: sleep - Math.round(sleep * 0.53) - Math.round(sleep * 0.21),
        awake_minutes: 25 + (n % 20), sleep_need_minutes: 465 + (n % 25), sleep_efficiency_pct: 88 + (n % 8), sleep_consistency_pct: 70 + (n % 15) });
      if (sport) {
        const start = n % 2 ? '07:10' : '18:05';
        const [h, m] = start.split(':').map(Number);
        const endMin = h * 60 + m + sport[1];
        const end = `${String((endMin / 60) | 0).padStart(2, '0')}:${String(endMin % 60).padStart(2, '0')}`;
        workouts.push({ date, start_time: start, end_time: end, minutes: sport[1], sport: sport[0], kcal: sport[2], strain: sport[3], source: 'whoop', avg_hr: 118 + (n % 25), max_hr: 150 + (n % 25), distance_m: null,
          zones: [0.05, 0.2, 0.35, 0.25, 0.12, 0.03].map((q) => Math.round(q * sport[1])).join(',') });
      }
    }
    workouts.push({ date: t, start_time: '07:30', end_time: '08:20', minutes: 50, sport: 'cycling', kcal: 430, strain: 11.6, source: 'whoop' });
    return { days, workouts };
  }

  Object.assign(MockApi.prototype, {
    _activity() {
      if (!this._activityState) {
        const days = this._sample === true ? sampleDays() : { days: [], workouts: [] }; // an empty start has no sample Whoop days
        this._activityState = { ...days, body: [], more: [], extra: { enabled: false, share_pct: A.SHARE_DEFAULT, ceiling_kcal: null } };
      }
      return this._activityState;
    },
    _activityView(start, end, detail = false) {
      const st = this._activity();
      const pick = (row, cols) => Object.fromEntries(cols.map((k) => [k, row[k] === undefined ? null : row[k]]));
      return { start, end,
        days: st.days.filter((d) => d.date >= start && d.date <= end).map((d) => pick(d, detail ? [...DAY_COLUMNS, ...DAY_DETAIL] : DAY_COLUMNS)),
        workouts: st.workouts.filter((w) => w.date >= start && w.date <= end)
          .sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0) || (a.start_time < b.start_time ? -1 : a.start_time > b.start_time ? 1 : 0))
          .map((w) => pick(w, detail ? [...WORKOUT_COLUMNS, ...WORKOUT_DETAIL] : WORKOUT_COLUMNS)),
        more: (st.more || []).filter((m) => m.date >= start && m.date <= end).sort((a, b) => (a.date < b.date ? -1 : 1)).map((m) => ({ ...m })) };
    },
    // activity.day_targets: the day's targets, Whoop's part, and what Today shows (null: the setting is off).
    // Never inside a Care team view (the sample people do not share the activity area).
    // Device mode: the server's days and setting when it has any (see the top), else this phone's own.
    _activitySource() {
      const srv = this._activityServer;
      if (DEVICE && isDict(srv) && Array.isArray(srv.days) && (srv.days.length || (srv.more || []).length || (isDict(srv.extra) && srv.extra.enabled))) return srv;
      return this._activity();
    },
    _dayTargets(date, profile) {
      const base = { ...(profile.targets || {}) };
      if (this._inCareWorld) return [base, null, null];
      const st = this._activitySource();
      const whoop = this._whoopExtra(st, date, base);
      const more = (st.more || []).find((m) => m.date === date);
      const [out, info] = A.activeDay(st.extra, base, whoop, more ? more.level : 0, A.hasKidneyDisease(profile));
      return [out, whoop, info];
    },
    _whoopExtra(st, date, targets) {
      if (!st.extra.enabled || A.baseKcal(targets.calories_kcal) == null) return null;
      const day = st.days.find((d) => d.date === date && d.kcal != null);
      if (!day) return null;
      const from = addDays(date, -A.QUIET_WINDOW_DAYS);
      const history = st.days.filter((d) => d.date >= from && d.date < date && d.finished && d.kcal != null).map((d) => d.kcal);
      return A.calorieExtra(st.extra, targets.calories_kcal, day.kcal, history);
    },
    _activityExport() {
      const st = this._activity();
      const all = this._activityView('0000-01-01', '9999-12-31', true);
      return { activity_days: all.days, activity_workouts: all.workouts, activity_extra: { ...st.extra }, more_active_days: all.more,
        body_composition: [...(st.body || [])].sort((a, b) => (`${a.date}${a.time}` < `${b.date}${b.time}` ? -1 : 1)).map((r) => Object.fromEntries(BODY_COLUMNS.map((k) => [k, r[k] === undefined ? null : r[k]]))) };
    },
    _activityRange(start, end) {
      const t = today();
      const e = end ? this._dateParam(end, 'end') : t;
      const s = start ? this._dateParam(start, 'start') : addDays(e, -29);
      this._checkRange(s, e);
      return [s, e];
    },
  });

  // Device mode: the server's answer for start..end, kept for later (the cached rows of that range are replaced). null when there is
  // no server both ways; the cached copy when it cannot be reached.
  async function serverActivity(api, start, end) {
    const S = M.serverApi;
    if (!S || !(await S.offers('devices'))) return null;
    const res = await S.call('GET', `/api/activity?start=${start}&end=${end}`);
    const srv = isDict(api._activityServer) ? api._activityServer : null;
    if (res.offline || res.error || res.status !== 200 || !isDict(res.json) || !Array.isArray(res.json.days)) {
      // Only a copy with something in it stands in, as below: an empty one must not hide this phone's own Whoop days.
      if (!srv || !(srv.days.length || (srv.more || []).length || (srv.extra && srv.extra.enabled))) return null;
      const inRange = (r) => r.date >= start && r.date <= end;
      return { start, end, days: srv.days.filter(inRange), workouts: srv.workouts.filter(inRange), more: (srv.more || []).filter(inRange), extra: { ...srv.extra } };
    }
    const json = res.json;
    const keep = (rows) => (rows || []).filter((r) => isDict(r) && !(r.date >= start && r.date <= end));
    const next = { extra: isDict(json.extra) ? { ...json.extra } : { enabled: false, share_pct: A.SHARE_DEFAULT, ceiling_kcal: null },
      days: [...keep(srv && srv.days), ...json.days.filter(isDict)].sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0)),
      workouts: [...keep(srv && srv.workouts), ...(Array.isArray(json.workouts) ? json.workouts.filter(isDict) : [])],
      more: [...keep(srv && srv.more), ...(Array.isArray(json.more) ? json.more.filter(isDict) : [])] };
    api._activityServer = next;
    return next.days.length || next.more.length || next.extra.enabled ? json : null;
  }

  // With each read of the profile (js/mock/server_account.js): the days near today, so every screen has the day's own targets and not only
  // Today after its own question, which comes at most every 15 minutes.
  if (DEVICE) {
    (M.dayTargetPulls = M.dayTargetPulls || []).push(async (api) => {
      const was = JSON.stringify(api._activityServer || null);
      try { await serverActivity(api, addDays(today(), -1), addDays(today(), 7)); } catch (e) { return; } // the last copy stays
      if (JSON.stringify(api._activityServer || null) === was) return;
      if (M.onWrite) M.onWrite(api, 'PUT', '/api/device/server-account');
      if (M.serverChanges) M.serverChanges._touched();
    });
  }

  route('GET', '/api/activity', function ({ qp }) {
    this._currentUser();
    const [s, e] = this._activityRange(qp('start'), qp('end'));
    const here = () => ({ ...this._activityView(s, e), extra: { ...this._activity().extra } });
    if (!DEVICE) return here();
    return serverActivity(this, s, e).then((out) => out || here());
  });
  route('PUT', '/api/activity/extra', function ({ body }) {
    const user = this._currentUser();
    if (!DEVICE) return setExtraHere(this, user, body);
    return onServer(this, '/api/activity/extra', body).then((saved) => {
      const here = setExtraHere(this, user, saved || body);
      if (saved) this._activityServer.extra = { ...saved };
      return saved || here;
    });
  });
  route('PUT', '/api/activity/more', function ({ body }) {
    this._currentUser();
    if (!DEVICE) return setMoreHere(this, body);
    return onServer(this, '/api/activity/more', body).then((saved) => {
      const here = setMoreHere(this, saved || body);
      if (saved) this._activityServer.more = withDay(this._activityServer.more, saved);
      return saved || here;
    });
  });
  // Device mode: a change goes to the paired server first, so the web app and this phone agree. null: there is no server to tell
  // (or one from before the route), and the phone keeps it itself.
  async function onServer(api, path, body) {
    const S = M.serverApi;
    const kept = isDict(api._activityServer) && api._activitySource() === api._activityServer;
    if (!S || (!kept && !(await S.offers('devices')))) return null;
    const res = await S.call('PUT', path, { body });
    if (res.offline || res.error) fail(503, UNREACHABLE);
    if (res.status === 404 && !kept) return null;
    if (res.status !== 200) S.failWith(res);
    if (!isDict(api._activityServer)) api._activityServer = { days: [], workouts: [], more: [], extra: { ...api._activity().extra } };
    return res.json;
  }
  const withDay = (rows, { date, level }) => [...(rows || []).filter((m) => m.date !== date), ...(level ? [{ date, level }] : [])];
  function setMoreHere(api, body) {
    const b = body || {};
    const date = api._dateParam(b.date, 'date');
    if (![0, 1, 2].includes(b.level)) fail(422, 'level: Input should be 0, 1 or 2');
    const st = api._activity();
    st.more = withDay(st.more, { date, level: b.level });
    return { date, level: b.level };
  }
  function setExtraHere(api, user, body) {
    const b = body || {};
    const errors = [];
    const enabled = b.enabled === undefined ? false : b.enabled;
    if (typeof enabled !== 'boolean') errors.push('enabled: Input should be a valid boolean');
    const share = b.share_pct === undefined ? A.SHARE_DEFAULT : b.share_pct;
    if (!Number.isInteger(share) || share < A.SHARE_MIN || share > A.SHARE_MAX) errors.push(`share_pct: Input should be between ${A.SHARE_MIN} and ${A.SHARE_MAX}`);
    const ceiling = b.ceiling_kcal === undefined ? null : b.ceiling_kcal;
    if (ceiling !== null && (!Number.isInteger(ceiling) || ceiling < A.CEILING_MIN || ceiling > A.CEILING_MAX)) {
      errors.push(`ceiling_kcal: Input should be between ${A.CEILING_MIN} and ${A.CEILING_MAX}`);
    }
    if (errors.length) fail(400, errors.join('; '));
    const st = api._activity();
    const before = { ...st.extra };
    st.extra = { enabled, share_pct: share, ceiling_kcal: ceiling };
    const changed = JSON.stringify(before) !== JSON.stringify(st.extra);
    if (changed && (enabled || before.enabled) && api._audit) {
      api._audit(user.id, enabled ? 'activity.extra_on' : 'activity.extra_off', 'user', user.id, { share_pct: share, ceiling_kcal: ceiling });
    }
    return { ...st.extra };
  }
  route('GET', /^\/api\/shared\/(\d+)\/activity$/, function ({ ids }) {
    this._careShare(ids[0], 'activity'); // the sample people share their food log only
    return fail(404, 'Not shared with you.');
  });

  Object.assign(M, { ACTIVITY_DAY_COLUMNS: DAY_COLUMNS, ACTIVITY_WORKOUT_COLUMNS: WORKOUT_COLUMNS, ACTIVITY_DAY_DETAIL: DAY_DETAIL, ACTIVITY_WORKOUT_DETAIL: WORKOUT_DETAIL });
})();
