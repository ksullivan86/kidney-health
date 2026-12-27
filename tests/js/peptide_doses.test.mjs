// The earlier doses in the sheet to log a peptide (app/static/js/engine/peptides.js earlier, design note 65).
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import test from 'node:test';

const window = {};
vm.runInNewContext(readFileSync(new URL('../../app/static/js/engine/peptides.js', import.meta.url), 'utf8'), { window, Intl, Math, Number });
const P = window.KH.peptideRules;
const log = (id, date, name, amount, unit, time = null) => ({ id, date, time, name, amount, unit });
const names = (logs, max = 9) => JSON.parse(JSON.stringify(P.earlier(logs, max))).map((d) => `${d.name} ${d.amount} ${d.unit} ${d.date}`);

test('each dose once, newest first, exactly as it was typed', () => {
  assert.deepEqual(names([log(1, '2026-12-01', 'BPC-157', 250, 'mcg'), log(2, '2026-12-03', 'BPC-157', 500, 'mcg'), log(3, '2026-12-05', 'bpc-157', 250, 'mcg')]),
    ['bpc-157 250 mcg 2026-12-05', 'BPC-157 500 mcg 2026-12-03']);
});

test('mg and mcg are never the same dose', () => {
  assert.equal(names([log(1, '2026-12-01', 'X', 1, 'mg'), log(2, '2026-12-02', 'X', 1, 'mcg')]).length, 2);
});

test('the time of day decides on one day, the list has an end, and an empty log gives none', () => {
  const day = [log(1, '2026-12-01', 'A', 1, 'mg', '20:00'), log(2, '2026-12-01', 'B', 1, 'mg', '08:00')];
  assert.deepEqual(names(day, 1), ['A 1 mg 2026-12-01']);
  assert.deepEqual(names([]), []);
});
