/* Kidney Diet Log — the Pantry sheet (design note 41).

   1. The list: what is in the cupboard, fridge and freezer, with how much is left.
   2. One item: its name, the food it is (so Make it can take what it used), where it is kept, unopened packs and their size,
      the grams left in the open pack, the empty container's weight, a best-before date and a barcode. With a kitchen scale,
      "Weigh it" fills in the open grams once the weight holds still: the weight less the container.

   3. Set up from a photo (design note 41 §8): offered only when the server says its own local AI can read one
      (GET /api/ai/status → features.pantry_photo). The person says where the photo is of, takes it, and gets a list to tick.
      Then each ticked item opens in turn as a new item ("Item 2 of 5"), with the foods that match it, the count seen, and
      "Weigh it" for an open pack. Add and next, or Skip. Nothing is added without a tap. The photo is redrawn on the device
      without camera data (KH.ai.prepareJpeg) and is not kept.
   4. "Scan to add" (the first button) opens the Scan sheet in pick mode (KH.scan.open({ onPick })): a product it finds fills in the
      name, the food and the barcode; one it does not find keeps the barcode. A barcode already in the pantry opens that item with
      one more pack. "Scan" on an item fills in its barcode the same way. In the iPhone app the scan is Apple's own scanner.
   4b. After a receipt is read (js/views/receipt.js), the lines the person ticked open in turn the same way ("Item 2 of 5, from
      your receipt"), with the food each line was linked to.
   5. Homes (design note 47): in a household with more than one home, a row of buttons picks the home shown. It opens on the home
      the household is at today. A new item goes in the home shown; an item can be moved to another home.
   6. The item form shows what most items need (name, food, where, packs, pack size, the open pack, best before). What is counted,
      the container's weight and the barcode are under "More".

   Text only, built with h(). The scale is let go when the sheet closes or the weighing ends. */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, h, clear, request, toast, toastError, util, sheets } = KH;

  const dlg = $('#sheet-pantry');
  const openBtn = $('#btn-pantry');
  if (!dlg || !openBtn || !KH.pantry) return;
  sheets.setup(dlg);

  const P = KH.pantry;
  const PLACE_LABEL = { cupboard: 'Cupboard', fridge: 'Fridge', freezer: 'Freezer' };
  const UNIT_LABEL = { g: 'Grams', ml: 'Millilitres', pcs: 'Pieces' };
  const POLL_MS = 250;
  const st = { turn: 0, items: [], walk: null, homes: [], home: null, fromPage: false };
  // Opened from the Kitchen's pantry page (js/views/pantry_page.js): when the item or the walk is done, the sheet closes and the page
  // shows the change. Opened from Add, it goes back to its own list.
  const done = () => { if (st.fromPage) dlg.close(); else showList(); };

  // A household's homes (design note 47): with two or more, the list shows one home at a time and a new item goes in it.
  async function loadHomes(house) {
    if (!house) { st.homes = []; st.home = null; return; }
    try {
      const res = await request('GET', '/api/household/homes', undefined, { noQueue: true });
      st.homes = res.homes;
      if (!st.homes.some((x) => x.id === st.home)) st.home = res.today;
    } catch (e) { st.homes = []; st.home = null; }
  }
  const manyHomes = () => st.homes.length > 1;

  function fillSheet(title, sub) {
    $('.sheet-title', dlg).textContent = title;
    const subEl = $('.sheet-sub', dlg);
    subEl.textContent = sub || '';
    subEl.hidden = !sub;
    const body = clear($('.sheet-body', dlg));
    body.scrollTop = 0;
    return { body, foot: clear($('.sheet-foot', dlg)) };
  }
  const btn = (text, cls, onclick, extra = {}) => h('button', { type: 'button', class: `btn ${cls}`, onclick, ...extra }, text);

  function dateText(iso) {
    const [y, m, d] = iso.split('-').map(Number);
    return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
  }

  // ---------------------------------------------------------------- the scale (as in js/views/make.js)
  const scale = { open: false, timer: null, mine: false };
  const scaleReq = (method, path, body) => request(method, path, body, { noQueue: true, quiet401: false });
  async function scaleAvailable() {
    try { const v = await scaleReq('GET', KH.scaleEngine.at('/api/scale')); return !!(v && v.available); } catch (e) { return false; }
  }
  function scaleStop() {
    scale.open = false;
    if (scale.timer) { clearTimeout(scale.timer); scale.timer = null; }
    if (scale.mine) scaleReq('POST', KH.scaleEngine.at('/api/scale/release')).catch(() => {});
    scale.mine = false;
  }
  async function weigh(statusEl, onSteady) {
    scaleStop();
    scale.open = true;
    try { await scaleReq('POST', KH.scaleEngine.at('/api/scale/claim'), { take_over: false }); scale.mine = true; } catch (e) { scale.mine = false; }
    const poll = async () => {
      scale.timer = null;
      if (!scale.open) return;
      let view = null;
      try { view = await scaleReq('GET', KH.scaleEngine.at('/api/scale?live=true')); } catch (e) { view = null; }
      if (!scale.open) return;
      if (!view || view.state === 'unreachable') statusEl.textContent = 'The scale cannot be reached. Type the grams instead.';
      else if (view.state !== 'ready') statusEl.textContent = 'Connecting to the scale…';
      else if (!view.mine && view.holder) statusEl.textContent = `${view.holder.name} is using the scale.`;
      else {
        const r = KH.scaleEngine.steady(view.recent);
        if (r.grams == null) statusEl.textContent = 'Waiting for a reading…';
        else if (!r.steady) statusEl.textContent = `${r.grams.toFixed(1)} g. Hold still…`;
        else if (!KH.scaleEngine.fillable(r.grams)) statusEl.textContent = 'Put the open pack on the scale.';
        else { onSteady(r.grams); scaleStop(); return; }
      }
      scale.timer = setTimeout(poll, POLL_MS);
    };
    poll();
  }

  // ---------------------------------------------------------------- 1. the list
  async function showList() {
    const turn = ++st.turn;
    scaleStop();
    const { body, foot } = fillSheet('Pantry', 'What is in your cupboard, fridge and freezer. Make it takes what you use out of here.');
    body.append(h('p', { class: 'muted', role: 'status' }, 'Loading your pantry…'));
    st.walk = null;
    const photoBtn = btn('Add from a photo', 'secondary', () => showPhoto(), { hidden: true });
    const scanBtn = canScan() ? btn('Scan to add', 'primary', (e) => scanToAdd(e.currentTarget), { id: 'pantry-scan-add' }) : null;
    foot.append(...[btn('Close', 'secondary', () => dlg.close()), photoBtn,
      btn(scanBtn ? 'Add by hand' : 'Add an item', scanBtn ? 'secondary' : 'primary', () => showItem(null), { id: 'pantry-add-hand' }), scanBtn].filter(Boolean));
    photoOffered().then((yes) => { if (yes && turn === st.turn) photoBtn.hidden = false; });
    let items;
    let house = null;
    try { ({ items, household: house = null } = await request('GET', '/api/pantry')); } catch (e) {
      if (turn === st.turn) { clear(body); body.append(h('p', { class: 'form-error', role: 'alert' }, 'Your pantry could not be loaded. Try again.')); }
      return;
    }
    await loadHomes(house);
    if (turn !== st.turn) return;
    if (manyHomes()) items = items.filter((it) => it.home_id === st.home);
    st.items = items;
    clear(body);
    // A household's pantry (design note 44 §2.1): everyone in it sees and changes the same items.
    if (house) body.append(h('p', { class: 'hint', id: 'pantry-household' }, `Shared with everyone in ${house}.`));
    if (manyHomes()) {
      body.append(h('div', { class: 'segmented meal-seg', id: 'pantry-home', role: 'radiogroup', 'aria-label': 'Home' },
        st.homes.map((x) => [h('input', { type: 'radio', name: 'pantry-home', id: `pantry-home-${x.id}`, value: String(x.id), checked: x.id === st.home,
          onchange: () => { st.home = x.id; showList(); } }), h('label', { for: `pantry-home-${x.id}` }, x.name)])));
    }
    linksSection(turn).then((section) => { if (section && turn === st.turn) body.append(section); });
    if (!items.length) {
      body.append(h('p', { class: 'empty-state' }, 'Your pantry is empty. Add the things you use most, such as oats, milk or protein powder. Link each one to a food, and Make it takes what you use out of stock.'));
      return;
    }
    const today = util.todayStr();
    for (const place of P.PLACES) {
      const here = items.filter((it) => it.place === place);
      if (!here.length) continue;
      const list = h('ul', { class: 'make-list pantry-list', role: 'list' });
      for (const it of here) {
        const parts = [P.amountText(it)];
        if (it.best_before) parts.push(it.best_before < today ? `Best before ${dateText(it.best_before)}, now past` : `Best before ${dateText(it.best_before)}`);
        if (!it.food_id) parts.push('Not linked to a food');
        list.append(h('li', {}, h('button', { type: 'button', class: 'make-row pantry-row', onclick: () => showItem(it) },
          h('span', { class: 'make-row-main' }, h('span', { class: 'make-row-name' }, it.name), h('span', { class: 'make-row-sub' }, parts.join(' · '))))));
      }
      body.append(h('h3', { class: 'make-h' }, PLACE_LABEL[place]), list);
    }
  }

  // ---------------------------------------------------------------- scanning (KH.scan in pick mode)
  const canScan = () => !!(KH.scan && typeof KH.scan.open === 'function');
  function scanToAdd(trigger) {
    KH.scan.open({ trigger, onPick: ({ food, code, name, pack = null, added = false }) => {
      const same = code ? st.items.find((it) => it.barcode && it.barcode.replace(/^0+/, '') === String(code).replace(/^0+/, '')) : null;
      if (same) { if (!dlg.open) sheets.open(dlg, trigger || openBtn); showItem({ ...same, packs: Math.min(999, (same.packs || 0) + 1) }, null, 'You have this already. One more pack is counted: check it and tap Save.'); return; }
      // `added`: the food was not in any database and was just added from its pack (js/scan.js), with the pack size when given.
      const size = pack ? { pack_g: pack.pack_g, unit: pack.unit } : {};
      if (!dlg.open) sheets.open(dlg, trigger || openBtn);
      showItem(null, { item: { packs: 1, name: (food && food.name) || name || '', food_id: food ? food.id : null, food_name: food ? food.name : null, barcode: code || null, ...size } },
        added ? 'The food is saved. Say where it is kept and how many packs, then tap Add.'
          : food ? 'Found it. Say where it is kept and how many packs, then tap Add.' : 'Not found, but the barcode is kept. Give it a name.');
    } });
  }

  // ---------------------------------------------------------------- 2. one item
  function field(id, label, input, hint) {
    return h('div', { class: 'field' }, h('label', { for: id }, label), input, hint ? h('span', { class: 'hint' }, hint) : null);
  }
  function numberInput(id, value, step = '0.1') {
    return h('input', { id, type: 'number', inputmode: 'decimal', min: '0', step, value: value == null ? '' : String(value) });
  }
  const numOrNull = (input) => (input.value.trim() === '' ? null : Number(input.value));

  async function showItem(item, draft = null, note = '') {
    const turn = ++st.turn;
    scaleStop();
    const isNew = !item;
    const blank = { name: '', food_id: null, food_name: null, place: 'cupboard', packs: 0, pack_g: null, open_g: null, tare_g: null, best_before: null, barcode: null };
    const it = item || { ...blank, ...(draft ? draft.item : {}) };
    const walking = !!(draft && st.walk);
    const sub = walking ? `Item ${st.walk.at + 1} of ${st.walk.items.length}, from your ${st.walk.from || 'photo'}.${draft.opened ? ' One looked open: weigh it or type the grams left.' : ''}`
      : (note || (it.link_app === 'grocy' ? 'Brought in from Grocy.' : ''));
    const { body, foot } = fillSheet(isNew ? (walking ? it.name : 'Add to the pantry') : it.name, sub);
    let foodId = it.food_id;

    const name = h('input', { id: 'pantry-name', type: 'text', maxlength: '120', autocomplete: 'off', value: it.name });
    const foodShown = h('span', { class: 'pantry-food' }, it.food_name || (foodId ? 'A food you can no longer see' : 'None'));
    const search = h('input', { id: 'pantry-food', type: 'search', autocomplete: 'off', placeholder: 'Search your foods' });
    const results = h('ul', { class: 'pantry-results', role: 'list' });
    let searchTurn = 0;
    search.addEventListener('input', async () => {
      const q = search.value.trim();
      const mine = ++searchTurn;
      clear(results);
      if (q.length < 2) return;
      let found;
      try { found = (await KH.api.foods({ q, limit: 8 })).foods || []; } catch (e) { return; }
      if (mine !== searchTurn) return;
      for (const f of found) {
        results.append(h('li', {}, btn(f.name, 'link-btn', () => {
          foodId = f.id; foodShown.textContent = f.name; clear(results); search.value = '';
          if (!name.value.trim()) name.value = f.name;
        })));
      }
      if (!found.length) results.append(h('li', { class: 'muted' }, 'No food by that name.'));
    });
    const unlink = btn('Unlink', 'link-btn', () => { foodId = null; foodShown.textContent = 'None'; });
    const picks = h('ul', { class: 'pantry-results', role: 'list' });
    for (const f of (walking && draft.candidates) || []) {
      picks.append(h('li', {}, btn(f.brand ? `${f.name} (${f.brand})` : f.name, 'link-btn', () => { foodId = f.id; foodShown.textContent = f.name; })));
    }

    const homeSel = manyHomes() ? h('select', { id: 'pantry-item-home' },
      st.homes.map((x) => h('option', { value: String(x.id), selected: x.id === (isNew ? st.home : it.home_id) }, x.name))) : null;
    const homeField = homeSel ? field('pantry-item-home', 'Home', homeSel) : null;
    const placeSeg = h('div', { class: 'segmented meal-seg', id: 'pantry-place' },
      P.PLACES.map((p) => [h('input', { type: 'radio', name: 'pantry-place', id: `pantry-place-${p}`, value: p, checked: p === it.place }),
        h('label', { for: `pantry-place-${p}` }, PLACE_LABEL[p])]));
    // What the amounts count (schema step 44): grams, millilitres or pieces. Only grams are taken out by Make it.
    const unitSeg = h('div', { class: 'segmented meal-seg', id: 'pantry-unit' },
      P.UNITS.map((u) => [h('input', { type: 'radio', name: 'pantry-unit', id: `pantry-unit-${u}`, value: u, checked: u === (it.unit || 'g') }),
        h('label', { for: `pantry-unit-${u}` }, UNIT_LABEL[u])]));
    const packs = h('input', { id: 'pantry-packs', type: 'number', inputmode: 'numeric', min: '0', max: '999', step: '1', value: String(it.packs || 0) });
    const packG = numberInput('pantry-pack-g', it.pack_g);
    const openG = numberInput('pantry-open-g', it.open_g);
    const tareG = numberInput('pantry-tare-g', it.tare_g);
    const best = h('input', { id: 'pantry-best', type: 'date', value: it.best_before || '' });
    const barcode = h('input', { id: 'pantry-barcode', type: 'text', inputmode: 'numeric', maxlength: '14', autocomplete: 'off', value: it.barcode || '' });
    const codeStatus = h('p', { class: 'muted', role: 'status', 'aria-live': 'polite' });
    const codeBtn = canScan() ? btn('Scan', 'secondary', (e) => KH.scan.open({ trigger: e.currentTarget, onPick: ({ food, code }) => {
      if (code) { barcode.value = code; codeStatus.textContent = `Barcode ${code}.`; }
      if (food && !foodId) { foodId = food.id; foodShown.textContent = food.name; if (!name.value.trim()) name.value = food.name; }
    } }), { id: 'pantry-barcode-scan' }) : null;
    const weighStatus = h('p', { class: 'muted', role: 'status', 'aria-live': 'polite' });
    const weighBtn = btn('Weigh it', 'secondary', () => {
      weighStatus.textContent = 'Put the open pack on the scale.';
      weigh(weighStatus, (g) => {
        const tare = numOrNull(tareG) || 0;
        const net = Math.max(0, Math.round((g - tare) * 10) / 10);
        openG.value = String(net);
        weighStatus.textContent = tare ? `${g.toFixed(1)} g on the scale, less ${tare} g for the container: ${net} g.` : `${g.toFixed(1)} g.`;
      });
    }, { hidden: true });
    const error = h('p', { class: 'form-error', role: 'alert', hidden: true });
    const packField = field('pantry-pack-g', 'Grams in a full pack', packG, 'From the label. Leave it empty if you do not know.');
    const openField = field('pantry-open-g', 'Grams left in the open pack', openG, 'Leave it empty if none is open.');
    const tareField = field('pantry-tare-g', 'Weight of the empty container, in grams', tareG, 'Taken off when you weigh the open pack.');
    const unitHint = h('span', { class: 'hint', id: 'pantry-unit-hint' });
    const unitNow = () => ($('input[name="pantry-unit"]:checked', unitSeg) || {}).value || 'g';
    const showUnit = () => {
      const u = unitNow();
      $('label', packField).textContent = `${UNIT_LABEL[u]} in a full pack`;
      $('label', openField).textContent = `${UNIT_LABEL[u]} left in the open pack`;
      tareField.hidden = u !== 'g';
      unitHint.textContent = u === 'g' ? '' : 'Make it takes out only what is counted in grams. Change this one by hand.';
      scaleAvailable().then((ok) => { weighBtn.hidden = !ok || unitNow() !== 'g'; });
    };
    unitSeg.addEventListener('change', showUnit);

    const more = h('details', { class: 'pantry-more', id: 'pantry-more' }, h('summary', {}, 'More: grams or pieces, the container, the barcode'),
      h('fieldset', { class: 'field' }, h('legend', {}, 'Counted in'), unitSeg, unitHint),
      tareField,
      field('pantry-barcode', 'Barcode', barcode), codeBtn || '', codeStatus);
    if ((it.unit && it.unit !== 'g') || it.tare_g) more.open = true;
    body.append(
      field('pantry-name', 'Name', name),
      h('div', { class: 'field' }, h('label', { for: 'pantry-food' }, 'Food'), h('p', { class: 'pantry-food-row' }, foodShown, ' ', unlink), search, results,
        picks.childNodes.length ? h('p', { class: 'hint' }, 'Foods of yours that match:') : null, picks.childNodes.length ? picks : null,
        h('span', { class: 'hint' }, 'Link it to a food so Make it can take what you use.')),
      h('fieldset', { class: 'field' }, h('legend', {}, 'Kept in'), placeSeg),
      field('pantry-packs', 'Unopened packs', packs),
      packField, openField,
      weighBtn, weighStatus,
      field('pantry-best', 'Best before', best),
      homeField || '',
      more,
      error);

    const save = btn(walking ? 'Add and next' : (isNew ? 'Add' : 'Save'), 'primary', async (e) => {
      const button = e.currentTarget;
      const payload = {
        name: name.value.trim(), food_id: foodId, place: $('input[name="pantry-place"]:checked', dlg).value, unit: unitNow(),
        packs: Number(packs.value || 0), pack_g: numOrNull(packG), open_g: numOrNull(openG), tare_g: numOrNull(tareG),
        best_before: best.value || null, barcode: barcode.value.trim() || null,
      };
      if (homeSel) payload.home_id = Number(homeSel.value);
      else if (isNew && st.home != null) payload.home_id = st.home;
      if (!payload.name) { error.textContent = 'Give it a name.'; error.hidden = false; name.focus(); return; }
      button.disabled = true;
      try {
        await request(isNew ? 'POST' : 'PUT', isNew ? '/api/pantry' : `/api/pantry/${it.id}`, payload);
        if (walking) { st.walk.added += 1; nextInWalk(); return; }
        toast(isNew ? `Added ${payload.name}.` : `Saved ${payload.name}.`, 'ok');
        if (turn === st.turn) done();
      } catch (err) {
        if (turn !== st.turn) {
          if (!(err && err.handled)) toastError(err);
          return;
        }
        button.disabled = false;
        error.textContent = (err && (err.detail || err.message)) ? String(err.detail || err.message) : 'This could not be saved.';
        error.hidden = false;
      }
    });
    // Every remove asks first (owner, 2026-12-19).
    const remove = isNew ? null : btn('Remove', 'link-btn', (e) => KH.confirm.inline(foot, e.currentTarget, {
      message: `Remove ${it.name} from the pantry?`,
      confirmText: 'Remove',
      onConfirm: async () => {
        await request('DELETE', `/api/pantry/${it.id}`);
        toast(`Removed ${it.name}.`, 'ok');
        if (turn === st.turn) done();
        return true;
      },
    }));
    if (walking) foot.append(btn('Stop', 'secondary', () => endWalk()), btn('Skip', 'secondary', () => nextInWalk()), save);
    else foot.append(...[btn(st.fromPage ? 'Cancel' : 'Back', 'secondary', done), remove, save].filter(Boolean));
    showUnit();
    if (isNew && !walking) name.focus();
  }

  // ---------------------------------------------------------------- 3. set up from a photo (local AI only)
  async function photoOffered() {
    if (!KH.ai || !KH.ai.uploadPhoto) return false;
    try { const s2 = await KH.ai.status(); return !!(s2 && s2.features && s2.features.pantry_photo); } catch (e) { return false; }
  }

  // Bulk grocery scan (owner, 2026-12-20): lay the shopping on the table and take as many photos as you like, or pick saved ones.
  // They are read one at a time, so a small AI on your own network copes. Each photo shows how it went, with Try again and Retake.
  // Then one list of everything found, each with its photo, how sure the AI was and the close matches, to tick and go through.
  const bulk = { photos: [], place: 'cupboard' };
  function dropBulk() { for (const ph of bulk.photos) URL.revokeObjectURL(ph.url); bulk.photos = []; }
  dlg.addEventListener('close', dropBulk);

  function showPhoto() {
    const turn = ++st.turn;
    scaleStop();
    const { body, foot } = fillSheet('Add from photos', 'Take photos of your shopping, a shelf, the fridge or the freezer. You check each thing before it is added.');
    const placeSeg = h('div', { class: 'segmented meal-seg', id: 'pantry-photo-place' },
      P.PLACES.map((p) => [h('input', { type: 'radio', name: 'pantry-photo-place', id: `pantry-photo-place-${p}`, value: p, checked: p === bulk.place }),
        h('label', { for: `pantry-photo-place-${p}` }, PLACE_LABEL[p])]));
    placeSeg.addEventListener('change', () => { bulk.place = $('input[name="pantry-photo-place"]:checked', dlg).value; });
    const camera = h('input', { id: 'pantry-photo-file', class: 'sr-only', type: 'file', accept: 'image/*', capture: 'environment' });
    const saved = h('input', { id: 'pantry-photo-saved', class: 'sr-only', type: 'file', accept: 'image/*', multiple: true });
    const list = h('ul', { class: 'pantry-bulk', id: 'pantry-bulk', role: 'list' });
    const status = h('p', { class: 'muted', role: 'status', 'aria-live': 'polite' });
    const error = h('p', { class: 'form-error', role: 'alert', hidden: true });
    let retake = null; // the photo a Retake replaces
    const addFiles = (files) => {
      for (const f of Array.from(files || [])) {
        const ph = { file: f, url: URL.createObjectURL(f), jpeg: null, state: 'waiting', answer: null, error: '' };
        if (retake) { const i = bulk.photos.indexOf(retake); URL.revokeObjectURL(retake.url); bulk.photos.splice(i < 0 ? bulk.photos.length : i, i < 0 ? 0 : 1, ph); retake = null; }
        else bulk.photos.push(ph);
      }
      draw();
    };
    camera.addEventListener('change', () => { addFiles(camera.files); camera.value = ''; });
    saved.addEventListener('change', () => { addFiles(saved.files); saved.value = ''; });
    const STATE_TEXT = { waiting: 'Not read yet', reading: 'Reading…', failed: 'Could not be read' };
    function draw() {
      clear(list);
      bulk.photos.forEach((ph, i) => {
        const n = ph.answer && ph.answer.items ? ph.answer.items.length : 0;
        const text = ph.state === 'done' ? (n ? `${n} ${n === 1 ? 'thing' : 'things'} found` : 'Nothing found') : STATE_TEXT[ph.state];
        const tools = h('span', { class: 'pantry-bulk-tools' });
        if (ph.state === 'failed') tools.append(btn('Try again', 'link-btn', () => readAll([ph])));
        if (ph.state !== 'reading') {
          tools.append(btn('Retake', 'link-btn', () => { retake = ph; camera.click(); }),
            btn('Remove', 'link-btn', () => { URL.revokeObjectURL(ph.url); bulk.photos.splice(bulk.photos.indexOf(ph), 1); draw(); }));
        }
        list.append(h('li', { class: `pantry-bulk-row is-${ph.state}` },
          h('img', { class: 'pantry-bulk-img', src: ph.url, alt: `Photo ${i + 1}` }),
          h('span', { class: 'pantry-bulk-text' }, h('b', {}, `Photo ${i + 1}`), h('span', { class: 'hint' }, ph.state === 'failed' && ph.error ? `${text}: ${ph.error}` : text)),
          tools));
      });
      const waiting = bulk.photos.filter((ph) => ph.state === 'waiting' || ph.state === 'failed').length;
      const found = bulk.photos.reduce((t, ph) => t + (ph.state === 'done' && ph.answer && ph.answer.items ? ph.answer.items.length : 0), 0);
      readBtn.hidden = !waiting;
      readBtn.textContent = waiting === 1 ? 'Read the photo' : `Read ${waiting} photos`;
      reviewBtn.hidden = !found || reading;
      reviewBtn.textContent = found === 1 ? 'Check 1 thing' : `Check ${found} things`;
    }
    let reading = false;
    async function readAll(only) {
      if (reading) return;
      const todo = only || bulk.photos.filter((ph) => ph.state === 'waiting' || ph.state === 'failed');
      if (!todo.length) { error.textContent = 'Take or choose a photo first.'; error.hidden = false; return; }
      error.hidden = true;
      reading = true;
      let asked = false;
      for (let k = 0; k < todo.length; k += 1) {
        const ph = todo[k];
        if (turn !== st.turn || !bulk.photos.includes(ph)) continue;
        ph.state = 'reading'; ph.error = '';
        status.textContent = `Reading photo ${bulk.photos.indexOf(ph) + 1}… this can take a minute on your own AI.`;
        draw();
        try {
          if (!ph.jpeg) ph.jpeg = await KH.ai.prepareJpeg(ph.file);
          // The first photo asks for consent like any photo; the rest of this batch goes on the same answer.
          const answer = asked ? await KH.ai.uploadPhoto('pantry', ph.jpeg, false)
            : await KH.ai.withConsent('photos', () => KH.ai.uploadPhoto('pantry', ph.jpeg, false), () => KH.ai.uploadPhoto('pantry', ph.jpeg, true), readBtn, 'photos');
          if (!answer) { ph.state = 'waiting'; break; } // the person said no
          asked = true;
          ph.answer = answer; ph.state = 'done';
        } catch (err) {
          ph.state = 'failed';
          ph.error = (err && !err.handled && (err.detail || err.message)) || '';
        }
        if (turn !== st.turn) { reading = false; return; }
        draw();
      }
      reading = false;
      status.textContent = '';
      if (turn === st.turn) draw();
    }
    const readBtn = btn('Read the photos', 'primary', () => readAll());
    const reviewBtn = btn('Check what was found', 'primary', () => showFoundMany());
    reviewBtn.hidden = true;
    const takeBtn = h('label', { class: 'btn secondary', for: camera.id }, 'Take a photo');
    const pickBtn = h('label', { class: 'btn secondary', for: saved.id }, 'Choose saved photos');
    body.append(
      h('fieldset', { class: 'field' }, h('legend', {}, 'These photos are of'), placeSeg),
      h('div', { class: 'pantry-bulk-add' }, camera, takeBtn, saved, pickBtn),
      list,
      h('p', { class: 'hint' }, 'Photos go only to the AI on your own network, never to a cloud AI. They are not kept. Medicines are left out.'),
      status, error);
    foot.append(btn('Back', 'secondary', showList), readBtn, reviewBtn);
    draw();
    if (!bulk.photos.length) setTimeout(() => camera.click(), 0); // the camera first (owner, 2026-12-20)
  }

  // Everything found in this batch, in one list: its photo, how sure the AI was, and the close matches it found.
  function showFoundMany() {
    const items = [];
    for (const ph of bulk.photos) for (const it of (ph.answer && ph.answer.items) || []) items.push({ ...it, photo: ph.url });
    showFound({ items, notice: 'Check each one before you add it.' }, bulk.place);
  }

  function showFound(answer, place) {
    ++st.turn;
    const { body, foot } = fillSheet('What the photos show', answer.notice || 'Check each one before you add it.');
    const items = (answer && answer.items) || [];
    if (!items.length) {
      body.append(h('p', { class: 'empty-state' }, answer.message || 'No food was found in these photos.'));
      foot.append(btn('Back', 'secondary', showList), btn('Try other photos', 'primary', showPhoto));
      return;
    }
    const SURE = { high: 'Sure', medium: 'Fairly sure', low: 'Not sure' };
    const boxes = items.map((it, i) => {
      const box = h('input', { type: 'checkbox', id: `pantry-found-${i}`, checked: !!it.ticked });
      const bits = [];
      if (it.count) bits.push(it.count === 1 ? '1 seen' : `${it.count} seen`);
      if (it.opened) bits.push('one open');
      const close = (it.candidates || []).slice(0, 3).map((f) => f.name).filter(Boolean);
      if (close.length) bits.push(`close matches: ${close.join(', ')}`);
      const sure = it.confidence && SURE[it.confidence];
      return [box, h('label', { class: `check pantry-found-row sure-${it.confidence || 'none'}`, for: box.id }, box,
        it.photo ? h('img', { class: 'pantry-found-img', src: it.photo, alt: '' }) : null,
        h('span', { class: 'check-text' }, it.name, sure ? h('span', { class: 'pantry-sure' }, sure) : null,
          bits.length ? h('span', { class: 'hint' }, bits.join(' · ')) : null))];
    });
    body.append(h('p', { class: 'hint' }, 'Tick what you want to add. Each one opens in turn so you can pick the right food and fill in the amounts.'),
      h('div', { class: 'pantry-found' }, boxes.map(([, label]) => label)));
    const go = btn('Go through them', 'primary', () => {
      const chosen = items.filter((_, i) => boxes[i][0].checked);
      if (!chosen.length) { toast('Tick at least one.', 'info'); return; }
      st.walk = { at: -1, added: 0, items: chosen.map((it) => ({
        item: { name: it.name, place, packs: Math.max(0, Math.min(999, Math.round(Number(it.count) || 0) - (it.opened ? 1 : 0))) },
        candidates: it.candidates || [], opened: !!it.opened,
      })) };
      dropBulk(); // the photos are done with
      nextInWalk();
    });
    foot.append(btn('Back to the photos', 'secondary', showPhoto), go);
  }

  function nextInWalk() {
    if (!st.walk) { showList(); return; }
    st.walk.at += 1;
    if (st.walk.at >= st.walk.items.length) { endWalk(); return; }
    showItem(null, st.walk.items[st.walk.at]);
  }
  function endWalk() {
    const added = st.walk ? st.walk.added : 0;
    st.walk = null;
    if (added) toast(added === 1 ? 'Added 1 item.' : `Added ${added} items.`, 'ok');
    done();
  }

  // ---------------------------------------------------------------- 3. links to Grocy and Tandoor (app/pantry_links.py)
  async function loadLinks() {
    try { return await request('GET', '/api/pantry/links'); } catch (e) { return null; }
  }
  const linkOf = (info, app) => (info && info.links.find((l) => l.app === app)) || null;

  async function linksSection(turn) {
    const info = await loadLinks();
    if (!info || !info.enabled || !info.can_use || turn !== st.turn) return null;
    const grocy = linkOf(info, 'grocy');
    const tandoor = linkOf(info, 'tandoor');
    const status = h('p', { class: 'muted', role: 'status', 'aria-live': 'polite' });
    const row = h('div', { class: 'pantry-links' });
    if (grocy) row.append(btn('Bring in from Grocy', 'secondary', (e) => importGrocy(e.currentTarget, status)));
    if (tandoor) row.append(btn('Mark on hand in Tandoor', 'secondary', (e) => tandoorOnHand(e.currentTarget, status)));
    // In the iPhone app the links are set up in the server's web app, so no key is typed on the phone (setup_here: false).
    if (info.setup_here === false) {
      if (!grocy && !tandoor) return h('div', {}, h('h3', { class: 'make-h' }, 'Your other apps'),
        h('p', { class: 'muted' }, "To use Grocy or Tandoor here, link them in your server's web app first."));
    } else {
      row.append(btn(grocy || tandoor ? 'Grocy and Tandoor' : 'Link Grocy or Tandoor', 'link-btn', () => showLinks(info)));
    }
    return h('div', {}, h('h3', { class: 'make-h' }, 'Your other apps'), row, status);
  }

  async function importGrocy(button, status) {
    button.disabled = true;
    status.textContent = 'Bringing your stock in from Grocy…';
    try {
      const res = await request('POST', '/api/pantry/links/grocy/import');
      if (res.error) { status.textContent = res.message || 'Grocy could not be reached.'; button.disabled = false; return; }
      toast(`From Grocy: ${res.added} added, ${res.updated} updated${res.emptied ? `, ${res.emptied} now none left` : ''}.`, 'ok');
      showList();
    } catch (e) { button.disabled = false; status.textContent = ''; toastError(e); }
  }

  async function tandoorOnHand(button, status) {
    button.disabled = true;
    status.textContent = 'Marking what you have in Tandoor…';
    try {
      const res = await request('POST', '/api/pantry/links/tandoor/on-hand');
      const parts = [res.error ? res.message || 'Tandoor could not be reached.' : `Tandoor: ${res.matched} found, ${res.changed} changed.`];
      if (res.not_found.length) parts.push(`Not in Tandoor by that name: ${res.not_found.slice(0, 8).join(', ')}${res.not_found.length > 8 ? '…' : ''}.`);
      status.textContent = parts.join(' ');
    } catch (e) { status.textContent = ''; toastError(e); }
    button.disabled = false;
  }

  function showLinks(info) {
    ++st.turn;
    const { body, foot } = fillSheet('Grocy and Tandoor', 'Link the pantry to your own apps. Only names and amounts are sent.');
    for (const app of info.apps) {
      const current = linkOf(info, app.id);
      const urlId = `pantry-link-url-${app.id}`;
      const keyId = `pantry-link-key-${app.id}`;
      const url = h('input', { id: urlId, type: 'url', autocomplete: 'off', placeholder: `https://${app.id}.example.com`, value: current ? current.base_url : '' });
      const key = h('input', { id: keyId, type: 'password', autocomplete: 'off', placeholder: current && current.key_set ? 'Saved. Type a new one to change it.' : '' });
      const status = h('p', { class: 'muted', role: 'status', 'aria-live': 'polite' },
        current && current.last_test_error ? 'The last test did not work.' : current && current.last_test_at ? 'The last test worked.' : '');
      const save = btn(current ? 'Save and test' : 'Link and test', 'primary', async (e) => {
        const button = e.currentTarget;
        button.disabled = true;
        try {
          const payload = { base_url: url.value.trim() };
          if (key.value) payload.key = key.value;
          await request('PUT', `/api/pantry/links/${app.id}`, payload);
          key.value = '';
          const test = await request('POST', `/api/pantry/links/${app.id}/test`);
          status.textContent = test.ok ? `${app.name} answered. It is linked.` : (test.message || 'The test did not work.');
          const fresh = await loadLinks();
          if (fresh) info = fresh;
        } catch (err) { status.textContent = String((err && (err.detail || err.message)) || 'This could not be saved.'); }
        button.disabled = false;
      });
      const remove = current ? btn('Remove', 'link-btn', (e) => KH.confirm.inline(e.currentTarget.parentElement, e.currentTarget, {
        message: `Remove the link to ${app.name}? Its address and key are deleted here. Nothing changes in ${app.name}.`,
        confirmText: 'Remove',
        onConfirm: async () => { await request('DELETE', `/api/pantry/links/${app.id}`); const fresh = await loadLinks(); if (fresh) showLinks(fresh); return true; },
      })) : null;
      body.append(h('section', { class: 'pantry-link' },
        h('h3', { class: 'make-h' }, app.name),
        field(urlId, 'Address', url, info.private_hosts ? 'A home address works when your admin allowed it.' : 'Use the https address of your app.'),
        field(keyId, app.key_name, key, app.key_help),
        h('div', { class: 'pantry-link-actions' }, save, remove), status));
    }
    body.append(h('p', { class: 'muted' }, 'Grocy: Bring in from Grocy copies your stock here, and Make it takes what you use out of Grocy too, for things Grocy counts in grams. Tandoor: Mark on hand sets on hand for each Tandoor food with the same name as a pantry item.'));
    foot.append(btn('Back', 'secondary', showList));
  }

  // ---------------------------------------------------------------- Make it: take what was used out of stock
  // lines: [{food_id, grams}]. Answers null when nothing in the pantry is one of these foods.
  async function matching(foodIds) {
    let items;
    try { items = (await request('GET', '/api/pantry')).items; } catch (e) { return null; }
    const wanted = new Set(foodIds);
    return items.some((it) => it.food_id != null && wanted.has(it.food_id)) ? items : null;
  }
  async function use(lines) {
    const res = await request('POST', '/api/pantry/use', { items: lines });
    const parts = [];
    if (res.used.length) parts.push(`Taken from the pantry: ${res.used.map((u) => `${u.name} ${u.grams} g`).join(', ')}.`);
    if (res.short.length) parts.push('Some of it was more than the pantry had.');
    if (res.unknown.length) parts.push(`Check ${res.unknown.map((u) => u.name).join(', ')}: the pack size is not known.`);
    if (res.grocy && res.grocy.error) parts.push('Grocy could not be updated.');
    else if (res.grocy && res.grocy.sent) parts.push('Grocy was updated too.');
    return parts.join(' ');
  }

  // ---------------------------------------------------------------- open and close
  openBtn.addEventListener('click', (e) => { st.fromPage = false; showList(); sheets.open(dlg, e.currentTarget); });
  dlg.addEventListener('close', () => { ++st.turn; scaleStop(); st.fromPage = false; });

  // For the Kitchen's pantry page: open the sheet straight at one item, a new item, the scanner or the photo walk, in `home`.
  function fromPage(trigger, home, items, run) {
    st.fromPage = true;
    st.items = items || st.items;
    if (home !== undefined) st.home = home;
    run();
    if (!dlg.open) sheets.open(dlg, trigger || openBtn);
  }
  KH.views = KH.views || {};
  KH.views.pantry = {
    open: (trigger) => { st.fromPage = false; showList(); sheets.open(dlg, trigger || openBtn); }, matching, use, photoOffered, canScan,
    edit: (item, trigger, home, items) => fromPage(trigger, home, items, () => showItem(item)),
    add: (trigger, home, items) => fromPage(trigger, home, items, () => showItem(null)),
    photo: (trigger, home, items) => fromPage(trigger, home, items, () => showPhoto()),
    // From a receipt (js/views/receipt.js): each ticked line opens in turn as a new item, as after a photo.
    receipt: (trigger, home, items, drafts) => fromPage(trigger, home, items, () => {
      st.walk = { at: -1, added: 0, from: 'receipt', items: drafts.map((d) => ({ item: d.item, candidates: d.candidates || [], opened: false })) };
      nextInWalk();
    }),
    scan: (trigger, home, items) => { st.fromPage = true; st.items = items || st.items; if (home !== undefined) st.home = home; scanToAdd(trigger); },
  };
})();
