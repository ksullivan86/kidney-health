/* Kidney Diet Log — picking a food without adding it to the pantry first (owner, 2026-12-25: "the meal prep should also have a
   scanner or add from pantry").

   Meal prep (js/views/preps.js) and Cook together (js/views/cook.js) use these beside their food search:
   * KH.foodPick.scanButton(onFood): scans a barcode and hands back the food. A food in no database is added from its pack on the
     way. Nothing goes in the pantry.
   * KH.foodPick.pantryList(onFood): the pantry as a list to pick from, with a search box. An item with no food linked is not listed,
     because the app does not know what is in it.
   onFood gets { id, name, serving_g, serving_desc }; serving_g is null for a food only someone else in the household can open.

   Text only, built with h(). */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, clear, toast } = KH;
  const canScan = () => !!(KH.scan && typeof KH.scan.open === 'function');

  function scanButton(onFood, text = 'Scan a food') {
    if (!canScan()) return null;
    return h('button', { type: 'button', class: 'btn secondary', onclick: (e) => KH.scan.open({ trigger: e.currentTarget, use: { title: 'Scan a food', save: 'Save and use it' },
      onPick: ({ food, warning = null }) => { if (!food) return; if (warning) toast(warning); onFood(food); } }) }, text);
  }

  function pantryList(onFood) {
    const status = h('p', { class: 'muted', role: 'status' }, 'Loading your pantry…');
    const q = h('input', { id: 'food-pick-q', type: 'search', maxlength: '80', autocomplete: 'off', placeholder: 'Search the pantry', 'aria-label': 'Search the pantry', hidden: true });
    const list = h('ul', { class: 'list compact-list', 'aria-label': 'Your pantry' });
    let items = [];
    const take = async (it) => {
      let food = null;
      try { food = await KH.api.food(it.food_id); } catch (e) { if (!e || e.status !== 404) { KH.toastError(e); return; } }
      onFood(food || { id: it.food_id, name: it.food_name || it.name, serving_g: null });
    };
    const draw = () => {
      const want = q.value.trim().toLowerCase();
      const found = items.filter((it) => !want || `${it.name} ${it.food_name || ''}`.toLowerCase().includes(want));
      clear(list).append(...found.map((it) => h('li', {}, h('button', { type: 'button', class: 'row-btn compact', onclick: () => take(it) },
        h('div', { class: 'row-main' }, h('div', { class: 'row-title' }, it.name), h('div', { class: 'row-sub' }, KH.pantry.amountText(it)))))));
      status.textContent = found.length ? '' : want ? 'Nothing in the pantry has that name.' : 'Your pantry has nothing to use yet. Scan or search for a food instead.';
    };
    q.addEventListener('input', draw);
    KH.request('GET', '/api/pantry').then((out) => {
      items = out.items.filter((it) => it.food_id != null && (it.packs > 0 || it.open_g > 0));
      q.hidden = items.length < 8;
      draw();
    }, () => { status.textContent = 'Your pantry could not be loaded. Try again.'; });
    return h('div', {}, q, status, list);
  }

  KH.foodPick = { scanButton, pantryList };
})();
