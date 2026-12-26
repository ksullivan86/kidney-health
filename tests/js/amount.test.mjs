// Another unit in the food entry sheet (js/engine/amount.js): oz and lb for every food, volume only when the food's serving
// says what a volume weighs. Run by tests/test_kitchen_scale_ui.py. No network.
import assert from 'node:assert/strict';
import test from 'node:test';
import { loadDemo } from './demo_loader.mjs';

const plain = (x) => JSON.parse(JSON.stringify(x));
const ids = (KH, food) => plain(KH.amount.units(food).map((u) => u.id));

test('weight units for every food, exact by definition', () => {
  const KH = loadDemo();
  const oats = { serving_desc: '0.5 cup dry (40 g)', serving_g: 40 };
  assert.equal(KH.amount.toGrams(1, 'oz', oats), 28.3);
  assert.equal(KH.amount.toGrams(1, 'lb', oats), 453.6);
  assert.equal(KH.amount.toGrams(2.5, 'g', oats), 2.5);
  assert.equal(KH.amount.fromGrams(453.59237, 'lb', oats), 1);
  assert.equal(KH.amount.toGrams(-1, 'oz', oats), null);
  assert.equal(KH.amount.toGrams('x', 'oz', oats), null);
  assert.equal(KH.amount.toGrams(1, 'cup', { serving_desc: '1 medium (118 g)', serving_g: 118 }), null, 'no volume for a banana');
  assert.deepEqual(ids(KH, { serving_desc: '1 medium (118 g)', serving_g: 118 }), ['g', 'oz', 'lb']);
  assert.deepEqual(ids(KH, null), ['g', 'oz', 'lb']);
});

test('a serving in millilitres is counted at 1 g per mL, as the app already does', () => {
  const KH = loadDemo();
  const milk = { serving_desc: '1 bottle (500 mL)', serving_g: 500 };
  assert.deepEqual(ids(KH, milk), ['g', 'oz', 'lb', 'ml', 'floz', 'cup', 'tbsp', 'tsp']);
  assert.equal(KH.amount.toGrams(250, 'ml', milk), 250);
  assert.equal(KH.amount.toGrams(16, 'floz', milk), 473.2);
  assert.equal(KH.amount.toGrams(1, 'cup', milk), 236.6);
});

test('a serving in cups gives cups and the other volumes from it; a fraction is read', () => {
  const KH = loadDemo();
  const yogurt = { serving_desc: '1 cup (245 g)', serving_g: 245 };
  assert.equal(KH.amount.toGrams(1, 'cup', yogurt), 245);
  assert.equal(KH.amount.toGrams(1, 'tbsp', yogurt), 15.3); // 245 / 16
  assert.equal(KH.amount.toGrams(8, 'floz', yogurt), 245);
  const rice = { serving_desc: '1/2 cup (93 g)', serving_g: 93 };
  assert.equal(KH.amount.toGrams(1, 'cup', rice), 186);
  const butter = { serving_desc: '1 tbsp (14 g)', serving_g: 14 };
  assert.equal(KH.amount.toGrams(3, 'tsp', butter), 14);
  const juice = { serving_desc: '8 fl oz (240 g)', serving_g: 240 };
  assert.equal(KH.amount.toGrams(1, 'floz', juice), 30);
});

test('a drink reads in mL and fluid ounces: the 11 fl oz carton is 11 fl oz, not 11.46 oz', () => {
  const KH = loadDemo();
  const shake = { serving_desc: '1 shake (11 fl oz)', serving_g: 325, flags: ['counts_as_fluid'], quality: [{ code: 'ml_as_g', message: '' }] };
  assert.equal(KH.amount.isDrink(shake), true);
  assert.equal(KH.amount.fromGrams(325, 'floz', shake), 11);
  assert.equal(KH.amount.fromGrams(162.5, 'floz', shake), 5.49);
  assert.equal(KH.amount.isDrink({ serving_desc: '1 cup (245 g)', serving_g: 245, flags: ['counts_as_fluid'], quality: [] }), false);
  assert.equal(KH.amount.isDrink({ serving_desc: '1 bag (28 g)', serving_g: 28, flags: [], quality: [] }), false);
});
