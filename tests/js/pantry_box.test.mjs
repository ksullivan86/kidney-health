// Weighing the box (js/engine/pantry.js fullBox and openBox; owner, 2026-12-22).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const window = {};
new Function('window', readFileSync(new URL('../../app/static/js/engine/pantry.js', import.meta.url), 'utf8'))(window);
const P = window.KH.pantry;

test('a full box less the food in it is what the box weighs', () => {
  assert.deepEqual(P.fullBox(245.5, 205.5), { tare: 40 });
  assert.deepEqual(P.fullBox(205.5, 205.5), { tare: 0 });
  assert.deepEqual(P.fullBox(245.5, null), { problem: 'size' });
  assert.deepEqual(P.fullBox(150, 205.5), { problem: 'light' });
});
test('an opened box says what is left and what went', () => {
  const box = { packs: 0, pack_g: 200, open_g: 160, tare_g: 40 };
  assert.deepEqual(P.openBox(box, 165.3), { left: 125.3, packs: 0, open_g: 125.3, eaten: 34.7, over: false });
  assert.deepEqual(P.openBox(box, 38), { left: 0, packs: 0, open_g: null, eaten: 160, over: false });
  assert.equal(P.openBox(box, 210).eaten, 0); // more than before: nothing eaten
});
test('with no open pack counted, a full one was opened', () => {
  assert.deepEqual(P.openBox({ packs: 2, pack_g: 200, open_g: null, tare_g: 40 }, 200), { left: 160, packs: 1, open_g: 160, eaten: 40, over: false });
  assert.equal(P.openBox({ packs: 1, pack_g: null, open_g: null, tare_g: 40 }, 200).eaten, null);
});
test('without the weight of the box, what went is not known', () => {
  assert.deepEqual(P.openBox({ packs: 0, pack_g: 200, open_g: 160, tare_g: null }, 150), { left: 150, packs: 0, open_g: 150, eaten: null, over: false });
});
test('more than a full pack says a number is wrong', () => {
  assert.equal(P.openBox({ packs: 0, pack_g: 200, open_g: null, tare_g: 10 }, 240).over, true);
});
test('a check says what is not recorded, within a few grams', () => {
  const box = { packs: 0, pack_g: 500, open_g: 220, tare_g: 50 };
  assert.deepEqual([P.checkBox(box, 230).diff, P.checkBox(box, 230).same], [40, false]);
  assert.equal(P.checkBox(box, 267).same, true); // 3 g
  assert.equal(P.checkBox(box, 266.9).same, false);
  assert.equal(P.checkBox(box, 300).diff, -30);
  assert.equal(P.checkBox({ ...box, tare_g: null }, 230).problem, 'box');
  assert.equal(P.checkBox({ ...box, open_g: null, packs: 1, pack_g: null }, 230).problem, 'amount');
  assert.equal(P.checkBox({ ...box, open_g: null, packs: 1 }, 550).same, true); // an unopened pack
});
