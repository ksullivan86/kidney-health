/* Kidney Diet Log — "Left some" on a logged food (design note 52; owner, 2026-12-19: "if I get a new york steak weigh it and log
   it and then I don't eat the fat, I'd want to log the weight of the fat that was left so it could be subtracted").

   In the entry sheet's edit mode: Left some opens a small panel. The person weighs what is left (the kitchen scale fills the
   grams, js/views/scale.js) or types it, and says what it is: some of the same food, or another food found in the food list
   (trimmed fat, skin), whose own numbers come off. POST /api/log/{id}/left with the entry's version; Undo is DELETE. Both close
   the sheet and reload the day, so nothing is edited on a stale copy. The maths is the server's (app/left.py); the demo and the
   iPhone app answer the same routes (js/mock/log.js). Nothing here looks at `purpose`: a low treatment works like any food. */
(() => {
  'use strict';
  const KH = window.KH;
  const $ = (sel) => document.querySelector(sel);
  const dlg = $('#sheet-entry');
  const part = $('#entry-left-part');
  if (!dlg || !part) return;
  const { h, api, toast, toastError } = KH;
  const { fmtNum } = KH.rules;
  const panel = $('#entry-left');
  const openBtn = $('#entry-left-open');
  const undoBtn = $('#entry-left-undo');
  const summary = $('#entry-left-summary');
  const grams = $('#entry-left-g');
  const other = $('#entry-left-other');
  const foodPart = $('#entry-left-food');
  const q = $('#entry-left-q');
  const results = $('#entry-left-results');
  const chosenEl = $('#entry-left-chosen');
  const statusEl = $('#entry-left-status');
  const saveBtn = $('#entry-left-save');
  const st = { entry: null, chosen: null, busy: false, searchTurn: 0, timer: null };

  const g = (v) => `${fmtNum(v, 'fluid_ml')} g`;
  const say = (text) => { statusEl.textContent = text || ''; };

  // What the entry shows when something was left: "Weighed 300 g. 40 g of Beef fat, trimmed was left."
  function summaryText(e) {
    if (e.weighed_g == null || e.left_g == null) return '';
    const what = e.left_food_name ? ` of ${e.left_food_name}` : '';
    return `Weighed ${g(e.weighed_g)}. ${g(e.left_g)}${what} was left.`;
  }

  function closePanel() {
    panel.hidden = true;
    openBtn.hidden = false;
    if (KH.scale && KH.scale.leftClose) KH.scale.leftClose();
  }

  // add.js calls this each time the entry sheet opens. Only a saved entry of this person can have something left.
  function opened(mode, entry) {
    st.entry = mode === 'edit' && entry && entry.id != null && !entry.pending && typeof entry.version === 'string' ? entry : null;
    st.chosen = null; st.searchTurn += 1;
    part.hidden = !st.entry;
    panel.hidden = true;
    grams.value = ''; q.value = ''; results.replaceChildren(); chosenEl.hidden = true; chosenEl.textContent = '';
    $('#entry-left-same').checked = true; foodPart.hidden = true;
    say('');
    if (!st.entry) return;
    const text = summaryText(st.entry);
    summary.textContent = text;
    summary.hidden = !text;
    undoBtn.hidden = !text;
    openBtn.hidden = false;
    openBtn.textContent = text ? 'Change what was left' : 'Left some';
  }

  function openPanel() {
    if (!st.entry) return;
    panel.hidden = false;
    openBtn.hidden = true;
    if (st.entry.left_g != null) grams.value = String(st.entry.left_g);
    if (KH.scale && KH.scale.leftOpened) KH.scale.leftOpened();
    grams.focus();
  }

  function kindChanged() {
    foodPart.hidden = !other.checked;
    if (other.checked) q.focus();
  }

  function choose(food) {
    st.chosen = food;
    results.replaceChildren();
    chosenEl.hidden = false;
    chosenEl.textContent = `It is: ${food.name}`;
    say('');
  }

  async function search() {
    const text = q.value.trim();
    const turn = ++st.searchTurn;
    if (text.length < 2) { results.replaceChildren(); return; }
    let found = [];
    try { found = ((await api.foods({ q: text, limit: 8 })) || {}).foods || []; } catch (e) { if (turn === st.searchTurn) say('The food list could not be searched. Try again.'); return; }
    if (turn !== st.searchTurn || panel.hidden) return;
    const mine = st.entry ? st.entry.food_id : null;
    results.replaceChildren(...found.filter((f) => f.id !== mine).map((f) => h('button', { type: 'button', class: 'btn secondary', onclick: () => choose(f) }, f.name, KH.foodSource.warn(f))));
    if (!results.childElementCount) say('Nothing found. Try another word.'); else say('');
  }

  async function save() {
    const e = st.entry;
    if (!e || st.busy) return;
    const left = Number(grams.value);
    if (!(left > 0 && left <= 100000)) { say('Enter the weight of what is left, in grams.'); grams.focus(); return; }
    const was = e.weighed_g != null ? e.weighed_g : e.grams;
    if (was != null && left >= was) { say(`That is as much as was logged (${g(was)}). Enter less, or delete the entry.`); grams.focus(); return; }
    if (other.checked && !st.chosen) { say('Find and choose what is left, or pick "Some of the same food".'); q.focus(); return; }
    const body = { grams: left };
    if (other.checked) body.food_id = st.chosen.id;
    st.busy = true; saveBtn.disabled = true; say('Taking it off…');
    try {
      const updated = await api.leftSome(e.id, body, e);
      dlg.close();
      toast(`${g(left)}${other.checked ? ` of ${st.chosen.name}` : ''} taken off ${updated.food_name}`, 'ok');
      KH.state.dayLoadedFor = null;
      KH.views.today.loadDay();
    } catch (err) {
      say(err && err.status === 412 ? 'This entry was changed on another device. Close it and open it again.' : (err && err.detail) || 'It could not be saved. Try again.');
    } finally {
      st.busy = false; saveBtn.disabled = false;
    }
  }

  async function undo() {
    const e = st.entry;
    if (!e || st.busy) return;
    st.busy = true; undoBtn.disabled = true;
    try {
      const back = await api.undoLeft(e.id, e);
      dlg.close();
      toast(`${back.food_name} is back to ${g(back.grams)}`, 'ok');
      KH.state.dayLoadedFor = null;
      KH.views.today.loadDay();
    } catch (err) {
      toastError(err);
    } finally {
      st.busy = false; undoBtn.disabled = false;
    }
  }

  openBtn.addEventListener('click', openPanel);
  $('#entry-left-cancel').addEventListener('click', () => { closePanel(); openBtn.focus(); });
  $('#entry-left-same').addEventListener('change', kindChanged);
  other.addEventListener('change', kindChanged);
  q.addEventListener('input', () => { clearTimeout(st.timer); st.timer = setTimeout(search, 250); });
  saveBtn.addEventListener('click', save);
  undoBtn.addEventListener('click', undo);
  // Enter in these fields would save the whole entry: here it does the panel's own step instead.
  for (const field of [grams, q]) {
    field.addEventListener('keydown', (ev) => {
      if (ev.key !== 'Enter') return;
      ev.preventDefault();
      if (field === grams) save(); else search();
    });
  }
  dlg.addEventListener('close', () => { st.entry = null; st.searchTurn += 1; clearTimeout(st.timer); panel.hidden = true; });

  KH.left = { opened, summaryText };
})();
