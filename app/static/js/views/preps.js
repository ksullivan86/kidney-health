/* Kidney Diet Log — Meal prep (design note 56; app/preps.py): containers made ahead and eaten one at a time.

   The Kitchen's fourth place, #kitchen/prep:
   * "Ready to eat": each prep with how many containers are left and Eat one. "To prep": what is planned to be made, with Start.
     "Used up": Make again.
   * The sheet #sheet-prep, one screen at a time. Pick a recipe, or scan a food, or take one from the pantry, and add more the same
     way (js/views/foodpick.js); how many containers, and for each food "Now" or "On the
     day" (KH.make.forLater guesses: the milk of overnight oats goes in on the day). Then the list of what goes in each container,
     ticked off by hand or weighed: each container goes on the scale once and every food is weighed in turn. Last, where it is kept
     and which days to eat it.
   * Eat one: what to add today, then Log it. That container is logged as eaten, or the one planned for that meal is.

   The page also lists what is cooking with others now (js/views/cook.js) and the batches a pot was saved as.

   How many are left comes from the log, so Eaten, a change or a delete on Today is all it takes. Text only, built with h(). */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, h, clear, request, toast, toastError, state, util, sheets } = KH;
  const { MEAL_LABEL, fmtNum, fmtServings } = KH.rules;
  const page = $('#kx-prep');
  const dlg = $('#sheet-prep');
  if (!page || !dlg || !KH.make) return;
  sheets.setup(dlg);

  const MEALS = ['breakfast', 'lunch', 'dinner', 'snack'];
  const PLACES = [['fridge', 'Fridge'], ['freezer', 'Freezer'], ['cupboard', 'Cupboard']];
  const PLACE = Object.fromEntries(PLACES);
  const MAX_CONTAINERS = 60;
  const MAX_DATES = 31;
  const st = { preps: [], cooks: [], batches: [], meals: [], turn: 0, load: 0 };

  // ---------------------------------------------------------------- helpers
  const make = () => KH.views.make;
  const round1 = (n) => Math.round(n * 10) / 10;
  const grams = (n) => `${round1(n)} g`;
  const btn = (text, cls, onclick, extra = {}) => h('button', { type: 'button', class: `btn ${cls}`, onclick, ...extra }, text);
  const boxes = (n) => `${n} ${n === 1 ? 'container' : 'containers'}`;
  const pics = (name) => make().picture(`img/make/${KH.make.picture(name)}.svg`, '', 'make-row-img');
  const amount = (it, servings = it.servings) => (it.serving_g ? grams(servings * Number(it.serving_g)) : fmtServings(Number(servings)));
  const mealOf = (prep) => st.meals.find((m) => m.id === prep.meal_id) || { id: 0, name: prep.name };
  function numbers(n) {
    return [n.calories_kcal == null ? null : `${fmtNum(n.calories_kcal, 'calories_kcal')} kcal`,
      n.protein_g == null ? null : `${fmtNum(n.protein_g, 'protein_g')} g protein`].filter(Boolean).join(' · ');
  }
  function screen(title, sub, { scale = false } = {}) { // `scale`: keep the kitchen scale from the screen before
    const turn = ++st.turn;
    if (!scale) make().scale.stop();
    $('.sheet-title', dlg).textContent = title;
    const subEl = $('.sheet-sub', dlg);
    subEl.textContent = sub || '';
    subEl.hidden = !sub;
    const body = clear($('.sheet-body', dlg));
    body.scrollTop = 0;
    return { body, foot: clear($('.sheet-foot', dlg)), turn };
  }
  function show(trigger) { if (!dlg.open) sheets.open(dlg, trigger || $('#prep-new'), $('[data-close]', dlg)); } // no field: a phone would open its keyboard
  function choice(name, label, options, value) {
    const seg = h('div', { class: 'segmented meal-seg' }, options.map(([v, text]) => [
      h('input', { type: 'radio', name, id: `${name}-${v}`, value: v, checked: v === value }), h('label', { for: `${name}-${v}` }, text)]));
    return { field: h('fieldset', { class: 'field' }, h('legend', {}, label), seg), value: () => $(`input[name="${name}"]:checked`, dlg).value };
  }
  const mealChoice = (value) => choice('prep-meal', 'Meal', MEALS.map((m) => [m, MEAL_LABEL[m]]), value);
  function stepper(id, label, value, max) {
    const input = h('input', { id, type: 'number', inputmode: 'numeric', min: '1', max: String(max), step: '1', value: String(value) });
    const by = (n) => { input.value = String(Math.min(max, Math.max(1, (parseInt(input.value, 10) || 0) + n))); input.dispatchEvent(new Event('input')); };
    return { input, value: () => { const n = Number(input.value); return Number.isInteger(n) && n >= 1 && n <= max ? n : null; },
      field: h('div', { class: 'field' }, h('label', { for: id }, label), h('div', { class: 'prep-stepper' },
        btn('−', 'secondary', () => by(-1), { 'aria-label': 'One fewer' }), input, btn('+', 'secondary', () => by(1), { 'aria-label': 'One more' }))) };
  }
  function dateField(id, label, value, hint) {
    const input = h('input', { id, type: 'date', value: value || '' });
    return { input, field: h('div', { class: 'field' }, h('label', { for: id }, label), input, hint ? h('span', { class: 'hint' }, hint) : null) };
  }
  const itemsIn = (prep) => prep.items.map((it) => ({ food_id: it.food_id, servings: it.servings, later: it.later }));
  function bodyOf(prep, changes) {
    return { name: prep.name, items: itemsIn(prep), containers: prep.containers, gone: prep.gone, meal: prep.meal, place: prep.place, prep_on: prep.prep_on,
      best_before: prep.best_before, made: prep.made_at != null, ...changes };
  }
  const put = (prep, changes) => request('PUT', `/api/preps/${prep.id}`, bodyOf(prep, changes), { noQueue: true });
  // Runs `work` once per press, and says what went wrong.
  async function press(button, work) {
    if (button.disabled) return;
    button.disabled = true;
    try { await work(); } catch (e) { toastError(e); } finally { button.disabled = false; }
  }
  function logChanged() { state.dayLoadedFor = null; state.trends = null; state.summary = null; }
  async function takeOut(lines) {
    const used = lines.filter((l) => l.grams > 0).map((l) => ({ food_id: l.food_id, grams: round1(l.grams) }));
    if (!used.length) return '';
    try { return await KH.views.pantry.use(used); } catch (e) { return 'The pantry could not be updated.'; }
  }
  // The tick box shows only when the pantry holds one of these foods.
  function pantryTick(ids, turn) {
    const box = h('input', { type: 'checkbox', id: 'prep-take', checked: true });
    const row = h('p', { class: 'make-take', hidden: true }, box, h('label', { for: 'prep-take' }, 'Take it out of the pantry'));
    if (ids.length) KH.views.pantry.matching(ids).then((items) => { if (items && turn === st.turn) row.hidden = false; });
    return { row, on: () => !row.hidden && box.checked };
  }

  // ---------------------------------------------------------------- the page
  async function load() {
    const turn = ++st.load;
    try {
      const get = (path) => request('GET', path, undefined, { noQueue: true });
      const [out, meals, cooks, batches] = await Promise.all([get('/api/preps'), KH.loadMeals().catch(() => []),
        get('/api/cooks').catch(() => ({ cooks: [] })), get('/api/batches').catch(() => ({ batches: [] }))]);
      if (turn !== st.load) return;
      st.preps = out.preps;
      st.meals = meals || [];
      st.cooks = cooks.cooks;
      st.batches = batches.batches.filter((b) => b.left_g > 0);
      draw();
    } catch (e) {
      if (turn !== st.load) return;
      clear($('#prep-body')).append(h('p', { class: 'form-error', role: 'alert' }, 'Your meal prep could not be loaded. Try again.'), btn('Try again', 'secondary', load));
    }
  }

  function dayList(prep) {
    const days = prep.days.filter((d) => d.status === 'planned' && d.date >= util.todayStr())
      .map((d) => { const text = util.fmtDateShort(d.date); return d.date < util.addDays(util.todayStr(), 7) ? text.split(',')[0] : text.split(', ').pop(); });
    return days.length ? `Planned: ${days.slice(0, 4).join(', ')}${days.length > 4 ? ` and ${days.length - 4} more` : ''}` : '';
  }
  // More days on the plan than containers: one was thrown out, or eaten on another day.
  const short = (prep) => (prep.planned > prep.left ? `You planned ${prep.planned} but have ${prep.left} left.` : '');
  function card(prep, action) {
    const ready = prep.made_at != null;
    const sub = ready ? [`${prep.left} of ${prep.containers} left`, PLACE[prep.place], prep.best_before ? `best before ${util.fmtDateShort(prep.best_before)}` : null]
      : [boxes(prep.containers), prep.prep_on ? `prep on ${util.fmtDateShort(prep.prep_on)}` : null];
    const past = ready && prep.left > 0 && prep.best_before && prep.best_before < util.todayStr();
    return h('li', { class: 'prep-card' },
      h('button', { type: 'button', class: 'prep-open', onclick: (e) => { detail(prep); show(e.currentTarget); } },
        make().image(mealOf(prep), 'prep-img'),
        h('span', { class: 'make-row-main' }, h('span', { class: 'prep-name' }, prep.name), h('span', { class: 'make-row-sub' }, sub.filter(Boolean).join(' · ')),
          past ? h('span', { class: 'prep-past' }, 'Past its best before date') : null,
          dayList(prep) ? h('span', { class: 'make-row-sub' }, dayList(prep)) : null,
          short(prep) ? h('span', { class: 'prep-past' }, short(prep)) : null)),
      action);
  }
  function draw() {
    const body = clear($('#prep-body'));
    const ready = st.preps.filter((p) => p.made_at != null && p.left > 0);
    const todo = st.preps.filter((p) => p.made_at == null).sort((a, b) => ((a.prep_on || '9') < (b.prep_on || '9') ? -1 : 1));
    const used = st.preps.filter((p) => p.made_at != null && p.left === 0);
    const open = (go, prep) => (e) => { go(prep); show(e.currentTarget); };
    const pots = (title, list, sub, label, go) => {
      if (list.length) body.append(h('h3', { class: 'make-h' }, title), h('ul', { class: 'prep-list', role: 'list' }, list.map((x) => h('li', { class: 'prep-card' },
        h('span', { class: 'prep-open' }, make().image(st.meals.find((m) => m.id === x.meal_id) || { id: 0, name: x.name }, 'prep-img'),
          h('span', { class: 'make-row-main' }, h('span', { class: 'prep-name' }, x.name), h('span', { class: 'make-row-sub' }, sub(x)))),
        btn(label, 'primary', (e) => go(x, e.currentTarget), { 'aria-label': `${label}: ${x.name}` })))));
    };
    pots('Cooking now', st.cooks, (c) => { const n = c.items.filter((it) => it.added).length; return `${n} of ${c.items.length} in the pot`; }, 'Open', (c, t) => KH.views.cook.open(c, t));
    pots('Batches', st.batches, (b) => `${grams(b.left_g)} left of ${grams(b.total_g)}`, 'Log a bowl', (b, t) => make().openBatch(b, t));
    if (!st.preps.length && !st.cooks.length && !st.batches.length) {
      body.append(h('div', { class: 'empty-state' },
        h('p', {}, 'Make a few meals at once, then grab one each day.'),
        h('p', {}, 'For overnight oats, weigh the oats and powder into five jars now, and add the milk on the day. The app counts what is left and logs each jar when you eat it.')));
      return;
    }
    const section = (title, list, label, cls, go) => {
      if (list.length) body.append(h('h3', { class: 'make-h' }, title), h('ul', { class: 'prep-list', role: 'list' }, list.map((p) => card(p, btn(label, cls, open(go, p))))));
    };
    section('Ready to eat', ready, 'Eat one', 'primary', eat);
    section('To prep', todo, 'Start', 'primary', start);
    section('Used up', used, 'Make again', 'secondary', again);
  }

  // ---------------------------------------------------------------- 1. pick a recipe
  function pick() {
    const { body, foot, turn } = screen('New prep', 'Pick what to make.');
    foot.append(btn('Close', 'secondary', () => dlg.close()));
    const q = h('input', { id: 'prep-q', type: 'search', maxlength: '80', autocomplete: 'off', placeholder: 'Search your recipes, or one food', 'aria-label': 'Search your recipes, or one food' });
    const grid = h('ul', { class: 'make-grid', role: 'list' });
    const one = h('div', { id: 'prep-one', hidden: true });
    const status = h('p', { class: 'muted', role: 'status' }, 'Loading your recipes…');
    const use = (f) => fromFood(f, pick);
    body.append(q, h('div', { class: 'food-pick' }, KH.foodPick.scanButton(use) || '', btn('From my pantry', 'secondary', () => fromPantry(pick, use))), status, grid, one);
    // One food by itself, such as rice for the week.
    let run = 0, timer = null;
    const foods = async () => {
      const mine = ++run;
      const text = q.value.trim();
      let found = [];
      if (text) { try { found = (await request('GET', `/api/foods?${new URLSearchParams({ q: text, limit: '8' })}`, undefined, { noQueue: true })).foods; } catch (e) { /* the recipes still show */ } }
      if (mine !== run || turn !== st.turn) return;
      one.hidden = !found.length;
      clear(one).append(h('h3', { class: 'make-h' }, 'One food by itself'), h('ul', { class: 'list compact-list' }, found.map((f) => h('li', {}, h('button', { type: 'button', class: 'row-btn compact', onclick: () => fromFood(f, pick) },
        h('div', { class: 'row-main' }, h('div', { class: 'row-title' }, f.name), h('div', { class: 'row-sub' }, [f.brand, f.serving_desc].filter(Boolean).join(' · '))))))));
    };
    const fill = () => {
      const want = q.value.trim().toLowerCase();
      const found = st.meals.filter((m) => (m.items || []).some((it) => !it.hidden) && (!want || m.name.toLowerCase().includes(want)));
      clear(grid);
      for (const m of found) {
        grid.append(h('li', {}, h('button', { type: 'button', class: 'make-card', onclick: () => fromMeal(m, pick) }, make().image(m, 'make-card-img'),
          h('span', { class: 'make-card-name' }, m.name), h('span', { class: 'make-card-sub' }, numbers(m.servings_made ? m.per_serving : m.totals)))));
      }
      status.textContent = found.length ? '' : want ? 'No recipe has that name.' : 'You have no recipes yet. Start from a food above, or write a recipe.';
      if (!found.length && !want) grid.append(h('li', {}, btn('New recipe', 'primary', () => { dlg.close(); KH.views.kitchen.go('new'); })));
    };
    q.addEventListener('input', () => { fill(); clearTimeout(timer); timer = setTimeout(foods, 250); });
    KH.loadMeals(true).then((meals) => { if (turn === st.turn) { st.meals = meals; fill(); } }, () => { if (turn === st.turn) status.textContent = 'Your recipes could not be loaded. Try again.'; });
  }

  function fromPantry(back, onFood, sub = 'Pick a food to prep.') {
    const { body, foot } = screen('From my pantry', sub);
    body.append(KH.foodPick.pantryList(onFood));
    foot.append(btn('Back', 'secondary', back));
  }
  // One more food for a prep, by name.
  function search(back, onFood, sub) {
    const { body, foot, turn } = screen('Add a food', sub);
    const q = h('input', { id: 'prep-add-q', type: 'search', maxlength: '80', autocomplete: 'off', placeholder: 'Such as chicken', 'aria-label': 'Search foods' });
    const list = h('ul', { class: 'list compact-list', 'aria-label': 'Foods' });
    const status = h('p', { class: 'muted', role: 'status' }, '');
    body.append(q, status, list);
    foot.append(btn('Back', 'secondary', back));
    let run = 0, timer = null;
    const find = async () => {
      const mine = ++run;
      const text = q.value.trim();
      let found = [];
      if (text) {
        try { found = (await request('GET', `/api/foods?${new URLSearchParams({ q: text, limit: '20' })}`, undefined, { noQueue: true })).foods; } catch (e) {
          if (mine === run) status.textContent = 'The search did not work. Try again.';
          return;
        }
      }
      if (mine !== run || turn !== st.turn) return;
      clear(list).append(...found.map((f) => h('li', {}, h('button', { type: 'button', class: 'row-btn compact', onclick: () => onFood(f) },
        h('div', { class: 'row-main' }, h('div', { class: 'row-title' }, f.name), h('div', { class: 'row-sub' }, [f.brand, f.serving_desc].filter(Boolean).join(' · ')))))));
      status.textContent = found.length || !text ? '' : 'Nothing in your food list has that name.';
      if (text) KH.foodPick.more(list, { q: text, foods: found, live: () => mine === run && turn === st.turn, onFood });
    };
    q.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(find, 250); });
    setTimeout(() => { if (turn === st.turn) q.focus(); }, 50);
  }

  // ---------------------------------------------------------------- 2. how many, and what goes in when
  // One container is one serving of the recipe, or the whole of a meal that does not say how many it makes.
  function fromMeal(meal, back) {
    const items = KH.make.steps(meal).map(({ item }) => {
      const servings = Math.round((item.servings / (meal.servings_made || 1)) * 1000) / 1000;
      return { ...item, servings: Math.max(servings, 0.001), later: KH.make.forLater(meal, item) };
    });
    setup({ name: meal.name, meal_id: meal.id, items, containers: Math.min(Math.round(meal.servings_made || 0) > 1 ? Math.round(meal.servings_made) : 5, MAX_CONTAINERS),
      meal: meal.meal_hint || 'breakfast', place: 'fridge', prep_on: null, best_before: null, gone: 0, made_at: null }, back);
  }
  const itemOf = (f) => ({ food_id: f.id, food_name: f.name, serving_g: f.serving_g, servings: 1, later: false });
  // A prep made up of foods is named after them until the person gives it a name.
  const nameOf = (items) => items.map((it) => it.food_name.split(',')[0].trim()).join(', ').slice(0, 120);
  function fromFood(f, back) {
    const items = [itemOf(f)];
    setup({ name: nameOf(items), meal_id: null, items, containers: 5, meal: 'dinner',
      place: 'fridge', prep_on: null, best_before: null, gone: 0, made_at: null }, back);
  }
  function again(prep) { setup({ ...prep, id: undefined, containers: prep.containers, gone: 0, made_at: null, prep_on: null, best_before: null }, null); }

  function setup(prep, back) {
    const old = prep.id != null;
    const { body, foot } = screen(prep.name, old ? 'Change this prep.' : 'How many, and what goes in now?');
    const many = stepper('prep-containers', 'How many containers', prep.containers, MAX_CONTAINERS);
    const later = prep.items.map((it) => !!it.later);
    const inputs = [];
    const list = h('ul', { class: 'make-list' });
    prep.items.forEach((it, i) => {
      const byWeight = !!it.serving_g;
      const input = h('input', { type: 'number', inputmode: 'decimal', min: '0', step: byWeight ? '0.1' : '0.25', id: `prep-amount-${i}`,
        value: String(byWeight ? round1(it.servings * it.serving_g) : it.servings), 'aria-label': `${it.food_name}, ${byWeight ? 'grams' : 'servings'} in each container` });
      inputs.push(input);
      const now = h('button', { type: 'button', class: 'seg' }, 'Now');
      const day = h('button', { type: 'button', class: 'seg' }, 'On the day');
      const mark = () => { now.setAttribute('aria-pressed', String(!later[i])); day.setAttribute('aria-pressed', String(later[i])); };
      now.addEventListener('click', () => { later[i] = false; mark(); });
      day.addEventListener('click', () => { later[i] = true; mark(); });
      mark();
      list.append(h('li', { class: 'make-row prep-food' }, pics(it.food_name),
        h('span', { class: 'make-row-main' }, h('span', { class: 'make-row-name' }, it.food_name),
          h('span', { class: 'prep-food-row' }, h('span', { class: 'prep-amount' }, input, byWeight ? 'g' : 'servings'),
            h('span', { class: 'segmented small-seg', role: 'group', 'aria-label': `When ${it.food_name} goes in` }, now, day)))));
    });
    const on = dateField('prep-on', 'Prep day', prep.prep_on, 'Only if you are saving it for later.');
    // Made of foods, not from a recipe: it can be named.
    const nameIn = prep.meal_id == null ? h('input', { id: 'prep-name', type: 'text', maxlength: '120', autocomplete: 'off', value: prep.name }) : null;
    if (nameIn) body.append(h('div', { class: 'field' }, h('label', { for: 'prep-name' }, 'Name'), nameIn));
    // Another food: what is on the screen is kept as it is, and the food joins the list.
    const amountAt = (i) => {
      const it = prep.items[i];
      if (inputs[i].value === inputs[i].getAttribute('value')) return it.servings;
      const v = Number(inputs[i].value);
      const servings = it.serving_g ? KH.make.servingsFor(v, it) : Math.round(v * 1000) / 1000;
      return servings > 0 && servings <= 1000 ? servings : it.servings;
    };
    const asShown = () => ({ ...prep, name: (nameIn && nameIn.value.trim()) || prep.name, containers: many.value() || prep.containers,
      ...(prep.made_at == null ? { prep_on: on.input.value || null } : {}), items: prep.items.map((it, i) => ({ ...it, servings: amountAt(i), later: later[i] })) });
    const more = (f) => {
      const now = asShown();
      if (now.items.some((it) => it.food_id === f.id)) { toast(`${f.name} is already in it.`); setup(now, back); return; }
      const items = [...now.items, itemOf(f)];
      setup({ ...now, items, name: nameIn && now.name === nameOf(now.items) ? nameOf(items) : now.name }, back);
    };
    const go = (to, sub) => () => { const now = asShown(); to(() => setup(now, back), more, sub); };
    body.append(many.field, h('h3', { class: 'make-h' }, 'In each container'), list,
      h('div', { class: 'food-pick' }, btn('Add a food', 'secondary', go(search, 'It goes in each container.'), { id: 'prep-more' }), KH.foodPick.scanButton(more) || '',
        btn('From my pantry', 'secondary', go(fromPantry, 'It goes in each container.'))));
    if (prep.made_at == null) body.append(on.field);
    // What the screen says now, or null after pointing at what is wrong. A food set to 0 is left out.
    const read = () => {
      const containers = many.value();
      if (containers == null) { many.input.focus(); toast(`Choose from 1 to ${MAX_CONTAINERS} containers.`, 'error'); return null; }
      const items = [];
      for (const [i, it] of prep.items.entries()) {
        const v = Number(inputs[i].value);
        const servings = it.serving_g ? KH.make.servingsFor(v, it) : Math.round(v * 1000) / 1000;
        if (!(v >= 0) || servings == null || servings > 1000) { inputs[i].focus(); toast(`Check the amount of ${it.food_name}.`, 'error'); return null; }
        // An amount that was not touched keeps its exact value.
        const same = inputs[i].value === inputs[i].defaultValue || inputs[i].value === inputs[i].getAttribute('value');
        if (servings > 0) items.push({ food_id: it.food_id, servings: same ? it.servings : servings, later: later[i] });
      }
      if (!items.length) { toast('Put at least one food in.', 'error'); return null; }
      return { items, containers, prep_on: on.input.value || null, ...(nameIn ? { name: nameIn.value.trim() || prep.name } : {}) };
    };
    const save = async () => {
      const got = read();
      if (!got) return null;
      const saved = old ? await put(prep, got)
        : await request('POST', '/api/preps', { name: prep.name, meal_id: prep.meal_id, meal: prep.meal, place: prep.place, ...got }, { noQueue: true });
      load();
      return saved;
    };
    if (back) foot.append(btn('Back', 'secondary', back));
    foot.append(btn(old ? 'Save' : 'Save for later', old && prep.made_at != null ? 'primary' : 'secondary', (e) => press(e.currentTarget, async () => {
      const saved = await save();
      if (saved) { dlg.close(); toast(old ? 'Saved.' : `${saved.name} is under To prep.`, 'ok'); }
    })));
    if (prep.made_at == null) foot.append(btn('Prep now', 'primary', (e) => press(e.currentTarget, async () => { const saved = await save(); if (saved) start(saved); })));
  }

  // ---------------------------------------------------------------- 3. fill the containers
  function start(prep) {
    const now = prep.items.filter((it) => !it.later);
    if (!now.length) { finish(prep, null); return; }
    const { body, foot, turn } = screen(prep.name, `Set out ${boxes(prep.containers)}. Put this in each one.`);
    const list = h('ul', { class: 'make-list' });
    now.forEach((it, i) => {
      const tick = h('input', { type: 'checkbox', id: `prep-tick-${i}` });
      list.append(h('li', {}, h('label', { class: 'make-row prep-tick', for: tick.id }, tick, pics(it.food_name),
        h('span', { class: 'make-row-main' }, h('span', { class: 'make-row-name' }, it.food_name),
          h('span', { class: 'make-row-sub' }, prep.containers > 1 ? `${amount(it)} in each · ${amount(it, it.servings * prep.containers)} in all` : amount(it))))));
    });
    const scaleRow = h('div', {});
    body.append(scaleRow, list);
    const later = prep.items.filter((it) => it.later);
    if (later.length) body.append(h('p', { class: 'muted' }, `Add on the day: ${later.map((it) => it.food_name).join(', ')}.`));
    if (prep.meal_id != null) body.append(h('p', {}, btn('Put what I need on a list', 'secondary', (e) => press(e.currentTarget, () => toList(prep)))));
    foot.append(btn('Close', 'secondary', () => dlg.close()), btn('They are ready', 'primary', () => finish(prep, null)));
    make().scale.check().then((ok) => {
      if (!ok || turn !== st.turn || !now.some((it) => it.serving_g)) return;
      scaleRow.append(btn('Weigh each container', 'primary', () => weighAll(prep, now)));
    });
  }
  async function toList(prep) {
    const { lists } = await request('GET', '/api/shopping-lists', undefined, { noQueue: true });
    const last = localStorage.getItem('kh.shoppingList');
    const list = lists.find((l) => String(l.id) === last) || lists[0];
    if (!list) { toast('Make a shopping list first, under Shopping.', 'error'); return; }
    const res = await request('POST', `/api/recipes/${prep.meal_id}/to-list`, { list_id: list.id, servings: prep.containers });
    const n = res.added + res.merged;
    toast(n ? `${n} ${n === 1 ? 'thing' : 'things'} put on ${list.name}.` : 'The pantry has it all already.', 'ok');
    KH.views.kitchen.loadLists();
  }

  // Each container goes on the scale once. The scale is set to zero between foods, so each is weighed alone.
  function weighAll(prep, now) {
    const foods = now.filter((it) => it.serving_g);
    const queue = [];
    for (let c = 1; c <= prep.containers; c += 1) foods.forEach((it, i) => queue.push({ it, target: round1(it.servings * it.serving_g), first: i === 0, where: `Container ${c} of ${prep.containers}` }));
    weigh(queue, () => start(prep), (got) => {
      // One container then holds the average of what was weighed.
      const servings = new Map(foods.map((it, i) => {
        const sum = got.filter((_, n) => n % foods.length === i).reduce((a, b) => a + b, 0);
        return [it, KH.make.servingsFor(sum / prep.containers, it)];
      }));
      finish(prep, prep.items.map((it) => ({ food_id: it.food_id, later: it.later, servings: servings.has(it) ? servings.get(it) : it.servings })).filter((it) => it.servings > 0));
    });
  }

  // Weighs a queue of { it, target, first, where } one after another; `first` asks for a new container. done(grams[]).
  async function weigh(queue, back, done) {
    const scale = make().scale;
    const got = [];
    const step = async (at) => {
      const { it, target, first, where } = queue[at];
      const { body, foot, turn } = screen(it.food_name, where, { scale: true });
      const input = h('input', { id: 'prep-weighed', type: 'number', inputmode: 'decimal', min: '0', step: '0.1', value: String(got[at] ?? target) });
      const weightEl = h('div', { class: 'scale-weight', 'aria-hidden': 'true' }, '– g');
      const statusEl = h('p', { class: 'scale-status', role: 'status', 'aria-live': 'polite' }, 'Connecting to the scale…');
      let zeroed = !first;
      let empty = false; // the scale has read 0 since: only then is a weight this food's
      const zero = btn('Zero', first ? 'primary' : 'secondary', async () => { await scale.tare(); zeroed = true; empty = false; zero.className = 'btn secondary'; statusEl.textContent = `Now add the ${it.food_name.toLowerCase()}.`; });
      body.append(h('div', { class: 'make-progress', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': String(queue.length), 'aria-valuenow': String(at + 1), 'aria-label': 'Steps done' },
        h('span', { class: 'make-progress-bar', style: `width: ${Math.round(((at + 1) / queue.length) * 100)}%` })),
      make().picture(`img/make/${KH.make.picture(it.food_name)}.svg`, '', 'make-step-img'),
      first ? h('p', { class: 'make-plan' }, 'Put the container on the scale and tap ', h('strong', {}, 'Zero'), '.') : '',
      h('p', { class: 'make-plan' }, 'Add ', h('strong', {}, grams(target))),
      h('div', { class: 'scale-panel make-scale' }, weightEl, statusEl, h('div', { class: 'scale-actions' }, zero)),
      h('div', { class: 'field make-amount' }, h('label', { for: 'prep-weighed' }, 'Grams put in'), input));
      const next = async (g) => {
        got[at] = g;
        if (at === queue.length - 1) { scale.stop(); done(got); } else await step(at + 1);
      };
      foot.append(btn('Back', 'secondary', () => (at ? step(at - 1) : back())), btn('Skip', 'secondary', () => next(0)),
        btn(at === queue.length - 1 ? 'Finish' : 'Next', 'primary', () => {
          const g = Number(input.value);
          if (input.value === '' || !(g >= 0)) { input.focus(); toast('Enter the grams you put in.', 'error'); return; }
          next(g);
        }));
      let last = null;
      const read = (r) => {
        if (turn !== st.turn) return;
        if (!r.live) { weightEl.textContent = '– g'; statusEl.textContent = r.available ? r.text : 'The scale could not be found. Type the amount instead.'; return; }
        weightEl.textContent = r.grams == null ? '– g' : `${r.grams.toFixed(1)} g`;
        if (!zeroed) { statusEl.textContent = 'Tap Zero with the empty container on the scale.'; return; } // the container's own weight is never filled in
        if (r.grams == null) { statusEl.textContent = 'Waiting for a reading…'; return; }
        if (!r.steady) { statusEl.textContent = 'Hold still…'; return; }
        if (!KH.scaleEngine.fillable(r.grams)) { empty = true; statusEl.textContent = `Add the ${it.food_name.toLowerCase()}.`; return; }
        if (!empty) return;
        if (last == null || Math.abs(last - r.grams) >= 0.05) { last = r.grams; input.value = String(r.grams); }
        statusEl.textContent = `${r.grams.toFixed(1)} g. Tap ${at === queue.length - 1 ? 'Finish' : 'Next'} when it is all in.`;
      };
      await scale.start(read);
      if (!first && turn === st.turn) await scale.tare(); // the next food is weighed alone, in the same container
      if (!dlg.open) scale.stop();
    };
    await step(0);
  }

  // ---------------------------------------------------------------- 4. where it is kept, and which days
  function planFields(prep, free) {
    const tomorrow = util.addDays(util.todayStr(), 1);
    const from = dateField('prep-from', 'Starting', tomorrow);
    const days = stepper('prep-days', 'How many days', Math.min(free, MAX_DATES), Math.min(free, MAX_DATES));
    const which = mealChoice(prep.meal);
    return { nodes: [from.field, days.field, which.field],
      meal: which.value,
      dates: () => {
        const n = days.value();
        if (!from.input.value) { from.input.focus(); toast('Pick the first day.', 'error'); return null; }
        if (n == null) { days.input.focus(); toast(`Choose from 1 to ${Math.min(free, MAX_DATES)} days.`, 'error'); return null; }
        return Array.from({ length: n }, (_, i) => util.addDays(from.input.value, i));
      } };
  }
  const planned = (prep, dates, meal) => request('POST', `/api/preps/${prep.id}/plan`, { dates, meal }, { noQueue: true });

  function finish(prep, items) {
    const { body, foot, turn } = screen('Ready', `${boxes(prep.containers)} of ${prep.name}`);
    const where = choice('prep-place', 'Kept in', PLACES, prep.place);
    const before = dateField('prep-before', 'Best before', prep.best_before, 'Optional. The app shows when it has passed.');
    const free = Math.max(prep.left - prep.planned, 0);
    const on = h('input', { type: 'checkbox', id: 'prep-plan-on', checked: free > 0 });
    const plan = planFields(prep, Math.max(free, 1));
    const box = h('div', { class: 'prep-plan' }, plan.nodes);
    on.addEventListener('change', () => { box.hidden = !on.checked; });
    box.hidden = !on.checked;
    const filled = (items || prep.items).filter((it) => !it.later);
    const gramsOf = new Map(prep.items.map((it) => [it.food_id, Number(it.serving_g) || 0]));
    const lines = filled.map((it) => ({ food_id: it.food_id, grams: it.servings * gramsOf.get(it.food_id) * prep.containers }));
    const take = pantryTick(lines.filter((l) => l.grams > 0).map((l) => l.food_id), turn);
    body.append(where.field, before.field);
    if (free > 0) body.append(h('p', { class: 'make-take' }, on, h('label', { for: 'prep-plan-on' }, 'Put one a day on my plan')), box);
    body.append(take.row);
    foot.append(btn('Back', 'secondary', () => start(prep)), btn('Done', 'primary', (e) => press(e.currentTarget, async () => {
      const dates = free > 0 && on.checked ? plan.dates() : [];
      if (!dates) return;
      const meal = dates.length ? plan.meal() : prep.meal;
      const saved = await put(prep, { made: true, place: where.value(), best_before: before.input.value || null, meal, ...(items ? { items } : {}) });
      const said = [`${boxes(saved.containers)} ready.`];
      // It is saved from here on: what fails below is said, and the sheet closes so nothing is done twice.
      if (take.on()) said.push(await takeOut(lines));
      if (dates.length) {
        try { await planned(saved, dates, meal); logChanged(); said.push(`Planned for ${dates.length} ${dates.length === 1 ? 'day' : 'days'}.`); } catch (err) { said.push('The days could not be planned.'); }
      }
      dlg.close();
      toast(said.filter(Boolean).join(' '), 'ok');
      load();
    })));
  }

  // ---------------------------------------------------------------- 5. eat one
  function eat(prep, weighed = null) {
    const today = util.todayStr();
    const { body, foot, turn } = screen(prep.name, numbers(prep.totals));
    const later = prep.items.filter((it) => it.later);
    const inputs = new Map();
    if (later.length) {
      const list = h('ul', { class: 'make-list' });
      later.forEach((it, i) => {
        const byWeight = !!it.serving_g;
        const start0 = byWeight ? round1(it.servings * it.serving_g) : it.servings;
        const input = h('input', { type: 'number', inputmode: 'decimal', min: '0', step: byWeight ? '0.1' : '0.25', id: `prep-add-${i}`, value: String(weighed && weighed.has(it.food_id) ? weighed.get(it.food_id) : start0),
          'aria-label': `${it.food_name}, ${byWeight ? 'grams' : 'servings'}` });
        inputs.set(it, { input, start: start0 });
        list.append(h('li', { class: 'make-row' }, pics(it.food_name), h('span', { class: 'make-row-main' }, h('span', { class: 'make-row-name' }, it.food_name)),
          h('span', { class: 'prep-amount' }, input, byWeight ? 'g' : 'servings')));
      });
      const scaleRow = h('div', {});
      body.append(h('h3', { class: 'make-h' }, 'Add now'), list, scaleRow);
      const foods = later.filter((it) => it.serving_g);
      make().scale.check().then((ok) => {
        if (!ok || turn !== st.turn || !foods.length) return;
        scaleRow.append(btn('Weigh it', 'secondary', () => weigh(foods.map((it, i) => ({ it, target: round1(it.servings * it.serving_g), first: i === 0, where: prep.name })),
          () => eat(prep), (got) => eat(prep, new Map(foods.map((it, i) => [it.food_id, got[i]]))))));
      });
    }
    const due = prep.days.find((d) => d.date === today && d.status === 'planned');
    const which = mealChoice(due ? due.meal : util.defaultMealForNow());
    const take = pantryTick(later.map((it) => it.food_id), turn);
    body.append(which.field, take.row, h('p', { class: 'muted' }, 'It is logged as eaten today.'));
    foot.append(btn('Close', 'secondary', () => dlg.close()), btn('Log it', 'primary', (e) => press(e.currentTarget, async () => {
      let changed = false;
      const lines = [];
      const amounts = [];
      for (const it of prep.items) {
        const row = inputs.get(it);
        if (!row) { amounts.push(it.servings); continue; }
        const v = Number(row.input.value);
        const servings = v === row.start ? it.servings : it.serving_g ? KH.make.servingsFor(v, it) : v;
        if (row.input.value === '' || !(v >= 0) || servings > 1000) { row.input.focus(); toast(`Check the amount of ${it.food_name}.`, 'error'); return; }
        if (servings !== it.servings) changed = true;
        amounts.push(servings || null);
        lines.push({ food_id: it.food_id, grams: it.serving_g ? servings * it.serving_g : 0 });
      }
      const meal = which.value();
      const res = await request('POST', `/api/preps/${prep.id}/eat`, { date: today, meal, ...(changed ? { amounts } : {}) }, { noQueue: true });
      const note = take.on() ? await takeOut(lines) : '';
      dlg.close();
      logChanged();
      toast([`Logged ${prep.name} for ${MEAL_LABEL[meal].toLowerCase()}. ${res.prep.left} left.`, note].filter(Boolean).join(' '), 'ok');
      load();
    })));
  }

  // Labels to print and stick on, one for each container that is left. The iPhone app cannot print a page.
  function printLabels(prep) {
    const late = prep.items.filter((it) => it.later).map((it) => `${it.food_name} (${amount(it)})`);
    const label = () => h('li', {}, h('strong', {}, prep.name), h('span', {}, `Made ${util.fmtDateShort(prep.made_at.slice(0, 10))}`),
      prep.best_before ? h('span', {}, `Best before ${util.fmtDateShort(prep.best_before)}`) : null, late.length ? h('span', {}, `Add on the day: ${late.join(', ')}`) : null);
    const sheet = h('ul', { id: 'prep-labels' }, Array.from({ length: prep.left }, label));
    document.body.append(sheet);
    document.body.classList.add('printing-labels');
    const done = () => { sheet.remove(); document.body.classList.remove('printing-labels'); };
    window.addEventListener('afterprint', done, { once: true });
    window.print();
  }

  // ---------------------------------------------------------------- one prep
  function detail(prep) {
    const ready = prep.made_at != null;
    const free = Math.max(prep.left - prep.planned, 0);
    const { body, foot } = screen(prep.name, ready ? `${prep.left} of ${prep.containers} left` : `${boxes(prep.containers)} to prep`);
    if (numbers(prep.totals)) body.append(h('p', { class: 'make-total' }, `One container: ${numbers(prep.totals)}`));
    const facts = [ready ? `${PLACE[prep.place]}.` : null, prep.best_before ? `Best before ${util.fmtDateShort(prep.best_before)}.` : null, dayList(prep) ? `${dayList(prep)}.` : null, short(prep)].filter(Boolean);
    if (facts.length) body.append(h('p', {}, facts.join(' ')));
    const foods = (title, items) => (items.length ? [h('h3', { class: 'make-h' }, title), h('ul', { class: 'make-list' }, items.map((it) => h('li', { class: 'make-row' }, pics(it.food_name),
      h('span', { class: 'make-row-main' }, h('span', { class: 'make-row-name' }, it.food_name), h('span', { class: 'make-row-sub' }, amount(it))))))] : []);
    body.append(...foods('In each container', prep.items.filter((it) => !it.later)), ...foods('Add on the day', prep.items.filter((it) => it.later)));
    const tools = h('div', { class: 'make-photo-row' });
    if (free > 0) tools.append(btn('Put on my plan', 'secondary', () => planScreen(prep, free)));
    tools.append(btn('Change', 'secondary', () => setup(prep, () => detail(prep))));
    if (ready && prep.left > 0) {
      if (!KH.flags.DEVICE) tools.append(btn('Print labels', 'secondary', () => printLabels(prep)));
      const out = btn('Throw one out', 'secondary', (e) => KH.confirm.inline(e.currentTarget.parentElement, e.currentTarget, { message: 'Take one container off without logging it?', confirmText: 'Throw one out',
        onConfirm: async () => { try { const saved = await put(prep, { gone: prep.gone + 1 }); load(); detail(saved); } catch (err) { toastError(err); } return true; } }));
      tools.append(out);
    }
    const remove = btn('Remove', 'link-btn', (e) => KH.confirm.inline(e.currentTarget.parentElement, e.currentTarget, { message: `Remove ${prep.name}? What you logged or planned from it stays.`, confirmText: 'Remove',
      onConfirm: async () => {
        try { await request('DELETE', `/api/preps/${prep.id}`, undefined, { noQueue: true }); dlg.close(); toast(`Removed ${prep.name}.`, 'ok'); load(); } catch (err) { toastError(err); }
        return true;
      } }));
    tools.append(remove);
    body.append(tools);
    foot.append(btn('Close', 'secondary', () => dlg.close()));
    if (!ready) foot.append(btn('Start', 'primary', () => start(prep)));
    else foot.append(prep.left > 0 ? btn('Eat one', 'primary', () => eat(prep)) : btn('Make again', 'primary', () => again(prep)));
  }
  function planScreen(prep, free) {
    const { body, foot } = screen('Put on my plan', `One ${prep.name} a day. ${free} not planned yet.`);
    const plan = planFields(prep, free);
    body.append(...plan.nodes);
    foot.append(btn('Back', 'secondary', () => detail(prep)), btn('Add to my plan', 'primary', (e) => press(e.currentTarget, async () => {
      const dates = plan.dates();
      if (!dates) return;
      await planned(prep, dates, plan.meal());
      logChanged();
      dlg.close();
      toast(`Planned for ${dates.length} ${dates.length === 1 ? 'day' : 'days'}.`, 'ok');
      load();
    })));
  }

  $('#prep-new').addEventListener('click', (e) => { pick(); show(e.currentTarget); });
  dlg.addEventListener('close', () => { ++st.turn; make().scale.stop(); });

  // From a recipe's page: straight to how many.
  async function fromRecipe(id, trigger) {
    try {
      const meals = await KH.loadMeals();
      const meal = meals.find((m) => m.id === Number(id));
      if (!meal) return;
      st.meals = meals;
      fromMeal(meal, null);
      show(trigger);
    } catch (e) { toastError(e); }
  }
  KH.views = KH.views || {};
  KH.views.preps = { load, fromRecipe };
})();
