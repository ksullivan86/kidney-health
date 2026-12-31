/* Kidney Diet Log — demo and device mode: GET /api/foods/checks and PUT /api/foods/checks/{gtin} (twin of app/food_checks.py).

   In the iPhone app a check is kept on the phone first, so it works with no server. With a server connected, `foodChecks.sync` trades checks
   both ways on every settings run (js/mock/server_account.js) and right after a tap: for each barcode the newest one wins. A server older
   than schema step 79 answers 404, and the checks stay on this phone until it is updated. */
(() => {
  'use strict';
  const KH = window.KH;
  const { route, MockApi, fail, failFields, isDict } = KH.mock;
  const M = KH.mock;
  const C = KH.foodChecks;
  const MAX_CHECKS = 5000;
  const MARK = /^(-|[0-9]{1,10})(\.(-|[0-9]{1,10})){1,40}$/;
  const goodMark = (v) => typeof v === 'string' && v.length <= 300 && MARK.test(v);

  Object.assign(MockApi.prototype, {
    /** { gtin: { mark, checked_at } } of this person. */
    _checksOf(uid) {
      if (!isDict(this._foodChecks)) this._foodChecks = {};
      if (!isDict(this._foodChecks[uid])) this._foodChecks[uid] = {};
      return this._foodChecks[uid];
    },
    _checkRows(uid) {
      return Object.entries(this._checksOf(uid)).map(([gtin, r]) => ({ gtin, mark: r.mark, checked_at: r.checked_at })).sort((a, b) => (a.gtin < b.gtin ? -1 : 1));
    },
    /** Keeps the newer of what is here and `row`. true: something changed. */
    _keepCheck(uid, gtin, row) {
      const mine = this._checksOf(uid);
      if (mine[gtin] && C.time(row) < C.time(mine[gtin])) return false;
      const same = mine[gtin] && mine[gtin].mark === row.mark;
      if (!mine[gtin] && Object.keys(mine).length >= MAX_CHECKS) return false;
      mine[gtin] = { mark: row.mark, checked_at: row.checked_at };
      return !same;
    },
    _checksView(uid) {
      const mine = this._checksOf(uid);
      const copied = (f) => f.source === 'custom' && String(f.source_license || '').includes('ODbL-1.0') && f.created_at === f.updated_at; // barcode.off_copy
      return { checks: this._checkRows(uid),
        double_check: this._foods.filter((f) => (C.fromOff(f) || copied(f)) && this._foodVisible(f) && !f.flags.includes('hypo_treatment')) // never in the way of treating a low
          .filter((f) => { const m = f.gtin && mine[f.gtin]; return !m || m.mark !== C.markOf(this._foodView(f)); }).map((f) => f.id).sort((a, b) => a - b) };
    },
  });

  route('GET', '/api/foods/checks', function () { return this._checksView(this._currentUser().id); });
  route('PUT', /^\/api\/foods\/checks\/([^/]+)$/, async function ({ id, body }) {
    const u = this._currentUser();
    let gtin;
    try { gtin = KH.gtin.normalize(decodeURIComponent(id)); } catch (e) { fail(400, e.message); }
    if (!isDict(body) || !('mark' in body) || (body.mark !== null && !goodMark(body.mark))) failFields(['mark: String should match the numbers of a food']);
    const mine = this._checksOf(u.id);
    if (!mine[gtin] && Object.keys(mine).length >= MAX_CHECKS) fail(409, `You can keep ${MAX_CHECKS} checked foods.`);
    this._keepCheck(u.id, gtin, { mark: body.mark, checked_at: new Date().toISOString() });
    if (KH.flags && KH.flags.DEVICE) sync(this).catch(() => null); // now if the server answers, else with the next run
    return this._checksView(u.id);
  });

  /** Both ways with the person's server. null: it could not be asked. Otherwise whether anything here changed. */
  async function sync(api) {
    if (!M.serverApi || !api || (await M.serverApi.check()).state !== 'both') return null;
    const uid = api._currentUser().id;
    const res = await M.serverApi.call('GET', '/push/v1/api/foods/checks');
    if (res.status !== 200 || !isDict(res.json) || !Array.isArray(res.json.checks)) return null; // offline, or an older server
    const theirs = new Map();
    let changed = false;
    for (const row of res.json.checks) {
      if (!isDict(row) || !/^\d{14}$/.test(String(row.gtin)) || !(row.mark === null || goodMark(row.mark)) || !C.time(row)) continue;
      theirs.set(row.gtin, row);
      if (api._keepCheck(uid, row.gtin, row)) changed = true;
    }
    for (const row of api._checkRows(uid)) {
      const there = theirs.get(row.gtin);
      if (there && C.time(there) >= C.time(row)) continue;
      const sent = await M.serverApi.call('PUT', `/push/v1/api/foods/checks/${row.gtin}`, { body: { mark: row.mark, at: row.checked_at } });
      if (!(sent.status >= 200 && sent.status < 300)) break; // the next run goes on
    }
    if (changed && M.onWrite) M.onWrite(api, 'PUT', '/api/device/server-account/data');
    if (changed && KH.foodSource) KH.foodSource.forget();
    return changed;
  }

  M.foodChecks = { sync, goodMark };
})();
