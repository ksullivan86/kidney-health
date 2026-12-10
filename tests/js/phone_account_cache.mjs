// Real account-check and capability-cache modules, with the native bridge faked.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

async function auditPairingCache(apiSource, changesSource) {
  const results = [];
  for (const scenario of ['same_host_new_account', 'new_host_new_account', 'known_offline', 'known_add_only', 'known_missing_account', 'known_offline_force', 'known_add_only_force', 'known_missing_account_force', 'first_add_only', 'same_account', 'same_account_new_host', 'legacy_add_only_no_state', 'unpaired_no_state', 'sample']) {
    const failure = scenario.replace(/_force$/, '');
    let account = 'account-A', host = 'first.example', changed = false;
    const calls = [];
    const api = {_sample: scenario === 'sample', _entries: [{id: 1}],
      _serverChanges: {v: 1, account: scenario === 'first_add_only' ? null : account, host, ask: null, rows: {}, items: [], notices: [], cursor: '0'}};
    if (scenario.endsWith('no_state')) delete api._serverChanges;
    const KH = {flags: {DEVICE: true}, mock: {instance: api}};
    const window = {KH, webkit: {messageHandlers: {bridge: {postMessage: async request => {
      calls.push({kind: request.kind, path: request.path, account});
      if (request.kind === 'serverInfo') return scenario === 'unpaired_no_state' ? {ok: true, paired: false} : {ok: true, paired: true, server: host};
      if (request.path === '/push/v1/about') {
        if (changed && failure === 'known_offline') return {error: 'offline'};
        if (changed && (failure === 'known_add_only' || scenario === 'first_add_only' || scenario === 'legacy_add_only_no_state')) return {ok: true, status: 401, json: '{}'};
        return {ok: true, status: 200, json: JSON.stringify({
          ...(changed && failure === 'known_missing_account' ? {} : {account}), api_version: 1, sync: {changes: true}})};
      }
      return {ok: true, status: 200, json: '{}'};
    }}}}};
    new Function('window', apiSource)(window);
    new Function('window', changesSource)(window);
    await KH.mock.serverApi.check({force: true});
    if (scenario.includes('new_account')) account = 'account-B';
    if (scenario.startsWith('new_host') || scenario === 'same_account_new_host') host = 'second.example';
    changed = true;
    const allowed = await KH.mock.serverChanges.gate({force: scenario.endsWith('_force') || scenario.endsWith('no_state')});
    const expected = !scenario.includes('new_account') && !scenario.startsWith('known_');
    const ask = api._serverChanges?.ask;
    results.push({scenario, allowed, expected, cachedAccount: KH.mock.serverApi.status().about?.account || null,
      ask: ask && {account: ask.account, host: ask.host}, pass: allowed === expected
        && (!scenario.includes('new_account') || (ask && ask.account === account))
        && (!scenario.endsWith('no_state') || api._serverChanges === undefined)});
  }
  return results;
}

const apiSource = readFileSync(new URL('../../app/static/js/mock/server_api.js', import.meta.url), 'utf8');
const changesSource = readFileSync(new URL('../../app/static/js/mock/server_changes.js', import.meta.url), 'utf8');
const results = await auditPairingCache(apiSource, changesSource);
for (const result of results) assert.equal(result.pass, true, JSON.stringify(result));
console.log(JSON.stringify({ok: true, checks: results.length}));
