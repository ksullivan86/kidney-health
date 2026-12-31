/* Kidney Diet Log — demo API: stored shopping lists (twin of app/shopping_lists.py, design note 53 step 2).

   The demo has no household, so every list is Just me and sharing one is the server's 409. Lists and items live in memory, each
   list keeping its owner's id: a list that is not the signed-in person's is a 404, as on the server. The rules (aisles, merging,
   order) come from js/engine/shopping.js (KH.shoppingRules).

   Parity: tests/data/shopping_vectors.json replays one request script against the server and against this file
   (node tests/js/run_vectors.mjs). */
(() => {
  'use strict';
  const KH = window.KH;
  const S = KH.shoppingRules;
  const M = KH.mock;
  const { route, MockApi, Check, fail, failFields, pydanticInt } = M;
  const L = S.LIMITS;
  const NOT_FOUND = 'That shopping list was not found.';
  const ITEM_NOT_FOUND = 'That item was not found on this list.';
  const idError = (name) => `${name}: Input should be a valid integer, unable to parse string as an integer`;

  function strictBool(c, k) {
    if (!c.has(k)) return;
    if (typeof c.body[k] !== 'boolean') c.err(k, 'Input should be a valid boolean');
    else c.out[k] = c.body[k];
  }
  function extras(c, keys) {
    for (const k of Object.keys(c.body || {})) if (!keys.includes(k)) c.err(k, 'Extra inputs are not permitted');
  }

  Object.assign(MockApi.prototype, {
    _shopState() {
      if (!this._shop) this._shop = { lists: [], items: [], nextList: 1, nextItem: 1 };
      return this._shop;
    },
    _shopListsOf(userId) { return this._shopState().lists.filter((l) => l.user_id === userId); },
    _shopListView(l, userId) {
      const rows = this._shopState().items.filter((i) => i.list_id === l.id && !i.cleared_at);
      return { id: l.id, name: l.name, shared: false, mine: l.user_id === userId, open: rows.filter((i) => !i.ticked).length,
        ticked: rows.filter((i) => i.ticked).length, updated_at: l.updated_at };
    },
    _shopItemView(i, userId) {
      const who = i.added_by == null ? null : (i.added_by === userId ? this._shopWho(userId) : 'someone');
      return { id: i.id, name: i.name, amount: i.amount, note: i.note, food_id: i.food_id, aisle: i.aisle, ticked: !!i.ticked,
        ticked_at: i.ticked_at, added_by: who, added_by_you: i.added_by === userId, created_at: i.created_at, updated_at: i.updated_at };
    },
    _shopWho(userId) {
      const u = this._currentUser();
      return u && u.id === userId ? (u.display_name || u.username) : null;
    },
    _shopList(userId, rawId) {
      const n = pydanticInt(rawId);
      if (n === undefined) failFields([idError('list_id')]);
      const l = this._shopListsOf(userId).find((x) => x.id === n);
      if (!l) fail(404, NOT_FOUND);
      return l;
    },
    _shopItem(list, rawId) {
      const n = pydanticInt(rawId);
      if (n === undefined) failFields([idError('item_id')]);
      const it = this._shopState().items.find((x) => x.id === n && x.list_id === list.id && !x.cleared_at);
      if (!it) fail(404, ITEM_NOT_FOUND);
      return it;
    },
    _shopTouch(list) { list.updated_at = this._stamp(); },
    _shopNewList(userId, name) {
      const st = this._shopState();
      const mine = this._shopListsOf(userId);
      if (mine.length >= L.lists) fail(409, `You can have at most ${L.lists} lists. Delete one first.`, { reason: 'too_many_lists' });
      const now = this._stamp();
      const pos = mine.reduce((m, l) => Math.max(m, l.position), -1) + 1;
      const l = { id: st.nextList++, user_id: userId, name: S.cleanName(name).slice(0, L.name), position: pos, created_at: now, updated_at: now };
      st.lists.push(l);
      return l;
    },
    _shopLearned(userId, name) {
      const key = S.nameKey(name);
      const ids = new Set(this._shopListsOf(userId).map((l) => l.id));
      const rows = this._shopState().items.filter((i) => ids.has(i.list_id) && S.nameKey(i.name) === key)
        .sort((a, b) => (a.updated_at < b.updated_at ? 1 : a.updated_at > b.updated_at ? -1 : b.id - a.id));
      return rows.length && S.AISLES.includes(rows[0].aisle) ? rows[0].aisle : S.aisleFor(name);
    },
    // Twin of shopping_lists.add_item: merge into the unticked row of the same name, else a new row.
    _shopAdd(userId, list, name, amount = '', note = '', foodId = null) {
      const st = this._shopState();
      name = S.cleanName(name).slice(0, L.item);
      if (!name) fail(422, 'Give the item a name.');
      const now = this._stamp();
      const same = st.items.find((i) => i.list_id === list.id && !i.ticked && !i.cleared_at && S.nameKey(i.name) === S.nameKey(name));
      if (same) {
        Object.assign(same, { amount: S.mergeAmount(same.amount, amount), note: same.note || S.cleanName(note).slice(0, L.note),
          food_id: same.food_id == null ? foodId : same.food_id, updated_at: now });
        this._shopTouch(list);
        return [same, true];
      }
      if (st.items.filter((i) => i.list_id === list.id && !i.cleared_at).length >= L.items) {
        fail(409, `A list holds at most ${L.items} items. Clear the checked ones first.`, { reason: 'list_full' });
      }
      const it = { id: st.nextItem++, list_id: list.id, name, amount: S.cleanName(amount).slice(0, L.amount), note: S.cleanName(note).slice(0, L.note),
        food_id: foodId, aisle: this._shopLearned(userId, name), added_by: userId, ticked: false, ticked_at: null, cleared_at: null, created_at: now, updated_at: now };
      st.items.push(it);
      this._shopTouch(list);
      return [it, false];
    },
    _shopItems(userId, list) {
      return S.sortItems(this._shopState().items.filter((i) => i.list_id === list.id && !i.cleared_at).map((i) => this._shopItemView(i, userId)));
    },
  });

  route('GET', '/api/shopping-lists', function () {
    const user = this._currentUser();
    let mine = this._shopListsOf(user.id);
    if (!mine.length) { this._shopNewList(user.id, 'My list'); mine = this._shopListsOf(user.id); }
    return { lists: mine.slice().sort((a, b) => (a.position - b.position) || (a.id - b.id)).map((l) => this._shopListView(l, user.id)), household: null };
  });
  route('GET', '/api/shopping-lists/suggest', function ({ qp }) {
    const user = this._currentUser();
    const ids = new Set(this._shopListsOf(user.id).map((l) => l.id));
    const rows = this._shopState().items.filter((i) => ids.has(i.list_id));
    return { names: S.suggestions(rows, qp('q') || '') };
  });
  route('POST', '/api/shopping-lists', function ({ body }) {
    const user = this._currentUser();
    const c = new Check(body);
    c.str('name', { required: true, min: 1, max: L.name });
    strictBool(c, 'shared');
    M.checkClientId(c);
    extras(c, ['name', 'shared', 'client_id']);
    const data = c.done();
    this._phoneKnown('list', data.client_id);
    if (data.shared) fail(409, 'Join or start a household first to share a list.', { reason: 'no_household' });
    const made = this._shopNewList(user.id, data.name);
    this._phoneNote('list', data.client_id, made.id);
    return this._shopListView(made, user.id);
  });
  route('GET', /^\/api\/shopping-lists\/([^/]+)$/, function ({ id }) {
    const user = this._currentUser();
    const list = this._shopList(user.id, id);
    return { list: this._shopListView(list, user.id), items: this._shopItems(user.id, list) };
  });
  route('GET', /^\/api\/shopping-lists\/([^/]+)\/again$/, function ({ id }) {
    const user = this._currentUser();
    const list = this._shopList(user.id, id);
    const ids = new Set(this._shopListsOf(user.id).map((l) => l.id));
    const rows = this._shopState().items.filter((i) => ids.has(i.list_id));
    const onList = new Set(this._shopState().items.filter((i) => i.list_id === list.id && !i.ticked && !i.cleared_at).map((i) => S.nameKey(i.name)));
    return { items: S.buyAgain(rows, onList) };
  });
  route('PATCH', /^\/api\/shopping-lists\/([^/]+)$/, function ({ id, body }) {
    const user = this._currentUser();
    const list = this._shopList(user.id, id);
    const c = new Check(body);
    c.str('name', { min: 1, max: L.name });
    strictBool(c, 'shared');
    extras(c, ['name', 'shared']);
    const data = c.done();
    if (data.name != null) list.name = S.cleanName(data.name).slice(0, L.name);
    if (data.shared === true) fail(409, 'Join or start a household first to share a list.', { reason: 'no_household' });
    this._shopTouch(list);
    return this._shopListView(list, user.id);
  });
  route('DELETE', /^\/api\/shopping-lists\/([^/]+)$/, function ({ id }) {
    const user = this._currentUser();
    const list = this._shopList(user.id, id);
    const st = this._shopState();
    st.items = st.items.filter((i) => i.list_id !== list.id);
    st.lists.splice(st.lists.indexOf(list), 1);
    return null;
  });
  route('POST', /^\/api\/shopping-lists\/([^/]+)\/items$/, function ({ id, body }) {
    const user = this._currentUser();
    const list = this._shopList(user.id, id);
    const c = new Check(body);
    c.str('name', { required: true, min: 1, max: L.item });
    c.str('amount', { def: '', max: L.amount, nullable: false });
    c.str('note', { def: '', max: L.note, nullable: false });
    c.num('food_id', { int: true, ge: 1, maxId: true });
    M.checkClientId(c);
    extras(c, ['name', 'amount', 'note', 'food_id', 'client_id']);
    const data = c.done();
    if (data.food_id != null && !this._food(data.food_id)) fail(404, `food ${data.food_id} not found`);
    const foodId = data.food_id == null ? null : data.food_id;
    this._phoneKnown('item', data.client_id);
    const [it, merged] = this._shopAdd(user.id, list, data.name, data.amount, data.note, foodId);
    this._phoneNote('item', data.client_id, it.id);
    return { item: this._shopItemView(it, user.id), merged };
  });
  route('PATCH', /^\/api\/shopping-lists\/([^/]+)\/items\/([^/]+)$/, function ({ ids, body }) {
    const [id, id2] = ids;
    const user = this._currentUser();
    const list = this._shopList(user.id, id);
    const it = this._shopItem(list, id2);
    const c = new Check(body);
    c.str('name', { min: 1, max: L.item });
    c.str('amount', { max: L.amount });
    c.str('note', { max: L.note });
    c.choice('aisle', S.AISLES, { nullable: true });
    strictBool(c, 'ticked');
    extras(c, ['name', 'amount', 'note', 'aisle', 'ticked']);
    const data = c.done();
    const now = this._stamp();
    let changed = false;
    for (const k of ['name', 'amount', 'note']) {
      if (data[k] != null) { it[k] = S.cleanName(data[k]).slice(0, k === 'name' ? L.item : k === 'amount' ? L.amount : L.note); changed = true; }
    }
    if (data.aisle != null) { it.aisle = data.aisle; changed = true; }
    if (data.ticked != null && data.ticked !== !!it.ticked) { it.ticked = data.ticked; it.ticked_at = data.ticked ? now : null; changed = true; }
    if (changed) { it.updated_at = now; this._shopTouch(list); }
    return this._shopItemView(it, user.id);
  });
  route('DELETE', /^\/api\/shopping-lists\/([^/]+)\/items\/([^/]+)$/, function ({ ids }) {
    const [id, id2] = ids;
    const user = this._currentUser();
    const list = this._shopList(user.id, id);
    const it = this._shopItem(list, id2);
    const st = this._shopState();
    st.items.splice(st.items.indexOf(it), 1);
    this._shopTouch(list);
    return null;
  });
  route('POST', /^\/api\/shopping-lists\/([^/]+)\/clear-ticked$/, function ({ id, body }) {
    const user = this._currentUser();
    const list = this._shopList(user.id, id);
    const c = new Check(body || {});
    strictBool(c, 'to_pantry');
    c.num('home_id', { int: true, ge: 1, maxId: true });
    extras(c, ['to_pantry', 'home_id']);
    const data = c.done();
    const st = this._shopState();
    const rows = st.items.filter((i) => i.list_id === list.id && i.ticked && !i.cleared_at).sort((a, b) => a.id - b.id);
    let moved = 0;
    if (data.to_pantry && this._pantryAdd) {
      if (rows.length) M.noHome(data);
      for (const r of rows) {
        this._pantryAdd({ name: r.name.slice(0, 120), food_id: r.food_id, place: 'cupboard', unit: 'pcs', packs: 1, pack_g: null, open_g: null,
          tare_g: null, best_before: null, barcode: null }, r.client_id && M.icloudKitchen ? { client_id: M.icloudKitchen.derived(r.client_id, 'pantry') } : {});
        moved += 1;
      }
    }
    // The rows leave the list but stay for Buy again (schema step 58); only the newest L.cleared are kept.
    const now = this._stamp();
    for (const r of rows) r.cleared_at = now;
    const keep = new Set(st.items.filter((i) => i.list_id === list.id && i.cleared_at)
      .sort((a, b) => (a.cleared_at < b.cleared_at ? 1 : a.cleared_at > b.cleared_at ? -1 : b.id - a.id)).slice(0, L.cleared).map((i) => i.id));
    st.items = st.items.filter((i) => !(i.list_id === list.id && i.cleared_at && !keep.has(i.id)));
    this._shopTouch(list);
    return { removed: rows.length, to_pantry: moved };
  });
  route('POST', /^\/api\/shopping-lists\/([^/]+)\/from-plan$/, function ({ id, body }) {
    const user = this._currentUser();
    const list = this._shopList(user.id, id);
    const c = new Check(body);
    c.str('start', { required: true, nullable: false });
    c.str('end', { required: true, nullable: false });
    extras(c, ['start', 'end']);
    const data = c.done();
    const need = this._shopping(data.start, data.end).items;
    const have = new Map();
    for (const it of (this._pantryMine ? this._pantryMine() : [])) {
      if (it.food_id == null || (it.unit || 'g') !== 'g') continue;
      const g = KH.pantry.onHand(Number(it.packs || 0), it.pack_g, it.open_g) || 0;
      have.set(it.food_id, (have.get(it.food_id) || 0) + Number(g));
    }
    let added = 0, merged = 0, skipped = 0;
    for (const n of need) {
      const grams = Number(n.grams) - (have.get(n.food_id) || 0);
      if (grams <= 0) { skipped += 1; continue; }
      const [, was] = this._shopAdd(user.id, list, n.food_name, `${Math.round(grams)} g`, '', n.food_id);
      if (was) merged += 1; else added += 1;
    }
    return { added, merged, skipped };
  });
})();
