#!/usr/bin/env node
// The offline audit's fixes (ARCHITECTURE.md "M2: the offline outbox", design note 02 R5). The real js/offline.js and js/core.js
// run in the demo's V8 context (tests/js/demo_loader.mjs) with the demo API as the server.
//
//   node tests/js/offline_fixes.test.mjs        # exit 0 when every check passes
//
// What it pins:
//   * one person per page: a sync sends nothing while the session is someone else's (the page starts again as them) or
//     nobody's (the sign-in screen shows), never another person's items, and a 409 user_changed stops the run;
//   * offline Today equals the server's Today: a low treatment's carbohydrate is never warned about, the person's carb
//     tolerance counts, and a kidney-only profile has no meal carbohydrate alert;
//   * the person's own change whose answer was lost is done quietly (a 412 that shows the change applied; a 404 on a delete);
//   * the sync's batch has a timeout; "Clear offline data" counts conflicts and other people's waiting items.
// Python runs this file from tests/test_offline_fixes.py.
import { isDeepStrictEqual } from 'node:util';
import { loadDemo, newDemo } from './demo_loader.mjs';

let checks = 0;
const failures = [];
const plain = (v) => JSON.parse(JSON.stringify(v === undefined ? null : v));
function expect(label, got, want) {
  checks += 1;
  if (!isDeepStrictEqual(plain(got), plain(want))) failures.push({ label, got: plain(got), want: plain(want) });
}

async function scenario(name, run) {
  const nav = { userAgent: 'node', onLine: true };
  const KH = loadDemo({ extra: ['js/offline.js'], navigator: nav });
  const api = newDemo(KH);
  api._entries = []; api._nextEntryId = 1;
  KH.state.me = { id: 1, username: 'demo' };
  const date = KH.util.todayStr();
  const food = (q) => api.handle('GET', `/api/foods?q=${encodeURIComponent(q)}&limit=1`).foods[0];
  const calls = [];
  const told = { userChanged: 0, signIn: 0 };
  KH.auth.onUserChanged = () => { told.userChanged += 1; };
  KH.auth.onUnauthorized = () => { told.signIn += 1; };
  // session.user: who GET /api/auth/status says is signed in (the demo's person, someone else, or nobody).
  const session = { user: 'self' };
  // fail['POST /api/log/batch'] = ApiError: that request is refused before the server takes it.
  const fail = {};
  // hold('PUT /api/log/1') → { reached, lose() }: applied by the server now, its answer lost (a 503) when lose() is called.
  const holds = [];
  function hold(what) {
    let reached; let open;
    const h = { what, reached: new Promise((r) => { reached = r; }), gate: new Promise((r) => { open = r; }) };
    h.arrive = reached; h.lose = () => open();
    holds.push(h);
    return h;
  }
  const request = api.request.bind(api);
  api.request = async (method, path, body, headers) => {
    calls.push(`${method} ${path}`);
    if (method === 'GET' && path === '/api/auth/status' && session.user !== 'self') {
      const st = api.handle(method, path);
      return { ...st, user: session.user === null ? null : { ...st.user, id: session.user } };
    }
    if (fail[`${method} ${path}`]) throw fail[`${method} ${path}`];
    const at = holds.findIndex((x) => x.what === `${method} ${path}`);
    if (at < 0) return request(method, path, body, headers);
    const [h] = holds.splice(at, 1);
    api.handle(method, path, body === undefined ? undefined : JSON.parse(JSON.stringify(body)), headers);
    h.arrive();
    await h.gate;
    throw new KH.mock.ApiError(503, 'the answer was lost');
  };
  const writes = () => calls.filter((c) => !c.startsWith('GET'));
  try {
    await run({ KH, api, nav, date, food, calls, writes, told, session, fail, hold });
  } catch (e) {
    checks += 1;
    failures.push({ label: `${name}: threw`, got: String((e && e.stack) || e), want: 'no exception' });
  }
}

// ---------------------------------------------------------------------------------------------------------------------
// 1. One person per page
// ---------------------------------------------------------------------------------------------------------------------
await scenario('someone else signed in on this browser: nothing is sent, the page starts again', async ({ KH, nav, date, food, writes, told, session }) => {
  nav.onLine = false;
  await KH.api.addEntry({ date, meal: 'snack', food_id: food('apple juice').id, servings: 1, purpose: 'hypo', note: 'low at 3' });
  nav.onLine = true;
  session.user = 2;
  const r = await KH.offline.syncNow();
  expect('the run stops before sending', [r.sent, r.stopped, r.session], [0, true, 'other']);
  expect('nothing reached the server under the other sign-in', writes(), []);
  expect('the page is told to start again as the person signed in now', told.userChanged, 1);
  expect('the entry still waits for its owner', (await KH.offline.items()).length, 1);
});

await scenario('the session ended with something waiting: the sign-in screen, nothing sent', async ({ KH, nav, date, food, writes, told, session }) => {
  nav.onLine = false;
  await KH.api.addEntry({ date, meal: 'snack', food_id: food('apple').id, servings: 1 });
  nav.onLine = true;
  session.user = null;
  const r = await KH.offline.syncNow();
  expect('stopped, nothing sent', [r.sent, r.session, writes()], [0, 'none', []]);
  expect('the sign-in screen is shown (not a silent "1 to sync")', told.signIn, 1);
  session.user = 'self';
  const again = await KH.offline.syncNow();
  expect('signed in again: it is sent', [again.sent, (await KH.offline.items()).length], [1, 0]);
});

await scenario('a 401 during the run asks the person to sign in', async ({ KH, nav, date, food, told, fail }) => {
  nav.onLine = false;
  await KH.api.addEntry({ date, meal: 'snack', food_id: food('apple').id, servings: 1 });
  nav.onLine = true;
  fail['POST /api/log/batch'] = new KH.mock.ApiError(401, 'Sign in required');
  const r = await KH.offline.syncNow();
  expect('stopped, the entry waits', [r.stopped, (await KH.offline.items()).length], [true, 1]);
  expect('the sign-in screen is shown', told.signIn, 1);
});

await scenario('a 409 user_changed during the run stops it and starts the page again', async ({ KH, nav, date, food, told, fail }) => {
  nav.onLine = false;
  await KH.api.addEntry({ date, meal: 'snack', food_id: food('apple').id, servings: 1 });
  nav.onLine = true;
  fail['POST /api/log/batch'] = new KH.mock.ApiError(409, 'Someone else is signed in on this browser now.', { user_changed: true });
  const r = await KH.offline.syncNow();
  expect('stopped, never marked "not saved"', [r.stopped, (await KH.offline.items()).map((i) => i.state)], [true, ['pending']]);
  expect('the page is told to start again', told.userChanged, 1);
});

await scenario('another person\'s waiting items are never sent, only counted', async ({ KH, nav, date, food, writes }) => {
  nav.onLine = false;
  KH.state.me = { id: 2, username: 'someone' };
  await KH.api.addEntry({ date, meal: 'dinner', food_id: food('apple').id, servings: 2, note: 'their note' });
  KH.state.me = { id: 1, username: 'demo' };
  await KH.api.addEntry({ date, meal: 'lunch', food_id: food('apple').id, servings: 1 });
  expect('this page lists only its own person\'s item', (await KH.offline.items()).map((i) => i.body.meal), ['lunch']);
  const day = await KH.api.day(date);
  expect('Today offline shows only its own person\'s entry', day.entries.map((e) => e.meal), ['lunch']);
  expect('the other person\'s item is counted', await KH.offline.othersWaiting(), 1);
  const text = await KH.offline.lossText();
  expect('Clear offline data names it without its content', [text.includes('another person'), text.includes('their note'), text.includes('dinner')], [true, false, false]);
  nav.onLine = true;
  const r = await KH.offline.syncNow();
  expect('only this person\'s entry is sent', [r.sent, writes()], [1, ['POST /api/log/batch']]);
  expect('the other person\'s item still waits for its owner', await KH.offline.othersWaiting(), 1);
});

// ---------------------------------------------------------------------------------------------------------------------
// 2. Offline Today equals the server's Today
// ---------------------------------------------------------------------------------------------------------------------
const FIGURES = ['totals', 'planned_totals', 'projected_totals', 'status', 'projected_status', 'meals', 'planned_meals', 'alerts',
  'projected_alerts', 'counts', 'unknown', 'planned_unknown', 'projected_unknown', 'meal_unknown', 'planned_meal_unknown', 'carb_tolerance_g'];
// Saves the day while online, adds `offline` while offline, and compares what Today shows with what the server answers
// once it is synced.
async function sameToday(label, { KH, api, nav, date }, offline, { snapshot = true } = {}) {
  KH.state.profile = await KH.api.profile();
  if (snapshot) await KH.api.day(date);
  else await KH.api.day(KH.util.addDays(date, -1)); // a copy of another day only
  for (const body of offline) await KH.api.food(body.food_id); // this device has seen the food (as after a search)
  nav.onLine = false;
  for (const body of offline) await KH.api.addEntry({ date, ...body });
  const shown = await KH.api.day(date);
  nav.onLine = true;
  await KH.offline.syncNow();
  const server = api.handle('GET', `/api/log?date=${date}`);
  for (const k of FIGURES) expect(`${label}: offline Today's ${k} equals the server's`, shown[k], server[k]);
  return { shown, server };
}
const carbAlerts = (day) => (day.alerts || []).filter((a) => /carbohydrate/i.test(a.message || '')).map((a) => a.message);

await scenario('a low treatment logged offline is never warned about', async (ctx) => {
  const { api, date, food } = ctx;
  api.handle('POST', '/api/log', { date, meal: 'lunch', food_id: food('apple').id, servings: 2 }); // 50 g of a 65 g goal
  const { shown } = await sameToday('a low treatment', ctx, [{ meal: 'lunch', food_id: food('apple juice').id, servings: 2, purpose: 'hypo' }]);
  expect('no lunch carbohydrate alert offline', carbAlerts(shown), []);
});

await scenario('the 10 g carb tolerance counts offline', async (ctx) => {
  const { api, date, food } = ctx;
  api.handle('POST', '/api/log', { date, meal: 'lunch', food_id: food('apple').id, servings: 2 });
  const { shown } = await sameToday('within the tolerance', ctx, [{ meal: 'lunch', food_id: food('apple').id, servings: 0.75 }]); // 69 g of 65
  expect('within 10 g over the goal: no alert', carbAlerts(shown), []);
  expect('the tolerance is the person\'s', shown.carb_tolerance_g, 10);
});

await scenario('a day this device has no copy of takes the tolerance from another day', async (ctx) => {
  const { food } = ctx;
  const { shown } = await sameToday('no copy of the day', ctx, [{ meal: 'lunch', food_id: food('apple').id, servings: 2.75 }], { snapshot: false }); // 69 g
  expect('no alert within the tolerance', carbAlerts(shown), []);
});

await scenario('a kidney-only profile gets no meal carbohydrate alert offline', async (ctx) => {
  const { api, date, food } = ctx;
  api.handle('PUT', '/api/profile', { diabetes: 'none' });
  const { shown } = await sameToday('kidney only', ctx, [{ meal: 'lunch', food_id: food('apple').id, servings: 5 }]); // 125 g
  expect('no meal carbohydrate alert', carbAlerts(shown).filter((m) => /lunch/i.test(m)), []);
});

await scenario('over the goal and the tolerance: the same alert as the server', async (ctx) => {
  const { date, food } = ctx;
  const { shown } = await sameToday('over', ctx, [{ meal: 'lunch', food_id: food('apple').id, servings: 4 }]); // 100 g
  expect('one lunch alert', carbAlerts(shown).filter((m) => /lunch/i.test(m)).length, 1);
});

// ---------------------------------------------------------------------------------------------------------------------
// 3. The person's own change whose answer was lost
// ---------------------------------------------------------------------------------------------------------------------
await scenario('an edit applied by the server whose answer was lost is done, not a conflict', async ({ KH, api, nav, date, food, hold }) => {
  const made = api.handle('POST', '/api/log', { date, meal: 'lunch', food_id: food('apple').id, servings: 1 });
  await KH.api.day(date);
  nav.onLine = false;
  await KH.api.updateEntry(made.id, { servings: 2, note: 'bigger' }, made);
  nav.onLine = true;
  const h = hold(`PUT /api/log/${made.id}`);
  const first = KH.offline.syncNow();
  await h.reached; h.lose();
  expect('the run stops on the lost answer', (await first).stopped, true);
  const r = await KH.offline.syncNow();
  expect('then a 412 that shows the change applied: done quietly', [r.conflicts, r.sent, r.failed], [0, 0, 0]);
  expect('nothing waits, no card', [(await KH.offline.items()).length, KH.offline.counts().conflict], [0, 0]);
  const server = api._entryView(api._entry(made.id));
  expect('the server has the change once', [server.servings, server.note], [2, 'bigger']);
});

await scenario('an edit of a low treatment whose answer was lost is done too', async ({ KH, api, nav, date, food, hold }) => {
  const made = api.handle('POST', '/api/log', { date, meal: 'snack', food_id: food('apple juice').id, servings: 1, purpose: 'hypo' });
  await KH.api.day(date);
  nav.onLine = false;
  await KH.api.updateEntry(made.id, { servings: 1.5 }, made);
  nav.onLine = true;
  const h = hold(`PUT /api/log/${made.id}`);
  const first = KH.offline.syncNow();
  await h.reached; h.lose(); await first;
  const r = await KH.offline.syncNow();
  expect('no conflict, nothing waits', [r.conflicts, (await KH.offline.items()).length], [0, 0]);
});

await scenario('another device\'s change is still a conflict', async ({ KH, api, nav, date, food }) => {
  const made = api.handle('POST', '/api/log', { date, meal: 'lunch', food_id: food('apple').id, servings: 1 });
  await KH.api.day(date);
  nav.onLine = false;
  await KH.api.updateEntry(made.id, { servings: 2 }, made);
  api.handle('PUT', `/api/log/${made.id}`, { servings: 3 });
  nav.onLine = true;
  const r = await KH.offline.syncNow();
  expect('a conflict card', [r.conflicts, KH.offline.counts().conflict], [1, 1]);
  expect('pendingCount counts it', await KH.offline.pendingCount(), 1);
  expect('Clear offline data says it waits for a decision', (await KH.offline.lossText()).includes('choose which version to keep'), true);
});

await scenario('a delete whose answer was lost and then 404s is dropped quietly', async ({ KH, api, nav, date, food, hold }) => {
  const made = api.handle('POST', '/api/log', { date, meal: 'lunch', food_id: food('apple').id, servings: 1 });
  await KH.api.day(date);
  nav.onLine = false;
  await KH.api.deleteEntry(made.id, made);
  nav.onLine = true;
  const h = hold(`DELETE /api/log/${made.id}`);
  const first = KH.offline.syncNow();
  await h.reached; h.lose(); await first;
  const r = await KH.offline.syncNow();
  expect('no "no longer exists" message, nothing waits', [r.gone, r.failed, (await KH.offline.items()).length], [0, 0, 0]);
  expect('the entry is gone on the server', api._entry(made.id) || null, null);
});

// ---------------------------------------------------------------------------------------------------------------------
// 5. Timeouts
// ---------------------------------------------------------------------------------------------------------------------
await scenario('the sync\'s batch gives up after 20 s, a single log write after 6 s', async ({ KH }) => {
  expect('timeouts', [KH.net.timeoutFor('POST', '/api/log/batch'), KH.net.timeoutFor('POST', '/api/log'), KH.net.timeoutFor('GET', '/api/auth/status')],
    [20000, 6000, 6000]);
});

if (failures.length) {
  for (const f of failures.slice(0, 30)) console.error(`MISMATCH ${f.label}\n   got:  ${JSON.stringify(f.got)}\n   want: ${JSON.stringify(f.want)}`);
  console.error(`\n${failures.length} of ${checks} checks failed (tests/js/offline_fixes.test.mjs)`);
  process.exit(1);
}
console.log(`offline fixes: ${checks} checks passed`);
process.exit(0);
