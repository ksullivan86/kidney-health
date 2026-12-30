/* Kidney Diet Log — the Kitchen tab (design note 53 §1, rebuilt by design note 55).

   The Kitchen has its own menu. On a wide screen (an iPad, a computer) a sidebar lists every place; on a phone the switch at the
   top picks Recipes, Shopping, Pantry or Prep, and the picker in the recipe title picks which recipes. Each place has its own address,
   so Back works:
     #kitchen/recipes            all recipes          #kitchen/recipes/fav     favourites
     #kitchen/recipes/cooked     cooked lately        #kitchen/recipes/can     what the pantry holds everything for
     #kitchen/recipes/want       want to try          #kitchen/recipes/c/<id>  one of the person's collections
     #kitchen/recipe/<id>        one recipe, as a page (js/views/recipes.js)
     #kitchen/new, edit/<id>     the recipe editor (js/views/recipe_edit.js)
     #kitchen/lists[/<id>]       shopping lists (js/views/shopping.js), then "What the plan needs" (js/views/plan.js)
     #kitchen/pantry             the pantry summary and its sheet (js/views/pantry.js)
     #kitchen/prep               meal prep (js/views/preps.js)
   Nothing is stored here. Text only, built with h(). */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, $$, h, clear, request, router, state } = KH;
  if (!$('#view-kitchen')) return;

  const RECIPE_PLACES = [
    ['recipes', 'All recipes'], ['recipes/fav', 'Favourites'], ['recipes/want', 'Want to try'], ['recipes/cooked', 'Cooked lately'],
    ['recipes/can', 'I can make now'],
  ];
  const plan = () => KH.views && KH.views.plan;
  const els = { rail: $('#kx-rail'), pick: $('#kx-pick'), library: $('#kx-library'), recipe: $('#kx-recipe'), edit: $('#kx-edit'), shop: $('#kx-shop'), pantry: $('#kx-pantry'), prep: $('#kx-prep') };
  const my = { place: 'recipes', lists: [], collections: [], counts: {}, pantryTurn: 0 };
  // Every recipe place: the fixed ones, then the person's collections.
  const recipePlaces = () => [...RECIPE_PLACES, ...my.collections.map((c) => [`recipes/c/${c.id}`, c.name])];

  // ---- where we are ----------------------------------------------------------------------------------------------------
  function placeFromHash() {
    const raw = location.hash.replace('#', '');
    const rest = raw.split('/').slice(1).join('/');
    return rest || null;
  }
  const section = (place) => (place.startsWith('recipe/') ? 'recipe' : place === 'new' || place.startsWith('edit/') ? 'edit'
    : place.startsWith('lists') ? 'lists' : ['pantry', 'prep'].includes(place) ? place : 'recipes');

  // Go to a place. `push` adds it to the history so Back returns; the first show of the tab replaces instead, and so does
  // `replace` (after saving a recipe, Back skips the editor).
  function go(place, { push = true, replace = false } = {}) {
    if (replace) push = false;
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
    if (els.edit) els.edit.hidden = sec !== 'edit';
    els.shop.hidden = sec !== 'lists';
    els.pantry.hidden = sec !== 'pantry';
    els.prep.hidden = sec !== 'prep';
    for (const b of $$('.kx-switch .seg')) {
      const on = b.dataset.kx === (sec === 'recipe' || sec === 'edit' ? 'recipes' : sec);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    }
    drawRail();
    drawPick();
    const R = KH.views.recipes;
    if (sec === 'recipes' && R) R.showLibrary(my.place.split('/').slice(1).join('/') || 'all');
    if (sec === 'recipe' && R) R.showPage(Number(my.place.split('/')[1]));
    if (sec === 'edit' && KH.views.recipeEdit) KH.views.recipeEdit.show(my.place === 'new' ? null : Number(my.place.split('/')[1]) || null);
    if (sec === 'lists') {
      const id = Number(my.place.split('/')[1]) || null;
      if (KH.views.shopping) KH.views.shopping.load(id);
      if (plan()) plan().loadShopping();
    }
    if (sec === 'pantry') loadPantry();
    if (sec === 'prep' && KH.views.preps) KH.views.preps.load();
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
    const newBtn = h('button', { class: 'btn primary kx-new', type: 'button', onclick: () => go('new') }, '+ New recipe');
    els.rail.append(newBtn, h('h3', { class: 'kx-rail-h' }, 'Recipes'));
    for (const [place, label] of RECIPE_PLACES) els.rail.append(railLink(place, label, my.counts[place]));
    if (my.collections.length) {
      els.rail.append(h('h3', { class: 'kx-rail-h' }, 'Collections'));
      for (const c of my.collections) els.rail.append(railLink(`recipes/c/${c.id}`, c.name, my.counts[`recipes/c/${c.id}`] || 0));
    }
    els.rail.append(h('h3', { class: 'kx-rail-h' }, 'Shopping'));
    if (!my.lists.length) els.rail.append(railLink('lists', 'Shopping lists'));
    for (const l of my.lists) els.rail.append(railLink(`lists/${l.id}`, l.name, l.open != null ? l.open : null));
    els.rail.append(h('h3', { class: 'kx-rail-h' }, 'Pantry'), railLink('pantry', 'Pantry'));
    els.rail.append(h('h3', { class: 'kx-rail-h' }, 'Prep'), railLink('prep', 'Meal prep'));
    els.rail.append(h('h3', { class: 'kx-rail-h' }, 'Bring in'),
      h('a', { class: 'kx-link', href: '#kitchen/recipes', onclick: (e) => { e.preventDefault(); const b = $('#btn-import-recipe'); if (b) b.click(); } }, h('span', {}, 'From the web, a link or text')));
  }
  // On a phone the recipe title is a picker with the same places.
  function drawPick() {
    if (!els.pick) return;
    const want = section(my.place) === 'recipes' ? my.place : 'recipes';
    const places = recipePlaces();
    clear(els.pick);
    for (const [place, label] of places) {
      const n = my.counts[place] ?? (place.startsWith('recipes/c/') ? 0 : null);
      els.pick.append(h('option', { value: place }, n != null ? `${label} (${n})` : label));
    }
    els.pick.value = want;
  }
  if (els.pick) els.pick.addEventListener('change', () => go(els.pick.value));
  for (const b of $$('.kx-switch .seg')) b.addEventListener('click', () => go(b.dataset.kx === 'lists' && my.lists[0] ? `lists/${my.lists[0].id}` : b.dataset.kx));

  // Counts and lists for the menu: recipes.js tells the counts after it loads; the lists are asked here.
  function setCounts(counts) { my.counts = counts || {}; drawRail(); drawPick(); }
  async function loadCollections() {
    try { const out = await request('GET', '/api/recipes/collections', undefined, { noQueue: true }); my.collections = out.collections || []; } catch (e) { my.collections = []; }
    drawRail();
    drawPick();
    if (section(my.place) === 'recipes' && my.place.startsWith('recipes/c/') && KH.views.recipes) KH.views.recipes.showLibrary(my.place.slice('recipes/'.length));
  }
  const collectionName = (id) => (my.collections.find((c) => c.id === id) || {}).name || null;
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

  // ---- the pantry: a full page of its own (js/views/pantry_page.js) ---------------------------------------------------------
  function loadPantry() { if (KH.views.pantryPage) KH.views.pantryPage.load(); }

  // ---- something changed elsewhere: a sync brought rows from another device (js/fresh.js, js/main.js) -------------------------
  // The place on screen reads its rows again, without moving. Not while the person is in the middle of something there: then as soon as
  // they are done. A recipe page and the recipe editor stay as they are, because someone may be cooking from it.
  let late = false;
  function busy() {
    const view = $('#view-kitchen');
    const at = document.activeElement;
    return !!(document.querySelector('dialog[open]') || view.querySelector('.confirm-row, .lists-row-edit, #lists-editor:not([hidden])') || (at && view.contains(at) && at.matches('input:not([type="checkbox"]), textarea, select') && at.value));
  }
  function fresh() {
    late = false;
    if (state.view !== 'kitchen') return; // opening the tab reads everything
    if (busy()) { late = true; return; }
    loadLists();
    loadCollections();
    const sec = section(my.place);
    if (KH.views.recipes) KH.views.recipes.load(); // also from another place: the list and the counts are kept until the tab opens again
    if (sec === 'lists' && KH.views.shopping) KH.views.shopping.load();
    if (sec === 'pantry') loadPantry();
    if (sec === 'prep' && KH.views.preps) KH.views.preps.load();
  }
  const whenDone = () => { if (late) setTimeout(() => { if (late && !busy()) fresh(); }, 300); };
  for (const type of ['focusout', 'click', 'close']) document.addEventListener(type, whenDone, true);

  // The recipe book draws itself; Import and Suggest stay here.
  function renderRecipes() { if (KH.views.recipes) KH.views.recipes.load(); }

  function focusShopping() {
    go(my.lists[0] ? `lists/${my.lists[0].id}` : 'lists');
    const head = $('#lists-h');
    if (!head) return;
    if (!head.hasAttribute('tabindex')) head.setAttribute('tabindex', '-1');
    head.focus({ preventScroll: true });
  }


  router.register('kitchen', () => {
    const P = plan();
    if (P) P.aiRecipesOn().then((on) => { $('#ai-recipes-row').hidden = !on; });
    loadLists();
    loadCollections();
    if (KH.views.recipes) KH.views.recipes.load();
    my.place = placeFromHash() || my.place || 'recipes';
    go(my.place, { push: false });
  });
  KH.views = KH.views || {};
  KH.views.kitchen = { renderRecipes, focusShopping, loadPantry, go, setCounts, loadLists, loadCollections, collectionName, fresh, place: () => my.place };
})();
