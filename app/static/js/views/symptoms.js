/* Kidney Diet Log — Symptoms: the Today card, the add / edit sheet and the Trends list (ARCHITECTURE.md "Symptoms log").

   The app records a symptom with a date and a severity and shows it back. It never says what a symptom means, never
   names a cause and never suggests a treatment. The one thing it adds is a pointer: a symptom that the handbook's Get
   help now page lists as a warning sign carries the handbook's own words and a link to that page (the server sends
   them in `red_flag`; js/engine/symptoms.js is the demo's copy). A severe one is shown as a block that stands out and is
   listed first.

   * Today (js/views/today.js starts KH.symptoms.today(date) independently of food): the day's symptoms, Edit and Delete
     for each, and Add, which opens the sheet. Nothing is saved until Save. Days after today cannot be added to.
   * Trends (js/views/trends.js calls KH.symptoms.trends(start, end)): one row per symptom with the number of days, the
     worst severity, a strip of marks over the period (a mark's height is its severity; the dates and the words are
     under it, so nothing depends on colour or on seeing the strip) and the same handbook line. No chart library.
   * Symptoms are not kept offline: a save needs the connection to the server, and the card says so when it cannot load.

   All text goes in with textContent (h() children), never as HTML; no inline script or style. */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, $, clear, api, toast, toastError, sheets } = KH;
  const R = KH.symptomRules;
  const { ratingIcon } = KH.ui;
  const { todayStr, addDays, daysBetween, fmtDateShort, fmtMonthDay } = KH.util;

  const dlg = $('#sheet-symptom');
  const todayBody = $('#symptoms-today-body');
  const addBtn = $('#symptoms-add');
  if (!dlg || !todayBody || !addBtn || !R) return;
  sheets.setup(dlg);

  const live = (text) => { const el = $('#symptoms-live'); if (el) el.textContent = text; };
  const lower = (s) => String(s).toLowerCase();
  const message = (text) => h('p', { class: 'symptoms-empty' }, text);
  const sevWord = (n, key = '') => lower(R.levelLabel(key, n));
  // "Mood, good", "Swelling, mild", or only "Note".
  const what = (s) => (s.severity_label ? `${s.name}, ${lower(s.severity_label)}` : s.name);

  // ---- the handbook's line ------------------------------------------------------------------------------------------
  // `rf` is the server's red_flag: { level, text, href, link_text, prominent }. The link goes where the handbook is
  // served (or published); with no handbook there is no link and the line still names the handbook's heading.
  function flagEl(rf) {
    const target = KH.learn ? KH.learn.href(rf.href) : null;
    const link = target ? h('a', { class: 'learn-more', href: target, target: '_blank', rel: 'noopener' }, rf.link_text, h('span', { class: 'sr-only' }, ' (opens in a new tab)')) : null;
    return h('p', { class: `sym-flag${rf.prominent ? ' prominent' : ''}` },
      ratingIcon(rf.prominent ? 'over' : 'caution', { decorative: true }),
      h('span', {}, rf.prominent ? h('b', {}, 'Severe. ') : null, rf.text, link ? [' ', link] : null));
  }

  // ---- Today --------------------------------------------------------------------------------------------------------
  let shownDate = null;
  let todayReq = 0;

  function entryEl(s) {
    const whatText = `${what(s)}, ${fmtDateShort(s.date)}`;
    const edit = h('button', { class: 'link-btn', type: 'button', 'aria-label': `Edit ${whatText}` }, 'Edit');
    const del = h('button', { class: 'link-btn danger-link', type: 'button', 'aria-label': `Delete ${whatText}` }, 'Delete');
    const actions = h('div', { class: 'sym-actions' }, edit, del);
    edit.addEventListener('click', (ev) => openSheet({ symptom: s, trigger: ev.currentTarget }));
    del.addEventListener('click', (ev) => KH.confirm.inline(actions, ev.currentTarget, {
      message: `Delete ${what(s)} from ${fmtDateShort(s.date)}?`,
      onConfirm: async () => {
        await api.deleteSymptom(s.id);
        toast('Deleted', 'ok');
        live(`Deleted ${whatText}.`);
        await loadToday(shownDate || todayStr());
        const heading = $('#symptoms-today-h');
        if (heading) { heading.setAttribute('tabindex', '-1'); heading.focus(); }
        return true;
      },
    }));
    return h('li', { class: 'sym-item' },
      h('div', { class: 'sym-main' }, h('span', { class: 'sym-name' }, s.name), (s.severity_label ? h('span', { class: `sym-sev ${R.isJournal(s.symptom) ? `lvl-${s.severity}` : `sev-${s.severity}`}` }, s.severity_label) : null), actions),
      s.note ? h('p', { class: 'sym-note' }, s.note) : null,
      s.red_flag ? flagEl(s.red_flag) : null);
  }

  function renderToday(rows) {
    clear(todayBody);
    if (!rows.length) { todayBody.append(message('Nothing in the journal for this day. Add a note, your mood, energy, sleep or a symptom.')); return; }
    const first = (s) => (s.red_flag && s.red_flag.prominent ? 0 : 1);
    const sorted = rows.slice().sort((a, b) => (first(a) - first(b)) || (a.id - b.id));
    todayBody.append(h('ul', { class: 'sym-list' }, sorted.map(entryEl)));
  }

  async function loadToday(date) {
    const req = ++todayReq;
    shownDate = date;
    const future = date > todayStr();
    addBtn.disabled = future;
    if (future) {
      clear(todayBody).append(message('You can write in the journal for today and for days that have passed.'));
      return;
    }
    clear(todayBody).append(h('p', { class: 'symptoms-empty', id: 'symptoms-today-loading' }, 'Loading the journal…'));
    try {
      const res = await api.symptoms(date, date);
      if (req !== todayReq) return;
      renderToday(res.symptoms || []);
    } catch (err) {
      if (req !== todayReq) return;
      clear(todayBody).append(message(err && err.status ? 'The journal could not be loaded.' : 'The journal needs a connection to your server, and there is none right now.'),
        h('button', { class: 'link-btn', type: 'button', onclick: () => loadToday(date) }, 'Try again'));
    }
  }

  // ---- the sheet ----------------------------------------------------------------------------------------------------
  // A save for a sheet that was closed or reopened since: leave that sheet alone, but say it failed (the person may think it saved).
  const lateFailed = (err) => { if (!err || !err.handled) toast('An earlier save did not go through. Check it and try again.', 'error'); };
  const form = $('#symptom-form');
  const kind = $('#symptom-kind');
  const labelField = $('#symptom-label-field');
  const labelInput = $('#symptom-label');
  const sevGroup = $('#symptom-severity');
  const dateInput = $('#symptom-date');
  const noteInput = $('#symptom-note');
  const flagBox = $('#symptom-flag');
  const errorBox = $('#symptom-error');
  const saveBtn = $('#symptom-save');
  const S = { editing: null, busy: false, generation: 0 };
  dlg.addEventListener('close', () => { S.generation++; });
  function lockFields(locked) {
    for (const field of form.querySelectorAll('input, select, textarea')) field.disabled = locked;
  }

  // The Journal's own kinds first, then the symptoms (owner, 2026-12-19: symptoms are one optional kind of entry).
  kind.append(h('option', { value: '' }, 'Choose one'),
    h('optgroup', { label: 'Journal' }, ...R.SYMPTOMS.filter(([key]) => R.isJournal(key)).map(([key, name]) => h('option', { value: key }, name))),
    h('optgroup', { label: 'Symptom' }, ...R.SYMPTOMS.filter(([key]) => !R.isJournal(key)).map(([key, name]) => h('option', { value: key }, key === 'other' ? 'Other symptom (name it)' : name))));

  const severity = () => { const r = $('input:checked', sevGroup); return r ? Number(r.value) : 0; };
  const setSeverity = (n) => { for (const r of sevGroup.querySelectorAll('input')) r.checked = Number(r.value) === n; };
  const showError = (text) => { errorBox.textContent = text || ''; errorBox.hidden = !text; };

  // What the handbook says about the chosen symptom, before it is saved (the same line the list shows afterwards).
  const sevLabels = () => [...sevGroup.querySelectorAll('label')];  // read when the kind changes, not at load
  function syncForm() {
    labelField.hidden = kind.value !== 'other';
    // A note has no level; mood, energy and sleep say Low / OK / Good (3 the best); a symptom says Mild / Moderate / Severe.
    const key = kind.value;
    $('#symptom-severity-field').hidden = key === 'note';
    $('#symptom-severity-legend').textContent = R.isJournal(key) ? 'How was it?' : 'Severity';
    sevLabels().forEach((l, i) => { l.textContent = R.levelLabel(R.isJournal(key) ? key : '', i + 1); });
    $('#symptom-note-label').textContent = key === 'note' ? 'Note' : 'Note (optional)';
    clear(flagBox);
    const rf = R.redFlag(kind.value, severity());
    if (rf) flagBox.append(flagEl(rf));
  }
  kind.addEventListener('change', syncForm);
  sevGroup.addEventListener('change', syncForm);

  function openSheet({ symptom = null, trigger = null } = {}) {
    S.generation++;
    S.editing = symptom;
    $('#sheet-symptom-title').textContent = symptom ? 'Edit journal entry' : 'Add to the journal';
    kind.value = symptom ? symptom.symptom : '';
    labelInput.value = symptom ? symptom.label : '';
    setSeverity(symptom ? symptom.severity : 0);
    const day = shownDate && shownDate <= todayStr() ? shownDate : todayStr();
    dateInput.value = symptom ? symptom.date : day;
    dateInput.max = todayStr();
    noteInput.value = symptom ? symptom.note : '';
    showError('');
    lockFields(false);
    saveBtn.disabled = S.busy;
    syncForm();
    sheets.open(dlg, trigger, kind);
  }
  addBtn.addEventListener('click', (ev) => openSheet({ trigger: ev.currentTarget }));

  sheets.onSubmit(form, async (e) => {
    e.preventDefault();
    if (S.busy) return;
    if (!dlg.open) return;
    const key = kind.value;
    if (!R.KEYS.includes(key)) { showError('Choose what it is: a note, mood, energy, sleep or a symptom.'); kind.focus(); return; }
    if (key === 'other' && !labelInput.value.trim()) { showError('Name the symptom, for example dry mouth.'); labelInput.focus(); return; }
    if (key === 'note' && !noteInput.value.trim()) { showError('Write the note.'); noteInput.focus(); return; }
    if (key !== 'note' && !severity()) {
      showError(R.isJournal(key) ? 'Choose how it was.' : 'Choose how bad it is: mild, moderate or severe.'); $('input', sevGroup).focus(); return;
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(dateInput.value)) { showError('Choose the date.'); dateInput.focus(); return; }
    const body = { date: dateInput.value, symptom: key, severity: key === 'note' ? 1 : severity(), note: noteInput.value };
    if (key === 'other') body.label = labelInput.value;
    const editing = S.editing;
    const generation = S.generation;
    const current = () => dlg.open && S.generation === generation;
    S.busy = true;
    lockFields(true);
    saveBtn.disabled = true;
    showError('');
    try {
      const saved = editing ? await api.updateSymptom(editing.id, body) : await api.addSymptom(body);
      if (!current()) { await loadToday(shownDate || todayStr()); return; }
      dlg.close();
      toast(editing ? 'Updated' : 'Saved to the journal', 'ok');
      live(`${editing ? 'Updated' : 'Saved'} ${what(saved)}, ${fmtDateShort(saved.date)}.`);
      await loadToday(shownDate || todayStr());
    } catch (err) {
      if (current()) {
        if (err && err.status === 400) showError(err.detail || err.message);
        else toastError(err);
      } else lateFailed(err);
    } finally {
      S.busy = false;
      if (current()) lockFields(false);
      saveBtn.disabled = false;
    }
  });

  // ---- Trends -------------------------------------------------------------------------------------------------------
  let trendsReq = 0;

  function groupEl(g, start, end) {
    const marks = [];
    const byDate = new Map(g.days.map((d) => [d.date, d.severity]));
    for (let day = start; day <= end; day = addDays(day, 1)) marks.push(h('i', { 'data-sev': byDate.get(day) || null }));
    const dates = g.days.map((d) => `${fmtMonthDay(d.date)} ${sevWord(d.severity)}`).join(', ');
    return h('li', { class: 'sym-group' },
      h('div', { class: 'sym-group-head' },
        h('span', { class: 'sym-group-name' }, g.name),
        h('span', { class: 'sym-group-count' }, `${g.dayCount} ${g.dayCount === 1 ? 'day' : 'days'}, worst: ${sevWord(g.worst)}`)),
      h('div', { class: 'sym-strip', 'aria-hidden': 'true' }, marks),
      h('p', { class: 'sym-axis', 'aria-hidden': 'true' }, h('span', {}, fmtMonthDay(start)), h('span', {}, fmtMonthDay(end))),
      h('p', { class: 'sym-dates' }, dates),
      g.red_flag ? flagEl(g.red_flag) : null);
  }

  /** `source`: someone's share (js/views/trends.js shared mode), read with its own routes; null for the person's own. */
  async function trends(start, end, source = null) {
    const body = $('#symptoms-trends-body');
    const sub = $('#symptoms-trends-sub');
    if (!body) return;
    const req = ++trendsReq;
    clear(body).append(h('p', { class: 'symptoms-empty', role: 'status' }, 'Loading symptoms…'));
    const days = daysBetween(start, end) + 1;
    if (sub) sub.textContent = `last ${days} days`;
    if (source && !(source.areas || []).includes('symptoms')) {
      clear(body).append(message(`${source.name} has not shared their symptoms with you.`));
      return;
    }
    try {
      const res = await (source ? source.reads : api).symptoms(start, end);
      if (req !== trendsReq) return;
      const groups = R.summarise(res.symptoms || []);
      clear(body);
      if (!groups.length) { body.append(message(source ? 'No symptoms recorded in this period.' : 'No symptoms recorded in this period. You can add them on Today.')); return; }
      const first = (g) => (g.red_flag && g.red_flag.prominent ? 0 : 1);
      groups.sort((a, b) => first(a) - first(b)); // a stable sort: the rest stay most days first
      body.append(h('ul', { class: 'sym-groups' }, groups.map((g) => groupEl(g, start, end))));
    } catch (err) {
      if (req !== trendsReq) return;
      clear(body).append(message(err && err.status ? 'Symptoms could not be loaded.' : 'Symptoms need a connection to your server, and there is none right now.'),
        h('button', { class: 'btn secondary', type: 'button', onclick: () => trends(start, end, source) }, 'Retry'));
    }
  }

  // flagEl: the handbook's line, drawn the same way for the Visit prep page (js/views/visit.js).
  KH.symptoms = { today: loadToday, trends, open: openSheet, flagEl };
})();
