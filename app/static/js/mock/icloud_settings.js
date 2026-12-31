/* Kidney Diet Log — device mode only: the person's settings for iCloud sync (design note 58, js/mock/icloud_sync.js).

   One record, "settings", holds them all: { set: { <key>: { v, at } } }. `v` is null for "as the app comes"; `at` is when a
   device saw the change ('' for what a device already had when it joined). Each setting is merged on its own and the last
   change wins, so there is no card to answer: changing the theme on one device and the units on the other keeps both.

   A key names what it is on every device: "user.units.weight", "like:<food>", "repeat:<food>", "again:<saved meal>",
   "hide:<learned meal>". Foods and meals are named by what they are, never by this device's own numbers.

   What stays on each device: keys and passwords; the server's address; the app lock; and health information, which Apple bars from
   iCloud: the profile, targets, the weight alarm, the blood pressure goal, the carbs that treat a low and
   "No grapefruit", which tells of a medicine. KEYS is the whole list;
   the app holds the same one (CloudRules.swift) and refuses a record with anything else.

   Exposes KH.mock.icloudSettings = { KEYS, PREFIXES, known, gather, merge, record, waiting, unsent, sent, blank }.  No DOM. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  if (!KH.flags || KH.flags.DEVICE !== true || !M || !M.serverChanges) return;

  const isDict = (v) => v != null && typeof v === 'object' && !Array.isArray(v);
  const copy = (v) => (v === undefined ? null : JSON.parse(JSON.stringify(v)));
  const uidOf = (api) => { try { return api._currentUser().id; } catch (e) { return 1; } };
  const mineOf = (api) => { const u = api._settingsState().users; const id = uidOf(api); return u[id] || (u[id] = {}); };
  const local = {
    get(key) { try { return localStorage.getItem(key); } catch (e) { return null; } },
    set(key, v) { try { if (v === null) localStorage.removeItem(key); else localStorage.setItem(key, v); } catch (e) { /* storage unavailable */ } },
  };
  // Equal whatever the order of an object's fields.
  function text(v) {
    if (Array.isArray(v)) return `[${v.map(text).join(',')}]`;
    if (isDict(v)) return `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${text(v[k])}`).join(',')}}`;
    return JSON.stringify(v === undefined ? null : v);
  }

  // ---- single settings: get answers null when it is as the app comes, set takes null for that ----
  function whole(key) { // a setting of js/engine/settings.js, checked as the server checks it
    const def = KH.settings.BY_KEY[key];
    return {
      get: (api) => { const v = mineOf(api)[key]; return v === undefined || text(v) === text(def.default) ? null : v; },
      set: (api, v) => {
        if (v === null) { delete mineOf(api)[key]; return true; }
        const r = KH.settings.validate(def, v);
        if (r.error) return false;
        mineOf(api)[key] = r.value;
        return true;
      },
    };
  }
  function parts(names, { read, write, defaults }) { // some fields of an object, as one setting
    const one = names.length === 1;
    const standard = () => { const d = defaults(); return one ? d[names[0]] : Object.fromEntries(names.map((n) => [n, d[n]])); };
    return {
      get: (api) => {
        const all = { ...defaults(), ...(read(api) || {}) };
        const v = one ? all[names[0]] : Object.fromEntries(names.map((n) => [n, all[n]]));
        return text(v) === text(standard()) ? null : v;
      },
      set: (api, value) => {
        const v = value === null ? standard() : value;
        if (!one && !isDict(v)) return false;
        const fields = Object.fromEntries(names.map((n) => [n, copy(one ? v : v[n])]));
        return write(api, { ...defaults(), ...(read(api) || {}), ...fields });
      },
    };
  }
  const checked = (key, put) => (api, next) => {
    const r = KH.settings.validate(KH.settings.BY_KEY[key], next);
    if (r.error) return false;
    put(api, r.value);
    return true;
  };
  const guidance = (...names) => parts(names, { defaults: () => KH.settings.BY_KEY.guidance.default, read: (api) => mineOf(api).guidance,
    write: checked('guidance', (api, v) => { mineOf(api).guidance = v; }) });
  const ai = (name, ok = () => true) => {
    const p = parts([name], { defaults: () => KH.settings.BY_KEY.ai.default, read: (api) => api._aiPrefs,
      write: checked('ai', (api, v) => { api._aiPrefs = v; }) });
    return { get: (api) => { const v = p.get(api); return v !== null && !ok(v) ? null : v; }, set: (api, v) => (v === null || ok(v)) && p.set(api, v) };
  };
  const profile = (name, standard, ok) => ({
    get: (api) => { const v = api._profile[name]; return v == null || v === standard ? null : v; },
    set: (api, v) => { if (v !== null && !ok(v)) return false; api._profile[name] = v === null ? standard : v; return true; },
  });
  const page = (key, values) => ({ // kept by the page itself, outside the log
    page: true,
    get: () => { const v = local.get(key); return values.includes(v) ? v : null; },
    set: (api, v) => { if (v !== null && !values.includes(v)) return false; local.set(key, v); return true; },
  });
  const CARD_ID = /^[a-z0-9-]{1,64}$/;
  const layout = (name) => ({
    page: true,
    get: () => { if (!KH.layout || !KH.layout.ready()) return undefined; const v = KH.layout.read(name); return v && (v.order.length || v.hidden.length) ? { order: v.order, hidden: v.hidden } : null; },
    set: (api, v) => {
      const ids = (x) => Array.isArray(x) && x.length <= 60 && x.every((i) => typeof i === 'string' && CARD_ID.test(i));
      if (v !== null && !(isDict(v) && ids(v.order) && ids(v.hidden))) return false;
      if (!KH.layout || !KH.layout.ready()) return false;
      KH.layout.put(name, v === null ? { order: [], hidden: [] } : { order: v.order, hidden: v.hidden });
      return true;
    },
  });
  const THEME = page('kdl-theme', ['light', 'dark']);

  const KEYS = {
    'user.units.weight': whole('user.units.weight'),
    'user.units.height': whole('user.units.height'),
    'user.units.labs': whole('user.units.labs'),
    'ui.sugar_unit': page('kh.glucoseUnit', ['mmol']),
    'ui.theme': { page: true, get: THEME.get, set: (api, v) => { if (!THEME.set(api, v)) return false; if (KH.theme && KH.theme.apply) KH.theme.apply(v || 'auto'); return true; } },
    'ui.read_aloud': page('kh.ask.readAloud', ['1']),
    'ui.layout.today': layout('today'),
    'food.scan_prefer_camera': whole('food.scan_prefer_camera'),
    'food.off_consent': whole('food.off_consent'),
    'guidance.enabled': guidance('enabled'),
    'guidance.carb_tolerance_g': guidance('carb_tolerance_g'),
    'guidance.show_plan_builder': guidance('show_plan_builder'),
    'guidance.show_insights': guidance('show_insights'),
    'guidance.ai_enrich': guidance('ai_enrich'),
    'guidance.learn_from_log': guidance('learn_from_log'),
    'guidance.groups': guidance('exclude_categories', 'like_categories', 'less_categories'), // one group can be in only one of them
    'guidance.eating_pattern': guidance('eating_pattern'),
    'guidance.spice': guidance('spice'),
    'guidance.acid': guidance('acid'),
    'guidance.plan_repeat_meals': guidance('plan_repeat_meals'),
    'guidance.plan_snack': guidance('plan_snack'),
    'ai.opt_in': ai('opt_in'),
    'ai.provider': ai('provider', (v) => v === 'auto' || v === 'own'), // a shared one is a server's
    'ai.share_age_sex': ai('share_age_sex'),
    'ai.preferences': ai('preferences'),
    'ai.trust': ai('trust'),
    'ai.device': {
      get: (api) => { const c = { device_only: false, no_device: false, ...(api._aiPhone || {}) }; return c.device_only || c.no_device ? { device_only: !!c.device_only, no_device: !!c.no_device } : null; },
      set: (api, v) => {
        if (v !== null && !(isDict(v) && typeof v.device_only === 'boolean' && typeof v.no_device === 'boolean')) return false;
        api._aiPhone = { ...(api._aiPhone || {}), device_only: !!(v && v.device_only), no_device: !!(v && v.no_device) };
        return true;
      },
    },
    'profile.name': profile('name', '', (v) => typeof v === 'string' && v.length <= 100),
    'profile.week_start': profile('week_start', 'monday', (v) => v === 'monday' || v === 'sunday'),
    'profile.warn_fraction': profile('warn_fraction', 0.8, (v) => typeof v === 'number' && v > 0 && v <= 1),
    'profile.about_tolerance_pct': profile('about_tolerance_pct', 0, (v) => Number.isInteger(v) && v >= 0 && v <= KH.rules.ABOUT_TOLERANCE_MAX_PCT),
  };

  // ---- marks on a food or a saved meal, one key each ----
  const PREFIXES = ['like:', 'repeat:', 'again:', 'hide:', 'check:'];
  const PREFERENCES = ['like', 'less', 'not_for_me', 'neutral'];
  const MAX_KEY = 1000;
  function foodName(ctx, food) {
    if (!food) return null;
    if (food.source === 'builtin') return food.fdc_id != null ? `b${food.fdc_id}` : `n${food.name}`;
    if (food.source === 'usda' && food.fdc_id != null) return `u${food.fdc_id}`;
    if (food.source === 'off' && food.gtin) return `o${food.gtin}`;
    for (const [cid, f] of ctx.idx.food) if (f === food) return `c${cid}`;
    return null;
  }
  // Built once a gather: a person may have hundreds of marks.
  function names(ctx) {
    const byId = new Map(); const byName = new Map();
    const own = new Map([...ctx.idx.food].map(([cid, f]) => [f, cid]));
    for (const f of ctx.api._foods) {
      if (f.hidden) continue;
      const n = own.has(f) && f.source === 'custom' ? `c${own.get(f)}` : f.source === 'custom' ? null : foodName(ctx, f);
      if (!n) continue;
      byId.set(f.id, n);
      if (!byName.has(n)) byName.set(n, f.id);
    }
    const mealId = new Map([...ctx.idx.meal].map(([cid, m]) => [m.id, cid]));
    const mealName = new Map([...ctx.idx.meal].map(([cid, m]) => [cid, m.id]));
    return { byId, byName, mealId, mealName };
  }
  const learned = (key) => { const m = /^(breakfast|lunch|dinner|snack):(.+)$/.exec(key); return m && { meal: m[1], items: m[2].split(',').map((x) => x.split('x')) }; };
  function hideKey(N, key) { // "lunch:12x4,31x2" by this device's ids → by the foods' own names
    const k = learned(key);
    if (!k) return null;
    const items = k.items.map(([id, n]) => [N.byId.get(Number(id)), n]);
    return items.every(([f]) => f) ? `hide:${k.meal}:${JSON.stringify(items.map(([f, n]) => `${n}x${f}`).sort())}` : null;
  }
  function hideHere(N, name) { // and back; null while a food is not on this device
    const m = /^hide:(breakfast|lunch|dinner|snack):(.+)$/.exec(name);
    let list = null;
    try { list = JSON.parse(m[2]); } catch (e) { return null; }
    if (!Array.isArray(list) || !list.length) return null;
    const items = list.map((x) => { const p = /^(\d{1,6})x(.+)$/.exec(String(x)); return p ? [N.byName.get(p[2]), p[1]] : [undefined]; });
    if (items.some(([id]) => id === undefined)) return null;
    return `${m[1]}:${items.sort((a, b) => a[0] - b[0]).map(([id, n]) => `${id}x${n}`).join(',')}`;
  }
  const listOf = (api, field) => { const g = mineOf(api).guidance; return g && Array.isArray(g[field]) ? g[field] : []; };
  function setInList(api, field, item, on) {
    const now = listOf(api, field);
    if (now.includes(item) === on) return true;
    const next = { ...KH.settings.BY_KEY.guidance.default, ...(mineOf(api).guidance || {}), [field]: on ? [...now, item] : now.filter((x) => x !== item) };
    return checked('guidance', (a, v) => { mineOf(a).guidance = v; })(api, next);
  }
  function marksNow(ctx, N) {
    const { api } = ctx;
    const out = new Map();
    for (const [id, p] of api._foodPreferences()) { const n = N.byId.get(id); if (n) out.set(`like:${n}`, p.preference); }
    for (const id of listOf(api, 'repeat_ok_foods')) { const n = N.byId.get(id); if (n) out.set(`repeat:${n}`, true); }
    for (const id of listOf(api, 'repeat_ok_meals')) { const c = N.mealId.get(id); if (c) out.set(`again:${c}`, true); }
    for (const r of api._checkRows(api._currentUser().id)) if (r.mark !== null) out.set(`check:${r.gtin}`, r.mark); // Open Food Facts foods checked against the label
    for (const key of listOf(api, 'hidden_usual_meals')) { const k = hideKey(N, key); if (k && k.length <= MAX_KEY) out.set(k, true); }
    return out;
  }
  const isMark = (key) => PREFIXES.some((p) => key.startsWith(p)) && key.length <= MAX_KEY && !(key.startsWith('check:') && !/^check:\d{14}$/.test(key)) && !(key.startsWith('hide:') && !/^hide:(breakfast|lunch|dinner|snack):./.test(key));
  // This device's id behind a mark, or null while its food or meal is not here.
  function target(N, key) {
    if (key.startsWith('hide:')) return hideHere(N, key);
    const rest = key.slice(key.indexOf(':') + 1);
    if (key.startsWith('check:')) return rest; // by barcode, so the food need not be here yet
    const id = key.startsWith('again:') ? N.mealName.get(rest) : N.byName.get(rest);
    return id === undefined ? null : id;
  }
  function setMark(ctx, key, id, v, at) {
    const { api } = ctx;
    if (key.startsWith('like:')) {
      if (v === null) { api._foodPreferences().delete(id); return true; }
      if (!PREFERENCES.includes(v)) return false;
      try { api._storePreference(id, v, 'person'); return true; } catch (e) { return false; } // the list is full here
    }
    if (key.startsWith('check:')) {
      if (v !== null && !M.foodChecks.goodMark(v)) return false;
      api._keepCheck(api._currentUser().id, id, { mark: v, checked_at: at || new Date().toISOString() }); // when it was checked, so an older one never wins over a newer one on the server
      if (KH.foodSource) KH.foodSource.forget();
      return true;
    }
    const field = { repeat: 'repeat_ok_foods', again: 'repeat_ok_meals', hide: 'hidden_usual_meals' }[key.slice(0, key.indexOf(':'))];
    return setInList(api, field, id, v === true);
  }

  const known = (key) => Object.prototype.hasOwnProperty.call(KEYS, key) || isMark(key);
  const MARKER = 'kdl-icloud';
  const blank = () => ({ b: null, ok: null, set: {}, wait: {} });
  const digest = (set) => KH.rowVersions.digest(text(set));
  // All settings share one record of at most 200 KB (CloudRules.maxData), and a check on a food takes about 200 bytes. So the newest checks
  // go, up to half of that, and the rest stay on this device and its server. A check that is not in the record says nothing: only
  // `v: null` takes one back. Every device picks the same ones, so none of them sends the record back and forth.
  const MAX_CHECK_BYTES = 100 * 1024;
  function carried(set) {
    const out = {}; const marks = [];
    for (const [key, item] of Object.entries(set)) if (key.startsWith('check:')) marks.push([key, item]); else out[key] = item;
    marks.sort(([k1, a], [k2, b]) => (a.at === b.at ? (k1 < k2 ? -1 : 1) : a.at > b.at ? -1 : 1));
    let room = MAX_CHECK_BYTES;
    for (const [key, item] of marks) {
      room -= key.length + JSON.stringify(item).length + 4; // letters and digits only: one byte each
      if (room < 0) break;
      out[key] = item;
    }
    return out;
  }
  const after = (at) => { // later than the change it replaces, also when the other device's clock runs ahead
    const then = Date.parse(at || '');
    return new Date(Math.max(Date.now(), Number.isFinite(then) ? then + 1 : 0)).toISOString();
  };

  // Notes in st.settings what the person changed on this device since the last look.
  function gather(ctx) {
    const S = ctx.st.settings || (ctx.st.settings = blank());
    const { set, wait } = S;
    const N = names(ctx);
    const joined = S.b !== null;
    const note = (key, v) => {
      const have = set[key];
      if (!have) { if (v !== null) set[key] = { v: copy(v), at: joined ? after('') : '' }; } else if (text(have.v) !== text(v)) set[key] = { v: copy(v), at: after(have.at) };
    };
    // The page's own storage can be emptied by the system. That is no choice of the person, so what was known is put back.
    const lost = joined && local.get(MARKER) === null;
    for (const [key, k] of Object.entries(KEYS)) {
      const v = k.get(ctx.api);
      if (v === undefined) continue; // not known yet: the page is still starting
      if (k.page && lost && v === null) { if (set[key] && set[key].v !== null) k.set(ctx.api, copy(set[key].v)); } else note(key, v);
    }
    if (local.get(MARKER) === null) local.set(MARKER, '1');
    const marks = marksNow(ctx, N);
    for (const key of new Set([...marks.keys(), ...Object.keys(set).filter(isMark)])) {
      const id = target(N, key);
      if (id === null) continue; // its food is not on this device: what the other devices said stands
      if (wait[key]) { // it is now
        delete wait[key];
        if (setMark(ctx, key, id, set[key].v, set[key].at)) ctx.changed += 1;
        continue;
      }
      note(key, marks.has(key) ? marks.get(key) : null);
    }
    return N;
  }
  // Takes the record another device saved. Each setting: the later change; a tie goes to iCloud's, which every device sees.
  function merge(ctx, version, row) {
    const N = gather(ctx);
    const S = ctx.st.settings;
    const theirs = isDict(row.set) ? row.set : {};
    for (const [key, item] of Object.entries(theirs)) {
      if (!known(key) || !isDict(item) || !('v' in item) || typeof item.at !== 'string') continue;
      const have = S.set[key];
      if (have && have.at > item.at) continue;
      const v = copy(item.v);
      if (have && text(have.v) === text(v)) { have.at = item.at; continue; }
      if (isMark(key)) {
        const id = target(N, key);
        if (id === null) S.wait[key] = 1; else if (!setMark(ctx, key, id, v, item.at)) continue; else delete S.wait[key];
      } else if (!KEYS[key].set(ctx.api, v)) continue;
      S.set[key] = { v, at: item.at };
      ctx.changed += 1;
      ctx.settings = true;
    }
    S.b = version;
    // Nothing here that iCloud does not have: what is here now counts as sent.
    const news = Object.entries(carried(S.set)).some(([key, item]) => !isDict(theirs[key]) || text(theirs[key].v) !== text(item.v));
    S.ok = news ? null : digest(carried(S.set));
  }
  const unsent = (st) => !!st.settings && Object.keys(st.settings.set).length > 0 && digest(carried(st.settings.set)) !== st.settings.ok;
  const waiting = (ctx) => { gather(ctx); return unsent(ctx.st); };
  function record(ctx) { const S = ctx.st.settings; const set = carried(S.set); return { base: S.b, version: digest(set), row: { set } }; }
  // `b`: the version the next save is made on, null when iCloud has no such record. `ok`: the version of ours that iCloud has.
  function sent(ctx, b, ok = b) { Object.assign(ctx.st.settings, { b, ok }); }

  M.icloudSettings = { KEYS: Object.keys(KEYS), PREFIXES, known, gather, merge, record, waiting, unsent, sent, blank };
})();
