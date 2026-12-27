#!/usr/bin/env node
// Siri on the phone's own log (design note 67): js/engine/voice.js reads the words, js/mock/voice.js asks, saves and says it back.
// Run by pytest (tests/test_voice.py) against the whole demo engine in device mode with a fake IndexedDB.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';
import { loadDemo } from './demo_loader.mjs';
import { createFakeIndexedDB } from './fake_idb.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const FOODS = JSON.parse(readFileSync(join(ROOT, 'data', 'foods.json'), 'utf8'));
const CLONE = `return (function clone(v) { if (v === null || typeof v !== 'object') return v; const t = Object.prototype.toString.call(v);
  if (t === '[object Map]') return new Map([...v].map(([k, x]) => [clone(k), clone(x)])); if (t === '[object Set]') return new Set([...v].map(clone));
  if (Array.isArray(v)) return v.map(clone); const o = {}; for (const k of Object.keys(v)) o[k] = clone(v[k]); return o; })`;

let n = 0;
async function phone({ bridge = null, setup = true, idb = createFakeIndexedDB() } = {}) {
  const KH = loadDemo({ globals: { KDL_PREVIEW: true, KDL_DEVICE: true } });
  const global = new KH.constructor.constructor('return globalThis')();
  if (bridge) global.webkit = { messageHandlers: { bridge: { postMessage: async (r) => bridge(r) } } };
  const api = new KH.mock.MockApi({ foodsData: FOODS, seed: false });
  KH.mock.instance = api;
  KH.mock.local._useIndexedDB(idb.page(new KH.constructor.constructor(CLONE)()));
  await KH.mock.local.boot();
  if (setup) api._deviceSetup = { done: true };
  const raw = async (req) => JSON.parse(await global.KHDevice.voice(JSON.stringify({ key: `k${++n}`, locked: false, answers: {}, ...req })));
  // Answers each question in turn, as the iPhone app does: a pick by its name, yes or no, or words.
  const say = async (req, ...replies) => {
    const key = `k${++n}`;
    const answers = {};
    const asked = [];
    for (;;) {
      const out = await raw({ ...req, key, answers });
      if (out.state !== 'ask') return { ...out, asked };
      asked.push(out);
      assert.ok(replies.length, `no reply left for: ${out.ask} ${JSON.stringify(out.options || '')}`);
      const reply = replies.shift();
      if (out.how === 'pick') {
        const o = out.options.find((x) => x.name === reply);
        assert.ok(o, `${reply} is not one of ${out.options.map((x) => x.name).join(' | ')}`);
        answers[out.slot] = o.id;
      } else answers[out.slot] = reply;
    }
  };
  const log = (text, ...r) => say({ op: 'log', text }, ...r);
  const entries = () => Array.from(api._entries, (e) => [e.food_name, Math.round(e.servings * 1000) / 1000, e.meal, e.status]);
  const food = (name) => { const f = api._foods.find((x) => x.name === name); assert.ok(f, name); return f; };
  const past = (name, back, servings = 1, meal = 'breakfast', extra = {}) => KH.request('POST', '/api/log', { date: KH.util.addDays(KH.util.todayStr(), -back), meal, food_id: food(name).id, servings, status: 'eaten', ...extra });
  return { KH, api, raw, say, log, entries, food, past, idb };
}

test('numbers, meals and amounts are read as people say them', () => {
  const V = loadDemo().voiceText;
  const eq = (a, b) => assert.deepEqual(JSON.parse(JSON.stringify(a)), b);
  for (const [said, want] of [['one and a half cups of rice', '1.5 cups of rice'], ['a couple of eggs', '2 eggs'], ['half a banana', '0.5 banana'],
    ['a hundred and fifty grams of chicken', '150 grams of chicken'], ['Twenty five grapes', '25 grapes'], ['two percent milk', '2% milk'],
    ['half and half', 'half and half'], ['three quarters of a cup of milk', '0.75 cup of milk'], ['one twenty over eighty', '120 over 80'],
    ['one eighty one point five', '181.5'], ['1,200 mg', '1200 mg'], ['one egg', '1 egg'], ['a dozen eggs', '12 eggs']]) assert.equal(V.digits(said), want, said);
  eq(V.heard('I had two eggs for breakfast in Kidney Health', 'Kidney Health'), { text: '2 eggs', meal: 'breakfast', special: null, low: false });
  eq(V.heard('I ate my planned lunch').special, { kind: 'planned', meal: 'lunch' });
  eq(V.heard('my usual').special, { kind: 'usual', meal: null });
  eq(V.portion('a cup of coffee'), { food: 'coffee', amount: 1, unit: 'cup', article: false });
  eq(V.portion('a banana'), { food: 'banana', amount: 1, unit: null, article: true });
  eq(V.portion('0.5 pound of chicken'), { food: 'chicken', amount: 0.5, unit: 'pound', article: false });
  eq(V.portion('2% milk'), { food: '2% milk', amount: null, unit: null, article: false });
  eq(V.pressure('one twenty over eighty'), { systolic: 120, diastolic: 80, pulse: null });
  eq(V.pressure('128 over 82 with a pulse of 70'), { systolic: 128, diastolic: 82, pulse: 70 });
  assert.equal(V.pressure('120'), null);
  assert.equal(V.weight('82.4 kilos', 'lb').kg, 82.4);
  assert.equal(V.weight('one eighty one', 'lb').kg, 82.1);
  assert.equal(V.weight('120 over 80', 'lb'), null);
});

test('a food named for certain with an amount is saved and said back', async () => {
  const p = await phone();
  const out = await p.log('2 slices of white bread for lunch');
  assert.equal(out.state, 'done', JSON.stringify(out));
  assert.equal(out.say, 'Logged for lunch: Bread, white, 2 slices.');
  assert.deepEqual(p.entries(), [['Bread, white', 2, 'lunch', 'eaten']]);
  assert.equal(p.idb.read('kdl-demo-local', 'state', 'current').state._entries.length, 1, 'stored before the answer');
});

test('several matches are asked, and None of these saves nothing', async () => {
  const p = await phone();
  const out = await p.log('two eggs', 'Egg, hard-boiled');
  assert.equal(out.say, `Logged for ${p.KH.util.defaultMealForNow()}: Egg, hard-boiled, 2 large.`);
  const none = await p.log('two eggs for lunch', 'None of these');
  // the egg this person has eaten is now the one meant
  assert.equal(none.state, 'done');
  const q = await phone();
  const no = await q.log('two eggs', 'None of these');
  assert.equal(no.state, 'stop'); assert.match(no.say, /Nothing was saved/); assert.equal(q.entries().length, 0);
});

test('the food and amount this person usually has come first', async () => {
  const p = await phone();
  await p.past('Milk, skim (nonfat)', 3, 0.5);
  const out = await p.log('milk for breakfast');
  assert.equal(out.asked.length, 0);
  assert.equal(out.say, 'Logged for breakfast: Milk, skim (nonfat), 1/2 cup.');
  // other words never fall back on a food that only shares one
  const choc = await p.raw({ op: 'log', text: 'chocolate milk' });
  assert.notEqual(choc.state, 'done');
});

test('a first time with no amount is confirmed, and no means no', async () => {
  const p = await phone();
  const no = await p.log('coffee', false);
  assert.match(no.asked[0].ask, /^Log Coffee, brewed, 1 cup, 8 fluid ounces for \w+\?$/);
  assert.equal(no.state, 'stop'); assert.equal(p.entries().length, 0);
  assert.equal((await p.log('coffee', true)).state, 'done');
  assert.equal(p.entries().length, 1);
});

test('an amount the food does not measure in is asked, never guessed', async () => {
  const p = await phone();
  const out = await p.log('10 blueberries', '0.25 cup');
  assert.match(out.asked.at(-1).ask, /How much Blueberries, raw\? One serving is 1\/2 cup/);
  assert.equal(out.say.includes('0.25 cup') || out.say.includes('1/4 cup'), true, out.say);
  assert.equal(p.entries()[0][1], 0.5);
  const bad = await p.log('10 blueberries', 'a few');
  assert.equal(bad.state, 'stop'); assert.equal(p.entries().length, 1);
});

test('ounces of a drink are fluid ounces, and grams are weighed', async () => {
  const p = await phone();
  await p.log('eight ounces of coffee');
  assert.equal(p.entries()[0][1], 1);
  const f = p.food('Bread, white');
  await p.log('58 grams of white bread');
  assert.equal(p.api._entries.at(-1).grams, 58); assert.equal(p.api._entries.at(-1).food_id, f.id);
});

test('two foods in one sentence, and one food with "and" in its name', async () => {
  const p = await phone();
  const out = await p.log('2 slices of white bread and a cup of brewed coffee for breakfast');
  assert.equal(out.state, 'done', JSON.stringify(out));
  assert.equal(p.entries().length, 2);
  const mac = await p.raw({ op: 'log', text: 'a cup of macaroni and cheese' });
  if (mac.state === 'ask' && mac.how === 'pick') assert.ok(mac.options.slice(0, -1).every((o) => /macaroni/i.test(o.name)), JSON.stringify(mac));
});

test('a very large amount is confirmed', async () => {
  const p = await phone();
  const out = await p.log('20 slices of white bread', false);
  assert.equal(out.state, 'stop'); assert.equal(p.entries().length, 0);
});

test('food that treats a low is saved at once with no warning', async () => {
  const p = await phone();
  const tablet = p.api._foods.find((f) => f.flags.includes('hypo_treatment') && /tablet/i.test(f.name));
  const out = await p.say({ op: 'log', item: `food:${tablet.id}|${tablet.name}` });
  assert.equal(out.asked.length, 0); assert.equal(out.state, 'done');
  assert.equal(p.api._entries[0].purpose, 'hypo');
  assert.doesNotMatch(out.say, /over|limit|avoid|high/i);
});

test('food said to be for a low is saved with no question', async () => {
  const V = loadDemo().voiceText;
  for (const t of ['juice for a low', 'juice to treat my low blood sugar', 'I was low and had juice', 'juice because I was low', 'juice for a hypo', 'I took juice to treat a low', "I'm low, I had juice"]) {
    assert.equal(V.heard(t).low, true, t); assert.equal(V.heard(t).text, 'juice', t);
  }
  for (const t of ['low fat milk', 'low sodium soup for lunch', 'milk, low fat']) assert.equal(V.heard(t).low, false, t);
  for (const t of ['juice for a low', '4 glucose tablets for my low', 'a banana for a low', 'hard candy to treat a low', 'honey for a low', 'half a cup of juice and glucose tablets for a low', 'milk because I was low',
    'glucose', 'glucose tablets', '4 glucose tablets', 'two glucose gels', 'some apple juice']) {
    const p = await phone();
    const out = await p.raw({ op: 'log', text: t, locked: true });
    assert.equal(out.state, 'done', `${t}: ${JSON.stringify(out)}`);
    assert.ok(p.api._entries.every((e) => e.purpose === 'hypo'), t);
    assert.doesNotMatch(out.say, /over|limit|avoid|warn/i);
  }
  const p = await phone();
  const out = await p.raw({ op: 'log', text: 'zorblax for a low' });
  assert.equal(out.state, 'stop'); assert.match(out.say, /Treat the low first and log it later/);
});

test('star fruit is logged and carries the app\'s own kidney warning', async () => {
  const p = await phone();
  const out = await p.log('star fruit', true);
  assert.equal(out.state, 'done', JSON.stringify(out)); assert.equal(p.entries().length, 1);
  if (p.KH.rules.EDITION === 'general') assert.doesNotMatch(out.say, /kidney/i); else assert.match(out.say, /kidney/i);
});

test('my usual breakfast needs two days, says what it is, and asks', async () => {
  const p = await phone();
  assert.match((await p.log('my usual breakfast')).say, /do not know your usual breakfast/);
  for (const d of [2, 5]) { await p.past('Coffee, brewed', d); await p.past('Bread, white', d, d === 2 ? 2 : 1); }
  await p.past('Egg, scrambled', 1);
  const out = await p.log('my usual breakfast', true);
  assert.match(out.asked[0].ask, /Coffee, brewed, 1 cup, 8 fluid ounces; and Bread, white, 2 slices/);
  assert.equal(p.api._entries.filter((e) => e.date === p.KH.util.todayStr()).length, 2);
  const before = p.entries().length;
  const locked = await p.say({ op: 'log', text: 'my usual breakfast', locked: true });
  assert.equal(locked.state, 'stop'); assert.doesNotMatch(locked.say, /Coffee|Bread/); assert.equal(p.entries().length, before);
});

test('a planned meal is marked as eaten, and undo plans it again', async () => {
  const p = await phone();
  await p.KH.request('POST', '/api/log', { date: p.KH.util.todayStr(), meal: 'lunch', food_id: p.food('Bread, white').id, servings: 2, status: 'planned' });
  assert.equal((await p.log('my planned lunch', true)).state, 'done');
  assert.equal(p.entries()[0][3], 'eaten');
  assert.equal((await p.say({ op: 'undo' }, true)).state, 'done');
  assert.equal(p.entries()[0][3], 'planned');
});

test('undo asks first, takes back only what Siri saved, and leaves what was changed since', async () => {
  const p = await phone();
  assert.match((await p.say({ op: 'undo' })).say, /nothing from Siri/);
  await p.past('Coffee, brewed', 0);
  await p.log('2 slices of white bread for lunch');
  assert.equal((await p.say({ op: 'undo' }, false)).state, 'stop'); assert.equal(p.entries().length, 2);
  const out = await p.say({ op: 'undo' }, true);
  assert.equal(out.asked[0].ask, 'Take off Bread, white from lunch?');
  assert.deepEqual(p.entries().map((e) => e[0]), ['Coffee, brewed']);
  assert.match((await p.say({ op: 'undo' })).say, /nothing from Siri/);
  await p.log('2 slices of white bread for lunch');
  await p.KH.request('PUT', `/api/log/${p.api._entries.at(-1).id}`, { servings: 1 });
  assert.match((await p.say({ op: 'undo' })).say, /You changed that/); assert.equal(p.entries().length, 2);
});

test('the same request asked again never saves twice', async () => {
  const p = await phone();
  const req = { op: 'log', key: 'same', text: '2 slices of white bread' };
  const a = await p.raw(req), b = await p.raw(req);
  assert.equal(a.say, b.say); assert.equal(p.entries().length, 1);
});

test('what is left uses the day\'s own targets and gives no advice', async () => {
  const p = await phone();
  assert.match((await p.say({ op: 'left', topic: 'all' })).say, /no daily targets|Left today/);
  p.api._profile.targets = { ...p.api._profile.targets, protein_g: { min: 70, max: 70 }, sodium_mg: { max: 100 }, potassium_mg: { max: 2000 } };
  await p.log('2 slices of white bread for breakfast');
  const f = p.food('Bread, white');
  const protein = await p.say({ op: 'left', topic: 'protein_g' });
  assert.equal(protein.say, `Protein: ${p.KH.rules.fmtNum(f.nutrients.protein_g * 2, 'protein_g')} of 70 grams. ${p.KH.rules.fmtNum(70 - f.nutrients.protein_g * 2, 'protein_g')} grams left.`.replace(' grams left', ' left'));
  const sodium = await p.say({ op: 'left', topic: 'sodium_mg' });
  assert.match(sodium.say, /over your limit\.$/);
  const all = await p.say({ op: 'left', topic: 'all' });
  assert.match(all.say, /milligrams of potassium/); assert.match(all.say, /Over your target: sodium by/);
  assert.doesNotMatch(all.say, /should|eat |insulin|units/i);
  const locked = await p.say({ op: 'left', topic: 'all', locked: true });
  assert.equal(locked.state, 'stop'); assert.doesNotMatch(locked.say, /\d/);
});

test('what is left is the number Today shows', async () => {
  const p = await phone();
  const set = (extra) => { p.api._profile = { ...p.api._profile, ...extra, targets: { phosphorus_mg: { min: 700, max: 4000 }, calcium_mg: { min: 10, max: 2500 } } }; };
  set({ ckd_stage: 'none', dialysis: 'none', transplant_date: null });
  await p.log('2 slices of white bread for breakfast');
  assert.match((await p.say({ op: 'left', topic: 'phosphorus_mg' })).say, /of 700 milligrams\. .* left\.$/); // an amount to reach
  assert.match((await p.say({ op: 'left', topic: 'calcium_mg' })).say, /You have reached your target\.$/);
  const all = await p.say({ op: 'left', topic: 'all' });
  assert.match(all.say, /Target reached: calcium\./); assert.doesNotMatch(all.say, /Over your target/);
  if (p.KH.rules.EDITION === 'general') return;
  set({ ckd_stage: '4' });
  assert.match((await p.say({ op: 'left', topic: 'phosphorus_mg' })).say, /of 700 to 4,?000 milligrams\. .* left to your max\.$/); // with kidney disease, the one to stay under
});

test('a min and a max the person set are both said', async () => {
  const p = await phone();
  const set = (min, max, extra = {}) => { p.api._profile = { ...p.api._profile, ckd_stage: 'none', dialysis: 'none', transplant_date: null, ...extra, targets: { potassium_mg: { min, max } } }; };
  const said = async () => (await p.say({ op: 'left', topic: 'potassium_mg' })).say;
  await p.past('Banana, raw', 0);
  set(2000, 3000); assert.match(await said(), /of 2,?000 to 3,?000 milligrams\. .* left to your min\.$/);
  set(100, 3000); assert.match(await said(), /You are on target\.$/);
  set(100, 200); assert.match(await said(), /over your max\.$/);
  if (p.KH.rules.EDITION === 'general') return;
  set(1000, 3000, { ckd_stage: '4' }); assert.match(await said(), /left to your max\.$/);
});

test('insulin and medicine are never logged', async () => {
  const p = await phone();
  for (const t of ['I took 5 units of insulin', '10 units of humalog for lunch', 'my metformin', '2.5 mg of tirzepatide']) {
    const out = await p.raw({ op: 'log', text: t });
    assert.equal(out.state, 'stop', t); assert.match(out.say, /Nothing was saved/);
  }
  assert.equal(p.entries().length, 0);
});

test('a number the food did not list is said', async () => {
  const p = await phone();
  p.api._profile.targets = { potassium_mg: { max: 2000 } };
  await p.KH.request('POST', '/api/log/quick', { date: p.KH.util.todayStr(), meal: 'lunch', name: 'Mystery bar', nutrients: { calories_kcal: 100 } });
  assert.match((await p.say({ op: 'left', topic: 'potassium_mg' })).say, /did not list potassium, so the real number is higher/);
});

test('water, weight, blood pressure and the shopping list, each with undo', async () => {
  const p = await phone();
  const water = await p.say({ op: 'water', item: 'glass' });
  assert.equal(water.say, 'Logged 8 fluid ounces of water, 237 milliliters.');
  assert.equal(p.KH.rules.roundNutrients(p.api._entries[0].nutrients).fluid_ml, 237);
  await p.say({ op: 'undo' }, true); assert.equal(p.entries().length, 0);

  const first = await p.say({ op: 'measure', kind: 'weight', text: 'one eighty one' }, true);
  assert.equal(first.say, 'Logged weight 181 pounds.');
  const odd = await p.say({ op: 'measure', kind: 'weight', text: '118' }, false);
  assert.equal(odd.state, 'stop'); assert.equal(p.api._weights.length, 1);
  assert.equal((await p.say({ op: 'measure', kind: 'weight', text: '180.6 pounds' })).asked.length, 0);
  await p.say({ op: 'undo' }, true); assert.equal(p.api._weights.length, 1);

  assert.equal((await p.say({ op: 'measure', kind: 'pressure', text: '120 over 80' })).say, 'Logged blood pressure 120 over 80.');
  const high = await p.say({ op: 'measure', kind: 'pressure', text: '190 over 100' });
  assert.ok(high.say.endsWith(p.KH.bodyRules.RED_FLAGS.blood_pressure.text), 'the handbook\'s own words');
  assert.equal((await p.say({ op: 'measure', kind: 'pressure', text: 'fine' })).state, 'stop');

  const list = await p.say({ op: 'list', text: 'milk, eggs and bread' });
  assert.match(list.say, /^Added to My list: milk, eggs and bread\.$/);
  assert.equal(p.api._shopState().items.length, 3);
  await p.say({ op: 'list', text: 'milk' }); await p.say({ op: 'undo' }, true);
  assert.equal(p.api._shopState().items.length, 3, 'milk was there before, so it stays');
});

test('on hemodialysis a weight is asked before or after', async () => {
  const p = await phone();
  if (p.KH.rules.EDITION === 'general') return; // Feed Me has no kidney fields
  p.api._profile.dialysis = 'hemodialysis';
  const out = await p.say({ op: 'measure', kind: 'weight', text: '80 kilos' }, true, 'Before dialysis');
  assert.equal(out.state, 'done', JSON.stringify(out)); assert.equal(p.api._weights[0].context, 'before_dialysis');
});

test('a food only USDA has is asked, then added; with USDA off nothing is saved', async () => {
  const off = await phone();
  assert.equal((await off.log('zzyzx berries', 'None of these')).state, 'stop');
  const record = { fdcId: 999001, description: 'Zzyzx berries, raw', dataType: 'Foundation', foodCategory: { description: 'Fruits and Fruit Juices' },
    foodNutrients: [{ nutrient: { number: '208' }, amount: 50 }, { nutrient: { number: '306' }, amount: 100 }] };
  const kinds = [];
  const p = await phone({ bridge: (r) => { kinds.push(r.kind); return r.kind === 'usdaSearch' ? { ok: true, json: JSON.stringify({ foods: [record] }) } : r.kind === 'usdaFood' ? { ok: true, json: JSON.stringify(record) } : { error: 'off' }; } });
  const out = await p.log('100 grams of zzyzx berries', 'Zzyzx berries, raw');
  assert.equal(out.state, 'done', JSON.stringify(out)); assert.equal(p.entries()[0][0], 'Zzyzx berries, raw');
  assert.ok(!kinds.some((k) => /off|ai|ask/i.test(k)), kinds.join());
});

test('names for one-sentence logging: spoken, unique, and none while locked', async () => {
  const p = await phone();
  await p.past('Coffee, brewed', 1); await p.past('Milk, skim (nonfat)', 1); await p.past('Milk, whole', 1);
  const { names } = await p.raw({ op: 'names' });
  const words = names.map((x) => x.name.toLowerCase());
  assert.equal(new Set(words).size, words.length); assert.ok(words.includes('coffee')); assert.ok(names.length <= 40);
  assert.deepEqual((await p.raw({ op: 'names', locked: true })).names, []);
  const coffee = names.find((x) => x.name === 'Coffee');
  assert.equal((await p.say({ op: 'log', item: coffee.id })).asked.length, 0);
  // the number now belongs to another food: the name decides
  const other = await p.say({ op: 'log', item: coffee.id.replace(/\d+/, String(p.food('Bread, white').id)) });
  assert.match(other.say, /Coffee/);
});

test('nothing happens before the setup, for odd requests, or in the web demo', async () => {
  const p = await phone({ setup: false });
  assert.match((await p.log('coffee')).say, /finish the setup/);
  assert.equal((await p.raw({ op: '__proto__' })).state, 'stop'); assert.equal((await p.raw({ op: 'log', key: '' })).state, 'stop');
  const KH = loadDemo();
  assert.equal(new KH.constructor.constructor('return typeof KHDevice')(), 'undefined');
});
