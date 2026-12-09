/* Kidney Diet Log — the kitchen scale in the food entry sheet (ROADMAP "A kitchen scale that fills in the grams").

   "Use the kitchen scale" under Grams opens a small panel: the live weight, Zero, and Done. When the weight holds still
   (KH.scaleEngine.steady) the grams fill in by themselves, as if typed, so the servings and the "For this amount" preview follow.
   Nothing is saved until the person presses the sheet's own button.

   Where the weight comes from is the API's business: GET /api/scale on a server (a Wi-Fi scale on its home network, shared by the
   household); in the iPhone app js/mock/scale.js answers the same route from the server's scale or the phone's own Bluetooth; the
   demo has a pretend scale. The panel asks GET /api/scale?live=true about 4 times a second while it is open and visible, and lets
   go of the scale when it closes, so the next person can use it.

   Taking turns: the panel holds the scale (POST /api/scale/claim). If someone else holds it, it says who and offers Take over.
   The iPhone app's own Bluetooth asks the person nothing until they open the panel. */
(() => {
  'use strict';
  const KH = window.KH;
  const $ = (sel) => document.querySelector(sel);
  const POLL_MS = 250;

  const dlg = $('#sheet-entry');
  const field = $('#entry-grams');
  const openBtn = $('#entry-scale-open');
  const panel = $('#entry-scale');
  if (!dlg || !field || !openBtn || !panel) return;
  const weightEl = $('#entry-scale-weight');
  const statusEl = $('#entry-scale-status');
  const tareBtn = $('#entry-scale-tare');
  const takeBtn = $('#entry-scale-take');
  const doneBtn = $('#entry-scale-done');

  const st = { open: false, turn: 0, timer: null, inFlight: false, mine: false, claiming: false, lastFilled: null, available: false };

  const request = (method, path, body) => KH.request(method, path, body, { noQueue: true, quiet401: false });

  function say(text) { if (statusEl.textContent !== text) statusEl.textContent = text; }
  function show(grams) { weightEl.textContent = grams == null ? '– g' : `${grams.toFixed(1)} g`; }
  const gramsShown = () => !field.closest('.field') || !field.closest('.field').hidden;

  // When the sheet opens: is there a scale? Asks without connecting to it.
  async function check() {
    const turn = st.turn;
    openBtn.hidden = true;
    let view = null;
    try { view = await request('GET', '/api/scale'); } catch (e) { view = null; }
    if (turn !== st.turn || !dlg.open) return;
    st.available = !!(view && view.available);
    openBtn.hidden = !st.available || !gramsShown();
  }

  async function claim(takeOver) {
    if (st.claiming) return null;
    st.claiming = true;
    try {
      const view = await request('POST', '/api/scale/claim', { take_over: !!takeOver });
      st.mine = true;
      return view;
    } catch (e) {
      st.mine = false;
      if (e && e.status === 409) return null; // someone else holds it: the poll says who
      throw e;
    } finally {
      st.claiming = false;
    }
  }

  function fill(grams) {
    if (st.lastFilled != null && Math.abs(st.lastFilled - grams) < 0.05) return false;
    st.lastFilled = grams;
    field.value = String(grams);
    field.dispatchEvent(new Event('input', { bubbles: true }));
    return true;
  }

  const STATES = {
    idle: 'Connecting to the scale…',
    connecting: 'Connecting to the scale…',
    unreachable: 'The scale is not answering. Check that it is on and nearby.',
    bluetooth_off: 'Bluetooth is off. Turn it on to use the scale.',
    not_allowed: 'This app may not use Bluetooth. Allow it in the iPhone Settings app, under Kidney Health.',
  };

  function render(view) {
    if (!view || !view.available) { close(); openBtn.hidden = true; return; }
    if (!gramsShown()) { close(); return; }
    const reading = KH.scaleEngine.steady(view.recent);
    const live = view.state === 'ready';
    show(live ? reading.grams : null);
    const someoneElse = live && !view.mine && view.holder;
    takeBtn.hidden = !someoneElse;
    tareBtn.disabled = !live || !!someoneElse;
    if (!live) { say(STATES[view.state] || STATES.connecting); return; }
    if (someoneElse) { say(`${view.holder.name} is using the scale. You can take over.`); return; }
    if (!view.mine && !view.holder) { claim(false).catch(() => {}); }
    if (reading.grams == null) { say('Waiting for a reading…'); return; }
    if (!reading.steady) { say('Hold still…'); return; }
    if (!KH.scaleEngine.fillable(reading.grams)) { say('Put the food on the scale.'); st.lastFilled = null; return; }
    if (fill(reading.grams) || st.lastFilled === reading.grams) say(`${reading.grams.toFixed(1)} g is filled in.`);
  }

  async function poll() {
    st.timer = null;
    if (!st.open || st.inFlight) return;
    const turn = st.turn;
    st.inFlight = true;
    let view = null;
    try { view = await request('GET', '/api/scale?live=true'); } catch (e) { view = null; }
    st.inFlight = false;
    if (!st.open || turn !== st.turn) return;
    if (view) render(view); else say('The scale could not be reached. Trying again…');
    if (st.open && document.visibilityState !== 'hidden') st.timer = setTimeout(poll, POLL_MS);
  }

  async function open() {
    if (st.open) return;
    st.open = true; st.lastFilled = null; st.mine = false;
    const turn = ++st.turn;
    panel.hidden = false; openBtn.hidden = true;
    show(null); say(STATES.connecting); takeBtn.hidden = true; tareBtn.disabled = true;
    try { await claim(false); } catch (e) { /* the poll says what is wrong */ }
    if (turn === st.turn && st.open) poll();
  }

  function close({ keepButton = true } = {}) {
    if (!st.open) return;
    st.open = false; st.turn++;
    if (st.timer) { clearTimeout(st.timer); st.timer = null; }
    panel.hidden = true;
    openBtn.hidden = !(keepButton && st.available && gramsShown() && dlg.open);
    if (st.mine) request('POST', '/api/scale/release').catch(() => {});
    st.mine = false;
  }

  openBtn.addEventListener('click', open);
  doneBtn.addEventListener('click', () => { close(); openBtn.focus(); });
  takeBtn.addEventListener('click', async () => {
    try { await claim(true); } catch (e) { /* the poll says what is wrong */ }
    takeBtn.hidden = true;
  });
  tareBtn.addEventListener('click', async () => {
    tareBtn.disabled = true;
    st.lastFilled = null;
    try {
      await request('POST', '/api/scale/tare');
      say('Set to zero.');
    } catch (e) {
      say(e && e.status === 409 ? (e.detail || 'Someone else is using the scale.') : 'The scale could not be set to zero. Try again.');
    }
  });
  dlg.addEventListener('close', () => { close({ keepButton: false }); openBtn.hidden = true; st.turn++; });
  document.addEventListener('visibilitychange', () => {
    if (st.open && document.visibilityState !== 'hidden' && !st.timer && !st.inFlight) poll();
  });

  // add.js calls this when the entry sheet has opened with its food.
  KH.scale = { sheetOpened: () => { close({ keepButton: false }); st.turn++; check(); }, close };
})();
