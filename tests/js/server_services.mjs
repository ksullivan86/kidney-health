#!/usr/bin/env node
// Device mode with a server, design note 39 steps 3 and 4: the page uses the person's server's food services and AI through the
// iPhone app's serverApi bridge (js/mock/server_api.js, foods.js, barcode.js, ai.js). A stand-in for the iPhone app answers the
// bridge like the app would, with a fake of the server's gateway (/push/v1/about and /push/v1/api/...), the phone's own food
// services and the iPhone's own AI. Checks: the two kinds of token, food lookups through the server and the fallback to the
// phone's own keys, that no key is sent, the AI's choice (server, then the iPhone, then none), that only an unreachable server
// or a 503/404 moves on, that a safety answer is never asked elsewhere, that lab text goes only to the lab routes, and that the
// server's food ids become the phone's. pytest (tests/test_server_services_phone.py) runs it. Exits 1 on any mismatch.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadDemo } from './demo_loader.mjs';
import { createFakeIndexedDB } from './fake_idb.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const FOODS = readFileSync(join(ROOT, 'data', 'foods.json'), 'utf8');
const CLONE_SRC = `(function clone(v) {
  if (v === null || typeof v !== 'object') return v;
  const tag = Object.prototype.toString.call(v);
  if (tag === '[object Map]') return new Map([...v].map(([k, x]) => [clone(k), clone(x)]));
  if (tag === '[object Set]') return new Set([...v].map(clone));
  if (Array.isArray(v)) return v.map(clone);
  const o = {}; for (const k of Object.keys(v)) o[k] = clone(v[k]); return o;
})`;
const D = new Date().toISOString().slice(0, 10);
const plain = (v) => JSON.parse(JSON.stringify(v));
let checks = 0;
const ok = (fn, label) => { checks += 1; try { fn(); } catch (e) { e.message = `${label}: ${e.message}`; throw e; } };
const fails = (promise, code, test = () => true) => assert.rejects(promise, (e) => e.status === code && test(e));

const usdaFood = (id) => ({ id, name: 'Diet Coke, from the server', brand: 'Coca-Cola', category: 'Beverages', source: 'usda', fdc_id: 1458203,
  serving_desc: '1 can (355 mL)', serving_g: 355, nutrients: { calories_kcal: 0, sodium_mg: 40, potassium_mg: null, fluid_ml: 355 },
  flags: ['counts_as_fluid'], kidney_notes: null, hidden: false, gtin: '00049000028911', source_url: 'https://fdc.nal.usda.gov/food-details/1458203',
  source_license: 'CC0-1.0', quality: [], additives: [], ingredients_text: null });
const offFood = (id) => ({ id, name: 'Nutella', brand: 'Ferrero', category: null, source: 'off', fdc_id: null, serving_desc: '100 g', serving_g: 100,
  nutrients: { calories_kcal: 539, sodium_mg: 43, potassium_mg: null }, flags: [], kidney_notes: null, hidden: false, gtin: '03017624010701',
  source_url: 'https://world.openfoodfacts.org/product/3017624010701', source_license: 'ODbL-1.0',
  quality: [{ code: 'crowd_sourced', message: 'x' }], additives: [], ingredients_text: 'sugar, palm oil' });
const routeView = (feature, available) => ({ feature, available, route: 'local', consent: { host: 'ai.home.lan', skip_preview: true } });
const serverStatus = (on) => ({
  enabled: true, opted_in: true, available: true, reason: null, message: null, provider: { label: 'Home AI', host: 'ai.home.lan' },
  consent: { text: { host: 'ai.home.lan', skip_preview: true }, photos: null, chat: null, labs: { host: 'ai.home.lan', skip_preview: true }, voice: null },
  routing: { mode: 'routed' }, policy_version: 'p1', daily_limit: 30, remaining_today: 29,
  routes: Object.fromEntries(['photos', 'meal_ideas', 'describe', 'chat', 'labs', 'recipes'].map((f) => [f, routeView(f, on.includes(f))])),
  features: { next_meal: on.includes('meal_ideas'), parse_meal: on.includes('describe'), label: on.includes('photos'), plate: on.includes('photos'),
    chat: on.includes('chat'), voice: on.includes('chat'), lab_report: on.includes('labs'), lab_report_text: on.includes('labs'),
    recipes: on.includes('recipes'), recipe_steps: false },
});

// The stand-in app and the fake gateway. `gw` maps "METHOD /path" (no query) to an answer or a function of the request; an answer
// 'offline' is a server that could not be reached. { http, json } is an answer with that status; anything else is a 200 with it.
async function page({ paired = true, gw = {}, phone = {} } = {}) {
  const db = createFakeIndexedDB();
  const KH = loadDemo({ navigator: { userAgent: 'node', onLine: true, storage: {} }, globals: { KDL_PREVIEW: true, KDL_DEVICE: true } });
  KH.mock.instance = new KH.mock.MockApi({ foodsData: JSON.parse(FOODS), seed: false });
  const api = KH.mock.instance;
  KH.mock.local._useIndexedDB(db.page(new KH.constructor.constructor(`return ${CLONE_SRC}`)()));
  await KH.mock.local.boot();
  const global = new KH.constructor.constructor('return globalThis')();
  const log = []; // every bridge request
  const own = { usda: true, off: false, aiAvailable: true, ai: null, ...phone };
  global.webkit = { messageHandlers: { bridge: { postMessage: async (req) => {
    log.push(plain(req));
    if (req.kind === 'serverInfo') return paired ? { ok: true, paired: true, server: 'food.example.org' } : { ok: true, paired: false };
    if (req.kind === 'serverApi') {
      if (!paired) return { error: 'not_paired' };
      const key = `${req.method} ${req.path.split('?')[0]}`;
      let a = gw[key];
      if (typeof a === 'function') a = a(req);
      if (a === undefined) return { ok: true, status: 404, json: '{"detail":"Not Found"}' };
      if (a === 'offline') return { error: 'offline', ...(phone.why ? { why: phone.why } : {}) };
      return { ok: true, status: a.http || 200, json: JSON.stringify(a.http || a.json ? a.json : a), ...(a.retryAfter ? { retryAfter: a.retryAfter } : {}) };
    }
    if (req.kind === 'services') return { ok: true, usda: own.usda, off: own.off, scan: false };
    if (req.kind === 'enableOff') { own.off = true; return { ok: true }; }
    if (req.kind === 'usdaSearch') return { ok: true, json: JSON.stringify({ foods: [{ fdcId: 1, description: 'PHONE SEARCH', dataType: 'Foundation', foodNutrients: [] }] }) };
    if (req.kind === 'usdaFood') return { error: 'offline', message: 'x' };
    if (req.kind === 'offProduct') return { error: 'not_found', message: 'x' };
    if (req.kind === 'aiStatus') return { ok: true, available: own.aiAvailable, reason: own.aiAvailable ? null : 'not_eligible' };
    if (req.kind === 'ai') return own.ai || { error: 'ai_failed', message: 'x' };
    return { error: 'bad_request' };
  } } } };
  const sent = (kind) => log.filter((r) => r.kind === kind);
  const gateway = (path) => log.filter((r) => r.kind === 'serverApi' && r.path.split('?')[0] === path);
  return { KH, api, log, own, sent, gateway };
}
const about = { json: { account: 'acct-1', api_version: 1, features: { sync: false, usda_search: true, barcodes: true, ai: { enabled: true } } } };

// 0. A server that cannot be reached: the app says why, and a report does not send a paired person off to pair again (2026-12-26).
{
  const report = (p) => p.api.request('POST', '/api/feedback', { screen: 'Add', happened: 'x' });
  const gone = { 'GET /push/v1/about': 'offline' };
  await fails(report(await page({ gw: gone, phone: { why: 'local_network' } })), 503, (e) => /does not let .* use your home network/.test(e.detail) && /turn on Local Network/.test(e.detail));
  await fails(report(await page({ gw: gone })), 503, (e) => /reached at food\.example\.org\. If it opens in this device's browser at another address, pair this app again/.test(e.detail) && /Local Network/.test(e.detail));
  await fails(report(await page({ gw: gone, phone: { why: 'no_internet' } })), 503, (e) => /not connected to a network/.test(e.detail) && !/Local Network/.test(e.detail));
  await fails(report(await page({ paired: false })), 503, (e) => /pair this iPhone/.test(e.detail));
  await fails(report(await page({ gw: { 'GET /push/v1/about': { http: 401, json: {} } } })), 503, (e) => /did not accept .* Pair this app again, both ways/.test(e.detail));
}

// 1. The two kinds of token, from GET /push/v1/about; and with no server, nothing is asked of one.
{
  const both = await page({ gw: { 'GET /push/v1/about': about } });
  const k = await both.KH.mock.serverApi.check();
  ok(() => assert.deepEqual([k.state, k.server, k.about.account, k.about.usda, k.about.barcode], ['both', 'food.example.org', 'acct-1', true, true]), 'both ways');
  const addOnly = await page({ gw: { 'GET /push/v1/about': { http: 401, json: { detail: 'Not authenticated' } } } });
  ok(() => assert.equal(addOnly.KH.mock.serverApi.status(), null), 'nothing known before it is asked');
  const kAdd = await addOnly.KH.mock.serverApi.check();
  ok(() => assert.equal(kAdd.state, 'add_only'), 'add only');
  const kOld = await (await page()).KH.mock.serverApi.check();
  ok(() => assert.equal(kOld.state, 'old_server'), 'a server without about');
  const kNone = await (await page({ paired: false })).KH.mock.serverApi.check();
  ok(() => assert.equal(kNone.state, 'not_paired'));
  const kOff = await (await page({ gw: { 'GET /push/v1/about': 'offline' } })).KH.mock.serverApi.check();
  ok(() => assert.equal(kOff.state, 'offline'));
  // the lenient reading: a flag at the top, or under features; one it does not mention is null
  const read = both.KH.mock.serverApi.readAbout;
  ok(() => assert.deepEqual(plain(read({ usda: false, ai: { routes: { describe: { available: true }, labs: false } } })),
    { account: null, version: null, sync: null, usda: false, barcode: null, ai: null, aiRoutes: { describe: true, labs: false }, aiServer: null,
      recipe: null, instacart: null, listSync: null, pantry: null, household: false, pantryTakes: null, locations: false, pantryPhotos: false, sharedMeals: false, shopping: false, pantryLinks: null, kitchen: null, peptides: false, offSend: false, recipeApps: null, changes: null, name: '', admin: false, careTeam: null }));
  // the server's AI switch on its own, apart from "on for this person" (owner, 2026-12-20)
  const notYet = { ai: { enabled: true, available: false }, features: { ai: false } }; // as app/app_gateway.py about_view says it
  ok(() => assert.deepEqual([read(notYet).aiServer, read(notYet).ai], [true, false]), 'AI on on the server, not yet on for this person');
  ok(() => assert.equal(read({ sync: { gateway: true, changes: false } }).changes, false), 'the change feed, as the server says it (note 39 step 5)');
  ok(() => assert.equal(read({ features: { changes: true } }).changes, true));
  // an add-only token keeps today's behaviour: USDA with the phone's own key
  await addOnly.api.request('GET', '/api/foods/usda/search?q=rice');
  ok(() => assert.equal(addOnly.sent('usdaSearch').length, 1), 'add only: the phone\'s own USDA key');
  ok(() => assert.equal(addOnly.gateway('/push/v1/api/foods/usda/search').length, 0), 'and nothing through the gateway');
}

// 2. USDA through the server; the food it found is kept on the phone; the phone's own key only when the server cannot help.
{
  const gw = { 'GET /push/v1/about': about,
    'GET /push/v1/api/foods/usda/search': { foods: [{ fdc_id: 1458203, name: 'Diet Coke', data_type: 'Branded' }] },
    'POST /push/v1/api/foods/usda/import': (req) => usdaFood(JSON.parse(req.body).fdc_id === 1458203 ? 9001 : 0) };
  const { api, sent, gateway, log } = await page({ gw });
  const found = await api.request('GET', '/api/foods/usda/search?q=diet coke');
  ok(() => assert.deepEqual(plain(found.foods), [{ fdc_id: 1458203, name: 'Diet Coke', data_type: 'Branded' }]), 'the server\'s answer');
  ok(() => assert.equal(gateway('/push/v1/api/foods/usda/search')[0].path, '/push/v1/api/foods/usda/search?q=diet%20coke'), 'the words, encoded');
  ok(() => assert.equal(sent('usdaSearch').length, 0), 'the phone\'s own key is not used');
  const food = await api.request('POST', '/api/foods/usda/import', { fdc_id: 1458203 });
  ok(() => assert.notEqual(food.id, 9001), 'named by the phone\'s own id');
  ok(() => assert.deepEqual([food.source, food.fdc_id, food.name, food.gtin], ['usda', 1458203, 'Diet Coke, from the server', '00049000028911']), 'kept as the server sent it');
  ok(() => assert.ok(api._foodLinks().has(food.id)), 'linked to the person, so it is in their foods and works offline');
  const again = await api.request('POST', '/api/foods/usda/import', { fdc_id: 1458203 });
  ok(() => assert.equal(again.id, food.id), 'one row per fdc_id');
  await api.request('POST', '/api/log', { date: D, meal: 'lunch', food_id: food.id, servings: 1 }); // it can be logged
  ok(() => assert.ok(log.every((r) => !/key|khd_/i.test(JSON.stringify(r.body || ''))), 'no key in any request'));
  // the server has no USDA key (503), or cannot be reached: the phone's own key
  gw['GET /push/v1/api/foods/usda/search'] = { http: 503, json: { detail: 'USDA_API_KEY not configured' } };
  await api.request('GET', '/api/foods/usda/search?q=rice');
  ok(() => assert.equal(sent('usdaSearch').length, 1), 'a 503: the phone\'s own key');
  gw['GET /push/v1/api/foods/usda/search'] = 'offline';
  await api.request('GET', '/api/foods/usda/search?q=rice');
  ok(() => assert.equal(sent('usdaSearch').length, 2), 'offline: the phone\'s own key');
  // a refusal of the server's is the person's answer, not a reason to ask elsewhere
  const p2 = await page({ gw: { ...gw, 'GET /push/v1/api/foods/usda/search': { http: 429, json: { detail: 'Too many USDA lookups.' }, retryAfter: 60 } } });
  await fails(p2.api.request('GET', '/api/foods/usda/search?q=rice'), 429, (e) => e.extra.retry_after === 60);
  ok(() => assert.equal(p2.sent('usdaSearch').length, 0), 'a 429 is shown, not sent elsewhere');
  // about says the server has no USDA search: not asked
  const p3 = await page({ gw: { 'GET /push/v1/about': { json: { account: 'a', features: { usda_search: false } } } } });
  await p3.api.request('GET', '/api/foods/usda/search?q=rice');
  ok(() => assert.deepEqual([p3.gateway('/push/v1/api/foods/usda/search').length, p3.sent('usdaSearch').length], [0, 1]), 'about said no');
}

// 3. Barcodes through the server: one Open Food Facts switch for the person (owner, 2026-12-26), told to the server; the food kept on
//    the phone, and offline.
const OFF = { 'food.off_consent': true };
{
  let onServer = true; // the web app had it on; the phone does not
  const checked = { off: 'consent_required', usda: 'not_found' };
  const gw = { 'GET /push/v1/about': about,
    'POST /push/v1/api/foods/barcode': () => (onServer
      ? { food: offFood(4242), gtin: '03017624010701', source: 'off', attribution: null, attributions: [{ text: '© Open Food Facts contributors' }], quality: [] }
      : { http: 404, json: { detail: 'USDA does not list this barcode.', gtin: '03017624010701', checked } }),
    'PATCH /push/v1/api/me/settings': (req) => { onServer = JSON.parse(req.body)['food.off_consent'] === true; return { settings: {} }; } };
  const { KH, api, sent, gateway } = await page({ gw });
  const scan = () => api.request('POST', '/api/foods/barcode', { code: '3017624010701', format: 'ean_13' });
  await fails(scan(), 404, (e) => /USDA does not list/.test(e.detail) && e.extra.checked.usda === 'not_found');
  ok(() => assert.deepEqual(JSON.parse(gateway('/push/v1/api/me/settings')[0].body), { 'food.off_consent': false }), 'an answer from Open Food Facts is refused, and the server told');
  ok(() => assert.ok(!api._foods.some((f) => f.source === 'off')), 'and its food is not kept');
  await api.request('PATCH', '/api/me/settings', OFF);
  ok(() => assert.deepEqual([onServer, JSON.parse(gateway('/push/v1/api/me/settings')[1].body)], [true, OFF]), 'picked: the server knows at once, and gets nothing else');
  const got = await scan();
  ok(() => assert.deepEqual([got.source, got.food.name, got.food.gtin], ['off', 'Nutella', '03017624010701']), 'the server\'s product');
  ok(() => assert.notEqual(got.food.id, 4242), 'named by the phone\'s own id');
  ok(() => assert.equal(sent('offProduct').length + sent('enableOff').length, 0), 'the phone itself asked nobody');
  const before = gateway('/push/v1/api/foods/barcode').length;
  const local = await scan();
  ok(() => assert.equal(local.food.id, got.food.id), 'next time the phone has it');
  ok(() => assert.equal(gateway('/push/v1/api/foods/barcode').length, before + 1), 'an Open Food Facts food is asked about again: USDA may have it');
  ok(() => assert.match(local.warning, /^From Open Food Facts, a public database anyone can edit\. It is less accurate than USDA\./), 'with the warning');
  ok(() => assert.match(local.warning, /Your server runs an older version/), 'an answer with no warning is an older server\'s, which asks Open Food Facts first');
  const search = async () => (await api.request('GET', '/api/foods?q=nutella')).foods.filter((f) => f.source === 'off').length;
  const shown = await search();
  ok(() => assert.equal(shown, 1), 'in search while picked');
  // Off again, with no connection: it counts at once, and the server hears before the next lookup.
  const patch = gw['PATCH /push/v1/api/me/settings'];
  gw['PATCH /push/v1/api/me/settings'] = 'offline';
  await api.request('PATCH', '/api/me/settings', { 'food.off_consent': false });
  ok(() => assert.equal(onServer, true));
  const left = await search();
  ok(() => assert.equal(left, 0), 'not in search once turned off');
  api._serverAccount = JSON.parse(JSON.stringify(api._serverAccount)); // as saved and read back
  gw['PATCH /push/v1/api/me/settings'] = patch;
  KH.mock.serverApi.forget();
  await fails(scan(), 404, (e) => e.extra.checked.usda === 'not_found');
  ok(() => assert.equal(onServer, false), 'told before the server is asked');

  // An older server keeps answering with the food it saved: not taken, and the person is told why.
  const older = await page({ gw: { 'GET /push/v1/about': about, 'POST /push/v1/api/foods/barcode': { food: offFood(4242), gtin: '03017624010701', source: 'off' },
    'PATCH /push/v1/api/me/settings': { settings: {} } } });
  await fails(older.api.request('POST', '/api/foods/barcode', { code: '3017624010701', format: 'ean_13' }), 404, (e) => /only Open Food Facts' numbers/.test(e.detail));
  // An older server's food with both sources in it: only USDA's part is kept. The phone's own old ones are put right when read back.
  const both = { ...usdaFood(5), source_license: 'CC0-1.0 AND ODbL-1.0', nutrients: { ...usdaFood(5).nutrients, potassium_mg: 999 },
    quality: [{ code: 'crowd_sourced', message: 'x' }, { code: 'filled_from_off', message: 'Missing values were filled in from Open Food Facts: potassium.' }] };
  const mixed = await page({ gw: { 'GET /push/v1/about': about, 'POST /push/v1/api/foods/barcode': { food: both, gtin: both.gtin, source: 'usda', attributions: [{ text: 'a' }, { text: 'b' }] },
    'PATCH /push/v1/api/me/settings': { settings: {} } } });
  const clean = await mixed.api.request('POST', '/api/foods/barcode', { code: '049000028911', format: 'upc_a' });
  ok(() => assert.deepEqual([clean.source, clean.food.nutrients.potassium_mg, clean.food.source_license, clean.attributions.length], ['usda', null, 'CC0-1.0', 1]));
  ok(() => assert.ok(!clean.quality.some((q) => q.code === 'crowd_sourced' || q.code === 'filled_from_off')));
  Object.assign(mixed.api._food(clean.food.id), { source_license: 'CC0-1.0 AND ODbL-1.0', quality: ['filled_from_off:potassium_mg'], nutrients: { ...clean.food.nutrients, potassium_mg: 999 } });
  ok(() => assert.deepEqual([mixed.api._separateSources(), mixed.api._separateSources()], [1, 0]));
  ok(() => assert.equal(mixed.api._food(clean.food.id).nutrients.potassium_mg, null));

  // A phone from before there was one switch: on only when both of its two were; one that synced before tells the server.
  for (const [page1, phone, want] of [[true, false, false], [false, true, false], [true, true, true]]) {
    const told = [];
    const p = await page({ gw: { 'GET /push/v1/about': about, 'POST /push/v1/api/foods/barcode': { http: 404, json: { detail: 'x', checked } },
      'PATCH /push/v1/api/me/settings': (req) => { told.push(JSON.parse(req.body)); return { settings: {} }; } }, phone: { off: phone } });
    p.api._settingsState().users[p.api._currentUser().id] = page1 ? { ...OFF } : {};
    p.api._serverAccount = { v: 1, account: 'acct-1', pulledAt: new Date().toISOString(), foodIds: {} };
    await fails(p.api.request('POST', '/api/foods/barcode', { code: '3017624010701', format: 'ean_13' }), 404);
    ok(() => assert.deepEqual([told, p.api._offPicked()], [[{ 'food.off_consent': want }], want]));
  }

  // Paired, and the server cannot be asked (offline, or 429 while its address is blocked): the person is told and nothing else is
  // asked, whatever this phone's own switches say. Open Food Facts only when they choose it.
  const code = { code: '5000159407236', format: 'ean_13' };
  const busy = { http: 429, json: { detail: 'Too many sign-in attempts from here.' } };
  for (const [label, gw2] of [['429 from about', { 'GET /push/v1/about': busy }], ['offline from the start', { 'GET /push/v1/about': 'offline' }],
    ['offline at the lookup', { 'GET /push/v1/about': about, 'POST /push/v1/api/foods/barcode': 'offline' }],
    ['failing at the lookup', { 'GET /push/v1/about': about, 'POST /push/v1/api/foods/barcode': { http: 500, json: {} } }]]) {
    const p = await page({ gw: gw2, phone: { off: true, usda: false } });
    await fails(p.api.request('POST', '/api/foods/barcode', code), 502, (e) => e.extra.reason === 'server_unreachable' && /could not be asked/.test(e.detail));
    ok(() => assert.equal(p.sent('offProduct').length, 0), `${label}: Open Food Facts is not asked on its own`);
    await fails(p.api.request('POST', '/api/foods/barcode', { ...code, backup: true }), 502);
    ok(() => assert.equal(p.sent('offProduct').length, 0), `${label}: nor when it is not picked`);
    await p.api.request('PATCH', '/api/me/settings', OFF);
    await fails(p.api.request('POST', '/api/foods/barcode', { ...code, backup: true }), 404);
    ok(() => assert.equal(p.sent('offProduct').length, 1), `${label}: it is when the person chooses it`);
  }
}

// 3b. USDA first on the phone: old saved foods, a phone with its own key, and a phone with no server.
{
  const nutella = { code: '3017624010701', format: 'ean_13' };
  const usda = { ...usdaFood(77), name: 'Nutella, USDA', gtin: '03017624010701', fdc_id: 555 };
  // A phone from before this version: the Open Food Facts food is saved, logged and in the pantry.
  const old = async (options, picked = true) => {
    const p = await page(options);
    if (picked) await p.api.request('PATCH', '/api/me/settings', OFF);
    const row = p.api._storeServerFood(offFood(1));
    const entry = await p.api.request('POST', '/api/log', { date: D, meal: 'snack', food_id: row.id, servings: 1 });
    p.api._pantry = { items: [{ id: 1, user_id: 1, food_id: row.id }], nextId: 2 };
    return { ...p, row, entry };
  };
  const paired = await old({ gw: { 'GET /push/v1/about': about, 'POST /push/v1/api/foods/barcode': { food: usda, gtin: usda.gtin, source: 'usda', attributions: [], quality: [], warning: null } }, phone: { usda: false } });
  const got = await paired.api.request('POST', '/api/foods/barcode', nutella);
  ok(() => assert.deepEqual([got.source, got.food.name, got.warning], ['usda', 'Nutella, USDA', null]), 'paired: the server\'s USDA food, with no switch or key on the phone');
  ok(() => assert.equal(paired.row.hidden, true), 'it takes the old one\'s place');
  ok(() => assert.equal(paired.api._pantry.items[0].food_id, got.food.id), 'in the pantry too');
  const day = await paired.api.request('GET', `/api/log?date=${D}`);
  ok(() => assert.deepEqual(plain(day.entries.find((e) => e.id === paired.entry.id).nutrients), plain(paired.entry.nutrients)), 'what was logged stays');
  await paired.api.request('POST', '/api/foods/barcode', nutella);
  ok(() => assert.equal(paired.gateway('/push/v1/api/foods/barcode').length, 1), 'asked once');

  const away = await old({ gw: { 'GET /push/v1/about': 'offline' }, phone: { usda: false } });
  const kept = await away.api.request('POST', '/api/foods/barcode', nutella);
  ok(() => assert.equal(kept.food.id, away.row.id), 'a saved food is still answered when the server cannot be asked');
  ok(() => assert.match(kept.warning, /USDA could not be asked just now\.$/));

  const awayOff = await old({ gw: { 'GET /push/v1/about': 'offline' }, phone: { usda: false } }, false);
  await fails(awayOff.api.request('POST', '/api/foods/barcode', nutella), 502, (e) => e.extra.reason === 'server_unreachable');

  // The person's own copy: replaced while it is Open Food Facts' data as it came, left alone once edited.
  for (const edited of [false, true]) {
    const p = await old({ gw: { 'GET /push/v1/about': about, 'POST /push/v1/api/foods/barcode': { food: usda, gtin: usda.gtin, source: 'usda', attributions: [], quality: [] } } });
    const copy = await p.api.request('POST', `/api/foods/${p.row.id}/copy`);
    if (edited) p.api._food(copy.id).updated_at = '2099-01-01T00:00:00.000000Z';
    const r = await p.api.request('POST', '/api/foods/barcode', nutella);
    ok(() => assert.equal(r.food.id === copy.id, edited), edited ? 'an edited copy is the person\'s' : 'an unedited copy gives way');
  }

  // Not paired: the phone's own USDA key first; with no key, Open Food Facts with the way to connect a server.
  const fixture = (rel) => JSON.parse(readFileSync(join(ROOT, 'tests', 'fixtures', rel), 'utf8')).body;
  const answers = (p, usdaKnows) => {
    const g = new p.KH.constructor.constructor('return globalThis')();
    const before = g.webkit.messageHandlers.bridge.postMessage;
    g.webkit.messageHandlers.bridge.postMessage = async (req) => {
      const base = await before(req);
      if (req.kind === 'usdaSearch') return { ok: true, json: JSON.stringify(usdaKnows ? fixture(`usda/search_${req.q}.json`) : { foods: [] }) };
      if (req.kind === 'usdaFood') return { ok: true, json: JSON.stringify(fixture('usda/food_1458203.json')) };
      if (req.kind === 'offProduct') return { ok: true, json: JSON.stringify(fixture('off/nutella_v3.4.json')) };
      return base;
    };
  };
  const own = await page({ paired: false, phone: { off: true, usda: true } });
  answers(own, true);
  const chips = await own.api.request('POST', '/api/foods/barcode', { code: '0028400161909', format: 'ean_13' });
  ok(() => assert.deepEqual([chips.source, chips.food.fdc_id, chips.warning], ['usda', 1458203, null]), 'the phone\'s own USDA key');
  ok(() => assert.ok(own.sent('usdaSearch').every((r) => r.branded === true)));
  ok(() => assert.equal(own.sent('offProduct').length, 0), 'and Open Food Facts is not asked');
  const none = await page({ paired: false, phone: { off: true, usda: false } });
  answers(none, false);
  await fails(none.api.request('POST', '/api/foods/barcode', nutella), 503, (e) => e.extra.reason === 'not_connected' && /connect this app/.test(e.detail));
  ok(() => assert.equal(none.sent('offProduct').length, 0), 'the old switch in the app\'s own settings no longer counts');
  await none.api.request('PATCH', '/api/me/settings', OFF);
  const backup = await none.api.request('POST', '/api/foods/barcode', nutella);
  ok(() => assert.deepEqual([backup.source, backup.connect], ['off', true]));
  ok(() => assert.match(backup.warning, /Connect this app to your server/));
}

// 4. The AI's choice: the server first, then the iPhone's own, then none. Only unreachable, 503 or 404 moves on.
{
  const ai = { reply: null, status: serverStatus(['describe', 'meal_ideas', 'labs', 'photos', 'chat']) };
  const gw = { 'GET /push/v1/about': about, 'GET /push/v1/api/ai/status': () => ai.status, 'POST /push/v1/api/ai/parse-meal': () => ai.reply,
    'PATCH /push/v1/api/me/ai': (req) => ({ settings: JSON.parse(req.body) }) };
  const { KH, api, sent, gateway } = await page({ gw, phone: { ai: { ok: true, answer: { status: 'ok', items: [] } } } });
  const forget = () => KH.mock.aiDevice.forgetServer();
  const me = await api.request('PATCH', '/api/me/ai', { opt_in: true });
  ok(() => assert.deepEqual(JSON.parse(gateway('/push/v1/api/me/ai')[0].body), { opt_in: true }), 'the AI switch goes to the server too, alone');
  ok(() => assert.deepEqual([me.phone.both_ways, me.phone.where.describe, me.phone.where.labs, me.phone.where.chat], [true, 'server', 'server', 'iphone']),
    'Settings: where each feature runs (Ask runs on the phone: this server does not offer two-way sync)');
  const st = await api.request('GET', '/api/ai/status');
  ok(() => assert.deepEqual([st.features.parse_meal, st.features.next_meal, st.features.label, st.features.chat, st.features.voice],
    [true, true, true, true, false]), 'the server\'s features and Ask on the phone, without voice');
  ok(() => assert.equal(st.routes.describe.runs_on_phone, 'server'));
  ok(() => assert.equal(st.consent.text.host, 'ai.home.lan'), 'the server\'s consent');
  const builtin = api._foods.find((f) => f.source === 'builtin' && f.fdc_id != null && /egg/i.test(f.name));
  const serverCopy = { ...api._foodView(builtin), id: 777777 };
  ai.reply = { status: 'ok', feature: 'parse_meal', provider: { label: 'Home AI' }, items: [{ text: '2 eggs', matches: [{ food: serverCopy, servings: 2 }] }], dropped: [] };
  const parse = (text, q = '') => api.request('POST', `/api/ai/parse-meal${q}`, { text, meal: 'lunch' });
  let got = await parse('2 eggs');
  ok(() => assert.equal(got.provider.label, 'Home AI'), 'the server answered');
  ok(() => assert.equal(got.items[0].matches[0].food.id, builtin.id), 'its food is named by the phone\'s id');
  ok(() => assert.equal(sent('ai').length, 0), 'the iPhone\'s model was not asked');
  // a safety answer is shown as it is and never asked anywhere else
  ai.reply = { status: 'treating_a_low', cards: [{ title: 'Treating a low', lines: ['Take 15 g of fast sugar.'] }], ai_called: false };
  got = await parse('my sugar is 55');
  ok(() => assert.deepEqual([got.status, got.cards[0].title], ['treating_a_low', 'Treating a low']), 'the server\'s low card');
  ok(() => assert.equal(sent('ai').length, 0), 'not retried on the iPhone');
  // a consent question, a limit or a failed call is the server's answer
  ai.reply = { http: 409, json: { detail: 'Agree to send this to the AI provider first.', consent_required: true, consent: { host: 'ai.home.lan' } } };
  await fails(parse('2 eggs'), 409, (e) => e.extra.consent_required === true && e.extra.consent.host === 'ai.home.lan');
  ai.reply = { http: 429, json: { detail: 'Today\'s shared AI calls are used up.' }, retryAfter: 600 };
  await fails(parse('2 eggs'), 429);
  ai.reply = { http: 502, json: { detail: 'The AI request failed.', reason: 'ai_failed' } };
  await fails(parse('2 eggs'), 502);
  ok(() => assert.equal(sent('ai').length, 0), 'none of them moved on to the iPhone');
  // not available (503), AI off there (404), or unreachable: the iPhone's own model
  for (const reply of [{ http: 503, json: { detail: 'AI is not available.', reason: 'no_provider' } }, { http: 404, json: { detail: 'Not Found' } }, 'offline']) {
    ai.reply = reply;
    forget();
    got = await parse('2 eggs');
    ok(() => assert.equal(got.provider.label, 'Apple\'s on-device model'), `moved on after ${JSON.stringify(reply).slice(0, 30)}`);
  }
  ok(() => assert.equal(sent('ai').length, 3));
  // the iPhone's own prefilter runs on that path
  ai.reply = 'offline';
  forget();
  got = await parse('my sugar is 55, what should I eat');
  ok(() => assert.equal(got.status, 'treating_a_low'), 'the iPhone path answers a low with the card, the model is not asked');
  ok(() => assert.equal(sent('ai').length, 3));
  // "Use only this iPhone's AI": the server is not asked at all
  ai.reply = { status: 'ok', items: [], provider: { label: 'Home AI' } };
  forget();
  const before = gateway('/push/v1/api/ai/parse-meal').length;
  await KH.mock.aiDevice.setOnly(true);
  const choice = await api.request('GET', '/api/device/ai-choice');
  ok(() => assert.equal(choice.device_only, true), 'the choice is kept');
  got = await parse('2 eggs');
  ok(() => assert.equal(got.provider.label, 'Apple\'s on-device model'), 'only the iPhone');
  ok(() => assert.equal(gateway('/push/v1/api/ai/parse-meal').length, before), 'the server was not asked');
  const st2 = await api.request('GET', '/api/ai/status');
  ok(() => assert.deepEqual([st2.features.next_meal, st2.features.parse_meal, st2.features.chat], [true, true, true]), 'only the iPhone\'s features');
  const ideasBefore = gateway('/push/v1/api/ai/next-meal').length;
  const ideas = await api.request('POST', '/api/ai/next-meal', { date: D, meal: 'lunch' }); // meal ideas on the iPhone's model (note 39 §6.6)
  ok(() => assert.ok(ideas.status === 'no_targets' || ideas.provider.label === 'Apple\'s on-device model', JSON.stringify(ideas).slice(0, 200)));
  ok(() => assert.equal(gateway('/push/v1/api/ai/next-meal').length, ideasBefore), 'the server was not asked for meal ideas');
  await KH.mock.aiDevice.setOnly(false);
  // with no AI on this iPhone and the server unreachable: the feature's way without AI
  const p2 = await page({ gw: { 'GET /push/v1/about': about, 'GET /push/v1/api/ai/status': serverStatus(['meal_ideas']), 'POST /push/v1/api/ai/next-meal': 'offline' },
    phone: { aiAvailable: false } });
  await fails(p2.api.request('POST', '/api/ai/next-meal', { date: D, meal: 'lunch' }), 503, (e) => e.extra.reason === 'server_unreachable');
}

// 4b. One AI switch on the phone (owner, 2026-12-19): Auto, On device, Local and Cloud. The server's choice is read and set through
// the gateway; choosing one of the server's AIs ends On device.
{
  const rc = { local: { label: 'Home AI' }, cloud: { label: 'Cloud AI' }, features: [{ feature: 'describe', choice: 'default' }, { feature: 'photos', choice: 'default' }] };
  const putBodies = [];
  const gw = { 'GET /push/v1/about': about, 'GET /push/v1/api/ai/status': serverStatus(['describe']),
    'GET /push/v1/api/me/ai': { enabled: true, route_choice: rc },
    'PUT /push/v1/api/me/ai/route-choice': (req) => { putBodies.push(JSON.parse(req.body)); return { enabled: true, route_choice: rc }; } };
  const { KH, api } = await page({ gw });
  await KH.mock.serverApi.check();
  let me = await api.request('GET', '/api/me/ai');
  ok(() => assert.deepEqual([me.phone.both_ways, me.device.available, me.phone.route_choice.local.label], [true, true, 'Home AI']), 'the server\'s choice is read');
  await KH.mock.aiDevice.setOnly(true);
  me = await api.request('GET', '/api/me/ai');
  ok(() => assert.equal(me.phone.device_only, true), 'On device');
  ok(() => assert.ok(me.phone.route_choice), 'the server\'s choice is still read with On device chosen, for the switch');
  me = await api.request('PUT', '/api/me/ai/route-choice', { describe: 'cloud', photos: 'cloud' });
  ok(() => assert.deepEqual(putBodies, [{ describe: 'cloud', photos: 'cloud' }]), 'sent to the server as it is');
  ok(() => assert.equal(me.phone.device_only, false), 'choosing the server\'s AI ends On device');
  // not paired both ways: the choice is refused, as before
  const add = await page({ gw: { 'GET /push/v1/about': { http: 401, json: { detail: 'Not authenticated' } } } });
  await add.KH.mock.serverApi.check();
  await fails(add.api.request('PUT', '/api/me/ai/route-choice', { describe: 'cloud' }), 403);
}

// 5. Lab text only to the server's lab route (local AI only) or the iPhone's own model; never anywhere else, never a cloud fallback.
{
  const LAB = 'Potassium 4.6 mmol/L   Collected 2025-10-07';
  let reply = { status: 'ok', rows: [{ analyte: 'potassium', value: 4.6, unit: 'mmol/L' }], dropped: { not_in_text: 0 }, provider: { label: 'Home AI' } };
  const gw = { 'GET /push/v1/about': about, 'GET /push/v1/api/ai/status': serverStatus(['labs', 'describe']),
    'POST /push/v1/api/ai/read-lab-report-text': () => reply };
  const { KH, api, log, sent, gateway } = await page({ gw, phone: { ai: { ok: true, answer: { status: 'ok', rows: [] } } } });
  await api.request('PATCH', '/api/me/ai', { opt_in: true });
  let res = await api.request('POST', '/api/ai/read-lab-report-text', { text: LAB, page: 2 });
  ok(() => assert.equal(res.provider.label, 'Home AI'), 'the server\'s lab route');
  ok(() => assert.deepEqual(JSON.parse(gateway('/push/v1/api/ai/read-lab-report-text')[0].body), { text: LAB, page: 2 }), 'the text and page only');
  reply = { http: 503, json: { detail: 'No local AI.', reason: 'no_local_provider' } };
  KH.mock.aiDevice.forgetServer();
  res = await api.request('POST', '/api/ai/read-lab-report-text', { text: LAB, page: 2 });
  ok(() => assert.equal(res.provider.label, 'Apple\'s on-device model'), 'no local AI on the server: the iPhone\'s own, also local');
  ok(() => assert.equal(sent('ai').at(-1).task, 'read_lab_report_text'));
  const carried = log.filter((r) => JSON.stringify(r).includes('Potassium 4.6'));
  ok(() => assert.ok(carried.every((r) => (r.kind === 'serverApi' && r.path.startsWith('/push/v1/api/ai/read-lab-report-text'))
    || (r.kind === 'ai' && r.task === 'read_lab_report_text')), 'the lab text went nowhere else'));
}

// 6. Meal ideas and photos through the server; its food ids become the phone's; an idea with a food the phone lacks is left out.
{
  const gw = { 'GET /push/v1/about': about, 'GET /push/v1/api/ai/status': serverStatus(['meal_ideas', 'photos']),
    'POST /push/v1/api/ai/next-meal': null, 'POST /push/v1/api/vision/label': { status: 'ok', label: { name: 'Crackers', serving_g: 30 } } };
  const { api, gateway } = await page({ gw });
  const builtin = api._foods.find((f) => f.source === 'builtin' && f.fdc_id != null);
  gw['POST /push/v1/api/ai/next-meal'] = { status: 'ok', feature: 'next_meal', ideas: [
    { title: 'A', items: [{ food_id: 5001, name: builtin.name, servings: 1 }] },
    { title: 'B', items: [{ food_id: 5002, name: builtin.name, servings: 1 }, { food_id: 5003, name: 'Aunt May\'s stew', servings: 1 }] },
  ], dropped: [], entry_id: 99 };
  const got = await api.request('POST', '/api/ai/next-meal', { date: D, meal: 'lunch', mode: 'ideas', exclude_food_ids: [builtin.id] });
  ok(() => assert.deepEqual(plain(got.ideas.map((i) => i.title)), ['A']), 'the idea with a food this phone lacks is left out');
  ok(() => assert.equal(got.ideas[0].items[0].food_id, builtin.id), 'a built-in food is named by the phone\'s id');
  ok(() => assert.deepEqual(plain(got.dropped), [{ reason: 'not_on_this_iphone' }]), 'and the answer says so');
  ok(() => assert.equal(got.entry_id, null), 'no id of a row on the server is kept');
  ok(() => assert.ok(!('exclude_food_ids' in JSON.parse(gateway('/push/v1/api/ai/next-meal')[0].body)), 'the phone\'s own ids are not sent'));
  const photo = new Blob([new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3])], { type: 'image/jpeg' });
  const label = await api.request('POST', '/api/vision/label', photo);
  ok(() => assert.equal(label.label.name, 'Crackers'), 'a label photo read by the server\'s AI');
  ok(() => assert.equal(gateway('/push/v1/api/vision/label')[0].jpeg, '/9j/4AECAw=='), 'sent as the JPEG, in base64');
}

// 7. Screenshots with a report: the picture goes to the server with the text, and is read and deleted there.
{
  const gw = { 'GET /push/v1/about': about, 'POST /push/v1/api/feedback': { id: 3, screenshots: [{ id: 4 }] },
    'GET /push/v1/api/feedback/3/screenshots/4': { jpeg: '/9j/' }, 'DELETE /push/v1/api/feedback/3/screenshots/4': { id: 3, screenshots: [] } };
  const { api, gateway } = await page({ gw });
  await api.request('POST', '/api/feedback', { screen: 'Today', happened: 'x', screenshots: ['/9j/'] });
  ok(() => assert.deepEqual(JSON.parse(gateway('/push/v1/api/feedback')[0].body).screenshots, ['/9j/']), 'sent with the text');
  const shot = await api.request('GET', '/api/feedback/3/screenshots/4');
  ok(() => assert.equal(shot.jpeg, '/9j/'), 'read from the server');
  const left = await api.request('DELETE', '/api/feedback/3/screenshots/4');
  ok(() => assert.deepEqual(plain(left.screenshots), []), 'deleted on the server');
}

console.log(`server services: ${checks} checks passed`);
process.exit(0);
