/* Kidney Diet Log — Blood sugar: the Today card, the add / edit sheet and the Trends chart (design note 54).

   The app records a reading and shows the range it is in, as words and a colour: Very low, Low, In range, High, Very high
   (KH.glucoseRules; the server sends `band` too). It never names a dose, never gives advice and never warns against
   treating a low. A low reading shows a link to the handbook page on treating a low.

   * Out of the way for everyone else: the Today card, Add → Blood sugar and the Trends chart show only when the server says
     `show` (diabetes in the profile, or a saved reading). Anyone can start from Settings → Profile → Log a blood sugar reading
     (owner, 2026-12-19: not "front and center when not everyone will use it").
   * mg/dL or mmol/L: the person's choice, kept on this device (localStorage). The server stores mg/dL.
   * Readings are not kept offline and are not part of a share with the Care team yet.

   All text goes in with textContent (h() children), never as HTML; no inline script or style. */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, $, clear, api, toast, toastError, sheets } = KH;
  const G = KH.glucoseRules;
  const { todayStr, fmtDateShort, fmtMonthDay } = KH.util;

  const dlg = $('#sheet-glucose');
  const card = $('#glucose-today');
  const todayBody = $('#glucose-today-body');
  const addBtn = $('#glucose-add');
  if (!dlg || !card || !todayBody || !addBtn || !G) return;
  sheets.setup(dlg);

  const UNIT_KEY = 'kh.glucoseUnit';
  const LOW_PAGE = '/learn/t1d/treating-a-low/';
  const unit = () => { try { return localStorage.getItem(UNIT_KEY) === 'mmol' ? 'mmol' : 'mg'; } catch (e) { return 'mg'; } };
  const setUnit = (u) => { try { localStorage.setItem(UNIT_KEY, u); } catch (e) { /* private mode: the choice lasts this page */ } KH.prefChanged(); };
  const live = (text) => { const el = $('#glucose-live'); if (el) el.textContent = text; };
  const message = (text) => h('p', { class: 'glucose-empty' }, text);
  const valueText = (r) => G.shown(r, unit());
  const contextText = (r) => G.CONTEXT_NAMES[r.context] || '';

  function lowLink() {
    const target = KH.learn ? KH.learn.href(LOW_PAGE) : null;
    if (!target) return null;
    return h('p', { class: 'glucose-low-link' },
      h('a', { class: 'learn-more', href: target, target: '_blank', rel: 'noopener' }, 'Treating a low',
        h('span', { class: 'sr-only' }, ' (opens in a new tab)')));
  }

  // ---- Today --------------------------------------------------------------------------------------------------------
  let shownDate = null;
  let todayReq = 0;

  function entryEl(r) {
    const what = `${valueText(r)}, ${r.band_label}, ${fmtDateShort(r.date)}${r.time ? ` ${r.time}` : ''}`;
    const edit = h('button', { class: 'link-btn', type: 'button', 'aria-label': `Edit ${what}` }, 'Edit');
    const del = h('button', { class: 'link-btn danger-link', type: 'button', 'aria-label': `Delete ${what}` }, 'Delete');
    const actions = h('div', { class: 'glucose-actions' }, edit, del);
    edit.addEventListener('click', (ev) => openSheet({ reading: r, trigger: ev.currentTarget }));
    del.addEventListener('click', (ev) => KH.confirm.inline(actions, ev.currentTarget, {
      message: `Delete ${valueText(r)} from ${fmtDateShort(r.date)}?`,
      onConfirm: async () => {
        await api.deleteGlucose(r.id);
        toast('Reading deleted', 'ok');
        live(`Deleted ${what}.`);
        await loadToday(shownDate || todayStr());
        return true;
      },
    }));
    return h('li', { class: 'glucose-item' },
      h('div', { class: 'glucose-main' },
        h('span', { class: 'glucose-value' }, valueText(r)),
        h('span', { class: `glucose-band band-${r.band}` }, r.band_label),
        h('span', { class: 'glucose-when' }, [r.time, contextText(r)].filter(Boolean).join(' · ')),
        actions),
      r.note ? h('p', { class: 'glucose-note' }, r.note) : null);
  }

  function renderToday(res) {
    card.hidden = !res.show;
    const addTab = $('#btn-glucose');
    if (addTab) addTab.hidden = !res.show;
    clear(todayBody);
    const rows = res.readings || [];
    if (!rows.length) { todayBody.append(message('No readings for this day.')); return; }
    todayBody.append(h('ul', { class: 'glucose-list' }, rows.map(entryEl)));
    if (rows.some((r) => G.isLow(r.band))) { const link = lowLink(); if (link) todayBody.append(link); }
  }

  async function loadToday(date) {
    const req = ++todayReq;
    shownDate = date;
    addBtn.disabled = date > todayStr();
    try {
      const res = await api.glucose(date, date);
      if (req !== todayReq) return;
      renderToday(res);
    } catch (err) {
      if (req !== todayReq) return;
      if (card.hidden) return; // nobody who has not used it sees an error about it
      clear(todayBody).append(message(err && err.status ? 'Readings could not be loaded.' : 'Readings need a connection to your server, and there is none right now.'),
        h('button', { class: 'link-btn', type: 'button', onclick: () => loadToday(date) }, 'Try again'));
    }
  }

  // ---- the sheet ----------------------------------------------------------------------------------------------------
  const form = $('#glucose-form');
  const valueInput = $('#glucose-value');
  const bandHint = $('#glucose-band');
  const contextSel = $('#glucose-context');
  const dateInput = $('#glucose-date');
  const timeInput = $('#glucose-time');
  const noteInput = $('#glucose-note');
  const errorBox = $('#glucose-error');
  const saveBtn = $('#glucose-save');
  const S = { editing: null, busy: false, generation: 0 };
  dlg.addEventListener('close', () => { S.generation++; });

  contextSel.append(...G.CONTEXTS.map(([key, name]) => h('option', { value: key }, name)));

  const showError = (text) => { errorBox.textContent = text; errorBox.hidden = !text; };
  const chosenUnit = () => { const r = $('input[name="glucose-unit"]:checked', form); return r ? r.value : unit(); };
  // The typed number in mg/dL, or null when it is not a number.
  function typedMgDl() {
    const raw = String(valueInput.value || '').trim().replace(',', '.');
    if (!/^\d+(\.\d+)?$/.test(raw)) return null;
    const n = Number(raw);
    return chosenUnit() === 'mmol' ? G.toMgDl(n) : n;
  }
  function updateBand() {
    const mg = typedMgDl();
    if (mg == null || mg < G.LIMITS.min_mg_dl || mg > G.LIMITS.max_mg_dl) { bandHint.textContent = ''; bandHint.className = 'hint'; return; }
    const [key, words] = G.band(mg);
    bandHint.textContent = words;
    bandHint.className = `hint glucose-band band-${key}`;
  }
  valueInput.addEventListener('input', updateBand);
  form.addEventListener('change', (ev) => {
    if (ev.target && ev.target.name === 'glucose-unit') {
      const before = ev.target.value === 'mmol' ? 'mg' : 'mmol';
      const raw = Number(String(valueInput.value || '').trim().replace(',', '.'));
      if (valueInput.value && Number.isFinite(raw)) {
        valueInput.value = String(ev.target.value === 'mmol' ? G.toMmol(raw) : Math.round(G.toMgDl(raw)));
      }
      setUnit(ev.target.value);
      void before;
      updateBand();
    }
  });

  function openSheet({ reading = null, trigger = null } = {}) {
    S.editing = reading;
    showError('');
    const u = unit();
    for (const r of form.querySelectorAll('input[name="glucose-unit"]')) r.checked = r.value === u;
    valueInput.value = reading ? String(u === 'mmol' ? reading.mmol_l : reading.mg_dl) : '';
    contextSel.value = reading ? reading.context : 'fasting';
    dateInput.value = reading ? reading.date : (shownDate && shownDate <= todayStr() ? shownDate : todayStr());
    dateInput.max = todayStr();
    timeInput.value = reading ? (reading.time || '') : (dateInput.value === todayStr() ? new Date().toTimeString().slice(0, 5) : '');
    noteInput.value = reading ? reading.note : '';
    $('#sheet-glucose-title').textContent = reading ? 'Edit blood sugar' : 'Blood sugar';
    updateBand();
    sheets.open(dlg, trigger);
    valueInput.focus();
  }

  sheets.onSubmit(form, async (e) => {
    e.preventDefault();
    if (S.busy || !dlg.open) return;
    const mg = typedMgDl();
    if (mg == null) { showError('Type the reading as a number.'); valueInput.focus(); return; }
    if (mg < G.LIMITS.min_mg_dl || mg > G.LIMITS.max_mg_dl) {
      showError(chosenUnit() === 'mmol' ? 'Type a reading from 1.1 to 33.3 mmol/L.' : 'Type a reading from 20 to 600 mg/dL.');
      valueInput.focus(); return;
    }
    if (!dateInput.value) { showError('Choose the date.'); dateInput.focus(); return; }
    const body = { date: dateInput.value, time: timeInput.value || null, mg_dl: mg, context: contextSel.value, note: noteInput.value };
    const generation = S.generation;
    const editing = S.editing;
    S.busy = true;
    saveBtn.disabled = true;
    try {
      const saved = editing ? await api.updateGlucose(editing.id, body) : await api.addGlucose(body);
      if (generation === S.generation && dlg.open) dlg.close();
      toast(editing ? 'Reading updated' : 'Reading saved', 'ok');
      live(`${editing ? 'Updated' : 'Saved'} ${valueText(saved)}, ${saved.band_label}.`);
      await loadToday(shownDate || todayStr());
    } catch (err) {
      if (generation === S.generation && dlg.open && err && err.status === 400) showError(err.detail || err.message);
      else toastError(err);
    } finally {
      S.busy = false;
      saveBtn.disabled = false;
    }
  });

  addBtn.addEventListener('click', (ev) => openSheet({ trigger: ev.currentTarget }));
  const addTabBtn = $('#btn-glucose');
  if (addTabBtn) addTabBtn.addEventListener('click', (ev) => openSheet({ trigger: ev.currentTarget }));
  const profileBtn = $('#pf-glucose-log');
  if (profileBtn) profileBtn.addEventListener('click', (ev) => openSheet({ trigger: ev.currentTarget }));

  // ---- Trends -------------------------------------------------------------------------------------------------------
  const trendsCard = $('#glucose-trends');
  const trendsBody = $('#glucose-trends-body');
  let trendsReq = 0;
  const SVG = 'http://www.w3.org/2000/svg';
  const svgEl = (tag, attrs) => { const el = document.createElementNS(SVG, tag); for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v)); return el; };

  function chart(rows, start, end) {
    const W = 320, H = 140, PAD = 6;
    const top = 300, bottom = 40;
    const days = Math.max(1, KH.util.daysBetween(start, end));
    const x = (r) => PAD + ((KH.util.daysBetween(start, r.date) + (r.time ? (Number(r.time.slice(0, 2)) * 60 + Number(r.time.slice(3))) / 1440 : 0.5)) / (days + 1)) * (W - 2 * PAD);
    const y = (mg) => PAD + (1 - (Math.min(top, Math.max(bottom, mg)) - bottom) / (top - bottom)) * (H - 2 * PAD);
    const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, class: 'glucose-chart', 'aria-hidden': 'true', focusable: 'false' });
    svg.append(svgEl('rect', { x: 0, y: y(180), width: W, height: y(70) - y(180), class: 'glucose-range' }));
    for (const r of rows) svg.append(svgEl('circle', { cx: x(r).toFixed(1), cy: y(r.mg_dl).toFixed(1), r: 3.5, class: `glucose-dot band-${r.band}` }));
    return svg;
  }

  /** Js/views/trends.js calls this with the period; `source` (someone's share) hides the card: readings are not shared yet. */
  async function trends(start, end, source = null) {
    if (!trendsCard) return;
    const req = ++trendsReq;
    if (source) { trendsCard.hidden = true; return; }
    try {
      const res = await api.glucose(start, end);
      if (req !== trendsReq) return;
      trendsCard.hidden = !res.show;
      const rows = res.readings || [];
      clear(trendsBody);
      const sub = $('#glucose-trends-sub');
      if (!rows.length) { if (sub) sub.textContent = ''; trendsBody.append(message('No readings in this period.')); return; }
      const inRange = rows.filter((r) => r.band === 'in_range').length;
      if (sub) sub.textContent = `${rows.length} ${rows.length === 1 ? 'reading' : 'readings'}, ${inRange} in range (70 to 180 mg/dL)`;
      const counts = G.BAND_EDGES.map(([k, w]) => [k, w]).concat([['very_high', 'Very high']])
        .map(([k, w]) => [w, rows.filter((r) => r.band === k).length]).filter(([, n]) => n);
      trendsBody.append(chart(rows, start, end),
        h('p', { class: 'glucose-axis', 'aria-hidden': 'true' }, h('span', {}, fmtMonthDay(start)), h('span', {}, fmtMonthDay(end))),
        h('p', { class: 'glucose-counts' }, counts.map(([w, n]) => `${w}: ${n}`).join(' · ')),
        h('details', { class: 'glucose-table' }, h('summary', {}, 'Every reading'),
          h('ul', { class: 'glucose-list' }, rows.slice().reverse().map((r) => h('li', { class: 'glucose-item' },
            h('div', { class: 'glucose-main' }, h('span', { class: 'glucose-value' }, valueText(r)),
              h('span', { class: `glucose-band band-${r.band}` }, r.band_label),
              h('span', { class: 'glucose-when' }, [fmtDateShort(r.date), r.time, contextText(r)].filter(Boolean).join(' · '))))))));
    } catch (err) {
      if (req !== trendsReq) return;
      trendsCard.hidden = true;
    }
  }

  // The app opens on Add, so Add → Blood sugar cannot wait for Today to be opened first.
  const loadAdd = async () => { if (shownDate === null) await loadToday(todayStr()); };
  KH.glucose = { today: loadToday, add: loadAdd, trends, open: openSheet };
})();
