/* Kidney Diet Log — Cook together (design note 57; app/cooks.py): one pot that several people fill from their own devices.

   Opened from Kitchen → Prep ("Cook together", or a pot under "Cooking now") and from a recipe's page. One sheet, #sheet-cook:
   * Start: a recipe, or an empty pot with a name.
   * The pot: what is still to add, what is in and who put it there. While it is open it is read again every POLL_MS, so what the
     others add shows by itself. "Add" weighs or types one food; "Add something else" finds a food that is not on the list.
   * Everything is in: water and the rest, then the pot becomes a batch (js/views/make.js shows it) that bowls are logged from.

   Nothing is logged here. Text only, built with h(). */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, h, clear, request, toast, toastError, sheets } = KH;
  const { fmtServings } = KH.rules;
  const dlg = $('#sheet-cook');
  if (!dlg || !KH.make) return;
  sheets.setup(dlg);

  const POLL_MS = KH.flags && KH.flags.DEVICE ? 10000 : 3000; // the iPhone app shares 600 requests an hour with its sync
  const st = { turn: 0, timer: null };

  const make = () => KH.views.make;
  const round1 = (n) => Math.round(n * 10) / 10;
  const grams = (n) => `${round1(n)} g`;
  const btn = (text, cls, onclick, extra = {}) => h('button', { type: 'button', class: `btn ${cls}`, onclick, ...extra }, text);
  const pic = (name) => make().picture(`img/make/${KH.make.picture(name)}.svg`, '', 'make-row-img');
  const weight = (it) => (it.serving_g ? Number(it.servings) * Number(it.serving_g) : null);
  const amount = (it) => (weight(it) != null ? grams(weight(it)) : fmtServings(Number(it.servings)));
  const url = (cook, tail = '') => `/api/cooks/${cook.id}${tail}`;
  const ask = (method, path, body) => request(method, path, body, { noQueue: true });

  function screen(title, sub) {
    const turn = ++st.turn;
    make().scale.stop();
    if (st.timer) { clearTimeout(st.timer); st.timer = null; }
    $('.sheet-title', dlg).textContent = title;
    const subEl = $('.sheet-sub', dlg);
    subEl.textContent = sub || '';
    subEl.hidden = !sub;
    const body = clear($('.sheet-body', dlg));
    body.scrollTop = 0;
    return { body, foot: clear($('.sheet-foot', dlg)), turn };
  }
  function show(trigger) { if (!dlg.open) sheets.open(dlg, trigger || $('#cook-new'), $('[data-close]', dlg)); }
  async function press(button, work) {
    if (button.disabled) return;
    button.disabled = true;
    try { await work(); } catch (e) { toastError(e); } finally { button.disabled = false; }
  }

  // ---------------------------------------------------------------- 1. start
  function start(trigger) {
    const { body, foot, turn } = screen('Cook together', 'Start a pot. Everyone in your household can add to it from their own phone.');
    const name = h('input', { id: 'cook-name', type: 'text', maxlength: '120', autocomplete: 'off', placeholder: 'Such as chicken soup' });
    const empty = btn('Start an empty pot', 'primary', (e) => press(e.currentTarget, async () => {
      if (!name.value.trim()) { name.focus(); toast('Give the pot a name.', 'error'); return; }
      open(await ask('POST', '/api/cooks', { name: name.value.trim() }));
    }));
    const alone = h('p', { class: 'muted', hidden: true }, 'You are not in a household, so only you can add for now. To cook with others, join or start one in Settings → Household.');
    const grid = h('ul', { class: 'make-grid', role: 'list' });
    const recipes = h('div', { hidden: true }, h('h3', { class: 'make-h' }, 'Or start from a recipe'), grid);
    body.append(alone, h('div', { class: 'field' }, h('label', { for: 'cook-name' }, 'What are you making?'), h('div', { class: 'cook-start' }, name, empty)), recipes);
    foot.append(btn('Close', 'secondary', () => dlg.close()));
    show(trigger);
    ask('GET', '/api/cooks').then((r) => { if (turn === st.turn) alone.hidden = r.shared; }, () => {});
    KH.loadMeals().then((meals) => {
      if (turn !== st.turn) return;
      for (const m of meals.filter((x) => (x.items || []).some((it) => !it.hidden))) {
        grid.append(h('li', {}, h('button', { type: 'button', class: 'make-card', onclick: (e) => press(e.currentTarget, () => fromMeal(m)) }, make().image(m, 'make-card-img'),
          h('span', { class: 'make-card-name' }, m.name), h('span', { class: 'make-card-sub' }, `${m.items.length} ${m.items.length === 1 ? 'ingredient' : 'ingredients'}`))));
      }
      recipes.hidden = !grid.children.length;
    }, () => {});
  }
  async function fromMeal(meal) { open(await ask('POST', '/api/cooks', { name: meal.name, meal_id: meal.id })); }

  // ---------------------------------------------------------------- 2. the pot
  function open(cook, trigger) {
    const { body, foot, turn } = screen(cook.name, '');
    const live = h('div', { 'aria-live': 'polite' });
    body.append(live);
    let shown = null;
    const draw = (next) => {
      cook = next;
      const key = JSON.stringify([next.updated_at, next.items]);
      if (key === shown) return;
      shown = key;
      const todo = next.items.filter((it) => !it.added);
      const added = next.items.filter((it) => it.added);
      const focused = live.contains(document.activeElement) ? document.activeElement.getAttribute('aria-label') || document.activeElement.id : null;
      const total = added.reduce((a, it) => a + (weight(it) || 0), 0);
      $('.sheet-sub', dlg).textContent = added.length ? `${grams(total)} in the pot` : 'Nothing is in the pot yet';
      $('.sheet-sub', dlg).hidden = false;
      const row = (it, side) => h('li', { class: 'make-row cook-row' }, pic(it.food_name),
        h('span', { class: 'make-row-main' }, h('span', { class: 'make-row-name' }, it.food_name),
          h('span', { class: 'make-row-sub' }, it.added ? `${amount(it)}${it.by ? ` · ${it.by === 'You' ? 'You' : it.by} added it` : ''}` : amount(it))), side);
      clear(live).append(...[
        todo.length ? h('h3', { class: 'make-h' }, 'Still to add') : null,
        todo.length ? h('ul', { class: 'make-list' }, todo.map((it) => row(it, btn('Add', 'primary', () => put(cook, it), { 'aria-label': `Add ${it.food_name}` })))) : null,
        h('p', {}, btn('Add something else', 'secondary', () => find(cook), { id: 'cook-more' })),
        added.length ? h('h3', { class: 'make-h' }, 'In the pot') : null,
        added.length ? h('ul', { class: 'make-list' }, added.map((it) => row(it, btn('Change', 'secondary', () => put(cook, it), { 'aria-label': `Change ${it.food_name}` })))) : null,
      ].filter(Boolean));
      done.disabled = !added.length;
      if (focused) { const el = [...live.querySelectorAll('button')].find((b) => (b.getAttribute('aria-label') || b.id) === focused); if (el) el.focus(); }
    };
    const done = btn('Everything is in', 'primary', () => finish(cook));
    const remove = h('div', { class: 'make-photo-row' });
    remove.append(btn('Remove this pot', 'link-btn', (e) => KH.confirm.inline(remove, e.currentTarget, { message: `Remove ${cook.name} for everyone? Nothing was logged.`, confirmText: 'Remove pot',
      onConfirm: async () => { await ask('DELETE', url(cook)); dlg.close(); return true; } })));
    body.append(remove);
    foot.append(btn('Close', 'secondary', () => dlg.close()), done);
    draw(cook);
    show(trigger);
    // What the others add. A pot someone finished or removed closes here too.
    const poll = async () => {
      st.timer = null;
      if (turn !== st.turn || !dlg.open) return;
      if (document.visibilityState !== 'hidden') {
        try { const next = await ask('GET', url(cook)); if (turn === st.turn) draw(next); } catch (e) {
          if (turn !== st.turn) return;
          if (e && e.status === 404) { dlg.close(); toast(`${cook.name} is finished. Look under Batches.`, 'ok'); return; }
        }
      }
      if (turn === st.turn && dlg.open) st.timer = setTimeout(poll, POLL_MS);
    };
    st.timer = setTimeout(poll, POLL_MS);
  }

  // ---------------------------------------------------------------- 3. one food: weigh or type it
  function put(cook, it) {
    const isNew = it.id == null; // found by search, not on the list yet
    const { body, foot, turn } = screen(it.food_name, cook.name);
    const byWeight = !!it.serving_g;
    const start0 = byWeight ? round1(weight(it)) : Number(it.servings);
    const input = h('input', { id: 'cook-amount', type: 'number', inputmode: 'decimal', min: '0', step: byWeight ? '0.1' : '0.25', value: isNew && byWeight ? '' : String(start0) });
    const scaleBox = h('div', {});
    body.append(make().picture(`img/make/${KH.make.picture(it.food_name)}.svg`, '', 'make-step-img'),
      isNew || it.added ? '' : h('p', { class: 'make-plan' }, 'The recipe says ', h('strong', {}, amount(it))), scaleBox,
      h('div', { class: 'field make-amount' }, h('label', { for: 'cook-amount' }, byWeight ? 'Grams put in' : 'Servings put in'), input));
    if (it.added) {
      const box = h('div', { class: 'make-photo-row' });
      box.append(btn('Take it out', 'link-btn', (e) => KH.confirm.inline(box, e.currentTarget, { message: `Take ${it.food_name} out of the pot?`, confirmText: 'Take it out',
        onConfirm: async () => { open(await ask('DELETE', url(cook, `/items/${it.id}`))); return true; } })));
      body.append(box);
    }
    foot.append(btn('Back', 'secondary', () => open(cook)), btn(it.added ? 'Save' : 'It is in', 'primary', (e) => press(e.currentTarget, async () => {
      const v = Number(input.value);
      const servings = input.value === '' ? null : v === start0 && !isNew ? Number(it.servings) : byWeight ? KH.make.servingsFor(v, it) : Math.round(v * 1000) / 1000;
      if (!(servings > 0) || servings > 1000) { input.focus(); toast('Enter the amount you put in.', 'error'); return; }
      try {
        open(isNew ? await ask('POST', url(cook, '/items'), { food_id: it.food_id, servings })
          : await ask('PUT', url(cook, `/items/${it.id}`), it.added ? { servings } : { servings, adding: true }));
      } catch (err) {
        if (!err || (err.status !== 409 && err.status !== 404)) throw err;
        toastError(err); // someone was first, or the pot is finished
        try { open(await ask('GET', url(cook))); } catch (gone) { dlg.close(); }
      }
    })));
    if (byWeight && !it.added) weigh(scaleBox, it.food_name, input, turn);
  }

  // The pot stands on the scale: Zero, add the food, and the steady weight fills in. The pot's own weight never does.
  async function weigh(box, name, input, turn) {
    const scale = make().scale;
    if (!(await scale.check()) || turn !== st.turn) return;
    const weightEl = h('div', { class: 'scale-weight', 'aria-hidden': 'true' }, '– g');
    const statusEl = h('p', { class: 'scale-status', role: 'status', 'aria-live': 'polite' }, '');
    let zeroed = false, empty = false, last = null;
    const zero = btn('Zero', 'primary', async () => { await scale.tare(); zeroed = true; empty = false; zero.className = 'btn secondary'; });
    const take = btn('Use the scale', 'secondary', async () => {
      take.replaceWith(h('p', { class: 'make-plan' }, 'Put the pot or a bowl on the scale and tap ', h('strong', {}, 'Zero'), '. Then add the food.'),
        h('div', { class: 'scale-panel make-scale' }, weightEl, statusEl, h('div', { class: 'scale-actions' }, zero)));
      await scale.start((r) => {
        if (turn !== st.turn) return;
        if (!r.live) { weightEl.textContent = '– g'; statusEl.textContent = r.available ? r.text : 'The scale could not be found. Type the amount instead.'; return; }
        weightEl.textContent = r.grams == null ? '– g' : grams(r.grams);
        if (!zeroed) { statusEl.textContent = 'Tap Zero first.'; return; }
        if (r.grams == null) { statusEl.textContent = 'Waiting for a reading…'; return; }
        if (!r.steady) { statusEl.textContent = 'Hold still…'; return; }
        if (!KH.scaleEngine.fillable(r.grams)) { empty = true; statusEl.textContent = `Now add the ${name.toLowerCase()}.`; return; }
        if (!empty) return;
        if (last == null || Math.abs(last - r.grams) >= 0.05) { last = r.grams; input.value = String(r.grams); }
        statusEl.textContent = `${grams(r.grams)}. Tap It is in when it is all in.`;
      });
      if (turn !== st.turn || !dlg.open) scale.stop();
    });
    box.append(take); // a tap of the person's own, so two people do not take the scale from each other by opening a page
  }

  // ---------------------------------------------------------------- 4. a food that is not on the list
  function find(cook) {
    const { body, foot, turn } = screen('Add something else', cook.name);
    const q = h('input', { id: 'cook-q', type: 'search', maxlength: '80', autocomplete: 'off', placeholder: 'Such as carrots', 'aria-label': 'Search foods' });
    const list = h('ul', { class: 'list compact-list', 'aria-label': 'Foods' });
    const status = h('p', { class: 'muted', role: 'status' }, '');
    const take = (f) => put(cook, { food_id: f.id, food_name: f.name, serving_g: f.serving_g, servings: 1, added: false });
    const scanBtn = KH.foodPick.scanButton(take);
    body.append(q, h('div', { class: 'food-pick' }, scanBtn || '', btn('From my pantry', 'secondary', () => {
      const s = screen('From my pantry', cook.name);
      s.body.append(KH.foodPick.pantryList(take));
      s.foot.append(btn('Back', 'secondary', () => find(cook)));
    })), status, list);
    foot.append(btn('Back', 'secondary', () => open(cook)));
    let run = 0, timer = null;
    const search = async () => {
      const mine = ++run;
      const text = q.value.trim();
      if (!text) { clear(list); status.textContent = ''; return; }
      let foods;
      try { foods = (await ask('GET', `/api/foods?${new URLSearchParams({ q: text, limit: '20' })}`)).foods; } catch (e) { if (mine === run) status.textContent = 'The search did not work. Try again.'; return; }
      if (mine !== run || turn !== st.turn) return;
      clear(list).append(...foods.map((f) => h('li', {}, h('button', { type: 'button', class: 'row-btn compact',
        onclick: () => take(f) },
      h('div', { class: 'row-main' }, h('div', { class: 'row-title' }, f.name), h('div', { class: 'row-sub' }, [f.brand, f.serving_desc].filter(Boolean).join(' · ')))))));
      status.textContent = foods.length ? '' : 'Nothing in your food list has that name.';
      KH.foodPick.more(list, { q: text, foods, live: () => mine === run && turn === st.turn, onFood: take });
    };
    q.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(search, 250); });
    setTimeout(() => { if (turn === st.turn) q.focus(); }, 50);
  }

  // ---------------------------------------------------------------- 5. the pot becomes a batch
  function finish(cook) {
    const { body, foot, turn } = screen('Everything is in', cook.name);
    const inPot = cook.items.filter((it) => it.added);
    const left = cook.items.filter((it) => !it.added);
    const known = inPot.reduce((a, it) => a + (weight(it) || 0), 0);
    const noWeight = inPot.filter((it) => weight(it) == null).map((it) => it.food_name);
    const extra = h('input', { id: 'cook-extra', type: 'number', inputmode: 'decimal', min: '0', step: '0.1', value: '0' });
    const totalEl = h('p', { class: 'make-total', role: 'status' });
    const total = () => round1(known + Math.max(Number(extra.value) || 0, 0));
    const draw = () => { totalEl.textContent = `In the pot: ${grams(total())}`; };
    extra.addEventListener('input', draw);
    draw();
    const lines = inPot.filter((it) => weight(it) > 0).map((it) => ({ food_id: it.food_id, grams: round1(weight(it)) }));
    const take = h('input', { type: 'checkbox', id: 'cook-take', checked: true });
    const takeRow = h('p', { class: 'make-take', hidden: true }, take, h('label', { for: 'cook-take' }, 'Take it out of the pantry'));
    if (lines.length) KH.views.pantry.matching(lines.map((l) => l.food_id)).then((items) => { if (items && turn === st.turn) takeRow.hidden = false; });
    body.append(...[left.length ? h('p', { class: 'prep-past' }, `Nobody added: ${left.map((it) => it.food_name).join(', ')}. It is left out.`) : null,
      h('p', {}, `What you added weighs ${grams(known)}.`),
      h('div', { class: 'field' }, h('label', { for: 'cook-extra' }, 'Water and anything else not in the list, in grams'), extra,
        h('p', { class: 'muted make-hint' }, noWeight.length ? `The app has no weight for: ${noWeight.join(', ')}. Add their weight here too.` : 'Water has weight but no calories, so the app needs it to work out a bowl.')),
      totalEl, takeRow, h('p', { class: 'muted' }, 'The pot becomes a batch. Everyone then logs their own bowl by weight.')].filter(Boolean));
    foot.append(btn('Back', 'secondary', () => open(cook)), btn('Save the batch', 'primary', (e) => press(e.currentTarget, async () => {
      if (!(total() >= KH.batch.MIN_GRAMS) || total() > KH.batch.MAX_GRAMS) { extra.focus(); toast('Enter the weight of what is in the pot.', 'error'); return; }
      const batch = await ask('POST', url(cook, '/finish'), { total_g: total() });
      let note = '';
      if (!takeRow.hidden && take.checked) { try { note = await KH.views.pantry.use(lines); } catch (err) { note = 'The pantry could not be updated.'; } }
      dlg.close();
      toast(`${batch.name} is a batch now. Nothing is logged yet.${note ? ` ${note}` : ''}`, 'ok');
      make().openBatch(batch);
    })));
  }

  dlg.addEventListener('close', () => { st.turn += 1; if (st.timer) { clearTimeout(st.timer); st.timer = null; } make().scale.stop(); KH.views.preps.load(); });
  $('#cook-new').addEventListener('click', (e) => start(e.currentTarget));
  KH.views = KH.views || {};
  KH.views.cook = { start, open: (cook, trigger) => open(cook, trigger),
    fromRecipe: async (meal, trigger) => { open(await ask('POST', '/api/cooks', { name: meal.name, meal_id: meal.id }), trigger); } };
})();
