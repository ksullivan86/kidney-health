// Peptides on the Health history page (js/engine/history.js addPeptides, changes, usualGap, daysSince; design note 65).
// Run: node --test tests/js/peptides_engine.test.mjs (tests/test_peptides.py runs it too).
import test from 'node:test';
import assert from 'node:assert/strict';
import { loadDemo } from './demo_loader.mjs';

const KH = loadDemo();
const H = KH.healthHistory;
const plain = (v) => JSON.parse(JSON.stringify(v));
const log = (date, amount, name = 'Tirzepatide', unit = 'mg') => ({ date, amount, name, unit });
const table = () => H.table({ start: '2025-03-01', end: '2025-03-30', first: '2025-03-01', series: { weight_kg: [[0, 80], [29, 78]] } }, '2025-03-30');

test('each peptide is a measure of what was logged, summed by day', () => {
  const t = H.addPeptides(table(), [log('2025-02-01', 1), log('2025-03-01', 2.5), log('2025-03-08', 2.5), log('2025-03-08', 0.25), log('2025-03-03', 250, 'BPC-157', 'mcg')]);
  const key = H.peptideKey('Tirzepatide');
  assert.deepEqual(plain(t.columns[key].slice(0, 8)), [2.5, null, null, null, null, null, null, 2.75]);
  assert.equal(H.format(H.BY_KEY[key], 2.75), '2.75 mg');
  assert.deepEqual([H.BY_KEY[key].group, H.BY_KEY[key].sparse, H.BY_KEY[key].label], ['peptides', true, 'Tirzepatide']);
  assert.ok(H.BY_KEY[H.peptideKey('bpc-157')]);
  H.addPeptides(table(), []);
  assert.equal(H.BY_KEY[key], undefined, 'nothing is left from another person or another load');
  assert.ok(!H.MEASURES.some((x) => x.group === 'peptides'));
});

test('a log in another unit is left out and counted, never converted', () => {
  const t = H.addPeptides(table(), [log('2025-03-01', 2500, 'X', 'mcg'), log('2025-03-08', 2.5, 'x', 'mg')]);
  const key = H.peptideKey('X');
  assert.equal(t.columns[key][0], null);
  assert.equal(t.columns[key][7], 2.5);
  assert.equal(t.otherUnits[key], 1);
});

test('a change is a first log or an amount that stays', () => {
  const at = (rows) => plain(H.changes(rows)).map((c) => [c.date, c.text]);
  assert.deepEqual(at([log('2025-03-01', 2.5), log('2025-03-08', 2.5), log('2025-03-15', 5), log('2025-03-22', 5)]),
    [['2025-03-01', 'Tirzepatide: first log'], ['2025-03-15', 'Tirzepatide: 2.5 to 5 mg']]);
  assert.equal(at([log('2025-03-01', 2.5), log('2025-03-08', 5), log('2025-03-15', 2.5)]).length, 1, 'one odd day is not a change');
  assert.deepEqual(at([log('2025-03-01', 2.5), log('2025-03-08', 5)])[1], ['2025-03-08', 'Tirzepatide: 2.5 to 5 mg']);
  assert.deepEqual(at([log('2025-03-01', 500, 'X', 'mcg'), log('2025-03-08', 1, 'X', 'mg')])[1], ['2025-03-08', 'X: 500 mcg to 1 mg']);
});

test('days since a log', () => {
  const n = null;
  const marks = [n, 5, n, n, 5, n, n, 5, n, n, 5, n];
  assert.equal(H.usualGap(marks), 3);
  assert.equal(H.usualGap([1, n, 1, n]), null);
  const weight = [99, 10, 20, 30, 10, 20, n, 10, 20, 30, 10, 20]; // the day before the first log is not counted
  assert.deepEqual(plain(H.daysSince(weight, marks, 2)), [{ since: 0, mean: 10, n: 4 }, { since: 1, mean: 20, n: 4 }, { since: 2, mean: 30, n: 2 }]);
});
