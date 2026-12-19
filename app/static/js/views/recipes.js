/* Kidney Diet Log — the recipe book (design note 53 step 8, app/recipes.py).

   1. The Recipes card on Kitchen: a search box, flat chips (All, Favourites, I can make, then the tags) and one row per recipe
      with its servings, time, rating, how often it was cooked and how much of it the pantry holds. Open, Add to a day, Edit.
   2. The recipe sheet: favourite and stars, servings with − and + (every amount follows), each food marked Have, Some or Need,
      the steps with a timer button for each time they name, Put what I need on a list, Cooked it, and the details (times, tags).
   3. Cook mode, in the same sheet: one step at a time in big text with its timers, Back and Next, and the screen kept on
      where the browser allows it. Timers keep running when you move between steps; each says when it is done.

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
  const my = { filter: 'all', tag: '', q: '', turn: 0, open: null, servings: null, cook: null };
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
    my.open = d;
    my.servings = d.servings;
    stopCook();
    show(d);
    if (!dlg.open) sheets.open(dlg, trigger);
  }

  function show(d) {
    const r = d.recipe;
    const { body, foot } = frame(r.name);
    const sub = $('.sheet-sub', dlg);
    sub.textContent = [subLine(r), r.last_cooked ? `Last made ${KH.util.fmtDateShort(r.last_cooked)}` : ''].filter(Boolean).join(' · ');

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
    body.append(h('div', { class: 'recipe-top' }, fav, rate));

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
    body.append(h('div', { class: 'recipe-servings-row' }, h('span', {}, 'Servings'), minus, count, plus));

    // ingredients
    body.append(h('h3', { class: 'recipe-h' }, 'Ingredients'));
    const ul = h('ul', { class: 'recipe-ingredients' });
    for (const i of d.ingredients) {
      ul.append(h('li', { class: `recipe-ing ${i.status}` },
        h('span', { class: 'recipe-ing-name' }, i.name),
        h('span', { class: 'recipe-ing-amount' }, i.grams != null ? grams(i.grams) : `${num(i.servings)} × ${i.serving_desc}`),
        h('span', { class: `recipe-ing-status ${i.status}` }, STATUS[i.status] || '')));
    }
    body.append(ul);
    const need = d.ingredients.filter((i) => i.status !== 'have');
    if (need.length) body.append(listPicker(d));

    // steps
    if (d.steps.length) {
      body.append(h('h3', { class: 'recipe-h' }, 'Steps'));
      const ol = h('ol', { class: 'recipe-steps' });
      for (const s of d.steps) ol.append(h('li', {}, h('p', {}, s.text), timerButtons(s.timers)));
      body.append(ol);
    }
    if (d.note) body.append(h('p', { class: 'hint' }, d.note));
    if (d.source_url) body.append(h('p', { class: 'hint' }, 'From ', h('a', { href: d.source_url, rel: 'noopener noreferrer', target: '_blank' }, new URL(d.source_url).hostname)));
    body.append(details(r));
    body.append(timerBar());

    const cookBtn = h('button', { class: 'btn primary', type: 'button' }, 'Cook');
    cookBtn.addEventListener('click', () => startCook(0));
    if (!d.steps.length) cookBtn.hidden = true;
    const cookedBtn = h('button', { class: 'btn secondary', type: 'button' }, 'Cooked it');
    cookedBtn.addEventListener('click', () => askCooked(foot, cookedBtn));
    foot.append(h('div', { class: 'sheet-actions' }, cookBtn, cookedBtn));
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
  }
  function stopCook() { my.cook = null; letSleep(); }
  function drawCook() {
    const d = my.open;
    const i = my.cook;
    const s = d.steps[i];
    const { body, foot } = frame(d.recipe.name);
    $('.sheet-sub', dlg).textContent = `Step ${i + 1} of ${d.steps.length}`;
    body.append(h('p', { class: 'cook-step', id: 'cook-step' }, s.text));
    const tb = timerButtons(s.timers);
    if (tb) body.append(tb);
    body.append(timerBar());
    const back = h('button', { class: 'btn secondary', type: 'button', disabled: i === 0 }, 'Back');
    back.addEventListener('click', () => { my.cook -= 1; drawCook(); });
    const last = i === d.steps.length - 1;
    const next = h('button', { class: 'btn primary', type: 'button' }, last ? 'Done' : 'Next');
    next.addEventListener('click', () => {
      if (last) { stopCook(); show(my.open); return; }
      my.cook += 1;
      drawCook();
    });
    const leave = h('button', { class: 'link-btn', type: 'button' }, 'See the whole recipe');
    leave.addEventListener('click', () => { stopCook(); show(my.open); });
    foot.append(h('div', { class: 'sheet-actions cook-actions' }, back, next), leave);
    drawTimers();
    setTimeout(() => next.focus({ preventScroll: true }), 0);
  }

  if (dlg) dlg.addEventListener('close', () => { stopCook(); });

  KH.views = KH.views || {};
  KH.views.recipes = { load, open, timersRunning: () => timers.filter((t) => !t.done).length };
})();
