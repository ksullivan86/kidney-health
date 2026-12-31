/* Kidney Diet Log — a food's numbers and where they come from, to check it is the right food (owner, 2026-12-25: "when adding things to
   the pantry can it should more nutritional details to confirm its correct").

   * KH.foodFacts.block(food): the brand and serving, the main numbers for one serving and for 100 g with the ones this person has a
     target for, the rest under "All nutrients", and the source, with the warning on an Open Food Facts food.
   * KH.foodFacts.line(food): one short line for a list, with the block on a tap.
   A number the label or database does not give says "not listed", never 0. It informs and never stops anything. Text only. */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, state } = KH;
  const { NUTRIENTS, NUT, fmtWithUnit } = KH.rules;
  const MAIN = ['calories_kcal', 'protein_g', 'carbs_g', 'fat_g', 'sodium_mg'];
  const say = (v, key) => (v == null ? 'not listed' : fmtWithUnit(v, key));

  function mainKeys() {
    const targets = (state.profile && state.profile.targets) || {};
    return [...MAIN, ...NUTRIENTS.map((n) => n.key).filter((k) => !MAIN.includes(k) && targets[k] != null)];
  }
  function source(food) {
    if (food.source === 'off' || food.source === 'usda') return KH.foodSource.NAMES[food.source];
    return food.source === 'custom' ? 'Your own food' : 'The app\'s food list';
  }
  function table(food, keys) {
    const per100 = food.serving_g > 0 && KH.off.weightKnown(food);
    const n = food.nutrients || {};
    return h('table', { class: 'facts-table' },
      h('thead', {}, h('tr', {}, h('td', {}), h('th', { scope: 'col' }, '1 serving'), per100 ? h('th', { scope: 'col' }, '100 g') : null)),
      h('tbody', {}, keys.map((k) => h('tr', {}, h('th', { scope: 'row' }, NUT[k].label), h('td', {}, say(n[k], k)),
        per100 ? h('td', {}, say(n[k] == null ? null : (n[k] * 100) / food.serving_g, k)) : null))));
  }
  function block(food) {
    const main = mainKeys();
    const warning = h('div', { class: 'source-warning', role: 'note' });
    const from = h('div', { class: 'provenance' });
    if (KH.scan) { KH.scan.renderWarning(warning, food); KH.scan.renderProvenance(from, food); }
    return h('div', { class: 'food-facts' },
      h('p', { class: 'facts-serving' }, [food.brand, `1 serving is ${food.serving_desc || `${food.serving_g} g`}`].filter(Boolean).join(' · ')),
      table(food, main),
      h('details', { class: 'inline-details' }, h('summary', {}, 'All nutrients'), table(food, NUTRIENTS.map((x) => x.key).filter((k) => !main.includes(k)))),
      food.source === 'off' ? null : h('p', { class: 'hint' }, 'From: ', KH.foodSource.warn(food) || source(food)), warning, from);
  }
  function line(food) {
    const n = food.nutrients || {};
    const red = KH.foodSource.warn(food);
    const text = [food.brand || null, say(n.calories_kcal, 'calories_kcal') === 'not listed' ? 'calories not listed' : say(n.calories_kcal, 'calories_kcal'),
      n.protein_g == null ? null : `${say(n.protein_g, 'protein_g')} protein`, n.carbs_g == null ? null : `${say(n.carbs_g, 'carbs_g')} carbs`, red ? null : source(food)].filter(Boolean).join(' · ');
    const box = h('details', { class: 'inline-details facts-line' }, h('summary', {}, text, red));
    box.addEventListener('toggle', () => { if (box.open && !box.querySelector('.food-facts')) box.append(block(food)); });
    return box;
  }

  KH.foodFacts = { block, line, source };
})();
