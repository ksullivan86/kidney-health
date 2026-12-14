// The pantry in the demo's export and import (js/mock/export.js, js/mock/import.js; app/account.py, app/data_import.py, design note
// 41 §4), run in Node: what the demo and the iPhone app with no server write, and that a fresh demo account takes it back. The server's
// side, and parity of every refusal, is tests/test_pantry_export.py and the "import" section of tests/js/run_vectors.mjs.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { loadDemo, newDemo } from './demo_loader.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const plain = (v) => JSON.parse(JSON.stringify(v ?? null));

function caller(api) {
  return (method, path, body) => {
    try { return { status: 200, body: plain(api.handle(method, path, body)) }; } catch (e) { return { status: e.status || 500, detail: e.detail || String(e) }; }
  };
}

const shown = (items) => items.map((i) => [i.name, i.food_name, i.place, i.packs, i.pack_g, i.open_g, i.tare_g, i.best_before, i.barcode]);

test('the demo exports its pantry and a fresh account imports it back', () => {
  const KH = loadDemo();
  const api = newDemo(KH);
  const call = caller(api);
  const soup = call('POST', '/api/foods', { name: 'My soup', serving_desc: '1 bowl', serving_g: 300, nutrients: { potassium_mg: 400 } }).body;
  const banana = call('GET', '/api/foods?q=banana%2C%20raw').body.foods.find((f) => f.source === 'builtin');
  assert.equal(call('POST', '/api/pantry', { name: 'Soup jars', food_id: soup.id, packs: 2, pack_g: 500, open_g: 320.04, best_before: '2027-03-01' }).status, 200);
  assert.equal(call('POST', '/api/pantry', { name: 'Bananas', food_id: banana.id, place: 'fridge', packs: 6 }).status, 200);
  assert.equal(call('POST', '/api/pantry', { name: '=Tin', place: 'freezer', barcode: '12345678' }).status, 200);

  const doc = call('GET', '/api/me/export.json').body;
  assert.deepEqual(Object.keys(doc).slice(-2), ['pantry', 'pantry_links']);
  assert.deepEqual(doc.pantry_links, []);
  assert.deepEqual(doc.pantry.map((i) => i.name), ['Soup jars', 'Bananas', '=Tin']);
  assert.deepEqual(Object.keys(doc.pantry[0]), ['id', 'name', 'food_id', 'food_name', 'place', 'unit', 'packs', 'pack_g', 'open_g', 'tare_g', 'best_before', 'barcode',
    'link_app', 'link_id', 'link_unit', 'created_at', 'updated_at']);
  assert.equal(doc.pantry[0].food_name, 'My soup');
  assert.ok(doc.builtin_foods.some((f) => f.id === banana.id), 'the banana can be found again by its FoodData Central number');
  const zip = api._exportArchive(new Date('2026-12-10T10:00:00Z'));
  const csv = zip.files.find(([name]) => name === 'pantry.csv')[1];
  assert.match(csv, /\r\n3,'=Tin,,,freezer,g,0,,,,,12345678,/);

  // a fresh account, no sample data: the dry run counts, the import keeps
  const KH2 = loadDemo();
  const foods = JSON.parse(readFileSync(join(ROOT, 'data', 'foods.json'), 'utf8'));
  const fresh = new KH2.mock.MockApi({ foodsData: foods, seed: false });
  KH2.mock.instance = fresh;
  const call2 = caller(fresh);
  const dry = call2('POST', '/api/me/import?dry_run=1', doc);
  assert.equal(dry.status, 200, dry.detail);
  assert.equal(dry.body.counts.pantry, 3);
  assert.deepEqual(call2('GET', '/api/pantry').body.items, [], 'a dry run keeps nothing');
  const done = call2('POST', '/api/me/import', doc);
  assert.equal(done.body.counts.pantry, 3);
  assert.deepEqual(shown(call2('GET', '/api/pantry').body.items), shown(call('GET', '/api/pantry').body.items));
  // the same file again, added: nothing new
  const again = call2('POST', '/api/me/import?merge=1', doc);
  assert.equal(again.body.counts.pantry, 0);
  assert.equal(again.body.already_there.pantry, 3);
});
