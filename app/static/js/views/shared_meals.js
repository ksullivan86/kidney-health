/* Kidney Diet Log — "Share this meal" (design note 61; app/meal_offers.py; owner, 2026-12-26: "can we make it easy if 2 people for
   example terry and use are eating the same thing?").

   * On Today a meal with food in it has "Share this meal", only for a person in a household with someone else in it. The sheet has
     the people and the foods. One tap on Share offers the meal to them.
   * The other person finds it at the top of Today: what it is, how much they had of it, and "Add to my lunch" or "No thanks".
     Nothing is in their log before that. The numbers are the sender's; the targets it is held against are their own.
   * A food that treated a low is never offered. The sender's notes are never sent.

   KH.sharedMeals.load() runs with each load of Today and Add. The demo has no household, so it shows nothing. The iPhone app asks its server
   (js/mock/server_kitchen.js). All text goes in with h() children (textContent). */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, $, clear, request, state, toast, toastError, sheets } = KH;
  const { MEAL_LABEL, fmtServings, NUTRIENTS } = KH.rules;
  const box = $('#today-shared-meals');
  const dlg = $('#sheet-share-meal');
  const pointer = $('#add-shared-meals'); // the app opens on Add, so a waiting meal is named there too
  if (!box || !dlg) return;

  const URL_ = '/api/household/meal-offers';
  const PORTIONS = [[0.5, 'Half'], [1, 'Same'], [1.5, '1½ times'], [2, 'Double']];
  let people = [];
  let sent = [];
  let turn = 0;
  let open = null; // { date, meal, entries } while the sheet is open

  const mealName = (key) => (MEAL_LABEL[key] || key).toLowerCase();
  const shareable = (entries) => entries.filter((e) => e.id != null && e.purpose !== 'hypo');
  const amount = (it, times = 1) => `${fmtServings(it.servings * times)}${it.serving_desc ? ` of ${it.serving_desc}` : ''}`;

  async function load() {
    const mine = ++turn;
    let got = { people: [], offers: [], sent: [] };
    const auth = ((state.authStatus || {}).auth_mode || 'local') !== 'none';
    if (auth && state.me) { try { got = await request('GET', URL_); } catch (e) { return; } } // offline: what is shown stays
    if (mine !== turn) return;
    const had = people.length;
    people = got.people || [];
    sent = got.sent || [];
    clear(box);
    for (const offer of got.offers || []) box.append(offerCard(offer));
    box.hidden = !box.childElementCount;
    clear(pointer);
    pointer.hidden = box.hidden;
    if (!box.hidden) {
      const names = [...new Set(got.offers.map((o) => o.from_name))];
      pointer.append(h('span', { class: 'today-notes-text' }, `${new Intl.ListFormat('en-US').format(names)} shared a meal with you`),
        h('button', { class: 'btn primary', type: 'button', onclick: () => { KH.router.show('today'); window.scrollTo(0, 0); } }, 'See it'));
    }
    if (!!had !== !!people.length && state.view === 'today' && state.day) KH.views.today.renderToday(); // the button comes or goes
  }

  // ---- The person it was sent to

  function offerCard(offer) {
    const day = offer.date === KH.util.todayStr() ? '' : `, ${KH.util.fmtDateLong(offer.date)}`;
    const title = `${offer.from_name} shared ${mealName(offer.meal)}${day}`;
    const foods = h('ul', { class: 'shared-meal-foods' });
    const fit = h('p', { class: 'hint', role: 'status' });
    const add = h('button', { class: 'btn primary', type: 'button' }, `Add to my ${mealName(offer.meal)}`);
    const no = h('button', { class: 'btn secondary', type: 'button' }, 'No thanks');
    let portion = 1;
    let asked = 0;

    async function draw() {
      clear(foods);
      for (const it of offer.items) foods.append(h('li', {}, `${it.name}, ${amount(it, portion)}`));
      const mine = ++asked;
      try {
        const got = await request('GET', `${URL_}/${offer.id}/fit?portion=${portion}`);
        if (mine === asked) fit.textContent = fitText(got);
      } catch (e) { if (mine === asked) fit.textContent = ''; }
    }
    const choices = PORTIONS.map(([value, label]) => h('button', { class: 'seg', type: 'button', 'aria-pressed': String(value === 1),
      onclick: () => {
        portion = value;
        choices.forEach((c, i) => c.setAttribute('aria-pressed', String(PORTIONS[i][0] === value)));
        draw();
      } }, label));
    const answer = async (work) => {
      add.disabled = true; no.disabled = true;
      try { await work(); } catch (err) { if (!err.handled) toastError(err); }
      add.disabled = false; no.disabled = false;
      load();
    };
    add.addEventListener('click', () => answer(async () => {
      const done = await request('POST', `${URL_}/${offer.id}/add`, { portion });
      const left = done.skipped ? ` ${done.skipped} ${done.skipped === 1 ? 'food was' : 'foods were'} left out because it no longer exists.` : '';
      toast(`Added to your ${mealName(offer.meal)}.${left} Tap a food to change it.`, 'ok');
      state.dayLoadedFor = null;
      KH.views.today.setDate(offer.date);
    }));
    no.addEventListener('click', () => answer(async () => { await request('POST', `${URL_}/${offer.id}/decline`); }));
    draw();
    return h('section', { class: 'card shared-meal', 'aria-label': title },
      h('h2', { class: 'card-title' }, title), foods,
      h('p', { class: 'label', id: `shared-portion-${offer.id}` }, `How much did you have, next to ${offer.from_name}?`),
      h('div', { class: 'segmented', role: 'group', 'aria-labelledby': `shared-portion-${offer.id}` }, choices),
      fit, h('div', { class: 'settings-actions' }, add, no));
  }

  /** The nutrients that this portion takes over or near the person's own targets. */
  function fitText(fit) {
    const day = fit.day_status || {};
    const at = (level) => NUTRIENTS.filter((n) => day[n.key] && day[n.key].level === level).map((n) => n.label.toLowerCase());
    const list = (names) => new Intl.ListFormat('en-US').format(names);
    const out = [];
    if (at('over').length) out.push(`With this, your day is over its target for ${list(at('over'))}.`);
    if (at('caution').length) out.push(`${out.length ? 'It' : 'With this, your day'} is near its target for ${list(at('caution'))}.`);
    return out.join(' ');
  }

  // ---- The person who shares

  function button(date, meal, entries) {
    if (!people.length || !shareable(entries).length || entries.some((e) => e.pending)) return null;
    const to = sent.filter((s) => s.date === date && s.meal === meal && s.state !== 'declined').length;
    return h('button', { class: 'link-btn', type: 'button', onclick: (ev) => openSheet(date, meal, entries, ev.currentTarget) }, to ? 'Shared' : 'Share this meal');
  }

  const STATE = { waiting: 'waiting for them', added: 'in their log', declined: 'said no thanks' };
  function openSheet(date, meal, entries, trigger) {
    const foods = shareable(entries);
    open = { date, meal, foods };
    $('#sheet-share-meal-title').textContent = `Share this ${mealName(meal)}`;
    const who = clear($('#share-meal-people'));
    for (const p of people) {
      const last = sent.find((s) => s.user_id === p.user_id && s.date === date && s.meal === meal); // newest first
      who.append(check(`share-meal-p-${p.user_id}`, p.user_id, p.name, people.length === 1, last ? STATE[last.state] : null));
    }
    const what = clear($('#share-meal-foods'));
    for (const e of foods) what.append(check(`share-meal-f-${e.id}`, e.id, e.food_name, true, e.grams != null ? `${Math.round(e.grams)} g` : fmtServings(e.servings)));
    clear($('#share-meal-error'));
    $('#share-meal-send').disabled = false;
    sheets.open(dlg, trigger, who.querySelector('input'));
  }
  function check(id, value, text, checked, hint) {
    return h('label', { class: 'check', for: id }, h('input', { type: 'checkbox', id, value: String(value), checked }),
      h('span', { class: 'check-text' }, text, hint ? h('span', { class: 'hint' }, hint) : null));
  }
  const ticked = (sel) => [...document.querySelectorAll(`${sel} input:checked`)].map((i) => Number(i.value));

  sheets.onSubmit($('#share-meal-form'), async (e) => {
    e.preventDefault();
    const error = clear($('#share-meal-error'));
    const to = ticked('#share-meal-people');
    const entries = ticked('#share-meal-foods');
    if (!to.length || !entries.length) { error.textContent = to.length ? 'Check at least one food.' : 'Check who is eating this too.'; return; }
    const send = $('#share-meal-send');
    send.disabled = true;
    try {
      const done = await request('POST', URL_, { date: open.date, meal: open.meal, to, entries });
      dlg.close();
      const names = (list) => new Intl.ListFormat('en-US').format(list);
      toast([done.sent.length ? `Shared with ${names(done.sent)}. It waits on their Today page.` : '',
        done.already.length ? `${names(done.already)} already added all of it.` : ''].filter(Boolean).join(' '), 'ok');
      await load();
      if (state.view === 'today' && state.day) KH.views.today.renderToday();
    } catch (err) { if (!err.handled) error.textContent = err.detail || err.message || 'That did not work. Try again.'; } finally { send.disabled = false; }
  });

  KH.sharedMeals = { load, button, fitText };
})();
