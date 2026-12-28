/* Kidney Diet Log — Add view: food search with category chips, saved-meal shortcuts, and the
   sheets that log food: the entry sheet (add + edit, warnings before saving), Quick add and
   the USDA search / import sheet. Meal guidance (js/views/guidance.js, KH.guidance) adds "What fits
   now" above the search and, in the entry sheet, "Used to treat a low" and swap ideas. Barcodes
   (js/scan.js, KH.scan) add where a food's data came from to the entry sheet, and Quick add's label
   photo; Quick add takes the barcode and the ingredient list, which the additive scan reads (shown
   before saving with the browser twin js/engine/additives.js; the server scans again on save).
   Nutrients a label does not list read "not listed", never 0. */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, s, $, $$, clear, api, state, toast, toastError, router, sheets, confirm } = KH;
  const { NUT, NUTRIENTS, FLAGS, FLAG, MEAL_LABEL, fmtNum, fmtWithUnit, fmtServings, evaluateWarnings } = KH.rules;
  const { KEY_NUMBERS, ROW_NUMBERS, LEVEL_TEXT, ratingIcon, levelPill, renderWarnings, selectedMeal, setMeal, selectedStatus, setStatus,
    dashedIcon, scaledNutrients, impactOn, unknownOf, atLeast, atLeastWords } = KH.ui;
  const { todayStr, fmtDateLong, defaultStatusFor, defaultMealForNow, debounce, numOrNull } = KH.util;
  const { MOCK } = KH.flags;

  const searchInput = $('#food-search');
  const chipsEl = $('#category-chips');
  const resultsEl = $('#food-results');
  const resultsHeading = $('#results-heading');
  const resultsCount = $('#results-count');
  let addInitialized = false;
  let searchRequest = 0;

  async function initAdd() {
    if (KH.household) KH.household.loadInvites().catch((e) => console.warn('Household invites:', e)); // js/views/household.js
    if (KH.sharedMeals) KH.sharedMeals.load().catch((e) => console.warn('Shared meals:', e)); // js/views/shared_meals.js
    if (KH.peptides) KH.peptides.add().catch((e) => console.warn('Peptides:', e)); // js/views/peptides.js: hidden unless used
    if (KH.glucose) KH.glucose.add().catch((e) => console.warn('Blood sugar:', e)); // js/views/glucose.js: hidden unless used
    if (KH.guidance) KH.guidance.add(); // reads state.addMealHint before a sheet consumes it
    if (!addInitialized) {
      addInitialized = true;
      try {
        const res = await api.categories();
        state.categories = res.categories || [];
      } catch (e) { toastError(e); }
      renderChips();
    }
    runSearch();
    KH.loadMeals().then(renderSavedShortcuts).catch(() => renderSavedShortcuts());
  }
  $('#saved-shortcuts-manage').addEventListener('click', () => router.show('plan'));
  // Drawn once per saved-meals list (KH.loadMeals keeps the same list until it changes): Add and What fits open faster.
  let shortcutsFor;
  function renderSavedShortcuts() {
    const meals = state.meals || [];
    if (meals === shortcutsFor) return;
    shortcutsFor = meals;
    const wrap = $('#saved-shortcuts');
    const list = clear($('#saved-shortcuts-list'));
    wrap.hidden = !meals.length;
    for (const t of meals) {
      // A total skips foods that do not list the value: "≥ 30" when some do not, "not listed" when none does (never 0).
      const value = (k, words) => {
        if (t.per_serving && t.per_serving[k] == null) return 'not listed';
        const unk = unknownOf(t.unknown, k);
        return words ? atLeastWords(fmtNum(t.totals[k], k), unk) : atLeast(fmtNum(t.totals[k], k), unk);
      };
      // The list item wraps the button: a role="listitem" on the <button> itself would hide its
      // button role from screen readers (ARIA in HTML forbids that combination).
      const b = h('button', { class: 'meal-chip', type: 'button',
        'aria-label': `Add saved meal ${t.name}: ${t.items.length} ${t.items.length === 1 ? 'food' : 'foods'}, carbs ${value('carbs_g', true)}${value('carbs_g') === 'not listed' ? '' : ' g'}` },
        ratingIcon(t.kidney_rating, { decorative: true }),
        h('span', { class: 'meal-chip-main' }, h('span', { class: 'meal-chip-name' }, t.name),
          h('span', { class: 'meal-chip-sub' }, `${t.items.length} ${t.items.length === 1 ? 'food' : 'foods'} · carbs ${value('carbs_g')}${value('carbs_g') === 'not listed' ? '' : ' g'} · ${(KH.ui && KH.ui.GENERAL) ? `kcal ${value('calories_kcal')}` : `K ${value('potassium_mg')}`}`)));
      b.addEventListener('click', () => KH.views.plan.openApplySheet({ mealId: t.id, date: state.date, meal: state.addMealHint || defaultMealForNow(), status: state.addStatusHint, trigger: b }));
      list.append(h('div', { class: 'meal-chip-item', role: 'listitem' }, b));
    }
  }
  function renderChips() {
    clear(chipsEl);
    const mk = (label, value) => {
      const b = h('button', { class: 'chip', type: 'button', 'aria-pressed': state.category === value ? 'true' : 'false' }, label);
      b.addEventListener('click', () => { state.category = value; renderChips(); runSearch(); });
      return b;
    };
    chipsEl.append(mk('All', ''));
    for (const c of state.categories) chipsEl.append(mk(c, c));
  }
  async function runSearch() {
    const reqId = ++searchRequest;
    const q = searchInput.value.trim();
    for (const old of document.querySelectorAll('.results-estimate')) old.remove();
    state.query = q;
    // While a search is typed, its results come right under the search box: the ideas and the saved meals step aside (css/add.css).
    $('#view-add').classList.toggle('searching', !!q);
    if (/^https?:\/\/\S+$/i.test(q) && KH.recipeImportView) { renderLink(q); return; } // a pasted link is a recipe, not a food's name
    try {
      const res = await api.foods({ q, category: state.category, limit: 25 });
      if (reqId !== searchRequest) return;
      renderResults(res.foods || []);
      if (q && !state.category) { searchEverywhere(q, reqId, res.foods || []); usdaLater(q, reqId, res.foods || []); offerEstimate(q, reqId); }
      // Offline, js/offline.js searches the foods this device has seen.
      if (res.offline) resultsCount.textContent = `Offline: ${resultsCount.textContent ? `${resultsCount.textContent} ` : ''}saved on this device`;
    } catch (e) { if (reqId === searchRequest) renderSearchFailed(e); }
  }
  searchInput.addEventListener('input', debounce(runSearch, 250));
  searchInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); runSearch(); } });

  function showHeading() {
    const browsing = !state.query && !state.category;
    resultsHeading.textContent = browsing ? 'Recent foods' : state.query ? `Results for “${state.query}”` : state.category;
  }
  // A failed search takes the place of the old results, so they never read as the answer to the new one.
  function renderSearchFailed(err) {
    clear(resultsEl);
    showHeading();
    resultsCount.textContent = '';
    const retry = h('button', { class: 'btn secondary', type: 'button' }, 'Retry');
    retry.addEventListener('click', () => runSearch());
    const why = String((err && (err.detail || err.message)) || 'something went wrong').replace(/\.$/, '');
    resultsEl.append(h('li', { class: 'empty-state' }, h('span', { role: 'alert' }, `Could not search: ${why}. `), retry));
  }
  function renderLink(url) {
    clearTimeout(usdaTimer);
    clear(resultsEl);
    resultsHeading.textContent = 'A link';
    resultsCount.textContent = '';
    const read = h('button', { class: 'btn primary', type: 'button', id: 'results-read-recipe' }, 'Read the recipe');
    read.addEventListener('click', () => KH.recipeImportView.open({ trigger: read, url, onSaved: (meal) => {
      searchInput.value = '';
      runSearch();
      if (meal && meal.id && KH.views.recipes) KH.views.recipes.open(meal.id);
    } }));
    resultsEl.append(h('li', { class: 'empty-state' }, 'This is a web link. The app can read a recipe from it. ', h('span', { class: 'empty-actions' }, read)));
  }
  function renderResults(foods) {
    clear(resultsEl);
    showHeading();
    resultsCount.textContent = foods.length ? `${foods.length}${foods.length >= 25 ? '+' : ''} ${foods.length === 1 ? 'food' : 'foods'}` : '';
    if (!foods.length) {
      const q = ($('#food-search') ? $('#food-search').value : '').trim();
      const usdaBtn = q && !(MOCK && !KH.flags.DEVICE)
        ? h('button', { class: 'btn secondary', type: 'button', id: 'results-usda-empty', onclick: (e) => openUsda(e.currentTarget) }, `Search USDA for “${q}”`) : null;
      // A food that is in no database (a shop's own pack, for one): three steps from its pack (design note 45).
      const newBtn = h('button', { class: 'btn secondary', type: 'button', id: 'results-new-food',
        onclick: (e) => openQuick({ name: q, trigger: e.currentTarget, guide: true }) }, 'Add it from its pack');
      resultsEl.append(h('li', { class: 'empty-state' }, 'No foods match. Try fewer words, or add the food from its pack. ',
        h('span', { class: 'empty-actions' }, usdaBtn, newBtn)));
      return;
    }
    for (const f of foods) resultsEl.append(h('li', {}, foodRow(f)));
  }
  // One search for everything (owner, 2026-12-20: "a full search that searches usda but also basically everything else in feedme
  // and tags what it is"). Foods come first from GET /api/foods; your saved meals, recipes and pantry items that match are put
  // above them, and USDA's own results below once typing stops. Each row says where it came from.
  const SOURCE_TAG = { builtin: 'Food list', usda: 'USDA', off: 'Open Food Facts', custom: 'Your food', user: 'Your food' };
  const tagPill = (text) => h('span', { class: 'food-source' }, text);
  const has = (name, q) => String(name || '').toLowerCase().includes(q.toLowerCase());
  function extraRow(title, sub, tag, onClick, photo = null) {
    const main = h('div', { class: 'row-main' }, h('div', { class: 'row-title' }, title, tagPill(tag)), sub ? h('div', { class: 'row-sub' }, sub) : null);
    if (photo) KH.pics.put(main, photo.id);
    const btn = h('button', { class: 'row-btn', type: 'button' }, main);
    btn.addEventListener('click', () => onClick(btn));
    return h('li', { class: 'search-extra' }, btn);
  }
  async function searchEverywhere(q, reqId, foods) {
    const quiet = { noQueue: true };
    // Extras never break the food search: a failed or missing source just adds nothing.
    const soft = (fn, empty) => Promise.resolve().then(fn).catch(() => empty);
    const [meals, recipes, pantry] = await Promise.all([
      soft(() => KH.loadMeals(), state.meals || []),
      soft(() => KH.request('GET', `/api/recipes?${new URLSearchParams({ q })}`, undefined, quiet).then((r) => r.recipes || []), []),
      soft(() => KH.request('GET', '/api/pantry', undefined, quiet).then((r) => r.items || []), []),
    ]);
    if (reqId !== searchRequest) return;
    const recipeIds = new Set(recipes.map((r) => r.id));
    const rows = [
      ...recipes.slice(0, 5).map((r) => extraRow(r.name, r.servings ? `Makes ${r.servings}` : null, 'Recipe',
        () => KH.views.recipes && KH.views.recipes.open(r.id))),
      ...(meals || []).filter((m) => has(m.name, q) && !recipeIds.has(m.id)).slice(0, 5).map((m) => extraRow(m.name,
        `${m.items.length} ${m.items.length === 1 ? 'food' : 'foods'}`, 'Meal',
        (b) => KH.views.plan.openApplySheet({ mealId: m.id, date: state.date, meal: state.addMealHint || defaultMealForNow(), status: state.addStatusHint, trigger: b }))),
      ...pantry.filter((i) => has(i.name, q)).slice(0, 5).map((i) => extraRow(i.name, i.place ? `In the ${i.place}` : null, 'Pantry', async (b) => {
        if (!i.food_id) { if (KH.views.pantry) KH.views.pantry.edit(i, b); return; }
        try { openEntrySheet('add', { food: await api.food(i.food_id), trigger: b }); } catch (e) { toastError(e); }
      }, i.photo)),
    ];
    if (!rows.length) return;
    const empty = resultsEl.querySelector('.empty-state');
    if (empty && !foods.length) empty.firstChild.textContent = 'No foods match, but these do. ';
    resultsEl.prepend(...rows);
  }
  // A dish that is in no list, such as a restaurant meal (owner, 2026-12-24): the AI estimates it from its name. Shown under the
  // results when Describe a meal is on.
  async function offerEstimate(q, reqId) {
    if (!KH.ai || q.length < 3) return;
    let on = false;
    try { const st = await KH.ai.status(); on = !!(st && st.available && st.features && st.features.parse_meal); } catch (e) { return; }
    if (!on || reqId !== searchRequest ) return;
    for (const old of document.querySelectorAll('.results-estimate')) old.remove();
    const b = h('button', { class: 'btn secondary', type: 'button', id: 'results-estimate' }, `Estimate “${q}” with AI`);
    b.addEventListener('click', () => KH.ai.openDescribe({ say: q, trigger: b }));
    resultsEl.after(h('div', { class: 'results-estimate' }, b));
  }
  let usdaTimer = null;
  // USDA FoodData Central, once typing stops (each search counts against the server's USDA key; js/views/foodpick.js). A server with
  // no USDA key, or over its limit, just adds nothing; the USDA sheet says why.
  function usdaLater(q, reqId, foods) {
    clearTimeout(usdaTimer);
    if (!KH.foodPick || !KH.foodPick.canUsda(q)) return;
    usdaTimer = setTimeout(async () => {
      const found = await KH.foodPick.usdaClosest(q, foods);
      if (reqId !== searchRequest || !found.length) return;
      const empty = resultsEl.querySelector('.empty-state');
      if (empty) empty.remove();
      for (const f of found) {
        resultsEl.append(extraRow(f.description, [f.brand, f.category].filter(Boolean).join(' · ') || null, 'USDA', async (b) => {
          b.disabled = true;
          try {
            const food = await api.usdaImport(f.fdc_id);
            openEntrySheet('add', { food, trigger: b });
          } catch (e) { toastError(e); } finally { b.disabled = false; }
        }));
      }
      const more = h('button', { class: 'link-btn', type: 'button', id: 'results-usda' }, 'More from USDA');
      more.addEventListener('click', (e) => openUsda(e.currentTarget));
      resultsEl.append(h('li', { class: 'search-extra' }, more));
    }, 700);
  }

  function foodRow(f) {
    const nums = h('div', { class: 'row-nums' });
    for (const k of ROW_NUMBERS) nums.append(h('span', { class: 'n' }, `${NUT[k].short} `, h('b', {}, fmtNum(f.nutrients[k], k)), ` ${NUT[k].unit}`));
    const btn = h('button', { class: 'row-btn', type: 'button' },
      ratingIcon(f.kidney_rating),
      KH.pics.onFood(h('div', { class: 'row-main' },
        h('div', { class: 'row-title' }, f.name, f.brand ? h('span', { class: 'row-sub' }, ` (${f.brand})`) : null,
          f.source ? tagPill(SOURCE_TAG[f.source] || f.source) : null),
        h('div', { class: 'row-sub' }, f.serving_desc, f.flags && f.flags.includes('hypo_treatment') ? ' · for treating a low' : '')), f.id),
      nums);
    btn.addEventListener('click', () => openEntrySheet('add', { food: f, trigger: btn }));
    return btn;
  }

  // ---------------------------------------------------------------------------
  // ENTRY sheet (add + edit)
  // ---------------------------------------------------------------------------
  const entryDlg = $('#sheet-entry');
  // A save for a sheet that was closed or reopened since: leave that sheet alone, but say it failed (the person may think it saved).
  const lateFailed = (err) => { if (!err || !err.handled) toast('An earlier save did not go through. Check it and try again.', 'error'); };
  const entryForm = $('#entry-form');
  const entryServings = $('#entry-servings');
  const entryGrams = $('#entry-grams');
  const entryNote = $('#entry-note');
  const entryDate = $('#entry-date');
  const sheet = { mode: 'add', food: null, entry: null, perServing: null, lastEdited: 'servings', amountTouched: false, busy: false,
    turn: 0, writeTurn: null, pendingFood: null };
  sheets.setup(entryDlg);
  const lockedEntryFields = new Map();
  const entryCurrent = (turn) => entryDlg.open && sheet.turn === turn;
  function restoreEntryFields() {
    for (const [field, disabled] of lockedEntryFields) field.disabled = disabled;
    lockedEntryFields.clear();
  }
  function entryButtons() {
    for (const id of ['entry-save', 'entry-delete', 'entry-delete-food']) $(`#${id}`).disabled = sheet.busy;
  }
  function startEntryWrite(turn) {
    sheet.busy = true; sheet.writeTurn = turn;
    for (const field of entryForm.querySelectorAll('input, select, textarea, button')) {
      if (field.hasAttribute('data-close')) continue;
      lockedEntryFields.set(field, field.disabled); field.disabled = true;
    }
    entryButtons();
  }
  function finishEntryWrite() {
    sheet.busy = false; sheet.writeTurn = null;
    restoreEntryFields(); applyPendingFood(); entryButtons();
  }
  entryDlg.addEventListener('close', () => { sheet.turn++; sheet.pendingFood = null; });

  function perServingFromEntry(entry) {
    const out = {};
    for (const n of NUTRIENTS) {
      const v = entry.nutrients ? entry.nutrients[n.key] : null;
      out[n.key] = v == null || !entry.servings ? v : v / entry.servings;
    }
    return out;
  }
  function updateStatusHint() {
    const st = selectedStatus($('#entry-status'));
    const date = sheet.mode === 'edit' && entryDate.value ? entryDate.value : state.date;
    const when = date === todayStr() ? 'today' : date > todayStr() ? 'that day' : 'this day';
    $('#entry-status-hint').textContent = st === 'planned'
      ? `Planned foods count toward the projected total for ${when}, not the eaten total. Tap "Eaten" later.`
      : `Counts toward the eaten total for ${when}.`;
  }
  function updateEntryCta() {
    // Planning a food must not read like eating it: title and primary button follow the status.
    if (sheet.mode !== 'add') return;
    const planned = selectedStatus($('#entry-status')) === 'planned';
    const meal = MEAL_LABEL[selectedMeal($('#entry-meal'))] || 'meal';
    $('#sheet-entry-title').textContent = planned ? 'Plan food' : 'Add food';
    $('#entry-save').textContent = planned ? `Plan for ${meal.toLowerCase()}` : `Add to ${meal.toLowerCase()}`;
  }
  $('#entry-status').addEventListener('change', () => { updateStatusHint(); updateEntryCta(); updatePreview(); });
  $('#entry-meal').addEventListener('change', updateEntryCta);
  entryDate.addEventListener('change', updateStatusHint);

  // servings / status: prefilled by a suggestion (KH.guidance: What fits now, swap ideas).
  async function openEntrySheet(mode, { food, entry, meal, trigger, servings = null, status = null }) {
    restoreEntryFields();
    KH.forms.clearFieldErrors(entryForm);
    const turn = ++sheet.turn;
    sheet.pendingFood = null;
    sheet.mode = mode; sheet.food = food || null; sheet.entry = entry || null;
    sheet.lastEdited = 'servings'; sheet.amountTouched = false;
    entryDlg.dataset.mode = mode;
    $('#sheet-entry-title').textContent = mode === 'add' ? 'Add food' : 'Edit entry';
    $('#entry-save').textContent = mode === 'add' ? 'Add to meal' : 'Save changes';
    const name = food ? food.name : entry.food_name;
    sheet.perServing = food ? food.nutrients : perServingFromEntry(entry);
    drawFix();
    renderSheetFood();
    setMeal($('#entry-meal'), entry ? entry.meal : meal || state.addMealHint || defaultMealForNow());
    setStatus($('#entry-status'), entry ? entry.status || 'eaten' : status || state.addStatusHint || defaultStatusFor(state.date));
    state.addMealHint = null; state.addStatusHint = null;
    updateStatusHint();
    updateEntryCta();
    entryServings.value = entry ? String(Math.round(entry.servings * 1000) / 1000) : servings != null ? String(Math.round(servings * 1000) / 1000) : '1';
    if (KH.left) KH.left.opened(mode, entry || null); // Left some (js/views/left.js): edit only
    if (KH.scale) KH.scale.sheetOpened(); // the kitchen scale (js/views/scale.js): shows "Use the kitchen scale" when there is one
    entryGrams.value = entry && entry.grams != null ? String(Math.round(entry.grams * 10) / 10) : ''; // a scale weighs to 0.1 g
    entryNote.value = entry && entry.note ? entry.note : '';
    entryDate.value = entry ? entry.date : state.date;
    entryGrams.disabled = !food;
    $('#entry-grams-hint').textContent = food ? `1 serving = ${fmtNum(food.serving_g, 'fluid_ml')} ${gramWord(food)}` : 'Loading serving size…';
    applyWeightRule(food);
    $('#entry-delete-food').hidden = !(mode === 'add' && food && food.source !== 'builtin');
    if (food && !entryGrams.value) syncGramsFromServings();
    showAmount();
    if (KH.guidance) KH.guidance.entry.open({ mode, food, entry, onChange: updatePreview });
    findStock(mode, food, turn);
    updatePreview();
    entryButtons();
    sheets.open(entryDlg, trigger, entryServings);
    if (mode === 'add') KH.pics.findFood(food).then((found) => { if (found && entryCurrent(turn)) renderSheetFood(); });
    if (!food && entry && entry.food_id == null) {
      $('#entry-grams-hint').textContent = 'Serving size unavailable offline';
    } else if (!food && entry) {
      try {
        const f = await api.food(entry.food_id);
        if (!entryCurrent(turn)) return;
        sheet.pendingFood = { f, mode, entry, turn };
        applyPendingFood();
      } catch (e) {
        if (!entryCurrent(turn)) return;
        $('#entry-grams-hint').textContent = 'Serving size unavailable';
        $('#sheet-entry-food').textContent = name;
      }
    }
  }
  // "Correct the numbers" on the entry sheet. Adding: the sheet goes on with the corrected food. Changing an entry: that entry gets
  // the new numbers too; other days keep theirs.
  const fixBtn = $('#entry-fix');
  function drawFix() {
    if (fixBtn) fixBtn.hidden = !canFix(sheet.food) || !!(sheet.entry && sheet.entry.pending);
    if (KH.offSend) KH.offSend.draw(sheet.food); // js/views/off_send.js
    usdaBtn.hidden = !(sheet.mode === 'add' && sheet.food && sheet.food.source === 'off' && sheet.food.gtin && !(MOCK && !KH.flags.DEVICE));
  }
  // USDA does not have this barcode, but may list the product under another one, such as the single bottle's (owner, 2026-12-26).
  const usdaBtn = $('#entry-usda');
  usdaBtn.addEventListener('click', () => {
    const food = sheet.food;
    if (!food || sheet.busy) return;
    const words = food.brand && !food.name.toLowerCase().includes(food.brand.toLowerCase()) ? `${food.brand} ${food.name}` : food.name;
    entryDlg.close();
    findInUsda({ code: KH.gtin.offCode(food.gtin), q: words, trigger: $('#food-search') });
  });
  if (fixBtn) fixBtn.addEventListener('click', () => {
    const { food, entry, mode } = sheet;
    if (!food || sheet.busy) return;
    correctFood(food, { trigger: fixBtn, onFixed: async (mine) => {
      runSearch();
      if (mode === 'add') {
        if (!entryDlg.open || sheet.food !== food) return;
        const servings = servingsValue();
        const grams = sheet.lastEdited === 'grams' ? entryGrams.value : '';
        const more = { meal: selectedMeal($('#entry-meal')), status: selectedStatus($('#entry-status')), servings };
        entryDlg.close();
        await openEntrySheet('add', { food: mine, ...more });
        if (grams) { entryGrams.value = grams; entryGrams.dispatchEvent(new Event('input', { bubbles: true })); }
        return;
      }
      await api.updateEntry(entry.id, { food_id: mine.id }, entry);
      state.dayLoadedFor = null;
      entryDlg.close();
      KH.views.today.loadDay();
    } });
  });
  // The food is in the pantry (owner, 2026-12-25): what is logged can come out of it, and the box can be weighed for the amount. The
  // stock follows the entry when it is changed or deleted (app/pantry.py follow_entry).
  const takeRow = $('#entry-take-row');
  function drawTake() { takeRow.hidden = !sheet.stock || selectedStatus($('#entry-status')) === 'planned'; }
  async function findStock(mode, food, turn) {
    sheet.stock = null; sheet.takeItem = null; sheet.takeHome = null; $('#entry-take').checked = true; drawTake();
    if (mode !== 'add' || !KH.views.pantry || !food || !food.serving_g || !KH.off.weightKnown(food)) return;
    const items = await KH.views.pantry.matching([food.id]);
    if (!entryCurrent(turn) || !items) return;
    let mine = items.filter((it) => it.food_id === food.id && (it.unit || 'g') === 'g' && (it.packs > 0 || it.open_g > 0));
    const from = mine.length ? await KH.views.pantry.holding(mine, [food.id]) : null; // several locations: the one the person is at
    if (!entryCurrent(turn)) return;
    if (from) mine = mine.filter((it) => from.homes.length && it.home_id === from.home);
    if (!mine.length) return;
    sheet.stock = mine; sheet.takeHome = from ? from.home : null;
    $('#entry-take').checked = !from || from.tick;
    $('#entry-take-text').textContent = from ? `Take it out of the pantry at ${mine[0].home}` : 'Take it out of the pantry';
    drawTake();
  }
  $('#entry-status').addEventListener('change', drawTake);
  $('#entry-take-weigh').addEventListener('click', (e) => {
    if (!sheet.stock || sheet.busy) return;
    const turn = sheet.turn;
    const item = [...sheet.stock].sort((a, b) => (b.open_g > 0) - (a.open_g > 0) || (a.best_before || '9').localeCompare(b.best_before || '9') || a.id - b.id)[0];
    KH.views.pantry.weighFor(item, e.currentTarget, (grams) => {
      if (!entryCurrent(turn)) return;
      sheet.takeItem = item.id; $('#entry-take').checked = true;
      entryGrams.value = String(grams); entryGrams.dispatchEvent(new Event('input', { bubbles: true }));
    });
  });
  // After the entry is saved. Answers what to add to the message.
  async function takeStock(created, food, servings, grams, itemId, home) {
    const g = grams != null ? grams : Math.round(servings * food.serving_g * 10) / 10;
    try {
      const res = await KH.views.pantry.takeFor(created, { food_id: food.id, grams: g, ...(itemId ? { item_id: itemId } : {}) }, home);
      return res.used.length ? '. Taken out of the pantry' : '';
    } catch (e) { return '. The pantry could not be updated'; }
  }
  function applyPendingFood() {
    const pending = sheet.pendingFood;
    if (!pending || (sheet.busy && sheet.writeTurn === sheet.turn)) return;
    sheet.pendingFood = null;
    const { f, mode, entry, turn } = pending;
    if (!entryCurrent(turn)) return;
    sheet.food = f;
    sheet.perServing = f.nutrients;
    drawFix();
    entryGrams.disabled = false;
    $('#entry-grams-hint').textContent = `1 serving = ${fmtNum(f.serving_g, 'fluid_ml')} ${gramWord(f)}`;
    applyWeightRule(f);
    if (!entryGrams.value) syncGramsFromServings();
    showAmount();
    renderSheetFood();
    if (KH.guidance) KH.guidance.entry.open({ mode, food: f, entry, onChange: updatePreview, refresh: true });
    updatePreview();
  }
  // Sodium and potassium the food does not list: a green tick would read as safe when nobody knows.
  function unlisted(nutrients) {
    const names = ['sodium_mg', 'potassium_mg'].filter((k) => NUT[k] && nutrients && nutrients[k] == null).map((k) => NUT[k].label.toLowerCase());
    return names.length ? `${names.join(' and ').replace(/^./, (c) => c.toUpperCase())} ${names.length > 1 ? 'are' : 'is'} not listed` : '';
  }
  function renderSheetFood() {
    const f = sheet.food;
    const name = f ? f.name : sheet.entry.food_name;
    const sub = h('div', {}); // new each time, so a photo that arrives late never stands beside another food
    clear($('#sheet-entry-food')).append(sub);
    const foodId = f ? f.id : sheet.entry.food_id;
    KH.pics.onFood(sub, foodId, 'is-large');
    const rating = f ? f.kidney_rating : sheet.entry.kidney_rating;
    sub.append(h('span', { class: 'sheet-food-name' }, name), f && f.brand ? ` (${f.brand})` : '', f ? ` · ${f.serving_desc}` : '', ' ', f && rating !== 'red' && rating !== 'yellow' && unlisted(f.nutrients)
      ? h('span', { class: 'pill' }, unlisted(f.nutrients)) : levelPill(rating, rating === 'red' ? 'High concern' : rating === 'yellow' ? 'Moderate' : (KH.brand && KH.brand.edition === 'general') ? 'Nothing to watch' : 'Kidney-friendly'));
    const servingsOnly = f && KH.off && !KH.off.weightKnown(f);
    $('#entry-serving-desc').textContent = !f ? '' : servingsOnly
      ? `1 serving = ${f.serving_desc}. Log it in servings: the values are for the product as prepared.` : `1 serving = ${f.serving_desc}`;
    // Makers change a package's serving and recipe, and a list keeps the old label (a report, 2026-12-26: 1/3 cup here, 1/2 cup on the bag).
    if (f && f.gtin && ['usda', 'off'].includes(f.source) && canFix(f) && !(sheet.entry && sheet.entry.pending)) {
      $('#entry-serving-desc').append(' ', h('button', { class: 'link-btn', type: 'button', id: 'entry-fix-serving', onclick: () => fixBtn.click() }, 'Your package says something else?'));
    }
    const chips = clear($('#sheet-entry-flags'));
    for (const fl of (f && f.flags) || []) {
      if ((KH.ui && KH.ui.GENERAL) && KH.ui.KIDNEY_FLAGS.has(fl)) continue; // general edition: no kidney flags
      const def = FLAG[fl];
      chips.append(h('span', { class: `flag-chip ${def ? def.kind : ''}` }, def ? def.label : fl));
    }
    const notes = $('#sheet-entry-notes');
    const kidneyNotes = !(KH.ui && KH.ui.GENERAL) && f && f.kidney_notes ? f.kidney_notes : ''; // general edition: no kidney notes
    notes.hidden = !kidneyNotes;
    notes.textContent = kidneyNotes;
    if (KH.scan) KH.scan.renderWarning($('#sheet-entry-warning'), f);
    if (KH.scan) KH.scan.renderProvenance($('#sheet-entry-provenance'), f); else $('#sheet-entry-provenance').hidden = true;
  }
  // A product with only prepared values (Open Food Facts) is logged in servings: its values are per serving as
  // prepared, but its serving weight is the product as sold, so grams would count the wrong amount (the server
  // refuses them: foods.weight_known). The grams field goes and the servings hint says why.
  // A drink reads in mL; the log keeps the same number as grams.
  const gramWord = (food) => (KH.amount && KH.amount.isDrink(food) ? 'mL' : 'g');
  function applyWeightRule(food) {
    const gramLabel = $('label[for="entry-grams"]');
    if (gramLabel) gramLabel.textContent = gramWord(food) === 'mL' ? 'Milliliters' : 'Grams';
    const known = !food || !KH.off || KH.off.weightKnown(food);
    sheet.servingsOnly = !known;
    entryGrams.closest('.field').hidden = !known;
    if (!known) { entryGrams.value = ''; sheet.lastEdited = 'servings'; }
    setAmountUnits(food);
  }
  // Another unit (js/engine/amount.js): oz and lb for every food, volume only when the food's serving gives one. It fills in
  // the grams, which stay what is saved. The unit last picked is kept while the app is open.
  const entryAmount = $('#entry-amount');
  const entryAmountUnit = $('#entry-amount-unit');
  const amountField = $('#entry-amount-field');
  let amountUnit = 'oz';
  function setAmountUnits(food) {
    if (!entryAmount || !entryAmountUnit || !KH.amount) return;
    const units = KH.amount.units(food);
    amountField.hidden = !food || sheet.servingsOnly;
    if (amountField.hidden) return;
    const drink = KH.amount.isDrink(food); // a drink has no weight ounces: 11 fl oz is not 11.46 oz
    entryAmountUnit.replaceChildren(...units.filter((u) => u.id !== 'g' && !(drink && ['oz', 'lb', 'ml'].includes(u.id))).map((u) => h('option', { value: u.id }, u.label)));
    entryAmountUnit.value = [...entryAmountUnit.options].some((o) => o.value === amountUnit) ? amountUnit : drink ? 'floz' : 'oz';
    const volume = units.find((u) => u.id === 'cup');
    $('#entry-amount-hint').textContent = volume ? `1 cup = ${fmtNum(Math.round(volume.grams), 'fluid_ml')} ${gramWord(food)}${drink ? '' : ', from the serving size'}` : '';
    showAmount();
  }
  function showAmount() {
    if (!entryAmount || !KH.amount || amountField.hidden) return;
    const g = entryGrams.value === '' ? null : KH.amount.fromGrams(entryGrams.value, entryAmountUnit.value, sheet.food);
    entryAmount.value = g == null ? '' : String(g);
  }
  function amountTyped() {
    const g = entryAmount.value === '' ? null : KH.amount.toGrams(entryAmount.value, entryAmountUnit.value, sheet.food);
    if (g == null) return;
    entryGrams.value = String(g);
    sheet.lastEdited = 'grams'; sheet.amountTouched = true;
    syncServingsFromGrams(); updatePreview();
  }
  if (entryAmount && entryAmountUnit) {
    entryAmount.addEventListener('input', amountTyped);
    entryAmountUnit.addEventListener('change', () => { amountUnit = entryAmountUnit.value; showAmount(); });
  }
  function servingsValue() { const v = Number(entryServings.value); return Number.isFinite(v) && v >= 0 ? v : 0; }
  function syncGramsFromServings() {
    if (sheet.servingsOnly) return;
    if (sheet.food && sheet.food.serving_g) entryGrams.value = String(Math.round(servingsValue() * sheet.food.serving_g));
  }
  function syncServingsFromGrams() {
    const g = Number(entryGrams.value);
    if (sheet.food && sheet.food.serving_g && Number.isFinite(g) && g >= 0) entryServings.value = String(Math.round((g / sheet.food.serving_g) * 100) / 100);
  }
  entryServings.addEventListener('input', () => { sheet.lastEdited = 'servings'; sheet.amountTouched = true; syncGramsFromServings(); showAmount(); updatePreview(); });
  entryGrams.addEventListener('input', () => { sheet.lastEdited = 'grams'; sheet.amountTouched = true; syncServingsFromGrams(); showAmount(); updatePreview(); });
  $$('.step-btn', entryDlg).forEach((b) => b.addEventListener('click', () => {
    const next = Math.max(0, Math.round((servingsValue() + Number(b.dataset.step)) * 100) / 100);
    entryServings.value = String(next);
    sheet.lastEdited = 'servings'; sheet.amountTouched = true;
    syncGramsFromServings(); showAmount(); updatePreview();
  }));
  $('#entry-meal').addEventListener('change', updatePreview);

  function previewServings() {
    // When the weight was typed last, preview with the exact ratio the server scales the entry by
    // (grams / serving_g, unrounded; only the entry's displayed `servings` is rounded to 3
    // decimals), not the 2-decimal number shown in the servings box, so the numbers read before
    // saving are the numbers seen after saving.
    const g = Number(entryGrams.value);
    if (sheet.lastEdited === 'grams' && sheet.food && sheet.food.serving_g && Number.isFinite(g) && g > 0) {
      return g / sheet.food.serving_g;
    }
    return servingsValue();
  }
  function updatePreview() {
    const sv = previewServings();
    const scaled = scaledNutrients(sheet.perServing, sv);
    $('#entry-preview-amount').textContent = `${fmtServings(sv)}${entryGrams.value ? ` · ${entryGrams.value} ${gramWord(sheet.food)}` : ''}`;
    // A value the label does not give is "not listed" (unknown), never 0 or a dash that reads as nothing (note 03 R7).
    const key = clear($('#entry-preview-key'));
    for (const k of KEY_NUMBERS) {
      const unknown = scaled[k] == null;
      key.append(h('div', { class: `kn${unknown ? ' kn-unknown' : ''}` }, h('span', { class: 'kn-v' }, unknown ? 'not listed' : fmtNum(scaled[k], k)),
        unknown ? null : h('span', { class: 'kn-u' }, NUT[k].unit), h('span', { class: 'kn-l' }, NUT[k].short)));
    }
    const all = clear($('#entry-preview-all'));
    for (const n of NUTRIENTS) {
      if (n.key === 'phosphorus_mg' && scaled[n.key] == null && KH.rules.EDITION === 'general') continue; // Feed Me: shown when it is listed
      all.append(h('div', { class: 'ng' }, h('span', {}, n.label), h('b', {}, scaled[n.key] == null ? 'not listed' : fmtWithUnit(scaled[n.key], n.key))));
    }

    // Warnings: the server's per-serving warnings for exactly one serving, else re-evaluated for this amount.
    const f = sheet.food;
    let warnings;
    if (sv === 1 && f && Array.isArray(f.warnings)) warnings = f.warnings;
    else warnings = evaluateWarnings(scaled, f ? f.flags : [], f ? f.kidney_notes : '', false);
    const box = $('#entry-warnings');
    const G = KH.guidance ? KH.guidance.entry : null;
    const impact = dayImpact(scaled, selectedMeal($('#entry-meal')));
    if (G) {
      G.update({ mode: sheet.mode, food: f, entry: sheet.entry, servings: sv, grams: Number(entryGrams.value) || null, lastEdited: sheet.lastEdited,
        amountTouched: sheet.amountTouched, meal: selectedMeal($('#entry-meal')), status: selectedStatus($('#entry-status')),
        date: sheet.mode === 'edit' && sheet.entry ? sheet.entry.date : state.date, warnings, impact });
    }
    // A low treatment is never warned against (note 06 F5): its numbers are shown as information.
    if (G && G.isHypo()) { G.renderHypoNote(box, scaled); return; }
    const gaps = unlisted(scaled);
    if (gaps && !warnings.length) {
      clear(box).append(h('div', { class: 'warning' }, dashedIcon(), h('div', {}, h('span', { class: 'w-level' }, `${gaps}. `),
        'The other numbers cross no per-serving threshold. Check the package for the rest.')));
    } else renderWarnings(box, warnings);
    // Day impact: where would today's running totals land after this entry?
    if (impact.length) {
      const list = h('div', { class: 'warnings impact' });
      for (const it of impact) {
        list.append(h('div', { class: `warning level-${it.level}` }, ratingIcon(it.level, { label: LEVEL_TEXT[it.level] }),
          h('div', {}, h('span', { class: 'w-level' }, `${it.level === 'over' ? 'Day total over. ' : 'Day total near limit. '}`), it.message)));
      }
      box.append(list);
    }
  }
  function dayImpact(scaled, meal) {
    const day = state.day;
    if (!day || state.dayLoadedFor !== (sheet.entry ? sheet.entry.date : state.date)) return [];
    return impactOn(day, scaled, meal, { editing: sheet.mode === 'edit' ? sheet.entry : null, status: selectedStatus($('#entry-status')) });
  }

  sheets.onSubmit(entryForm, async (e) => {
    e.preventDefault();
    if (sheet.busy || !entryDlg.open) return;
    const sv = servingsValue();
    // A wrong amount is said under its field and read with it (WCAG 3.3.1), not only in a toast.
    KH.forms.clearFieldErrors(entryForm);
    const servingsError = (message) => { KH.forms.fieldError(entryServings, message, entryServings.closest('.stepper')); entryServings.focus(); };
    if (!(sv > 0)) { servingsError('Servings must be more than 0.'); return; }
    if (sv > 1000) { servingsError('Servings must be 1000 or fewer.'); return; }
    const meal = selectedMeal($('#entry-meal'));
    const status = selectedStatus($('#entry-status'));
    const note = entryNote.value.trim() || null;
    const grams = sheet.lastEdited === 'grams' && entryGrams.value !== '' ? Number(entryGrams.value) : null;
    if (grams != null && !(grams > 0 && grams <= 100000)) { KH.forms.fieldError(entryGrams, 'Grams must be between 1 and 100,000.'); entryGrams.focus(); return; }
    const turn = sheet.turn;
    const current = () => entryCurrent(turn);
    const date = state.date;
    startEntryWrite(turn);
    try {
      if (sheet.mode === 'add') {
        const body = { date: state.date, meal, food_id: sheet.food.id, servings: sv, note, status };
        if (grams != null) body.grams = grams;
        const purpose = KH.guidance ? KH.guidance.entry.purpose('add') : undefined;
        if (purpose) body.purpose = purpose;
        const taking = !takeRow.hidden && $('#entry-take').checked && status === 'eaten' ? { food: sheet.food, item: sheet.takeItem, home: sheet.takeHome } : null;
        const created = await api.addEntry(body);
        state.dayLoadedFor = null;
        const out = taking ? await takeStock(created, taking.food, sv, grams, taking.item, taking.home) : '';
        if (!current()) return;
        entryDlg.close();
        const when = date !== todayStr() ? `, ${fmtDateLong(date)}` : '';
        // Offline (js/offline.js), the entry waits on this device and syncs when the server is reachable.
        const verb = created && created.pending ? 'Saved on this device:' : status === 'planned' ? 'Planned' : 'Added';
        toast(`${verb} ${created.food_name || sheet.food.name} ${status === 'planned' ? 'for' : 'to'} ${MEAL_LABEL[meal].toLowerCase()}${when}${out}`, 'ok');
        state.dayLoadedFor = null;
        router.show('today');
      } else {
        const body = { meal, note, status };
        if (entryDate.value && /^\d{4}-\d{2}-\d{2}$/.test(entryDate.value)) body.date = entryDate.value;
        if (sheet.amountTouched) { body.servings = sv; body.grams = grams; }
        const purpose = KH.guidance ? KH.guidance.entry.purpose('edit') : undefined;
        if (purpose) body.purpose = purpose;
        // The entry's version goes with the change (If-Match): if another device changed the entry meanwhile, nothing is
        // overwritten and the two versions are put side by side in Settings → This device (js/offline.js).
        const updated = await api.updateEntry(sheet.entry.id, body, sheet.entry);
        state.dayLoadedFor = null;
        if (!current()) return;
        entryDlg.close();
        toast(updated && updated.pending ? 'Saved on this device: the change reaches your server when it can be reached' : 'Entry updated', 'ok');
        if (state.date === date && body.date && body.date !== state.date) KH.views.today.setDate(body.date); else KH.views.today.loadDay();
      }
    } catch (err) {
      if (!current()) { lateFailed(err); return; }
      toastError(err);
      if (err && err.conflict) { entryDlg.close(); KH.views.today.loadDay(); $('#sync-badge').click(); } // the card waits in Settings → This device
    }
    finally { finishEntryWrite(); }
  });
  $('#entry-delete').addEventListener('click', (ev) => {
    const entry = sheet.entry;
    if (!entry || sheet.busy || !entryDlg.open) return;
    const turn = sheet.turn;
    const current = () => entryCurrent(turn);
    confirm.inline($('.sheet-foot', entryDlg), ev.currentTarget, {
      message: `Delete ${entry.food_name} from ${MEAL_LABEL[entry.meal].toLowerCase()}${entry.date !== todayStr() ? ` on ${fmtDateLong(entry.date)}` : ''}?`,
      confirmText: 'Delete entry',
      onConfirm: async () => {
        if (!current() || sheet.busy) return false;
        startEntryWrite(turn);
        try {
          const res = await api.deleteEntry(entry.id, entry);
          state.dayLoadedFor = null;
          if (!current()) return true;
          entryDlg.close();
          toast(res && res.pending ? 'Saved on this device: the entry is deleted when your server can be reached' : 'Entry deleted', 'ok');
          KH.views.today.loadDay();
          return true;
        } catch (err) {
          if (!current()) { lateFailed(err); return false; }
          toastError(err);
          if (err && err.conflict) { entryDlg.close(); KH.views.today.loadDay(); $('#sync-badge').click(); }
          return false;
        }
        finally { finishEntryWrite(); }
      },
    });
  });
  $('#entry-delete-food').addEventListener('click', (ev) => {
    const f = sheet.food;
    if (!f || sheet.busy || !entryDlg.open) return;
    const turn = sheet.turn;
    const current = () => entryCurrent(turn);
    confirm.inline($('.sheet-foot', entryDlg), ev.currentTarget, {
      message: `Delete the food "${f.name}" from your database? Logged entries keep their numbers.`,
      confirmText: 'Delete food',
      onConfirm: async () => {
        if (!current() || sheet.busy) return false;
        startEntryWrite(turn);
        try {
          await api.deleteFood(f.id);
          if (!current()) { runSearch(); return true; }
          entryDlg.close();
          toast('Food deleted', 'ok');
          runSearch();
          return true;
        } catch (err) { if (current()) toastError(err); else lateFailed(err); return false; }
        finally { finishEntryWrite(); }
      },
    });
  });

  // ---------------------------------------------------------------------------
  // QUICK ADD sheet
  // ---------------------------------------------------------------------------
  const quickDlg = $('#sheet-quick');
  const quickForm = $('#quick-form');
  sheets.setup(quickDlg);
  let quickTurn = 0;
  quickDlg.addEventListener('close', () => { quickTurn++; });
  // The order of a nutrition label (note 03 R8): serving, calories, fat, sodium, carbohydrate, fibre, sugars,
  // protein, potassium, phosphorus, calcium; fluid last (it is not on a label).
  const LABEL_ORDER = ['calories_kcal', 'fat_g', 'sat_fat_g', 'sodium_mg', 'carbs_g', 'fiber_g', 'sugar_g', 'protein_g', 'potassium_mg',
    'phosphorus_mg', 'calcium_mg', 'fluid_ml'];
  (function buildQuickForm() {
    const grid = $('#quick-nutrients');
    const order = [...LABEL_ORDER, ...NUTRIENTS.map((n) => n.key).filter((k) => !LABEL_ORDER.includes(k))];
    for (const n of order.map((k) => NUT[k]).filter(Boolean)) {
      const id = `qn-${n.key}`;
      grid.append(h('div', { class: 'field' },
        h('label', { for: id }, `${n.label} (${n.unit})`),
        h('input', { id, type: 'number', inputmode: 'decimal', min: 0, step: n.unit === 'g' ? 0.1 : 1, 'data-nutrient': n.key, placeholder: '0' })));
    }
    const flags = $('#quick-flags');
    for (const f of FLAGS) {
      if (KH.ui.GENERAL && KH.ui.KIDNEY_FLAGS.has(f.key)) continue;
      const id = `qf-${f.key}`;
      flags.append(h('label', { class: 'check', for: id },
        h('input', { type: 'checkbox', id, 'data-flag': f.key }),
        h('span', { class: 'check-text' }, f.label, f.hint ? h('span', { class: 'hint' }, f.hint) : null)));
    }
    quickForm.addEventListener('input', updateQuickPreview);
  })();
  function quickNutrients() {
    const out = {};
    for (const inp of $$('#quick-nutrients input')) { const v = numOrNull(inp.value); if (v != null) out[inp.dataset.nutrient] = v; }
    return out;
  }
  function quickFlags() { return $$('#quick-flags input:checked').map((i) => i.dataset.flag); }
  // What the server's additive scan will add on save (js/engine/additives.js, the browser twin).
  function quickScan() {
    if (!KH.additives) return { flags: [], notes: [], kidney_notes: null };
    return KH.additives.scan([], $('#q-ingredients').value, $('#q-name').value);
  }
  function updateQuickPreview() {
    const sv = Number($('#q-servings').value) || 1;
    const per = quickNutrients();
    const scan = quickScan();
    const flags = [...new Set([...quickFlags(), ...scan.flags])];
    if (flags.includes('counts_as_fluid') && per.fluid_ml == null && $('#q-serving-g').value) per.fluid_ml = Number($('#q-serving-g').value);
    const scaled = scaledNutrients(per, sv);
    const warnings = evaluateWarnings(scaled, flags, scan.kidney_notes || '', false);
    renderWarnings($('#quick-warnings'), warnings, { emptyText: 'Enter the label values to see per-serving warnings.' });
    const scanEl = $('#q-ingredients-scan');
    const marks = scan.flags.filter((fl) => !(KH.ui.GENERAL && KH.ui.KIDNEY_FLAGS.has(fl))).map((fl) => (FLAG[fl] ? FLAG[fl].label : fl));
    scanEl.textContent = marks.length ? `Saving marks this food: ${marks.join(', ')}. ${scan.notes.filter((n) => !/no warning/.test(n)).join(' ')}`.trim() : '';
  }
  // Quick add, fresh; from a barcode that was not found, prefilled with its name and number (note 03 R7).
  // `guide` turns it into the three steps for a food that is in no database (design note 45; js/scan.js). `onSaved` is the Pantry
  // asking for the food: it is saved without a log entry and handed back with the pack size.
  // Correct a food's numbers (owner, 2026-12-25: "we need a option to correct an item nutrients"). The same form, filled in. Your own
  // food is changed. Any other food becomes your own copy, with its barcode, so the next scan finds yours and nothing overwrites it.
  let fixing = null; // { food, onFixed } while Quick add is open for that
  const canFix = (f) => !!f && f.id != null && !(KH.off && !KH.off.weightKnown(f)); // "as prepared" values go with that product only
  function correctFood(food, { trigger = null, onFixed = null, code = null, saveText = null } = {}) {
    openQuick({ name: food.name, gtin: code || (food.gtin ? KH.gtin.offCode(food.gtin) : ''), trigger, saveText, fix: { food, onFixed, code } });
  }
  // A scanned barcode USDA does not have: the person finds the product in USDA by name, checks its numbers against the package, and
  // saves it as their own food with the scanned barcode. Nothing is matched without them. `onFood` takes the food (the Pantry).
  function findInUsda({ code, q = '', trigger = null, onFood = null, saveText = null }) {
    openUsda(trigger, { code, q, saveText, onFood: onFood || ((food) => openEntrySheet('add', { food, trigger: $('#food-search') })) });
  }
  function fillFrom(f) {
    $('#q-serving-desc').value = f.serving_desc || '1 serving';
    $('#q-serving-g').value = String(f.serving_g);
    $('#q-ingredients').value = f.ingredients_text || '';
    for (const inp of $$('#quick-nutrients input')) {
      const v = (f.nutrients || {})[inp.dataset.nutrient];
      inp.value = v == null ? '' : String(Math.round(v * 100) / 100);
    }
    for (const box of $$('#quick-flags input')) box.checked = (f.flags || []).includes(box.dataset.flag);
  }
  async function saveFix(food, body) {
    const shown = new Set($$('#quick-flags input').map((i) => i.dataset.flag));
    const whole = { ...body, brand: food.brand || null, category: food.category || null, kidney_notes: food.kidney_notes || null,
      ingredients_text: body.ingredients_text || null, gtin: body.gtin || null,
      flags: [...body.flags, ...(food.flags || []).filter((f) => !shown.has(f))] }; // a flag this form does not show is kept
    if (food.source === 'custom') return KH.request('PUT', `/api/foods/${food.id}`, whole);
    const copy = await KH.request('POST', `/api/foods/${food.id}/copy`);
    let mine;
    try { mine = await KH.request('PUT', `/api/foods/${copy.id}`, whole); } catch (e) {
      await api.deleteFood(copy.id).catch(() => {}); // refused: no unchanged copy is left behind
      throw e;
    }
    if (fixing && fixing.code) return mine; // another package of it: the one it came from stays where it is
    // Yours takes the place of the one it came from in the pantry. A slip here loses no correction.
    try {
      const { items } = await KH.request('GET', '/api/pantry');
      const FIELDS = ['name', 'place', 'unit', 'packs', 'pack_g', 'open_g', 'tare_g', 'best_before', 'barcode'];
      for (const it of items.filter((x) => x.food_id === food.id)) {
        await KH.request('PUT', `/api/pantry/${it.id}`, { ...Object.fromEntries(FIELDS.map((k) => [k, it[k]])), food_id: mine.id });
      }
    } catch (e) { /* the pantry keeps the food it had */ }
    return mine;
  }
  let quickSaved = null; // the Pantry's callback while Quick add is open for it
  let quickOnly = false; // "Save, do not log" was pressed
  function openQuick({ name = '', gtin = '', trigger = null, photoFirst = false, guide = false, onSaved = null, saveText = null, fix = null } = {}) {
    quickTurn++;
    fixing = fix;
    quickSaved = typeof onSaved === 'function' ? onSaved : null;
    quickOnly = false;
    quickDlg.classList.toggle('for-pantry', !!quickSaved || !!fix); // no meal and no servings to log
    $('#sheet-quick-title').textContent = fix && fix.code ? 'Check against your package' : fix ? 'Correct the numbers' : 'New food'; // was "Quick add" (owner, 2026-12-19: it is how you add a food the list lacks)
    const barcode = guide && !gtin && !onSaved; // New food from Add starts with the barcode
    $('#sheet-quick-sub').textContent = fix && fix.code ? 'These are USDA\'s numbers for a similar product. Change any that differ from your label. Your next scan of this barcode finds this food.'
      : fix ? `Copy them from the label. ${fix.food.source === 'custom' ? '' : 'It is saved as your own food, and a scan finds yours from then on. '}What you logged on other days keeps its numbers.`
      : barcode ? 'Add a food from its pack, one short step at a time.'
      : guide ? 'For a food that is in no database. Three short steps from its pack.'
      : 'Not in the list? Add it from its label. It is saved as your own food, so you can log it again.';
    $('#quick-save').textContent = fix && fix.code ? saveText || 'Save' : fix ? 'Save the correction' : quickSaved ? saveText || 'Save and add to the pantry' : 'Log it';
    $('#quick-save-only').hidden = !guide || !!quickSaved;
    quickForm.reset();
    KH.forms.clearFieldErrors(quickForm);
    $('#q-name').value = name;
    $('#q-gtin').value = gtin;
    $('#q-serving-desc').value = '1 serving';
    $('#q-serving-g').value = '100';
    $('#q-servings').value = '1';
    setMeal($('#quick-meal'), state.addMealHint || defaultMealForNow());
    setStatus($('#quick-status'), state.addStatusHint || defaultStatusFor(state.date));
    if (KH.scan) KH.scan.quickOpened({ photoFirst, guide, name, barcode });
    if (fix) fillFrom(fix.food);
    updateQuickPreview();
    $('#quick-save').disabled = quickBusy;
    sheets.open(quickDlg, trigger, barcode ? $('#q-guide-scan') : guide ? $('#q-front') : photoFirst ? $('#q-photo') : $('#q-name'));
    if (KH.scale && KH.scale.quickOpened) KH.scale.quickOpened(); // "Use the kitchen scale" under Servings when there is one
  }
  $('#quick-save-only').addEventListener('click', () => { quickOnly = true; quickForm.requestSubmit(); });
  quickDlg.addEventListener('close', () => { quickSaved = null; quickOnly = false; fixing = null; });
  $('#btn-quick').addEventListener('click', (e) => openQuick({ trigger: e.currentTarget, guide: true }));
  // The Plan a meal and Pantry cards (owner, 2026-12-20). Add to pantry opens the camera first when the AI can read the photo.
  $('#add-plan-open').addEventListener('click', () => router.show('plan'));
  $('#add-pantry-add').addEventListener('click', async (e) => {
    const P = KH.views.pantry;
    if (!P) return;
    const trigger = e.currentTarget;
    if (P.canScan() || await P.photoOffered()) P.scan(trigger); else P.add(trigger); // scan first (owner, 2026-12-21)
  });
  $('#add-pantry-find').addEventListener('submit', (e) => {
    e.preventDefault();
    const q = $('#add-pantry-q').value.trim();
    router.show('kitchen');
    if (KH.views.kitchen) KH.views.kitchen.go('pantry');
    const box = $('#kp-q');
    if (box) { box.value = q; box.dispatchEvent(new Event('input')); }
  });
  let quickBusy = false;
  sheets.onSubmit(quickForm, async (e) => {
    e.preventDefault();
    if (quickBusy || !quickDlg.open) return;
    KH.forms.clearFieldErrors(quickForm);
    const only = quickOnly || !!quickSaved; // save the food, write no log entry
    const hand = quickSaved;
    const fix = fixing;
    quickOnly = false;
    const name = $('#q-name').value.trim();
    if (!name) { KH.forms.fieldError($('#q-name'), 'Give the food a name.'); toast('Give the food a name', 'error'); $('#q-name').focus(); return; }
    const nutrients = quickNutrients();
    if (!Object.keys(nutrients).length) { toast('Enter at least one nutrient value', 'error'); $(`#qn-${LABEL_ORDER[0]}`).focus(); return; }
    // The barcode is checked here for instant feedback (the server checks it again).
    const gtinRaw = $('#q-gtin').value.trim();
    if (gtinRaw && KH.gtin) {
      try { KH.gtin.normalize(gtinRaw, 'unknown'); } catch (e) {
        if (!(e instanceof KH.gtin.GtinError)) throw e;
        KH.forms.fieldError($('#q-gtin'), e.message); $('#q-gtin').focus(); return;
      }
    }
    const flags = quickFlags();
    const servingG = numOrNull($('#q-serving-g').value) || 100;
    if (flags.includes('counts_as_fluid') && nutrients.fluid_ml == null) nutrients.fluid_ml = servingG;
    const body = { date: state.date, meal: selectedMeal($('#quick-meal')), name, serving_desc: $('#q-serving-desc').value.trim() || '1 serving',
      serving_g: servingG, nutrients, servings: Number($('#q-servings').value) || 1, flags, status: selectedStatus($('#quick-status')) };
    if (gtinRaw) body.gtin = gtinRaw;
    const ingredients = $('#q-ingredients').value.trim();
    if (ingredients) body.ingredients_text = ingredients;
    const turn = quickTurn;
    const current = () => quickDlg.open && quickTurn === turn;
    quickBusy = true; $('#quick-save').disabled = true; $('#quick-save-only').disabled = true;
    try {
      if (fix) {
        const mine = await saveFix(fix.food, { name, serving_desc: body.serving_desc, serving_g: body.serving_g, nutrients, flags,
          gtin: body.gtin, ingredients_text: body.ingredients_text });
        if (!current()) return;
        quickDlg.close();
        toast(fix.code ? `Saved ${mine.name}.` : `Corrected ${mine.name}.`, 'ok');
        if (fix.onFixed) await fix.onFixed(mine);
        return;
      }
      if (only) {
        // The food alone (POST /api/foods): for the Pantry, or to log another day.
        const food = { name, serving_desc: body.serving_desc, serving_g: body.serving_g, nutrients, flags };
        if (gtinRaw) food.gtin = gtinRaw;
        if (ingredients) food.ingredients_text = ingredients;
        const pack = KH.scan && KH.scan.guidePack ? KH.scan.guidePack() : null;
        const saved = await KH.request('POST', '/api/foods', food);
        if (!current()) return;
        quickDlg.close();
        toast(`Saved ${saved.name || name}. Find it by searching on Add.`, 'ok');
        if (hand) hand({ food: saved, pack });
        return;
      }
      const created = await api.quick(body);
      state.dayLoadedFor = null;
      if (!current()) return;
      quickDlg.close();
      const when = body.date !== todayStr() ? `, ${fmtDateLong(body.date)}` : '';
      const verb = created && created.pending ? 'Saved on this device:' : body.status === 'planned' ? 'Planned' : 'Logged';
      toast(`${verb} ${created.food_name || name} ${body.status === 'planned' ? 'for' : 'to'} ${MEAL_LABEL[body.meal].toLowerCase()}${when}`, 'ok');
      state.dayLoadedFor = null;
      router.show('today');
    } catch (err) {
      if (!current()) { lateFailed(err); return; }
      const parts = KH.forms.splitFieldErrors(err.detail);
      const fieldOf = { name: '#q-name', serving_desc: '#q-serving-desc', serving_g: '#q-serving-g', gtin: '#q-gtin', ingredients_text: '#q-ingredients' };
      let shown = false;
      for (const part of parts) {
        const el = part.field && fieldOf[part.field] ? $(fieldOf[part.field]) : null;
        if (el) { KH.forms.fieldError(el, part.message); if (!shown) el.focus(); shown = true; }
      }
      if (!shown || err.status !== 400) toastError(err);
    }
    finally { quickBusy = false; $('#quick-save').disabled = false; $('#quick-save-only').disabled = false; }
  });

  // ---------------------------------------------------------------------------
  // USDA sheet
  // ---------------------------------------------------------------------------
  const usdaDlg = $('#sheet-usda');
  const usdaForm = $('#usda-form');
  const usdaStatus = $('#usda-status');
  const usdaResults = $('#usda-results');
  sheets.setup(usdaDlg);
  const DEVICE = !!KH.flags.DEVICE;
  const USDA_DISABLED_MSG = DEVICE ? null : MOCK
    ? 'USDA search needs the installed app with a USDA API key (free at api.data.gov); the server looks foods up for you. This preview has no server, so use the built-in list or New food.'
    : 'USDA search is not set up on this server. Add your own key in Settings → Food data (free at api.data.gov), or ask your admin to share one.';
  // The iPhone app (owner, 2026-12-14: "usda fooddata dosnt seems to be using the admin's api"): USDA goes through the paired server,
  // with the key its admin shares, when the token works both ways (js/mock/foods.js viaServer); else the phone's own key. When neither
  // works, say which step is missing, from what the app knows about the pairing (js/mock/server_api.js check()).
  async function usdaDeviceHelp() {
    const S = KH.mock && KH.mock.serverApi;
    let k = null;
    try { k = S ? await S.check({ force: true }) : null; } catch (e) { k = null; }
    const state = k ? k.state : 'not_paired';
    if (state === 'both' && k.about && k.about.usda === false) {
      return 'Your server has no USDA key to share yet. Ask your admin to add one (USDA_API_KEY), or add your own key in the app\'s settings → Keys and services (free at api.data.gov).';
    }
    if (state === 'both') return 'USDA did not answer through your server. Try again in a minute.';
    if (state === 'add_only') {
      return 'This iPhone\'s token can only send what you log, so it cannot use your server\'s USDA key. In your server\'s web app, open Settings → Phone shortcuts, make a token "For the iPhone app, both ways" and pair again. If that choice is missing, ask your admin to turn on PUSH_APP_SYNC.';
    }
    if (state === 'offline') return 'Your server could not be reached. Try again when you are on your home network, or add your own USDA key in the app\'s settings → Keys and services.';
    if (state === 'old_server') return 'Your server is too old to look up USDA foods for the app. Ask your admin to update it.';
    return 'To use your server\'s USDA key, pair this iPhone with your server in the app\'s settings (Your server). Or add your own USDA key there under Keys and services (free at api.data.gov).';
  }
  async function usdaUnavailable(err) {
    if (err && err.data && err.data.reason && err.detail) return err.detail;
    return DEVICE ? usdaDeviceHelp() : USDA_DISABLED_MSG;
  }
  // USDA answers can take seconds. Each search, and each opening or closing of the sheet, takes a new turn: an answer for an
  // older turn is dropped, so two searches never mix their lists and a sheet opened again starts empty.
  let usdaSheetTurn = 0;
  let usdaSearchTurn = 0;
  usdaDlg.addEventListener('close', () => { usdaSheetTurn += 1; });
  // The USDA sheet: "More from USDA" under the search results (the Search USDA button is gone, owner 2026-12-20).
  const usdaOpener = $('#btn-usda');
  if (usdaOpener) usdaOpener.addEventListener('click', (e) => openUsda(e.currentTarget));
  let usdaFor = null; // { code, onFood }: the scanned barcode this search is for (findInUsda)
  function openUsda(trigger, find = null) {
    const e = { currentTarget: trigger };
    usdaFor = find;
    $('#usda-sub').textContent = find ? 'Pick the one closest to your package. You check its numbers next.' : 'Import a food into your database, then log it.';
    usdaSheetTurn += 1;
    clear(usdaResults);
    usdaStatus.textContent = MOCK && !DEVICE ? USDA_DISABLED_MSG : '';
    const typed = find ? find.q : $('#food-search') ? $('#food-search').value.trim() : '';
    if (find || (typed && !$('#usda-q').value.trim())) $('#usda-q').value = typed; // carry on from the food search
    sheets.open(usdaDlg, e.currentTarget, $('#usda-q'));
    if (typed && !(MOCK && !DEVICE)) usdaSearch();
  }
  async function usdaSearch() {
    const q = $('#usda-q').value.trim();
    if (!q) { $('#usda-q').focus(); return; }
    usdaStatus.textContent = 'Searching USDA FoodData Central…';
    clear(usdaResults);
    const turn = ++usdaSearchTurn;
    const sheetTurn = usdaSheetTurn;
    const current = () => turn === usdaSearchTurn && sheetTurn === usdaSheetTurn;
    try {
      const res = await api.usdaSearch(q);
      if (!current()) return;
      const foods = res.foods || [];
      usdaStatus.textContent = foods.length ? `${foods.length} ${foods.length === 1 ? 'result' : 'results'}. ${usdaFor ? 'Tap the closest one.' : 'Tap one to import it.'}` : 'No results from USDA.';
      for (const f of foods) {
        const btn = h('button', { class: 'row-btn', type: 'button' },
          s('svg', { class: 'rating', viewBox: '0 0 24 24', 'aria-hidden': 'true' }, s('path', { d: 'M12 4v16M4 12h16', stroke: 'currentColor', 'stroke-width': 2, 'stroke-linecap': 'round', opacity: 0.6 })),
          h('div', { class: 'row-main' },
            h('div', { class: 'row-title' }, f.description),
            h('div', { class: 'row-sub' }, [f.brand, f.category, f.data_type].filter(Boolean).join(' · '))),
          h('span', { class: 'row-nums' }, usdaFor ? 'Check' : 'Import'));
        btn.addEventListener('click', () => usdaImport(f, btn));
        usdaResults.append(h('li', {}, btn));
      }
    } catch (err) {
      if (!current()) return;
      // v0.3: a 503 with a reason ("not_configured", "quota_exhausted", ...) says what to do,
      // e.g. "Add your own key in Settings → Food data"; an older 503 gets the general text.
      usdaStatus.textContent = err.status === 503 ? await usdaUnavailable(err) : `USDA search failed: ${err.detail || err.message}`;
    }
  }
  async function usdaImport(f, btn) {
    btn.disabled = true;
    usdaStatus.textContent = `Importing “${f.description}”…`;
    const sheetTurn = usdaSheetTurn;
    const find = usdaFor;
    try {
      const food = await api.usdaImport(f.fdc_id);
      if (sheetTurn !== usdaSheetTurn) { toast(`Imported ${food.name}`, 'ok'); return; } // the sheet was closed meanwhile: open nothing
      usdaDlg.close();
      if (find) { correctFood(food, { code: find.code, saveText: find.saveText, trigger: $('#food-search'), onFixed: find.onFood }); return; }
      toast(`Imported ${food.name}`, 'ok');
      openEntrySheet('add', { food, trigger: $('#food-search') });
    } catch (err) {
      if (sheetTurn !== usdaSheetTurn) { if (!err.handled) toastError(err); return; } // closed meanwhile: still say it failed
      usdaStatus.textContent = err.status === 503 ? await usdaUnavailable(err) : `Import failed: ${err.detail || err.message}`;
      btn.disabled = false;
    }
  }
  $('#usda-go').addEventListener('click', usdaSearch);
  usdaForm.addEventListener('submit', (e) => { e.preventDefault(); usdaSearch(); });
  $('#usda-q').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); usdaSearch(); } });

  // Set the entry sheet's servings (a swap idea's "Use this amount").
  function setServings(n) {
    entryServings.value = String(Math.round(n * 1000) / 1000);
    sheet.lastEdited = 'servings'; sheet.amountTouched = true;
    syncGramsFromServings(); updatePreview();
    entryServings.focus();
  }

  router.register('add', () => initAdd());
  KH.views.add = { initAdd, runSearch, renderSavedShortcuts, openEntrySheet, setServings, openQuick, openUsda, findInUsda, correctFood, canFix };
})();
