/* Kidney Diet Log — shopping list rules (twin of app/shopping_lists.py, design note 53 step 2).

   Which aisle a name probably belongs in, how two amounts of one item are joined, and the order rows are shown in: unticked by
   aisle in walking order, then name; ticked rows last, the most recently ticked first.
   Parity: tests/data/shopping_vectors.json (node tests/js/run_vectors.mjs). */
(() => {
  'use strict';
  const KH = (window.KH = window.KH || {});

  const LIMITS = { lists: 50, items: 500, name: 40, item: 80, amount: 40, note: 120, cleared: 400 };
  const AISLES = ['produce', 'bakery', 'meat', 'dairy', 'frozen', 'pantry', 'drinks', 'household', 'other'];
  const AISLE_NAMES = { produce: 'Fruit and vegetables', bakery: 'Bakery', meat: 'Meat and fish', dairy: 'Dairy and eggs',
    frozen: 'Frozen', pantry: 'Cupboard', drinks: 'Drinks', household: 'Household', other: 'Other' };
  const AISLE_WORDS = [
    ['frozen', ['frozen', 'ice cream']],
    ['pantry', ['peanut butter', 'almond butter', 'nut butter', 'cream of ', 'coconut milk', 'baking ']],
    ['produce', ['apple', 'banana', 'berry', 'berries', 'lettuce', 'spinach', 'kale', 'onion', 'garlic', 'potato', 'tomato',
      'carrot', 'pepper', 'cucumber', 'zucchini', 'broccoli', 'cauliflower', 'celery', 'lemon', 'lime', 'orange',
      'grape', 'melon', 'avocado', 'mushroom', 'herb', 'cilantro', 'parsley', 'basil', 'ginger', 'salad', 'fruit',
      'vegetable', 'cabbage', 'pear', 'peach', 'plum', 'squash', 'green bean', 'pea ', 'peas']],
    ['bakery', ['bread', 'bagel', 'bun', 'roll', 'tortilla', 'pita', 'muffin', 'croissant', 'baguette']],
    ['meat', ['chicken', 'beef', 'pork', 'steak', 'turkey', 'lamb', 'sausage', 'bacon', 'ham', 'fish', 'salmon', 'tuna',
      'shrimp', 'mince', 'ground ']],
    ['dairy', ['milk', 'cheese', 'yogurt', 'yoghurt', 'butter', 'cream', 'egg', 'kefir']],
    ['drinks', ['water', 'juice', 'soda', 'coffee', 'tea', 'wine', 'beer', 'sparkling']],
    ['household', ['paper', 'towel', 'soap', 'detergent', 'foil', 'wrap', 'bag', 'sponge', 'tissue', 'toilet']],
    ['pantry', ['rice', 'pasta', 'flour', 'sugar', 'oil', 'vinegar', 'salt', 'spice', 'bean', 'lentil', 'oat', 'cereal', 'sauce',
      'can ', 'canned', 'stock', 'broth', 'nut', 'honey', 'jam', 'peanut', 'noodle', 'cracker', 'chip']],
  ];

  const cleanName = (name) => String(name == null ? '' : name).replace(/\s+/g, ' ').trim();
  const nameKey = (name) => cleanName(name).toLowerCase();

  function aisleFor(name) {
    const text = ` ${nameKey(name)} `;
    for (const [aisle, words] of AISLE_WORDS) if (words.some((w) => text.includes(w))) return aisle;
    return 'other';
  }

  function mergeAmount(oldAmount, newAmount) {
    const a = cleanName(oldAmount), b = cleanName(newAmount);
    if (!a) return b.slice(0, LIMITS.amount);
    if (!b) return a.slice(0, LIMITS.amount);
    return `${a} + ${b}`.slice(0, LIMITS.amount);
  }

  const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  const rank = (it) => { const i = AISLES.indexOf(it.aisle || 'other'); return i < 0 ? AISLES.length : i; };

  function sortItems(items) {
    const open = items.filter((i) => !i.ticked)
      .sort((x, y) => (rank(x) - rank(y)) || cmp(nameKey(x.name), nameKey(y.name)) || (x.id - y.id));
    const done = items.filter((i) => i.ticked)
      .sort((x, y) => cmp(y.ticked_at || '', x.ticked_at || '') || (y.id - x.id));
    return open.concat(done);
  }

  // Names for the add box: rows whose name contains the query, one per name as last written; those that start with it first,
  // then the most used, then the most recent.
  function suggestions(rows, query, limit = 8) {
    const key = nameKey(query);
    const groups = new Map();
    for (const row of rows.slice().sort((a, b) => a.id - b.id)) {
      const k = nameKey(row.name);
      if (!k.includes(key)) continue;
      const g = groups.get(k) || { name: row.name, n: 0, last: '' };
      g.n += 1;
      if (row.updated_at >= g.last) { g.name = row.name; g.last = row.updated_at; }
      groups.set(k, g);
    }
    return [...groups.entries()]
      .sort(([ka, a], [kb, b]) => (Number(!ka.startsWith(key)) - Number(!kb.startsWith(key))) || (b.n - a.n) || cmp(b.last, a.last))
      .slice(0, limit).map(([, g]) => g.name);
  }

  // Buy again (twin of shopping_lists.buy_again): rows that were bought (ticked, or cleared after a shop), one per name as last
  // written, most bought first, then the most recent. Names in `onList` (name keys on the list now) are left out.
  const AGAIN_MAX = 12;
  function buyAgain(rows, onList, limit = AGAIN_MAX) {
    const skip = onList instanceof Set ? onList : new Set(onList || []);
    const groups = new Map();
    for (const row of rows.slice().sort((a, b) => a.id - b.id)) {
      if (!(row.ticked || row.cleared_at)) continue;
      const k = nameKey(row.name);
      if (!k || skip.has(k)) continue;
      const when = row.cleared_at || row.ticked_at || row.updated_at;
      const g = groups.get(k) || { name: row.name, food_id: null, times: 0, last: '' };
      g.times += 1;
      if (when >= g.last) { g.name = row.name; g.last = when; }
      if (row.food_id != null) g.food_id = row.food_id;
      groups.set(k, g);
    }
    return [...groups.values()]
      .sort((a, b) => (b.times - a.times) || cmp(b.last, a.last) || cmp(nameKey(a.name), nameKey(b.name)))
      .slice(0, limit).map((g) => ({ name: g.name, food_id: g.food_id, times: g.times }));
  }

  KH.shoppingRules = { LIMITS, AISLES, AISLE_NAMES, AISLE_WORDS, AGAIN_MAX, cleanName, nameKey, aisleFor, mergeAmount, sortItems, suggestions, buyAgain };
})();
