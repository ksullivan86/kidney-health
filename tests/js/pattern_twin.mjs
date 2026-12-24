// Runs js/engine/guidance/pattern.js on [name, group] pairs from stdin, for tests/guidance/test_pattern.py.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const window = {};
vm.runInNewContext(readFileSync(process.argv[2], 'utf8'), { window, globalThis: window });
const P = window.KH.guidanceEngine.pattern;
const cases = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify({
  words: P.WORDS,
  holds: cases.map(([n, c]) => [...P.holds(n, c)].sort()),
  no: P.NO_GRAPEFRUIT,
  grapefruit: cases.map(([n]) => P.grapefruit(n)),
  typical: cases.map(([n, c]) => P.typical(n, c)),
  out: ['breakfast', 'lunch', 'dinner', 'snack'].map((m) => cases.map(([n, c]) => P.outOfPlace(n, c, m))),
  fits: ['everything', 'pescatarian', 'vegetarian'].map((p) => cases.map(([n, c]) => P.fits(p, n, c))),
}));
