// Runs js/engine/guidance/pattern.js on [name, group, treats a low] triples from stdin, for tests/guidance/test_pattern.py.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const window = {};
vm.createContext(window);
window.window = window;
for (const file of process.argv.slice(2)) vm.runInContext(readFileSync(file, 'utf8'), window);
const P = window.KH.guidanceEngine.pattern;
const cases = JSON.parse(readFileSync(0, 'utf8'));
const foods = cases.map(([name, category, hypo], id) => ({ id, name, category, hypo: !!hypo }));
console.log(JSON.stringify({
  words: P.WORDS,
  taste: [P.SPICE_WORDS, P.ACID_WORDS, P.GOUT_WORDS],
  spicy: cases.map(([n]) => P.spicy(n)),
  acidic: cases.map(([n, c]) => P.acidic(n, c)),
  meat: cases.map(([n, c]) => P.meatOrFish(n, c)),
  nudges: [['any', 'any', false], ['like', 'less', true], ['none', 'none', true]].map(([s, a, g]) => [...P.nudges(s, a, g, foods)]),
  skipped: [['any', 'any'], ['none', 'any'], ['any', 'none'], ['none', 'none']].map(([s, a]) => [...P.skippedIds('everything', false, foods, s, a)].sort((x, y) => x - y)),
  holds: cases.map(([n, c]) => [...P.holds(n, c)].sort()),
  no: P.NO_GRAPEFRUIT,
  grapefruit: cases.map(([n]) => P.grapefruit(n)),
  typical: cases.map(([n, c]) => P.typical(n, c)),
  out: ['breakfast', 'lunch', 'dinner', 'snack'].map((m) => cases.map(([n, c]) => P.outOfPlace(n, c, m))),
  fits: ['everything', 'pescatarian', 'vegetarian'].map((p) => cases.map(([n, c]) => P.fits(p, n, c))),
}));
