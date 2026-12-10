#!/usr/bin/env node
// Investigate the sync send boundary with synthetic data and a fake native bridge. No network is used.
// The native bridge fixture is pinned to the source below; update it when that contract changes.
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';

const root = new URL('../../', import.meta.url);
const read = path => readFileSync(new URL(path, root), 'utf8');
const native = read('ios/KidneyHealth/Services/ServerSync.swift').replace(/\r\n/g, '\n');
const nativeBlob = createHash('sha1').update('blob ' + Buffer.byteLength(native) + '\0').update(native).digest('hex');
if (nativeBlob !== 'fed5f33de8870e3091d24ef784a5d0b1d4cba468') {
  throw new Error('The native bridge changed. Review and update this fixture before interpreting its result.');
}

async function auditInflightPairing(apiSource, syncSource, changesSource, change) {
  const writes = [], calls = [];
  let account = 'account-A', flushes = 0;
  const row = {id: 1, client_id: '00000000-0000-4000-8000-000000000001',
    date: '2026-12-10', time: '07:00', kg: 70, context: 'morning', note: 'Fixture for account A'};
  const api = {_sample: false, _entries: [], _foods: [], _templates: [], _currentUser: () => ({id: 1}),
    _weightsOf: () => [row], _readingsOf: () => [], _labsOf: () => [], _symptomsOf: () => []};
  const KH = {flags: {DEVICE: true}, mock: {instance: api,
    local: {on: () => true, flush: async () => { if (++flushes === 1 && change) account = 'account-B'; return {}; }}}};
  const window = {KH, webkit: {messageHandlers: {bridge: {postMessage: async request => {
    calls.push({kind: request.kind, path: request.path, account});
    if (request.kind === 'serverInfo') return {ok: true, paired: true, server: 'same.example'};
    if (request.path === '/push/v1/about') return {ok: true, status: 200,
      json: JSON.stringify({account, api_version: 1, sync: {changes: true}})};
    if (request.kind === 'serverSyncCheck') return {ok: true, status: 200, json: '{"ok":true}'};
    if (request.kind === 'serverSync') {
      const body = JSON.parse(request.body);
      writes.push({account, body});
      return {ok: true, status: 200, json: JSON.stringify({added: {weights: body.weights?.length || 0}})};
    }
    return {ok: true, status: 200, json: '{}'};
  }}}}};
  // This fixture's serialized payload is ASCII, so one byte per code unit is sufficient for its size/hash checks.
  class Encoder { encode(value) { return Uint8Array.from([...String(value)].map(c => c.charCodeAt(0))); } }
  const timer = () => ({unref() {}});
  for (const source of [apiSource, syncSource, changesSource]) {
    new Function('window', 'document', 'TextEncoder', 'setTimeout', 'clearTimeout', 'setInterval', source)(
      window, undefined, Encoder, timer, () => {}, timer);
  }
  api._serverChanges = {...KH.mock.serverChanges._blank(), account, host: 'same.example', first: true, meals: true};
  KH.mock.serverChanges.afterSend = async () => {}; // isolate sending new rows; receiving is a separate phase
  const result = await KH.mock.serverSync.run();
  return {change, calls, writes, result};
}

const sources = ['server_api', 'server_sync', 'server_changes'].map(name => read('app/static/js/mock/' + name + '.js'));
const control = await auditInflightPairing(...sources, false);
const race = await auditInflightPairing(...sources, true);
console.log(JSON.stringify({
  synthetic: true, nativeBlob, nativeOrBrowserRun: false,
  control, race,
  reproduced: control.writes.length === 1 && control.writes[0].account === 'account-A'
    && race.writes.some(write => write.account === 'account-B')
}, null, 2));
