/* Kidney Diet Log — the recipe book (design note 53 step 8, rebuilt by design note 55; app/recipes.py).

   1. The library, in the Kitchen's own menu (js/views/kitchen.js): a grid of cards with the person's photo (else a drawing, as in
      Make it), the time, stars, how often it was cooked and how much of it the pantry holds. A search box, a sort, and chips
      (under 30 minutes, tags, 4 stars and up). The menu picks All, Favourites, Cooked lately or I can make now.
   2. A recipe page (#kitchen/recipe/<id>): photo, name, favourite, stars, description, prep, cook and servings; Start cooking,
      Plan it, Cooked it and Edit; servings − and +, grams or ounces; the ingredients with Have and Need marks, ticked off with a
      tap; put what is missing on a list; the steps, each with a tick box, its timers and the foods it uses; what one serving holds;
      times and tags; when it was cooked. On a phone the photo comes first and fills the width, and Ingredients, Steps and More are
      three buttons that show one part at a time (my.part), so a recipe is not one long scroll.
   3. Cook mode, full screen in #sheet-recipe on every device: one step at a time in big text with the foods it uses and its timers, Back and Next,
      swipe or the arrow keys, and the screen kept on. On an iPad or computer every step is beside it. Timers keep running when
      you move between steps; each says when it is done.
   4. Weighing, in cook mode, when a kitchen scale is set up. It walks through the foods the way Make it does for a smoothie
      (js/views/make.js): "Weigh them one by one" takes each food of the step that has a weight, with its picture and amount; Weigh
      beside one food takes just that one. The scale is zeroed, the live weight shows how much more to add, and when it holds still
      close to the amount (KH.recipeRules.weighed) the food is ticked off, the scale is zeroed again and the next food is up, so
      it can all go in one bowl or pan. Added moves on at any weight, Skip leaves a food out, Zero is for a new bowl. Nothing is saved.

   Recipes themselves are saved meals (Edit and Plan it are the Plan sheets). Text only, built with h(). */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, h, clear, request, toast, toastError, state, sheets } = KH;
  const R = KH.recipeRules;

  const api = {
    list: (q) => request('GET', `/api/recipes?${new URLSearchParams(q)}`, undefined, { noQueue: true }),
    get: (id, servings) => request('GET', `/api/recipes/${id}${servings ? `?servings=${encodeURIComponent(servings)}` : ''}`, undefined, { noQueue: true }),
    change: (id, b) => request('PATCH', `/api/recipes/${id}`, b),
    cooked: (id, b) => request('POST', `/api/recipes/${id}/cooked`, b),
    toList: (id, b) => request('POST', `/api/recipes/${id}/to-list`, b),
    lists: () => request('GET', '/api/shopping-lists', undefined, { noQueue: true }),
  };

  const els = { list: $('#kitchen-recipes'), sub: $('#kitchen-recipes-sub'), q: $('#recipes-q'), chips: $('#recipes-chips'), sort: $('#recipes-sort'),
    title: $('#kx-library-h'), page: $('#kx-recipe'), newBtn: $('#recipes-new') };
  const dlg = $('#sheet-recipe');
  if (dlg) sheets.setup(dlg);
  const my = { place: 'all', chip: '', tag: '', q: '', turn: 0, all: [], found: null, open: null, servings: null, cook: null,
    ticks: new Set(), done: new Set(), ounces: false, part: 'foods' };
  const STATUS = { have: 'Have', some: 'Some', missing: 'Need' };
  const PLACE_TITLE = { all: 'All recipes', fav: 'Favorites', want: 'Want to try', cooked: 'Cooked lately', can: 'I can make now' };
  const PICS = 'img/make/';
  const G_PER_OZ = 28.349523125; // the international avoirdupois ounce (exactly 28.349523125 g)

  const plan = () => (KH.views && KH.views.plan) || null;
  const kitchen = () => (KH.views && KH.views.kitchen) || null;
  const num = (x) => String(Math.round(x * 100) / 100);
  const minutes = (m) => (m == null ? '' : m >= 60 ? `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}` : `${m} min`);
  const stars = (n) => (n ? `${'★'.repeat(n)}${'☆'.repeat(5 - n)}` : '');
  const grams = (g) => (g == null ? '' : g >= 1000 ? `${num(g / 1000)} kg` : `${Math.round(g)} g`);
  const weight = (g) => (g == null ? '' : my.ounces ? (g >= 453.6 ? `${num(g / 453.59237)} lb` : `${num(g / G_PER_OZ)} oz`) : grams(g));
  const total = (r) => (r.prep_min || 0) + (r.cook_min || 0);

  // ---- photos -------------------------------------------------------------------------------------------------------------
  const photos = new Map(); // meal id → { sha, url }
  async function photoUrl(r) {
    if (!r.photo) return null;
    const known = photos.get(r.id);
    if (known && known.sha === r.photo) return known.url;
    try {
      const got = await request('GET', `/api/meals/${r.id}/photo`, undefined, { noQueue: true });
      const bytes = Uint8Array.from(atob(got.jpeg), (c) => c.charCodeAt(0));
      const url = URL.createObjectURL(new Blob([bytes], { type: 'image/jpeg' }));
      if (known) URL.revokeObjectURL(known.url);
      photos.set(r.id, { sha: r.photo, url });
      return url;
    } catch (e) { return null; }
  }
  function picture(r, cls) {
    const drawing = KH.make && KH.make.mealPicture ? KH.make.mealPicture({ name: r.name, items: [] }) : 'plate';
    const img = h('img', { class: `${cls} is-drawing`, src: `${PICS}${drawing}.svg`, alt: '', loading: 'lazy', decoding: 'async' });
    if (r.photo) photoUrl(r).then((url) => { if (url) { img.src = url; img.alt = `Your photo of ${r.name}`; img.classList.remove('is-drawing'); } });
    return img;
  }
  const tone = (id) => `tone-${(Number(id) || 0) % 6}`;

  function pantryLine(r) {
    if (!r.items) return '';
    if (r.have === r.items) return 'You have everything';
    const need = r.items - r.have;
    return `Need ${need}${r.some ? `, some of ${r.some}` : ''}`;
  }
  function subLine(r) {
    const bits = [];
    if (r.rating) bits.push(stars(r.rating));
    if (r.cooked_count) bits.push(r.cooked_count === 1 ? 'Cooked once' : `Cooked ${r.cooked_count} times`);
    else if (r.servings_made != null) bits.push(`Makes ${num(r.servings_made)}`);
    return bits.join(' · ');
  }

  // ---- the library --------------------------------------------------------------------------------------------------------
  const inPlace = {
    all: () => true,
    fav: (r) => !!r.favourite,
    want: (r) => !!r.want_to_try,
    cooked: (r) => !!r.last_cooked,
    can: (r) => !!r.items && r.have === r.items,
  };
  const CHIPS = [['quick', 'Under 30 min', (r) => total(r) > 0 && total(r) <= 30], ['top', '4 stars and up', (r) => (r.rating || 0) >= 4]];
  const SORTS = {
    cooked: (a, b) => String(b.last_cooked || '').localeCompare(String(a.last_cooked || '')) || b.id - a.id,
    new: (a, b) => b.id - a.id,
    name: (a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }),
    rating: (a, b) => (b.rating || 0) - (a.rating || 0) || (b.cooked_count || 0) - (a.cooked_count || 0),
    quick: (a, b) => (total(a) || 1e9) - (total(b) || 1e9),
  };

  async function load() {
    if (!els.list) return;
    const turn = ++my.turn;
    let out;
    try { out = await api.list({}); } catch (e) { if (turn === my.turn) toastError(e); return; }
    if (turn !== my.turn) return;
    my.all = out.recipes || [];
    my.tags = out.tags || [];
    if (kitchen()) {
      const counts = { recipes: my.all.length, 'recipes/fav': my.all.filter(inPlace.fav).length, 'recipes/want': my.all.filter(inPlace.want).length,
        'recipes/cooked': my.all.filter(inPlace.cooked).length, 'recipes/can': my.all.filter(inPlace.can).length };
      for (const r of my.all) for (const c of r.collections || []) counts[`recipes/c/${c}`] = (counts[`recipes/c/${c}`] || 0) + 1;
      kitchen().setCounts(counts);
    }
    await search();
  }

  // The search box asks the server (it matches food names too); everything else is sorted and filtered here.
  async function search() {
    if (!my.q) { my.found = null; render(); return; }
    const turn = ++my.turn;
    let out;
    try { out = await api.list({ q: my.q }); } catch (e) { if (turn === my.turn) toastError(e); return; }
    if (turn !== my.turn) return;
    my.found = new Set((out.recipes || []).map((r) => r.id));
    render();
  }

  // `place` is a name from PLACE_TITLE, or c/<id> for a collection (its name comes from the Kitchen menu).
  function showLibrary(place) {
    const col = /^c\/(\d+)$/.exec(place || '');
    my.place = col ? Number(col[1]) : PLACE_TITLE[place] ? place : 'all';
    const name = col && kitchen() ? kitchen().collectionName(my.place) : null;
    if (els.title) els.title.textContent = col ? name || 'Collection' : PLACE_TITLE[my.place];
    collectionTools(col ? my.place : null, name);
    render();
  }

  // A collection's own page offers Rename and Delete. Deleting asks first, and keeps the recipes.
  function collectionTools(id, name) {
    const box = $('#kx-col-tools');
    if (!box) return;
    clear(box);
    box.hidden = id == null || !name;
    if (box.hidden) return;
    const rename = h('button', { class: 'link-btn', type: 'button' }, 'Rename');
    const del = h('button', { class: 'link-btn danger-link', type: 'button' }, 'Delete collection');
    rename.addEventListener('click', () => {
      const input = h('input', { type: 'text', id: 'kx-col-name', maxlength: '40', value: name, autocomplete: 'off' });
      const ok = h('button', { class: 'btn secondary', type: 'button' }, 'Save');
      const back = h('button', { class: 'btn secondary', type: 'button', onclick: () => collectionTools(id, name) }, 'Cancel');
      const save = async () => {
        const v = input.value.trim();
        if (!v) { input.focus(); return; }
        ok.disabled = true;
        try { await request('PATCH', `/api/recipes/collections/${id}`, { name: v }); } catch (e) { toastError(e); ok.disabled = false; return; }
        if (kitchen()) await kitchen().loadCollections();
      };
      ok.addEventListener('click', save);
      input.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); save(); } if (e.key === 'Escape') collectionTools(id, name); });
      clear(box).append(h('label', { for: input.id, class: 'sr-only' }, 'Collection name'), input, ok, back);
      input.focus();
    });
    del.addEventListener('click', () => KH.confirm.inline(box, del, {
      message: `Delete the collection "${name}"? The recipes in it stay in your book.`, confirmText: 'Delete collection',
      onConfirm: async () => {
        try { await request('DELETE', `/api/recipes/collections/${id}`); } catch (e) { toastError(e); return false; }
        toast(`Deleted the collection "${name}".`, 'ok');
        if (kitchen()) { await kitchen().loadCollections(); kitchen().go('recipes'); }
        load();
        return true;
      },
    }));
    box.append(rename, del);
  }
  const placeFilter = (place) => (typeof place === 'number' ? (r) => (r.collections || []).includes(place) : inPlace[place]);

  function renderChips() {
    if (!els.chips) return;
    clear(els.chips);
    const chip = (label, on, fn) => h('button', { class: `chip${on ? ' on' : ''}`, type: 'button', 'aria-pressed': on ? 'true' : 'false', onclick: fn }, label);
    els.chips.append(chip('All', !my.chip && !my.tag, () => { my.chip = ''; my.tag = ''; render(); }));
    for (const [key, label] of CHIPS) els.chips.append(chip(label, my.chip === key, () => { my.chip = my.chip === key ? '' : key; render(); }));
    for (const t of my.tags || []) els.chips.append(chip(t, my.tag === t, () => { my.tag = my.tag === t ? '' : t; render(); }));
  }

  function render() {
    if (!els.list) return;
    renderChips();
    const chipFn = (CHIPS.find(([k]) => k === my.chip) || [])[2];
    const shown = my.all
      .filter(placeFilter(my.place))
      .filter((r) => !my.found || my.found.has(r.id))
      .filter((r) => !my.tag || (r.tags || []).includes(my.tag))
      .filter((r) => !chipFn || chipFn(r))
      .sort(SORTS[(els.sort && els.sort.value) || 'cooked']);
    const el = clear(els.list);
    const canMake = my.all.filter(inPlace.can).length;
    els.sub.textContent = my.all.length
      ? `${my.all.length} ${my.all.length === 1 ? 'recipe' : 'recipes'}${canMake ? ` · ${canMake} you can make with what you have` : ''}`
      : '';
    if (!shown.length) {
      const filtered = my.q || my.tag || my.chip || my.place !== 'all';
      el.append(h('li', { class: 'empty-state recipe-empty' }, filtered ? 'No recipe matches. Try All.'
        : 'No recipes yet. Press New recipe, or bring one in from a web page below.'));
      return;
    }
    for (const r of shown) {
      const time = total(r);
      const open = h('a', { class: 'recipe-card', href: `#kitchen/recipe/${r.id}`, onclick: (e) => { e.preventDefault(); openPage(r.id); } },
        h('div', { class: `recipe-card-pic ${tone(r.id)}` }, picture(r, 'recipe-card-img'),
          r.favourite ? h('span', { class: 'recipe-card-fav', 'aria-label': 'Favorite' }, '★') : null,
          time ? h('span', { class: 'recipe-card-time' }, minutes(time)) : null),
        h('div', { class: 'recipe-card-body' },
          h('span', { class: 'recipe-card-name' }, r.name),
          subLine(r) ? h('span', { class: 'recipe-card-sub' }, subLine(r)) : null,
          r.items ? h('span', { class: `recipe-card-stock${r.have === r.items ? ' all' : ''}` }, pantryLine(r)) : null));
      el.append(h('li', {}, open));
    }
  }

  let searchTimer = null;
  if (els.q) {
    els.q.addEventListener('input', () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => { my.q = els.q.value.trim(); search(); }, 250);
    });
  }
  if (els.sort) els.sort.addEventListener('change', render);
  if (els.newBtn) els.newBtn.addEventListener('click', (e) => create(e.currentTarget));

  // New recipe and Edit open the editor page (js/views/recipe_edit.js).
  function create() { if (kitchen()) kitchen().go('new'); }
  function edit(id) { if (kitchen()) kitchen().go(`edit/${id}`); }

  // ---- the recipe page ----------------------------------------------------------------------------------------------------
  function openPage(id) { if (kitchen()) kitchen().go(`recipe/${id}`); else showPage(id); }

  async function showPage(id, servings = null) {
    if (!els.page || !(id > 0)) return;
    let d;
    try { d = await api.get(id, servings); } catch (e) {
      clear(els.page).append(h('p', { class: 'form-error', role: 'alert' }, e && e.status === 404 ? 'This recipe is not here any more.' : 'The recipe could not be loaded. Try again.'),
        h('button', { class: 'btn secondary', type: 'button', onclick: () => kitchen() && kitchen().go('recipes') }, 'All recipes'));
      return;
    }
    if (!my.open || my.open.recipe.id !== d.recipe.id) { my.ticks = new Set(); my.done = new Set(); my.part = 'foods'; }
    my.open = d;
    my.servings = d.servings;
    drawPage(d);
  }

  function drawPage(d) {
    const r = d.recipe;
    const page = clear(els.page);
    const back = h('a', { class: 'recipe-back', href: '#kitchen/recipes', onclick: (e) => { e.preventDefault(); history.length > 1 ? history.back() : kitchen().go('recipes'); } }, '‹ Recipes');
    const side = h('div', { class: 'recipe-side' });
    const main = h('div', { class: 'recipe-main' });
    const titleRow = h('div', { class: 'recipe-title-row' }); // above both columns, so a phone shows the name first
    page.append(back, titleRow, h('div', { class: 'recipe-layout' }, side, main));

    // photo and the main buttons
    side.append(h('div', { class: `recipe-hero ${tone(r.id)}` }, picture(r, 'recipe-hero-img')));
    const cookBtn = h('button', { class: 'btn primary recipe-cook-btn', type: 'button', disabled: !d.steps.length }, '▶ Start cooking');
    cookBtn.addEventListener('click', (e) => startCook(0, e.currentTarget));
    const planBtn = h('button', { class: 'btn secondary', type: 'button' }, 'Plan it');
    planBtn.addEventListener('click', (e) => plan() && plan().openApplySheet({ mealId: r.id, trigger: e.currentTarget }));
    const editBtn = h('button', { class: 'btn secondary', type: 'button' }, 'Edit');
    editBtn.addEventListener('click', () => edit(r.id));
    const prepBtn = h('button', { class: 'btn secondary', type: 'button', onclick: (e) => KH.views.preps.fromRecipe(r.id, e.currentTarget) }, 'Meal prep');
    const togetherBtn = h('button', { class: 'btn secondary', type: 'button', onclick: (e) => KH.views.cook.fromRecipe(r, e.currentTarget).catch(toastError) }, 'Cook together');
    side.append(h('div', { class: 'recipe-actions' }, cookBtn, planBtn, prepBtn, togetherBtn, editBtn), partSwitch(page));
    const foods = h('div', { class: 'recipe-part part-foods' });
    side.append(foods);

    // servings and units
    const minus = h('button', { class: 'btn secondary recipe-step-btn', type: 'button', 'aria-label': 'Fewer servings' }, '−');
    const plus = h('button', { class: 'btn secondary recipe-step-btn', type: 'button', 'aria-label': 'More servings' }, '+');
    const count = h('output', { class: 'recipe-servings', 'aria-live': 'polite' }, num(d.servings));
    const step = (by) => {
      const next = Math.min(R.LIMITS.servings, Math.max(0.5, (my.servings || 1) + by));
      if (next !== my.servings) showPage(r.id, next);
    };
    minus.addEventListener('click', () => step(my.servings > 1 ? -1 : -0.5));
    plus.addEventListener('click', () => step(my.servings < 1 ? 0.5 : 1));
    const unit = h('div', { class: 'segmented small-seg recipe-units', role: 'group', 'aria-label': 'Weights in' },
      h('button', { type: 'button', class: 'seg', 'aria-pressed': my.ounces ? 'false' : 'true', onclick: () => { my.ounces = false; drawPage(d); } }, 'g'),
      h('button', { type: 'button', class: 'seg', 'aria-pressed': my.ounces ? 'true' : 'false', onclick: () => { my.ounces = true; drawPage(d); } }, 'oz'));
    foods.append(h('div', { class: 'recipe-servings-row' }, h('span', {}, 'Servings'), minus, count, plus, unit));

    // ingredients
    const have = d.ingredients.filter((i) => i.status === 'have').length;
    foods.append(h('h3', { class: 'recipe-h' }, 'Ingredients', d.ingredients.length ? h('span', { class: 'recipe-h-sub' }, ` · ${have} of ${d.ingredients.length} in the pantry`) : null));
    foods.append(ingredientList(d, d.ingredients.map((_, i) => i)));
    if (d.ingredients.some((i) => i.status !== 'have')) foods.append(listPicker(d));

    // title and facts
    const fav = h('button', { class: 'recipe-fav-btn', type: 'button', 'aria-pressed': r.favourite ? 'true' : 'false',
      'aria-label': r.favourite ? 'Favorite. Press to remove.' : 'Make it a favorite' }, r.favourite ? '★' : '☆');
    fav.addEventListener('click', () => change({ favourite: !r.favourite }));
    titleRow.append(h('h2', { class: 'recipe-title', id: 'kx-recipe-h', tabindex: '-1' }, r.name), fav);
    const rate = h('div', { class: 'recipe-stars', role: 'group', 'aria-label': 'Rating' });
    for (let n = 1; n <= 5; n += 1) {
      rate.append(h('button', { class: 'recipe-star', type: 'button', 'aria-pressed': r.rating === n ? 'true' : 'false',
        'aria-label': `${n} ${n === 1 ? 'star' : 'stars'}`, onclick: () => change({ rating: r.rating === n ? 0 : n }) }, (r.rating || 0) >= n ? '★' : '☆'));
    }
    const meta = [r.cooked_count ? (r.cooked_count === 1 ? 'Cooked once' : `Cooked ${r.cooked_count} times`) : 'Not cooked yet',
      r.last_cooked ? `last on ${KH.util.fmtDateShort(r.last_cooked)}` : ''].filter(Boolean).join(', ');
    const about = h('div', { class: 'recipe-about' });
    main.append(about);
    about.append(h('div', { class: 'recipe-meta' }, rate, h('span', { class: 'muted' }, meta),
      d.source_url ? h('a', { href: d.source_url, rel: 'noopener noreferrer', target: '_blank', class: 'recipe-source' }, `From ${new URL(d.source_url).hostname}`) : null));
    if (d.note) about.append(h('p', { class: 'recipe-desc' }, d.note));
    if (r.want_to_try) about.append(h('p', { class: 'recipe-want' }, 'On your Want to try list.'));
    const facts = h('div', { class: 'recipe-facts' });
    const fact = (label, value) => facts.append(h('div', { class: 'recipe-fact' }, h('span', { class: 'muted small' }, label), h('b', {}, value)));
    if (r.prep_min) fact('Prep', minutes(r.prep_min));
    if (r.cook_min) fact('Cook', minutes(r.cook_min));
    if (r.servings_made != null) fact('Makes', `${num(r.servings_made)} ${r.servings_made === 1 ? 'serving' : 'servings'}`);
    if ((r.tags || []).length) facts.append(h('div', { class: 'recipe-fact recipe-tags' }, ...(r.tags || []).map((t) => h('span', { class: 'recipe-tag' }, t))));
    if (facts.childNodes.length) about.append(facts);

    // steps
    const steps = h('div', { class: 'recipe-part part-steps' });
    main.append(steps);
    if (d.steps.length) {
      steps.append(h('h3', { class: 'recipe-h' }, 'Steps'));
      const ol = h('ol', { class: 'recipe-steps' });
      d.steps.forEach((s, i) => {
        const uses = R.stepFoods(s.text, d.ingredients.map((x) => x.name)).map((k) => d.ingredients[k]);
        const tick = h('button', { class: 'recipe-step-tick', type: 'button', 'aria-pressed': my.done.has(i) ? 'true' : 'false',
          'aria-label': `Step ${i + 1} done` }, my.done.has(i) ? '✓' : String(i + 1));
        const li = h('li', { class: my.done.has(i) ? 'done' : '' }, tick,
          h('div', { class: 'recipe-step-body' },
            h('p', {}, s.text),
            uses.length ? h('p', { class: 'recipe-step-uses' }, uses.map((x) => `${x.name.split(',')[0]} ${amountOf(x)}`).join(' · ')) : null,
            timerButtons(s.timers)));
        tick.addEventListener('click', () => {
          if (my.done.has(i)) my.done.delete(i); else my.done.add(i);
          const on = my.done.has(i);
          li.classList.toggle('done', on);
          tick.setAttribute('aria-pressed', on ? 'true' : 'false');
          tick.textContent = on ? '✓' : String(i + 1);
        });
        ol.append(li);
      });
      steps.append(ol);
    } else {
      steps.append(h('p', { class: 'hint' }, 'No steps yet. Press Edit to add them, then Start cooking walks you through.'));
    }
    main.append(timerBar());
    const more = h('div', { class: 'recipe-part part-more' });
    main.append(more);
    if (d.notes) more.append(h('div', { class: 'card recipe-notes' }, h('h3', { class: 'recipe-h' }, 'My notes'), ...d.notes.split('\n\n').map((p) => h('p', {}, p))));

    // what one serving holds, and the history
    const lower = h('div', { class: 'recipe-lower' });
    const nut = nutritionPanel(r.id);
    if (nut) lower.append(nut);
    const hist = h('div', { class: 'card recipe-history' }, h('h3', { class: 'recipe-h' }, 'Cooked'));
    if ((d.history || []).length) {
      hist.append(h('ul', { class: 'recipe-history-list' }, ...d.history.map((x) => h('li', {}, `${KH.util.fmtDateShort(x.cooked_on)} · ${num(x.servings)} ${x.servings === 1 ? 'serving' : 'servings'}`))));
    } else hist.append(h('p', { class: 'muted small' }, 'Not cooked yet.'));
    const cookedBtn = h('button', { class: 'btn secondary', type: 'button' }, 'Cooked it');
    const cookedHost = h('div', { class: 'recipe-cooked-host' }, cookedBtn);
    cookedBtn.addEventListener('click', () => askCooked(cookedHost, cookedBtn));
    hist.append(cookedHost);
    lower.append(hist);
    more.append(lower);
    drawTimers();
  }

  // Ingredients, Steps or More: shown on a phone only (plan.css), where one part shows at a time. `page` carries the choice.
  function partSwitch(page) {
    const seg = h('div', { class: 'segmented recipe-parts', role: 'group', 'aria-label': 'Part of the recipe' });
    const pick = (part) => {
      my.part = part;
      page.dataset.part = part;
      for (const b of seg.children) b.setAttribute('aria-pressed', b.dataset.part === part ? 'true' : 'false');
    };
    for (const [part, label] of [['foods', 'Ingredients'], ['steps', 'Steps'], ['more', 'More']]) {
      seg.append(h('button', { type: 'button', class: 'seg', 'data-part': part, onclick: () => pick(part) }, label));
    }
    pick(my.part);
    return seg;
  }

  // One serving, from the saved meal's own totals (the same numbers Plan shows).
  function nutritionPanel(id) {
    const box = h('div', { class: 'card recipe-nutrition' }, h('h3', { class: 'recipe-h' }, 'One serving holds'));
    const grid = h('div', { class: 'recipe-nut-grid' });
    box.append(grid);
    const fill = () => {
      const t = (state.meals || []).find((m) => m.id === id);
      const per = t && (t.per_serving && Object.keys(t.per_serving).length ? t.per_serving : t.totals);
      clear(grid);
      if (!per) { grid.append(h('p', { class: 'muted small' }, 'Not known yet.')); return; }
      for (const key of ['calories_kcal', 'protein_g', 'carbs_g', 'fiber_g', 'sodium_mg', 'potassium_mg', 'phosphorus_mg', 'fluid_ml']) {
        if (per[key] == null || (key === 'fluid_ml' && !per[key])) continue;
        const n = KH.rules.NUT[key];
        grid.append(h('div', { class: 'recipe-nut' }, h('span', { class: 'muted small' }, n.label), h('b', {}, KH.rules.fmtWithUnit(per[key], key))));
      }
      if (!grid.childNodes.length) grid.append(h('p', { class: 'muted small' }, 'Not known yet.'));
    };
    if ((state.meals || []).some((m) => m.id === id)) fill(); else KH.loadMeals(true).then(fill).catch(() => fill());
    return box;
  }

  const amountOf = (i) => (i.grams != null ? weight(i.grams) : `${num(i.servings)} × ${i.serving_desc}`);

  // The foods, each a button that ticks it off (kept for this recipe, in cook mode too).
  function ingredientList(d, which, { weighs = false } = {}) {
    const ul = h('ul', { class: 'recipe-ingredients' });
    let section = null;
    for (const k of which) {
      const i = d.ingredients[k];
      const sec = i.section || '';
      if (!weighs && sec !== (section ?? '') && (sec || section)) ul.append(h('li', { class: 'recipe-ing-section' }, h('h4', {}, sec || 'Other')));
      section = sec;
      const ticked = my.ticks.has(k);
      const btn = h('button', { class: `recipe-ing ${i.status}${ticked ? ' ticked' : ''}`, type: 'button', 'aria-pressed': ticked ? 'true' : 'false' },
        h('span', { class: 'recipe-ing-tick', 'aria-hidden': 'true' }, ticked ? '✓' : ''),
        h('span', { class: 'recipe-ing-name' }, i.name, KH.foodSource.byId(i.food_id), i.note ? h('span', { class: 'recipe-ing-note' }, `, ${i.note}`) : null),
        h('span', { class: 'recipe-ing-amount' }, amountOf(i)),
        h('span', { class: `recipe-ing-status ${i.status}` }, STATUS[i.status] || ''));
      btn.addEventListener('click', () => {
        if (my.ticks.has(k)) my.ticks.delete(k); else my.ticks.add(k);
        const on = my.ticks.has(k);
        btn.classList.toggle('ticked', on);
        btn.setAttribute('aria-pressed', on ? 'true' : 'false');
        btn.firstChild.textContent = on ? '✓' : '';
      });
      const scaleBtn = weighs && scale.there && weighable(i)
        ? h('button', { class: `btn secondary recipe-weigh-btn${weigh.k === k ? ' on' : ''}`, type: 'button', 'aria-label': `Weigh ${i.name}`,
          onclick: () => startWeigh([k]) }, 'Weigh')
        : null;
      ul.append(h('li', { class: scaleBtn ? 'with-weigh' : '' }, btn, scaleBtn));
    }
    return ul;
  }

  async function change(patch) {
    const d = my.open;
    try { d.recipe = await api.change(d.recipe.id, patch); } catch (e) { toastError(e); return; }
    drawPage(d);
    load();
  }

  // Put what the pantry lacks on a list: pick the list, press Add.
  function listPicker(d) {
    const wrap = h('div', { class: 'recipe-to-list' });
    const select = h('select', { id: 'recipe-list-pick', 'aria-label': 'Shopping list' });
    const add = h('button', { class: 'btn secondary', type: 'button', disabled: true }, 'Put what I need on the list');
    wrap.append(h('label', { for: select.id, class: 'sr-only' }, 'Shopping list'), select, add);
    api.lists().then((out) => {
      for (const l of out.lists || []) select.append(h('option', { value: String(l.id) }, `${l.name} (${l.shared ? 'Household' : 'Just me'})`));
      const last = localStorage.getItem('kh.shoppingList');
      if (last && (out.lists || []).some((l) => String(l.id) === last)) select.value = last;
      add.disabled = !(out.lists || []).length;
    }).catch(() => { wrap.hidden = true; });
    add.addEventListener('click', async () => {
      add.disabled = true;
      try {
        const res = await api.toList(d.recipe.id, { list_id: Number(select.value), servings: my.servings });
        const n = res.added + res.merged;
        toast(n ? `${n} ${n === 1 ? 'thing' : 'things'} put on the list.` : 'The pantry has it all already.', 'ok');
        if (KH.views.shopping) KH.views.shopping.load();
        if (kitchen()) kitchen().loadLists();
      } catch (e) { toastError(e); } finally { add.disabled = false; }
    });
    return wrap;
  }

  // Cooked it: asks first, with the choice to take what it uses out of the pantry.
  function askCooked(host, trigger) {
    const d = my.open;
    const take = h('input', { type: 'checkbox', id: 'recipe-take' });
    const extra = h('div', { class: 'make-take' }, h('label', { class: 'check', for: take.id }, take, ' Take what it uses out of the pantry'));
    const where = KH.views.pantry.askWhere(extra, 'recipe-take-at');
    KH.confirm.inline(host, trigger, {
      message: `Mark ${num(my.servings)} ${my.servings === 1 ? 'serving' : 'servings'} of ${d.recipe.name} as cooked today?`,
      extra,
      confirmText: 'Cooked it',
      tone: 'primary',
      onConfirm: async () => {
        const res = await api.cooked(d.recipe.id, { servings: my.servings, use_pantry: take.checked, ...(take.checked && where() != null ? { home_id: where() } : {}) });
        d.recipe = res.recipe;
        const used = (res.used || []).length;
        toast(take.checked ? `Saved. ${used} ${used === 1 ? 'thing' : 'things'} taken from the pantry.` : 'Saved.', 'ok');
        await showPage(d.recipe.id, my.servings);
        load();
        return true;
      },
    });
  }

  // ---- timers -------------------------------------------------------------------------------------------------------------
  // Each running timer: { id, label, ends, done }. They live while the page is open, so moving between steps keeps them.
  const timers = [];
  let tick = null;
  let nextTimer = 1;
  function timerButtons(list) {
    if (!list || !list.length) return null;
    return h('div', { class: 'recipe-timers' }, ...list.map((t) => h('button', { class: 'btn secondary recipe-timer-btn', type: 'button',
      'aria-label': `Start a timer for ${t.label}`, onclick: () => startTimer(t) }, `⏱ ${t.label}`)));
  }
  function startTimer(t) {
    timers.push({ id: nextTimer++, label: t.label, ends: Date.now() + t.seconds * 1000, done: false });
    if (!tick) tick = setInterval(drawTimers, 1000);
    drawTimers();
  }
  function timerBar() { return h('div', { class: 'recipe-timer-bar', id: 'recipe-timer-bar', 'aria-live': 'polite' }); }
  function drawTimers() {
    const now = Date.now();
    for (const t of timers) {
      if (!t.done && t.ends <= now) {
        t.done = true;
        toast(`Timer done: ${t.label}.`, 'ok');
        if (navigator.vibrate) navigator.vibrate([300, 150, 300]);
        beep();
      }
    }
    for (const bar of document.querySelectorAll('.recipe-timer-bar')) {
      clear(bar);
      for (const t of timers) {
        const left = Math.max(0, Math.round((t.ends - now) / 1000));
        bar.append(h('div', { class: `recipe-timer${t.done ? ' done' : ''}` },
          h('span', { class: 'recipe-timer-label' }, t.label),
          h('span', { class: 'recipe-timer-clock', role: 'timer' }, t.done ? 'Done' : R.clock(left)),
          h('button', { class: 'link-btn', type: 'button', 'aria-label': `Stop the timer for ${t.label}`, onclick: () => stopTimer(t.id) }, t.done ? 'Clear' : 'Stop')));
      }
    }
    if (!timers.length && tick) { clearInterval(tick); tick = null; }
  }
  function stopTimer(id) {
    const i = timers.findIndex((t) => t.id === id);
    if (i >= 0) timers.splice(i, 1);
    drawTimers();
  }
  function beep() {
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      const ctx = new Ctx();
      const osc = ctx.createOscillator();
      osc.frequency.value = 880;
      osc.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.6);
      osc.onended = () => ctx.close();
    } catch (e) { /* no sound: the toast and the vibration still say it */ }
  }

  // ---- cook mode ----------------------------------------------------------------------------------------------------------
  let wake = null;
  async function keepAwake() {
    try { if (navigator.wakeLock && !wake) wake = await navigator.wakeLock.request('screen'); } catch (e) { wake = null; }
  }
  function letSleep() { if (wake) { wake.release().catch(() => {}); wake = null; } }
  document.addEventListener('visibilitychange', () => { if (my.cook != null && document.visibilityState === 'visible') { wake = null; keepAwake(); } });

  function frame(title) {
    $('.sheet-title', dlg).textContent = title;
    clear($('.sheet-sub', dlg));
    return { body: clear($('.sheet-body', dlg)), foot: clear($('.sheet-foot', dlg)) };
  }
  function startCook(i, trigger = null) {
    if (!dlg || !my.open || !my.open.steps.length) return;
    my.cook = i;
    keepAwake();
    drawCook();
    if (!dlg.open) sheets.open(dlg, trigger);
    // Is there a kitchen scale? Asked without holding it; the Weigh buttons appear when there is.
    if (scale.there == null && KH.scaleLive) {
      KH.scaleLive.there().then((yes) => { scale.there = yes; if (yes && my.cook != null) drawCook(); });
    }
  }
  function stopCook() { my.cook = null; stopWeigh(); letSleep(); if (dlg) dlg.classList.remove('cooking'); }
  function goTo(i) {
    const d = my.open;
    if (my.cook == null || !d || i < 0 || i >= d.steps.length) return;
    if (i > my.cook) my.done.add(my.cook);
    my.cook = i;
    drawCook();
  }
  // Cook mode: the step in big text with the foods it uses and its timers. On a wide screen it fills the screen, with every step
  // in a column beside it (tap one to jump there). Swipe, or the arrow keys, move between steps.
  function drawCook(keepFocus = false) {
    const d = my.open;
    const i = my.cook;
    const s = d.steps[i];
    const { body, foot } = frame(d.recipe.name);
    dlg.classList.add('cooking');
    $('.sheet-sub', dlg).textContent = `Step ${i + 1} of ${d.steps.length}`;
    const progress = h('div', { class: 'cook-progress', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': String(d.steps.length),
      'aria-valuenow': String(i + 1), 'aria-label': 'Steps' });
    const bar = h('span', { class: 'cook-progress-bar' });
    bar.style.width = `${Math.round(((i + 1) / d.steps.length) * 100)}%`;
    progress.append(bar);
    body.append(progress, timerBar());
    const doneNow = my.done.has(i);
    const tickStep = h('button', { class: `btn secondary cook-step-done${doneNow ? ' on' : ''}`, type: 'button', 'aria-pressed': doneNow ? 'true' : 'false' },
      doneNow ? '✓ Step done' : 'Check this step off');
    tickStep.addEventListener('click', () => { if (my.done.has(i)) my.done.delete(i); else my.done.add(i); drawCook(true); });
    const now = h('div', { class: 'cook-now' }, h('p', { class: 'cook-step', id: 'cook-step' }, s.text), tickStep);
    const uses = R.stepFoods(s.text, d.ingredients.map((x) => x.name));
    const wp = weighPanel(d);
    if (wp) now.append(wp);
    if (uses.length) now.append(h('h3', { class: 'recipe-h' }, 'For this step'), ingredientList(d, uses, { weighs: true }));
    const toWeigh = uses.filter((k) => weighable(d.ingredients[k]) && !my.ticks.has(k));
    if (scale.there && weigh.k == null && toWeigh.length > 1) {
      now.append(h('div', { class: 'cook-weigh-start' },
        h('button', { class: 'btn primary', type: 'button', id: 'cook-weigh-all', onclick: () => startWeigh(toWeigh) }, `Weigh them one by one (${toWeigh.length})`),
        h('p', { class: 'hint' }, 'Put your bowl or pan on the scale first.')));
    }
    const tb = timerButtons(s.timers);
    if (tb) now.append(tb);
    const all = h('ol', { class: 'cook-all', 'aria-label': 'All steps' });
    d.steps.forEach((x, k) => {
      const jump = h('button', { class: `cook-all-step${k === i ? ' now' : ''}${my.done.has(k) ? ' done' : ''}`, type: 'button',
        'aria-current': k === i ? 'step' : null, onclick: () => goTo(k) },
        h('span', { class: 'cook-all-n', 'aria-hidden': 'true' }, my.done.has(k) ? '✓' : String(k + 1)), h('span', {}, x.text));
      all.append(h('li', {}, jump));
    });
    const everything = h('details', { class: 'cook-foods' }, h('summary', {}, 'All ingredients'), ingredientList(d, d.ingredients.map((_, k) => k), { weighs: true }));
    body.append(h('div', { class: 'cook-grid' }, now, h('div', { class: 'cook-side' }, all, everything)));
    const back = h('button', { class: 'btn secondary', type: 'button', disabled: i === 0 }, 'Back');
    back.addEventListener('click', () => goTo(my.cook - 1));
    const last = i === d.steps.length - 1;
    const next = h('button', { class: 'btn primary', type: 'button' }, last ? 'Done' : 'Next');
    next.addEventListener('click', () => {
      if (last) { my.done.add(i); leaveCook(); return; }
      goTo(my.cook + 1);
    });
    const leave = h('button', { class: 'link-btn', type: 'button' }, 'See the whole recipe');
    leave.addEventListener('click', () => leaveCook());
    foot.append(h('div', { class: 'sheet-actions cook-actions' }, back, next), leave);
    drawTimers();
    paintWeigh();
    if (!keepFocus) setTimeout(() => next.focus({ preventScroll: true }), 0);
  }

  // ---- weighing on the kitchen scale (cook mode) ----------------------------------------------------------------------------
  // weigh.k is the food being weighed. After each Zero, readings are not used for SETTLE_MS: the scale's last 2 seconds still
  // hold the weight from before, and a bowl that happens to weigh what the recipe asks must not tick the food off.
  const SETTLE_MS = 1500;
  const NEXT_MS = 1200;
  const scale = { there: null, reader: null };
  const weigh = { k: null, queue: [], needZero: false, zeroing: false, zeroedAt: 0, doneAt: null, last: null, words: '', finished: '' };
  const weighable = (i) => !!i && i.grams > 0;
  function scaleReader() {
    if (!scale.reader && KH.scaleLive) scale.reader = KH.scaleLive.reader(onScale);
    return scale.reader;
  }
  // queue: the foods to weigh, in order (the recipe's order); the first is up now.
  function startWeigh(queue) {
    const rd = scaleReader();
    if (!rd || !my.open || !queue.length) return;
    const k = queue[0];
    Object.assign(weigh, { k, queue: queue.slice(), needZero: true, zeroing: false, doneAt: null, last: null, words: '', finished: '' });
    if (my.ticks.has(k)) my.ticks.delete(k);
    drawCook(true);
    rd.start();
  }
  function stopWeigh() {
    weigh.k = null;
    weigh.finished = '';
    if (scale.reader) scale.reader.stop();
  }
  async function zero() {
    weigh.zeroing = true;
    weigh.words = 'Setting the scale to zero…';
    paintWeigh();
    const why = await scale.reader.tare();
    weigh.zeroing = false;
    weigh.zeroedAt = Date.now();
    weigh.words = why;
    if (why) weigh.needZero = true; // try again with the next reading
    paintWeigh();
  }
  // The next food in the queue after this one that is not ticked off yet; -1 when none is left.
  function nextFood(after) {
    const at = weigh.queue.indexOf(after);
    const left = weigh.queue.slice(at + 1).filter((k) => !my.ticks.has(k));
    return left.length ? left[0] : -1;
  }
  function onScale(v) {
    if (weigh.k == null || !my.open) return;
    weigh.last = v;
    if (v.live && weigh.needZero && !weigh.zeroing && v.grams != null) { weigh.needZero = false; zero(); return; }
    if (weigh.zeroing || weigh.doneAt) { paintWeigh(); return; }
    const i = my.open.ingredients[weigh.k];
    const settled = Date.now() - weigh.zeroedAt >= SETTLE_MS && !weigh.needZero;
    if (!v.live) { weigh.words = v.text; paintWeigh(); return; }
    if (!settled) { weigh.words = 'Setting the scale to zero…'; paintWeigh(); return; }
    const w = R.weighed(i.grams, v.grams);
    if (w.state === 'over') weigh.words = `${grams(w.over)} too much. Take a little off.`;
    else if (w.state === 'done' && v.steady) {
      weigh.doneAt = Date.now();
      my.ticks.add(weigh.k);
      const next = nextFood(weigh.k);
      weigh.words = next >= 0 ? `Done. Next: ${shortName(my.open.ingredients[next])}.` : 'Done.';
      setTimeout(() => afterDone(next), NEXT_MS);
    } else if (w.state === 'done') weigh.words = 'Hold still…';
    else weigh.words = `Add ${grams(w.left)} more.`;
    paintWeigh();
  }
  function afterDone(next) {
    if (weigh.k == null) return;
    if (next >= 0) {
      Object.assign(weigh, { k: next, needZero: true, doneAt: null, words: '' });
    } else {
      const many = weigh.queue.length > 1;
      stopWeigh();
      weigh.finished = many ? 'All weighed.' : 'Weighed.';
    }
    if (my.cook != null) drawCook(true);
  }
  const shortName = (i) => `${i.name.split(',')[0]}, ${grams(i.grams)}`;
  function weighPanel(d) {
    if (weigh.k == null) return weigh.finished ? h('p', { class: 'cook-weigh-finished', role: 'status' }, weigh.finished) : null;
    const i = d.ingredients[weigh.k];
    const zeroBtn = h('button', { class: 'btn secondary', type: 'button', id: 'cook-weigh-zero' }, 'Zero');
    zeroBtn.addEventListener('click', () => { weigh.doneAt = null; weigh.needZero = true; });
    const take = h('button', { class: 'btn secondary', type: 'button', id: 'cook-weigh-take', hidden: true }, 'Take over');
    take.addEventListener('click', () => { if (scale.reader) scale.reader.takeOver(); });
    const skip = h('button', { class: 'btn secondary', type: 'button', id: 'cook-weigh-skip' }, 'Skip');
    skip.addEventListener('click', () => afterDone(nextFood(weigh.k)));
    // Added: it is all in, whatever the scale says (a pinch more or less is fine). Not "Next": that moves to the next step.
    const go = h('button', { class: 'btn primary', type: 'button', id: 'cook-weigh-next' }, 'Added');
    go.addEventListener('click', () => { my.ticks.add(weigh.k); afterDone(nextFood(weigh.k)); });
    const place = weigh.queue.length > 1 ? `${weigh.queue.indexOf(weigh.k) + 1} of ${weigh.queue.length}: ` : '';
    const pic = KH.make && KH.make.picture
      ? h('img', { class: 'cook-weigh-img', src: `img/make/${KH.make.picture(i.name)}.svg`, alt: '', width: '72', height: '72' }) : null;
    const stop = h('button', { class: 'link-btn', type: 'button', id: 'cook-weigh-stop' }, 'Stop weighing');
    stop.addEventListener('click', () => { stopWeigh(); drawCook(true); });
    const bar = h('span', { class: 'cook-weigh-bar', id: 'cook-weigh-bar' });
    return h('section', { class: 'cook-weigh', id: 'cook-weigh', 'aria-label': 'Weighing' },
      h('div', { class: 'cook-weigh-head' }, pic, h('p', { class: 'cook-weigh-name' }, `${place}Add ${i.name.split(',')[0]}`)),
      h('p', { class: 'cook-weigh-grams' }, h('output', { id: 'cook-weigh-now' }, '– g'), h('span', { class: 'cook-weigh-of' }, ` of ${grams(i.grams)}`)),
      h('div', { class: 'cook-weigh-meter', 'aria-hidden': 'true' }, bar),
      h('p', { class: 'cook-weigh-say', id: 'cook-weigh-say', role: 'status', 'aria-live': 'polite' }, weigh.words || 'Connecting to the scale…'),
      h('div', { class: 'cook-weigh-actions' }, go, skip, zeroBtn, take, stop));
  }
  function paintWeigh() {
    const now = document.getElementById('cook-weigh-now');
    if (!now || weigh.k == null || !my.open) return;
    const v = weigh.last;
    const i = my.open.ingredients[weigh.k];
    const settled = Date.now() - weigh.zeroedAt >= SETTLE_MS && !weigh.needZero && !weigh.zeroing;
    const g = v && v.live && settled && v.grams != null ? Math.max(0, v.grams) : null;
    const text = g == null ? '– g' : `${Math.round(g)} g`;
    if (now.textContent !== text) now.textContent = text;
    const w = R.weighed(i.grams, g);
    const bar = document.getElementById('cook-weigh-bar');
    bar.style.width = `${Math.round(w.share * 100)}%`;
    bar.className = `cook-weigh-bar ${w.state}`;
    const say = document.getElementById('cook-weigh-say');
    if (weigh.words && say.textContent !== weigh.words) say.textContent = weigh.words;
    document.getElementById('cook-weigh-take').hidden = !(v && v.holder);
  }

  // Swipe left or right on the step, or press the arrow keys, to move. A swipe must be mostly sideways and at least 60 px.
  let touch = null;
  if (dlg) {
    dlg.addEventListener('touchstart', (e) => { if (my.cook != null && e.touches.length === 1) touch = { x: e.touches[0].clientX, y: e.touches[0].clientY }; }, { passive: true });
    dlg.addEventListener('touchend', (e) => {
      if (!touch || my.cook == null) return;
      const t = e.changedTouches[0];
      const dx = t.clientX - touch.x;
      const dy = t.clientY - touch.y;
      touch = null;
      if (Math.abs(dx) >= 60 && Math.abs(dx) > Math.abs(dy) * 1.5) goTo(my.cook + (dx < 0 ? 1 : -1));
    }, { passive: true });
    dlg.addEventListener('keydown', (e) => {
      if (my.cook == null || e.target.closest('input, textarea, select')) return;
      if (e.key === 'ArrowRight') { e.preventDefault(); goTo(my.cook + 1); }
      if (e.key === 'ArrowLeft') { e.preventDefault(); goTo(my.cook - 1); }
    });
  }

  // Leaving cook mode closes the full-screen sheet; the page shows what was ticked off.
  function leaveCook() { if (dlg && dlg.open) dlg.close(); else stopCook(); }
  if (dlg) dlg.addEventListener('close', () => { const was = my.cook != null; stopCook(); if (was && my.open && els.page && !els.page.hidden) drawPage(my.open); });

  // open(id): what other screens call (Plan, Ask). It shows the recipe page in the Kitchen.
  function open(id) { if (KH.router && state.view !== 'kitchen') KH.router.show('kitchen'); openPage(id); }

  KH.views = KH.views || {};
  KH.views.recipes = { load, open, showLibrary, showPage, create, timersRunning: () => timers.filter((t) => !t.done).length };
})();
