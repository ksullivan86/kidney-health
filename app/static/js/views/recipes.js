/* Kidney Diet Log — the recipe book (design note 53 step 8, app/recipes.py).

   1. The Recipes card on Kitchen: a search box, flat chips (All, Favourites, I can make, then the tags) and one row per recipe
      with its servings, time, rating, how often it was cooked and how much of it the pantry holds. Open, Add to a day, Edit.
   2. The recipe sheet: favourite and stars, servings with − and + (every amount follows), each food marked Have, Some or Need,
      the steps with a timer button for each time they name, Put what I need on a list, Cooked it, and the details (times, tags).
   3. Cook mode, in the same sheet: one step at a time in big text with the foods it uses and its timers, Back and Next, swipe or
      the arrow keys, and the screen kept on. On an iPad or computer it fills the screen with every step beside it, and the sheet
      shows foods and steps side by side. Foods and steps can be ticked off. Timers keep running when you move between steps; each says when it is done.
   4. Weighing, in cook mode, when a kitchen scale is set up. It walks through the foods the way Make it does for a smoothie
      (js/views/make.js): "Weigh them one by one" takes each food of the step that has a weight, with its picture and amount; Weigh
      beside one food takes just that one. The scale is zeroed, the live weight shows how much more to add, and when it holds still
      close to the amount (KH.recipeRules.weighed) the food is ticked off, the scale is zeroed again and the next food is up, so
      it can all go in one bowl or pan. Added moves on at any weight, Skip leaves a food out, Zero is for a new bowl. Nothing is saved.

   Recipes themselves are saved meals (Edit and Add to a day are the Plan sheets). Text only, built with h(). */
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

  const els = { list: $('#kitchen-recipes'), sub: $('#kitchen-recipes-sub'), q: $('#recipes-q'), chips: $('#recipes-chips') };
  const dlg = $('#sheet-recipe');
  if (dlg) sheets.setup(dlg);
  const my = { filter: 'all', tag: '', q: '', turn: 0, open: null, servings: null, cook: null, ticks: new Set(), done: new Set() };
  const STATUS = { have: 'Have', some: 'Some', missing: 'Need' };

  const plan = () => (KH.views && KH.views.plan) || null;
  const num = (x) => String(Math.round(x * 100) / 100);
  const minutes = (m) => (m == null ? '' : m >= 60 ? `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}` : `${m} min`);
  const stars = (n) => (n ? `${'★'.repeat(n)}${'☆'.repeat(5 - n)}` : '');
  const grams = (g) => (g == null ? '' : g >= 1000 ? `${num(g / 1000)} kg` : `${Math.round(g)} g`);

  function subLine(r) {
    const bits = [];
    if (r.servings_made != null) bits.push(`Makes ${num(r.servings_made)}`);
    const total = (r.prep_min || 0) + (r.cook_min || 0);
    if (total) bits.push(minutes(total));
    if (r.rating) bits.push(stars(r.rating));
    if (r.cooked_count) bits.push(r.cooked_count === 1 ? 'Cooked once' : `Cooked ${r.cooked_count} times`);
    return bits.join(' · ');
  }
  function pantryLine(r) {
    if (!r.items) return '';
    if (r.have === r.items) return 'You have everything';
    return `You have ${r.have} of ${r.items}${r.some ? `, some of ${r.some} more` : ''}`;
  }

  // ---- the card ---------------------------------------------------------------------------------------------------------
  function renderChips(tags) {
    if (!els.chips) return;
    clear(els.chips);
    const chip = (label, on, fn) => h('button', { class: `chip${on ? ' on' : ''}`, type: 'button', 'aria-pressed': on ? 'true' : 'false', onclick: fn }, label);
    els.chips.append(
      chip('All', my.filter === 'all' && !my.tag, () => { my.filter = 'all'; my.tag = ''; load(); }),
      chip('Favourites', my.filter === 'favourite', () => { my.filter = my.filter === 'favourite' ? 'all' : 'favourite'; load(); }),
      chip('I can make', my.filter === 'can_make', () => { my.filter = my.filter === 'can_make' ? 'all' : 'can_make'; load(); }));
    for (const t of tags) els.chips.append(chip(t, my.tag === t, () => { my.tag = my.tag === t ? '' : t; load(); }));
  }

  async function load() {
    if (!els.list) return;
    const turn = ++my.turn;
    const q = {};
    if (my.q) q.q = my.q;
    if (my.tag) q.tag = my.tag;
    if (my.filter === 'favourite') q.favourite = 'true';
    if (my.filter === 'can_make') q.can_make = 'true';
    let out;
    try { out = await api.list(q); } catch (e) { if (turn === my.turn) toastError(e); return; }
    if (turn !== my.turn) return;
    renderChips(out.tags || []);
    render(out.recipes || []);
  }

  function render(recipes) {
    const el = clear(els.list);
    const filtered = my.q || my.tag || my.filter !== 'all';
    els.sub.textContent = recipes.length ? `${recipes.length} ${recipes.length === 1 ? 'recipe' : 'recipes'}` : '';
    if (!recipes.length) {
      el.append(h('li', { class: 'empty-state' }, filtered ? 'No recipe matches. Try All.' : 'No recipes yet. Import one from a recipe page, or paste its ingredients.'));
      return;
    }
    for (const r of recipes) {
      el.append(h('li', { class: 'saved-meal recipe-row' },
        h('div', { class: 'saved-meal-main' }, h('div', { class: 'row-main' },
          h('div', { class: 'row-title' }, r.favourite ? h('span', { class: 'recipe-fav', 'aria-label': 'Favourite. ' }, '★ ') : null, r.name),
          h('div', { class: 'row-sub' }, subLine(r)),
          r.items ? h('div', { class: `row-sub recipe-stock${r.have === r.items ? ' all' : ''}` }, pantryLine(r)) : null)),
        h('div', { class: 'saved-meal-actions' },
          h('button', { class: 'btn primary', type: 'button', onclick: (ev) => open(r.id, ev.currentTarget) }, 'Open'),
          h('button', { class: 'btn secondary', type: 'button', onclick: (ev) => plan() && plan().openApplySheet({ mealId: r.id, trigger: ev.currentTarget }) }, 'Add to a day'),
          h('button', { class: 'link-btn', type: 'button', 'aria-label': `Edit ${r.name}`, onclick: (ev) => edit(r.id, ev.currentTarget) }, 'Edit'))));
    }
  }

  async function edit(id, trigger) {
    const P = plan();
    if (!P) return;
    try { await KH.loadMeals(true); } catch (e) { toastError(e); return; }
    const t = (state.meals || []).find((m) => m.id === id);
    if (t) P.openMealEditor(t, trigger);
  }

  let searchTimer = null;
  if (els.q) {
    els.q.addEventListener('input', () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => { my.q = els.q.value.trim(); load(); }, 250);
    });
  }

  // ---- the sheet --------------------------------------------------------------------------------------------------------
  function frame(title) {
    $('.sheet-title', dlg).textContent = title;
    clear($('.sheet-sub', dlg));
    return { body: clear($('.sheet-body', dlg)), foot: clear($('.sheet-foot', dlg)) };
  }

  async function open(id, trigger, servings = null) {
    if (!dlg) return;
    let d;
    try { d = await api.get(id, servings); } catch (e) { toastError(e); return; }
    if (!my.open || my.open.recipe.id !== d.recipe.id) { my.ticks = new Set(); my.done = new Set(); }
    my.open = d;
    my.servings = d.servings;
    stopCook();
    show(d);
    if (!dlg.open) sheets.open(dlg, trigger);
  }

  function show(d) {
    const r = d.recipe;
    const { body, foot } = frame(r.name);
    dlg.classList.remove('cooking');
    const sub = $('.sheet-sub', dlg);
    sub.textContent = [subLine(r), r.last_cooked ? `Last made ${KH.util.fmtDateShort(r.last_cooked)}` : ''].filter(Boolean).join(' · ');
    // Two columns on a wide screen (an iPad, a computer): the foods stay on the left while the steps scroll on the right, like an
    // open cookbook. On a phone they stack.
    const side = h('div', { class: 'recipe-side' });
    const main = h('div', { class: 'recipe-main' });
    body.append(h('div', { class: 'recipe-layout' }, side, main));

    // favourite and rating
    const fav = h('button', { class: 'btn secondary recipe-fav-btn', type: 'button', 'aria-pressed': r.favourite ? 'true' : 'false' },
      r.favourite ? '★ Favourite' : '☆ Favourite');
    fav.addEventListener('click', () => change({ favourite: !r.favourite }));
    const rate = h('div', { class: 'recipe-stars', role: 'group', 'aria-label': 'Rating' });
    for (let n = 1; n <= 5; n += 1) {
      const on = (r.rating || 0) >= n;
      rate.append(h('button', { class: 'recipe-star', type: 'button', 'aria-pressed': r.rating === n ? 'true' : 'false',
        'aria-label': `${n} ${n === 1 ? 'star' : 'stars'}`, onclick: () => change({ rating: r.rating === n ? 0 : n }) }, on ? '★' : '☆'));
    }
    side.append(h('div', { class: 'recipe-top' }, fav, rate));
    const times = [r.prep_min ? `Prep ${minutes(r.prep_min)}` : '', r.cook_min ? `Cook ${minutes(r.cook_min)}` : ''].filter(Boolean);
    if (times.length || (r.tags || []).length) {
      side.append(h('p', { class: 'recipe-facts' }, times.join(' · '), ...(r.tags || []).map((t) => h('span', { class: 'recipe-tag' }, t))));
    }

    // servings
    const minus = h('button', { class: 'btn secondary recipe-step-btn', type: 'button', 'aria-label': 'Fewer servings' }, '−');
    const plus = h('button', { class: 'btn secondary recipe-step-btn', type: 'button', 'aria-label': 'More servings' }, '+');
    const count = h('output', { class: 'recipe-servings', 'aria-live': 'polite' }, num(d.servings));
    const step = (by) => {
      const next = Math.min(R.LIMITS.servings, Math.max(0.5, (my.servings || 1) + by));
      if (next !== my.servings) rescale(next);
    };
    minus.addEventListener('click', () => step(my.servings > 1 ? -1 : -0.5));
    plus.addEventListener('click', () => step(my.servings < 1 ? 0.5 : 1));
    side.append(h('div', { class: 'recipe-servings-row' }, h('span', {}, 'Servings'), minus, count, plus));

    // ingredients: tap one to tick it off while you gather them
    side.append(h('h3', { class: 'recipe-h' }, 'Ingredients'));
    side.append(ingredientList(d, d.ingredients.map((_, i) => i)));
    const need = d.ingredients.filter((i) => i.status !== 'have');
    if (need.length) side.append(listPicker(d));
    side.append(details(r));

    // steps
    if (d.steps.length) {
      main.append(h('h3', { class: 'recipe-h' }, 'Steps'));
      const ol = h('ol', { class: 'recipe-steps' });
      d.steps.forEach((s, i) => {
        const uses = R.stepFoods(s.text, d.ingredients.map((x) => x.name)).map((k) => d.ingredients[k]);
        const tick = h('button', { class: 'recipe-step-tick', type: 'button', 'aria-pressed': my.done.has(i) ? 'true' : 'false',
          'aria-label': `Step ${i + 1} done` }, my.done.has(i) ? '✓' : '');
        const li = h('li', { class: my.done.has(i) ? 'done' : '' }, tick,
          h('p', {}, s.text),
          uses.length ? h('p', { class: 'recipe-step-uses' }, uses.map((x) => `${x.name.split(',')[0]} ${amountOf(x)}`).join(' · ')) : null,
          timerButtons(s.timers));
        tick.addEventListener('click', () => {
          if (my.done.has(i)) my.done.delete(i); else my.done.add(i);
          const on = my.done.has(i);
          li.classList.toggle('done', on);
          tick.setAttribute('aria-pressed', on ? 'true' : 'false');
          tick.textContent = on ? '✓' : '';
        });
        ol.append(li);
      });
      main.append(ol);
    }
    if (d.note) main.append(h('p', { class: 'hint' }, d.note));
    if (d.source_url) main.append(h('p', { class: 'hint' }, 'From ', h('a', { href: d.source_url, rel: 'noopener noreferrer', target: '_blank' }, new URL(d.source_url).hostname)));
    main.append(timerBar());

    const cookBtn = h('button', { class: 'btn primary', type: 'button' }, 'Cook');
    cookBtn.addEventListener('click', () => startCook(0));
    if (!d.steps.length) cookBtn.hidden = true;
    const cookedBtn = h('button', { class: 'btn secondary', type: 'button' }, 'Cooked it');
    cookedBtn.addEventListener('click', () => askCooked(foot, cookedBtn));
    foot.append(h('div', { class: 'sheet-actions' }, cookBtn, cookedBtn));
    drawTimers();
  }

  const amountOf = (i) => (i.grams != null ? grams(i.grams) : `${num(i.servings)} × ${i.serving_desc}`);

  // The foods, each a button that ticks it off (kept while the sheet is open for this recipe, also in cook mode).
  function ingredientList(d, which, { weighs = false } = {}) {
    const ul = h('ul', { class: 'recipe-ingredients' });
    for (const k of which) {
      const i = d.ingredients[k];
      const ticked = my.ticks.has(k);
      const btn = h('button', { class: `recipe-ing ${i.status}${ticked ? ' ticked' : ''}`, type: 'button', 'aria-pressed': ticked ? 'true' : 'false' },
        h('span', { class: 'recipe-ing-tick', 'aria-hidden': 'true' }, ticked ? '✓' : ''),
        h('span', { class: 'recipe-ing-name' }, i.name),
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

  async function rescale(servings) {
    const d = my.open;
    if (!d) return;
    let next;
    try { next = await api.get(d.recipe.id, servings); } catch (e) { toastError(e); return; }
    my.open = next;
    my.servings = servings;
    show(next);
  }

  async function change(patch) {
    const d = my.open;
    try { d.recipe = await api.change(d.recipe.id, patch); } catch (e) { toastError(e); return; }
    show(d);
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
      } catch (e) { toastError(e); } finally { add.disabled = false; }
    });
    return wrap;
  }

  // Times and tags: a small form, saved with Save.
  function details(r) {
    const box = h('details', { class: 'recipe-details' }, h('summary', {}, 'Times and tags'));
    const prep = h('input', { type: 'number', id: 'recipe-prep', min: '0', max: '1440', inputmode: 'numeric', value: r.prep_min ?? '' });
    const cook = h('input', { type: 'number', id: 'recipe-cook', min: '0', max: '4320', inputmode: 'numeric', value: r.cook_min ?? '' });
    const tags = h('input', { type: 'text', id: 'recipe-tags', maxlength: '300', value: (r.tags || []).join(', '), placeholder: 'dinner, soup, quick' });
    const save = h('button', { class: 'btn secondary', type: 'button' }, 'Save');
    save.addEventListener('click', () => {
      const n = (el) => (el.value === '' ? null : Math.max(0, Math.round(Number(el.value))));
      change({ prep_min: n(prep), cook_min: n(cook), tags: R.cleanTags(tags.value.split(',')) });
    });
    box.append(
      h('div', { class: 'field' }, h('label', { for: prep.id }, 'Prep minutes'), prep),
      h('div', { class: 'field' }, h('label', { for: cook.id }, 'Cook minutes'), cook),
      h('div', { class: 'field' }, h('label', { for: tags.id }, 'Tags, with commas between'), tags),
      save);
    return box;
  }

  // Cooked it: asks first, with the choice to take what it uses out of the pantry.
  function askCooked(foot, trigger) {
    const d = my.open;
    const take = h('input', { type: 'checkbox', id: 'recipe-take' });
    KH.confirm.inline(foot, trigger, {
      message: `Mark ${num(my.servings)} ${my.servings === 1 ? 'serving' : 'servings'} of ${d.recipe.name} as cooked today?`,
      extra: h('label', { class: 'check', for: take.id }, take, ' Take what it uses out of the pantry'),
      confirmText: 'Cooked it',
      tone: 'primary',
      onConfirm: async () => {
        const res = await api.cooked(d.recipe.id, { servings: my.servings, use_pantry: take.checked });
        d.recipe = res.recipe;
        const used = (res.used || []).length;
        toast(take.checked ? `Saved. ${used} ${used === 1 ? 'thing' : 'things'} taken from the pantry.` : 'Saved.', 'ok');
        await open(d.recipe.id, null, my.servings);
        load();
        if (take.checked && KH.views.kitchen && KH.views.kitchen.loadPantry) KH.views.kitchen.loadPantry();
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

  function startCook(i) {
    my.cook = i;
    keepAwake();
    drawCook();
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
      doneNow ? '✓ Step done' : 'Tick this step off');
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
      if (last) { my.done.add(i); stopCook(); show(my.open); return; }
      goTo(my.cook + 1);
    });
    const leave = h('button', { class: 'link-btn', type: 'button' }, 'See the whole recipe');
    leave.addEventListener('click', () => { stopCook(); show(my.open); });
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

  if (dlg) dlg.addEventListener('close', () => { stopCook(); });

  KH.views = KH.views || {};
  KH.views.recipes = { load, open, timersRunning: () => timers.filter((t) => !t.done).length };
})();
