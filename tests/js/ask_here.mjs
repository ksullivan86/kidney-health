#!/usr/bin/env node
// Runs Ask's tools on this device's data (js/mock/ask_here.js) for tests/test_ask_here.py, which runs the same calls on the server.
//
//   echo '{"now": "2026-12-26T12:00:00", "setup": [{"method": "PUT", "path": "/api/profile", "body": {...}}], "calls": [{"tool": "get_today", "args": {}}]}' | node tests/js/ask_here.mjs
//   → {"setup": [answers], "calls": [{"result": {...}} | {"error": "..."} | {"pending": {...}, "questions": []}]}
//
// An empty account with the built-in foods of data/foods.json, as a new person has on the iPhone app and on a new server.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadDemo } from './demo_loader.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const { now, setup, calls, usda } = JSON.parse(readFileSync(0, 'utf8'));
const NOW = new Date(now).getTime(); // local time; the clock stands still, as in the test
class StoppedDate extends Date {
  constructor(...args) { super(...(args.length ? args : [NOW])); }
  static now() { return NOW; }
}
const KH = loadDemo({ globals: { Date: StoppedDate } });
KH.flags = { ...KH.flags, DEBUG: true };
const api = new KH.mock.MockApi({ foodsData: JSON.parse(readFileSync(join(ROOT, 'data', 'foods.json'), 'utf8')), seed: false });
KH.mock.instance = api;
if (usda) { // the iPhone app's USDA look-up, answered from the test's records
  KH.flags.DEVICE = true;
  KH.mock.device = { lookup: async (request) => (request.kind === 'usdaSearch' ? { ok: true, json: JSON.stringify({ foods: usda }) }
    : (() => { const hit = usda.find((f) => f.fdcId === request.fdcId); return hit ? { ok: true, json: JSON.stringify(hit) } : { error: 'not_found', message: 'gone' }; })()) };
}
const wire = (value) => JSON.parse(JSON.stringify(value === undefined ? null : value));
const done = { setup: [], calls: [] };
for (const step of setup) done.setup.push(wire(await api.handle(step.method, step.path, step.body)));
for (const { tool, args } of calls) {
  const before = JSON.stringify([api._entries, api._templates, api._foods.length, api._pantryState && api._pantryState()]);
  done.calls.push(wire(KH.askJudge.SAVE_TOOLS.includes(tool) ? await KH.mock.askHere.propose(api, tool, args, 'ask-request-1') : await KH.mock.askHere.runTool(api, tool, args)));
  if (JSON.stringify([api._entries, api._templates, api._foods.length, api._pantryState && api._pantryState()]) !== before) throw new Error(`${tool} wrote something`);
}
process.stdout.write(JSON.stringify(done));
