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

   Every screen that weighs uses the one reader here (KH.scaleLive.reader), so they all find the scale the same way (owner,
   2026-12-25: "the pantry re weigh isnt connecting to the scale (it conneted fine with the add)").

   Finding it: GET /api/scale lists the scales. With more than one (`scales`), each is tried and only those that answer are kept
   (owner, 2026-12-17: "only list the connected scales and if there is only 1 scale then just go that scale"). One answers: it is
   used, with no picker. More: a picker lists them. The one used is KH.scaleEngine.chosen, and every request names it
   (KH.scaleEngine.at). It is only a first guess the next time: a scale that has not answered for STUCK_MS is given up and all are
   tried again, so a phone that held the scale moves to the kitchen's bridge, and back. Changing it lets go of the old one first. */
(() => {
  'use strict';
  const KH = window.KH;
  const $ = (sel) => document.querySelector(sel);
  const POLL_MS = 250;
  const PROBE_MS = 6000;
  // The server's scales are asked this long before the phone's own Bluetooth joins in. A scale has one Bluetooth link: a phone that
  // looks for it at the same moment can take it from the kitchen's bridge (a report, 2026-12-26: "I was able to in the browser on
  // the same device").
  const PHONE_AFTER_MS = 2500;
  const MORE_MS = 1000; // once one answered, this long for the others
  const STUCK_MS = 5000;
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

  const request = (method, path, body) => KH.request(method, path, body, { noQueue: true, quiet401: false });
  // Connected is not enough: a scale counts once it sends a weight. A bridge whose scale is off, or a link that gives nothing, does not.
  const weighs = (v) => !!v && v.state === 'ready' && (v.grams != null || (Array.isArray(v.recent) && v.recent.length > 0));
  const pause = (ms) => new Promise((done) => setTimeout(done, ms));

  // Is there a scale? Asks without connecting to it, and without naming one, so the answer is about all of them.
  async function scaleThere() {
    try { const v = await request('GET', '/api/scale'); return !!(v && v.available); } catch (e) { return false; }
  }

  // Asks each scale live until one weighs or PROBE_MS has passed; the ids that weigh, in the order given. A server's scale may say it
  // cannot be reached while the server is still connecting to it, so it is asked again; the phone joins in after PHONE_AFTER_MS.
  async function probe(ids, alive) {
    const ready = new Set();
    const gone = new Set(); // said it can't reach its scale, or could not be asked
    let until = Date.now() + PROBE_MS;
    const phoneFrom = ids.length > 1 ? Date.now() + PHONE_AFTER_MS : 0;
    while (Date.now() < until && ready.size + gone.size < ids.length) {
      const before = ready.size;
      await Promise.all(ids.filter((id) => !ready.has(id) && !gone.has(id) && (id !== 'phone' || Date.now() >= phoneFrom)).map(async (id) => {
        try {
          const v = await request('GET', withId('/api/scale?live=true', id));
          if (weighs(v)) ready.add(id);
          else if (!v || v.available === false || ['bluetooth_off', 'not_allowed'].includes(v.state)) gone.add(id);
        } catch (e) { gone.add(id); }
      }));
      if (!alive()) return [];
      if (ready.size && !ready.has('phone') && ids.every((id) => id === 'phone' || ready.has(id) || gone.has(id))) break; // the kitchen's scale: no need for the phone's
      if (!before && ready.size) until = Math.min(until, Date.now() + MORE_MS);
      if (ready.size + gone.size < ids.length) await pause(300);
    }
    return ids.filter((id) => ready.has(id));
  }

  // Lists the scales, tries them and chooses one. { available, scales }: `scales` are the ones that answered, for the picker.
  async function find(alive) {
    let view = null;
    try { view = await request('GET', '/api/scale'); } catch (e) { return { available: null, scales: [] }; } // not known: keep trying
    if (!alive()) return null;
    if (!view || !view.available) return { available: false, scales: [] };
    const all = Array.isArray(view.scales) ? view.scales.map((x) => ({ id: String(x.id), name: x.name })) : [];
    if (all.length < 2) { KH.scaleEngine.choose(null); return { available: true, scales: all }; }
    const found = await probe(all.map((x) => x.id), alive);
    if (!alive()) return null;
    // None answered: name none, so the app picks (js/mock/scale.js goes between the server's scale and this phone's own).
    if (!found.length) KH.scaleEngine.choose(null);
    else if (!found.includes(String(KH.scaleEngine.chosen()))) KH.scaleEngine.choose(found[0]);
    // The phone was tried too. When another scale is used, it stops looking, so it does not take that scale's only Bluetooth link.
    if (found.length && KH.scaleEngine.chosen() !== 'phone' && all.some((x) => x.id === 'phone')) {
      request('POST', withId('/api/scale/release', 'phone')).catch(() => {});
    }
    return { available: true, scales: all.filter((x) => found.includes(x.id)) };
  }

  // The scale, for any screen. It holds the scale while open, asks about 4 times a second while the page is visible, and lets go
  // when it closes. `onView({ available, live, grams, steady, text, holder, scales, scale, view })` gets every answer: `text` says
  // what is wrong, or is '' when the weight can be used; `holder` is the person who has the scale; `scales` are the ones that
  // answered; `view` is the answer as it came, or null.
  function reader(onView) {
    const r = { open: false, turn: 0, timer: null, inFlight: false, mine: false, claiming: false, waitSince: null, lookedAt: 0, looking: false, scales: [] };
    async function claim(takeOver) {
      if (r.claiming) return;
      r.claiming = true;
      try { await request('POST', KH.scaleEngine.at('/api/scale/claim'), { take_over: !!takeOver }); r.mine = true; } catch (e) { r.mine = false; } // someone else holds it, or it is not there: the poll says which
      r.claiming = false;
    }
    function letGo() {
      if (r.mine) request('POST', KH.scaleEngine.at('/api/scale/release')).catch(() => {});
      r.mine = false;
    }
    const send = (view, more) => onView({ available: true, live: false, grams: null, steady: false, text: '', holder: null, scales: r.scales,
      scale: view && view.scale != null ? String(view.scale) : KH.scaleEngine.chosen(), view, ...more });
    function tell(view) {
      if (!view) return send(null, { text: 'The scale could not be reached. Trying again…' });
      if (!view.available) return send(view, { available: false, text: 'There is no scale set up.' });
      if (view.state !== 'ready') {
        const waiting = view.state === 'idle' || view.state === 'connecting';
        return send(view, { text: waiting && Date.now() - r.waitSince >= SLOW_MS ? STATES.slow : (STATES[view.state] || STATES.connecting) });
      }
      if (!view.mine && view.holder) return send(view, { holder: view.holder.name, text: `${view.holder.name} is using the scale.` });
      if (!view.mine && !view.holder) claim(false);
      const reading = KH.scaleEngine.steady(view.recent);
      return send(view, { live: true, grams: reading.grams, steady: reading.steady, text: reading.grams == null ? 'Waiting for a reading…' : '' });
    }
    // Finds the scale and holds it. False when it was closed meanwhile or there is none.
    async function look() {
      const turn = r.turn;
      r.looking = true;
      const got = await find(() => r.open && turn === r.turn);
      if (turn === r.turn) r.looking = false;
      if (!got || !r.open || turn !== r.turn) return false;
      r.lookedAt = Date.now();
      r.scales = got.scales;
      if (got.available === false) { r.open = false; r.turn += 1; tell({ available: false }); return false; }
      await claim(false);
      if (r.open && turn === r.turn) return true;
      if (!r.open) letGo(); // closed while it was being claimed
      return false;
    }
    async function poll() {
      r.timer = null;
      if (!r.open || r.inFlight) return;
      const turn = r.turn;
      r.inFlight = true;
      let view = null;
      try { view = await request('GET', KH.scaleEngine.at('/api/scale?live=true')); } catch (e) { view = null; }
      r.inFlight = false;
      if (!r.open || turn !== r.turn) return;
      const ready = weighs(view);
      if (ready) r.waitSince = null; else if (!r.waitSince) r.waitSince = Date.now();
      tell(view);
      if (!r.open || turn !== r.turn) return;
      const now = Date.now();
      if (!ready && now - r.waitSince >= STUCK_MS && now - r.lookedAt >= STUCK_MS) { // not this one: let go of it and try them all
        letGo();
        if (!(await look())) return;
      }
      if (r.open && turn === r.turn && document.visibilityState !== 'hidden') r.timer = setTimeout(poll, POLL_MS);
    }
    document.addEventListener('visibilitychange', () => { if (r.open && document.visibilityState !== 'hidden' && !r.timer && !r.inFlight && !r.looking) poll(); });
    return {
      get open() { return r.open; },
      async start() {
        if (r.open) return;
        r.open = true; r.turn += 1; r.mine = false; r.scales = []; r.waitSince = null;
        send(null, { text: STATES.connecting });
        if (await look()) poll();
      },
      stop() {
        if (!r.open) return;
        r.open = false; r.turn += 1;
        if (r.timer) { clearTimeout(r.timer); r.timer = null; }
        letGo();
      },
      takeOver: () => claim(true),
      // Another of the scales that answered.
      async use(id) {
        if (!r.open) return;
        letGo();
        KH.scaleEngine.choose(id);
        r.waitSince = null;
        send(null, { text: STATES.connecting });
        await claim(false);
      },
      // Zero: what is on the scale now counts as nothing. Resolves to '' or the words for why it could not.
      async tare() {
        try { await request('POST', KH.scaleEngine.at('/api/scale/tare')); return ''; } catch (e) {
          return e && e.status === 409 ? (e.detail || 'Someone else is using the scale.') : 'The scale could not be set to zero. Try again.';
        }
      },
    };
  }

  // The picker: shown only when more than one scale answered.
  function picker(id, onPick) {
    const el = document.createElement('select');
    el.setAttribute('id', id);
    el.classList.add('scale-pick');
    el.setAttribute('aria-label', 'Which scale');
    el.hidden = true;
    el.addEventListener('change', () => onPick(el.value));
    function draw({ scales = [], scale = null } = {}) {
      el.hidden = scales.length < 2;
      if (el.hidden) return;
      const key = scales.map((x) => `${x.id}:${x.name}`).join('|');
      if (el.dataset.key !== key) {
        el.replaceChildren(...scales.map((x) => { const o = document.createElement('option'); o.value = x.id; o.textContent = x.name; return o; }));
        el.dataset.key = key;
      }
      if (scale != null && el.value !== scale) el.value = scale;
    }
    return { el, draw };
  }
  KH.scaleLive = { there: scaleThere, reader, picker };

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

  const st = { open: false, turn: 0, lastFilled: null, available: false };
  const rd = reader((v) => { if (st.open) render(v); });
  // Made here so index.html stays as it is.
  const pick = picker(`${prefix}-scale-pick`, (id) => { st.lastFilled = null; rd.use(id); });
  if (panel.prepend) panel.prepend(pick.el); else panel.append(pick.el);

  function say(text) { if (statusEl.textContent !== text) statusEl.textContent = text; }
  function show(grams) { weightEl.textContent = grams == null ? '– g' : `${grams.toFixed(1)} g`; }
  const gramsShown = () => (shown ? shown() : !field.closest('.field') || !field.closest('.field').hidden);

  // When the sheet opens: is there a scale? Asks without connecting to it.
  async function check() {
    const turn = st.turn;
    openBtn.hidden = true;
    const there = await scaleThere();
    if (turn !== st.turn || !dlg.open) return;
    st.available = there;
    openBtn.hidden = !st.available || !gramsShown();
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

  function render(v) {
    if (!v.available) { st.available = false; close(); return; }
    if (!gramsShown()) { close(); return; }
    pick.draw(v);
    show(v.live ? v.grams : null);
    takeBtn.hidden = !v.holder;
    tareBtn.disabled = !v.live;
    if (v.text) { say(v.holder ? `${v.text} You can take over.` : v.text); return; }
    if (!v.steady) { say('Hold still…'); return; }
    if (!KH.scaleEngine.fillable(v.grams)) { say('Put the food on the scale.'); st.lastFilled = null; return; }
    if (fill(v.grams) || st.lastFilled === v.grams) say(st.words);
    else if (put) say('Fill in the serving weight first.');
  }

  function open() {
    if (st.open) return;
    st.open = true; st.lastFilled = null; st.turn++;
    panel.hidden = false; openBtn.hidden = true;
    rd.start();
  }

  function close({ keepButton = true } = {}) {
    if (!st.open) return;
    st.open = false; st.turn++;
    panel.hidden = true;
    openBtn.hidden = !(keepButton && st.available && gramsShown() && dlg.open);
    rd.stop();
  }

  openBtn.addEventListener('click', open);
  doneBtn.addEventListener('click', () => { close(); openBtn.focus(); });
  takeBtn.addEventListener('click', async () => { await rd.takeOver(); takeBtn.hidden = true; });
  tareBtn.addEventListener('click', async () => {
    tareBtn.disabled = true;
    st.lastFilled = null;
    say((await rd.tare()) || 'Set to zero.');
  });
  dlg.addEventListener('close', () => { close({ keepButton: false }); openBtn.hidden = true; st.turn++; });

  return { sheetOpened: () => { close({ keepButton: false }); st.turn++; check(); }, close };
  }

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
