/* Kidney Diet Log — the Kitchen tab (design note 53 §1).

   One place for the food in the house: the pantry, recipes and the week's shopping list. The owner asked for no menus inside
   menus, so it is one page, and the "On this page" row (js/views/jumpbar.js) jumps to each part.

   1. Pantry: how many items are kept where, and how many are past their best-before date. "Open the pantry" opens the Pantry
      sheet (js/views/pantry.js). Add keeps its own Pantry button.
   2. Recipes: saved meals that make more than one serving, with "Add to a day" and "Edit" (the sheets of js/views/plan.js).
      "Import a recipe" and "Suggest recipes with AI" moved here from Plan; Plan keeps Meals & combos.
   3. Shopping lists: the stored lists (js/views/shopping.js, design note 53 step 2), then "What the plan needs": the card that was
      at the bottom of Plan, for the week Plan shows (js/views/plan.js loadShopping), with "Add to my list".

   The pantry and recipes store nothing new here. Text only, built with h(). */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, h, clear, request, router, state, util } = KH;
  if (!$('#view-kitchen')) return;

  const PLACE_LABEL = { cupboard: 'Cupboard', fridge: 'Fridge', freezer: 'Freezer' };
  const plan = () => KH.views && KH.views.plan;
  let pantryTurn = 0;

  async function loadPantry() {
    const turn = ++pantryTurn;
    const sum = clear($('#kitchen-pantry-sum'));
    const sub = $('#kitchen-pantry-sub');
    let items;
    try { ({ items } = await request('GET', '/api/pantry', undefined, { noQueue: true })); } catch (e) {
      if (turn !== pantryTurn) return;
      sub.textContent = '';
      sum.append(h('li', { class: 'form-error', role: 'alert' }, 'Your pantry could not be loaded. Try again.'));
      return;
    }
    if (turn !== pantryTurn) return;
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

  function renderRecipes() {
    const P = plan();
    const el = clear($('#kitchen-recipes'));
    if (!P) return;
    const recipes = (state.meals || []).filter(P.isRecipe);
    $('#kitchen-recipes-sub').textContent = recipes.length ? `${recipes.length} ${recipes.length === 1 ? 'recipe' : 'recipes'}` : '';
    if (!recipes.length) {
      el.append(h('li', { class: 'empty-state' }, 'No recipes yet. Import one from a recipe page, or paste its ingredients.'));
      return;
    }
    for (const t of recipes) {
      const servings = Math.round(t.servings_made * 100) / 100;
      el.append(h('li', { class: 'saved-meal' },
        h('div', { class: 'saved-meal-main' }, h('div', { class: 'row-main' },
          h('div', { class: 'row-title' }, t.name),
          h('div', { class: 'row-sub' }, `Makes ${servings} ${servings === 1 ? 'serving' : 'servings'} · ${t.items.length} ${t.items.length === 1 ? 'food' : 'foods'}`))),
        h('div', { class: 'saved-meal-actions' },
          h('button', { class: 'btn secondary', type: 'button', onclick: (ev) => P.openApplySheet({ mealId: t.id, trigger: ev.currentTarget }) }, 'Add to a day'),
          h('button', { class: 'link-btn', type: 'button', 'aria-label': `Edit ${t.name}`, onclick: (ev) => P.openMealEditor(t, ev.currentTarget) }, 'Edit'))));
    }
  }

  async function loadRecipes() {
    const P = plan();
    if (!P) return;
    P.aiRecipesOn().then((on) => { $('#ai-recipes-row').hidden = !on; });
    try { await KH.loadMeals(true); } catch (e) { KH.toastError(e); return; }
    renderRecipes();
  }

  function focusShopping() {
    const head = $('#lists-h');
    if (!head) return;
    if (!head.hasAttribute('tabindex')) head.setAttribute('tabindex', '-1');
    head.scrollIntoView({ block: 'start' });
    head.focus({ preventScroll: true });
  }

  $('#kitchen-open-pantry').addEventListener('click', (e) => { if (KH.views.pantry) KH.views.pantry.open(e.currentTarget); });
  // The pantry sheet changes items; the summary follows when it closes.
  const pantrySheet = $('#sheet-pantry');
  if (pantrySheet) pantrySheet.addEventListener('close', () => { if (state.view === 'kitchen') loadPantry(); });

  router.register('kitchen', () => {
    loadPantry();
    loadRecipes();
    if (plan()) plan().loadShopping();
    if (KH.views.shopping) KH.views.shopping.load();
  });
  KH.views = KH.views || {};
  KH.views.kitchen = { renderRecipes, focusShopping, loadPantry };
})();
