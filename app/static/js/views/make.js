/* Kidney Diet Log — Make it (design note 40): saved meals as a menu with pictures, then one ingredient at a time.

   The Add tab's "Make it" button opens one sheet with four screens:
   1. The menu: every saved meal as a card with the person's photo or a drawing (img/make/), and its calories and protein.
      With a pantry (GET /api/pantry) it is split: "Ready to make", "Missing a few" and "Need to shop", closest first, each
      card saying what it needs (KH.make.stock, KH.make.stockGroup). "AI ideas" opens AI recipes grouped the same way.
   2. A meal: its picture, what the whole meal holds, and the ingredients in the order to add them (KH.make.steps). ↑ and ↓
      change the order, which is kept (PUT /api/meals/{id}/make-order). The person can add, change or remove a photo
      (PUT and DELETE /api/meals/{id}/photo): it is redrawn here as a JPEG of at most 1024 px, so no location or camera data
      leaves the device, and the server checks it again.
   3. One step per ingredient: its picture and the saved amount. With a kitchen scale (GET /api/scale) the live weight fills the
      amount when it holds still, and the scale is set to zero when the person moves on, so each ingredient is weighed alone in
      the same bowl. Without one the person types the amount or keeps the saved one. Skip leaves an ingredient out.
   4. Done: what went in, for today or tomorrow and which meal. "Log it" sends POST /api/meals/{id}/apply with `amounts`, the
      servings actually used. Tomorrow is planned, today is eaten.

   Nothing is logged before "Log it". The scale is let go when the sheet closes.

   Cook a batch (design note 43): for a pot that many bowls come from, the done screen has "Save it as a batch" instead of
   logging it all to one meal. The batch keeps what went in and what the pot weighs (POST /api/batches). The menu then lists
   "Your batches"; one opens a screen to weigh or type a bowl, see what it holds, and log it (POST /api/batches/{id}/serve).

   Below the menu, "Bring in a recipe from <app>" for each recipe app the person has linked (design note 42; GET /api/recipe-apps):
   their recipes with a search box, then the chosen one opens on recipe import's "check each ingredient" screen
   (KH.recipeImportView.openDraft). Saving makes an ordinary saved meal, and the menu opens again with it. */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, h, clear, request, toast, toastError, state, util, sheets } = KH;
  const { MEAL_LABEL, fmtNum, fmtServings } = KH.rules;

  const dlg = $('#sheet-make');
  const openBtn = $('#btn-make');
  if (!dlg || !openBtn || !KH.make) return;
  sheets.setup(dlg);

  const PICS = 'img/make/';
  const PHOTO_EDGE = 1024;
  const PHOTO_QUALITY = 0.85;
  const POLL_MS = 250;
  const MEALS = ['breakfast', 'lunch', 'dinner', 'snack'];

  const st = {
    meals: [],
    meal: null, // the saved meal being looked at or made
    steps: [], // [{ item, index }]
    at: 0, // the step shown
    amounts: [], // by index in meal.items: servings, or null when skipped
    turn: 0,
  };
  const photos = new Map(); // meal id → { sha, url }

  // ---------------------------------------------------------------- helpers
  function fillSheet(title, sub) {
    $('.sheet-title', dlg).textContent = title;
    const subEl = $('.sheet-sub', dlg);
    subEl.textContent = sub || '';
    subEl.hidden = !sub;
    const body = clear($('.sheet-body', dlg));
    body.scrollTop = 0;
    return { body, foot: clear($('.sheet-foot', dlg)) };
  }
  const btn = (text, cls, onclick, extra = {}) => h('button', { type: 'button', class: `btn ${cls}`, onclick, ...extra }, text);
  const kcal = (n) => (n == null ? null : `${fmtNum(n, 'calories_kcal')} kcal`);
  const grams = (n) => `${Math.round(n * 10) / 10} g`;

  function nutrientLine(n) {
    if (!n) return '';
    const parts = [kcal(n.calories_kcal), n.protein_g == null ? null : `${fmtNum(n.protein_g, 'protein_g')} g protein`];
    return parts.filter(Boolean).join(' · ');
  }

  // A drawing that cannot load (the one-file preview has none) leaves an empty tile, not a broken image.
  function picture(src, alt, cls) {
    const img = h('img', { class: cls, src, alt, loading: 'lazy', decoding: 'async' });
    img.addEventListener('error', () => { if (img.src.endsWith('.svg')) img.style.visibility = 'hidden'; });
    return img;
  }

  async function photoUrl(meal) {
    if (!meal.photo) return null;
    const known = photos.get(meal.id);
    if (known && known.sha === meal.photo) return known.url;
    try {
      const got = await request('GET', `/api/meals/${meal.id}/photo`);
      const bytes = Uint8Array.from(atob(got.jpeg), (c) => c.charCodeAt(0));
      const url = URL.createObjectURL(new Blob([bytes], { type: 'image/jpeg' }));
      if (known) URL.revokeObjectURL(known.url);
      photos.set(meal.id, { sha: meal.photo, url });
      return url;
    } catch (e) { return null; }
  }

  function mealImage(meal, cls) {
    const img = picture(`${PICS}${KH.make.mealPicture(meal)}.svg`, '', `${cls} is-drawing`);
    if (meal.photo) photoUrl(meal).then((url) => { if (url) { img.src = url; img.alt = `Your photo of ${meal.name}`; img.classList.remove('is-drawing'); } });
    return img;
  }

  // ---------------------------------------------------------------- the scale
  const scale = { available: false, mine: false, open: false, timer: null, inFlight: false, onReading: null, view: null };
  const scaleReq = (method, path, body) => request(method, path, body, { noQueue: true, quiet401: false });

  async function scaleCheck() {
    try { const v = await scaleReq('GET', KH.scaleEngine.at('/api/scale')); scale.available = !!(v && v.available); } catch (e) { scale.available = false; }
    return scale.available;
  }
  async function scaleClaim(takeOver = false) {
    try { await scaleReq('POST', KH.scaleEngine.at('/api/scale/claim'), { take_over: !!takeOver }); scale.mine = true; } catch (e) { scale.mine = false; }
  }
  async function scaleTare() {
    if (!scale.mine) return;
    try { await scaleReq('POST', KH.scaleEngine.at('/api/scale/tare')); } catch (e) { /* the next reading says what is wrong */ }
  }
  async function scalePoll() {
    scale.timer = null;
    if (!scale.open || scale.inFlight) return;
    scale.inFlight = true;
    let view = null;
    try { view = await scaleReq('GET', KH.scaleEngine.at('/api/scale?live=true')); } catch (e) { view = null; }
    scale.inFlight = false;
    if (!scale.open) return;
    scale.view = view;
    if (view && view.state === 'ready' && !view.mine && !view.holder) scaleClaim(false);
    if (scale.onReading) scale.onReading(view);
    if (scale.open && document.visibilityState !== 'hidden') scale.timer = setTimeout(scalePoll, POLL_MS);
  }
  async function scaleStart() {
    if (scale.open || !scale.available) return;
    scale.open = true;
    await scaleClaim(false);
    scalePoll();
  }
  function scaleStop() {
    scale.open = false; scale.onReading = null;
    if (scale.timer) { clearTimeout(scale.timer); scale.timer = null; }
    if (scale.mine) scaleReq('POST', KH.scaleEngine.at('/api/scale/release')).catch(() => {});
    scale.mine = false;
  }
  document.addEventListener('visibilitychange', () => {
    if (scale.open && document.visibilityState !== 'hidden' && !scale.timer && !scale.inFlight) scalePoll();
  });

  // ---------------------------------------------------------------- 1. the menu
  // "AI ideas" (owner, 2026-12-20): new recipes made from your likes, in the same three groups by what the pantry has. It opens
  // AI recipes (js/views/ai.js) when the server's AI may make recipes for this person.
  function aiTab() {
    const box = h('div', { class: 'segmented make-tabs', role: 'group', 'aria-label': 'Make it' });
    const saved = h('button', { type: 'button', class: 'seg', 'aria-pressed': 'true' }, 'Saved');
    const ideas = h('button', { type: 'button', class: 'seg', 'aria-pressed': 'false', id: 'make-ai-ideas' }, 'AI ideas');
    ideas.addEventListener('click', () => {
      const pantry = st.pantry || [];
      dlg.close();
      KH.ai.openRecipes({ trigger: openBtn, pantry, onSaved: () => KH.loadMeals(true).catch(() => {}) });
    });
    // "Find on the web" (owner, 2026-12-24): the recipe search of Kitchen, Recipes, when the server has one.
    const web = h('button', { type: 'button', class: 'seg', 'aria-pressed': 'false', id: 'make-web' }, 'Find on the web');
    web.addEventListener('click', () => {
      dlg.close();
      KH.recipeImportView.open({ trigger: openBtn, onSaved: () => KH.views.make.open(openBtn) });
    });
    ideas.hidden = true;
    web.hidden = true;
    box.append(saved, ideas, web);
    box.hidden = true;
    const show = (tab) => { tab.hidden = false; box.hidden = false; };
    if (KH.ai && KH.ai.status) KH.ai.status().then((s) => { if (s && s.enabled && s.available && s.features && s.features.recipes) show(ideas); }).catch(() => {});
    KH.request('GET', '/api/recipe-import', undefined, { noQueue: true }).then((i) => { if (i && i.search) show(web); }).catch(() => {});
    return box;
  }

  async function showMenu() {
    const turn = ++st.turn;
    scaleStop();
    const { body, foot } = fillSheet('Make it', 'Pick a saved meal. The app takes you through it one ingredient at a time.');
    body.append(h('p', { class: 'muted', role: 'status' }, 'Loading your saved meals…'));
    foot.append(btn('Close', 'secondary', () => dlg.close()));
    let meals;
    try { meals = await KH.loadMeals(true); } catch (e) { if (turn === st.turn) { clear(body); body.append(h('p', { class: 'form-error', role: 'alert' }, 'Your saved meals could not be loaded. Try again.')); } return; }
    if (turn !== st.turn) return;
    st.meals = meals.filter((m) => (m.items || []).some((it) => !it.hidden));
    clear(body);
    const fromApps = h('div', { class: 'make-apps' });
    recipeApps(turn, fromApps);
    body.append(aiTab());
    const batchBox = h('div', { class: 'make-batches' });
    body.append(batchBox);
    batchList(turn, batchBox);
    if (!st.meals.length) {
      body.append(h('p', { class: 'empty-state' }, 'You have no saved meals yet. Save one in Plan, under Meals & combos, or from a meal on the Today screen. It then shows here.'), fromApps);
      return;
    }
    const card = (m, missing) => {
      const per = m.servings_made ? m.per_serving : m.totals;
      return h('li', {}, h('button', { type: 'button', class: 'make-card', onclick: () => showMeal(m) },
        mealImage(m, 'make-card-img'),
        h('span', { class: 'make-card-name' }, m.name),
        h('span', { class: 'make-card-sub' }, nutrientLine(per) || `${m.items.length} ${m.items.length === 1 ? 'ingredient' : 'ingredients'}`),
        missing && missing.length ? h('span', { class: 'make-card-need' }, `Need ${missing.map((x) => x.name).slice(0, 3).join(', ')}${missing.length > 3 ? ` and ${missing.length - 3} more` : ''}`) : null));
    };
    const grid = h('ul', { class: 'make-grid', role: 'list' });
    for (const m of st.meals) grid.append(card(m, null));
    body.append(grid, fromApps);
    // With a pantry, split the menu: what can be made now first, then what needs shopping, each meal saying what it needs.
    // The pantry of the home the household is at today (design note 47), else every item.
    let pantry = null;
    let home = null;
    const day = util.todayStr();
    try {
      // Only a household has homes, and so a home for the day.
      const first = await request('GET', '/api/pantry', undefined, { noQueue: true });
      const days = first.household && await request('GET', `/api/household/days?start=${day}&end=${day}`, undefined, { noQueue: true });
      home = days && days.days && days.days[0] ? days.days[0].home_id : null;
    } catch (e) { home = null; }
    if (turn !== st.turn) return;
    try {
      pantry = (await request('GET', home != null ? `/api/pantry?home_id=${encodeURIComponent(home)}` : '/api/pantry', undefined, { noQueue: true })).items;
    } catch (e) { pantry = null; }
    if (turn !== st.turn || !pantry || !pantry.length) return;
    st.pantry = pantry;
    // Three groups (owner, 2026-12-20: "in stock, partially stocked and need full restock"), closest to ready first.
    const groups = { ready: [], few: [], shop: [] };
    for (const m of st.meals) { const s = KH.make.stock(m, pantry); groups[KH.make.stockGroup(m, s)].push([m, s.missing]); }
    for (const rows of Object.values(groups)) rows.sort((a, b) => a[1].length - b[1].length);
    const section = (title, rows) => (rows.length ? [h('h3', { class: 'make-h' }, title),
      h('ul', { class: 'make-grid', role: 'list' }, rows.map(([m, missing]) => card(m, missing)))] : []);
    grid.remove(); fromApps.remove();
    body.append(...section('Ready to make', groups.ready), ...section('Missing a few', groups.few), ...section('Need to shop', groups.shop), fromApps);
  }

  // ---------------------------------------------------------------- 1b. recipes from the person's recipe app (design note 42)
  // GET /api/recipe-apps says which apps the person has linked. Nothing shows while the server's switch is off (the demo too).
  async function recipeApps(turn, box) {
    let info;
    try { info = await request('GET', '/api/recipe-apps', undefined, { noQueue: true }); } catch (e) { return; }
    if (turn !== st.turn || !info || !info.enabled) return;
    if (!info.apps.length) { if (info.help) box.append(h('p', { class: 'muted make-hint' }, info.help)); return; }
    for (const app of info.apps) box.append(btn(`Bring in a recipe from ${app.name}`, 'secondary', () => showRecipes(app)));
  }

  function showRecipes(app) {
    const turn = ++st.turn;
    const { body, foot } = fillSheet(`Recipes in ${app.name}`, 'Pick one. You then check each ingredient before it is saved.');
    const input = h('input', { id: 'make-recipe-q', type: 'search', maxlength: 100, autocomplete: 'off', placeholder: 'Search your recipes' });
    const find = btn('Search', 'secondary', () => load());
    const list = h('ul', { class: 'list compact-list', 'aria-label': `Recipes in ${app.name}` });
    const status = h('p', { class: 'muted', role: 'status' }, 'Loading your recipes…');
    input.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); load(); } });
    body.append(h('div', { class: 'field' }, h('label', { for: 'make-recipe-q' }, 'Search'), h('div', { class: 'search-row' }, input, find)), status, list);
    foot.append(btn('Back', 'secondary', showMenu));
    let req = 0;
    async function load() {
      const mine = ++req;
      status.textContent = 'Loading your recipes…';
      clear(list);
      let res;
      try {
        res = await request('GET', `/api/recipe-apps/${encodeURIComponent(app.id)}/recipes?q=${encodeURIComponent(input.value.trim())}`, undefined, { noQueue: true });
      } catch (err) { if (mine === req && turn === st.turn) { status.textContent = ''; toastError(err); } return; }
      if (mine !== req || turn !== st.turn) return;
      if (res.error) { status.textContent = res.message || 'Your recipe app could not be read.'; return; }
      status.textContent = !res.recipes.length ? 'No recipes found.' : res.more ? `The first ${res.recipes.length} recipes. Search to find others.` : '';
      for (const r of res.recipes) {
        list.append(h('li', {}, h('button', { type: 'button', class: 'row-btn compact', onclick: (e) => pick(app, r, e.currentTarget, turn) },
          h('div', { class: 'row-main' }, h('div', { class: 'row-title' }, r.name),
            r.servings ? h('div', { class: 'row-sub' }, `Makes ${Math.round(r.servings * 100) / 100} ${r.servings === 1 ? 'serving' : 'servings'}`) : null))));
      }
    }
    load();
    setTimeout(() => { if (turn === st.turn) input.focus(); }, 0);
  }

  async function pick(app, recipe, button, turn) {
    if (button.disabled) return;
    button.disabled = true;
    let draft;
    try {
      draft = await request('GET', `/api/recipe-apps/${encodeURIComponent(app.id)}/recipes/${encodeURIComponent(recipe.id)}`, undefined, { noQueue: true });
    } catch (err) { button.disabled = false; if (!err.handled) toastError(err); return; }
    if (turn !== st.turn || !dlg.open) return;
    dlg.close();
    KH.recipeImportView.openDraft({ trigger: openBtn, draft, onSaved: () => KH.views.make.open(openBtn) });
  }

  // ---------------------------------------------------------------- 2. a meal
  function showMeal(meal) {
    ++st.turn;
    st.meal = meal;
    st.steps = KH.make.steps(meal);
    const { body, foot } = fillSheet(meal.name, nutrientLine(meal.totals) ? `The whole meal: ${nutrientLine(meal.totals)}` : '');
    const hero = h('div', { class: 'make-hero' }, mealImage(meal, 'make-hero-img'));
    const fileId = `make-photo-${meal.id}`;
    const file = h('input', { id: fileId, type: 'file', accept: 'image/*', class: 'sr-only' });
    file.addEventListener('change', () => { const f = file.files && file.files[0]; if (f) savePhoto(meal, f); });
    const photoRow = h('div', { class: 'make-photo-row' },
      h('label', { for: fileId, class: 'btn secondary' }, meal.photo ? 'Change photo' : 'Add a photo'), file,
      meal.photo ? btn('Remove photo', 'link-btn', (e) => askFirst(e.currentTarget, `Remove the photo of ${meal.name}?`, 'Remove photo', () => removePhoto(meal))) : null);
    const list = h('ol', { class: 'make-list' });
    st.steps.forEach((s, i) => {
      const up = h('button', { type: 'button', class: 'icon-btn', 'aria-label': `Move ${s.item.food_name} earlier`, disabled: i === 0, onclick: () => move(i, -1) }, '↑');
      const down = h('button', { type: 'button', class: 'icon-btn', 'aria-label': `Move ${s.item.food_name} later`, disabled: i === st.steps.length - 1, onclick: () => move(i, 1) }, '↓');
      list.append(h('li', { class: 'make-row' },
        picture(`${PICS}${KH.make.picture(s.item.food_name)}.svg`, '', 'make-row-img'),
        h('span', { class: 'make-row-main' }, h('span', { class: 'make-row-name' }, s.item.food_name), h('span', { class: 'make-row-sub' }, amountText(s.item))),
        h('span', { class: 'make-row-move' }, up, down)));
    });
    body.append(hero, photoRow, h('h3', { class: 'make-h' }, 'In this order'), list,
      h('p', { class: 'muted make-hint' }, 'Use ↑ and ↓ to change the order. The app keeps your order for next time.'));
    foot.append(btn('Back', 'secondary', showMenu), btn('Start making', 'primary', startMaking));
  }

  function amountText(item) {
    const g = KH.make.targetGrams(item);
    const servings = Number(item.servings);
    const count = Math.round(servings * 100) / 100;
    // "1 tbsp (12 g)" next to "12 g" says the grams twice: the grams in brackets go when the grams are shown.
    const serving = g != null && item.serving_desc ? item.serving_desc.replace(/\s*\([\d.,]+\s*g\)\s*$/, '') : item.serving_desc;
    const desc = serving ? (count === 1 ? serving : `${count} × ${serving}`) : fmtServings(servings);
    return g != null ? `${grams(g)} · ${desc}` : desc;
  }

  async function move(i, by) {
    const j = i + by;
    if (j < 0 || j >= st.steps.length) return;
    const order = st.steps.map((s) => s.item.food_id);
    [order[i], order[j]] = [order[j], order[i]];
    try {
      const meal = await request('PUT', `/api/meals/${st.meal.id}/make-order`, { food_ids: order });
      KH.invalidateMeals();
      showMeal(meal);
      const moved = dlg.querySelector(`.make-row:nth-child(${j + 1}) .icon-btn:not([disabled])`);
      if (moved) moved.focus();
    } catch (e) { toastError(e); }
  }

  async function prepareJpeg(fileObj) {
    let source;
    try { source = await createImageBitmap(fileObj, { imageOrientation: 'from-image' }); } catch (e) {
      source = await new Promise((resolve, reject) => {
        const img = new Image();
        const url = URL.createObjectURL(fileObj);
        img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
        img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('This photo could not be opened. Try a JPEG or PNG.')); };
        img.src = url;
      });
    }
    const w0 = source.width || source.naturalWidth;
    const h0 = source.height || source.naturalHeight;
    if (!w0 || !h0) throw new Error('This photo could not be opened.');
    const k = Math.min(1, PHOTO_EDGE / Math.max(w0, h0));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(16, Math.round(w0 * k));
    canvas.height = Math.max(16, Math.round(h0 * k));
    canvas.getContext('2d').drawImage(source, 0, 0, canvas.width, canvas.height);
    if (source.close) source.close();
    const blob = await new Promise((resolve, reject) => canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('The photo could not be prepared.'))), 'image/jpeg', PHOTO_QUALITY));
    const buf = new Uint8Array(await blob.arrayBuffer());
    let text = '';
    for (let i = 0; i < buf.length; i += 0x8000) text += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
    return btoa(text);
  }

  KH.mealPhoto = { prepare: prepareJpeg }; // the recipe editor (js/views/recipe_edit.js) uses the same rules

  async function savePhoto(meal, fileObj) {
    try {
      const jpeg = await prepareJpeg(fileObj);
      const saved = await request('PUT', `/api/meals/${meal.id}/photo`, { jpeg });
      KH.invalidateMeals();
      toast('Photo saved.', 'ok');
      showMeal(saved);
    } catch (e) { toastError(e); }
  }

  // Every remove asks first (owner, 2026-12-19): the question takes the place of the button's row until it is answered.
  function askFirst(trigger, message, confirmText, run) {
    KH.confirm.inline(trigger.parentElement, trigger, { message, confirmText, onConfirm: async () => { await run(); return true; } });
  }

  async function removePhoto(meal) {
    try {
      await request('DELETE', `/api/meals/${meal.id}/photo`);
      const known = photos.get(meal.id);
      if (known) { URL.revokeObjectURL(known.url); photos.delete(meal.id); }
      KH.invalidateMeals();
      showMeal({ ...meal, photo: null });
    } catch (e) { toastError(e); }
  }

  // ---------------------------------------------------------------- 3. one step per ingredient
  async function startMaking() {
    st.amounts = st.meal.items.map(() => null);
    st.at = 0;
    await scaleCheck();
    if (scale.available) { await scaleStart(); await scaleTare(); }
    showStep();
  }

  function showStep() {
    const turn = ++st.turn;
    const step = st.steps[st.at];
    const item = step.item;
    const n = st.steps.length;
    const target = KH.make.targetGrams(item);
    const byWeight = target != null;
    const { body, foot } = fillSheet(item.food_name, `Step ${st.at + 1} of ${n}${st.at === 0 && scale.available ? '. Put your bowl, jar or blender cup on the scale first.' : ''}`);
    const progress = h('div', { class: 'make-progress', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': String(n), 'aria-valuenow': String(st.at + 1), 'aria-label': 'Steps done' },
      h('span', { class: 'make-progress-bar', style: `width: ${Math.round(((st.at + 1) / n) * 100)}%` }));
    const pic = picture(`${PICS}${KH.make.picture(item.food_name)}.svg`, '', 'make-step-img');
    const plan = h('p', { class: 'make-plan' }, 'Add ', h('strong', {}, amountText(item)));
    const id = `make-amount-${st.at}`;
    const saved = st.amounts[step.index];
    const startValue = saved != null ? (byWeight ? saved * Number(item.serving_g) : saved) : (byWeight ? target : Number(item.servings));
    const input = h('input', { id, type: 'number', inputmode: 'decimal', min: '0', step: byWeight ? '0.1' : '0.25', value: String(Math.round(startValue * 10) / 10) });
    const field = h('div', { class: 'field make-amount' }, h('label', { for: id }, byWeight ? 'Grams put in' : 'Servings put in'), input);
    body.append(progress, pic, plan);
    let weightEl = null;
    let statusEl = null;
    if (scale.available && byWeight) {
      weightEl = h('div', { class: 'scale-weight', 'aria-hidden': 'true' }, '– g');
      statusEl = h('p', { class: 'scale-status', role: 'status', 'aria-live': 'polite' }, 'Connecting to the scale…');
      const zero = btn('Zero', 'secondary', async () => { await scaleTare(); statusEl.textContent = 'Set to zero.'; });
      body.append(h('div', { class: 'scale-panel make-scale' }, weightEl, statusEl, h('div', { class: 'scale-actions' }, zero)));
      let last = null;
      scale.onReading = (view) => {
        if (turn !== st.turn) return;
        if (!view || !view.available) { statusEl.textContent = 'The scale could not be reached. Type the amount instead.'; return; }
        if (view.state !== 'ready') { weightEl.textContent = '– g'; statusEl.textContent = 'Connecting to the scale…'; return; }
        if (!view.mine && view.holder) { statusEl.textContent = `${view.holder.name} is using the scale.`; return; }
        const r = KH.scaleEngine.steady(view.recent);
        weightEl.textContent = r.grams == null ? '– g' : `${r.grams.toFixed(1)} g`;
        if (r.grams == null) { statusEl.textContent = 'Waiting for a reading…'; return; }
        if (!r.steady) { statusEl.textContent = 'Hold still…'; return; }
        if (!KH.scaleEngine.fillable(r.grams)) { statusEl.textContent = `Add the ${item.food_name.toLowerCase()}.`; return; }
        if (last == null || Math.abs(last - r.grams) >= 0.05) { last = r.grams; input.value = String(r.grams); }
        statusEl.textContent = `${r.grams.toFixed(1)} g. Tap Next when it is all in.`;
      };
    } else {
      scale.onReading = null;
    }
    body.append(field);
    const read = () => {
      const v = Number(input.value);
      if (!Number.isFinite(v) || v < 0) return undefined;
      return byWeight ? KH.make.servingsFor(v, item) : Math.round(v * 1000) / 1000;
    };
    const back = btn('Back', 'secondary', () => { if (st.at === 0) { scaleStop(); showMeal(st.meal); } else { st.at -= 1; showStep(); } });
    const skip = btn('Skip', 'secondary', () => { st.amounts[step.index] = null; next(); });
    const go = btn(st.at === n - 1 ? 'Finish' : 'Next', 'primary', () => {
      const servings = read();
      if (servings === undefined) { input.focus(); toast('Enter the amount you put in.', 'error'); return; }
      st.amounts[step.index] = servings > 0 ? servings : null;
      next();
    });
    foot.append(back, skip, go);
  }

  async function next() {
    if (st.at < st.steps.length - 1) {
      st.at += 1;
      showStep();
      await scaleTare(); // the next ingredient is weighed alone, in the same bowl
    } else {
      showDone();
    }
  }

  // ---------------------------------------------------------------- 4. done
  function showDone() {
    ++st.turn;
    scaleStop();
    const meal = st.meal;
    const { body, foot } = fillSheet(`${meal.name} is ready`, 'Check what went in, then log it.');
    const list = h('ul', { class: 'make-list make-done' });
    let total = 0;
    let anyKcal = false;
    for (const s of st.steps) {
      const servings = st.amounts[s.index];
      const per = s.item.servings ? (s.item.nutrients || {}).calories_kcal / Number(s.item.servings) : null;
      const k = servings && per != null && Number.isFinite(per) ? per * servings : null;
      if (k != null) { total += k; anyKcal = true; }
      const g = servings && s.item.serving_g ? servings * Number(s.item.serving_g) : null;
      list.append(h('li', { class: 'make-row' },
        picture(`${PICS}${KH.make.picture(s.item.food_name)}.svg`, '', 'make-row-img'),
        h('span', { class: 'make-row-main' }, h('span', { class: 'make-row-name' }, s.item.food_name),
          h('span', { class: 'make-row-sub' }, !servings ? 'Left out' : [g != null ? grams(g) : fmtServings(servings), k != null ? ` · ${kcal(k)}` : '']))));
    }
    const today = util.todayStr();
    const tomorrow = util.addDays(today, 1);
    const dayId = 'make-day';
    const mealId = 'make-meal';
    const daySeg = h('div', { class: 'segmented meal-seg', id: dayId },
      h('input', { type: 'radio', name: 'make-day', id: 'make-day-today', value: today, checked: true }), h('label', { for: 'make-day-today' }, 'Today'),
      h('input', { type: 'radio', name: 'make-day', id: 'make-day-tomorrow', value: tomorrow }), h('label', { for: 'make-day-tomorrow' }, 'Tomorrow'));
    const slot = meal.meal_hint || util.defaultMealForNow();
    const mealSeg = h('div', { class: 'segmented meal-seg', id: mealId },
      MEALS.map((m) => [h('input', { type: 'radio', name: 'make-meal', id: `make-meal-${m}`, value: m, checked: m === slot }),
        h('label', { for: `make-meal-${m}` }, MEAL_LABEL[m])]));
    body.append(list,
      anyKcal ? h('p', { class: 'make-total' }, `About ${kcal(total)} in all.`) : '',
      h('fieldset', { class: 'field' }, h('legend', {}, 'For'), daySeg),
      h('fieldset', { class: 'field' }, h('legend', {}, 'Meal'), mealSeg),
      h('p', { class: 'muted' }, 'Today is logged as eaten. Tomorrow is added to your plan.'));
    // The pantry (design note 41): what went in comes out of stock, for today and for tomorrow alike (it went in the jar now).
    const used = st.steps.map((s) => ({ food_id: s.item.food_id, grams: st.amounts[s.index] && s.item.serving_g ? Math.round(st.amounts[s.index] * Number(s.item.serving_g) * 10) / 10 : 0 }))
      .filter((l) => l.grams > 0);
    const take = h('input', { type: 'checkbox', id: 'make-take', checked: true });
    const takeRow = h('p', { class: 'make-take', hidden: true }, take, h('label', { for: 'make-take' }, 'Take it out of the pantry'));
    body.append(takeRow);
    const turn = st.turn;
    if (used.length && KH.views.pantry) KH.views.pantry.matching(used.map((l) => l.food_id)).then((items) => { if (items && turn === st.turn) takeRow.hidden = false; });
    const log = btn('Log it', 'primary', async (e) => {
      const date = $('input[name="make-day"]:checked', dlg).value;
      const which = $('input[name="make-meal"]:checked', dlg).value;
      const status = date === today ? 'eaten' : 'planned';
      const button = e.currentTarget;
      button.disabled = true;
      try {
        const res = await KH.api.applyMeal(meal.id, { date, meal: which, status, amounts: st.amounts });
        const n = res && res.entries ? res.entries.length : 0;
        let pantryNote = '';
        if (!takeRow.hidden && take.checked) {
          try { pantryNote = await KH.views.pantry.use(used); } catch (err) { pantryNote = 'The pantry could not be updated.'; }
        }
        dlg.close();
        toast(`${status === 'eaten' ? 'Logged' : 'Planned'} ${meal.name} (${n} ${n === 1 ? 'food' : 'foods'}) for ${MEAL_LABEL[which].toLowerCase()}, ${status === 'eaten' ? 'today' : 'tomorrow'}.${pantryNote ? ` ${pantryNote}` : ''}`, 'ok');
        state.dayLoadedFor = null; state.trends = null; state.summary = null;
        if (state.view === 'today' && KH.views && KH.views.today) KH.views.today.loadDay();
      } catch (err) { button.disabled = false; toastError(err); }
    });
    if (!st.amounts.some((a) => a)) log.disabled = true;
    const asBatch = btn('Save it as a batch', 'secondary', () => showBatchSave({ used, take: !takeRow.hidden && take.checked }));
    if (!st.amounts.some((a) => a)) asBatch.disabled = true;
    body.append(h('p', { class: 'muted make-hint' }, 'Cooking a pot that several meals will come from? Save it as a batch, then log each bowl by weight.'), asBatch);
    foot.append(btn('Back', 'secondary', () => { st.at = st.steps.length - 1; startAgainAt(st.at); }), log);
  }

  // ---------------------------------------------------------------- 5. cook a batch (design note 43)
  const num1 = (n) => Math.round(Number(n) * 10) / 10;
  function per100Line(batch) {
    const line = nutrientLine(batch.per_100g);
    return line ? `In 100 g: ${line}` : '';
  }
  function gramsField(id, label, value, hint) {
    const input = h('input', { id, type: 'number', inputmode: 'decimal', min: '0', step: '0.1', value: value == null ? '' : String(num1(value)) });
    return { input, field: h('div', { class: 'field' }, h('label', { for: id }, label), input, hint ? h('p', { class: 'muted make-hint' }, hint) : null) };
  }

  async function batchList(turn, box) {
    let res;
    try { res = await request('GET', '/api/batches', undefined, { noQueue: true }); } catch (e) { return; }
    if (turn !== st.turn || !res || !res.batches || !res.batches.length) return;
    const list = h('ul', { class: 'list compact-list', 'aria-label': 'Your batches' });
    for (const b of res.batches) {
      list.append(h('li', {}, h('button', { type: 'button', class: 'row-btn compact', onclick: () => showBatch(b) },
        h('div', { class: 'row-main' }, h('div', { class: 'row-title' }, b.name),
          h('div', { class: 'row-sub' }, [b.left_g > 0 ? `${grams(b.left_g)} left` : 'None left', per100Line(b)].filter(Boolean).join(' · '))))));
    }
    box.append(h('h3', { class: 'make-h' }, 'Your batches'), list, h('h3', { class: 'make-h' }, 'Saved meals'));
  }

  // What went in, and the weight of the whole pot: the ingredients the app weighed, plus water and anything else.
  function showBatchSave({ used, take }) {
    ++st.turn;
    scaleStop();
    const meal = st.meal;
    const { body, foot } = fillSheet('Save it as a batch', 'The app keeps what went in the pot. You then log each bowl by weight.');
    const items = [];
    const noWeight = [];
    let known = 0;
    for (const s of st.steps) {
      const servings = st.amounts[s.index];
      if (!servings) continue;
      items.push({ food_id: s.item.food_id, servings });
      if (s.item.serving_g) known += servings * Number(s.item.serving_g); else noWeight.push(s.item.food_name);
    }
    const name = h('input', { id: 'make-batch-name', type: 'text', maxlength: String(KH.batch.NAME_MAX), value: meal.name });
    const extra = gramsField('make-batch-extra', 'Water and anything else not in the list, in grams', 0,
      noWeight.length ? `The app has no weight for: ${noWeight.join(', ')}. Add their weight here too.` : 'Water has weight but no calories, so the app needs it to work out a bowl.');
    const totalEl = h('p', { class: 'make-total', role: 'status' });
    const total = () => num1(known + (Number(extra.input.value) > 0 ? Number(extra.input.value) : 0));
    const show = () => { totalEl.textContent = `In the pot: ${grams(total())}`; };
    extra.input.addEventListener('input', show);
    show();
    body.append(h('div', { class: 'field' }, h('label', { for: 'make-batch-name' }, 'Name'), name),
      h('p', {}, `The ingredients you added weigh ${grams(known)}.`), extra.field, totalEl,
      h('p', { class: 'muted make-hint' }, 'If the pot cooks down a lot, you can weigh it later and change this number.'));
    const save = btn('Save the batch', 'primary', async (e) => {
      const button = e.currentTarget;
      const total_g = total();
      if (!name.value.trim()) { name.focus(); toast('Give the batch a name.', 'error'); return; }
      if (!(total_g >= KH.batch.MIN_GRAMS) || total_g > KH.batch.MAX_GRAMS) { extra.input.focus(); toast('Enter the weight of what is in the pot.', 'error'); return; }
      button.disabled = true;
      try {
        const batch = await request('POST', '/api/batches', { name: name.value.trim(), items, total_g, meal_id: meal.id }, { noQueue: true });
        let pantryNote = '';
        if (take) { try { pantryNote = await KH.views.pantry.use(used); } catch (err) { pantryNote = 'The pantry could not be updated.'; } }
        toast(`Saved ${batch.name}. Nothing is logged yet.${pantryNote ? ` ${pantryNote}` : ''}`, 'ok');
        showBatch(batch);
      } catch (err) { button.disabled = false; toastError(err); }
    });
    foot.append(btn('Back', 'secondary', showDone), save);
  }

  // One batch: weigh or type a bowl, see what it holds, log it.
  async function showBatch(batch) {
    const turn = ++st.turn;
    scaleStop();
    const { body, foot } = fillSheet(batch.name, `${grams(batch.left_g)} left of ${grams(batch.total_g)}`);
    const per = per100Line(batch);
    if (per) body.append(h('p', { class: 'make-total' }, per));
    const amount = gramsField('make-bowl-g', 'Grams in your bowl', null);
    const holds = h('p', { class: 'make-plan', role: 'status' }, 'Weigh or type your bowl to see what it holds.');
    const read = () => { const v = Number(amount.input.value); return Number.isFinite(v) && v > 0 ? v : null; };
    const show = () => {
      const g = read();
      if (g == null) { holds.textContent = 'Weigh or type your bowl to see what it holds.'; return; }
      if (g > batch.total_g) { holds.textContent = `That is more than the whole batch (${grams(batch.total_g)}).`; return; }
      const line = nutrientLine(KH.batch.bowl(batch, g));
      holds.textContent = line ? `This bowl: ${line}` : `This bowl: ${grams(g)}`;
    };
    amount.input.addEventListener('input', show);
    const scaleBox = h('div', {});
    body.append(scaleBox, amount.field, holds);
    const today = util.todayStr();
    const tomorrow = util.addDays(today, 1);
    const daySeg = h('div', { class: 'segmented meal-seg' },
      h('input', { type: 'radio', name: 'make-bowl-day', id: 'make-bowl-day-today', value: today, checked: true }), h('label', { for: 'make-bowl-day-today' }, 'Today'),
      h('input', { type: 'radio', name: 'make-bowl-day', id: 'make-bowl-day-tomorrow', value: tomorrow }), h('label', { for: 'make-bowl-day-tomorrow' }, 'Tomorrow'));
    const slot = util.defaultMealForNow();
    const mealSeg = h('div', { class: 'segmented meal-seg' },
      MEALS.map((m) => [h('input', { type: 'radio', name: 'make-bowl-meal', id: `make-bowl-meal-${m}`, value: m, checked: m === slot }),
        h('label', { for: `make-bowl-meal-${m}` }, MEAL_LABEL[m])]));
    const inside = h('ul', { class: 'make-list make-done' });
    for (const it of batch.items) {
      const g = it.serving_g ? Number(it.servings) * Number(it.serving_g) : null;
      inside.append(h('li', { class: 'make-row' }, picture(`${PICS}${KH.make.picture(it.food_name)}.svg`, '', 'make-row-img'),
        h('span', { class: 'make-row-main' }, h('span', { class: 'make-row-name' }, it.food_name),
          h('span', { class: 'make-row-sub' }, g != null ? grams(g) : fmtServings(Number(it.servings))))));
    }
    body.append(h('fieldset', { class: 'field' }, h('legend', {}, 'For'), daySeg),
      h('fieldset', { class: 'field' }, h('legend', {}, 'Meal'), mealSeg),
      h('p', { class: 'muted' }, 'Today is logged as eaten. Tomorrow is added to your plan.'),
      h('h3', { class: 'make-h' }, 'What went in the pot'), inside,
      h('div', { class: 'make-photo-row' }, btn('Change the weights', 'secondary', () => showBatchEdit(batch)), btn('Remove this batch', 'link-btn', (e) => askFirst(e.currentTarget, `Remove ${batch.name}? What you logged from it stays.`, 'Remove batch', () => removeBatch(batch)))));
    const log = btn('Log the bowl', 'primary', async (e) => {
      const g = read();
      if (g == null) { amount.input.focus(); toast('Enter the grams in your bowl.', 'error'); return; }
      const date = $('input[name="make-bowl-day"]:checked', dlg).value;
      const which = $('input[name="make-bowl-meal"]:checked', dlg).value;
      const status = date === today ? 'eaten' : 'planned';
      const button = e.currentTarget;
      button.disabled = true;
      try {
        const res = await request('POST', `/api/batches/${batch.id}/serve`, { grams: g, date, meal: which, status }, { noQueue: true });
        dlg.close();
        toast(`${status === 'eaten' ? 'Logged' : 'Planned'} ${grams(g)} of ${batch.name} for ${MEAL_LABEL[which].toLowerCase()}, ${status === 'eaten' ? 'today' : 'tomorrow'}. ${grams(res.batch.left_g)} left.`, 'ok');
        state.dayLoadedFor = null; state.trends = null; state.summary = null;
        if (state.view === 'today' && KH.views && KH.views.today) KH.views.today.loadDay();
      } catch (err) { button.disabled = false; toastError(err); }
    });
    foot.append(btn('Back', 'secondary', showMenu), log);

    // With a scale: put the empty bowl on, tap Zero, fill it. The steady weight fills the amount.
    await scaleCheck();
    if (turn !== st.turn || !scale.available) return;
    const weightEl = h('div', { class: 'scale-weight', 'aria-hidden': 'true' }, '– g');
    const statusEl = h('p', { class: 'scale-status', role: 'status', 'aria-live': 'polite' }, 'Connecting to the scale…');
    const zero = btn('Zero', 'secondary', async () => { await scaleTare(); statusEl.textContent = 'Set to zero. Now fill your bowl.'; });
    scaleBox.append(h('p', { class: 'muted make-hint' }, 'Put your empty bowl on the scale, tap Zero, then fill it.'),
      h('div', { class: 'scale-panel make-scale' }, weightEl, statusEl, h('div', { class: 'scale-actions' }, zero)));
    let last = null;
    scale.onReading = (view) => {
      if (turn !== st.turn) return;
      if (!view || !view.available) { statusEl.textContent = 'The scale could not be reached. Type the amount instead.'; return; }
      if (view.state !== 'ready') { weightEl.textContent = '– g'; statusEl.textContent = 'Connecting to the scale…'; return; }
      if (!view.mine && view.holder) { statusEl.textContent = `${view.holder.name} is using the scale.`; return; }
      const r = KH.scaleEngine.steady(view.recent);
      weightEl.textContent = r.grams == null ? '– g' : `${r.grams.toFixed(1)} g`;
      if (r.grams == null) { statusEl.textContent = 'Waiting for a reading…'; return; }
      if (!r.steady) { statusEl.textContent = 'Hold still…'; return; }
      if (!KH.scaleEngine.fillable(r.grams)) { statusEl.textContent = 'Fill your bowl.'; return; }
      if (last == null || Math.abs(last - r.grams) >= 0.05) { last = r.grams; amount.input.value = String(r.grams); show(); }
      statusEl.textContent = `${r.grams.toFixed(1)} g. Tap Log the bowl when it is full.`;
    };
    const mine = scale.onReading;
    await scaleStart();
    if (turn !== st.turn && scale.onReading === mine) scaleStop(); // the person left while the scale was being claimed
  }

  function showBatchEdit(batch) {
    ++st.turn;
    scaleStop();
    const { body, foot } = fillSheet(`Change ${batch.name}`, '');
    const name = h('input', { id: 'make-batch-name', type: 'text', maxlength: String(KH.batch.NAME_MAX), value: batch.name });
    const total = gramsField('make-batch-total', 'Weight of everything in the pot, in grams', batch.total_g,
      'If it cooked down, weigh what is in the pot and put that here. Bowls you log after that use the new weight. Bowls already logged stay as they are.');
    const left = gramsField('make-batch-left', 'Grams left', batch.left_g);
    // A new weight for the pot moves what is left by the same grams: what was served is still served.
    const served = Math.max(batch.total_g - batch.left_g, 0);
    total.input.addEventListener('input', () => { const t = Number(total.input.value); if (t > 0) left.input.value = String(num1(Math.max(t - served, 0))); });
    body.append(h('div', { class: 'field' }, h('label', { for: 'make-batch-name' }, 'Name'), name), total.field, left.field);
    const save = btn('Save', 'primary', async (e) => {
      const t = Number(total.input.value);
      const l = Number(left.input.value);
      if (!name.value.trim()) { name.focus(); toast('Give the batch a name.', 'error'); return; }
      if (!(t >= KH.batch.MIN_GRAMS) || t > KH.batch.MAX_GRAMS) { total.input.focus(); toast('Enter the weight of what is in the pot.', 'error'); return; }
      if (!(l >= 0) || l > t) { left.input.focus(); toast('The grams left cannot be more than the whole pot.', 'error'); return; }
      const button = e.currentTarget;
      button.disabled = true;
      try { showBatch(await request('PUT', `/api/batches/${batch.id}`, { name: name.value.trim(), total_g: t, left_g: l }, { noQueue: true })); } catch (err) { button.disabled = false; toastError(err); }
    });
    foot.append(btn('Back', 'secondary', () => showBatch(batch)), save);
  }

  async function removeBatch(batch) {
    try {
      await request('DELETE', `/api/batches/${batch.id}`, undefined, { noQueue: true });
      toast(`Removed ${batch.name}. What you logged from it stays.`, 'ok');
      showMenu();
    } catch (e) { toastError(e); }
  }

  async function startAgainAt(i) {
    st.at = i;
    if (scale.available) await scaleStart();
    showStep();
  }

  // ---------------------------------------------------------------- open and close
  openBtn.addEventListener('click', (e) => { showMenu(); sheets.open(dlg, e.currentTarget); });
  dlg.addEventListener('close', () => { ++st.turn; scaleStop(); });

  KH.views = KH.views || {};
  // The picture of a one-item meal on Today (design note 49, schema step 51; owner, 2026-12-18: "show a thumbnail if the saved
  // meal has a photo"): an image that stays hidden unless the person's saved meal `mealId` still exists and has their photo.
  function thumb(mealId, name) {
    const img = h('img', { class: 'entry-group-thumb', alt: '', hidden: true, decoding: 'async' });
    KH.loadMeals().then((meals) => {
      const meal = (meals || []).find((m) => m.id === Number(mealId));
      return meal && meal.photo ? photoUrl(meal) : null;
    }).then((url) => { if (url) { img.src = url; img.alt = `Your photo of ${name}`; img.hidden = false; } }, () => {});
    return img;
  }
  KH.views.make = { openBatch: (batch, trigger) => { showBatch(batch); if (!dlg.open) sheets.open(dlg, trigger || openBtn); }, open: (trigger) => { showMenu(); sheets.open(dlg, trigger || openBtn); }, thumb, picture, image: mealImage,
    // The kitchen scale, for Meal prep (js/views/preps.js): start(onReading) polls until stop().
    scale: { check: scaleCheck, tare: scaleTare, stop: scaleStop, start: async (onReading) => { scale.onReading = onReading; await scaleStart(); } } };
})();
