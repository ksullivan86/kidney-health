/* Kidney Diet Log — device mode only: the iPhone app paired both ways uses the server's batches, preps and pots (design notes 43, 56
   and 57), as it does the server's pantry (js/mock/pantry.js). So a pot started on the web shows on the phone, and people in one
   household cook together from their phones.

   While the server says `services.kitchen` in GET /push/v1/about, /api/batches, /api/preps and /api/cooks go through its gateway
   (app/app_gateway.py). With no server, or an older one, the phone's own answer (js/mock/batches.js, preps.js, cooks.js).

   * Foods have different ids on the phone and the server, so each is found by its name (M.phoneServer). A server food that is not on
     this phone is shown under its server id made negative, and goes back as that food. A food made here is sent before it is used.
   * Saved meals have different ids too. A row's picture comes from the saved meal of the same name on this phone.
   * Bowls and containers are logged on the server. The phone then sends and reads the changes, so Today shows them at once.
   * What the phone kept from before it was paired is sent once, then removed here. No DOM. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  if (!KH.flags || KH.flags.DEVICE !== true || !M || !M.phoneServer) return;
  const { fail, isDict } = M;
  const P = M.phoneServer;
  const KITCHEN = /^\/api\/(?:batches|preps|cooks)/;
  const HOUSE = [['GET', '/api/household/menu'], ['GET', '/api/household/plan'], ['POST', '/api/household/plan'], ['DELETE', '/api/household/plan/{row_id}'],
    ['POST', '/api/household/plan/cooked'], ['POST', '/api/household/plan/{row_id}/eat']];
  const LOGS = /\/(?:serve|plan|eat)$/;
  const wait = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });

  // Everything made on this phone sent, and the server's changes read. One that is running is waited for, then it runs again.
  async function inStep() {
    const S = M.serverSync;
    if (!S) return;
    for (let i = 0; i < 40 && S.status().running; i += 1) await wait(250);
    await S.sendNow();
  }

  async function foodThere(api, id) {
    let there = await P.onServer(api, id);
    if (there == null && api._food(id)) { await inStep(); there = await P.onServer(api, id); }
    if (there == null) {
      const food = api._food(id);
      fail(409, food ? `${food.name} is not on your server yet. Check Settings → This device → Your server.` : `food ${id} not found`);
    }
    return there;
  }
  async function outgoing(api, path, body) {
    if (!isDict(body)) return body;
    const out = { ...body };
    if (out.meal_id != null) {
      const meal = api._templates.find((t) => t.id === Number(out.meal_id));
      delete out.meal_id; // the server's saved meals have other ids
      if (path === '/api/cooks') {
        if (!meal) fail(404, 'That recipe was not found.');
        out.items = meal.items.map((it) => ({ food_id: it.food_id, servings: Number(it.servings) }));
      }
    }
    if (out.food_id != null) out.food_id = await foodThere(api, out.food_id);
    if (Array.isArray(out.items)) {
      const items = [];
      for (const it of out.items) items.push(isDict(it) && it.food_id != null ? { ...it, food_id: await foodThere(api, it.food_id) } : it);
      out.items = items;
    }
    return out;
  }

  function shown(api, row) {
    if (!isDict(row) || !Array.isArray(row.items)) return row;
    const meal = api._templates.find((t) => t.name === row.name);
    return { ...row, meal_id: meal ? meal.id : null,
      items: row.items.map((it) => ({ ...it, food_id: P.here(api, it.food_id, it.food_name) ?? -it.food_id })) };
  }
  function answer(api, json) {
    if (!isDict(json)) return json;
    const out = shown(api, json);
    for (const key of ['batches', 'preps', 'cooks']) if (Array.isArray(out[key])) out[key] = out[key].map((r) => shown(api, r));
    for (const key of ['batch', 'prep']) if (isDict(out[key])) out[key] = shown(api, out[key]);
    return out;
  }

  // What this phone kept from before it was paired. A row the server refuses stays here, and the rest go on.
  // Each goes with its `client_id`, as in js/mock/pantry.js.
  async function sendOwn(api) {
    if (![api._batchMine(), api._prepMine(), api._cookMine()].some((rows) => rows.length)) return;
    const once = await P.has('shopping');
    const known = (api._icloudSync && api._icloudSync.rows) || {};
    const at = Object.assign({}, known.batch, known.prep, known.cook);
    const shared = (row) => !!(row.client_id && at[row.client_id]);
    const have = new Set();
    if (!once) for (const [path, key] of [['/api/batches', 'batches'], ['/api/preps', 'preps'], ['/api/cooks', 'cooks']]) for (const r of ((await P.via('GET', path)).json || {})[key] || []) have.add(r.name.toLowerCase());
    const named = (row) => (once ? { client_id: row.client_id || (row.client_id = M.newClientId()) } : {});
    if (M.icloudKitchen) M.icloudKitchen.handedOver(api); // given to the server, not deleted
    const one = async (state, row, send) => {
      try {
        if (once || !shared(row) || !have.has(row.name.toLowerCase())) await send();
      } catch (e) {
        if (!e || e.status === 503) throw e;
        if (!(e.extra && e.extra.reason === 'already_here')) return; // another device of the same person sent it
      }
      state.rows.splice(state.rows.indexOf(row), 1);
      if (M.onWrite) M.onWrite(api, 'POST', '/api/batches');
    };
    const post = async (path, body) => (await P.via('POST', path, await outgoing(api, path, body))).json;
    for (const r of [...api._batchMine()]) {
      await one(api._batchState(), r, async () => {
        const made = await post('/api/batches', { name: r.name, items: r.items, total_g: r.total_g, ...named(r) });
        if (r.left_g !== r.total_g) await P.via('PUT', `/api/batches/${made.id}`, { name: r.name, total_g: r.total_g, left_g: r.left_g });
      });
    }
    for (const r of [...api._prepMine()]) { // what was eaten is in the log already, so only the containers that are left go
      const left = r.made_at == null ? r.containers : api._prepView(r).left;
      await one(api._prepState(), r, async () => {
        if (left > 0) await post('/api/preps', { name: r.name, items: r.items, containers: left, meal: r.meal, place: r.place, prep_on: r.prep_on, best_before: r.best_before, made: r.made_at != null, ...named(r) });
      });
    }
    for (const r of [...api._cookMine()]) {
      await one(api._cookState(), r, async () => {
        const made = await post('/api/cooks', { name: r.name, items: r.items.filter((it) => it.by == null).map((it) => ({ food_id: it.food_id, servings: it.servings })), ...named(r) });
        for (const it of r.items) if (it.by != null) await post(`/api/cooks/${made.id}/items`, { food_id: it.food_id, servings: it.servings });
      });
    }
  }
  let sending = null; // one at a time: the Prep page asks for all three lists at once
  const sendOnce = (api) => sending || (sending = sendOwn(api).finally(() => { sending = null; }));

  async function server(api, { method, path, body }) {
    if (method === 'GET') await sendOnce(api);
    if (LOGS.test(path)) await inStep(); // a plan ticked off on this phone counts before the containers are counted there
    const sent = body == null ? undefined : await outgoing(api, path, body);
    const res = await P.via(method, path, sent);
    if (LOGS.test(path)) await inStep();
    return res.status === 204 ? null : answer(api, res.json);
  }

  // The household's plan and menu (js/views/house_plan.js) are only on the server, and name no food of this phone.
  for (const [method, path] of HOUSE) {
    M.route(method, path, async ({ path: at, query, body }) => {
      if (!(await P.has('kitchen'))) fail(404, 'You are not in a household.');
      const q = new URLSearchParams(query).toString();
      const sent = body && body.home_id != null && !(await P.has('locations')) ? { ...body, home_id: undefined } : body; // an older server refuses it
      const res = await P.via(method, q ? `${at}?${q}` : at, sent == null ? undefined : sent);
      if (LOGS.test(at)) await inStep();
      return res.status === 204 ? null : res.json;
    });
  }

  // The household itself, its invites and its homes (design note 68; js/views/household.js) are only on the server. With no server, or an
  // older one, the phone is in no household. Its Kitchen Wall is set up in the web app.
  const HH = '/api/household';
  const HOUSEHOLD = [['GET', HH], ['POST', HH], ['PUT', HH], ['POST', `${HH}/leave`], ['POST', `${HH}/join`], ['POST', `${HH}/invites`],
    ['DELETE', `${HH}/invites/{id}`], ['GET', `${HH}/people`], ['POST', `${HH}/asks`], ['DELETE', `${HH}/asks/{id}`], ['GET', `${HH}/asks/mine`],
    ['POST', `${HH}/asks/{id}/accept`], ['POST', `${HH}/asks/{id}/decline`], ['GET', `${HH}/homes`], ['POST', `${HH}/homes`],
    ['PUT', `${HH}/homes/{id}`], ['DELETE', `${HH}/homes/{id}`], ['PUT', `${HH}/homes/{id}/place`], ['DELETE', `${HH}/homes/{id}/place`]];
  for (const [method, pattern] of HOUSEHOLD) {
    M.route(method, pattern, async ({ path: at, query, body }) => {
      if (!(await P.has('household'))) fail(404, 'Not Found');
      const q = new URLSearchParams(query).toString();
      const res = await P.via(method, q ? `${at}?${q}` : at, body == null ? undefined : body);
      return res.status === 204 ? null : res.json;
    });
  }

  // Someone else is eating this too (design note 61; js/views/shared_meals.js). The server keeps the offers. The entries go by their
  // client_id, because this phone's entries have their own ids.
  const SHARED = '/api/household/meal-offers';
  const shared = async (method, path, body) => (await P.via(method, path, body)).json;
  const need = async () => { if (!(await P.has('sharedMeals'))) fail(404, 'You are not in a household.'); };
  M.route('GET', SHARED, async () => ((await P.has('sharedMeals')) ? shared('GET', SHARED) : { people: [], offers: [], sent: [] }));
  M.route('POST', SHARED, async function ({ body }) {
    await need();
    const { entries, ...rest } = body;
    const client_ids = entries.map((id) => (this._entries.find((e) => e.id === id) || {}).client_id);
    if (client_ids.some((id) => !id)) fail(404, 'A food in this meal was changed or removed. Look at the meal again.');
    await inStep(); // the server needs the entries as they are here now
    return shared('POST', SHARED, { ...rest, client_ids });
  });
  M.route('GET', `${SHARED}/{offer_id}/fit`, async ({ path, query }) => { await need(); return shared('GET', `${path}?${new URLSearchParams(query)}`); });
  for (const answer of ['add', 'decline']) {
    M.route('POST', `${SHARED}/{offer_id}/${answer}`, async ({ path, body }) => {
      await need();
      const done = await shared('POST', path, body == null ? undefined : body);
      if (answer === 'add') await inStep(); // the entries were made on the server: Today shows them at once
      return done;
    });
  }

  // A food's label for Open Food Facts (design note 62; js/views/off_send.js). The account is on the server, so it does the sending.
  const OFF_SEND = '/api/foods/off/send';
  M.route('GET', OFF_SEND, async () => ((await P.has('offSend')) ? shared('GET', OFF_SEND) : { on: false, account: null }));
  for (const path of ['/api/foods/off/preview', OFF_SEND]) {
    M.route('POST', path, async ({ body }) => {
      if (!(await P.has('offSend'))) fail(503, 'Sending foods to Open Food Facts is not set up on this server.');
      return shared('POST', path, body);
    });
  }

  for (const r of M.routes) {
    if (!KITCHEN.test(r.pattern.source.replace(/^\^|\\/g, ''))) continue;
    const local = r.handler;
    r.handler = function (args) { return P.uses(this, 'kitchen').then((yes) => (yes ? server(this, args) : local.call(this, args))); };
  }
})();
