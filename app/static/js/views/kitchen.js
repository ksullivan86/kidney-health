/* Kidney Diet Log — the Kitchen tab (design note 53 §1, rebuilt by design note 55).

   The Kitchen has its own menu. On a wide screen (an iPad, a computer) a sidebar lists every place; on a phone the switch at the
   top picks Recipes, Shopping or Pantry, and the picker in the recipe title picks which recipes. Each place has its own address,
   so Back works:
     #kitchen/recipes            all recipes          #kitchen/recipes/fav     favourites
     #kitchen/recipes/cooked     cooked lately        #kitchen/recipes/can     what the pantry holds everything for
     #kitchen/recipe/<id>        one recipe, as a page (js/views/recipes.js)
     #kitchen/lists[/<id>]       shopping lists (js/views/shopping.js), then "What the plan needs" (js/views/plan.js)
     #kitchen/pantry             the pantry summary and its sheet (js/views/pantry.js)
   Nothing is stored here. Text only, built with h(). */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, $$, h, clear, request, router, state, util } = KH;
  if (!$('#view-kitchen')) return;

  const PLACE_LABEL = { cupboard: 'Cupboard', fridge: 'Fridge', freezer: 'Freezer' };
  const RECIPE_PLACES = [
    ['recipes', 'All recipes'], ['recipes/fav', 'Favourites'], ['recipes/cooked', 'Cooked lately'], ['recipes/can', 'I can make now'],
  ];
  const plan = () => KH.views && KH.views.plan;
  const els = { rail: $('#kx-rail'), pick: $('#kx-pick'), library: $('#kx-library'), recipe: $('#kx-recipe'), shop: $('#kx-shop'), pantry: $('#kx-pantry') };
  const my = { place: 'recipes', lists: [], counts: {}, pantryTurn: 0 };

  // ---- where we are ----------------------------------------------------------------------------------------------------
  function placeFromHash() {
    const raw = location.hash.replace('#', '');
    const rest = raw.split('/').slice(1).join('/');
    return rest || null;
  }
  const section = (place) => (place.startsWith('recipe/') ? 'recipe' : place.startsWith('lists') ? 'lists' : place === 'pantry' ? 'pantry' : 'recipes');

  // Go to a place. `push` adds it to the history so Back returns; the first show of the tab replaces instead.
  function go(place, { push = true } = {}) {
    my.place = place || 'recipes';
    const url = `#kitchen/${my.place}`;
    try {
      if (location.hash !== url) { if (push) history.pushState(null, '', url); else history.replaceState(null, '', url); }
    } catch (e) { /* sandboxed frame: the place still shows */ }
    show();
  }

  function show() {
    const sec = section(my.place);
    els.library.hidden = sec !== 'recipes';
    els.recipe.hidden = sec !== 'recipe';
    els.shop.hidden = sec !== 'lists';
    els.pantry.hidden = sec !== 'pantry';
    for (const b of $$('.kx-switch .seg')) {
      const on = b.dataset.kx === (sec === 'recipe' ? 'recipes' : sec);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    }
    drawRail();
    drawPick();
    const R = KH.views.recipes;
    if (sec === 'recipes' && R) R.showLibrary(my.place.split('/')[1] || 'all');
    if (sec === 'recipe' && R) R.showPage(Number(my.place.split('/')[1]));
    if (sec === 'lists') {
      const id = Number(my.place.split('/')[1]) || null;
      if (KH.views.shopping) KH.views.shopping.load(id);
      if (plan()) plan().loadShopping();
    }
    if (sec === 'pantry') loadPantry();
    window.scrollTo({ top: 0 });
  }

  // ---- the menu ---------------------------------------------------------------------------------------------------------
  function railLink(place, label, count) {
    const on = my.place === place || (place.startsWith('lists/') && my.place === 'lists' && my.lists[0] && place === `lists/${my.lists[0].id}`);
    return h('a', { class: `kx-link${on ? ' on' : ''}`, href: `#kitchen/${place}`, 'aria-current': on ? 'page' : null,
      onclick: (e) => { e.preventDefault(); go(place); } },
      h('span', {}, label), count != null ? h('span', { class: 'kx-count' }, String(count)) : null);
  }
  function drawRail() {
    if (!els.rail) return;
    clear(els.rail);
    const newBtn = h('button', { class: 'btn primary kx-new', type: 'button', onclick: () => KH.views.recipes && KH.views.recipes.create() }, '+ New recipe');
    els.rail.append(newBtn, h('h3', { class: 'kx-rail-h' }, 'Recipes'));
    for (const [place, label] of RECIPE_PLACES) els.rail.append(railLink(place, label, my.counts[place]));
    els.rail.append(h('h3', { class: 'kx-rail-h' }, 'Shopping'));
    if (!my.lists.length) els.rail.append(railLink('lists', 'Shopping lists'));
    for (const l of my.lists) els.rail.append(railLink(`lists/${l.id}`, l.name, l.open != null ? l.open : null));
    els.rail.append(h('h3', { class: 'kx-rail-h' }, 'Pantry'), railLink('pantry', 'Pantry'));
    els.rail.append(h('h3', { class: 'kx-rail-h' }, 'Bring in'),
      h('a', { class: 'kx-link', href: '#kitchen/recipes', onclick: (e) => { e.preventDefault(); const b = $('#btn-import-recipe'); if (b) b.click(); } }, h('span', {}, 'From a web page or text')));
  }
  // On a phone the recipe title is a picker with the same places.
  function drawPick() {
    if (!els.pick) return;
    const want = section(my.place) === 'recipes' ? my.place : 'recipes';
    if (els.pick.options.length !== RECIPE_PLACES.length) {
      clear(els.pick);
      for (const [place, label] of RECIPE_PLACES) els.pick.append(h('option', { value: place }, label));
    }
    els.pick.value = want;
    for (const o of els.pick.options) {
      const n = my.counts[o.value];
      const label = RECIPE_PLACES.find(([p]) => p === o.value)[1];
      o.textContent = n != null ? `${label} (${n})` : label;
    }
  }
  if (els.pick) els.pick.addEventListener('change', () => go(els.pick.value));
  for (const b of $$('.kx-switch .seg')) b.addEventListener('click', () => go(b.dataset.kx === 'lists' && my.lists[0] ? `lists/${my.lists[0].id}` : b.dataset.kx));

  // Counts and lists for the menu: recipes.js tells the counts after it loads; the lists are asked here.
  function setCounts(counts) { my.counts = counts || {}; drawRail(); drawPick(); }
  async function loadLists() {
    try { const out = await request('GET', '/api/shopping-lists', undefined, { noQueue: true }); my.lists = out.lists || []; } catch (e) { my.lists = []; }
    drawRail();
  }

  window.addEventListener('popstate', () => { if (state.view === 'kitchen') { my.place = placeFromHash() || 'recipes'; show(); } });
  window.addEventListener('hashchange', () => {
    if (state.view !== 'kitchen') return;
    const place = placeFromHash();
    if (place && place !== my.place) { my.place = place; show(); }
  });

  // ---- the pantry -------------------------------------------------------------------------------------------------------
  async function loadPantry() {
    const turn = ++my.pantryTurn;
    const sum = clear($('#kitchen-pantry-sum'));
    const sub = $('#kitchen-pantry-sub');
    let items;
    try { ({ items } = await request('GET', '/api/pantry', undefined, { noQueue: true })); } catch (e) {
      if (turn !== my.pantryTurn) return;
      sub.textContent = '';
      sum.append(h('li', { class: 'form-error', role: 'alert' }, 'Your pantry could not be loaded. Try again.'));
      return;
    }
    if (turn !== my.pantryTurn) return;
    const list = Array.isArray(items) ? items : [];
    sub.textContent = list.length ? `${list.length} ${list.length === 1 ? 'item' : 'items'}` : '';
    if (!list.length) {
      sum.append(h('li', { class: 'empty-state' }, 'Your pantry is empty. Open it to add the things you use most.'));
      return;
    }
    const places = (KH.pantry && KH.pantry.PLACES) || Object.keys(PLACE_LABEL);
    for (const place of places) {
      const n = list.filter((it) => it.place === place).length;
      if (n) sum.append(h('li', {}, h('b', {}, String(n)), ` in the ${PLACE_LABEL[place].toLowerCase()}`));
    }
    const today = util.todayStr();
    const past = list.filter((it) => it.best_before && it.best_before < today).length;
    if (past) sum.append(h('li', { class: 'kitchen-past' }, h('b', {}, String(past)), ` past ${past === 1 ? 'its' : 'their'} best-before date`));
  }

  // The recipe book draws itself; Import and Suggest stay here.
  function renderRecipes() { if (KH.views.recipes) KH.views.recipes.load(); }

  function focusShopping() {
    go(my.lists[0] ? `lists/${my.lists[0].id}` : 'lists');
    const head = $('#lists-h');
    if (!head) return;
    if (!head.hasAttribute('tabindex')) head.setAttribute('tabindex', '-1');
    head.focus({ preventScroll: true });
  }

  $('#kitchen-open-pantry').addEventListener('click', (e) => { if (KH.views.pantry) KH.views.pantry.open(e.currentTarget); });
  // The pantry sheet changes items; the summary follows when it closes.
  const pantrySheet = $('#sheet-pantry');
  if (pantrySheet) pantrySheet.addEventListener('close', () => { if (state.view === 'kitchen') loadPantry(); });

  router.register('kitchen', () => {
    const P = plan();
    if (P) P.aiRecipesOn().then((on) => { $('#ai-recipes-row').hidden = !on; });
    loadLists();
    if (KH.views.recipes) KH.views.recipes.load();
    my.place = placeFromHash() || my.place || 'recipes';
    go(my.place, { push: false });
  });
  KH.views = KH.views || {};
  KH.views.kitchen = { renderRecipes, focusShopping, loadPantry, go, setCounts, loadLists, place: () => my.place };
})();
