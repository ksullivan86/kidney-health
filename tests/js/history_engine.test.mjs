// Worked examples for the arithmetic of the Health history page (app/static/js/engine/history.js, design note 64).
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import test from 'node:test';

const window = {};
vm.runInNewContext(readFileSync(new URL('../../app/static/js/engine/history.js', import.meta.url), 'utf8'), { window, Intl, Date, Math, Number });
const H = window.KH.healthHistory;
const plain = (v) => JSON.parse(JSON.stringify(v));
const near = (got, want, by = 1e-9) => assert.ok(Math.abs(got - want) <= by, `${got} is not ${want}`);
// The same "random" numbers on every run (mulberry32).
const dice = (seed) => () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };

test('a day with nothing recorded is a gap, never a zero', () => {
  const t = H.table({ start: '2026-03-01', end: '2026-03-05', series: { weight_kg: [[0, 80], [3, 79]], sodium_mg: [[1, 0], [2, 1500, 2]], from_the_future: [[0, 1]] } }, '2026-03-05');
  assert.deepEqual(plain(t.columns), { weight_kg: [80, null, null, 79, null], sodium_mg: [null, 0, 1500, null, null] });
  assert.equal(t.missing.sodium_mg.get(2), 2);
  near(H.mean(H.present(t.columns.weight_kg)), 79.5);
});

test('today’s running totals wait until the day is over, readings do not', () => {
  const t = H.table({ start: '2026-03-01', end: '2026-03-02', series: { calories_kcal: [[0, 1800], [1, 300]], weight_kg: [[1, 80]] } }, '2026-03-02');
  assert.deepEqual(plain(t.columns), { calories_kcal: [1800, null], weight_kg: [null, 80] });
});

test('eaten minus burned needs both numbers of a day', () => {
  const t = H.table({ start: '2026-03-01', end: '2026-03-03', series: { calories_kcal: [[0, 1800], [1, 2000]], burned_kcal: [[1, 2300], [2, 2200]] } }, '2026-03-04');
  assert.deepEqual(plain(t.columns.eaten_minus_burned), [null, -300, null]);
});

test('average, middle value, the middle half, and the latest lowest and highest day', () => {
  assert.deepEqual(plain(H.stats([4, null, 1, 3, 2, 1])), { n: 5, mean: 2.2, median: 2, q1: 1, q3: 3, low: 5, high: 0 });
  assert.equal(H.stats([null, null]), null);
});

test('the 7-day line needs three days and does not cross a long gap', () => {
  assert.deepEqual(plain(H.rolling([1, 2, 3, null, null, null, null, null, 9])), [null, null, 2, 2, 2, 2, null, null, null]);
});

test('direction a week: a straight line gives its own slope, a short stretch none', () => {
  near(H.slopePerWeek(Array.from({ length: 30 }, (_, i) => 80 - i * 0.1)), -0.7);
  assert.equal(H.slopePerWeek(Array.from({ length: 10 }, (_, i) => i)), null);
  assert.equal(H.slopePerWeek([1, ...new Array(20).fill(null), 2]), null);
});

test('weeks start on Monday, months on the first', () => {
  const origin = H.dayNumber('2026-02-27'); // a Friday
  assert.equal(H.weekdayOf(origin), 4);
  assert.deepEqual(plain(H.buckets([1, 3, 5, 7, null], origin, 'week')), [{ from: 0, to: 2, mean: 3, n: 3 }, { from: 3, to: 4, mean: 7, n: 1 }]);
  assert.deepEqual(plain(H.buckets([1, 3, 5, 7, null], origin, 'month')), [{ from: 0, to: 1, mean: 2, n: 2 }, { from: 2, to: 4, mean: 6, n: 2 }]);
  assert.deepEqual(plain(H.weekdays([1, 3, 5, 7, null, null, null, 2], origin)).map((d) => d.n), [1, 0, 0, 0, 2, 1, 1]);
});

test('a comparison needs five days on each side and a change past the usual ups and downs', () => {
  assert.equal(H.compare([1, 2, 3, 4], [1, 2, 3, 4, 5]), null);
  const wobble = [80, 80.4, 79.8, 80.2, 79.9, 80.1, 80.3, 79.7];
  const same = H.compare(wobble, wobble.map((v) => v + 0.05));
  assert.equal(same.clear, false);
  const moved = H.compare(wobble, wobble.map((v) => v - 2));
  assert.equal(moved.clear, true);
  near(moved.change, -2);
  assert.equal(H.compare([5, 5, 5, 5, 5], [5, 5, 5, 5, 5]).clear, false);
});

test('before and after: the day itself counts as after', () => {
  const col = [...new Array(10).fill(1), ...new Array(10).fill(2)].map((v, i) => v + (i % 2) * 0.01);
  const q = H.beforeAfter(col, 10, 10);
  assert.deepEqual([q.a.n, q.b.n], [10, 10]);
  near(q.change, 1);
});

test('days with something against the other days', () => {
  const q = H.split([1, 9, 1, 9, 1, 9, 1, 9, 1, 9, null], [false, true, false, true, false, true, false, true, false, true, true]);
  assert.deepEqual([q.a.mean, q.b.mean, q.a.n, q.b.n], [1, 9, 5, 5]);
});

test('slowly moving numbers count as fewer days', () => {
  const slow = Array.from({ length: 40 }, (_, i) => Math.floor(i / 10));
  assert.ok(H.lag1(slow) > 0.8);
  assert.ok(H.effectiveN(40, H.lag1(slow)) < 6);
  near(H.effectiveN(40, 0), 40);
});

test('rank correlation: a perfect order is 1 whatever its shape, ties share a rank', () => {
  assert.deepEqual(plain(H.ranks([10, 20, 20, 5])), [2, 3.5, 3.5, 1]);
  const next = dice(7);
  const a = Array.from({ length: 40 }, () => next());
  near(H.correlate(a, a.map((v) => v ** 3)).r, 1);
  near(H.correlate(a, a.map((v) => -v)).r, -1);
  assert.equal(H.correlate(a.slice(0, 20), a.slice(0, 20)), null); // too few days
  assert.equal(H.correlate(a, a.map(() => 5)), null); // never changes
  near(H.twoSided(1.959964), 0.05, 1e-5);
});

test('what moved with it finds a real link on the right day and leaves chance and relatives out', () => {
  const next = dice(11), n = 120;
  const noise = () => Array.from({ length: n }, () => next());
  const sodium = noise();
  const columns = { sodium_mg: sodium, calories_kcal: sodium.map((v) => v + next() * 0.1), systolic: sodium.map((_, i) => (i ? sodium[i - 1] : 0.5) + next() * 0.3), mood: noise(), strain: noise() };
  const found = H.movesWith(columns, 'sodium_mg');
  assert.deepEqual(plain(found.map((f) => [f.key, f.lag, f.strength])), [['systolic', 1, 'strong']]);
});

test('chance alone seldom gives a finding', () => {
  let found = 0;
  for (let seed = 1; seed <= 60; seed += 1) {
    const next = dice(seed * 97);
    const columns = Object.fromEntries(['weight_kg', 'systolic', 'sleep_minutes', 'strain', 'mood', 'calories_kcal'].map((k) => [k, Array.from({ length: 90 }, () => next())]));
    if (H.movesWith(columns, 'weight_kg').length) found += 1;
  }
  assert.ok(found <= 6, `${found} of 60`); // 5 % asked for
});

test('how numbers read, in the person’s own units', () => {
  const M = H.BY_KEY;
  assert.equal(H.format(M.calories_kcal, 1840.4), '1,840 kcal');
  assert.equal(H.format(M.weight_kg, 80), '176.4 lb');
  assert.equal(H.format(M.weight_kg, 80, { weight: 'kg' }), '80.0 kg');
  assert.equal(H.format(M.weight_kg, -0.5, {}, { diff: true }), '−1.1 lb');
  assert.equal(H.format(M.glucose_avg, 99, { glucose: 'mmol' }), '5.5 mmol/L');
  assert.equal(H.format(M.sleep_minutes, 425), '7 h 05 min');
  assert.equal(H.format(M.recovery_pct, 3, {}, { diff: true }), '+3%');
  assert.equal(H.format(M.calories_kcal, 0.2, {}, { diff: true }), '0 kcal');
  assert.equal(H.format(M.calories_kcal, null), '–');
});

test('every measure has a name, a unit, a group and a key of its own', () => {
  const groups = new Set(H.GROUPS.map((g) => g[0]));
  assert.equal(new Set(H.MEASURES.map((x) => x.key)).size, H.MEASURES.length);
  for (const x of H.MEASURES) assert.ok(x.label && x.unit && x.family && groups.has(x.group), x.key);
});

// ---- years (design note 66) ----
test('months from the server, by year, and the last 12 against the 12 before', () => {
  const t = H.monthTable({ start: '2023-11', months: 26, series: { weight_kg: [[0, 90, 10], [1, 88, 30], [2, 80, 1], [14, 78, 20], [25, 76, 20]], not_known: [[0, 1, 1]] } });
  assert.deepEqual(Object.keys(t.columns), ['weight_kg']);
  assert.equal(t.columns.weight_kg.length, 26);
  assert.equal(t.columns.weight_kg[3], null);
  assert.equal(H.monthAt('2023-11', 2), '2024-01');
  assert.deepEqual(plain(H.byYear(t.columns.weight_kg, t.start)), [{ year: 2023, mean: 88.5, n: 40 }, { year: 2024, mean: 80, n: 1 }, { year: 2025, mean: 77, n: 40 }]);
  const { now, before } = H.lastYears(t.columns.weight_kg);
  assert.deepEqual(plain(now), { mean: 77, n: 40 });
  assert.equal(before, null); // one day is not a year
});

test('bands count days, with an edge in the upper one and an empty month left empty', () => {
  const origin = H.dayNumber('2025-01-30');
  const col = [33, 34, 66, 67, ...new Array(30).fill(null)];
  const got = plain(H.bands(col, origin, 'month', 0, [34, 67]));
  assert.deepEqual(got.map((b) => [b.n, b.shares]), [[2, [0.5, 0.5, 0]], [2, [0, 0.5, 0.5]], [0, null]]);
});

test('the busiest three hours can run past midnight', () => {
  const hours = new Array(24).fill(0);
  hours[23] = 5; hours[0] = 3; hours[12] = 2;
  assert.deepEqual(plain(H.busiest(hours)), { from: 22, to: 1, share: 0.8 });
  assert.equal(H.busiest(new Array(24).fill(0)), null);
});

test('a temperature, and a change of one', () => {
  const M = H.BY_KEY;
  assert.equal(H.format(M.skin_temp_c, 33), '91.4 °F');
  assert.equal(H.format(M.skin_temp_c, 1, {}, { diff: true }), '+1.8 °F');
  assert.equal(H.format(M.skin_temp_c, 33, { weight: 'kg' }), '33.0 °C');
  assert.ok(!H.MEASURES.some((x) => x.key === 'active_day'));
});
