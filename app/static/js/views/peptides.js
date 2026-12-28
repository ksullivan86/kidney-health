/* Kidney Diet Log — Peptides: the Today card, the sheet to log one, and the page with every log (design note 65).

   It records what the person took, as they type it. It never suggests, works out or judges an amount, has no mixing calculator, shows no
   estimated level, and says nothing about whether a peptide works or is safe. "Next" is the last date plus the days the person typed.

   * Out of the way: the cards on Add and Today show only once something was logged. Anyone starts from Profile → Log a peptide.
   * Quick: "Log again" writes down the person's own last entry with one tap, "Change" opens it first, and the sheet lists earlier ones.
   * Not shared with the Care team, never sent to an AI, never in iCloud.
   * Charts are on the Health history page (js/views/history.js).

   All text goes in with textContent (h() children), never as HTML; no inline script or style. */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, $, clear, api, toast, toastError, sheets, router } = KH;
  const P = KH.peptideRules;
  const { todayStr, addDays, daysBetween, fmtDateShort } = KH.util;

  const dlg = $('#sheet-peptide'), card = $('#peptides-today'), cardBody = $('#peptides-today-body'), page = $('#peptides-body');
  const addCard = $('#add-peptides'), addBody = $('#add-peptides-body');
  if (!dlg || !card || !page || !P) return;
  sheets.setup(dlg);

  const live = (text) => { const el = $('#peptides-live'); if (el) el.textContent = text; };
  const clock = (time) => (time ? KH.bodyUi.fmtTime(time) : '');
  const siteOf = (key) => (P.SITE_NAMES[key] || '');
  const whenText = (p) => [fmtDateShort(p.date), clock(p.time)].filter(Boolean).join(', ');
  const START = () => addDays(todayStr(), -3650);
  const timeNow = () => new Date().toTimeString().slice(0, 5);
  const newId = () => (crypto.randomUUID ? crypto.randomUUID() : '10000000-1000-4000-8000-100000000000'.replace(/[018]/g, (c) => (c ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (c / 4)))).toString(16)));
  let known = []; // every peptide the person has logged, from the last answer

  // ---- one log --------------------------------------------------------------------------------------------------------------
  function logEl(r, { day = false, reload }) {
    const what = `${r.name} ${P.amountText(r.amount, r.unit)}, ${whenText(r)}`;
    const again = day ? h('button', { class: 'link-btn', type: 'button', 'aria-label': `Log ${r.name} ${P.amountText(r.amount, r.unit)} again` }, 'Log again') : null;
    if (again) again.addEventListener('click', (ev) => openSheet({ from: r, trigger: ev.currentTarget }));
    const edit = h('button', { class: 'link-btn', type: 'button', 'aria-label': `Edit ${what}` }, 'Edit');
    const del = h('button', { class: 'link-btn danger-link', type: 'button', 'aria-label': `Delete ${what}` }, 'Delete');
    const actions = h('div', { class: 'glucose-actions' }, again, edit, del);
    edit.addEventListener('click', (ev) => openSheet({ log: r, trigger: ev.currentTarget }));
    del.addEventListener('click', (ev) => KH.confirm.inline(actions, ev.currentTarget, {
      message: `Delete ${r.name} from ${fmtDateShort(r.date)}?`,
      onConfirm: async () => { await api.deletePeptide(r.id); toast('Log deleted', 'ok'); live(`Deleted ${what}.`); await reload(); return true; },
    }));
    return h('li', { class: 'glucose-item' }, h('div', { class: 'glucose-main' },
      h('span', { class: 'glucose-value' }, day ? P.amountText(r.amount, r.unit) : `${r.name} ${P.amountText(r.amount, r.unit)}`),
      h('span', { class: 'glucose-when' }, [day ? whenText(r) : clock(r.time), r.site_label].filter(Boolean).join(' · ')), actions),
    r.note ? h('p', { class: 'glucose-note' }, r.note) : null);
  }
  // "Next by your schedule: Tue, Dec 29." Only the person's own number of days, never an amount.
  function nextText(p, today) {
    if (!p.next) return '';
    const n = daysBetween(today, p.next);
    return n === 0 ? 'today' : n === 1 ? 'tomorrow' : n < 0 ? `${fmtDateShort(p.next)}, not logged yet` : fmtDateShort(p.next);
  }

  // ---- log the last one again ------------------------------------------------------------------------------------------------
  // One row a peptide. "Log again" saves the person's own last name, amount and unit, now. The place is not copied when it is one that
  // people change each time: the row asks for it afterwards, so the record never says a place nobody chose.
  // Rows go by name, so a row stays where it is after a tap and a second tap never lands on another peptide.
  const byName = (list) => [...list].sort((a, b) => (P.keyOf(a.name) < P.keyOf(b.name) ? -1 : 1));
  const SAME_PLACE = ['nose', 'mouth', 'skin'];
  const bodyOf = (r) => ({ name: r.name, amount: r.amount, unit: r.unit, site: r.site, date: r.date, time: r.time, note: r.note });
  let fresh = null; // { id, last_site } of the log made with one tap just now: its row offers Undo
  const lastOf = (p, logs, today) => logs.filter((r) => r.date === today && P.keyOf(r.name) === P.keyOf(p.name)).pop();
  function quickRow(p, logs, reload, { named = false } = {}) { // named: the card around it says the name already
    const today = todayStr();
    const what = P.amountText(p.last_amount, p.last_unit);
    const done = lastOf(p, logs, today);
    const actions = h('div', { class: 'pep-quick-actions' });
    const row = h('li', { class: 'pep-quick' });
    const refocus = () => { const el = [...document.querySelectorAll('.pep-quick button')].find((b) => b.dataset.pep === P.keyOf(p.name) && b.offsetParent); if (el) el.focus(); };
    const act = (label, name, cls, run) => {
      const b = h('button', { class: cls, type: 'button', 'aria-label': name }, label);
      b.dataset.pep = P.keyOf(p.name);
      b.addEventListener('click', async () => {
        for (const x of actions.children) x.disabled = true; // a second tap makes no second log
        try { await run(b); } catch (err) { toastError(err); } finally { for (const x of actions.children) x.disabled = false; }
      });
      return b;
    };
    const edit = done && act('Edit', `Edit ${p.name} from today`, 'link-btn', async (b) => openSheet({ log: done, trigger: b }));
    if (done && fresh && fresh.id === done.id) {
      const undo = act('Undo', `Undo ${p.name} ${what}`, 'link-btn', async () => {
        await api.deletePeptide(done.id);
        fresh = null;
        live(`${p.name} is no longer logged.`);
        toast('Undone', 'ok');
        await reload();
        refocus();
      });
      actions.append(edit, undo);
    } else {
      const id = newId(); // the same for a tap that has to be repeated after a lost answer
      const again = act('Log again', `Log ${p.name} ${what} again, now`, 'btn secondary', async () => {
        const saved = await api.addPeptide({ name: p.name, amount: p.last_amount, unit: p.last_unit, site: SAME_PLACE.includes(p.last_site) ? p.last_site : '',
          date: todayStr(), time: timeNow(), note: '', client_id: id });
        fresh = { id: saved.id, last_site: p.last_site };
        toast(`Logged ${saved.name} ${P.amountText(saved.amount, saved.unit)}`, 'ok');
        live(`Logged ${saved.name} ${P.amountText(saved.amount, saved.unit)}.`);
        await reload();
        refocus();
      });
      actions.append(done ? edit : act('Change', `Change ${p.name} ${what} before you log it`, 'link-btn', async (b) => openSheet({ from: { name: p.name, amount: p.last_amount, unit: p.last_unit }, trigger: b })), again);
    }
    const when = done ? `today${done.time ? ` ${clock(done.time)}` : ''}` : fmtDateShort(p.last);
    row.append(h('div', { class: 'pep-quick-main' }, h('span', { class: 'glucose-value' }, named ? what : p.name),
      h('span', { class: 'glucose-when' }, [named ? '' : what, named && !done ? `Last ${when}` : when, done ? siteOf(done.site) : ''].filter(Boolean).join(' · ')),
      p.next && !done ? h('span', { class: 'glucose-when' }, `Next: ${nextText(p, today)}`) : null), actions);
    if (done && fresh && fresh.id === done.id && !done.site && fresh.last_site) row.append(placePicker(done, reload));
    return row;
  }
  function placePicker(log, reload) {
    const id = `pep-where-${log.id}`;
    const pick = h('select', { id }, P.SITES.map(([k, name]) => h('option', { value: k }, name || 'Choose')));
    pick.addEventListener('change', async () => {
      if (!pick.value) return;
      pick.disabled = true;
      try { await api.updatePeptide(log.id, { ...bodyOf(log), site: pick.value }); live(`Place saved: ${siteOf(pick.value)}.`); await reload(); } catch (err) { pick.value = ''; toastError(err); } finally { pick.disabled = false; }
    });
    return h('div', { class: 'pep-where' }, h('label', { for: id }, 'Where?'), pick, h('span', { class: 'hint' }, `Last time: ${siteOf(fresh.last_site)}`));
  }

  // ---- Add ------------------------------------------------------------------------------------------------------------------
  const ON_ADD = 4, RECENT = 180; // the ones logged last, and none that was stopped long ago; the page has them all
  let addReq = 0;
  async function loadAdd() {
    const req = ++addReq, today = todayStr();
    let res;
    try { res = await api.peptides(today, today); } catch (err) { return; } // no connection: what is shown stays, and food goes on as usual
    if (req !== addReq) return;
    known = res.peptides;
    const mine = res.peptides.filter((p) => p.last >= addDays(today, -RECENT));
    addCard.hidden = !mine.length;
    clear(addBody);
    if (!mine.length) return;
    addBody.append(h('ul', { class: 'glucose-list' }, byName(mine.slice(0, ON_ADD)).map((p) => quickRow(p, res.logs, loadAdd))));
    if (res.peptides.length > Math.min(mine.length, ON_ADD)) addBody.append(h('button', { class: 'link-btn', type: 'button', onclick: () => router.show('peptides') }, `All ${res.peptides.length} peptides`));
  }
  const reloadShown = () => (KH.state.view === 'peptides' ? loadPage() : KH.state.view === 'add' ? loadAdd() : loadToday(shownDate || todayStr()));

  // ---- Today ----------------------------------------------------------------------------------------------------------------
  let shownDate = null, todayReq = 0;
  async function loadToday(date) {
    const req = ++todayReq;
    shownDate = date;
    try {
      const res = await api.peptides(date, date);
      if (req !== todayReq) return;
      known = res.peptides;
      card.hidden = !res.show;
      clear(cardBody);
      if (!res.show) return;
      const today = todayStr();
      cardBody.append(res.logs.length ? h('ul', { class: 'glucose-list' }, res.logs.map((r) => logEl(r, { reload: () => loadToday(shownDate || today) })))
        : h('p', { class: 'glucose-empty' }, 'Nothing logged for this day.'));
      if (date !== today) return;
      const due = byName(res.peptides.filter((p) => p.next && p.next <= today)), soon = byName(res.peptides.filter((p) => p.next === addDays(today, 1)));
      if (soon.length) cardBody.append(h('p', { class: 'pep-next' }, `By your schedule: ${soon.map((p) => `${p.name} tomorrow`).join('; ')}.`));
      if (due.length) cardBody.append(h('ul', { class: 'glucose-list' }, due.map((p) => quickRow(p, res.logs, () => loadToday(shownDate || today)))));
    } catch (err) {
      if (req !== todayReq || card.hidden) return; // nobody who has not used it sees an error about it
      clear(cardBody).append(h('p', { class: 'glucose-empty' }, 'Your peptide log needs a connection to your server, and there is none right now.'),
        h('button', { class: 'link-btn', type: 'button', onclick: () => loadToday(date) }, 'Try again'));
    }
  }

  // ---- the page -------------------------------------------------------------------------------------------------------------
  let pageReq = 0;
  async function loadPage() {
    const req = ++pageReq;
    if (!page.childElementCount) page.append(h('p', { class: 'card empty-state', role: 'status' }, 'Loading your log…'));
    let res;
    try { res = await api.peptides(START(), addDays(todayStr(), 1)); } catch (err) {
      if (req !== pageReq) return;
      clear(page).append(h('section', { class: 'card' }, h('p', { class: 'empty-state', role: 'status' }, 'Your peptide log could not be loaded. It needs a connection to your server.'),
        h('button', { class: 'btn secondary', type: 'button', onclick: loadPage }, 'Try again')));
      return;
    }
    const notices = res.show && KH.reminders ? await KH.reminders.hereOrPhone() : null;
    if (req !== pageReq) return;
    known = res.peptides;
    clear(page);
    if (!res.show) {
      page.append(h('section', { class: 'card' }, h('p', { class: 'empty-state' }, 'Nothing is logged yet. Write down what you take, and Health history shows what changed around it.')));
      return;
    }
    byName(res.peptides).forEach((p, i) => page.append(peptideCard(p, res.logs.filter((r) => P.keyOf(r.name) === P.keyOf(p.name)).reverse(), i, notices)));
    page.append(h('p', { class: 'muted small' }, 'How do you feel on it? Write side effects in your ',
      h('button', { class: 'link-btn', type: 'button', onclick: (ev) => KH.symptoms.open({ trigger: ev.currentTarget }) }, 'Journal'), ', and Health history can set them side by side.'));
  }
  // An optional reminder on the next day of the person's own schedule. Off until they tick it. It never says the name or an amount.
  function reminderField(p, i, notices) {
    const box = h('input', { type: 'checkbox', id: `pep-remind-${i}` }), time = h('input', { type: 'time', id: `pep-remind-at-${i}`, value: p.remind_at || '09:00', 'aria-label': `Time of the reminder for ${p.name}` });
    const hint = h('p', { class: 'hint', id: `pep-remind-hint-${i}`, role: 'status' }, !notices ? 'Reminders need phone notifications, and those are not turned on here.'
      : 'One notification on the day the next one is due. It only says it is time to log.');
    box.checked = !!p.remind_at;
    box.disabled = !notices && !p.remind_at;
    time.hidden = !p.remind_at;
    const save = async (at, focus) => {
      await api.peptideSchedule({ name: p.name, every_days: p.every_days, remind_at: at, time_zone: KH.reminders.zone() });
      toast(at ? `Reminder set for ${KH.reminders.timeText(at)}` : 'Reminder off', 'ok');
      await loadPage();
      const again = document.getElementById(focus); if (again) again.focus();
    };
    box.addEventListener('change', async () => {
      if (box.checked && !p.every_days) { box.checked = false; hint.textContent = 'First type how often you take it, above, and tap Save.'; $(`#pep-every-${i}`).focus(); return; }
      box.disabled = true;
      try {
        if (box.checked && !notices.on()) { const why = await notices.turnOn(); if (why && !notices.elsewhere()) { box.checked = false; hint.textContent = why; return; } }
        await save(box.checked ? time.value || '09:00' : null, box.id);
      } catch (err) { box.checked = !box.checked; toastError(err); } finally { box.disabled = false; }
    });
    time.addEventListener('change', async () => { if (!/^\d{2}:\d{2}$/.test(time.value)) return; try { await save(time.value, time.id); } catch (err) { toastError(err); } });
    return h('div', { class: 'field pep-remind' }, h('div', { class: 'pep-every' }, h('label', { class: 'reminder-check', for: box.id }, box, ' Remind me when it is due'), time), hint);
  }
  function peptideCard(p, logs, i, notices) {
    const today = todayStr();
    const id = `pep-h-${i}`;
    const places = logs.filter((r) => r.site).slice(0, 4);
    const facts = [['First', fmtDateShort(p.first)], ['Logged', `${p.count} ${p.count === 1 ? 'time' : 'times'}`]];
    if (places.length > 1) facts.push(['Latest places', places.map((r) => `${siteOf(r.site)} (${fmtDateShort(r.date)})`).join(', ')]);
    const days = h('input', { type: 'text', inputmode: 'numeric', id: `pep-every-${i}`, value: p.every_days || '', maxlength: '3', autocomplete: 'off', 'aria-describedby': `pep-every-hint-${i}` });
    const save = h('button', { class: 'btn secondary', type: 'button' }, 'Save');
    const hint = h('span', { class: 'hint', id: `pep-every-hint-${i}`, role: 'status' }, 'Your own schedule. Leave it empty for none.');
    save.addEventListener('click', async () => {
      const raw = days.value.trim();
      if (raw && !(/^\d{1,3}$/.test(raw) && Number(raw) >= 1 && Number(raw) <= P.LIMITS.max_every_days)) { hint.textContent = `Type a number of days from 1 to ${P.LIMITS.max_every_days}.`; days.focus(); return; }
      save.disabled = true;
      try {
        await api.peptideSchedule({ name: p.name, every_days: raw ? Number(raw) : null });
        toast('Schedule saved', 'ok');
        await loadPage();
        const again = document.getElementById(`pep-every-${i}`); if (again) again.focus();
      } catch (err) { toastError(err); } finally { save.disabled = false; }
    });
    const all = h('details', { class: 'inline-details' }, h('summary', {}, `Every log (${logs.length})`));
    all.addEventListener('toggle', () => { if (all.open && !all.dataset.ready) { all.dataset.ready = '1'; all.append(h('ul', { class: 'glucose-list' }, logs.map((r) => logEl(r, { day: true, reload: loadPage })))); } });
    return h('section', { class: 'card pep-card', 'aria-labelledby': id },
      h('div', { class: 'card-head' }, h('h2', { class: 'card-title', id }, p.name)),
      h('ul', { class: 'glucose-list' }, quickRow(p, logs, loadPage, { named: true })),
      h('dl', { class: 'hh-facts' }, facts.map(([k, v]) => h('div', {}, h('dt', {}, k), h('dd', {}, v)))),
      h('div', { class: 'field' }, h('label', { for: `pep-every-${i}` }, 'I take it every (days)'), h('div', { class: 'pep-every' }, days, save), hint),
      reminderField(p, i, notices),
      h('button', { class: 'btn secondary', type: 'button', onclick: () => KH.views.history.openPeptide(p.name) }, 'See charts'), all);
  }

  // ---- the sheet --------------------------------------------------------------------------------------------------------------
  const form = $('#peptide-form'), nameInput = $('#peptide-name'), chips = $('#peptide-known'), earlierBox = $('#peptide-earlier'), amountInput = $('#peptide-amount'), unitSel = $('#peptide-unit'), siteSel = $('#peptide-site');
  const siteHint = $('#peptide-site-hint'), dateInput = $('#peptide-date'), timeInput = $('#peptide-time'), noteInput = $('#peptide-note');
  const errorBox = $('#peptide-error'), saveBtn = $('#peptide-save');
  const S = { editing: null, busy: false, generation: 0 };
  dlg.addEventListener('close', () => { S.generation++; });
  unitSel.append(h('option', { value: '' }, 'Unit'), ...P.UNITS.map((u) => h('option', { value: u }, u)));
  siteSel.append(...P.SITES.map(([k, name]) => h('option', { value: k }, name || 'Not recorded')));
  const showError = (text) => { errorBox.textContent = text; errorBox.hidden = !text; };
  const typedKnown = () => known.find((p) => P.keyOf(p.name) === P.keyOf(nameInput.value.trim().replace(/[ \t]+/g, ' ')));

  // What the person logged before, as their own record. One goes into the boxes only when they tap it.
  function showLast() {
    const p = S.editing ? null : typedKnown();
    siteHint.textContent = p && p.last_site ? `Last time: ${siteOf(p.last_site)}, ${fmtDateShort(p.last)}` : '';
    const now = JSON.stringify([P.keyOf(nameInput.value.trim()), Number(amountInput.value.trim().replace(',', '.')), unitSel.value]);
    for (const el of chips.children) el.setAttribute('aria-pressed', el.dataset.entry === now ? 'true' : 'false');
  }
  function fill(entry) { nameInput.value = entry.name; amountInput.value = String(entry.amount); unitSel.value = entry.unit; showError(''); showLast(); }
  for (const el of [nameInput, amountInput]) el.addEventListener('input', showLast);
  unitSel.addEventListener('change', showLast);
  nameInput.addEventListener('change', () => { const p = typedKnown(); if (p && !S.editing && !unitSel.value) { unitSel.value = p.last_unit; showLast(); } });
  const EARLIER = 6;
  function drawEarlier(logs) {
    const entries = P.earlier(logs, EARLIER);
    earlierBox.hidden = !entries.length;
    clear(chips).append(...entries.map((d) => {
      const b = h('button', { class: 'chip', type: 'button', 'aria-pressed': 'false', onclick: () => { fill(d); saveBtn.focus(); } }, `${d.name} ${P.amountText(d.amount, d.unit)}`);
      b.dataset.entry = JSON.stringify([P.keyOf(d.name), d.amount, d.unit]);
      return b;
    }));
    showLast();
  }
  async function loadEarlier() {
    // The last one of each is known already; the rest of the year comes a moment later.
    const last = known.map((p, i) => ({ id: -i, name: p.name, amount: p.last_amount, unit: p.last_unit, date: p.last, time: null }));
    drawEarlier(last);
    const generation = S.generation;
    try {
      const res = await api.peptides(addDays(todayStr(), -365), todayStr());
      known = res.peptides;
      if (generation === S.generation && dlg.open && !S.editing) drawEarlier([...last, ...res.logs]);
    } catch (err) { /* the last ones are enough */ }
  }

  function openSheet({ log = null, from = null, trigger = null } = {}) {
    S.editing = log;
    showError('');
    clear(chips);
    earlierBox.hidden = true;
    const start = log || from;
    nameInput.value = start ? start.name : '';
    amountInput.value = start ? String(start.amount) : '';
    unitSel.value = start ? start.unit : '';
    siteSel.value = log ? log.site : '';
    dateInput.value = log ? log.date : (KH.state.view === 'today' && shownDate && shownDate <= todayStr() ? shownDate : todayStr());
    dateInput.max = todayStr();
    timeInput.value = log ? (log.time || '') : (dateInput.value === todayStr() ? timeNow() : '');
    noteInput.value = log ? log.note : '';
    $('#sheet-peptide-title').textContent = log ? 'Edit log' : 'Log a peptide';
    showLast();
    sheets.open(dlg, trigger, start ? amountInput : known.length ? $('#sheet-peptide-title') : nameInput); // with earlier ones to tap, no keyboard covers them
    if (!log) loadEarlier();
  }

  sheets.onSubmit(form, async (e) => {
    e.preventDefault();
    if (S.busy || !dlg.open) return;
    const name = nameInput.value.trim(), raw = amountInput.value.trim().replace(',', '.');
    if (!name) { showError('Type the name.'); nameInput.focus(); return; }
    if (!/^(\d+\.?\d*|\.\d+)$/.test(raw) || !(Number(raw) > 0)) { showError('Type the amount as a number.'); amountInput.focus(); return; }
    if (!unitSel.value) { showError('Choose the unit.'); unitSel.focus(); return; } // never a guess: mg and mcg are a thousand times apart
    if (!dateInput.value) { showError('Choose the date.'); dateInput.focus(); return; }
    const body = { name, amount: Number(raw), unit: unitSel.value, site: siteSel.value, date: dateInput.value, time: timeInput.value || null, note: noteInput.value };
    const generation = S.generation, editing = S.editing;
    S.busy = true;
    saveBtn.disabled = true;
    try {
      const saved = editing ? await api.updatePeptide(editing.id, body) : await api.addPeptide(body);
      if (generation === S.generation && dlg.open) dlg.close();
      toast(editing ? 'Log updated' : 'Peptide logged', 'ok');
      live(`Saved ${saved.name} ${P.amountText(saved.amount, saved.unit)}.`);
      fresh = null;
      await reloadShown();
    } catch (err) {
      if (generation === S.generation && dlg.open && err && err.status === 400) showError(/not for insulin/.test(err.detail || '') ? 'This log is not for insulin. Keep that where your diabetes team asks you to.' : err.detail || err.message);
      else toastError(err);
    } finally {
      S.busy = false;
      saveBtn.disabled = false;
    }
  });

  // The names come from the last answer. From Profile or the page's own button they may not be loaded yet.
  const start = async (ev) => {
    const trigger = ev.currentTarget;
    if (!known.length) { try { known = (await api.peptides(todayStr(), todayStr())).peptides; } catch (e) { /* the sheet works without them */ } }
    openSheet({ trigger });
  };
  for (const id of ['#peptides-add', '#btn-peptide', '#pf-peptide-log', '#peptides-new']) $(id).addEventListener('click', start);
  $('#peptides-all').addEventListener('click', () => router.show('peptides'));
  $('#peptides-back').addEventListener('click', () => router.show('today'));
  router.register('peptides', loadPage);
  KH.peptides = { today: loadToday, add: loadAdd, open: openSheet };
})();
