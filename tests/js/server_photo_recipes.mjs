#!/usr/bin/env node
// Device mode: a photo of the pantry and recipes from the person's recipe app, through the paired server (js/mock/ai.js,
// js/mock/pantry.js, app/app_gateway.py; design notes 41 §8 and 42).
//
//   node tests/js/server_photo_recipes.mjs           a stand-in app and a fake of the server's gateway
//   node tests/js/server_photo_recipes.mjs --relay   also the real server: each bridge request is written to stdout as one line
//                                                    "@@ {json}" and its answer read from stdin (tests/test_server_photo_recipes_phone.py
//                                                    carries it to the real routes through the app's allow-list)
// The local-only rule: a photo of the pantry goes only to the server's own route. It never goes to the person's own AI key or to
// Apple's model, even when both could read a photo. Exits 1 with the failed check on any mismatch.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { loadDemo } from './demo_loader.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const arg = (name) => { const i = process.argv.indexOf(name); return i > 0 ? process.argv[i + 1] : null; };
const RELAY = process.argv.includes('--relay');
// With --relay, the server's own food list (--foods) and a real JPEG (--photo), so both sides hold the same foods and the server
// can check the photo.
const FOODS = readFileSync(join(ROOT, 'data', 'foods.json'), 'utf8');
const SERVER_FOODS = arg('--foods') ? readFileSync(arg('--foods'), 'utf8') : FOODS;
const JPEG = arg('--photo') ? readFileSync(arg('--photo')) : null;
const plain = (v) => JSON.parse(JSON.stringify(v));
let checks = 0;
const ok = (fn, label) => { checks += 1; try { fn(); } catch (e) { e.message = `${label}: ${e.message}`; throw e; } };
async function rejects(promise, status, test, label) {
  checks += 1;
  try { await promise; } catch (e) {
    try { assert.equal(e.status, status, e.message); if (test) assert.ok(test(e), JSON.stringify(e.extra || e.message)); } catch (x) { x.message = `${label}: ${x.message}`; throw x; }
    return;
  }
  throw new Error(`${label}: it went through`);
}

const OWN = { ok: true, set: true, provider: 'openai', label: 'OpenAI', host: 'api.openai.com', model: 'gpt-6-luna', photos: true };
const photo = () => new Blob([new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3])], { type: 'image/jpeg' });
const realPhoto = () => new Blob([new Uint8Array(JPEG)], { type: 'image/jpeg' });
const builtin = (api, name) => api._foods.find((f) => f.source === 'builtin' && f.name === name);

// The stand-in app. `gw` maps "METHOD /path" (no query) to an answer or a function of the request ('offline', or { http, json },
// or a 200 with it). The person's own key (with its photo switch on) and Apple's model (iOS 27, reads photos) are both ready, so a
// photo that reached either would be seen in `log`.
function page({ paired = true, gw = {}, bridge = null, foods = FOODS } = {}) {
  const KH = loadDemo({ navigator: { userAgent: 'node', onLine: true, storage: {} }, globals: { KDL_PREVIEW: true, KDL_DEVICE: true } });
  KH.mock.instance = new KH.mock.MockApi({ foodsData: JSON.parse(foods), seed: false });
  const api = KH.mock.instance;
  const global = new KH.constructor.constructor('return globalThis')();
  const log = [];
  global.webkit = { messageHandlers: { bridge: { postMessage: async (req) => {
    log.push(plain(req));
    if (req.kind === 'serverInfo') return paired ? { ok: true, paired: true, server: 'food.example.org' } : { ok: true, paired: false };
    if (req.kind === 'serverApi') {
      if (!paired) return { error: 'not_paired' };
      if (bridge) return bridge(plain(req));
      let a = gw[`${req.method} ${req.path.split('?')[0]}`];
      if (typeof a === 'function') a = a(req);
      if (a === undefined) return { ok: true, status: 404, json: '{"detail":"Not Found"}' };
      if (a === 'offline') return { error: 'offline' };
      return { ok: true, status: a.http || 200, json: JSON.stringify(a.http || a.json ? a.json : a) };
    }
    if (req.kind === 'ownAIStatus') return OWN;
    if (req.kind === 'ownAI') return { ok: true, content: JSON.stringify({ status: 'ok', items: [] }), refusal: null, finish: 'stop' };
    if (req.kind === 'aiStatus') return { ok: true, available: true, photos: true, reason: null };
    if (req.kind === 'ai') return { ok: true, answer: { status: 'ok', items: [] } };
    if (req.kind === 'services') return { ok: true, usda: false, off: false, scan: false };
    return { error: 'bad_request' };
  } } } };
  const gateway = (path) => log.filter((r) => r.kind === 'serverApi' && r.path.split('?')[0] === path);
  // Nothing of a pantry photo went anywhere but the server's pantry route.
  const onlyServer = () => log.filter((r) => r.jpeg || r.kind === 'ownAI' || r.kind === 'ai')
    .every((r) => r.kind === 'serverApi' && r.path.split('?')[0] === '/push/v1/api/vision/pantry');
  return { KH, api, log, gateway, onlyServer };
}

const routeView = (feature, available) => ({ feature, available, route: available ? 'local' : 'off', consent: null });
const status = ({ pantry = true, routes = [] } = {}) => ({
  enabled: true, opted_in: true, available: routes.length > 0, reason: null, message: null, provider: { label: 'Home AI', host: 'ai.home.lan' },
  consent: { text: null, photos: null, chat: null, labs: null, voice: null }, routing: { mode: 'routed' }, policy_version: 'p1',
  routes: Object.fromEntries(['photos', 'meal_ideas', 'describe', 'chat', 'labs', 'recipes'].map((f) => [f, routeView(f, routes.includes(f))])),
  features: { next_meal: false, parse_meal: false, label: false, plate: false, chat: false, voice: false, lab_report: false, lab_report_text: false,
    pantry_photo: pantry, recipes: false, recipe_steps: false },
});
const about = (services = {}) => ({ json: { account: 'acct-1', api_version: 1, features: { sync: false, ai: { enabled: true } },
  services: { pantry: true, pantry_links: false, recipe_apps: false, ...services } } });

// ------------------------------------------------------------------------------------------------ 1. no server: nothing of either
async function alone() {
  const { api, log, onlyServer } = page({ paired: false });
  await api.request('PATCH', '/api/me/ai', { opt_in: true });
  const st = await api.request('GET', '/api/ai/status');
  ok(() => assert.equal(st.features.label, true), 'A1 this iPhone can read a label photo itself');
  ok(() => assert.ok(!st.features.pantry_photo), 'A1 but the Pantry offers no photo: only a server\'s local AI reads one');
  await rejects(api.request('POST', '/api/vision/pantry', photo()), 404, null, 'A2 a pantry photo is not read on the phone');
  ok(() => assert.ok(onlyServer() && !log.some((r) => r.kind === 'ownAI' || r.kind === 'ai')), 'A2 not by the own key, not by Apple\'s model');
  const apps = await api.request('GET', '/api/recipe-apps');
  ok(() => assert.deepEqual(plain(apps), { enabled: false, apps: [], help: null }), 'A3 no recipe apps');
  await rejects(api.request('GET', '/api/recipe-apps/mealie/recipes?q='), 404, null, 'A4 no recipe list without a server');
  await rejects(api.request('GET', '/api/recipe-apps/mealie/recipes/chicken-and-rice'), 404, null, 'A4 nor a recipe');
}

// ------------------------------------------------------------------------------------------------ 2. a fake server: the pantry photo
async function fakePhoto() {
  let reply = null;
  const gw = { 'GET /push/v1/about': about(), 'GET /push/v1/api/ai/status': status(),
    'POST /push/v1/api/vision/pantry': () => reply, 'POST /push/v1/api/ai/consent': (req) => ({ ...JSON.parse(req.body), at: 'now' }) };
  const { KH, api, gateway, log, onlyServer } = page({ gw });
  await api.request('PATCH', '/api/me/ai', { opt_in: true });
  const banana = builtin(api, 'Banana, raw');
  ok(() => assert.ok(banana), 'a built-in food the phone and server share');
  const st = await api.request('GET', '/api/ai/status');
  ok(() => assert.equal(st.features.pantry_photo, true), 'F1 the Pantry offers a photo while the server says so, even with no other route');
  // the server asks for consent first: the same sheet as the web app, for its local AI
  reply = { http: 409, json: { detail: 'Consent needed.', consent_required: true, consent: { provider_id: 3, purpose: 'photos', host: 'ai.home.lan' } } };
  await rejects(api.request('POST', '/api/vision/pantry', photo()), 409, (e) => e.extra.consent.provider_id === 3, 'F2 the server\'s consent question');
  const agreed = await api.request('POST', '/api/ai/consent', { provider_id: 3, purpose: 'photos' });
  ok(() => assert.equal(agreed.provider_id, 3), 'F2 the consent goes to the server');
  ok(() => assert.deepEqual(JSON.parse(gateway('/push/v1/api/ai/consent')[0].body), { provider_id: 3, purpose: 'photos' }), 'F2 as given');
  reply = { status: 'ok', notice: 'Check each one.', dropped: [], provider: { id: 3, label: 'Home AI' }, items: [
    { name: 'Rice', search: 'rice', count: 2, opened: true, confidence: 'high', ticked: true,
      candidates: [{ id: 70001, name: banana.name, brand: null, serving_g: 158 }, { id: 70002, name: 'Grandma\'s rice', brand: null, serving_g: 100 }] },
    { name: 'Soup', search: 'soup', count: 1, opened: false, confidence: 'low', ticked: false, candidates: [{ id: 70003, name: 'Not here', brand: 'X', serving_g: 1 }] },
  ] };
  const got = await api.request('POST', '/api/vision/pantry', photo());
  ok(() => assert.deepEqual(plain(got.items.map((i) => i.name)), ['Rice', 'Soup']), 'F3 the server\'s list');
  ok(() => assert.deepEqual(plain(got.items[0].candidates), [{ id: banana.id, name: banana.name, brand: null, serving_g: banana.serving_g }]),
    'F3 a food the phone has is named by its id here; one it lacks is left out');
  ok(() => assert.deepEqual(plain(got.items[1].candidates), []), 'F3 so no item is linked to another food');
  ok(() => assert.equal(gateway('/push/v1/api/vision/pantry').at(-1).jpeg, '/9j/4AECAw=='), 'F4 the photo, as the JPEG the page made');
  const dry = { dry_run: true, feature: 'pantry_photo', host: 'ai.home.lan' };
  reply = dry;
  const sent = await api.request('POST', '/api/vision/pantry?dry_run=true', photo());
  ok(() => assert.deepEqual(plain(sent), dry), 'F5 "What will be sent?"');
  ok(() => assert.equal(gateway('/push/v1/api/vision/pantry').at(-1).path, '/push/v1/api/vision/pantry?dry_run=true'), 'F5 asked of the server');
  // the server's local AI is down, or its answer cannot be had: said as the server says it; never asked of the phone's AIs
  reply = { http: 503, json: { detail: 'The local AI is not answering.', reason: 'upstream_down' } };
  await rejects(api.request('POST', '/api/vision/pantry', photo()), 503, (e) => e.extra.reason === 'upstream_down', 'F6 the server\'s 503');
  gw['POST /push/v1/api/vision/pantry'] = 'offline';
  await rejects(api.request('POST', '/api/vision/pantry', photo()), 503, (e) => e.extra.reason === 'server_unreachable', 'F7 unreachable');
  gw['GET /push/v1/api/ai/status'] = status({ pantry: false, routes: ['photos'] });
  KH.mock.aiDevice.forgetServer();
  const st2 = await api.request('GET', '/api/ai/status');
  ok(() => assert.equal(st2.features.label, true), 'F8 the server reads labels but not shelves');
  ok(() => assert.ok(!st2.features.pantry_photo), 'F8 so the Pantry offers no photo');
  await rejects(api.request('POST', '/api/vision/pantry', photo()), 404, null, 'F8 and none is read here');
  await api.request('PUT', '/api/device/ai-choice', { device_only: true });
  await rejects(api.request('POST', '/api/vision/pantry', photo()), 404, null, 'F9 "Use only this iPhone\'s AI": no pantry photo at all');
  ok(() => assert.ok(onlyServer()), 'F10 the photo never went to the own key or Apple\'s model');
  ok(() => assert.ok(!log.some((r) => r.kind === 'ownAI' || r.kind === 'ai')), 'F10 neither was asked anything');
}

// ------------------------------------------------------------------------------------------------ 3. a fake server: recipe apps
async function fakeRecipes() {
  const gw = { 'GET /push/v1/about': about({ recipe_apps: true }),
    'GET /push/v1/api/recipe-apps': { enabled: true, apps: [{ id: 'mealie', name: 'Mealie', link: 'list' }, { id: 'paprika', name: 'Paprika' }], help: null },
    'GET /push/v1/api/recipe-apps/mealie/recipes': { app: 'mealie', app_name: 'Mealie', recipes: [{ id: 'chicken-and-rice', name: 'Chicken and rice', servings: 4 }],
      more: false, error: null, message: null },
    'GET /push/v1/api/recipe-apps/mealie/recipes/chicken-and-rice': { app: 'mealie', app_name: 'Mealie', name: 'Chicken and rice', servings_made: 4,
      steps: ['Cook the banana.'], steps_cut: false, lines_cut: false, source_url: null, notice: 'x', estimate: 'y', lines: [
        { text: '2 cups cooked rice', amount: 2, unit: 'cup', food_text: 'cooked rice', note: null,
          matches: [{ food: { id: 80001, name: 'Server only rice', source: 'custom' }, servings: 2 }] },
        { text: '1 Prise zzqxw', amount: null, unit: null, food_text: 'zzqxw', note: null, matches: [{ food: { id: 80002, name: 'Salt' }, servings: 1 }] },
      ] } };
  const { api, gateway } = page({ gw });
  const apps = await api.request('GET', '/api/recipe-apps');
  ok(() => assert.deepEqual(plain(apps), { enabled: true, apps: [{ id: 'mealie', name: 'Mealie', link: 'list' }], help: null }), 'R1 the server\'s apps');
  const list = await api.request('GET', '/api/recipe-apps/mealie/recipes?q=chicken rice');
  ok(() => assert.equal(list.recipes[0].id, 'chicken-and-rice'), 'R2 the server\'s list');
  ok(() => assert.equal(gateway('/push/v1/api/recipe-apps/mealie/recipes')[0].path, '/push/v1/api/recipe-apps/mealie/recipes?q=chicken%20rice'), 'R2 the words');
  const draft = await api.request('GET', '/api/recipe-apps/mealie/recipes/chicken-and-rice');
  ok(() => assert.deepEqual([draft.name, draft.servings_made, draft.app, draft.app_name], ['Chicken and rice', 4, 'mealie', 'Mealie']), 'R3 the recipe');
  ok(() => assert.deepEqual(plain(draft.steps), ['Cook the banana.']), 'R3 its steps');
  const ids = draft.lines.flatMap((l) => l.matches.map((m) => m.food.id));
  ok(() => assert.ok(!ids.includes(80001) && !ids.includes(80002)), 'R4 no food id of the server is kept');
  ok(() => assert.ok(draft.lines[0].matches.length > 0 && draft.lines[0].matches.every((m) => api._food(m.food.id).name === m.food.name)),
    'R4 each line matched again with this phone\'s own foods');
  ok(() => assert.deepEqual([draft.lines[0].amount, draft.lines[0].unit], [2, 'cup']), 'R4 with the app\'s own amount and unit');
  ok(() => assert.deepEqual(plain(draft.lines[1].matches), []), 'R5 a line with no food here is left for the person to search');
  const chosen = draft.lines[0].matches[0];
  const meal = await api.request('POST', '/api/meals', { name: draft.name, items: [{ food_id: chosen.food.id, servings: chosen.servings }], servings_made: 4,
    steps: draft.steps, source_url: null });
  ok(() => assert.equal(api._food(meal.items[0].food_id).name, chosen.food.name), 'R6 saved on the phone with the phone\'s own food');
  await rejects(api.request('GET', '/api/recipe-apps/paprika/recipes'), 404, null, 'R7 only the four apps');
  await rejects(api.request('GET', '/api/recipe-apps/mealie/recipes/bad.slug'), 404, null, 'R7 a recipe id is letters, digits, - and _');
  ok(() => assert.equal(gateway('/push/v1/api/recipe-apps/paprika/recipes').length, 0), 'R7 and neither was asked of the server');
  gw['GET /push/v1/api/recipe-apps'] = { enabled: true, apps: [], help: 'Settings → Shopping list app' };
  const none = await api.request('GET', '/api/recipe-apps');
  ok(() => assert.match(none.help, /server's web app/), 'R8 links are made in the web app');
  gw['GET /push/v1/api/recipe-apps/mealie/recipes'] = 'offline';
  await rejects(api.request('GET', '/api/recipe-apps/mealie/recipes?q='), 503, null, 'R9 offline: said, not an empty list');
  gw['GET /push/v1/api/recipe-apps'] = 'offline';
  const away = await api.request('GET', '/api/recipe-apps');
  ok(() => assert.equal(away.enabled, false), 'R9 and Make it shows no button');
  // a server that does not offer them (an older one, or the switch off): as before
  const old = page({ gw: { 'GET /push/v1/about': about({ recipe_apps: false }), 'GET /push/v1/api/recipe-apps': { enabled: true, apps: [{ id: 'mealie' }] } } });
  const off = await old.api.request('GET', '/api/recipe-apps');
  ok(() => assert.equal(off.enabled, false), 'R10 a server that does not offer them');
  ok(() => assert.equal(old.gateway('/push/v1/api/recipe-apps').length, 0), 'R10 is not asked');
}

// ------------------------------------------------------------------------------------------------ 4. the real server
function relay() {
  const rl = createInterface({ input: process.stdin });
  const waiting = [];
  rl.on('line', (line) => { const next = waiting.shift(); if (next) next(JSON.parse(line)); });
  return (msg) => new Promise((resolve) => { waiting.push(resolve); process.stdout.write(`@@ ${JSON.stringify(msg)}\n`); });
}
async function real() {
  const ask = relay();
  const { api, log, onlyServer } = page({ bridge: (req) => ask({ bridge: req }), foods: SERVER_FOODS });
  await api.request('PATCH', '/api/me/ai', { opt_in: true });
  // the pantry photo: the server's local AI only, after the consent the server asks for
  const st = await api.request('GET', '/api/ai/status');
  ok(() => assert.equal(st.features.pantry_photo, true), 'S1 the server offers a pantry photo');
  let consent = null;
  await rejects(api.request('POST', '/api/vision/pantry', realPhoto()), 409, (e) => { consent = e.extra.consent; return consent.purpose === 'photos'; },
    'S2 the server asks for consent to its local AI');
  await api.request('POST', '/api/ai/consent', { provider_id: consent.provider_id, purpose: 'photos' });
  const got = await api.request('POST', '/api/vision/pantry', realPhoto());
  ok(() => assert.deepEqual(plain(got.items.map((i) => i.name)), ['Bananas', 'Apples']), 'S3 read by the server\'s local AI');
  const cands = got.items.flatMap((i) => i.candidates);
  ok(() => assert.ok(cands.length > 0 && cands.every((c) => api._food(c.id) && api._food(c.id).name === c.name)), 'S3 each food named by this phone\'s id');
  ok(() => assert.ok(onlyServer() && !log.some((r) => r.kind === 'ownAI' || r.kind === 'ai')), 'S4 never the own key or Apple\'s model');
  // a found item added to the pantry, which is the server's: its food is the same food there
  const pick = got.items[0].candidates[0];
  const added = await api.request('POST', '/api/pantry', { name: got.items[0].name, food_id: pick.id, packs: 1 });
  ok(() => assert.equal(added.food_id, pick.id), 'S5 added with the food it was linked to');
  const there = (await ask({ web: { method: 'GET', path: '/api/pantry' } })).json.items.find((i) => i.name === 'Bananas');
  ok(() => assert.equal(there.food_name, pick.name), 'S5 the same food on the server');
  // a recipe from the person's Mealie, checked and saved on the phone with its own foods
  const apps = await api.request('GET', '/api/recipe-apps');
  ok(() => assert.deepEqual(plain(apps.apps.map((a) => a.id)), ['mealie']), 'S6 the apps the person linked');
  const list = await api.request('GET', '/api/recipe-apps/mealie/recipes?q=chicken');
  ok(() => assert.deepEqual(plain(list.recipes.map((r) => r.id)), ['chicken-and-rice']), 'S7 the search');
  const draft = await api.request('GET', '/api/recipe-apps/mealie/recipes/chicken-and-rice');
  ok(() => assert.equal(draft.name, 'Chicken and rice'), 'S8 the recipe');
  const server = (await ask({ web: { method: 'GET', path: '/api/recipe-apps/mealie/recipes/chicken-and-rice' } })).json;
  ok(() => assert.deepEqual(plain(draft.lines.map((l) => [l.text, l.amount, l.unit])), server.lines.map((l) => [l.text, l.amount, l.unit])),
    'S8 the same lines, amounts and units as the web app');
  ok(() => assert.deepEqual(plain(draft.lines.map((l) => l.matches.map((m) => m.food.name))), server.lines.map((l) => l.matches.map((m) => m.food.name))),
    'S8 and the same foods, named by this phone\'s ids');
  ok(() => assert.ok(draft.lines.every((l) => l.matches.every((m) => api._food(m.food.id).name === m.food.name))), 'S8 each one a food here');
  const items = draft.lines.filter((l) => l.matches.length).map((l) => ({ food_id: l.matches[0].food.id, servings: l.matches[0].servings || 1 }));
  const meal = await api.request('POST', '/api/meals', { name: draft.name, items, servings_made: draft.servings_made, steps: draft.steps, source_url: null });
  ok(() => assert.deepEqual(meal.items.map((i) => api._food(i.food_id).name), draft.lines.filter((l) => l.matches.length).map((l) => l.matches[0].food.name)),
    'S9 saved with the foods the person saw');
}

await alone();
await fakePhoto();
await fakeRecipes();
if (RELAY) await real();
console.log(`server photo and recipes${RELAY ? ' (real server)' : ''}: ${checks} checks passed`);
process.exit(0);
