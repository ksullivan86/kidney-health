#!/usr/bin/env node
// Which AI read a photo, and which are offered next (owner, 2026-12-25: "i am not seeing separate local and cloud options").
// js/engine/aijudge.js answeredBy and stillToTry, used by the photo sheet on the web and the iPhone (js/views/ai.js photoFlow).
// pytest (tests/test_ai_switch_ui.py) runs it. Exits 1 on any mismatch.
import assert from 'node:assert/strict';
import { loadDemo } from './demo_loader.mjs';

const { answeredBy, stillToTry } = loadDemo({ navigator: { userAgent: 'node', onLine: true, storage: {} }, globals: { KDL_PREVIEW: true } }).aiJudge;
const plain = (v) => JSON.parse(JSON.stringify(v));
const FELL_BACK = { cloud_fallback: { used: true, answered: true } };
let checks = 0;
function row(ticked, answer, asked, first, next, label) {
  checks += 1;
  const got = answeredBy(answer, asked, ticked);
  assert.equal(got, first, label);
  assert.deepEqual(plain(stillToTry(ticked, [got])), next, label);
}
// The new server names the AI; an older one does not, and the same answer must be filed the same way.
for (const old of [false, true]) {
  const by = (role, more = {}) => ({ status: 'ok', ...(old ? {} : { answered_by: role }), ...more });
  const tag = old ? ' (older server)' : '';
  row(['local', 'device'], by('local'), 'local', 'local', ['device'], `Local and This device${tag}`);
  row(['local', 'cloud', 'device'], by('local'), null, 'local', ['cloud', 'device'], `all three, Local answers${tag}`);
  row(['local', 'cloud', 'device'], by('cloud', FELL_BACK), null, 'cloud', ['local', 'device'], `all three, Local fails and Cloud answers${tag}`);
  row(['cloud', 'device'], by('cloud'), 'cloud', 'cloud', ['device'], `Cloud and This device${tag}`);
  row(['local', 'cloud'], by('local'), null, 'local', ['cloud'], `the web app, Local and Cloud${tag}`);
  row(['local', 'cloud'], by('cloud', FELL_BACK), null, 'cloud', ['local'], `the web app, Cloud as the fallback${tag}`);
}
// The phone's own fallbacks are named too: Apple's model, and the person's own AI, which is not one of the photo ticks.
row(['local', 'cloud', 'device'], { answered_by: 'device' }, null, 'device', ['local', 'cloud'], 'the server is away, this device answers');
row(['local', 'cloud'], { answered_by: 'own' }, null, 'own', ['local', 'cloud'], 'your own AI answers');
assert.deepEqual(plain(stillToTry(['local', 'cloud', 'device'], ['local', 'cloud', 'device'])), [], 'nothing twice');
console.log(`photo ai names: ${checks + 1} checks passed`);
