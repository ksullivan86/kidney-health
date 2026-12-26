/* Kidney Diet Log — demo API: the peptide log (twin of app/peptides.py with the Peptide models of app/models.py; design note 65).

   Logs live in `_peptides` (made on first use), each keeping its owner's id: a log that is not the person's is a 404, as on the server.

   Device mode (the iPhone app): while the phone is paired both ways with a server that has the log, the server's log is the phone's log,
   as with the pantry. What the phone kept before that is sent once, then removed here. It never goes to iCloud.

   Parity: tests/data/peptide_vectors.json (node tests/js/run_vectors.mjs). */
(() => {
  'use strict';
  const KH = window.KH;
  const P = KH.peptideRules;
  const M = KH.mock;
  const { route, MockApi, Check, fail, failFields, pydanticInt } = M;
  const F = M.bodyFields;
  const L = P.LIMITS;
  const { addDays, daysBetween } = KH.util;
  const DEVICE = !!(KH.flags && KH.flags.DEVICE === true);
  const MAX_DAYS = 3660;
  const ID_ERROR = 'log_id: Input should be a valid integer, unable to parse string as an integer';

  function nameField(c) {
    F.keyField(c, 'name', 1, L.max_name);
    if (c.out.name === undefined) return;
    c.out.name = c.out.name.replace(/[ \t]+/g, ' ');
    if (P.INSULIN_NAME.test(c.out.name)) { delete c.out.name; c.err('name', P.NOT_FOR_INSULIN); }
  }

  Object.assign(MockApi.prototype, {
    _peptideState() { return this._peptides || (this._peptides = { rows: [], nextId: 1, every: {} }); },
    _peptidesOf(userId) { return this._peptideState().rows.filter((r) => r.user_id === userId).sort(P.compareRows); },
    _peptideEvery(userId) { const st = this._peptideState(); return st.every[userId] || (st.every[userId] = {}); },
    _peptideRemind(userId) { const st = this._peptideState(); if (!st.remind) st.remind = {}; return st.remind[userId] || (st.remind[userId] = {}); }, // { name: HH:MM }
    _peptideSummaries(userId) { return P.summaries(this._peptidesOf(userId), this._peptideEvery(userId), addDays, this._peptideRemind(userId)); },
    _peptideBody(body) {
      const c = new Check(body);
      F.dayFields(c);
      nameField(c);
      c.num('amount', { required: true, nullable: false, gt: 0, le: L.max_amount });
      c.choice('unit', P.UNITS, { required: true });
      c.choice('site', P.SITES.map(([k]) => k), { def: '' });
      F.textField(c, 'note', L.max_note, F.TEXT_BAD, 'must be plain text');
      M.checkClientId(c, 'client_id');
      F.extras(c, ['date', 'time', 'name', 'amount', 'unit', 'site', 'note', 'client_id']);
      return c.done();
    },
    _peptideRow(userId, id) {
      const row = Number.isSafeInteger(id) && id >= 1 ? this._peptideState().rows.find((r) => r.id === id && r.user_id === userId) : null;
      if (!row) fail(404, 'Log not found');
      return row;
    },
    _peptideName(userId, name) {
      const rows = this._peptideState().rows.filter((r) => r.user_id === userId);
      const had = rows.find((r) => P.keyOf(r.name) === P.keyOf(name));
      if (had) return had.name;
      if (new Set(rows.map((r) => P.keyOf(r.name))).size >= L.max_names) fail(400, `too many different names (max ${L.max_names})`);
      return name;
    },
    _peptideDay(userId, day, exceptId = 0) {
      if (this._peptideState().rows.filter((r) => r.user_id === userId && r.date === day && r.id !== exceptId).length >= L.max_per_day) {
        fail(400, `too many logs for one day (max ${L.max_per_day})`);
      }
    },
    _insertPeptide(userId, d, name, { createdAt = null, clientId = null } = {}) {
      const st = this._peptideState(), at = createdAt || this._stamp();
      const row = { id: st.nextId++, user_id: userId, date: d.date, time: d.time == null ? null : d.time, name, amount: P.round4(d.amount), unit: d.unit, site: d.site,
        note: d.note || '', client_id: clientId, created_at: at, updated_at: at };
      st.rows.push(row);
      return row;
    },
    _dropPeptideSchedules(userId) {
      const every = this._peptideEvery(userId), used = new Set(this._peptidesOf(userId).map((r) => P.keyOf(r.name)));
      for (const k of Object.keys(every)) if (!used.has(k)) { delete every[k]; delete this._peptideRemind(userId)[k]; }
    },
    _peptideExport(userId) {
      return { peptide_logs: this._peptidesOf(userId).map((r) => ({ id: r.id, date: r.date, time: r.time, name: r.name, amount: r.amount, unit: r.unit, site: r.site,
        note: r.note, created_at: r.created_at, client_id: r.client_id || null })),
      peptide_schedules: this._peptideSummaries(userId).filter((p) => p.every_days).map((p) => ({ name: p.name, every_days: p.every_days, remind_at: p.remind_at }))
        .sort((a, b) => (P.keyOf(a.name) < P.keyOf(b.name) ? -1 : 1)) };
    },
  });

  // ---- the routes' own answers ----------------------------------------------------------------------------------------------
  function list(api, { qp }) {
    const user = api._currentUser();
    const start = api._dateParam(qp('start'), 'start'), end = api._dateParam(qp('end'), 'end');
    if (end < start) fail(400, 'end must not be before start');
    if (daysBetween(start, end) >= MAX_DAYS) fail(400, `range too large (max ${MAX_DAYS} days)`);
    const peptides = api._peptideSummaries(user.id);
    return { logs: api._peptidesOf(user.id).filter((r) => r.date >= start && r.date <= end).map(P.rowToLog), peptides, show: peptides.length > 0 };
  }
  function add(api, { body }) {
    const user = api._currentUser();
    const d = api._peptideBody(body);
    const had = d.client_id && api._peptideState().rows.find((r) => r.user_id === user.id && r.client_id === d.client_id);
    if (had) return P.rowToLog(had);
    api._peptideDay(user.id, d.date);
    return P.rowToLog(api._insertPeptide(user.id, d, api._peptideName(user.id, d.name), { clientId: d.client_id || null }));
  }
  function schedule(api, { body }) {
    const user = api._currentUser();
    const c = new Check(body);
    c.str('name', { required: true, min: 1, max: L.max_name, nullable: false });
    if (c.has('every_days') && c.body.every_days == null) c.out.every_days = null;
    else c.num('every_days', { required: true, ge: 1, le: L.max_every_days, int: true });
    if (c.has('remind_at') && c.body.remind_at != null && !(typeof c.body.remind_at === 'string' && TIME_RE.test(c.body.remind_at))) {
      c.err('remind_at', typeof c.body.remind_at === 'string' ? "String should match pattern '^([01]\\d|2[0-3]):[0-5]\\d$'" : 'Input should be a valid string');
    }
    c.str('time_zone', { max: 64, nullable: false, def: '' });
    F.extras(c, ['name', 'every_days', 'remind_at', 'time_zone']);
    const d = c.done(), key = P.keyOf(d.name);
    if (!api._peptidesOf(user.id).some((r) => P.keyOf(r.name) === key)) fail(404, 'Nothing is logged under that name');
    const every = api._peptideEvery(user.id);
    const remind = api._peptideRemind(user.id);
    if (d.every_days == null) { delete every[key]; delete remind[key]; } else {
      if (c.has('remind_at') && d.time_zone && !knownZone(d.time_zone)) fail(400, 'That time zone is not known. Reload the page and try again.', { field: 'time_zone' });
      every[key] = Number(d.every_days);
      if (c.has('remind_at')) { if (c.body.remind_at) remind[key] = c.body.remind_at; else delete remind[key]; }
    }
    return { peptides: api._peptideSummaries(user.id) };
  }
  function change(api, { id, body }) {
    const user = api._currentUser();
    const n = pydanticInt(id);
    const errors = n === undefined ? [ID_ERROR] : [];
    let d = null;
    try { d = api._peptideBody(body); } catch (e) { if (!e || e.status !== 400) throw e; errors.push(e.detail); }
    if (errors.length) failFields(errors);
    const row = api._peptideRow(user.id, n);
    api._peptideDay(user.id, d.date, row.id);
    const name = api._peptideName(user.id, d.name);
    Object.assign(row, { date: d.date, time: d.time == null ? null : d.time, name, amount: P.round4(d.amount), unit: d.unit, site: d.site, note: d.note || '', updated_at: api._stamp() });
    api._dropPeptideSchedules(user.id);
    return P.rowToLog(row);
  }
  function remove(api, { id }) {
    const user = api._currentUser();
    const n = pydanticInt(id);
    if (n === undefined) failFields([ID_ERROR]);
    const st = api._peptideState();
    st.rows.splice(st.rows.indexOf(api._peptideRow(user.id, n)), 1);
    api._dropPeptideSchedules(user.id);
    return null;
  }

  // ---- device mode: the server's log while paired both ways -------------------------------------------------------------------
  const TIME_RE = /^([01]\d|2[0-3]):[0-5]\d$/;
  function knownZone(name) { try { new Intl.DateTimeFormat('en-US', { timeZone: name }); return true; } catch (e) { return false; } }

  // The iPhone's own notifications (js/mock/phone_reminders.js) follow each answer. `_peptideDue` keeps the server's days for them: only
  // dates and times, no name and no amount.
  function remember(api, peptides) {
    api._peptideDue = peptides ? peptides.filter((p) => p.next && p.remind_at).map((p) => ({ next: p.next, remind_at: p.remind_at })) : null;
    if (M.phoneReminders) M.phoneReminders.soon();
  }
  let sending = null;
  async function sendOwn(api) {
    const me = api._currentUser().id, st = api._peptideState();
    const every = { ...api._peptideEvery(me) }, remind = { ...api._peptideRemind(me) };
    for (const r of api._peptidesOf(me)) {
      if (!r.client_id) r.client_id = M.newClientId(); // a repeat after a lost answer makes no second log
      await M.phoneServer.via('POST', '/api/peptides', { date: r.date, time: r.time, name: r.name, amount: r.amount, unit: r.unit, site: r.site, note: r.note, client_id: r.client_id });
      st.rows.splice(st.rows.indexOf(r), 1);
      const days = every[P.keyOf(r.name)];
      if (days && !api._peptidesOf(me).some((q) => P.keyOf(q.name) === P.keyOf(r.name))) {
        await M.phoneServer.via('PUT', '/api/peptides/schedule', { name: r.name, every_days: days,
          ...(remind[P.keyOf(r.name)] ? { remind_at: remind[P.keyOf(r.name)], time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone || '' } : {}) });
        api._dropPeptideSchedules(me);
      }
      if (M.onWrite) M.onWrite(api, 'POST', '/api/peptides');
    }
  }
  const here = { GET: list, POST: add, SCHEDULE: schedule, PUT: change, DELETE: remove };
  const answer = (what) => function (req) {
    if (!DEVICE || !M.phoneServer) return here[what](this, req);
    return M.phoneServer.has('peptides').then(async (yes) => {
      if (!yes) {
        // Offline: a new log is kept here and sent later. The rest needs the server's log, so it says so instead of showing half of it.
        if (what !== 'POST' && (await M.serverApi.unreachable())) fail(503, 'Your server cannot be reached right now. Try again when this iPhone is online.');
        const own = here[what](this, req);
        remember(this, null);
        return own;
      }
      if (this._peptidesOf(this._currentUser().id).length) await (sending || (sending = sendOwn(this).finally(() => { sending = null; })));
      const path = what === 'GET' ? `/api/peptides?${KH.util.qs({ start: req.qp('start'), end: req.qp('end') })}`
        : what === 'POST' ? '/api/peptides' : what === 'SCHEDULE' ? '/api/peptides/schedule' : `/api/peptides/${encodeURIComponent(req.id)}`;
      const res = await M.phoneServer.via(req.method, path, req.body == null ? undefined : req.body);
      if (res.json && Array.isArray(res.json.peptides)) remember(this, res.json.peptides);
      else if (what !== 'GET' && (this._peptideDue || []).length) { // a log moves the next day: ask for it once
        const today = KH.util.todayStr();
        M.phoneServer.via('GET', `/api/peptides?${KH.util.qs({ start: today, end: today })}`).then((r) => remember(this, r.json.peptides), () => { /* the next look at the log does it */ });
      }
      return res.status === 204 ? null : res.json;
    });
  };
  route('GET', '/api/peptides', answer('GET'));
  route('POST', '/api/peptides', answer('POST'));
  route('PUT', '/api/peptides/schedule', answer('SCHEDULE'));
  route('PUT', /^\/api\/peptides\/([^/]+)$/, answer('PUT'));
  route('DELETE', /^\/api\/peptides\/([^/]+)$/, answer('DELETE'));
})();
