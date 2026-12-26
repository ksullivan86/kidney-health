// Profile shows one number for each nutrient. What was saved keeps its meaning, and a range nobody touched stays a range.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import test from 'node:test';

const source = readFileSync(new URL('../../app/static/js/views/profile.js', import.meta.url), 'utf8');
const start = source.indexOf('  const TO_REACH =');
const end = source.indexOf('  const noKidneyDisease', start);
assert.ok(start >= 0 && end > start);
const context = vm.createContext({});
vm.runInContext(source.slice(start, end), context);
const { targetKind, targetNumber } = context;
const from = (...args) => JSON.parse(JSON.stringify(context.targetFrom(...args)));

test('a new number: an amount to reach without kidney disease, a limit with it', () => {
  for (const key of ['potassium_mg', 'phosphorus_mg', 'fluid_ml', 'calcium_mg', 'protein_g']) assert.deepEqual(from(key, 100, null, false), { min: 100 });
  for (const key of ['potassium_mg', 'phosphorus_mg', 'fluid_ml', 'calcium_mg']) assert.equal(from(key, 100, null, true), 100);
  assert.deepEqual(from('protein_g', 56, null, true), { min: 56, max: 56 });
  for (const kidney of [true, false]) assert.equal(from('fat_g', 70, null, kidney), 70);
});
test('an untouched box keeps every saved shape', () => {
  for (const kidney of [true, false]) {
    for (const saved of [2500, { min: 2600 }, { max: 900 }, { min: 56, max: 56 }, { min: 56, max: 70 }]) {
      for (const key of ['potassium_mg', 'protein_g', 'fat_g', 'carbs_g']) assert.deepEqual(from(key, targetNumber(key, saved, kidney), saved, kidney), saved);
    }
  }
});
test('two boxes keep every saved shape, and moving between one box and two loses nothing', () => {
  const both = (...args) => JSON.parse(JSON.stringify(context.targetFromEnds(...args) ?? null));
  for (const saved of [null, 2500, { min: 2600 }, { max: 900 }, { min: 56, max: 56 }, { min: 56, max: 70 }]) {
    const { min, max } = context.targetEnds(saved);
    assert.deepEqual(both(min, max, saved), saved);
    for (const kidney of [true, false]) if (saved) assert.deepEqual(from('protein_g', targetNumber('protein_g', saved, kidney), both(min, max, saved), kidney), saved);
  }
  assert.deepEqual(both(60, 80, null), { min: 60, max: 80 });
  assert.deepEqual(both(60, null, { min: 56, max: 70 }), { min: 60 });
  assert.equal(both(null, 80, { min: 56, max: 70 }), 80);
});
test('a limit stays a limit and a goal stays a goal', () => {
  assert.equal(from('potassium_mg', 2000, 2500, false), 2000);
  assert.deepEqual(from('potassium_mg', 3000, { min: 2600 }, true), { min: 3000 });
  assert.equal(targetKind('potassium_mg', 2500, false), 'max');
});
test('a range shows the end that matters', () => {
  assert.equal(targetNumber('protein_g', { min: 56, max: 70 }, false), 56);
  assert.equal(targetNumber('protein_g', { min: 56, max: 70 }, true), 70);
  assert.equal(targetNumber('fat_g', { min: 40, max: 70 }, false), 70);
});
test('a new number replaces a range, and a mineral keeps its upper number', () => {
  assert.deepEqual(from('protein_g', 90, { min: 56, max: 70 }, false), { min: 90 });
  assert.equal(from('fat_g', 80, { min: 40, max: 70 }, false), 80);
  assert.deepEqual(from('calcium_mg', 1200, { min: 1000, max: 2500 }, false), { min: 1200, max: 2500 });
  assert.deepEqual(from('calcium_mg', 2600, { min: 1000, max: 2500 }, false), { min: 2600 });
});
test('an empty box is no target', () => { assert.equal(from('fat_g', null, 70, false), null); });
test('fiber is a goal to reach for everyone', () => {
  for (const kidney of [true, false]) {
    assert.deepEqual(from('fiber_g', 30, null, kidney), { min: 30 });
    assert.deepEqual(from('fiber_g', 35, { min: 30 }, kidney), { min: 35 });
    assert.equal(targetNumber('fiber_g', { min: 30, max: 50 }, kidney), 30);
  }
});
