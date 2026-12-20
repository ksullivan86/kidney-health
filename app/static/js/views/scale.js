/* Kidney Diet Log — the kitchen scale in the food entry sheet (ROADMAP "A kitchen scale that fills in the grams").

   "Use the kitchen scale" under Grams opens a small panel: the live weight, Zero, and Done. When the weight holds still
   (KH.scaleEngine.steady) the grams fill in by themselves, as if typed, so the servings and the "For this amount" preview follow.
   Nothing is saved until the person presses the sheet's own button.

   Where the weight comes from is the API's business: GET /api/scale on a server (a Wi-Fi scale on its home network, shared by the
   household); in the iPhone app js/mock/scale.js answers the same route from the server's scale or the phone's own Bluetooth; the
   demo has a pretend scale. The panel asks GET /api/scale?live=true about 4 times a second while it is open and visible, and lets
   go of the scale when it closes, so the next person can use it.

   Taking turns: the panel holds the scale (POST /api/scale/claim). If someone else holds it, it says who and offers Take over.
   The iPhone app's own Bluetooth asks the person nothing until they open the panel.

   Several scales: when GET /api/scale lists more than one (`scales`), opening the panel tries each for up to PROBE_MS and
   keeps only those that answer (owner, 2026-12-17: "only list the connected scales and if there is only 1 scale then just go
   that scale"). One answers: it is used, with no picker. More: a picker above the weight lists them. The choice is
   kept on this device (KH.scaleEngine.choose) and every scale request names it (KH.scaleEngine.at), here, in Make it and in
   the pantry. Changing it lets go of the old scale first. */
(() => {
  'use strict';
  const KH = window.KH;
  const $ = (sel) => document.querySelector(sel);
  const POLL_MS = 250;
  const PROBE_MS = 4000;
  const withId = (path, id) => `${path}${path.includes('?') ? '&' : '?'}scale=${encodeURIComponent(id)}`;

  const STATES = {
    idle: 'Connecting to the scale…',
    connecting: 'Connecting to the scale…',
    unreachable: 'The scale is not answering. Check that it is on and nearby.',
    bluetooth_off: 'Bluetooth is off. Turn it on to use the scale.',
    not_allowed: `This app may not use Bluetooth. Allow it in the iPhone Settings app, under ${KH.brand ? KH.brand.name : 'Kidney Health'}.`,
    // Still connecting after a while (owner, 2026-12-18: Feed Me sat on "Connecting" while its server had no scale set up and
    // the bridge held the scale's only Bluetooth link).
    slow: 'Still connecting. If a scale bridge holds this scale, the server you connected must have the bridge set up too.',
  };
  const SLOW_MS = 15000;

  // One panel in one sheet. `prefix` names its elements (<prefix>-scale-open, <prefix>-scale, -weight, -status, -tare, -take,
  // -done); `put(grams)` writes the weight into the sheet and gives the words to say, or null when it cannot be used yet.
  function bind({ dlg, field, prefix, put = null, shown = null }) {
  const openBtn = $(`#${prefix}-scale-open`);
  const panel = $(`#${prefix}-scale`);
  if (!dlg || !field || !openBtn || !panel) return null;
  const weightEl = $(`#${prefix}-scale-weight`);
  const statusEl = $(`#${prefix}-scale-status`);
  const tareBtn = $(`#${prefix}-scale-tare`);
  const takeBtn = $(`#${prefix}-scale-take`);
  const doneBtn = $(`#${prefix}-scale-done`);

  // The picker, made here so index.html stays as it is: shown only when there is more than one scale.
  const pick = document.createElement('select');
  pick.setAttribute('id', `${prefix}-scale-pick`);
  pick.classList.add('scale-pick');
  pick.setAttribute('aria-label', 'Which scale');
  pick.hidden = true;
  if (panel.prepend) panel.prepend(pick); else panel.append(pick);
  function drawPick(view) {
    const all = view && Array.isArray(view.scales) ? view.scales : [];
    const scales = st.answering ? all.filter((x) => st.answering.has(String(x.id))) : all;
    pick.hidden = scales.length < 2;
    if (pick.hidden) return;
    const key = scales.map((x) => `${x.id}:${x.name}`).join('|');
    if (pick.dataset.key !== key) {
      pick.replaceChildren(...scales.map((x) => { const o = document.createElement('option'); o.value = x.id; o.textContent = x.name; return o; }));
      pick.dataset.key = key;
    }
    if (view.scale != null && pick.value !== String(view.scale)) pick.value = String(view.scale);
  }

  const st = { answering: null, scales: [], open: false, turn: 0, timer: null, inFlight: false, mine: false, claiming: false, lastFilled: null, available: false };

  const request = (method, path, body) => KH.request(method, path, body, { noQueue: true, quiet401: false });

  function say(text) { if (statusEl.textContent !== text) statusEl.textContent = text; }
  function show(grams) { weightEl.textContent = grams == null ? '– g' : `${grams.toFixed(1)} g`; }
  const gramsShown = () => (shown ? shown() : !field.closest('.field') || !field.closest('.field').hidden);

  // When the sheet opens: is there a scale? Asks without connecting to it.
  async function check() {
    const turn = st.turn;
    openBtn.hidden = true;
    let view = null;
    try { view = await request('GET', KH.scaleEngine.at('/api/scale')); } catch (e) {
      view = null;
      if (e && e.status === 404 && KH.scaleEngine.chosen()) { // the remembered scale is gone: use the first
        KH.scaleEngine.choose(null);
        try { view = await request('GET', '/api/scale'); } catch (e2) { view = null; }
      }
    }
    if (turn !== st.turn || !dlg.open) return;
    st.available = !!(view && view.available);
    st.scales = view && Array.isArray(view.scales) ? view.scales.map((x) => String(x.id)) : [];
    openBtn.hidden = !st.available || !gramsShown();
  }

  async function claim(takeOver) {
    if (st.claiming) return null;
    st.claiming = true;
    try {
      const view = await request('POST', KH.scaleEngine.at('/api/scale/claim'), { take_over: !!takeOver });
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
    const words = put ? put(grams) : `${grams.toFixed(1)} g is filled in.`;
    if (!words) return false;
    st.lastFilled = grams; st.words = words;
    if (!put) field.value = String(grams);
    field.dispatchEvent(new Event('input', { bubbles: true }));
    return true;
  }


  function render(view) {
    if (!view || !view.available) { close(); openBtn.hidden = true; return; }
    if (!gramsShown()) { close(); return; }
    drawPick(view);
    const reading = KH.scaleEngine.steady(view.recent);
    const live = view.state === 'ready';
    show(live ? reading.grams : null);
    const someoneElse = live && !view.mine && view.holder;
    takeBtn.hidden = !someoneElse;
    tareBtn.disabled = !live || !!someoneElse;
    if (!live) {
      const waiting = view.state === 'idle' || view.state === 'connecting';
      if (!waiting) st.waitSince = null; else if (!st.waitSince) st.waitSince = Date.now();
      say(waiting && Date.now() - st.waitSince >= SLOW_MS ? STATES.slow : (STATES[view.state] || STATES.connecting));
      return;
    }
    st.waitSince = null;
    if (someoneElse) { say(`${view.holder.name} is using the scale. You can take over.`); return; }
    if (!view.mine && !view.holder) { claim(false).catch(() => {}); }
    if (reading.grams == null) { say('Waiting for a reading…'); return; }
    if (!reading.steady) { say('Hold still…'); return; }
    if (!KH.scaleEngine.fillable(reading.grams)) { say('Put the food on the scale.'); st.lastFilled = null; return; }
    if (fill(reading.grams) || st.lastFilled === reading.grams) say(st.words);
    else if (put) say('Fill in the serving weight first.');
  }

  async function poll() {
    st.timer = null;
    if (!st.open || st.inFlight) return;
    const turn = st.turn;
    st.inFlight = true;
    let view = null;
    try { view = await request('GET', KH.scaleEngine.at('/api/scale?live=true')); } catch (e) { view = null; }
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
    st.answering = null; pick.hidden = true;
    if (st.scales.length > 1) {
      say('Looking for your scales…');
      const found = await probe(turn);
      if (turn !== st.turn || !st.open) return;
      if (found.length) {
        st.answering = new Set(found);
        if (!found.includes(String(KH.scaleEngine.chosen() || st.scales[0]))) KH.scaleEngine.choose(found[0]);
      }
      // none answered: stay on the chosen one, and the poll says it is not answering
    }
    try { await claim(false); } catch (e) { /* the poll says what is wrong */ }
    if (turn === st.turn && st.open) poll();
  }

  // Asks every scale live until each is ready or PROBE_MS has passed; the ids that answered, in the server's order.
  async function probe(turn) {
    const ready = new Set();
    const gone = new Set(); // said it can't reach its scale, or could not be asked
    const until = Date.now() + PROBE_MS;
    while (Date.now() < until && ready.size + gone.size < st.scales.length) {
      await Promise.all(st.scales.filter((id) => !ready.has(id) && !gone.has(id)).map(async (id) => {
        try {
          const v = await request('GET', withId('/api/scale?live=true', id));
          if (v && v.state === 'ready') ready.add(id);
          else if (!v || v.available === false || v.state === 'unreachable' || v.state === 'not_allowed') gone.add(id);
        } catch (e) { gone.add(id); }
      }));
      if (turn !== st.turn || !st.open) return [];
      if (ready.size + gone.size === st.scales.length) break;
      await new Promise((done) => setTimeout(done, 400));
    }
    return st.scales.filter((id) => ready.has(id));
  }

  function close({ keepButton = true } = {}) {
    if (!st.open) return;
    st.open = false; st.turn++;
    if (st.timer) { clearTimeout(st.timer); st.timer = null; }
    panel.hidden = true;
    openBtn.hidden = !(keepButton && st.available && gramsShown() && dlg.open);
    if (st.mine) request('POST', KH.scaleEngine.at('/api/scale/release')).catch(() => {});
    st.mine = false;
    st.waitSince = null;
  }

  pick.addEventListener('change', async () => {
    const next = pick.value;
    if (st.mine) await request('POST', KH.scaleEngine.at('/api/scale/release')).catch(() => {});
    st.mine = false; st.lastFilled = null;
    KH.scaleEngine.choose(next);
    show(null); say(STATES.connecting);
    try { await claim(false); } catch (e) { /* the poll says what is wrong */ }
  });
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
      await request('POST', KH.scaleEngine.at('/api/scale/tare'));
      say('Set to zero.');
    } catch (e) {
      say(e && e.status === 409 ? (e.detail || 'Someone else is using the scale.') : 'The scale could not be set to zero. Try again.');
    }
  });
  dlg.addEventListener('close', () => { close({ keepButton: false }); openBtn.hidden = true; st.turn++; });
  document.addEventListener('visibilitychange', () => {
    if (st.open && document.visibilityState !== 'hidden' && !st.timer && !st.inFlight) poll();
  });

  return { sheetOpened: () => { close({ keepButton: false }); st.turn++; check(); }, close };
  }

  // A scale with no panel of its own, for a screen that draws its own: cook mode weighs each food (js/views/recipes.js). The
  // same turns as the panel: it holds the scale while open, asks about 4 times a second while the page is visible, and lets go
  // when it closes. `onView({ live, grams, steady, text })` gets every answer; `text` says what is wrong, or is '' when the
  // weight can be used.
  async function scaleThere() {
    try { const v = await KH.request('GET', KH.scaleEngine.at('/api/scale'), undefined, { noQueue: true, quiet401: false }); return !!(v && v.available); } catch (e) { return false; }
  }
  function reader(onView) {
    const r = { open: false, turn: 0, timer: null, inFlight: false, mine: false, waitSince: null };
    const ask = (method, path, body) => KH.request(method, path, body, { noQueue: true, quiet401: false });
    async function claim(takeOver) {
      try { await ask('POST', KH.scaleEngine.at('/api/scale/claim'), { take_over: !!takeOver }); r.mine = true; } catch (e) { r.mine = false; }
    }
    function tell(view) {
      if (!view) return onView({ live: false, grams: null, steady: false, text: 'The scale could not be reached. Trying again…' });
      if (!view.available) return onView({ live: false, grams: null, steady: false, text: 'There is no scale set up.' });
      if (view.state !== 'ready') {
        const waiting = view.state === 'idle' || view.state === 'connecting';
        if (!waiting) r.waitSince = null; else if (!r.waitSince) r.waitSince = Date.now();
        const text = waiting && Date.now() - r.waitSince >= SLOW_MS ? STATES.slow : (STATES[view.state] || STATES.connecting);
        return onView({ live: false, grams: null, steady: false, text });
      }
      r.waitSince = null;
      if (!view.mine && view.holder) return onView({ live: false, grams: null, steady: false, holder: view.holder.name, text: `${view.holder.name} is using the scale.` });
      if (!view.mine && !view.holder) claim(false);
      const reading = KH.scaleEngine.steady(view.recent);
      return onView({ live: true, grams: reading.grams, steady: reading.steady, text: reading.grams == null ? 'Waiting for a reading…' : '' });
    }
    async function poll() {
      r.timer = null;
      if (!r.open || r.inFlight) return;
      const turn = r.turn;
      r.inFlight = true;
      let view = null;
      try { view = await ask('GET', KH.scaleEngine.at('/api/scale?live=true')); } catch (e) { view = null; }
      r.inFlight = false;
      if (!r.open || turn !== r.turn) return;
      tell(view);
      if (r.open && document.visibilityState !== 'hidden') r.timer = setTimeout(poll, POLL_MS);
    }
    document.addEventListener('visibilitychange', () => { if (r.open && document.visibilityState !== 'hidden' && !r.timer && !r.inFlight) poll(); });
    return {
      get open() { return r.open; },
      async start() {
        if (r.open) return;
        r.open = true; r.turn += 1; r.mine = false;
        onView({ live: false, grams: null, steady: false, text: STATES.connecting });
        await claim(false);
        if (r.open) poll();
      },
      stop() {
        if (!r.open) return;
        r.open = false; r.turn += 1; r.waitSince = null;
        if (r.timer) { clearTimeout(r.timer); r.timer = null; }
        if (r.mine) ask('POST', KH.scaleEngine.at('/api/scale/release')).catch(() => {});
        r.mine = false;
      },
      takeOver: () => claim(true),
      // Zero: what is on the scale now counts as nothing. Resolves to '' or the words for why it could not.
      async tare() {
        try { await ask('POST', KH.scaleEngine.at('/api/scale/tare')); return ''; } catch (e) {
          return e && e.status === 409 ? (e.detail || 'Someone else is using the scale.') : 'The scale could not be set to zero. Try again.';
        }
      },
    };
  }
  KH.scaleLive = { there: scaleThere, reader };

  const entry = bind({ dlg: $('#sheet-entry'), field: $('#entry-grams'), prefix: 'entry' });
  if (!entry) return;
  // New food (js/views/add.js openQuick; owner, 2026-12-19: "give an option to use the scale"). The label gives the weight of
  // one serving, so the weight on the scale fills in how many servings this is.
  const quickDlg = $('#sheet-quick');
  const servings = $('#q-servings');
  const quick = bind({
    dlg: quickDlg, field: servings, prefix: 'q',
    shown: () => !(quickDlg.classList && quickDlg.classList.contains('for-pantry')),
    put: (grams) => {
      const one = Number($('#q-serving-g').value);
      if (!(one > 0)) return null;
      const n = Math.round((grams / one) * 1000) / 1000;
      if (!(n > 0) || n > 1000) return null;
      servings.value = String(n);
      return `${grams.toFixed(1)} g is ${n} ${n === 1 ? 'serving' : 'servings'}. Filled in.`;
    },
  });

  // Left some (js/views/left.js): the weight of what is left, in the same entry sheet.
  const leftPanel = $('#entry-left');
  const left = bind({ dlg: $('#sheet-entry'), field: $('#entry-left-g'), prefix: 'left', shown: () => !!leftPanel && !leftPanel.hidden });

  // add.js calls these when the entry sheet has opened with its food, and when New food has opened; left.js when its panel opens.
  KH.scale = { bind, sheetOpened: entry.sheetOpened, close: entry.close, quickOpened: quick ? quick.sheetOpened : () => {},
    leftOpened: left ? left.sheetOpened : () => {}, leftClose: left ? () => left.close({ keepButton: false }) : () => {} };
})();
