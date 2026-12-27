/* Kidney Diet Log — Plan: what the household is cooking this week (design note 44 §7). The same plan a Kitchen Wall shows.

   A card under the week's grid, shown only to people in a household, for the week Plan shows:
   * Each planned meal by day, who planned it and whether it was cooked. "Log my share" puts what you ate in your own log.
     "Mark cooked" takes the meal's food out of the pantry, once.
   * "Plan a meal for the household" picks a dish from the household's menu (app/menu.py), grouped by what the pantry has.

   On an iPhone paired with a server this is the server's plan (js/mock/server_kitchen.js). Text only, built with h(). */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, h, clear, request, toast, toastError, sheets, confirm, util } = KH;
  const { MEALS, MEAL_LABEL } = KH.rules;
  const card = $('#plan-house');
  const dlg = $('#sheet-house');
  if (!card || !dlg || !KH.make) return;
  sheets.setup(dlg);

  const DEVICE = !!(KH.flags && KH.flags.DEVICE);
  const GROUPS = [['ready', 'Ready to make'], ['few', 'Missing a few'], ['shop', 'Need to shop'], [null, 'Dishes']];
  const st = { turn: 0, start: null, end: null, plan: [], places: null, at: null };
  const url = (tail = '') => `/api/household/plan${tail}`;
  const ask = (method, path, body) => request(method, path, body, { noQueue: true });
  const btn = (text, cls, onclick, extra = {}) => h('button', { type: 'button', class: `btn ${cls}`, onclick, ...extra }, text);
  const pic = (row) => KH.views.make.picture(`img/make/${row.picture || KH.make.mealPicture(row)}.svg`, '', 'make-row-img');
  const portions = (n) => `${Math.round(n * 100) / 100} ${n === 1 ? 'portion' : 'portions'}`;
  async function press(button, work) {
    if (button.disabled) return;
    button.disabled = true;
    try { await work(); } catch (e) { toastError(e); } finally { button.disabled = false; }
  }

  // In a household? The web app asks first, so a person without one never sees a failed request. The phone only knows by asking.
  async function read(start, end) {
    if (!DEVICE && !(await ask('GET', '/api/household')).household) return null;
    return (await ask('GET', url(`?start=${start}&end=${end}`))).plan;
  }
  async function load(start = st.start, end = st.end) {
    if (!start) return;
    const turn = ++st.turn;
    Object.assign(st, { start, end });
    let plan = null;
    try { plan = await read(start, end); } catch (e) { plan = null; } // no household, an older server, or no connection: Plan works without it
    if (turn !== st.turn) return;
    card.hidden = plan === null;
    const care = $('#care-plan');
    if (plan && care && !care.hidden) { card.hidden = true; card.dataset.careHid = '1'; } // planning for someone else (js/views/careplan.js)
    st.plan = plan || [];
    if (!plan) return;
    draw();
    // Several locations (design note 68): whose pantry "Mark cooked" and the menu use. It starts at the one the person is at.
    const places = await KH.homePlace.mine();
    if (turn !== st.turn) return;
    if (!places || !st.places || places.home !== st.places.home || !places.homes.some((x) => x.id === st.at)) st.at = places ? places.home : null;
    st.places = places;
    if (places) draw();
  }

  function draw() {
    const body = clear($('#plan-house-body'));
    if (!st.plan.length) {
      body.append(h('p', { class: 'empty-state' }, 'Nothing is planned for the household this week.'));
      return;
    }
    if (st.places) {
      const pick = KH.views.pantry.locationSelect('house-at', st.places.homes, st.at);
      pick.addEventListener('change', () => { st.at = Number(pick.value); });
      body.append(h('p', { class: 'make-take' }, h('label', { for: 'house-at' }, 'Mark cooked takes food out of the pantry at'), pick));
    }
    const meals = new Map();
    for (const row of st.plan) {
      const key = `${row.date} ${row.meal}`;
      if (!meals.has(key)) meals.set(key, []);
      meals.get(key).push(row);
    }
    for (const rows of meals.values()) {
      const { date, meal } = rows[0];
      const when = `${util.fmtDateShort(date)}, ${MEAL_LABEL[meal].toLowerCase()}`;
      const list = h('ul', { class: 'list house-list', 'aria-label': when }, rows.map((r) => item(r, when)));
      const todo = rows.some((r) => !r.cooked_at && !r.gone);
      body.append(h('div', { class: 'house-meal' },
        h('div', { class: 'house-when' }, h('h3', { class: 'preview-title' }, when), todo
          ? btn('Mark cooked', 'secondary', (e) => press(e.currentTarget, () => cooked(date, meal)), { 'aria-label': `Mark cooked: ${when}. Takes the food out of the pantry` })
          : h('span', { class: 'badge' }, 'Cooked')), list));
    }
  }
  function item(row, when) {
    const actions = h('div', { class: 'house-actions' });
    if (!row.gone && row.date <= util.todayStr()) actions.append(btn('Log my share', 'secondary', (e) => openShare(row, e.currentTarget), { 'aria-label': `Log my share of ${row.name}` }));
    const remove = btn('Remove', 'link-btn', () => confirm.inline(actions, remove, { message: `Take ${row.name} off the household's plan? What anyone logged stays.`, confirmText: 'Remove',
      onConfirm: async () => { await ask('DELETE', url(`/${row.id}`)); toast('Taken off the plan', 'ok'); await load(); return true; } }), { 'aria-label': `Remove ${row.name}, ${when}` });
    actions.append(remove);
    return h('li', { class: 'house-row' }, pic(row), h('div', { class: 'house-main' }, h('span', { class: 'prep-name' }, row.name),
      h('span', { class: 'muted small' }, [portions(row.servings), row.added_by ? `planned by ${row.added_by}` : null, row.gone ? 'the recipe was deleted' : null].filter(Boolean).join(' · ')),
      row.note ? h('span', { class: 'small' }, row.note) : null), actions);
  }
  async function cooked(date, meal) {
    const res = await ask('POST', url('/cooked'), { date, meal, ...(st.at != null ? { home_id: st.at } : {}) });
    const used = res.pantry.used.length;
    const at = st.places ? ` at ${st.places.homes.find((x) => x.id === st.at).name}` : '';
    toast(used ? `Marked cooked. ${used} ${used === 1 ? 'food' : 'foods'} came out of the pantry${at}` : 'Marked cooked', 'ok');
    await load();
  }

  // ---------------------------------------------------------------- the sheet
  function screen(title, sub) {
    $('.sheet-title', dlg).textContent = title;
    const subEl = $('.sheet-sub', dlg);
    subEl.textContent = sub || '';
    subEl.hidden = !sub;
    return { body: clear($('.sheet-body', dlg)), foot: clear($('.sheet-foot', dlg)) };
  }
  const show = (trigger) => { if (!dlg.open) sheets.open(dlg, trigger, $('[data-close]', dlg)); };
  function numberField(id, label, value) {
    const input = h('input', { id, type: 'number', inputmode: 'decimal', min: '0.25', max: '50', step: '0.25', value: String(value) });
    return { input, field: h('div', { class: 'field' }, h('label', { for: id }, label), input),
      value: () => { const n = Number(input.value); if (n > 0 && n <= 50) return n; toast('Enter how many portions, up to 50', 'error'); input.focus(); return null; } };
  }

  function openShare(row, trigger) {
    const { body, foot } = screen(`Log ${row.name}`, 'It goes in your own log, on the day it was planned for.');
    const amount = numberField('house-share', 'How many portions did you eat?', 1);
    body.append(amount.field);
    foot.append(btn('Log it', 'primary', (e) => press(e.currentTarget, async () => {
      const servings = amount.value();
      if (servings == null) return;
      await ask('POST', url(`/${row.id}/eat`), { servings });
      dlg.close();
      toast(`${row.name} is in your log`, 'ok');
      KH.views.plan.afterLogChange(row.date);
    })));
    show(trigger);
  }

  async function openAdd(trigger) {
    const { body, foot } = screen('Plan a meal for the household', 'Everyone in your household sees it.');
    body.append(h('p', { class: 'muted' }, 'Loading the menu…'));
    show(trigger);
    // Several locations: the dishes are sorted by one location's pantry, so a meal for the lake can be planned from home.
    let at = st.at;
    const list = h('div', { id: 'house-dishes' });
    let asked = 0;
    async function dishes() {
      const mine = ++asked;
      let menu;
      try { menu = (await ask('GET', `/api/household/menu${at != null ? `?home_id=${at}` : ''}`)).menu; } catch (e) { return mine === asked ? null : undefined; }
      return mine === asked ? menu : undefined; // another location was picked meanwhile
    }
    const failed = () => h('p', { class: 'form-error', role: 'alert' }, 'The menu could not be loaded. Close this and try again.');
    const first = await dishes();
    clear(body);
    if (!first) { body.append(failed()); return; }
    if (!first.length) { body.append(h('p', { class: 'empty-state' }, 'There are no saved meals or recipes yet. Save one in Kitchen → Recipes first.')); return; }
    const today = util.todayStr();
    const day = h('input', { id: 'house-date', type: 'date', required: true, value: st.start > today ? st.start : today });
    const seg = h('div', { class: 'segmented meal-seg' }, MEALS.flatMap((m) => {
      const input = h('input', { type: 'radio', name: 'house-meal', id: `house-meal-${m.key}`, value: m.key });
      input.checked = m.key === 'dinner';
      return [input, h('label', { for: input.id }, m.label)];
    }));
    const amount = numberField('house-servings', 'Portions', '');
    amount.input.setAttribute('placeholder', 'Whole recipe');
    body.append(h('div', { class: 'form-grid' }, h('div', { class: 'field' }, h('label', { for: 'house-date' }, 'Date'), day), amount.field),
      h('fieldset', { class: 'field' }, h('legend', {}, 'Meal'), seg));
    const plan = (dish) => (e) => press(e.currentTarget, async () => {
      const servings = amount.input.value.trim() === '' ? dish.servings_made || 1 : amount.value();
      if (servings == null) return;
      if (!/^\d{4}-\d{2}-\d{2}$/.test(day.value)) { toast('Pick a date', 'error'); day.focus(); return; }
      await ask('POST', url(), { date: day.value, meal: $('input:checked', seg).value, meal_id: dish.meal_id, servings });
      dlg.close();
      toast(`${dish.name} is planned for ${util.fmtDateShort(day.value)}`, 'ok');
      await load();
    });
    const drawDishes = (menu) => {
      clear(list);
      for (const [key, title] of GROUPS) {
        const some = menu.filter((d) => d.group === key);
        if (!some.length) continue;
        list.append(h('h3', { class: 'preview-title' }, title), h('ul', { class: 'list house-list' }, some.map((d) => h('li', { class: 'house-row' }, pic(d),
          h('div', { class: 'house-main' }, h('span', { class: 'prep-name' }, d.name),
            h('span', { class: 'muted small' }, [`by ${d.by}`, d.missing.length ? `missing ${d.missing.slice(0, 3).join(', ')}${d.missing.length > 3 ? ` and ${d.missing.length - 3} more` : ''}` : null].filter(Boolean).join(' · '))),
          btn('Plan it', 'secondary', plan(d), { 'aria-label': `Plan ${d.name}` })))));
      }
    };
    if (st.places) {
      const pick = KH.views.pantry.locationSelect('house-menu-at', st.places.homes, at);
      pick.addEventListener('change', async () => {
        at = Number(pick.value);
        const menu = await dishes();
        if (menu) drawDishes(menu); else if (menu === null) clear(list).append(failed());
      });
      body.append(h('p', { class: 'make-take' }, h('label', { for: 'house-menu-at' }, 'By what is in the pantry at'), pick));
    }
    drawDishes(first);
    body.append(list);
    foot.append(h('p', { class: 'hint' }, 'Pick the day, meal and portions first, then tap Plan it next to a dish.'));
  }
  $('#house-add').addEventListener('click', (e) => openAdd(e.currentTarget));

  KH.views.housePlan = { load };
})();
