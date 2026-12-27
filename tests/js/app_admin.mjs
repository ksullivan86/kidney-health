#!/usr/bin/env node
// Device mode: when the app shows the Server administration button (js/mock/server_admin.js) and what pressing it asks the
// app to open. Run by tests/test_app_admin_page.py.
import assert from 'node:assert/strict';
import { loadDemo } from './demo_loader.mjs';

const store = new Map();
const localStorage = { getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)), removeItem: (k) => store.delete(k) };
let app; // what the stand-in app answers
const asked = [];

function start() {
  const KH = loadDemo({ navigator: { userAgent: 'node', onLine: true, storage: {} }, globals: { KDL_PREVIEW: true, KDL_DEVICE: true, localStorage } });
  const global = new KH.constructor.constructor('return globalThis')();
  global.localStorage = localStorage;
  global.webkit = { messageHandlers: { bridge: { postMessage: async (r) => {
    asked.push(JSON.parse(JSON.stringify(r)));
    if (r.kind === 'serverInfo') return app.paired ? { ok: true, paired: true, server: app.server } : { ok: true, paired: false };
    if (r.kind === 'serverPage') return app.page;
    if (app.offline) return { error: 'offline' };
    return { ok: true, status: app.status || 200, json: JSON.stringify(app.about || {}) };
  } } } };
  const S = KH.mock.serverApi, B = KH.mock.serverAdmin;
  return { check: S.check, status: S.status, isAdmin: B.is, openAdmin: B.open, subscribe: B.subscribe };
}
const about = (person) => ({ account: 'a', ...(person ? { person } : {}) });
const home = 'https://food.example.org';

app = { paired: true, server: home, about: about({ name: ' Ana Diaz ', admin: true }), page: { ok: true } };
let A = start();
let told = 0;
A.subscribe(() => { told += 1; });
assert.equal(A.isAdmin(), false, 'nothing is known yet');
await A.check({ force: true });
assert.equal(A.isAdmin(), true, 'the server says admin');
assert.equal(A.status().about.name, 'Ana Diaz');
assert.equal(told, 1);

await A.openAdmin();
assert.deepEqual(asked.find((r) => r.kind === 'serverPage'), { kind: 'serverPage', page: 'admin' }, 'no address and no token from the page');
app.page = { error: 'busy' };
await assert.rejects(A.openAdmin(), /Another screen is open/);
app.page = { error: 'not_paired' };
await assert.rejects(A.openAdmin(), /not connected to a server/);

// The server can't be reached: the button stays, also after the app starts again, but not for another server.
app.offline = true;
await A.check({ force: true });
assert.equal(A.isAdmin(), true, 'offline: as the server last said');
A = start();
await A.check({ force: true });
assert.equal(A.isAdmin(), true, 'offline after a restart');
app.server = 'https://other.example.org';
await A.check({ force: true });
assert.equal(A.isAdmin(), false, 'another server never said so');
app = { ...app, server: home, offline: false };

// Not an admin any more, an older server, a token that only adds, or no server: no button.
await A.check({ force: true });
assert.equal(A.isAdmin(), true);
told = 0;
A.subscribe(() => { told += 1; });
app.about = about({ name: '', admin: false });
await A.check({ force: true });
assert.equal(A.isAdmin(), false, 'the role was taken away');
assert.equal(told, 1, 'the screen hears of it though the pairing did not change');
assert.equal(store.size, 0, 'and nothing is kept');
for (const change of [{ about: about(null) }, { about: about({ admin: 'yes' }) }, { status: 401 }, { status: 404 }, { paired: false }]) {
  app = { paired: true, server: home, about: about({ name: '', admin: true }), page: { ok: true }, ...change };
  await A.check({ force: true });
  assert.equal(A.isAdmin(), false, JSON.stringify(change));
}
console.log(JSON.stringify({ ok: true }));
