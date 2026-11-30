// Exercise the real device-mode routes with held bridge answers. Mapping and import boundaries are faked so these checks
// isolate connection lifetime; the existing phone_devices.mjs and device-map vectors cover the mapping and stored rows.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

async function auditDeviceLifecycle(source) {
  const deferred = () => { let resolve; const promise = new Promise(r => { resolve = r; }); return {promise, resolve}; };
  function setup(provider) {
    const routes = [], imports = [], reached = deferred(), held = deferred();
    let fetches = 0;
    class MockApi {
      _currentUser() { return {id: 1}; }
      _weightsOf() { return []; }
      _readingsOf() { return []; }
      _activity() { return {days: [], workouts: []}; }
    }
    const reply = (marker) => ({ok: true, now: 1234, json: JSON.stringify(provider === 'withings'
      ? {pages: [{measuregrps: [{marker}], timezone: 'UTC', updatetime: 1234}]}
      : {cycles: [{marker}], recoveries: [], sleeps: [], workouts: []})});
    const KH = {flags: {DEVICE: true}, mock: {MockApi,
      route: (method, path, handler) => routes.push({method, path, handler}),
      fail(status, detail) { throw Object.assign(new Error(detail), {status}); }},
      util: {todayStr: () => '2026-11-30'},
      deviceMap: {withingsReadings: (rows) => ({readings: rows, left_out: 0}),
        whoopDays: (cycles) => ({days: cycles, left_out: 0}),
        whoopWorkouts: () => ({workouts: [], left_out: 0})}};
    const window = {KH, webkit: {messageHandlers: {bridge: {postMessage: async request => {
      if (request.kind === 'deviceStatus') return {ok: true, providers: {withings: {app: true}, whoop: {app: true}}};
      if (request.kind === 'deviceFetch') {
        fetches++;
        if (fetches === 1) { reached.resolve(); return held.promise; }
        return reply('new');
      }
      if (request.kind === 'deviceDisconnect') return {ok: true, revoked: true};
      if (request.kind === 'deviceConnect') return {ok: true};
      return {error: 'not_paired'};
    }}}}};
    new Function('window', 'document', source)(window, undefined);
    const api = new MockApi();
    api._addDeviceReadings = (_user, _provider, rows) => {
      imports.push(...rows.map(x => x.marker));
      return {added: {weights: rows.length, readings: 0}, already_there: 0, skipped: 0};
    };
    api._addDeviceActivity = (_provider, days) => {
      imports.push(...days.map(x => x.marker));
      return {days: days.length, workouts: 0, updated: 0, skipped: 0};
    };
    api.request = (method, path) => {
      const [pathname, query = ''] = path.split('?');
      for (const route of routes) {
        if (route.method !== method) continue;
        const ids = typeof route.path === 'string' ? route.path === pathname ? [] : null : route.path.exec(pathname)?.slice(1);
        if (ids) return Promise.resolve(route.handler.call(api, {ids, qp: name => query.split('&').find(x => x.startsWith(name + '='))?.slice(name.length + 1) || null}));
      }
      throw new Error('No matching route');
    };
    api._devices().phone = {[provider]: {connected_at: '2026-11-01', status: 'active', seen: {existing: 1}, cursor: null}};
    return {api, KH, imports, held, reached, reply};
  }
  const results = [];
  for (const provider of ['withings', 'whoop']) {
    for (const change of ['disconnect_keep', 'disconnect_delete', 'reconnect', 'unchanged']) {
      const p = setup(provider);
      const pending = p.api.request('POST', '/api/devices/' + provider + '/sync');
      await p.reached.promise;
      if (change.startsWith('disconnect')) await p.api.request('DELETE', '/api/devices/' + provider + (change.endsWith('delete') ? '?delete_readings=true' : ''));
      if (change === 'reconnect') await p.api.request('POST', '/api/devices/' + provider + '/start');
      p.held.resolve(p.reply('old'));
      await pending;
      const expected = change === 'unchanged' ? ['old'] : change === 'reconnect' ? ['new'] : [];
      results.push({provider, change, expected, actual: [...p.imports], pass: JSON.stringify(expected) === JSON.stringify(p.imports)});
    }
  }
  for (const provider of ['withings', 'whoop']) for (const deleteRows of [false, true]) {
    const p = setup(provider), discovery = deferred(), serverReached = deferred();
    let offers = 0;
    p.KH.mock.serverApi = {
      offers() { if (++offers === 1) { serverReached.resolve(); return discovery.promise; } return Promise.resolve(false); },
      status: () => null
    };
    const pending = p.api.request('POST', '/api/device/devices/sync-due');
    await serverReached.promise;
    await p.api.request('DELETE', '/api/devices/' + provider + (deleteRows ? '?delete_readings=true' : ''));
    p.held.resolve(p.reply('old'));
    discovery.resolve(false);
    let error = null;
    try { await pending; } catch (e) { error = e.message; }
    results.push({provider, change: 'disconnect_during_discovery_' + deleteRows, expected: [], actual: [...p.imports], error,
      pass: !error && p.imports.length === 0});
  }
  return results;
}

const source = readFileSync(new URL('../../app/static/js/mock/devices.js', import.meta.url), 'utf8');
const results = await auditDeviceLifecycle(source);
for (const result of results) assert.equal(result.pass, true, JSON.stringify(result));
console.log(JSON.stringify({ok: true, checks: results.length}));
