// The Hermes photo switch in Server administration does nothing without a Hermes provider, so it is shown only when there is one,
// when it is on, or when the server's AI providers could not be read. Runs loadServerSettings from js/views/settings.js on a fake page.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import test from 'node:test';
import { makePage } from './fake_page.mjs';

const source = readFileSync(new URL('../../app/static/js/views/settings.js', import.meta.url), 'utf8');
const start = source.indexOf('  // ---- Server settings (instance keys');
const end = source.indexOf('  function settingRow(key, item)');
assert.ok(start > 0 && end > start, 'the server settings markers are in settings.js');

async function rows(aiProviders, on = false) {
  const page = makePage();
  page.$('#set-server');
  const drawn = [];
  const settings = { 'ai.enabled': { value: true }, 'ai.vision_allow_agent': { value: on } };
  const context = vm.createContext({
    h: page.h, clear: page.clear, $: page.$, cache: {}, MOCK: false, REG: { BY_KEY: {} }, failed: () => page.h('p'), loading: () => page.h('p'),
    renderFood: () => {}, settingRow: (key) => { drawn.push(key); return page.h('div'); }, document: { getElementById: () => null },
    A: { adminSettings: async () => ({ settings }), aiProviders }, console,
  });
  await vm.runInContext(`(async () => {${source.slice(start, end)}\nawait loadServerSettings(); })()`, context);
  assert.ok(drawn.includes('ai.enabled'));
  return drawn.includes('ai.vision_allow_agent');
}
const providers = (...presets) => async () => ({ providers: presets.map((preset) => ({ preset })) });

test('hidden without a Hermes provider', async () => assert.equal(await rows(providers('openai', 'ollama')), false));
test('shown with one', async () => assert.equal(await rows(providers('openai', 'hermes')), true));
test('shown while it is on, so it can be turned off', async () => assert.equal(await rows(providers(), true), true));
test('shown when the providers could not be read', async () => assert.equal(await rows(async () => { throw new Error('offline'); }), true));
