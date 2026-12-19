/* Kidney Diet Log — demo API: the blood sugar log (twin of app/glucose.py with the GlucoseCreate model of app/models.py).

   Readings live in memory, each row keeping its owner's id: every route reads and writes only the signed-in person's rows, and a
   reading that is not theirs is a 404, as on the server. Bands and words come from js/engine/glucose.js (KH.glucoseRules).

   Parity: tests/data/glucose_vectors.json replays one request script against the server and against this file
   (node tests/js/run_vectors.mjs), answers and error texts included. */
(() => {
  'use strict';
  const KH = window.KH;
  const G = KH.glucoseRules;
  const B = KH.bodyRules;
  const M = KH.mock;
  const { route, MockApi, Check, fail, failFields, pydanticInt } = M;
  const F = M.bodyFields;
  const L = G.LIMITS;
  const idError = (name) => `${name}: Input should be a valid integer, unable to parse string as an integer`;

  Object.assign(MockApi.prototype, {
    _glucoseState() {
      if (!this._glucose) { this._glucose = []; this._nextGlucoseId = 1; }
      return this._glucose;
    },
    _glucoseOf(userId) { return this._glucoseState().filter((r) => r.user_id === userId); },
    _insertGlucose(userId, data, { source = 'manual', sourceKey = null, createdAt = null, clientId = null } = {}) {
      this._glucoseState();
      const at = createdAt || this._stamp();
      const row = { id: this._nextGlucoseId++, user_id: userId, date: data.date, time: data.time == null ? null : data.time, mg_dl: G.round1(data.mg_dl),
        context: data.context, note: data.note || '', source, source_key: sourceKey, created_at: at, updated_at: at, client_id: clientId || M.newClientId() };
      this._glucose.push(row);
      return row;
    },
    // GlucoseCreate: _BodyRow's date and time, then mg_dl, context and note, then unknown fields.
    _glucoseBody(body) {
      const c = new Check(body);
      F.dayFields(c);
      c.num('mg_dl', { required: true, nullable: false, ge: L.min_mg_dl, le: L.max_mg_dl });
      c.choice('context', G.CONTEXT_KEYS, { required: true });
      F.textField(c, 'note', L.max_note, F.TEXT_BAD, 'must be plain text');
      F.extras(c, ['date', 'time', 'mg_dl', 'context', 'note']);
      return c.done();
    },
    _glucoseRow(userId, id) {
      const row = Number.isSafeInteger(id) && id >= 1 ? this._glucoseOf(userId).find((r) => r.id === id) : null;
      if (!row) fail(404, 'Reading not found');
      return row;
    },
    _checkGlucoseDay(userId, day, exceptId = null) {
      const n = this._glucoseOf(userId).filter((r) => r.date === day && r.id !== exceptId).length;
      if (n >= L.max_per_day) fail(400, `too many readings for one day (max ${L.max_per_day})`);
    },
    // app/glucose.py shows(): a diabetes type the person chose, or any reading saved.
    _glucoseShows(userId) {
      const p = this._profile ? this._profileView() : null; // the demo keeps one profile
      if (p && p.diabetes_chosen && p.diabetes && p.diabetes !== 'none') return true;
      return this._glucoseOf(userId).length > 0;
    },
    _updateGlucose(user, id, data) {
      const row = this._glucoseRow(user.id, id);
      this._checkGlucoseDay(user.id, data.date, row.id);
      Object.assign(row, { date: data.date, time: data.time == null ? null : data.time, mg_dl: G.round1(data.mg_dl), context: data.context,
        note: data.note || '', updated_at: this._stamp() });
      return G.rowToReading(row);
    },
  });

  route('GET', '/api/glucose', function ({ qp }) {
    const user = this._currentUser();
    const start = this._dateParam(qp('start'), 'start');
    const end = this._dateParam(qp('end'), 'end');
    this._checkRange(start, end);
    const rows = this._glucoseOf(user.id).filter((r) => r.date >= start && r.date <= end && G.CONTEXT_KEYS.includes(r.context))
      .slice().sort(B.compareRows).map(G.rowToReading);
    return { readings: rows, show: this._glucoseShows(user.id) };
  });
  route('POST', '/api/glucose', function ({ body }) {
    const user = this._currentUser();
    const data = this._glucoseBody(body);
    this._checkGlucoseDay(user.id, data.date);
    return G.rowToReading(this._insertGlucose(user.id, data));
  });
  route('PUT', /^\/api\/glucose\/([^/]+)$/, function ({ id, body }) {
    const user = this._currentUser();
    const n = pydanticInt(id);
    const errors = n === undefined ? [idError('reading_id')] : [];
    let data = null;
    try { data = this._glucoseBody(body); } catch (e) {
      if (!e || e.status !== 400) throw e;
      errors.push(e.detail);
    }
    if (errors.length) failFields(errors);
    return this._updateGlucose(user, n, data);
  });
  route('DELETE', /^\/api\/glucose\/([^/]+)$/, function ({ id }) {
    const user = this._currentUser();
    const n = pydanticInt(id);
    if (n === undefined) failFields([idError('reading_id')]);
    const row = this._glucoseRow(user.id, n);
    this._glucose.splice(this._glucose.indexOf(row), 1);
    return null;
  });
})();
