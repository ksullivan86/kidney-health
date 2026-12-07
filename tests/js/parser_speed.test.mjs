// Readers of text from outside (a recipe page, a lab spreadsheet) take time in proportion to the text, however it is built.
// Each case once took seconds to minutes on 1 MB or less; the iPhone app with no server reads a recipe page this way.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import test from 'node:test';

const ROOT = new URL('../../', import.meta.url);
function load(...files) {
  const context = vm.createContext({ console });
  for (const rel of files) vm.runInContext(readFileSync(new URL(rel, ROOT), 'utf8'), context, { filename: rel });
  return vm.runInContext('globalThis.KH', context);
}
const KH = load('app/static/js/engine/rules.js', 'app/static/js/engine/kidney_function.js', 'app/static/js/engine/lab_import.js',
  'app/static/js/engine/recipe_import.js');
const R = KH.recipeImport;
const L = KH.labImport;
const LIMIT_MS = 1000;

function timed(fn) {
  const start = performance.now();
  const value = fn();
  return [value, performance.now() - start];
}

test('a recipe block with NaN and a text that never ends is read quickly and left out', () => {
  for (const tail of ['', '\\', '\\\n', '\\ ']) {
    const block = '{"@type": "Recipe", "x": NaN, "name": "' + '\\"'.repeat(500000) + tail;
    const [blocks, ms] = timed(() => R.ldJsonBlocks(`<script type="application/ld+json">${block}</script>`));
    assert.equal(blocks.length, 0);
    assert.ok(ms < LIMIT_MS, `${JSON.stringify(tail)}: ${ms.toFixed(0)} ms`);
  }
});

test('a recipe block with NaN that is JSON otherwise is still read', () => {
  const blocks = R.ldJsonBlocks('<script type="application/ld+json">{"name": "a \\"NaN\\" b", "x": NaN}</script>');
  assert.deepEqual(JSON.parse(JSON.stringify(blocks)), [{ name: 'a "NaN" b', x: null }]);
});

test('a lab file of one long field full of quotes is read quickly', () => {
  const text = 'Date,Potassium (mmol/L)\n2026-01-01,' + 'a'.repeat(500000) + '"'.repeat(500000);
  const [out, ms] = timed(() => L.analyse(text, { today: '2026-10-08' }));
  assert.equal(out.problem, null);
  assert.ok(ms < LIMIT_MS, `${ms.toFixed(0)} ms`);
});

test('a lab header full of brackets is read quickly', () => {
  const cases = [['('.repeat(500000), null], ['('.repeat(500000) + ']]', null], ['Potassium ' + '[('.repeat(250000) + ')', 'potassium']];
  for (const [header, analyte] of cases) {
    const [column, ms] = timed(() => L.matchHeader(header));
    assert.equal(column && column.analyte, analyte);
    assert.ok(ms < LIMIT_MS, `${header.slice(-3)}: ${ms.toFixed(0)} ms`);
  }
});

test('lab headers with a unit in brackets read as before', () => {
  const cases = [
    ['Potassium (mmol/L)', { analyte: 'potassium', unit: 'mmol/L' }], ['Creatinine [ umol/L ]', { analyte: 'creatinine', unit: 'umol/L' }],
    ['Potassium ()', { analyte: 'potassium', unit: null }], ['K(mEq/L)', { analyte: 'potassium', unit: 'mEq/L' }],
    ['eGFR (ckd-epi)', { analyte: 'egfr', unit: null }], ['eGFR (ckd-epi) (mL/min/1.73m2)', { analyte: 'egfr', unit: 'mL/min/1.73m2' }],
    ['Potassium ((mmol/L)', { analyte: 'potassium', unit: '(mmol/L' }], ['Potassium [mmol/L)', { analyte: 'potassium', unit: 'mmol/L' }],
    ['Potassium (a) (b', null], ['Potassium', { analyte: 'potassium', unit: null }], ['(mmol/L)', null], ['Potassium mmol/L)', null],
  ];
  for (const [header, want] of cases) assert.deepEqual(JSON.parse(JSON.stringify(L.matchHeader(header))), want, header);
});
