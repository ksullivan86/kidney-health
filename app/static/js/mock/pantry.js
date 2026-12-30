/* Kidney Diet Log — demo API: the pantry (twin of app/pantry.py, design note 41).

   GET/POST /api/pantry, PUT/DELETE /api/pantry/{id} and POST /api/pantry/use, with the server's checks and texts, checked by the
   request script in tests/data/pantry_vectors.json. An item's photo (app/pantry_photos.py, design note 63) is kept with it; the demo, and
   the iPhone app with no server, have the person's own photos only, never a product's. Taking stock out is KH.pantry.take (js/engine/pantry.js). Items live in
   `_pantry` (made on first use), so "Keep my data in this browser" and the iPhone app keep them with the rest of the demo. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  const { route, MockApi, Check, fail, nocaseCompare } = M;
  const P = KH.pantry;

  const MAX_ITEMS = 1000, MAX_GRAMS = 100000, MAX_PACKS = 999, MAX_USE = 200, NAME_MAX = 120;
  const MAX_PHOTO_BYTES = 120000; // app/pantry_photos.py
  const FIELDS = ['name', 'food_id', 'place', 'unit', 'packs', 'pack_g', 'open_g', 'tare_g', 'best_before', 'barcode', 'home_id', 'weighed', 'client_id'];
  // The demo has no household, so no locations (design note 47): a home_id is checked like the server's, then not found.
  const noHome = (body) => { if (body && body.home_id != null) fail(404, 'That location was not found.'); };
  M.noHome = noHome;
  const BARCODE = /^\d{8,14}$/;
  const PLACE_RANK = { cupboard: 0, fridge: 1, freezer: 2 };
  const photoRef = (it) => (it.photo ? { id: it.photo.sha, source: 'own', url: null } : null);
  const round1 = (g) => (g == null ? null : P.tenths(g) / 10);

  function itemBody(body) {
    const c = new Check(body);
    c.str('name', { required: true, min: 1, max: NAME_MAX, nullable: false });
    c.num('food_id', { int: true, ge: 1, maxId: true });
    c.choice('place', P.PLACES, { def: 'cupboard' });
    c.choice('unit', P.UNITS, { def: 'g' });
    c.num('packs', { int: true, ge: 0, le: MAX_PACKS, def: 0, nullable: false });
    c.num('pack_g', { gt: 0, le: MAX_GRAMS });
    c.num('open_g', { ge: 0, le: MAX_GRAMS });
    c.num('tare_g', { ge: 0, le: MAX_GRAMS });
    c.date('best_before', { required: false });
    c.num('home_id', { int: true, ge: 1, maxId: true });
    if (c.has('barcode')) {
      const v = c.body.barcode;
      if (v == null) c.out.barcode = null;
      else if (typeof v !== 'string') c.err('barcode', 'Input should be a valid string');
      else if (!BARCODE.test(v.trim())) c.err('barcode', "String should match pattern '^\\d{8,14}$'");
      else c.out.barcode = v.trim();
    }
    M.checkClientId(c, 'client_id');
    if (c.has('weighed') && typeof c.body.weighed !== 'boolean') c.err('weighed', 'Input should be a valid boolean');
    for (const k of Object.keys(c.body)) if (!FIELDS.includes(k)) c.err(k, 'Extra inputs are not permitted');
    const b = c.done();
    return { name: b.name, food_id: b.food_id ?? null, place: b.place, unit: b.unit, packs: b.packs ?? 0, pack_g: round1(b.pack_g ?? null),
      open_g: round1(b.open_g ?? null), tare_g: round1(b.tare_g ?? null), best_before: b.best_before ?? null, barcode: b.barcode ?? null };
  }

  Object.assign(MockApi.prototype, {
    // The checks of POST /api/pantry, for the import of export.json (js/mock/import.js, app/data_import.py ImportPantryItem).
    _pantryBody(body) { return itemBody(body); },
    _pantryState() { return this._pantry || (this._pantry = { items: [], nextId: 1 }); },
    _pantryMine() { const me = this._currentUser().id; return this._pantryState().items.filter((x) => x.user_id === me); },
    _pantryItem(id) {
      const me = this._currentUser().id;
      const it = this._pantryState().items.find((x) => x.id === Number(id) && x.user_id === me);
      if (!it) fail(404, 'That pantry item was not found.');
      return it;
    },
    _pantryView(it) {
      let foodName = null;
      if (it.food_id != null) { const f = this._food(it.food_id); if (f && this._foodVisible(f)) foodName = f.name; }
      return { id: it.id, name: it.name, food_id: it.food_id, food_name: foodName, place: it.place, unit: it.unit || 'g', packs: it.packs, pack_g: it.pack_g,
        open_g: it.open_g, tare_g: it.tare_g, on_hand_g: P.onHand(it.packs, it.pack_g, it.open_g), best_before: it.best_before,
        barcode: it.barcode, link_app: it.link_app || null, link_id: it.link_id || null, home_id: null, home: null, weighed_at: it.weighed_at || null, photo: photoRef(it), created_at: it.created_at, updated_at: it.updated_at };
    },
    _pantrySorted() {
      return this._pantryMine().sort((a, b) => (PLACE_RANK[a.place] - PLACE_RANK[b.place]) || nocaseCompare(a.name, b.name) || (a.id - b.id));
    },
    _pantryAdd(fields, link = {}) {
      if (this._pantryMine().length >= MAX_ITEMS) fail(409, `The pantry holds at most ${MAX_ITEMS} items. Remove some first.`);
      const st = this._pantryState();
      const now = this._stamp();
      const it = { id: st.nextId++, user_id: this._currentUser().id, ...fields, link_app: link.app || null, link_id: link.id || null,
        created_at: now, updated_at: now };
      if (link.client_id && !st.items.some((x) => x.client_id === link.client_id)) it.client_id = link.client_id; // two devices that clear one list make one item (icloud_kitchen.js)
      st.items.push(it);
      return it;
    },
    // Twin of pantry.use_stock.
    _pantryUse(lines, itemId = null) {
      const rows = this._pantrySorted().filter((r) => itemId == null || r.id === itemId);
      const byId = new Map(rows.map((r) => [r.id, r]));
      const used = new Map();
      const missing = [], short = [];
      const unknown = new Map();
      const now = this._stamp();
      for (const [foodId, grams] of lines) {
        const mine = rows.filter((r) => r.food_id === foodId && (r.unit || 'g') === 'g');
        for (const other of rows.filter((r) => r.food_id === foodId && (r.unit || 'g') !== 'g')) { // counted in ml or pieces: left as it is
          if (!unknown.has(other.id)) unknown.set(other.id, { id: other.id, name: other.name });
        }
        if (!mine.length) { if (!missing.includes(foodId) && !rows.some((r) => r.food_id === foodId)) missing.push(foodId); continue; }
        const result = P.take(mine, grams);
        for (const ch of result.changes) {
          const row = byId.get(ch.id);
          row.packs = ch.packs; row.open_g = ch.open_g; row.updated_at = now;
          if (!used.has(row.id)) used.set(row.id, { id: row.id, name: row.name, food_id: foodId, grams: 0 });
          const slot = used.get(row.id);
          slot.grams = ((P.tenths(slot.grams) || 0) + (P.tenths(ch.taken) || 0)) / 10;
        }
        for (const id of result.unknown) if (!unknown.has(id)) unknown.set(id, { id, name: byId.get(id).name });
        if (result.short_g) short.push({ food_id: foodId, grams: result.short_g });
      }
      for (const slot of used.values()) { const row = byId.get(slot.id); slot.on_hand_g = P.onHand(row.packs, row.pack_g, row.open_g); }
      return { used: [...used.values()], missing, unknown: [...unknown.values()], short, grocy: null }; // the demo has no Grocy
    },
    // Twins of pantry._give_back, take_for_entry and follow_entry: what a log entry took is remembered by its client_id.
    _pantryGiveBack(clientId) {
      const st = this._pantryState();
      const key = `${this._currentUser().id}:${clientId}`;
      const changes = st.takes && st.takes[key];
      if (!changes) return null;
      for (const ch of changes) {
        const it = this._pantryMine().find((x) => x.id === ch.id);
        if (it) Object.assign(it, P.putBack(it, ch.grams), { updated_at: this._stamp() });
      }
      delete st.takes[key];
      return changes.map((c) => c.id);
    },
    _pantryTakeFor(clientId, foodId, grams, itemId = null) {
      this._pantryGiveBack(clientId);
      const out = this._pantryUse([[foodId, grams]], itemId);
      const st = this._pantryState();
      if (out.used.length) (st.takes = st.takes || {})[`${this._currentUser().id}:${clientId}`] = out.used.map((u) => ({ id: u.id, grams: u.grams }));
      return out;
    },
    _pantryFollow(clientId, foodId = null, grams = null) {
      if (!clientId || !this._pantry) return;
      const items = this._pantryGiveBack(clientId);
      if (!items || foodId == null || !grams || grams > MAX_GRAMS) return;
      const only = items.length === 1 && this._pantryMine().some((x) => x.id === items[0] && x.food_id === foodId) ? items[0] : null;
      this._pantryTakeFor(clientId, foodId, grams, only);
    },
  });

  // ---- the routes on this page or phone ----
  const local = {
    list() { return { items: this._pantrySorted().map((it) => this._pantryView(it)), household: null, photos_wanted: 0 }; }, // the demo has no household
    add({ body }) {
      const fields = itemBody(body);
      const cid = body.client_id ? body.client_id.toLowerCase() : null;
      this._phoneKnown('pantry', cid);
      if (fields.food_id != null) this._foodOr404(fields.food_id);
      noHome(body);
      const it = this._pantryAdd(fields);
      this._phoneNote('pantry', cid, it.id);
      return this._pantryView(it);
    },
    use({ body }) {
      const b = useBody(body);
      noHome(b);
      if (b.entry != null) return this._pantryTakeFor(b.entry, b.items[0].food_id, b.items[0].grams, b.items[0].item_id ?? null);
      const out = this._pantryUse(b.items.filter((it) => it.item_id == null).map((it) => [it.food_id, it.grams]));
      for (const it of b.items.filter((x) => x.item_id != null)) {
        const one = this._pantryUse([[it.food_id, it.grams]], it.item_id);
        for (const k of ['used', 'missing', 'unknown', 'short']) out[k].push(...one[k]);
      }
      return out;
    },
    // Links to the person's own Grocy and Tandoor go from the server (app/pantry_links.py): the demo, and the iPhone app with no
    // server, answer as a server whose admin has not allowed them.
    links() {
      this._currentUser();
      return { enabled: false, can_use: false, private_hosts: false, apps: [], links: [] };
    },
    link() { this._currentUser(); fail(404, 'Not Found'); },
    item({ method, id, body }) {
      if (method === 'PUT') {
        const fields = itemBody(body); // the body is checked before the item is looked up, as FastAPI does
        const it = this._pantryItem(id);
        if (fields.food_id != null) this._foodOr404(fields.food_id);
        noHome(body);
        if (body.weighed || fields.packs !== it.packs || fields.open_g !== it.open_g) it.counted_at = this._stamp(); // the person says how much there is (icloud_kitchen.js)
        Object.assign(it, fields, { updated_at: this._stamp() }, body.weighed ? { weighed_at: this._stamp() } : {});
        return this._pantryView(it);
      }
      if (method === 'DELETE') {
        const it = this._pantryItem(id);
        const st = this._pantryState();
        st.items.splice(st.items.indexOf(it), 1);
        return null;
      }
      return fail(405, 'Method Not Allowed');
    },
    // Photos (app/pantry_photos.py): a page asks for them by id, a few at a time.
    photos({ qp }) {
      const ids = photoIds(qp('ids'));
      return { photos: Object.fromEntries(this._pantryMine().filter((it) => it.photo && ids.includes(it.photo.sha)).map((it) => [it.photo.sha, it.photo.jpeg])) };
    },
    photoFoods() {
      const out = new Map();
      for (const it of this._pantryMine()) {
        const f = it.photo && it.food_id != null && !out.has(it.food_id) ? this._food(it.food_id) : null;
        if (f) out.set(f.id, { food_id: f.id, name: f.name, photo: it.photo.sha });
      }
      return { foods: [...out.values()].sort((a, b) => a.food_id - b.food_id) };
    },
    photoFind() { this._currentUser(); return { found: 0, more: false, wait: 0 }; },
    photo({ method, id, body }) {
      if (!['PUT', 'DELETE'].includes(method)) fail(405, 'Method Not Allowed');
      let it = null;
      const found = () => { it = this._pantryItem(id); };
      const photo = method === 'PUT' ? M.photoBody(body, MAX_PHOTO_BYTES, found) : found();
      if (photo) it.photo = photo; else delete it.photo;
      return { photo: photoRef(it) };
    },
  };
  function photoIds(text) {
    if (!/^[0-9a-f]+(,[0-9a-f]+)*$/.test(text || '')) fail(400, "ids: String should match pattern '^[0-9a-f]+(,[0-9a-f]+)*$'");
    return text.split(',').slice(0, 16);
  }
  function useBody(body) {
    const c = new Check(body);
    c.models('items', (ic) => {
      ic.num('food_id', { int: true, ge: 1, maxId: true, required: true, nullable: false });
      ic.num('grams', { gt: 0, le: MAX_GRAMS, required: true, nullable: false });
      ic.num('item_id', { int: true, ge: 1, maxId: true });
      for (const k of Object.keys(ic.body)) if (!['food_id', 'grams', 'item_id'].includes(k)) ic.err(k, 'Extra inputs are not permitted');
    }, { minLength: 1 });
    c.num('home_id', { int: true, ge: 1, maxId: true }); // the location to take from, in a household (the demo has none)
    M.checkClientId(c, 'entry');
    for (const k of Object.keys(c.body)) if (!['items', 'home_id', 'entry'].includes(k)) c.err(k, 'Extra inputs are not permitted');
    const b = c.done();
    if (b.entry != null && b.items.length !== 1) M.failFields(['an entry is one food']);
    if (b.items.length > MAX_USE) fail(400, `items: List should have at most ${MAX_USE} items after validation, not ${b.items.length}`);
    return b;
  }

  // ---- the iPhone app paired both ways: the server's pantry, through its gateway (app/app_gateway.py) ----
  // While the server offers it (`services.pantry` of GET /push/v1/about), the phone's pantry is the server's, so the phone and the
  // web app never show two lists. The phone's own items, kept from before it was paired, are sent there once and then removed
  // here. Rows keep the server's ids. Food ids differ between the phone and the server, so a food is named by its name: the
  // server's `food_name` finds the food here (js/mock/server_api.js foodHere), and a food here is found on the server by its exact
  // name and brand (GET /api/foods). A food that cannot be found keeps the item, without its food. Grocy and Tandoor are used
  // from the phone; their address and key are set up in the web app only (`setup_here: false`), so no key moves.
  const DEVICE = !!(KH.flags && KH.flags.DEVICE === true);
  const UNREACHABLE = 'Your server cannot be reached right now. Try again when this device is online.';
  const isDict = (v) => v != null && typeof v === 'object' && !Array.isArray(v);
  const onServerIds = new Map(); // a food id here → the server's, learned while the page is open
  const hereIds = new Map(); // the server's food id → the one here
  async function serverHas(what) {
    const S = M.serverApi;
    if (!S) return false;
    const k = await S.check();
    return k.state === 'both' && !!k.about && k.about[what] === true;
  }
  // Whether the pantry or the meal prep is the server's now. When the server cannot be reached, the phone's own (empty) one is not the
  // answer: `_kitchenAt` remembers that server, so the screen says what is wrong instead of "Your pantry is empty".
  async function onServersKitchen(api, what) {
    if (await serverHas(what)) {
      const { server: host } = await M.serverApi.check();
      if (host && api._kitchenAt !== host) { api._kitchenAt = host; if (M.onWrite) M.onWrite(api, 'PUT', '/api/device/kitchen'); }
      return true;
    }
    if (!M.serverApi || !api._kitchenAt) return false;
    const k = await M.serverApi.check();
    if ((k.state === 'offline' || k.state === 'error') && k.server === api._kitchenAt) fail(503, UNREACHABLE);
    if (k.state === 'not_paired') { delete api._kitchenAt; if (M.onWrite) M.onWrite(api, 'PUT', '/api/device/kitchen'); }
    return false;
  }
  async function viaServer(method, path, body) {
    const S = M.serverApi;
    const res = await S.call(method, path, body === undefined ? {} : { body });
    if (res.offline || res.error) fail(503, UNREACHABLE);
    if (res.status >= 400) S.failWith(res);
    return res;
  }
  function here(api, serverId, name) {
    if (serverId == null) return null;
    if (hereIds.has(serverId)) return hereIds.get(serverId);
    const id = M.serverApi.foodHere(api, name);
    if (id != null) { hereIds.set(serverId, id); onServerIds.set(id, serverId); }
    return id;
  }
  async function onServer(api, id) {
    if (id == null) return null;
    if (id < 0) return -id; // a food of the server that is not on this phone (js/mock/server_kitchen.js)
    if (onServerIds.has(id)) return onServerIds.get(id);
    const food = api._food(id);
    if (!food) return null;
    const res = await viaServer('GET', `/api/foods?q=${encodeURIComponent(food.name.slice(0, 100))}&limit=50`);
    const foods = isDict(res.json) && Array.isArray(res.json.foods) ? res.json.foods : [];
    const same = foods.filter((f) => isDict(f) && f.name === food.name && (f.brand || null) === (food.brand || null));
    if (same.length !== 1) return null;
    onServerIds.set(id, same[0].id);
    hereIds.set(same[0].id, id);
    return same[0].id;
  }
  if (DEVICE) M.phoneServer = { has: serverHas, uses: onServersKitchen, via: viaServer, here, onServer }; // js/mock/server_kitchen.js
  function shown(api, item) {
    if (!isDict(item)) return item;
    return { ...item, food_id: here(api, item.food_id, item.food_name) };
  }
  async function forServer(api, body) {
    if (isDict(body) && 'weighed' in body && !(await serverHas('pantryTakes'))) { body = { ...body }; delete body.weighed; } // a server before 0.34
    if (!isDict(body) || body.food_id == null) return body;
    return { ...body, food_id: await onServer(api, body.food_id) };
  }
  // The phone's own items, once: sent to the server, then removed here.
  // Each goes with its `client_id` (app/phone_rows.py), so two devices that shared it through iCloud, or a phone whose answer was lost, do
  // not add it twice. A server from before that cannot tell, so there an item iCloud knows is left out when the server has it by name.
  async function sendOwn(api) {
    const mine = api._pantryMine();
    if (!mine.length) return;
    const once = await serverHas('shopping');
    const shared = once ? null : (api._icloudSync && api._icloudSync.rows && api._icloudSync.rows.pantry) || {};
    const have = once ? null : new Set((((await viaServer('GET', '/api/pantry')).json || {}).items || []).map((x) => `${x.name.toLowerCase()} ${x.place}`));
    if (M.icloudKitchen) M.icloudKitchen.handedOver(api); // given to the server, not deleted
    const places = await serverHas('household') ? await KH.homePlace.mine() : null; // several locations: the one the phone is at
    for (const it of [...mine]) {
      const body = await forServer(api, { name: it.name, food_id: it.food_id, place: it.place, unit: it.unit || 'g', packs: it.packs, pack_g: it.pack_g,
        open_g: it.open_g, tare_g: it.tare_g, best_before: it.best_before, barcode: it.barcode, ...(once ? { client_id: it.client_id || (it.client_id = M.newClientId()) } : {}), ...(places ? { home_id: places.home } : {}) });
      let made = null;
      try {
        if (once || !shared[it.client_id] || !have.has(`${it.name.toLowerCase()} ${it.place}`)) made = (await viaServer('POST', '/api/pantry', body)).json;
      } catch (e) { if (!e || e.status !== 409 || !e.extra || e.extra.reason !== 'already_here') throw e; }
      if (it.photo && isDict(made) && await serverHas('pantryPhotos')) await viaServer('PUT', `/api/pantry/${Number(made.id)}/photo`, { jpeg: it.photo.jpeg });
      const st = api._pantryState();
      st.items.splice(st.items.indexOf(it), 1);
      if (M.onWrite) M.onWrite(api, 'POST', '/api/pantry');
    }
  }
  const server = {
    async list({ qp }) {
      await sendOwn(this);
      const homes = await serverHas('household'); // an older server, and an older app, know no homes from here
      const home = homes && /^\d{1,18}$/.test(qp('home_id') || '') ? qp('home_id') : null;
      const res = await viaServer('GET', home ? `/api/pantry?home_id=${home}` : '/api/pantry');
      const items = isDict(res.json) && Array.isArray(res.json.items) ? res.json.items : [];
      return { items: items.map((it) => shown(this, it)), household: homes ? res.json.household ?? null : null, photos_wanted: Number(res.json && res.json.photos_wanted) || 0 };
    },
    async add({ body }) {
      itemBody(body); // checked here first, so a mistake reads the same with or without the server
      return shown(this, (await viaServer('POST', '/api/pantry', await forServer(this, body))).json);
    },
    async use({ body }) {
      const b = useBody(body);
      const lines = [];
      const missingHere = [];
      const takes = await serverHas('pantryTakes');
      for (const it of b.items) {
        const id = await onServer(this, it.food_id);
        if (id == null) { if (!missingHere.includes(it.food_id)) missingHere.push(it.food_id); } else lines.push({ food_id: id, grams: it.grams, ...(it.item_id != null && takes ? { item_id: it.item_id } : {}) });
      }
      if (!lines.length) return { used: [], missing: missingHere, unknown: [], short: [], grocy: null };
      const json = (await viaServer('POST', '/api/pantry/use', { items: lines, ...(b.home_id != null && await serverHas('locations') ? { home_id: b.home_id } : {}), ...(b.entry != null && takes ? { entry: b.entry } : {}) })).json;
      const back = (id) => (hereIds.has(id) ? hereIds.get(id) : id);
      return { ...json, used: (json.used || []).map((u) => ({ ...u, food_id: back(u.food_id) })),
        missing: [...(json.missing || []).map(back), ...missingHere], short: (json.short || []).map((s) => ({ ...s, food_id: back(s.food_id) })) };
    },
    async links() {
      if (!(await serverHas('pantryLinks'))) return local.links.call(this);
      return { ...(await viaServer('GET', '/api/pantry/links')).json, setup_here: false };
    },
    async link({ method, path }) {
      const tail = path.replace(/^\/api\/pantry\/links/, '').split('?')[0];
      const allowed = method === 'POST' && ['/grocy/import', '/tandoor/on-hand', '/grocy/test', '/tandoor/test'].includes(tail);
      if (!allowed) fail(404, 'Set up Grocy and Tandoor in your server\'s web app.');
      return (await viaServer('POST', `/api/pantry/links${tail}`)).json;
    },
    async item({ method, id, body }) {
      if (method === 'PUT') {
        itemBody(body);
        return shown(this, (await viaServer('PUT', `/api/pantry/${Number(id)}`, await forServer(this, body))).json);
      }
      if (method === 'DELETE') { await viaServer('DELETE', `/api/pantry/${Number(id)}`); return null; }
      return fail(405, 'Method Not Allowed');
    },
    // A server from before photos (services.pantry_photos) has none, and its items name none, so the screens offer none.
    async photos({ qp }) {
      const ids = photoIds(qp('ids'));
      return (await serverHas('pantryPhotos')) ? (await viaServer('GET', `/api/pantry/photos?ids=${ids.join(',')}`)).json : { photos: {} };
    },
    async photoFoods() {
      const res = (await serverHas('pantryPhotos')) ? (await viaServer('GET', '/api/pantry/photos/foods')).json : null;
      const foods = isDict(res) && Array.isArray(res.foods) ? res.foods.filter(isDict) : [];
      return { foods: foods.map((f) => ({ ...f, food_id: here(this, f.food_id, f.name) })).filter((f) => f.food_id != null) };
    },
    async photoFind({ body }) {
      const none = { found: 0, more: false, wait: 0 };
      if (!(await serverHas('pantryPhotos'))) return none;
      const mine = isDict(body) && body.food_id != null ? await onServer(this, body.food_id) : null;
      if (isDict(body) && body.food_id != null && mine == null) return none;
      return (await viaServer('POST', '/api/pantry/photos/find', mine != null ? { food_id: mine } : {})).json;
    },
    async photo({ method, id, body }) {
      if (!['PUT', 'DELETE'].includes(method)) fail(405, 'Method Not Allowed');
      if (!(await serverHas('pantryPhotos'))) fail(404, 'Your server needs an update before it can keep photos.');
      return (await viaServer(method, `/api/pantry/${Number(id)}/photo`, method === 'PUT' ? body : undefined)).json;
    },
  };
  // The demo, and the iPhone app with no server: the routes here. Paired both ways with a server that has the pantry: its routes.
  const either = (name) => function (args) {
    if (!DEVICE) return local[name].call(this, args);
    return onServersKitchen(this, 'pantry').then((yes) => (yes ? server[name] : local[name]).call(this, args));
  };

  route('GET', '/api/pantry', either('list'));
  route('POST', '/api/pantry', either('add'));
  route('POST', '/api/pantry/use', either('use'));
  route('GET', '/api/pantry/links', either('links'));
  route('*', /^\/api\/pantry\/links\/.+$/, either('link'));
  route('GET', '/api/pantry/photos', either('photos'));
  route('GET', '/api/pantry/photos/foods', either('photoFoods'));
  route('POST', '/api/pantry/photos/find', either('photoFind'));
  route('*', '/api/pantry/{id}/photo', either('photo'));
  route('*', '/api/pantry/{id}', either('item'));
  // Recipes from a recipe app (app/recipe_apps.py, design note 42). The demo, and the iPhone app with no server or with a server
  // that does not offer them (`services.recipe_apps` of GET /push/v1/about), answer as the server does with the switch off, so Make
  // it shows no "Bring in a recipe" button. Paired both ways with a server that offers them, the apps, the list and the search are
  // the server's. A recipe comes as the server's draft, whose foods are the server's, with ids that differ here. So the phone keeps
  // the recipe's name, servings, steps and each line's words, amount and unit, and matches every line again with its own foods,
  // as for a recipe page the server read (js/mock/lists.js). No food id of the server is kept: saving (POST /api/meals on this
  // phone) links only this phone's foods, and a line with no food here is left for the person to search. The links themselves are
  // set up in the server's web app, so no key moves.
  const RECIPE_APPS = { mealie: 'Mealie', tandoor: 'Tandoor', kitchenowl: 'KitchenOwl', grocy: 'Grocy' };
  const RECIPE_ID = /^[A-Za-z0-9_-]{1,100}$/;
  const PHONE_HELP = 'To bring in recipes, link your Mealie, KitchenOwl, Tandoor or Grocy in your server\'s web app.';
  const recipeAppsOff = () => ({ enabled: false, apps: [], help: null });
  const str = (v, max) => (typeof v === 'string' ? v.slice(0, max) : null);
  const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
  const own = (o, k) => typeof k === 'string' && Object.prototype.hasOwnProperty.call(o, k);
  route('GET', '/api/recipe-apps', function () {
    this._currentUser();
    if (!DEVICE) return recipeAppsOff();
    return serverHas('recipeApps').then(async (yes) => {
      if (!yes) return recipeAppsOff();
      const res = await M.serverApi.call('GET', '/api/recipe-apps');
      const json = res.status === 200 && isDict(res.json) ? res.json : null;
      if (!json || json.enabled !== true || !Array.isArray(json.apps)) return recipeAppsOff(); // offline too: Make it asks each time
      const apps = json.apps.filter((a) => isDict(a) && own(RECIPE_APPS, a.id)).map((a) => ({ id: a.id, name: RECIPE_APPS[a.id], link: str(a.link, 20) }));
      return { enabled: true, apps, help: apps.length ? null : PHONE_HELP };
    });
  });
  route('GET', /^\/api\/recipe-apps\/([^/]+)\/recipes(?:\/([^/]+))?$/, function ({ ids, qp }) {
    this._currentUser();
    const [app, rid] = ids;
    if (!DEVICE || !own(RECIPE_APPS, app) || (rid !== undefined && !RECIPE_ID.test(rid))) fail(404, 'Not Found');
    return serverHas('recipeApps').then(async (yes) => {
      if (!yes) fail(404, 'Not Found');
      if (rid === undefined) {
        const q = (qp('q') || '').slice(0, 100);
        return (await viaServer('GET', `/api/recipe-apps/${app}/recipes?q=${encodeURIComponent(q)}`)).json;
      }
      const d = (await viaServer('GET', `/api/recipe-apps/${app}/recipes/${rid}`)).json;
      if (!isDict(d) || !Array.isArray(d.lines)) fail(502, 'Your server gave an answer the app could not read.');
      const lines = d.lines.filter(isDict).map((l) => ({ text: str(l.text, 500) || '', amount: num(l.amount), unit: str(l.unit, 20),
        food_text: str(l.food_text, 500) || '', note: str(l.note, 500) }));
      const recipe = { name: str(d.name, 200), servings_made: num(d.servings_made), steps: Array.isArray(d.steps) ? d.steps.filter((x) => typeof x === 'string') : [],
        steps_cut: !!d.steps_cut, lines_cut: !!d.lines_cut };
      return { ...this._importDraftOfLines(recipe, lines, null), app, app_name: RECIPE_APPS[app] };
    });
  });
  route('*', /^\/api\/recipe-apps(?:\/.*)?$/, function () { this._currentUser(); fail(404, 'Not Found'); });
})();
