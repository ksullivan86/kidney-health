// Cook a batch (design note 43): the bowl shown before it is logged (js/engine/batch.js) and the demo's twin of app/batches.py
// (js/mock/batches.js) kept with the rest of the demo. Parity with the server is tests/data/batch_vectors.json. Run by
// tests/test_batches.py. No network.
import assert from 'node:assert/strict';
import test from 'node:test';
import { loadDemo, newDemo } from './demo_loader.mjs';

const plain = (x) => JSON.parse(JSON.stringify(x));

test('a bowl shown before logging is its share of the whole pot', () => {
  const KH = loadDemo();
  const batch = { total_g: 2000, totals: { calories_kcal: 1080, protein_g: 152, potassium_mg: 1250, fat_g: null },
    per_100g: { calories_kcal: 54, protein_g: 7.6, potassium_mg: 62, fat_g: null } };
  assert.deepEqual(plain(KH.batch.bowl(batch, 400)), { calories_kcal: 216, protein_g: 30.4, potassium_mg: 250, fat_g: null });
  assert.deepEqual(plain(KH.batch.bowl(batch, 0)), { calories_kcal: 0, protein_g: 0, potassium_mg: 0, fat_g: null });
});

test('the bowl that is logged adds up to what was shown, and a low treatment stays marked', () => {
  const KH = loadDemo();
  const api = newDemo(KH);
  const foods = api.handle('GET', '/api/foods?q=&limit=50').foods;
  const hypo = foods.find((f) => (f.flags || []).includes('hypo_treatment'));
  const other = foods.find((f) => !(f.flags || []).includes('hypo_treatment') && f.nutrients.calories_kcal > 0);
  assert.ok(hypo && other, 'the demo has a low treatment and another food');
  const batch = api.handle('POST', '/api/batches', { name: 'Pot', items: [{ food_id: other.id, servings: 4 }, { food_id: hypo.id, servings: 2 }], total_g: 1000 });
  const shown = KH.batch.bowl(batch, 250);
  const res = api.handle('POST', `/api/batches/${batch.id}/serve`, { grams: 250, date: '2026-12-13', meal: 'dinner' });
  const kcal = res.entries.reduce((sum, e) => sum + e.nutrients.calories_kcal, 0);
  assert.ok(Math.abs(kcal - shown.calories_kcal) <= 1, `${kcal} logged, ${shown.calories_kcal} shown`);
  assert.deepEqual(res.entries.map((e) => e.purpose), [null, 'hypo']);
  assert.equal(res.batch.left_g, 750);
  assert.ok(res.entries.every((e) => e.note === 'From Pot'));
});

test('batches are part of what the demo keeps', () => {
  const KH = loadDemo();
  const api = newDemo(KH);
  const food = api.handle('GET', '/api/foods?q=&limit=5').foods[0];
  api.handle('POST', '/api/batches', { name: 'Pot', items: [{ food_id: food.id, servings: 1 }], total_g: 500 });
  assert.equal(Object.keys(api).includes('_batches'), true); // js/mock/persist.js saves every key of the demo
  assert.equal(api._batches.rows.length, 1);
});
