// js/fresh.js: the page takes the profile again when it may be old, never an older or a cached one, and never polls.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import test from 'node:test';

const source = readFileSync(new URL('../../app/static/js/fresh.js', import.meta.url), 'utf8');
const tick = () => new Promise((r) => setTimeout(r, 5));

function page({ device = false, mock = false } = {}) {
  let now = 1_000_000;
  const on = {};
  const log = { reads: 0, drawn: 0, days: 0, pulls: 0 };
  const server = { profile: { name: 'Sam', targets: { potassium_mg: 2000 }, updated_at: '2026-12-26T10:00:00Z' }, cached: false };
  const state = { me: {}, view: 'today', profile: structuredClone(server.profile), dayLoadedFor: '2026-12-26' };
  const listen = (type, fn) => { (on[type] ||= []).push(fn); };
  const window = { addEventListener: listen };
  const document = { visibilityState: 'visible', addEventListener: listen, querySelector: () => null };
  window.KH = { flags: { DEVICE: device, MOCK: mock || device }, state, $: () => null, router: { reload() {} },
    api: { profile: async () => { log.reads += 1; return structuredClone(server.profile); } },
    offline: { isOffline: () => false, servedOffline: () => (server.cached ? {} : null) },
    views: { profile: { takeFresh() { log.drawn += 1; } }, today: { loadDay() { log.days += 1; } } },
    mock: { serverAccount: { pull: async () => { log.pulls += 1; } } } };
  class FakeDate extends Date { static now() { return now; } }
  vm.runInContext(source, vm.createContext({ window, document, Date: FakeDate, console }));
  return { KH: window.KH, state, server, log, later: (ms) => { now += ms; }, fire: async (type) => { for (const fn of on[type] || []) fn(); await tick(); } };
}
const saveElsewhere = (p) => { p.server.profile = { ...p.server.profile, targets: { potassium_mg: 2300 }, updated_at: '2026-12-26T11:00:00Z' }; };

test('a target saved on another device shows when the tab is looked at again', async () => {
  const p = page();
  saveElsewhere(p);
  p.later(5000);
  await p.fire('visibilitychange');
  assert.equal(p.state.profile.targets.potassium_mg, 2300);
  assert.deepEqual([p.log.drawn, p.log.days, p.state.dayLoadedFor], [1, 1, null]);
});
test('a window that stayed in view reads it at the first tap after a minute, and does nothing on its own', async () => {
  const p = page();
  saveElsewhere(p);
  await p.fire('pointerdown');
  assert.equal(p.log.reads, 0);
  p.later(61000);
  await tick();
  assert.equal(p.log.reads, 0);
  await p.fire('pointerdown');
  assert.equal(p.state.profile.targets.potassium_mg, 2300);
  assert.ok(!/setInterval/.test(source));
});
test('opening Profile reads it, once', async () => {
  const p = page();
  saveElsewhere(p);
  p.later(20000);
  p.KH.fresh.opened('profile'); p.KH.fresh.opened('today'); p.KH.fresh.opened('settings');
  await tick();
  assert.deepEqual([p.log.reads, p.state.profile.targets.potassium_mg], [1, 2300]);
});
test('nothing new draws nothing; an older or a cached copy is not taken', async () => {
  const p = page();
  await p.KH.fresh.check();
  assert.equal(p.log.drawn, 0);
  p.server.profile = { ...p.server.profile, targets: {}, updated_at: '2026-12-26T09:00:00Z' };
  await p.KH.fresh.check();
  saveElsewhere(p);
  p.server.cached = true;
  assert.equal(await p.KH.fresh.read(), false);
  assert.equal(p.state.profile.targets.potassium_mg, 2000);
});
test('the app asks the server first; the demo never does', async () => {
  const app = page({ device: true });
  await app.KH.fresh.check();
  assert.equal(app.log.pulls, 1);
  const demo = page({ mock: true });
  demo.later(90000);
  await demo.fire('focus');
  assert.equal(demo.log.reads, 0);
});
test('an iPhone whose clock runs ahead still shows newer targets from the server', async () => {
  const p = page({ device: true });
  p.state.profile.updated_at = '2026-12-26T15:00:00Z'; // changed on the phone, by its own clock
  saveElsewhere(p); // later, but with the server's 11:00
  await p.KH.fresh.here();
  assert.equal(p.state.profile.targets.potassium_mg, 2300);
});
