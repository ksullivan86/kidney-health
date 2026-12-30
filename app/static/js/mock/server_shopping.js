/* Kidney Diet Log — device mode only: the iPhone app paired both ways uses the server's shopping lists (design notes 53 and 58), as it does
   the server's pantry (js/mock/pantry.js) and meal prep (js/mock/server_kitchen.js). So the web app, each phone and the household see one list.

   While the server says `services.shopping` in GET /push/v1/about, /api/shopping-lists goes through its gateway (app/app_gateway.py). With no
   server, or an older one, the phone's own lists (js/mock/shopping_lists.js).

   A shop often has no signal, so the lists last seen are kept here, in `_shopThere`:
       { server, account, household, lists, items: { <list id>: rows }, seen: { <list id>: the list's updated_at }, queue, next, real }
   Without a connection they are shown, and adding, ticking, changing, removing and clearing wait in `queue`. They go in order when the
   server answers again. An item added meanwhile has a number below 0; `real` has the server's number for it. Each addition carries a
   `client_id`, so one whose answer was lost is not added twice (app/phone_rows.py). Everything else needs the server.
   When the app is no longer connected to that server, the copy is dropped: another account never sees it.

   What the phone kept from before it was paired is sent once, to a list of the same name of the person's own, never to a household's list.

   Recipes are the phone's, but what is in the kitchen is the server's: below, a recipe's "in the pantry" and what it still needs are
   worked out with the server's pantry. No DOM. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  if (!KH.flags || KH.flags.DEVICE !== true || !M || !M.phoneServer) return;
  const { fail } = M;
  const P = M.phoneServer;
  const S = KH.shoppingRules;
  const BASE = '/api/shopping-lists';
  const NEEDS = 'Your server cannot be reached right now, and this needs it. Try again when this device is online.';
  const NOT_FOUND = 'That shopping list was not found.';
  const ITEM_NOT_FOUND = 'That item was not found on this list.';
  const FILL_MS = 3000;
  const isDict = (v) => v != null && typeof v === 'object' && !Array.isArray(v);
  const down = (e) => e && e.status === 503;
  const blank = (server, account) => ({ server, account, household: null, lists: [], items: {}, seen: {}, queue: [], next: -1, real: {} });
  const kept = (api) => { if (M.onWrite) M.onWrite(api, 'PUT', '/api/device/shopping'); };
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

  // 'here': the phone's own lists. 'there': the server's. 'copy': the server's, as last seen.
  async function where(api) {
    const k = await M.serverApi.check();
    const have = isDict(api._shopThere) ? api._shopThere : null;
    if (k.state === 'both') {
      if (!k.about || k.about.shopping !== true) return 'here';
      if (!have || have.account !== k.about.account) { api._shopThere = blank(k.server, k.about.account); kept(api); }
      return 'there';
    }
    if ((k.state === 'offline' || k.state === 'error') && have && have.server === k.server) return 'copy';
    if (k.state === 'not_paired' && have) { delete api._shopThere; kept(api); }
    return 'here';
  }

  // ---- the server's answers ----
  const shown = (api, it) => (isDict(it) ? { ...it, food_id: it.food_id == null ? null : P.here(api, it.food_id, it.name) } : it);
  const count = (st, l) => {
    const rows = st.items[l.id];
    return rows ? { ...l, open: rows.filter((i) => !i.ticked).length, ticked: rows.filter((i) => i.ticked).length } : l;
  };
  function keepList(api, st, list, rows) {
    const i = st.lists.findIndex((l) => l.id === list.id);
    const items = rows.map((r) => shown(api, r));
    if (i >= 0 && same(st.lists[i], list) && same(st.items[list.id], items)) return items;
    if (i >= 0) st.lists[i] = list; else st.lists.push(list);
    st.items[list.id] = items;
    st.seen[list.id] = list.updated_at;
    kept(api);
    return items;
  }
  async function readLists(api, st) {
    const json = (await P.via('GET', BASE)).json;
    const lists = Array.isArray(json.lists) ? json.lists : [];
    const ids = new Set(lists.map((l) => String(l.id)));
    if (!same([st.lists, st.household], [lists, json.household || null])) {
      st.lists = lists;
      st.household = json.household || null;
      for (const id of Object.keys(st.items)) if (!ids.has(id)) { delete st.items[id]; delete st.seen[id]; }
      kept(api);
    }
    return lists;
  }
  async function readList(api, st, id) {
    const json = (await P.via('GET', `${BASE}/${id}`)).json;
    return { list: json.list, items: keepList(api, st, json.list, json.items || []) };
  }
  // The lists not opened yet, or changed by someone else, read a little later, so all of them are here when the signal goes.
  let timer = null;
  function fill(api) {
    if (timer) clearTimeout(timer);
    timer = setTimeout(async () => {
      timer = null;
      const st = api._shopThere;
      try {
        for (const l of st ? [...st.lists] : []) if (!st.queue.length && st.seen[l.id] !== l.updated_at) await readList(api, st, l.id); // eslint-disable-line no-await-in-loop
      } catch (e) { /* the next look tries again */ }
    }, FILL_MS);
    if (timer && typeof timer.unref === 'function') timer.unref();
  }

  // ---- what waited, in order ----
  const listThere = (st, id) => st.real[`l${id}`] || id;
  const itemThere = (st, id) => (id < 0 ? st.real[id] : id);
  async function ownList(api, name) { // the person's own first list: for things of a list that is gone
    const { lists } = (await P.via('GET', BASE)).json;
    const mine = lists.find((l) => !l.shared);
    return mine || (await P.via('POST', BASE, { name })).json;
  }
  async function addThere(api, st, listId, it) { // answers the item's number on the server
    const body = { name: it.name, amount: it.amount || '', note: it.note || '', food_id: it.food_id == null ? null : await P.onServer(api, it.food_id), client_id: it.client_id };
    try { return (await P.via('POST', `${BASE}/${listThere(st, listId)}/items`, body)).json.item.id; } catch (e) {
      if (e && e.status === 409 && e.extra && e.extra.reason === 'already_here') return e.extra.id;
      if (!e || e.status !== 404) throw e;
      const to = await ownList(api, 'My list'); // someone deleted the list meanwhile: what was added is not lost
      st.real[`l${listId}`] = to.id;
      return addThere(api, st, listId, it);
    }
  }
  async function sendQueue(api, st) {
    while (st.queue.length) {
      const op = st.queue[0];
      /* eslint-disable no-await-in-loop -- in order, one at a time */
      try {
        const at = `${BASE}/${listThere(st, op.list)}`;
        if (op.op === 'add') st.real[op.id] = await addThere(api, st, op.list, op.item);
        else if (op.op === 'clear') await P.via('POST', `${at}/clear-ticked`, { to_pantry: false });
        else if (itemThere(st, op.id)) await P.via(op.op === 'change' ? 'PATCH' : 'DELETE', `${at}/items/${itemThere(st, op.id)}`, op.body);
      } catch (e) {
        if (!e || !e.status || e.status >= 500 || e.status === 429) throw e; // kept, and tried again
        // Someone removed it meanwhile, or the server does not take it: nothing to do about it here.
      } /* eslint-enable no-await-in-loop */
      st.queue.shift();
      kept(api);
    }
  }
  // The phone's own lists from before it was paired, once.
  async function sendOwn(api) {
    const mine = api._shopListsOf(api._currentUser().id);
    if (!mine.length) return;
    const shop = api._shopState();
    const st = api._shopThere;
    const K = M.icloudKitchen;
    const idOf = (row) => row.client_id || (row.client_id = M.newClientId());
    let lists = (await P.via('GET', BASE)).json.lists || [];
    /* eslint-disable no-await-in-loop -- in order, one at a time */
    for (const l of [...mine]) {
      const rows = shop.items.filter((i) => i.list_id === l.id && !i.cleared_at).sort((a, b) => a.id - b.id);
      if (rows.length || l.name !== 'My list') {
        let to = lists.find((x) => !x.shared && S.nameKey(x.name) === S.nameKey(l.name));
        if (!to) {
          try { to = (await P.via('POST', BASE, { name: l.name, client_id: idOf(l) })).json; } catch (e) {
            if (!e || e.status !== 409) throw e;
            to = lists.find((x) => e.extra && x.id === e.extra.id) || (rows.length ? await ownList(api, l.name) : null); // another device sent it, and it was renamed or deleted since
          }
          lists = (await P.via('GET', BASE)).json.lists || [];
        }
        for (const it of rows) {
          idOf(it);
          let there = null;
          try {
            const body = { name: it.name, amount: it.amount || '', note: it.note || '', food_id: it.food_id == null ? null : await P.onServer(api, it.food_id), client_id: it.client_id };
            there = (await P.via('POST', `${BASE}/${to.id}/items`, body)).json;
          } catch (e) { if (!e || e.status !== 409 || !e.extra || e.extra.reason !== 'already_here') throw e; }
          if (there && !there.merged && (it.ticked || there.item.aisle !== it.aisle)) await P.via('PATCH', `${BASE}/${to.id}/items/${there.item.id}`, { aisle: it.aisle, ...(it.ticked ? { ticked: true } : {}) });
          shop.items.splice(shop.items.indexOf(it), 1);
          kept(api);
        }
      }
      shop.items = shop.items.filter((i) => i.list_id !== l.id);
      shop.lists.splice(shop.lists.indexOf(l), 1);
      kept(api);
    } /* eslint-enable no-await-in-loop */
    st.seen = {};
    if (K) K.handedOver(api);
  }
  let sending = null; // one at a time
  const send = (api) => sending || (sending = (async () => { await sendQueue(api, api._shopThere); await sendOwn(api); })().finally(() => { sending = null; }));

  // ---- with the server ----
  async function there(api, { method, path, query, body }) {
    const st = api._shopThere;
    await send(api);
    const [, id, , item] = PATH.exec(path) || [];
    const part = (x, before) => (before === 'items' && Number(x) < 0 ? st.real[x] || 0 : before === 'shopping-lists' ? listThere(st, x) : x);
    const clean = path.split('/').map((x, i, all) => part(x, all[i - 1])).join('/'); // a number this phone gave, as the server's
    const q = new URLSearchParams(query).toString();
    const at = q ? `${clean}?${q}` : clean;
    if (method === 'GET' && clean === BASE) { const lists = await readLists(api, st); fill(api); return { lists, household: st.household }; }
    if (method === 'GET' && /^\d+$/.test(clean.slice(BASE.length + 1))) return readList(api, st, clean.slice(BASE.length + 1));
    if (/\/from-plan$/.test(clean) && M.serverSync) await M.serverSync.sendNow(); // the server reads the plan as it is here
    let out = body;
    if (isDict(body) && body.food_id != null) out = { ...body, food_id: await P.onServer(api, body.food_id) };
    if (isDict(out) && out.home_id == null && 'home_id' in out) { out = { ...out }; delete out.home_id; }
    const res = await P.via(method, at, out == null ? undefined : out);
    const json = res.status === 204 ? null : res.json;
    const lid = id ? Number(clean.split('/')[3]) : null;
    const rows = lid ? st.items[lid] : null;
    if (rows && json && json.item) st.items[lid] = [...rows.filter((x) => x.id !== json.item.id), shown(api, json.item)];
    else if (rows && item && method === 'PATCH') st.items[lid] = rows.map((x) => (x.id === json.id ? shown(api, json) : x));
    else if (rows && item && method === 'DELETE') st.items[lid] = rows.filter((x) => String(x.id) !== clean.split('/')[5]);
    else if (lid && method === 'DELETE') { st.lists = st.lists.filter((l) => l.id !== lid); delete st.items[lid]; delete st.seen[lid]; }
    if (method !== 'GET') kept(api);
    if (isDict(json) && json.item) return { ...json, item: shown(api, json.item) };
    if (isDict(json) && Array.isArray(json.items)) return { ...json, items: json.items.map((x) => shown(api, x)) };
    return item ? shown(api, json) : json;
  }
  const PATH = /^\/api\/shopping-lists\/(-?\w+)(?:\/([a-z-]+)(?:\/(-?\w+))?)?/;

  // ---- without a connection, on the lists last seen ----
  function copy(api, { method, path, body, qp }) {
    const st = api._shopThere;
    const now = api._stamp();
    const push = (op) => {
      const last = st.queue[st.queue.length - 1];
      if (op.op === 'change' && last && last.op === 'change' && last.id === op.id) Object.assign(last.body, op.body); else st.queue.push(op);
      kept(api);
    };
    if (path === BASE) { if (method === 'GET') return { lists: st.lists.map((l) => count(st, l)), household: st.household }; return fail(503, NEEDS); }
    if (path === `${BASE}/suggest`) return { names: S.suggestions(Object.values(st.items).flat(), (qp && qp('q')) || '') };
    const [, rawList, what, rawItem] = PATH.exec(path) || [];
    const list = st.lists.find((l) => l.id === listThere(st, Number(rawList)));
    if (!list) fail(404, NOT_FOUND);
    const rows = st.items[list.id];
    if (what === 'again') return { items: S.buyAgain(rows || [], new Set((rows || []).filter((i) => !i.ticked).map((i) => S.nameKey(i.name)))) };
    if (!rows || (!what && method !== 'GET') || what === 'from-plan' || (what === 'clear-ticked' && body && body.to_pantry)) fail(503, NEEDS);
    if (!what) return { list: count(st, list), items: S.sortItems(rows) };
    if (what === 'clear-ticked') {
      const left = rows.filter((i) => !i.ticked);
      st.items[list.id] = left;
      push({ op: 'clear', list: list.id });
      return { removed: rows.length - left.length, to_pantry: 0 };
    }
    if (rawItem == null) {
      const name = S.cleanName(body && body.name).slice(0, S.LIMITS.item);
      if (!name) fail(422, 'Give the item a name.');
      const item = { name, amount: S.cleanName(body.amount).slice(0, S.LIMITS.amount), note: S.cleanName(body.note).slice(0, S.LIMITS.note), food_id: body.food_id ?? null, client_id: M.newClientId() };
      let row = rows.find((i) => !i.ticked && S.nameKey(i.name) === S.nameKey(name));
      const merged = !!row;
      if (row) Object.assign(row, { amount: S.mergeAmount(row.amount, item.amount), note: row.note || item.note, updated_at: now });
      else {
        row = { id: st.next--, name, amount: item.amount, note: item.note, food_id: item.food_id, aisle: S.aisleFor(name), ticked: false, ticked_at: null, added_by: null, added_by_you: true, created_at: now, updated_at: now };
        rows.push(row);
      }
      push({ op: 'add', list: list.id, id: merged ? st.next-- : row.id, item });
      return { item: { ...row }, merged };
    }
    const wanted = Number(rawItem);
    const row = rows.find((i) => i.id === wanted || (wanted < 0 && i.id === st.real[wanted]));
    if (!row) fail(404, ITEM_NOT_FOUND);
    if (method === 'DELETE') { rows.splice(rows.indexOf(row), 1); push({ op: 'remove', list: list.id, id: row.id }); return null; }
    const change = {};
    for (const [k, max] of [['name', S.LIMITS.item], ['amount', S.LIMITS.amount], ['note', S.LIMITS.note]]) if (typeof body[k] === 'string') change[k] = S.cleanName(body[k]).slice(0, max);
    if (change.name === '') fail(422, 'Give the item a name.');
    if (S.AISLES.includes(body.aisle)) change.aisle = body.aisle;
    if (typeof body.ticked === 'boolean') change.ticked = body.ticked;
    Object.assign(row, change, { updated_at: now }, 'ticked' in change ? { ticked_at: change.ticked ? now : null } : {});
    push({ op: 'change', list: list.id, id: row.id, body: change });
    return { ...row };
  }

  async function lists(api, args, local) {
    let at = await where(api);
    if (at === 'here') return local.call(api, args);
    if (at === 'there') {
      try { return await there(api, args); } catch (e) {
        if (!down(e)) throw e;
        at = await where(api);
        if (at !== 'copy') throw e; // the server answers, but not this
      }
    }
    return copy(api, args);
  }
  for (const r of M.routes) {
    if (!r.pattern.source.replace(/\\/g, '').startsWith('^/api/shopping-lists')) continue;
    const local = r.handler;
    r.handler = function (args) { return lists(this, args, local); };
  }

  // ---- a recipe and the server's pantry ----
  const stock = new WeakMap(); // api → the server's pantry rows while a recipe is worked out
  const own = M.MockApi.prototype._recipeStock;
  M.MockApi.prototype._recipeStock = function () {
    const rows = stock.get(this);
    if (!rows) return own.call(this);
    const mine = this._pantrySorted;
    this._pantrySorted = () => rows;
    try { return own.call(this); } finally { this._pantrySorted = mine; if (mine === M.MockApi.prototype._pantrySorted) delete this._pantrySorted; }
  };
  const FRESH_MS = 15000;
  let last = null; // { api, rows, at }
  async function look(api, fresh) {
    let there = false;
    try { there = await P.uses(api, 'pantry'); } catch (e) { // no signal: the recipe opens all the same, with the pantry as last seen
      if (!down(e)) throw e;
      if (last && last.api === api) stock.set(api, last.rows); else stock.delete(api);
      return !!last;
    }
    if (!there) { stock.delete(api); return false; }
    if (fresh || !last || last.api !== api || Date.now() - last.at > FRESH_MS) {
      const at = await KH.homePlace.mine();
      try { last = { api, rows: (await api.handle('GET', at ? `/api/pantry?home_id=${at.home}` : '/api/pantry')).items || [], at: Date.now() }; } catch (e) { if (!down(e)) throw e; last = null; }
    }
    if (last) stock.set(api, last.rows); else stock.delete(api);
    return !!last;
  }
  for (const r of M.routes) {
    const src = r.pattern.source.replace(/\\/g, '');
    if (!src.startsWith('^/api/recipes') || !(r.method === 'GET' || /\/(?:cooked|to-list)\$$/.test(src))) continue;
    const local = r.handler;
    if (/to-list\$$/.test(src)) {
      r.handler = async function (args) {
        const at = await where(this);
        await look(this, true);
        if (at === 'here') return local.call(this, args);
        const { list_id: list, servings } = args.body || {};
        const meal = this._recipeOr404(args.ids[0]);
        const out = { added: 0, merged: 0, skipped: 0 };
        for (const it of this._recipeIngredients(meal, Number(servings) || 1, this._recipeStock())) {
          if (it.name === 'Deleted food' || (it.grams != null && it.to_buy_g == null)) { out.skipped += 1; continue; }
          const got = await this.handle('POST', `${BASE}/${list}/items`, { name: S.cleanName(it.name).slice(0, S.LIMITS.item), amount: it.to_buy_g != null ? `${it.to_buy_g} g` : '', food_id: it.food_id }); // eslint-disable-line no-await-in-loop
          out[got.merged ? 'merged' : 'added'] += 1;
        }
        return out;
      };
    } else if (/cooked\$$/.test(src)) {
      r.handler = async function (args) {
        const b = args.body || {};
        if (!b.use_pantry || !(await P.uses(this, 'pantry'))) return local.call(this, args);
        const { home_id: home, ...rest } = b;
        const meal = this._recipeOr404(args.ids[0]);
        const items = this._recipeIngredients(meal, Number(b.servings) || 1, { grams: new Map(), present: new Set() }).filter((i) => i.grams).map((i) => ({ food_id: i.food_id, grams: i.grams }));
        const used = items.length ? await this.handle('POST', '/api/pantry/use', { items, ...(home != null ? { home_id: home } : {}) }) : { used: [], missing: [] };
        await look(this, true);
        return { ...(await local.call(this, { ...args, body: { ...rest, use_pantry: false } })), used: used.used, missing: used.missing };
      };
    } else r.handler = async function (args) { await look(this, false); return local.call(this, args); };
  }

  M.serverShopping = { where };
})();
