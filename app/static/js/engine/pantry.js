/* Kidney Diet Log — the pantry: grams on hand and taking what a meal used out of stock (design note 41).

   Twin of app/pantry.py (tenths, on_hand, order_key, take), checked by tests/data/pantry_vectors.json. Pure functions, no DOM and
   no network. Grams are worked in whole tenths, rounded half up the same way on both sides.

   * onHand(packs, packG, openG): grams on hand, or null when there are unopened packs of unknown size.
   * take(items, grams): which items give how much, in order: an open pack first, then the soonest best-before date, then the
     oldest item. Returns { changes: [{id, taken, packs, open_g}], unknown: [ids], short_g }; the items are not changed.
   * fullBox(gross, packG): a full, unopened box on the scale. { tare } is what the packaging weighs: the weight less the food the
     label says is in it. { problem: 'size' } with no pack size, { problem: 'light' } when it weighs less than the food should.
   * openBox(item, gross): an opened box on the scale (owner, 2026-12-22). { left, packs, open_g, eaten, over }: the weight less the
     packaging, and how much went since the last time. With no open pack counted, an unopened one was opened. `eaten` is null when
     the packaging's weight or the amount before is not known. `over`: more than a full pack, so a number is wrong.
   * amountText(item): a short line such as "2 packs of 500 g, 320 g open". */
(() => {
  'use strict';
  const KH = (window.KH = window.KH || {});
  const NO_DATE = '9999-12-31';

  const tenths = (g) => (g == null ? null : Math.floor(Number(g) * 10 + 0.5));
  const gramsOf = (t) => (t == null ? null : t / 10);

  function onHand(packs, packG, openG) {
    if (packs && packG == null) return null;
    return gramsOf(packs * (tenths(packG) || 0) + (tenths(openG) || 0));
  }

  // The item's { packs, open_g } with `grams` back in it. A pack that is whole again counts as unopened.
  function putBack(item, grams) {
    let packs = Number(item.packs || 0);
    const size = tenths(item.pack_g);
    let open = (tenths(item.open_g) || 0) + (tenths(grams) || 0);
    if (size && open >= size) { packs += 1; open -= size; }
    return { packs, open_g: open > 0 ? gramsOf(open) : null };
  }

  function orderKey(item) {
    const isOpen = item.open_g != null && Number(item.open_g) > 0;
    return [isOpen ? 0 : 1, item.best_before || NO_DATE, Number(item.id)];
  }
  function compareKeys(a, b) {
    for (let i = 0; i < a.length; i += 1) if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1;
    return 0;
  }

  function take(items, grams) {
    let left = tenths(grams) || 0;
    const changes = [];
    const unknown = [];
    const ordered = [...items].sort((a, b) => compareKeys(orderKey(a), orderKey(b)));
    for (const item of ordered) {
      if (left <= 0) break;
      let packs = Number(item.packs || 0);
      const size = tenths(item.pack_g);
      let open = tenths(item.open_g);
      let took = 0;
      while (left > 0) {
        if (open != null && open > 0) {
          const step = Math.min(open, left);
          open -= step; left -= step; took += step;
          if (open <= 0) open = null;
          continue;
        }
        if (packs > 0 && size) { packs -= 1; open = size; continue; }
        if (packs > 0) unknown.push(Number(item.id));
        break;
      }
      if (took) changes.push({ id: Number(item.id), taken: gramsOf(took), packs, open_g: gramsOf(open) });
    }
    return { changes, unknown, short_g: gramsOf(Math.max(left, 0)) };
  }

  function fullBox(gross, packG) {
    const food = tenths(packG);
    if (!food) return { problem: 'size' };
    const box = tenths(gross) - food;
    return box < 0 ? { problem: 'light' } : { tare: gramsOf(box) };
  }
  function openBox(item, gross) {
    const box = tenths(item.tare_g);
    const left = Math.max(0, tenths(gross) - (box || 0));
    const size = tenths(item.pack_g);
    let packs = Number(item.packs || 0);
    let before = tenths(item.open_g);
    if (before == null && packs > 0) { packs -= 1; before = size; }
    return { left: gramsOf(left), packs, open_g: left > 0 ? gramsOf(left) : null,
      eaten: box == null || before == null ? null : gramsOf(Math.max(0, before - left)), over: !!size && left > size * 1.1 };
  }

  // Is what the box holds what the app thinks (owner, 2026-12-25)? { expected, found, diff, same }: diff is grams missing (or, below
  // zero, grams too many). Within 3 g, or 1 % of what the scale showed for a heavy box, counts as the same. { problem }: 'box' when
  // the empty box's weight is not known, 'amount' when the app has no amount to compare with.
  function checkBox(item, gross) {
    if (item.tare_g == null) return { problem: 'box' };
    const got = openBox(item, gross);
    const before = item.open_g != null ? tenths(item.open_g) : item.packs > 0 ? tenths(item.pack_g) : 0;
    if (before == null) return { problem: 'amount' };
    const diff = before - tenths(got.left);
    return { expected: gramsOf(before), found: got.left, diff: gramsOf(diff), same: Math.abs(diff) <= Math.max(30, tenths(gross) * 0.01), packs: got.packs, open_g: got.open_g, over: got.over };
  }

  // An amount in the item's unit (schema step 44): grams, millilitres or pieces.
  function qty(n, unit) {
    const num = Number(n).toLocaleString('en-GB', { maximumFractionDigits: 1 });
    if (unit === 'pcs') return `${num} ${Number(n) === 1 ? 'piece' : 'pieces'}`;
    return `${num} ${unit === 'ml' ? 'ml' : 'g'}`;
  }
  function amountText(item) {
    const parts = [];
    const u = item.unit || 'g';
    if (item.packs) {
      const unit = item.packs === 1 ? 'pack' : 'packs';
      parts.push(item.pack_g != null ? `${item.packs} ${unit} of ${qty(item.pack_g, u)}` : `${item.packs} ${unit}`);
    }
    if (item.open_g != null) parts.push(`${qty(item.open_g, u)} left in the open one`);
    return parts.length ? parts.join(', ') : 'None left';
  }

  KH.pantry = { tenths, onHand, orderKey, take, putBack, checkBox, fullBox, openBox, amountText, qty, PLACES: ['cupboard', 'fridge', 'freezer'], UNITS: ['g', 'ml', 'pcs'] };
})();
