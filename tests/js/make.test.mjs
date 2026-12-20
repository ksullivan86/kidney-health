// Make it (design note 40): the order a saved meal is made in, its pictures, grams to servings (js/engine/make.js), and the
// demo's twin of app/making.py (js/mock/meals.js). Run by tests/test_making.py. No network.
import assert from 'node:assert/strict';
import { readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { loadDemo, newDemo } from './demo_loader.mjs';

const plain = (x) => JSON.parse(JSON.stringify(x));
const PICS = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'app', 'static', 'img', 'make');
const item = (food_name, food_id, extra = {}) => ({ food_name, food_id, servings: 1, serving_g: 100, hidden: false, ...extra });
const names = (KH, meal) => plain(KH.make.steps(meal).map((s) => s.item.food_name));

test('overnight oats: dry things first, then the liquid, then fruit and toppings', () => {
  const KH = loadDemo();
  const meal = { name: 'Berry protein oats', items: [item('Blueberries', 1), item('Premier Protein shake', 2), item('Granola', 3), item('Rolled oats', 4), item('Chia seeds', 5), item('Greek yogurt', 6)] };
  assert.deepEqual(names(KH, meal), ['Rolled oats', 'Chia seeds', 'Premier Protein shake', 'Greek yogurt', 'Blueberries', 'Granola']);
});

test('a smoothie: liquid first, then soft things and greens, powder, fruit, frozen things and ice last', () => {
  const KH = loadDemo();
  const meal = { name: 'Green smoothie', items: [item('Ice cubes', 1), item('Frozen mango', 2), item('Protein powder', 3), item('Spinach', 4), item('Banana', 5), item('Almond milk', 6)] };
  assert.deepEqual(names(KH, meal), ['Almond milk', 'Banana', 'Spinach', 'Protein powder', 'Frozen mango', 'Ice cubes']);
});

test('the person\'s own order wins, and foods it does not name follow in the app\'s order', () => {
  const KH = loadDemo();
  const meal = { name: 'Oats', make_order: [3, 1], items: [item('Blueberries', 1), item('Milk', 2), item('Rolled oats', 3), item('Honey', 4)] };
  const steps = plain(KH.make.steps(meal));
  assert.deepEqual(steps.map((s) => s.item.food_name), ['Rolled oats', 'Blueberries', 'Milk', 'Honey']);
  assert.deepEqual(steps.map((s) => s.index), [2, 0, 1, 3]); // each step keeps its place in meal.items, for `amounts`
});

test('a deleted food is not a step', () => {
  const KH = loadDemo();
  const meal = { name: 'Oats', items: [item('Deleted food', 9, { hidden: true }), item('Rolled oats', 3)] };
  assert.deepEqual(names(KH, meal), ['Rolled oats']);
});

test('every picture the code names is drawn, and every drawing is used', () => {
  const KH = loadDemo();
  const files = new Set(readdirSync(PICS).filter((f) => f.endsWith('.svg')).map((f) => f.slice(0, -4)));
  const used = new Set();
  for (const name of ['ice', 'Premier Protein', 'oat milk', 'orange juice', 'coffee', 'water', 'peanut butter', 'protein powder', 'yogurt',
    'rolled oats', 'chia seeds', 'banana', 'strawberries', 'blueberries', 'spinach', 'avocado', 'honey', 'walnuts', 'apple', 'mango',
    'egg', 'tofu']) used.add(KH.make.picture(name));
  for (const meal of ['Smoothie', 'Overnight oats', 'Poke bowl', 'Chicken & rice']) used.add(KH.make.mealPicture({ name: meal }));
  for (const name of used) assert.ok(files.has(name), `img/make/${name}.svg is missing`);
  for (const file of files) assert.ok(used.has(file), `img/make/${file}.svg is never used`);
  assert.equal(KH.make.picture('Oat milk'), 'milk');
  assert.equal(KH.make.picture('Something new'), 'food');
});

test('grams and servings', () => {
  const KH = loadDemo();
  const oats = { servings: 1.5, serving_g: 40 };
  assert.equal(KH.make.targetGrams(oats), 60);
  assert.equal(KH.make.servingsFor(52, oats), 1.3);
  assert.equal(KH.make.servingsFor(10, { serving_g: 3 }), 3.333);
  assert.equal(KH.make.targetGrams({ servings: 1, serving_g: null }), null);
  assert.equal(KH.make.servingsFor(-1, oats), null);
});

function demo() {
  const KH = loadDemo({ globals: { atob: (s) => Buffer.from(s, 'base64').toString('latin1') } });
  const api = newDemo(KH);
  const call = (method, path, body) => {
    try { return { status: 200, body: plain(api.handle(method, path, body, {}) ?? null) }; } catch (e) { return { status: e.status || 500, detail: e.detail }; }
  };
  return { KH, api, call };
}

async function oatsMeal(call) {
  const ids = [];
  for (const q of ['banana', 'blueberries', 'milk']) ids.push(call('GET', `/api/foods?q=${q}&limit=1`).body.foods[0].id);
  const made = call('POST', '/api/meals', { name: 'Test oats', items: ids.map((food_id) => ({ food_id, servings: 1 })) });
  assert.equal(made.status, 200, JSON.stringify(made));
  return { meal: made.body, ids };
}

test('the demo keeps a photo, gives it back, and forgets it with the meal', async () => {
  const { call } = demo();
  const { meal } = await oatsMeal(call);
  assert.equal(meal.photo, null);
  assert.ok(meal.items.every((it) => typeof it.serving_g === 'number'));
  const jpeg = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3, 0xff, 0xd9]).toString('base64');
  const put = call('PUT', `/api/meals/${meal.id}/photo`, { jpeg });
  assert.equal(put.status, 200);
  assert.match(put.body.photo, /^[0-9a-f]{16}$/);
  assert.equal(call('GET', `/api/meals/${meal.id}/photo`).body.jpeg, jpeg);
  assert.equal(call('PUT', `/api/meals/${meal.id}/photo`, { jpeg: Buffer.from('PNG').toString('base64') }).status, 415);
  assert.equal(call('DELETE', `/api/meals/${meal.id}/photo`).status, 200);
  assert.equal(call('GET', `/api/meals/${meal.id}/photo`).status, 404);
  call('PUT', `/api/meals/${meal.id}/photo`, { jpeg });
  call('DELETE', `/api/meals/${meal.id}`);
  assert.equal(call('GET', `/api/meals/${meal.id}/photo`).status, 404);
});

test('the demo keeps the making order and logs what was put in', async () => {
  const { call } = demo();
  const { meal, ids } = await oatsMeal(call);
  assert.deepEqual(call('PUT', `/api/meals/${meal.id}/make-order`, { food_ids: [ids[2], ids[0]] }).body.make_order, [ids[2], ids[0]]);
  assert.equal(call('PUT', `/api/meals/${meal.id}/make-order`, { food_ids: [999999] }).status, 422);
  assert.equal(call('PUT', `/api/meals/${meal.id}/make-order`, { food_ids: null }).body.make_order, null);
  const made = call('POST', `/api/meals/${meal.id}/apply`, { date: '2026-12-10', meal: 'breakfast', status: 'planned', amounts: [1.1, 0, 2] });
  assert.equal(made.status, 200, JSON.stringify(made));
  assert.deepEqual(made.body.entries.map((e) => [e.food_id, e.servings]), [[ids[0], 1.1], [ids[2], 2]]);
  assert.equal(call('POST', `/api/meals/${meal.id}/apply`, { date: '2026-12-10', meal: 'breakfast', amounts: [1] }).status, 422);
  assert.equal(call('POST', `/api/meals/${meal.id}/apply`, { date: '2026-12-10', meal: 'breakfast', amounts: [0, null, 0] }).status, 422);
});

test('stock: a meal is ready when the pantry has every ingredient, else it names what is missing', () => {
  const KH = loadDemo();
  const meal = { items: [
    { food_id: 1, food_name: 'Oats', servings: 1, serving_g: 40 },
    { food_id: 2, food_name: 'Milk', servings: 1, serving_g: 240 },
    { food_id: 3, food_name: 'Banana', servings: 1, serving_g: 118 },
    { food_id: 4, food_name: 'Salt', servings: 1, serving_g: 1, hidden: true },
  ] };
  const pantry = [
    { food_id: 1, unit: 'g', on_hand_g: 30, packs: 0, open_g: 30 },
    { food_id: 1, unit: 'g', on_hand_g: 500, packs: 1, open_g: null }, // two items of one food add up
    { food_id: 2, unit: 'ml', on_hand_g: null, packs: 1, open_g: null }, // millilitres: having some is enough
    { food_id: null, unit: 'g', on_hand_g: 999 },
  ];
  const s = JSON.parse(JSON.stringify(KH.make.stock(meal, pantry)));
  assert.deepEqual(s, { ready: false, missing: [{ food_id: 3, name: 'Banana' }] });
  pantry.push({ food_id: 3, unit: 'g', on_hand_g: 118, packs: 1 });
  assert.equal(KH.make.stock(meal, pantry).ready, true);
  pantry[pantry.length - 1].on_hand_g = 100;
  assert.equal(KH.make.stock(meal, pantry).ready, false, 'not enough banana');
  assert.equal(KH.make.stock(meal, []).missing.length, 3);
});

test('stockGroup: ready, missing a few, or need to shop (owner, 2026-12-20)', () => {
  const KH = loadDemo();
  const meal = { items: [item('Oats', 1), item('Milk', 2), item('Banana', 3), item('Honey', 4), item('Salt', 5, { hidden: true })] };
  const g = (missing) => KH.make.stockGroup(meal, { ready: !missing.length, missing });
  assert.equal(g([]), 'ready');
  assert.equal(g([{ food_id: 3 }]), 'few');
  assert.equal(g([{ food_id: 3 }, { food_id: 4 }]), 'few', 'two of four');
  assert.equal(g([{ food_id: 2 }, { food_id: 3 }, { food_id: 4 }]), 'shop');
  const two = { items: [item('Bread', 1), item('Jam', 2)] };
  assert.equal(KH.make.stockGroup(two, { ready: false, missing: [{ food_id: 1 }, { food_id: 2 }] }), 'shop', 'everything missing');
  assert.equal(KH.make.stockGroup(two, KH.make.stock(two, [])), 'shop');
});
