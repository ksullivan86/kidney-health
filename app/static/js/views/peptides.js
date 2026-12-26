/* Kidney Diet Log — Peptides: the Today card, the sheet to log one, and the page with every log (design note 65).

   It records what the person took, as they type it. It never suggests, works out or judges an amount, has no mixing calculator, shows no
   estimated level, and says nothing about whether a peptide works or is safe. "Next" is the last date plus the days the person typed.

   * Out of the way: the Today card and Add → Peptide show only once something was logged. Anyone starts from Profile → Log a peptide.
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
  if (!dlg || !card || !page || !P) return;
  sheets.setup(dlg);

  const live = (text) => { const el = $('#peptides-live'); if (el) el.textContent = text; };
  const clock = (time) => (time ? KH.bodyUi.fmtTime(time) : '');
  const siteOf = (key) => (P.SITE_NAMES[key] || '');
  const whenText = (p) => [fmtDateShort(p.date), clock(p.time)].filter(Boolean).join(', ');
  const START = () => addDays(todayStr(), -3650);
  let known = []; // every peptide the person has logged, from the last answer

  // ---- one log --------------------------------------------------------------------------------------------------------------
  function logEl(r, { day = false, reload }) {
    const what = `${r.name} ${P.amountText(r.amount, r.unit)}, ${whenText(r)}`;
    const edit = h('button', { class: 'link-btn', type: 'button', 'aria-label': `Edit ${what}` }, 'Edit');
    const del = h('button', { class: 'link-btn danger-link', type: 'button', 'aria-label': `Delete ${what}` }, 'Delete');
    const actions = h('div', { class: 'glucose-actions' }, edit, del);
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
      $('#btn-peptide').hidden = !res.show;
      clear(cardBody);
      if (!res.show) return;
      const today = todayStr();
      cardBody.append(res.logs.length ? h('ul', { class: 'glucose-list' }, res.logs.map((r) => logEl(r, { reload: () => loadToday(shownDate || today) })))
        : h('p', { class: 'glucose-empty' }, 'Nothing logged for this day.'));
      const due = date === today ? res.peptides.filter((p) => p.next && p.next <= addDays(today, 1)) : [];
      if (due.length) cardBody.append(h('p', { class: 'pep-next' }, 'By your schedule: ', due.map((p) => `${p.name} ${nextText(p, today)}`).join('; '), '.'));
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
    res.peptides.forEach((p, i) => page.append(peptideCard(p, res.logs.filter((r) => P.keyOf(r.name) === P.keyOf(p.name)).reverse(), i, notices)));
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
    const facts = [['Last', [P.amountText(p.last_amount, p.last_unit), fmtDateShort(p.last), siteOf(p.last_site)].filter(Boolean).join(', ')],
      ['First', fmtDateShort(p.first)], ['Logged', `${p.count} ${p.count === 1 ? 'time' : 'times'}`]];
    if (p.next) facts.push(['Next by your schedule', nextText(p, today)]);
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
      h('div', { class: 'card-head' }, h('h2', { class: 'card-title', id }, p.name), h('button', { class: 'btn secondary', type: 'button', onclick: (ev) => openSheet({ name: p.name, trigger: ev.currentTarget }) }, 'Log it')),
      h('dl', { class: 'hh-facts' }, facts.map(([k, v]) => h('div', {}, h('dt', {}, k), h('dd', {}, v)))),
      h('div', { class: 'field' }, h('label', { for: `pep-every-${i}` }, 'I take it every (days)'), h('div', { class: 'pep-every' }, days, save), hint),
      reminderField(p, i, notices),
      h('button', { class: 'btn secondary', type: 'button', onclick: () => KH.views.history.openPeptide(p.name) }, 'See charts'), all);
  }

  // ---- the sheet --------------------------------------------------------------------------------------------------------------
  const form = $('#peptide-form'), nameInput = $('#peptide-name'), chips = $('#peptide-known'), amountInput = $('#peptide-amount'), unitSel = $('#peptide-unit'), siteSel = $('#peptide-site');
  const same = $('#peptide-same'), siteHint = $('#peptide-site-hint'), dateInput = $('#peptide-date'), timeInput = $('#peptide-time'), noteInput = $('#peptide-note');
  const errorBox = $('#peptide-error'), saveBtn = $('#peptide-save');
  const S = { editing: null, busy: false, generation: 0 };
  dlg.addEventListener('close', () => { S.generation++; });
  unitSel.append(h('option', { value: '' }, 'Unit'), ...P.UNITS.map((u) => h('option', { value: u }, u)));
  siteSel.append(...P.SITES.map(([k, name]) => h('option', { value: k }, name || 'Not recorded')));
  const showError = (text) => { errorBox.textContent = text; errorBox.hidden = !text; };
  const typedKnown = () => known.find((p) => P.keyOf(p.name) === P.keyOf(nameInput.value.trim().replace(/[ \t]+/g, ' ')));

  // What the person wrote last time, shown as their own record. It goes into the box only when they tap it.
  function showLast() {
    const p = S.editing ? null : typedKnown();
    same.hidden = !p;
    if (p) same.textContent = `Same as last time: ${P.amountText(p.last_amount, p.last_unit)}`;
    siteHint.textContent = p && p.last_site ? `Last time: ${siteOf(p.last_site)}, ${fmtDateShort(p.last)}` : '';
    for (const b of chips.children) b.setAttribute('aria-pressed', p && b.dataset.name === p.name ? 'true' : 'false');
  }
  function pick(p) { nameInput.value = p.name; unitSel.value = p.last_unit; showLast(); }
  same.addEventListener('click', () => { const p = typedKnown(); if (p) { amountInput.value = String(p.last_amount); unitSel.value = p.last_unit; amountInput.focus(); } });
  nameInput.addEventListener('input', showLast);
  nameInput.addEventListener('change', () => { const p = typedKnown(); if (p && !S.editing) unitSel.value = p.last_unit; });

  function openSheet({ log = null, name = '', trigger = null } = {}) {
    S.editing = log;
    showError('');
    clear(chips);
    chips.hidden = !!log || !known.length;
    if (!log) chips.append(...known.slice(0, 8).map((p) => { const b = h('button', { class: 'chip', type: 'button', 'aria-pressed': 'false', onclick: () => { pick(p); amountInput.focus(); } }, p.name); b.dataset.name = p.name; return b; }));
    nameInput.value = log ? log.name : '';
    amountInput.value = log ? String(log.amount) : '';
    unitSel.value = log ? log.unit : '';
    siteSel.value = log ? log.site : '';
    dateInput.value = log ? log.date : (shownDate && shownDate <= todayStr() ? shownDate : todayStr());
    dateInput.max = todayStr();
    timeInput.value = log ? (log.time || '') : (dateInput.value === todayStr() ? new Date().toTimeString().slice(0, 5) : '');
    noteInput.value = log ? log.note : '';
    $('#sheet-peptide-title').textContent = log ? 'Edit log' : 'Log a peptide';
    const one = !log && (known.find((p) => p.name === name) || (known.length === 1 ? known[0] : null));
    if (one) pick(one); else showLast();
    sheets.open(dlg, trigger);
    (one ? amountInput : nameInput).focus();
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
      await (KH.state.view === 'peptides' ? loadPage() : loadToday(shownDate || todayStr()));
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
  KH.peptides = { today: loadToday, open: openSheet };
})();
