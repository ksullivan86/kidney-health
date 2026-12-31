/* Kidney Diet Log — the Pantry sheet (design note 41).

   1. The list: what is in the cupboard, fridge and freezer, with how much is left.
   2. One item: its name, the food it is (so Make it can take what it used), where it is kept, unopened packs and their size,
      the grams left in the open pack, the empty container's weight, a best-before date and a barcode. With a kitchen scale,
      weighing fills in the open grams once the weight holds still: the weight less the box.
   2b. Weigh the box (owner, 2026-12-22). A full, unopened box less the food the label says is in it is what the packaging weighs
      (kept in tare_g). After that, the whole box on the scale says how much is left, and how much went since the last time, which
      can go in the log. The weight can be typed too. Rules in js/engine/pantry.js (fullBox, openBox).

   3. Set up from a photo (design note 41 §8): offered only when the server says its own local AI can read one
      (GET /api/ai/status → features.pantry_photo). The person says where the photo is of, takes it, and gets a list to tick.
      Then each ticked item opens in turn as a new item ("Item 2 of 5"), with the foods that match it, the count seen, and
      the box weighed. Add and next, or Skip. Nothing is added without a tap. The photo is redrawn on the device
      without camera data (KH.ai.prepareJpeg) and is not kept.
   4. "Scan to add" opens Add many, from here and from Kitchen → Pantry: the one scanner for many barcodes and photos in a row. A
      product it finds fills in the name, the food, the barcode and the size of a pack; one it does not find keeps the barcode. A
      barcode already in the pantry gets the packs added. "Scan" on an item fills in its barcode with the Scan sheet.
   4b. After a receipt is read (js/views/receipt.js), the lines the person ticked open in turn the same way ("Item 2 of 5, from
      your receipt"), with the food each line was linked to.
   5. Locations (design note 68; "home" in the code): in a household with more than one, a row of buttons picks the pantry shown. It
      opens on the location the phone is at, else the main one (js/engine/home_place.js). A new item goes in the one shown; an item can be moved.
   6. The item form shows what most items need (name, food, where, packs, pack size, the open pack, best before). What is counted,
      the container's weight and the barcode are under "More".

   7. A photo of each item (js/views/pics.js, design note 63): the person's own, or the product's from Open Food Facts when they turned
      that on. In the item form it is kept with Save; from the Kitchen's page a tap on the photo opens it alone, camera first.

   Built with h(). The scale is let go when the sheet closes or the weighing ends. */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, $$, h, clear, request, toast, toastError, util, sheets } = KH;

  const dlg = $('#sheet-pantry');
  const openBtn = $('#btn-pantry');
  if (!dlg || !openBtn || !KH.pantry) return;
  sheets.setup(dlg);

  const P = KH.pantry;
  const PLACE_LABEL = { cupboard: 'Cupboard', fridge: 'Fridge', freezer: 'Freezer' };
  const UNIT_LABEL = { g: 'Grams', ml: 'Milliliters', pcs: 'Pieces' };
  const st = { turn: 0, items: [], walk: null, homes: [], home: null, fromPage: false };
  // Opened from the Kitchen's pantry page (js/views/pantry_page.js): when the item or the walk is done, the sheet closes and the page
  // shows the change. Opened from Add, it goes back to its own list.
  const done = () => { if (st.fromPage) dlg.close(); else showList(); };

  // A household's locations (design note 47): with two or more, the list shows one at a time and a new item goes in it.
  async function loadHomes(house) {
    if (!house) { st.homes = []; st.home = null; return; }
    try {
      const res = await request('GET', '/api/household/homes', undefined, { noQueue: true });
      st.homes = res.homes;
      st.home = (await KH.homePlace.pick(st.homes)).home; // the one the phone is at, else the main one (design note 68)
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
    return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-US', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
  }

  // ---------------------------------------------------------------- the scale
  // The one reader every screen uses (js/views/scale.js), so the pantry finds the scale as logging a food does (owner, 2026-12-25).
  // One steady weight, then it lets go. The words say what is wrong; Take over when someone else has it; a button to try again.
  let boxNow = null;
  function scaleStop() { if (boxNow) boxNow.stop(); }
  function scaleBox(prefix) {
    const status = h('p', { class: 'muted', role: 'status', 'aria-live': 'polite', id: `${prefix}-status` });
    const again = btn('Try the scale', 'secondary', () => read(), { id: `${prefix}-again`, hidden: true });
    const take = btn('Take over', 'secondary', () => rd.takeOver(), { id: `${prefix}-take`, hidden: true });
    let then = null;
    let ask = '';
    const rd = KH.scaleLive.reader((v) => {
      pick.draw(v);
      take.hidden = !v.holder;
      if (!v.available) {
        end('Try the scale');
        say('No scale was found. Turn it on and try again, or weigh the box on another scale and type the weight.');
      } else if (!v.live) {
        const waiting = !v.view || ['idle', 'connecting'].includes(v.view.state);
        say(`${v.text}${v.holder ? ' You can take over, or type the weight.' : waiting ? '' : ' You can also type the weight.'}`);
      } else if (v.grams == null) say(v.text);
      else if (!v.steady) say(`${v.grams.toFixed(1)} g. Hold still…`);
      else if (!KH.scaleEngine.fillable(v.grams)) say(ask);
      else { end('Weigh again'); say(''); then(v.grams); }
    });
    const pick = KH.scaleLive.picker(`${prefix}-pick`, (id) => rd.use(id));
    function say(text) { if (status.textContent !== text) status.textContent = text; }
    function end(label) { rd.stop(); again.textContent = label; again.hidden = false; take.hidden = true; pick.draw(); }
    function read(onSteady = then, words = ask) {
      then = onSteady; ask = words;
      again.hidden = true;
      rd.start();
    }
    const box = { el: h('div', { class: 'pantry-scale' }, status, pick.el, h('div', { class: 'pantry-bulk-add' }, take, again)), say, read,
      stop() { if (rd.open) { end('Weigh again'); say(''); } } };
    scaleStop();
    boxNow = box;
    return box;
  }

  // ---------------------------------------------------------------- 1. the list
  async function showList() {
    const turn = ++st.turn;
    scaleStop();
    const { body, foot } = fillSheet('Pantry', 'What is in your cupboard, fridge and freezer. Make it takes what you use out of here.');
    body.append(h('p', { class: 'muted', role: 'status' }, 'Loading your pantry…'));
    st.walk = null;
    // Scanning is the way most things go in (owner, 2026-12-21), so it is first: one or many barcodes, and photos of the rest, in a
    // row without going back here (Add many, below).
    const scanBtn = btn('Scan to add', 'primary', () => showPhoto(), { id: 'pantry-scan-add', hidden: !canScan() });
    foot.append(btn('Close', 'secondary', () => dlg.close()),
      btn(canScan() ? 'Add by hand' : 'Add an item', canScan() ? 'secondary' : 'primary', () => showItem(null), { id: 'pantry-add-hand' }), scanBtn);
    if (!canScan()) photoOffered().then((yes) => { if (yes && turn === st.turn) { scanBtn.textContent = 'Add from photos'; scanBtn.hidden = false; } });
    let items;
    let house = null;
    let wanted = 0;
    try {
      const out = await request('GET', '/api/pantry');
      ({ items, household: house = null, photos_wanted: wanted = 0 } = out);
      KH.pics.loaded(out);
    } catch (e) {
      if (turn === st.turn) { clear(body); body.append(h('p', { class: 'form-error', role: 'alert' }, e && e.status === 503 && e.detail ? e.detail : 'Your pantry could not be loaded. Try again.')); }
      return;
    }
    await loadHomes(house);
    if (turn !== st.turn) return;
    if (manyHomes()) items = items.filter((it) => it.home_id === st.home);
    st.items = items;
    if (wanted) KH.pics.find(() => {}); // product photos, shown the next time the list is drawn
    clear(body);
    // A household's pantry (design note 44 §2.1): everyone in it sees and changes the same items.
    if (house) body.append(h('p', { class: 'hint', id: 'pantry-household' }, `Shared with everyone in ${house}.`));
    if (manyHomes()) {
      body.append(h('div', { class: 'segmented meal-seg', id: 'pantry-home', role: 'radiogroup', 'aria-label': 'Location' },
        st.homes.map((x) => [h('input', { type: 'radio', name: 'pantry-home', id: `pantry-home-${x.id}`, value: String(x.id), checked: x.id === st.home,
          onchange: () => { st.home = x.id; KH.homePlace.choose(x.id); showList(); } }), h('label', { for: `pantry-home-${x.id}` }, x.name)])));
    }
    linksSection(turn).then((section) => { if (section && turn === st.turn) body.append(section); });
    if (!items.length) {
      body.append(h('p', { class: 'empty-state' }, 'Your pantry is empty. Scan the things you use most, such as oats, milk or protein powder. Make it takes what you use out of stock.'));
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
        if (!it.food_id) parts.push('No food matched yet');
        list.append(h('li', {}, h('button', { type: 'button', class: 'make-row pantry-row', onclick: () => showItem(it) }, it.photo ? KH.pics.img(it.photo.id, 'is-row') : null,
          h('span', { class: 'make-row-main' }, h('span', { class: 'make-row-name' }, it.name, KH.foodSource.byId(it.food_id)), h('span', { class: 'make-row-sub' }, parts.join(' · ')))),
          (it.unit || 'g') === 'g' ? btn('Weigh', 'link-btn', () => showWeigh(it), { 'aria-label': `Weigh ${it.name}` }) : ''));
      }
      body.append(h('h3', { class: 'make-h' }, PLACE_LABEL[place]), list);
    }
  }

  // ---------------------------------------------------------------- scanning (KH.scan in pick mode)
  const canScan = () => !!(KH.scan && typeof KH.scan.open === 'function');
  const sameCode = (a, b) => !!a && !!b && String(a).replace(/^0+/, '') === String(b).replace(/^0+/, '');
  // The printed size of the whole pack, as the pantry keeps it: { pack_g, unit }, or null (owner, 2026-12-22: "it should also add
  // the weight"). `size` is { amount, unit } from a barcode or a photo.
  const packFrom = (size) => (size && size.amount > 0 ? { pack_g: size.amount, unit: size.unit === 'ml' ? 'ml' : 'g' } : null);
  async function barcodeLookup(code, format = 'unknown') {
    let res = await request('POST', '/api/foods/barcode', { code, format });
    // The iPhone answers a food it already has by itself, without the pack size: the server or Open Food Facts has that.
    if (KH.flags && KH.flags.DEVICE && res && res.food && !res.pack && res.source !== 'local') {
      try { res = await request('POST', '/api/foods/barcode', { code, format, refresh: true }); } catch (e) { /* the food is enough */ }
    }
    return res;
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
    const blank = { name: '', food_id: null, food_name: null, place: 'cupboard', packs: 1, pack_g: null, open_g: null, tare_g: null, best_before: null, barcode: null };
    const it = item || { ...blank, ...(draft ? draft.item : {}) };
    const walking = !!(draft && st.walk);
    const sub = walking ? `Item ${st.walk.at + 1} of ${st.walk.items.length}, from your ${st.walk.from || 'photo'}.${draft.opened ? ' One looked open: weigh it or type the grams left.' : ''}`
      : (note || (it.link_app === 'grocy' ? 'Brought in from Grocy.' : ''));
    const { body, foot } = fillSheet(isNew ? (walking ? it.name || 'Name this one' : 'Add to the pantry') : it.name, sub);
    let foodId = it.food_id;

    const name = h('input', { id: 'pantry-name', type: 'text', maxlength: '120', autocomplete: 'off', value: it.name });
    const foodShown = h('span', { class: 'pantry-food' }, it.food_name || (foodId ? 'A food you can no longer see' : 'None'));
    const showFood = (id, text) => { foodId = id; foodShown.textContent = text; unlink.hidden = !id; fixFood.hidden = !id; showFacts(); };
    // Its numbers and where they come from, to see that it is the right food (js/views/foodfacts.js).
    const facts = h('div', { id: 'pantry-facts' });
    let factsTurn = 0;
    const showFacts = async () => {
      const mine = ++factsTurn;
      if (!foodId) { clear(facts); return; }
      let food;
      try { food = await KH.api.food(foodId); } catch (e) { if (mine === factsTurn) clear(facts); return; }
      if (mine !== factsTurn || turn !== st.turn) return;
      clear(facts).append(KH.foodFacts.block(food), h('p', { class: 'facts-fix' }, 'Not right? ', btn('Pick another food', 'link-btn', () => search.focus()), ' ', fixFood));
    };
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
          showFood(f.id, f.name); clear(results); search.value = ''; auto = false;
          if (!name.value.trim()) name.value = f.name;
        }), KH.foodSource.warn(f)));
      }
      if (!found.length) results.append(h('li', { class: 'muted' }, 'No food by that name.'));
    });
    const unlink = btn('Unlink', 'link-btn', () => { showFood(null, 'None'); auto = false; });
    unlink.hidden = !foodId;
    // Its nutrition can be put right here too (owner, 2026-12-25). The item goes on with the corrected food.
    const fixFood = btn('Correct the numbers', 'link-btn', async (e) => {
      const trigger = e.currentTarget;
      const id = foodId;
      let food;
      try { food = await KH.api.food(id); } catch (err) {
        toast(err.status === 404 ? 'Someone else in your household saved this food, so only they can correct it. You can pick another food.' : err.message, 'error'); return;
      }
      if (turn !== st.turn || id !== foodId) return;
      if (!KH.views.add.canFix(food)) { toast('This food is measured as prepared, so its numbers cannot be changed. Pick another food.', 'error'); return; }
      KH.views.add.correctFood(food, { trigger, onFixed: (mine) => { if (turn === st.turn) { showFood(mine.id, mine.name); auto = false; } } });
    });
    fixFood.hidden = !foodId;
    const picks = h('ul', { class: 'pantry-results', role: 'list' });
    for (const f of (walking && draft.candidates) || []) {
      picks.append(h('li', {}, btn(f.brand ? `${f.name} (${f.brand})` : f.name, 'link-btn', () => { showFood(f.id, f.name); auto = false; }), KH.foodSource.warn(f)));
    }
    // The food is picked from the name (owner, 2026-12-21: "why does it need to be linked? that seems like alot more work"): the
    // closest match from the AI, or else the top food search result for the name, as you type. It shows, so a wrong one can be
    // changed; once you pick or unlink one yourself, it is left alone.
    let auto = !foodId;
    let guessTurn = 0;
    let guessTimer = null;
    const guess = () => {
      clearTimeout(guessTimer);
      guessTimer = setTimeout(async () => {
        const q = name.value.trim();
        const mine = ++guessTurn;
        if (!auto || q.length < 2) return;
        let found;
        try { found = (await KH.api.foods({ q, limit: 1 })).foods || []; } catch (e) { return; }
        if (mine !== guessTurn || !auto || turn !== st.turn) return;
        if (found.length) showFood(found[0].id, found[0].name); else showFood(null, 'None');
      }, 350);
    };
    if (auto && walking && draft.candidates && draft.candidates[0]) showFood(draft.candidates[0].id, draft.candidates[0].name);
    name.addEventListener('input', guess);
    if (auto && !foodId) guess(); else showFacts();

    const homeSel = manyHomes() ? h('select', { id: 'pantry-item-home' },
      st.homes.map((x) => h('option', { value: String(x.id), selected: x.id === (isNew ? st.home : it.home_id) }, x.name))) : null;
    const homeField = homeSel ? field('pantry-item-home', 'Location', homeSel) : null;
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
    const codeBtn = canScan() ? btn('Scan', 'secondary', (e) => KH.scan.open({ trigger: e.currentTarget, onPick: ({ food, code, pack = null, warning = null }) => {
      if (pack && !packG.value.trim()) usePack(pack);
      if (code) { barcode.value = code; codeStatus.textContent = `Barcode ${code}.${warning ? ` ${warning}` : ''}`; }
      if (food && !foodId) { auto = false; showFood(food.id, food.name); if (!name.value.trim()) name.value = food.name; }
    } }), { id: 'pantry-barcode-scan' }) : null;
    const scale = scaleBox('pantry-item');
    // Weigh the box: with the kitchen scale, or with the weight typed in. A typed weight is used once.
    const gross = numberInput('pantry-gross', null);
    let typed = false;
    gross.addEventListener('input', () => { scale.stop(); typed = gross.value.trim() !== ''; });
    const boxWeight = (then) => {
      if (typed && Number(gross.value) > 0) { typed = false; scaleStop(); then(Number(gross.value)); return; }
      scale.read((g) => { if (turn !== st.turn) return; gross.value = String(Math.round(g * 10) / 10); typed = false; then(g); }, 'Put the box on the scale.');
    };
    const fullBtn = btn('It is full, not opened', 'secondary', () => boxWeight((g) => {
      const got = P.fullBox(g, numOrNull(packG));
      if (got.problem) { scale.say(PROBLEM[got.problem]); if (got.problem === 'size') packG.focus(); return; }
      tareG.value = String(got.tare);
      if (!Number(packs.value)) packs.value = '1';
      scale.say(`${P.qty(g)}, less ${P.qty(numOrNull(packG))} of food: the empty box weighs ${P.qty(got.tare)}. Weigh it again any time to see what is left.`);
    }), { id: 'pantry-weigh-full' });
    const openedBtn = btn('It is open', 'secondary', () => boxWeight((g) => {
      // A draft with an open pack seen has it left out of the unopened ones already.
      const got = P.openBox({ packs: draft && draft.opened ? 0 : Number(packs.value || 0), pack_g: numOrNull(packG), open_g: numOrNull(openG), tare_g: numOrNull(tareG) }, g);
      if (!(draft && draft.opened)) packs.value = String(got.packs);
      openG.value = got.open_g == null ? '' : String(got.open_g);
      scale.say(leftText(got, g, numOrNull(tareG)));
    }), { id: 'pantry-weigh-open' });
    const usePack = (pack) => {
      packG.value = String(pack.pack_g);
      const radio = $(`#pantry-unit-${pack.unit}`, unitSeg);
      if (radio) radio.checked = true;
      showUnit();
    };
    const error = h('p', { class: 'form-error', role: 'alert', hidden: true });
    const packField = field('pantry-pack-g', 'Grams in a full pack', packG, 'From the label. Leave it empty if you do not know.');
    const openField = field('pantry-open-g', 'Grams left in the open pack', openG, 'Leave it empty if none is open.');
    const tareField = field('pantry-tare-g', 'The empty box, in grams', tareG, 'Taken off each time you weigh it. Weigh a full one and the app works it out.');
    const weighBox = h('fieldset', { class: 'field pantry-weigh', id: 'pantry-weigh' }, h('legend', {}, 'Weigh the box'),
      h('span', { class: 'hint' }, 'Put the whole box on the scale, food and all.'),
      h('div', { class: 'form-grid' }, field('pantry-gross', 'The whole box, in grams', gross), tareField),
      h('div', { class: 'pantry-bulk-add' }, fullBtn, openedBtn), scale.el);
    const unitHint = h('span', { class: 'hint', id: 'pantry-unit-hint' });
    const unitNow = () => ($('input[name="pantry-unit"]:checked', unitSeg) || {}).value || 'g';
    const showUnit = () => {
      const u = unitNow();
      $('label', packField).textContent = `${UNIT_LABEL[u]} in a full pack`;
      $('label', openField).textContent = `${UNIT_LABEL[u]} left in the open pack`;
      weighBox.hidden = u !== 'g';
      unitHint.textContent = u === 'g' ? '' : 'Make it takes out only what is counted in grams. Change this one by hand.';
    };
    unitSeg.addEventListener('change', showUnit);

    const more = h('details', { class: 'pantry-more', id: 'pantry-more' }, h('summary', {}, 'More: grams or pieces, the barcode'),
      h('fieldset', { class: 'field' }, h('legend', {}, 'Counted in'), unitSeg, unitHint),
      field('pantry-barcode', 'Barcode', barcode), codeBtn || '', codeStatus);
    if (it.unit && it.unit !== 'g') more.open = true;
    // A server from before photos says nothing about them (undefined), so none is offered.
    const photo = isNew ? (KH.pics.offered() ? KH.pics.editor({ name: () => name.value.trim(), photo: null }) : null)
      : it.photo !== undefined ? KH.pics.editor({ name: () => name.value.trim() || it.name, photo: it.photo }) : null;
    body.append(
      field('pantry-name', 'Name', name),
      photo ? h('div', { class: 'field' }, h('span', { class: 'label' }, 'Photo'), photo.el) : '',
      h('div', { class: 'field' }, h('label', { for: 'pantry-food' }, 'Food'), h('p', { class: 'pantry-food-row' }, foodShown, ' ', unlink), facts, search, results,
        picks.childNodes.length ? h('p', { class: 'hint' }, 'Foods of yours that match:') : null, picks.childNodes.length ? picks : null,
        h('span', { class: 'hint' }, 'Picked from the name. Change it if it is wrong. Make it uses it to take what you use out of stock.')),
      h('fieldset', { class: 'field' }, h('legend', {}, 'Kept in'), placeSeg),
      field('pantry-packs', 'Unopened packs', packs),
      packField, openField,
      weighBox,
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
        const kept = await request(isNew ? 'POST' : 'PUT', isNew ? '/api/pantry' : `/api/pantry/${it.id}`, payload);
        let photoFailed = false;
        if (photo) await photo.keep((jpeg) => sendPhoto(kept.id, jpeg)).catch(() => { photoFailed = true; });
        if (photoFailed) toast(`${payload.name} is saved, but its photo is not. Open it to try again.`, 'info');
        if (walking) { st.walk.added += 1; nextInWalk(); return; }
        if (!photoFailed) toast(isNew ? `Added ${payload.name}.` : `Saved ${payload.name}.`, 'ok');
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
    // An item with a barcode and no pack size, such as one added before the app read it: the barcode's own is filled in to check.
    if (it.barcode && it.pack_g == null) {
      barcodeLookup(it.barcode).then((res) => {
        const pack = packFrom(res && res.pack);
        if (!pack || turn !== st.turn || packG.value.trim() || (it.open_g != null && pack.unit !== unitNow())) return;
        usePack(pack);
        $('.hint', packField).textContent = `From the barcode. Check it against the label, then tap ${isNew ? 'Add' : 'Save'}.`;
      }).catch(() => {});
    }
    if (isNew && !walking) name.focus();
  }

  // ---------------------------------------------------------------- the photo alone
  const sendPhoto = (id, jpeg) => request(jpeg ? 'PUT' : 'DELETE', `/api/pantry/${id}/photo`, jpeg ? { jpeg } : undefined).then((res) => res.photo);
  function showItemPhoto(item) {
    ++st.turn;
    scaleStop();
    const { body, foot } = fillSheet(item.name, '');
    const photo = KH.pics.editor({ name: () => item.name, photo: item.photo, save: (jpeg) => sendPhoto(item.id, jpeg) });
    photo.el.classList.add('is-large');
    body.append(photo.el);
    foot.append(btn('Done', 'primary', done));
    return photo;
  }

  const PROBLEM = { size: 'Type the grams in a full pack first, from the label. The app takes that off to find what the box weighs.',
    light: 'That is less than the food in a full pack should weigh. Check the grams in a full pack, or it may be open.' };
  function leftText(got, gross, box) {
    const parts = [box == null ? `${P.qty(got.left)}, with the box. Type what the empty box weighs, or weigh a full one, and the app takes it off.`
      : `${P.qty(gross)}, less ${P.qty(box)} for the box: ${got.left > 0 ? `${P.qty(got.left)} left` : 'none left'}.`];
    if (got.over) parts.push('That is more than a full pack. Check the grams in a full pack and the weight of the empty box.');
    return parts.join(' ');
  }

  // ---------------------------------------------------------------- 2b. weigh the box: take some, check it, or a full one
  // Owner, 2026-12-25: "there should be something were you can re weigh and add the differance to your add for a snack or meal. also
  // should be able to test the stored weight is correct and no one has eaten from it without recording it". What it is for is picked
  // first. Nothing goes in a log without a tap. `give`: the entry sheet asks for the grams that went ("Weigh the box instead").
  const lastWeighed = (item) => (item.weighed_at ? `Last weighed ${util.fmtDateShort(String(item.weighed_at).slice(0, 10))}` : null);
  function showWeigh(item, { mode: first = null, give = null } = {}) {
    const turn = ++st.turn;
    scaleStop();
    const { body, foot } = fillSheet(`Weigh ${item.name}`, [P.amountText(item), lastWeighed(item)].filter(Boolean).join(' · '));
    const gross = numberInput('pantry-w-gross', null);
    const packG = numberInput('pantry-w-pack', item.pack_g);
    const tareG = numberInput('pantry-w-tare', item.tare_g);
    const scale = scaleBox('pantry-w');
    const result = h('p', { class: 'pantry-weigh-result', role: 'status', 'aria-live': 'polite', id: 'pantry-w-result' });
    const eaten = numberInput('pantry-w-eaten', null);
    const eatenField = field('pantry-w-eaten', 'What you took, in grams', eaten, 'Change it if someone else had some.');
    const error = h('p', { class: 'form-error', role: 'alert', hidden: true });
    const never = item.open_g == null && item.tare_g == null && item.packs > 0;
    const start = first || (never && item.pack_g != null ? 'full' : 'took');
    const MODES = give ? [['took', 'I took some']] : [['took', 'I took some'], ['check', 'Check the amount'], ['full', 'It is full']];
    const mode = h('div', { class: 'segmented meal-seg', id: 'pantry-w-mode', role: 'radiogroup', 'aria-label': 'What are you weighing it for?', hidden: !!give },
      MODES.map(([v, label]) => [
        h('input', { type: 'radio', name: 'pantry-w-mode', id: `pantry-w-${v}`, value: v, checked: v === start, onchange: () => { before = null; draw(); } }),
        h('label', { for: `pantry-w-${v}` }, label)]));
    const now = util.defaultMealForNow();
    const meals = h('fieldset', { class: 'field', id: 'pantry-w-meal' }, h('legend', {}, 'Log it to'), h('div', { class: 'segmented meal-seg' },
      ['breakfast', 'lunch', 'dinner', 'snack'].map((m) => [h('input', { type: 'radio', name: 'pantry-w-meal', id: `pantry-w-meal-${m}`, value: m, checked: m === now }),
        h('label', { for: `pantry-w-meal-${m}` }, KH.rules.MEAL_LABEL[m])])));
    const hint = h('p', { class: 'hint', id: 'pantry-w-hint' });
    const packField = field('pantry-w-pack', 'Grams in a full pack', packG, 'From the label.');
    const tareField = field('pantry-w-tare', 'The empty box, in grams', tareG, 'If you know it. Weigh a full one and the app works it out.');
    const fix = h('p', { class: 'pantry-w-fix' });
    let before = null; // the whole box before some was taken, when its own weight is not known
    let change = null; // the fields to save
    let took = null; // grams that can be logged
    const chosen = () => $('input[name="pantry-w-mode"]:checked', mode).value;
    const details = (text) => btn(text, 'secondary', () => showItem(item));

    function draw() {
      const m = chosen();
      const g = numOrNull(gross);
      const box = numOrNull(tareG);
      const it = { ...item, tare_g: box };
      const known = box != null && (item.open_g != null || !(item.packs > 0) || item.pack_g != null);
      change = null; took = null;
      let actions = [];
      let missing = false;
      clear(fix);
      result.textContent = '';
      error.hidden = true;
      packField.hidden = m !== 'full';
      tareField.hidden = m === 'full' || (m === 'took' && item.tare_g == null);
      hint.textContent = m === 'full' ? 'Put the full, unopened box on the scale.'
        : m === 'check' ? 'Weigh the box. The app compares it with what should be left.'
          : known ? 'Take what you want, then weigh the box.'
            : before == null ? 'Weigh the box before you take some, then again after. The difference is what you took.' : `Before: ${P.qty(before)}. Now take some and weigh the box again.`;
      if (m === 'full') {
        if (g > 0) {
          const got = P.fullBox(g, numOrNull(packG));
          result.textContent = got.problem ? PROBLEM[got.problem] : `The empty box weighs ${P.qty(got.tare)}. Next time, weigh it to see what is left.`;
          if (!got.problem) change = { packs: Math.max(1, item.packs || 0), pack_g: numOrNull(packG), tare_g: got.tare };
        }
        actions = [saveBtn('Save', 'primary')];
      } else if (item.unit && item.unit !== 'g') {
        result.textContent = 'This item is not counted in grams, so the scale cannot tell what is left. Change that under Details.';
        fix.append(details('Details'));
      } else if (m === 'took') {
        if (item.food_id == null) { fix.append(details('Pick its food')); missing = true; }
        if (known && g > 0) {
          const got = P.openBox(it, g);
          if (got.over) { result.textContent = leftText(got, g, box); fix.append(details('Correct the details')); } else if (!(got.eaten > 0)) result.textContent = `${leftText(got, g, box)} Nothing has gone since last time.`;
          else {
            result.textContent = `${P.qty(got.eaten)} has gone. ${P.qty(got.left)} left.`;
            took = got.eaten; change = { packs: got.packs, left: got.left, tare_g: box };
          }
        } else if (!known && g > 0 && before != null) {
          const gone = P.tenths(before) - P.tenths(g);
          if (gone > 0) { took = gone / 10; result.textContent = `You took ${P.qty(took)}.`; } else result.textContent = 'The box is not lighter than before. Take some, then weigh it again.';
        }
        if (missing) { took = null; result.textContent = `${result.textContent} The app does not know what food this is, so it cannot be logged.`.trim(); }
        if (!known && before == null) actions = [firstBtn];
        else actions = [give ? giveBtn : logBtn];
        if (!known) fix.append(btn('Weigh a full one instead', 'link-btn', () => { $('#pantry-w-full', mode).checked = true; draw(); }));
      } else {
        const got = g > 0 ? P.checkBox(it, g) : null;
        if (got && got.problem === 'box') result.textContent = 'The app does not know what the empty box weighs. Type it below, or weigh a full one once.';
        else if (got && got.over) { result.textContent = leftText(P.openBox(it, g), g, box); fix.append(details('Correct the details')); } else if (got && got.problem === 'amount') {
          const left = P.openBox(it, g);
          result.textContent = `The app has no amount to compare with. ${P.qty(left.left)} left now.`;
          change = { packs: left.packs, left: left.left, tare_g: box };
          actions = [saveBtn('Save this amount', 'primary')];
        } else if (got) {
          change = { packs: got.packs, left: got.found, tare_g: box };
          if (got.same) { result.textContent = `It matches. Expected ${P.qty(got.expected)}, found ${P.qty(got.found)}.`; actions = [saveBtn('Done', 'primary')]; } else if (got.diff > 0) {
            result.textContent = `Expected ${P.qty(got.expected)}, found ${P.qty(got.found)}. ${P.qty(got.diff)} is not recorded.`;
            took = got.diff;
            if (item.food_id == null) { took = null; fix.append(h('span', { class: 'hint' }, 'To log it, pick its food first. '), details('Pick its food')); }
            if (took != null) logBtn.textContent = 'I ate it';
            actions = [leaveBtn, saveBtn('Someone else did, or I don\'t know', 'secondary'), took != null ? logBtn : null];
          } else {
            result.textContent = `Expected ${P.qty(got.expected)}, found ${P.qty(got.found)}. That is ${P.qty(-got.diff)} more than the app has.`;
            actions = [leaveBtn, saveBtn('Correct it', 'primary')];
          }
        }
      }
      if (m === 'took') logBtn.textContent = 'Log it';
      eatenField.hidden = took == null || m !== 'took';
      eaten.value = took == null ? '' : String(took);
      meals.hidden = took == null || !!give;
      logBtn.disabled = took == null; giveBtn.disabled = took == null; firstBtn.disabled = !(g > 0);
      foot.replaceChildren(...[btn(st.fromPage ? 'Cancel' : 'Back', 'secondary', done), ...actions].filter(Boolean));
      if (actions.includes(leaveBtn)) foot.firstChild.remove(); // "Leave it" is the way out
    }
    const saveBtn = (text, cls) => btn(text, cls, () => keep(false), { id: 'pantry-w-save', disabled: !change });
    const logBtn = btn('Log it', 'primary', () => keep(true), { id: 'pantry-w-log' });
    const leaveBtn = btn('Leave it', 'secondary', done);
    const firstBtn = btn('Now I take some', 'primary', () => { before = numOrNull(gross); gross.value = ''; draw(); weighNow(); }, { id: 'pantry-w-before' });
    const giveBtn = btn('Use this amount', 'primary', () => { const n = numOrNull(eaten); if (!(n > 0)) { eaten.focus(); return; } dlg.close(); give(n, item); }, { id: 'pantry-w-give' });
    gross.addEventListener('input', () => { scale.stop(); draw(); });
    for (const input of [packG, tareG]) input.addEventListener('input', draw);

    async function keep(log) {
      const grams = log ? numOrNull(eaten) : null;
      if (log && !(grams > 0)) { error.textContent = 'Type how many grams you took.'; error.hidden = false; eaten.focus(); return; }
      const buttons = $$('button', foot);
      for (const b of buttons) b.disabled = true;
      let at = 'The pantry could not be saved. ';
      try {
        if (change) {
          const { left, ...fields } = change;
          // What is logged comes out of the stock with the entry, so changing or deleting the entry later puts the stock right.
          const open = left == null ? {} : { open_g: left + (grams || 0) > 0 ? Math.round((left + (grams || 0)) * 10) / 10 : null };
          await request('PUT', `/api/pantry/${item.id}`, { ...pick(item), ...fields, ...open, weighed: true });
        }
        if (log) {
          at = 'This could not be logged, so nothing was recorded. ';
          const meal = $('input[name="pantry-w-meal"]:checked', meals).value;
          const entry = await KH.api.addEntry({ date: util.todayStr(), meal, food_id: item.food_id, grams, status: 'eaten' });
          if (KH.state) {
            KH.state.dayLoadedFor = null; KH.state.trends = null; KH.state.summary = null;
            if (KH.state.view === 'today' && KH.views.today) KH.views.today.loadDay();
          }
          let note = '';
          try { await takeFor(entry, { food_id: item.food_id, grams, item_id: item.id }); } catch (e) { note = ' The pantry could not be updated: check the amount later.'; }
          toast(`Logged ${P.qty(grams)} of ${item.food_name || item.name} for ${KH.rules.MEAL_LABEL[meal].toLowerCase()}, today.${note}`, 'ok');
        } else toast(`Saved ${item.name}.`, 'ok');
        if (turn === st.turn) done();
      } catch (err) {
        if (turn !== st.turn) { if (!(err && err.handled)) toastError(err); return; }
        for (const b of buttons) b.disabled = false;
        error.textContent = `${at}${(err && (err.detail || err.message)) || ''}`;
        error.hidden = false;
      }
    }
    body.append(mode, hint, scale.el, field('pantry-w-gross', 'The whole box, in grams', gross), packField, tareField, result, fix, eatenField, meals, error);
    draw();
    const weighNow = () => scale.read((g) => { if (turn !== st.turn) return; gross.value = String(Math.round(g * 10) / 10); draw(); }, 'Put the whole box on the scale, food and all.');
    weighNow();
  }
  // Takes what was eaten out of the pantry, tied to its log entry.
  const takeFor = (entry, line, home) => request('POST', '/api/pantry/use', { items: [line], ...(home != null ? { home_id: home } : {}), ...(entry && entry.client_id ? { entry: entry.client_id } : {}) });

  // ---------------------------------------------------------------- 3. set up from a photo (local AI only)
  async function photoOffered() {
    if (!KH.ai || !KH.ai.uploadPhoto) return false;
    try { const s2 = await KH.ai.status(); return !!(s2 && s2.features && s2.features.pantry_photo); } catch (e) { return false; }
  }

  // Add many (owner, 2026-12-20 and 2026-12-21): lay the shopping on the table, then scan the barcodes and take photos of what has
  // none, one after another. In the iPhone app Apple's camera stays open for all of it (KH.scan.scanMany): each code is counted as
  // it is read and Take photo keeps the camera open. In a browser, the Scan sheet opens again after each code until you close it,
  // and each photo is taken with the browser's camera. Codes are looked up at once; photos are read one at a time by the AI on your
  // own network, so a small one copes. Then one list of everything, to tick, put in the fridge, cupboard or freezer in groups, and
  // add in one go or one by one.
  const bulk = { photos: [], codes: [], place: 'cupboard' };
  function dropBulk() { for (const ph of bulk.photos) URL.revokeObjectURL(ph.url); bulk.photos = []; bulk.codes = []; }
  dlg.addEventListener('close', dropBulk);

  // A code read in a batch: counted again when the same product is scanned twice (two packs), looked up once.
  function addCode(code, format) {
    const same = bulk.codes.find((c) => c.code.replace(/^0+/, '') === code.replace(/^0+/, ''));
    if (same) { same.count += 1; return null; }
    const row = { code, format, count: 1, state: 'looking', food: null, pack: null };
    bulk.codes.push(row);
    return row;
  }
  async function lookUpCode(row) {
    try {
      const res = await barcodeLookup(row.code, row.format);
      row.food = res && res.food ? res.food : null;
      row.warning = (res && res.warning) || null;
      row.pack = packFrom(res && res.pack);
      row.state = row.food ? 'found' : 'unknown';
    } catch (e) { row.state = 'unknown'; }
  }

  function showPhoto() {
    const turn = ++st.turn;
    scaleStop();
    // What is in the pantry now, so a thing you have already gets its packs added to the right number (Add never loads the list).
    request('GET', '/api/pantry').then((r) => { KH.pics.loaded(r); if (turn === st.turn) st.items = (r.items || []).filter((x) => st.home == null || x.home_id === st.home); }).catch(() => {});
    const { body, foot } = fillSheet('Add many', 'Scan the barcodes and take photos of the rest. You check everything before it is added.');
    const camera = h('input', { id: 'pantry-photo-file', class: 'sr-only', type: 'file', accept: 'image/*', capture: 'environment' });
    const saved = h('input', { id: 'pantry-photo-saved', class: 'sr-only', type: 'file', accept: 'image/*', multiple: true });
    const list = h('ul', { class: 'pantry-bulk', id: 'pantry-bulk', role: 'list' });
    const codeList = h('ul', { class: 'pantry-bulk pantry-bulk-codes', id: 'pantry-bulk-codes', role: 'list' });
    const status = h('p', { class: 'muted', role: 'status', 'aria-live': 'polite' });
    const error = h('p', { class: 'form-error', role: 'alert', hidden: true });
    const photoPart = h('div', { class: 'pantry-bulk-photos', hidden: true });
    let photos = false; // the server's own AI reads pantry photos (features.pantry_photo)
    let retake = null; // the photo a Retake replaces
    const addBlob = (blob) => {
      const ph = { file: blob, url: URL.createObjectURL(blob), jpeg: null, state: 'waiting', answer: null, error: '' };
      if (retake) { const i = bulk.photos.indexOf(retake); URL.revokeObjectURL(retake.url); bulk.photos.splice(i < 0 ? bulk.photos.length : i, i < 0 ? 0 : 1, ph); retake = null; }
      else bulk.photos.push(ph);
    };
    const addFiles = (files) => { for (const f of Array.from(files || [])) addBlob(f); draw(); };
    camera.addEventListener('change', () => { addFiles(camera.files); camera.value = ''; });
    saved.addEventListener('change', () => { addFiles(saved.files); saved.value = ''; });
    const codesIn = async (codes) => {
      const fresh = codes.map(({ code, format }) => addCode(code, format)).filter(Boolean);
      draw();
      for (const row of fresh) { await lookUpCode(row); if (turn === st.turn) draw(); }
    };

    // The camera: Apple's, open for codes and photos together, in the iPhone app; else the Scan sheet again and again.
    let native = false;
    const scanBtn = btn('Scan barcodes', 'primary', async () => {
      error.hidden = true;
      if (native) {
        let got;
        try { got = await KH.scan.scanMany(); } catch (e) { error.textContent = e.message; error.hidden = false; return; }
        if (!got || turn !== st.turn) return;
        for (const blob of got.photos) addBlob(blob);
        draw();
        await codesIn(got.codes);
        return;
      }
      const again = () => KH.scan.open({ trigger: scanBtn,
        onPick: ({ code, food, pack = null, added = false, warning = null }) => {
          if (code) {
            const row = addCode(code, 'unknown');
            if (row) { row.food = food || null; row.pack = pack; row.warning = warning; row.state = food ? 'found' : 'unknown'; }
          }
          status.textContent = `${bulk.codes.reduce((t, c) => t + c.count, 0)} scanned. Scan the next one, or close the scanner when you are done.`;
          draw();
          // The scanner opens again for the next code, once it has finished closing (a new food added from its pack closed it earlier).
          if (added) setTimeout(again, 0); else $('#sheet-scan').addEventListener('close', () => setTimeout(again, 0), { once: true });
        },
        onClose: () => { status.textContent = ''; draw(); },
      });
      again();
    }, { id: 'pantry-scan-many' });
    const STATE_TEXT = { waiting: 'Not read yet', reading: 'Reading…', failed: 'Could not be read' };
    function draw() {
      clear(list);
      clear(codeList);
      for (const c of bulk.codes) {
        const what = c.state === 'looking' ? 'Looking it up…' : c.food ? c.food.name : 'Not found: you can name it after';
        codeList.append(h('li', { class: `pantry-bulk-row is-${c.state}` },
          h('span', { class: 'pantry-bulk-text' }, h('b', {}, c.count > 1 ? `${what} ×${c.count}` : what), h('span', { class: 'hint' }, `${c.pack ? `${P.qty(c.pack.pack_g, c.pack.unit)} · ` : ''}Barcode ${c.code}`),
            c.warning ? h('span', { class: 'hint source-warning' }, c.warning) : null),
          h('span', { class: 'pantry-bulk-tools' }, btn('Remove', 'link-btn', () => { bulk.codes.splice(bulk.codes.indexOf(c), 1); draw(); }))));
      }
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
      const waiting = photos ? bulk.photos.filter((ph) => ph.state === 'waiting' || ph.state === 'failed').length : 0;
      const found = foundItems().length;
      readBtn.hidden = !waiting;
      readBtn.textContent = waiting === 1 ? 'Read the photo' : `Read ${waiting} photos`;
      reviewBtn.hidden = !found || reading;
      reviewBtn.textContent = found === 1 ? 'Check 1 thing' : `Check ${found} things`;
      if (bulk.photos.length && !photos) { error.textContent = 'Photos need the AI on your own network, and it is not on for you. Scan the barcodes instead.'; error.hidden = false; }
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
    photoPart.append(h('div', { class: 'pantry-bulk-add' }, camera, takeBtn, saved, pickBtn),
      h('p', { class: 'hint' }, 'Photos go only to the AI on your own network, never to a cloud AI. They are not kept. Medicines are left out.'));
    body.append(h('div', { class: 'pantry-bulk-add' }, canScan() ? scanBtn : ''), photoPart, codeList, list, status, error);
    foot.append(btn('Back', 'secondary', showList), readBtn, reviewBtn);
    draw();
    const nativeAsked = canScan() && KH.scan.nativeScanAvailable ? KH.scan.nativeScanAvailable() : Promise.resolve(false);
    Promise.all([photoOffered(), nativeAsked]).then(([yes, nat]) => {
      if (turn !== st.turn) return;
      photos = yes;
      native = nat;
      // In the iPhone app the one camera takes the photos too; the browser's camera is only for photos.
      scanBtn.textContent = native ? (photos ? 'Scan and take photos' : 'Scan barcodes') : 'Scan barcodes';
      photoPart.hidden = !photos;
      takeBtn.hidden = native;
      draw();
      // The camera first (owner, 2026-12-20): straight to it when nothing is here yet.
      if (!bulk.photos.length && !bulk.codes.length) {
        if (canScan() && (native || !photos)) scanBtn.click();
        else if (photos) camera.click();
      }
    });
  }

  // Everything found in this batch: the scanned products (sure: the barcode says what it is) and what the photos show.
  function foundItems() {
    const items = [];
    for (const c of bulk.codes) {
      if (c.state === 'looking') continue;
      items.push({ name: c.food ? c.food.name : '', food_id: c.food ? c.food.id : null, barcode: c.code, count: c.count,
        confidence: c.food ? 'high' : null, candidates: c.food ? [c.food] : [], ticked: true, pack: c.pack, warning: c.warning || null, from: 'code' });
    }
    for (const ph of bulk.photos) for (const it of (ph.answer && ph.answer.items) || []) {
      const found = { ...it, pack: packFrom(it.pack), photo: ph.url, from: 'photo' };
      // The same product scanned and in a photo is one thing (owner, 2026-12-22: it was added twice).
      const scanned = items.find((x) => x.from === 'code' && x.food_id != null && x.food_id === foodOf(found));
      if (scanned) { scanned.photo = scanned.photo || found.photo; scanned.pack = scanned.pack || found.pack; } else items.push(found);
    }
    return items;
  }
  function showFoundMany() {
    showFound({ items: foundItems(), notice: 'Check what to add, say where it goes, and add it.' }, bulk.place);
  }

  // The food a found thing is: a scanned product's, or the AI's best match when it was sure or fairly sure (owner, 2026-12-21:
  // no linking by hand).
  const foodOf = (it) => it.food_id || ((it.confidence === 'high' || it.confidence === 'medium') && it.candidates && it.candidates[0] ? it.candidates[0].id : null);

  // The item already in the pantry that a found thing is: the same barcode, or for a photo the same food when that is one product
  // (it has a barcode) or has the same name.
  const inPantry = (it) => st.items.find((x) => sameCode(x.barcode, it.barcode)
    || (!it.barcode && foodOf(it) != null && x.food_id === foodOf(it) && (x.barcode || x.name.toLowerCase() === String(it.name).toLowerCase()))) || null;

  function showFound(answer, place) {
    ++st.turn;
    const { body, foot } = fillSheet('What you scanned', answer.notice || 'Check each one before you add it.');
    const items = ((answer && answer.items) || []).map((it) => ({ ...it, place: it.place || place }));
    if (!items.length) {
      body.append(h('p', { class: 'empty-state' }, answer.message || 'Nothing was found.'));
      foot.append(btn('Back', 'secondary', showList), btn('Try again', 'primary', showPhoto));
      return;
    }
    // The food it will be linked to, in one line, with its numbers on a tap.
    const foodFull = (it) => (it.candidates || []).find((f) => f && f.nutrients && f.id === foodOf(it)) || null;
    const SURE = { high: 'Sure', medium: 'Fairly sure', low: 'Not sure' };
    const tags = [];
    const boxes = items.map((it, i) => {
      const box = h('input', { type: 'checkbox', id: `pantry-found-${i}`, checked: !!it.ticked });
      const bits = [];
      if (it.count) bits.push(it.count === 1 ? '1 seen' : `${it.count} seen`);
      if (it.opened) bits.push('one open');
      if (inPantry(it)) bits.push('in your pantry already, so the packs are added to it');
      if (it.pack) bits.push(`${P.qty(it.pack.pack_g, it.pack.unit)} each`);
      if (it.barcode && it.from === 'code') bits.push(`barcode ${it.barcode}`);
      const close = it.from === 'photo' ? (it.candidates || []).slice(0, 3).map((f) => f.name).filter(Boolean) : [];
      if (close.length) bits.push(`close matches: ${close.join(', ')}`);
      const sure = it.confidence && SURE[it.confidence];
      const tag = h('span', { class: 'pantry-place-tag' }, PLACE_LABEL[it.place]);
      tags.push(tag);
      const name = it.name || 'Not found: name it when you check it';
      return [box, h('label', { class: `check pantry-found-row sure-${it.confidence || 'none'}`, for: box.id }, box,
        it.photo ? h('img', { class: 'pantry-found-img', src: it.photo, alt: '' }) : null,
        h('span', { class: 'check-text' }, name, sure ? h('span', { class: 'pantry-sure' }, sure) : null, tag,
          bits.length ? h('span', { class: 'hint' }, bits.join(' · ')) : null,
          it.warning ? h('span', { class: 'hint source-warning' }, it.warning) : null)), foodFull(it)];
    });
    const chosen = () => items.filter((_, i) => boxes[i][0].checked);
    // Put the ticked ones in one place at once (owner, 2026-12-21: "group select some for the fridge and other for the cupboard").
    const moveRow = h('div', { class: 'pantry-move', id: 'pantry-move', role: 'group', 'aria-label': 'Put the checked ones in' },
      h('span', { class: 'pantry-move-label' }, 'Put the checked ones in:'),
      P.PLACES.map((p) => btn(PLACE_LABEL[p], 'secondary', () => {
        let n = 0;
        items.forEach((it, i) => { if (boxes[i][0].checked) { it.place = p; tags[i].textContent = PLACE_LABEL[p]; n += 1; } });
        toast(n ? `${n} in the ${PLACE_LABEL[p].toLowerCase()}.` : 'Check at least one.', n ? 'ok' : 'info');
      }, { id: `pantry-move-${p}` })));
    const all = btn(items.every((it) => it.ticked) ? 'Uncheck all' : 'Check all', 'link-btn', () => {
      const on = boxes.some(([b]) => !b.checked);
      for (const [b] of boxes) b.checked = on;
      all.textContent = on ? 'Uncheck all' : 'Check all';
    });
    body.append(h('p', { class: 'hint' }, 'Select some, then tap Fridge, Cupboard or Freezer to put them there. Add them now, or look at each one first.'),
      moveRow, h('p', {}, all), h('div', { class: 'pantry-found' }, boxes.map(([, label, food]) => h('div', {}, label, food ? KH.foodFacts.line(food) : null))));
    const draftOf = (it) => ({
      item: { name: it.name, place: it.place, barcode: it.barcode || null, food_id: foodOf(it),
        food_name: it.food_id ? it.name : (foodOf(it) && it.candidates[0] ? it.candidates[0].name : null),
        packs: Math.max(0, Math.min(999, Math.round(Number(it.count) || 0) - (it.opened ? 1 : 0))), ...(it.pack || {}) },
      candidates: it.candidates || [], opened: !!it.opened,
    });
    const go = btn('Check each one', 'secondary', () => {
      const picked = chosen();
      if (!picked.length) { toast('Check at least one.', 'info'); return; }
      st.walk = { at: -1, added: 0, from: 'scan', items: picked.map(draftOf) };
      dropBulk(); // the photos and codes are done with
      nextInWalk();
    });
    // Add them all at once: each one's name, its food, where it goes and how many. A product already in the pantry gets the packs
    // added to it. Anything with no name yet is left for "Check each one".
    const addNow = btn('Add now', 'primary', async (e) => {
      const picked = chosen();
      const named = picked.filter((it) => it.name);
      if (!picked.length) { toast('Check at least one.', 'info'); return; }
      if (!named.length) { toast('Name these first: tap Check each one.', 'info'); return; }
      e.currentTarget.disabled = true;
      let added = 0;
      const failed = [];
      for (const it of named) {
        const d = draftOf(it).item;
        const same = inPantry({ ...it, ...d });
        try {
          if (same) {
            await request('PUT', `/api/pantry/${same.id}`, { ...pick(same), packs: Math.min(999, (same.packs || 0) + Math.max(1, d.packs)),
              ...(same.pack_g == null && d.pack_g && (same.open_g == null || same.unit === d.unit) ? { pack_g: d.pack_g, unit: d.unit } : {}) });
          } else {
            const payload = { name: d.name, food_id: d.food_id, place: d.place, unit: d.unit || 'g', packs: Math.max(1, d.packs), pack_g: d.pack_g || null, open_g: null,
              tare_g: null, best_before: null, barcode: d.barcode };
            if (st.home != null) payload.home_id = st.home;
            await request('POST', '/api/pantry', payload);
          }
          added += 1;
        } catch (err) { failed.push(it.name); }
      }
      const left = picked.length - named.length;
      toast([added ? `Added ${added}.` : '', failed.length ? `Not added: ${failed.join(', ')}.` : '', left ? `${left} still to name.` : ''].filter(Boolean).join(' '), failed.length ? 'info' : 'ok');
      const unnamed = picked.filter((it) => !it.name);
      if (unnamed.length) { st.walk = { at: -1, added, from: 'scan', items: unnamed.map(draftOf) }; dropBulk(); nextInWalk(); return; }
      dropBulk();
      done();
    }, { id: 'pantry-add-now' });
    foot.append(btn('Back', 'secondary', showPhoto), go, addNow);
  }
  // The fields PUT /api/pantry/{id} takes, from an item as GET /api/pantry lists it.
  const pick = (it) => ({ name: it.name, food_id: it.food_id, place: it.place, unit: it.unit || 'g', packs: it.packs, pack_g: it.pack_g,
    open_g: it.open_g, tare_g: it.tare_g, best_before: it.best_before, barcode: it.barcode, ...(it.home_id != null ? { home_id: it.home_id } : {}) });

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
  // A list to pick a location from, such as the one whose pantry food comes out of.
  const locationSelect = (id, homes, value, label = 'Location') => h('select', { id, class: 'location-pick', 'aria-label': label },
    homes.map((x) => h('option', { value: String(x.id), selected: x.id === value }, x.name)));
  /** The locations whose pantry holds one of these foods, and the one to start at: where the person is, when it is there. When only
      another one has it, that one is offered with no tick, unless the phone knows the person is not there. Null: nothing to say. */
  async function holding(items, foodIds) {
    const places = items.some((it) => it.home_id != null) ? await KH.homePlace.mine() : null; // only a household has locations
    if (!places) return null;
    const homes = places.homes.filter((x) => items.some((it) => it.home_id === x.id && foodIds.includes(it.food_id)));
    const at = homes.some((x) => x.id === places.home);
    return { homes: at || places.here == null ? homes : [], home: at ? places.home : (homes[0] || {}).id, tick: at };
  }
  /** A picker for the screens that ask every time, put in `host` once it is known that there are several locations. Answers a function
      that gives the one picked, or null. The iPhone app keeps its recipes and lists itself, and has no use for it. */
  function askWhere(host, id, label) {
    let pick = null;
    if (!(KH.flags && KH.flags.DEVICE)) {
      request('GET', '/api/pantry', undefined, { noQueue: true }).then((r) => (r.household ? KH.homePlace.mine() : null)).then((places) => {
        if (!places) return;
        pick = locationSelect(id, places.homes, places.home, 'Which location\'s pantry');
        host.append(...(label ? [h('label', { for: id }, label)] : []), pick);
      }).catch(() => {});
    }
    return () => (pick ? Number(pick.value) : null);
  }
  /** "Take it out of the pantry", for the screens that use food up. It shows when a pantry holds one of these foods, and says which
      location's when there are several. live(): the screen that asked is still open. */
  function takeBox(id, foodIds, live) {
    const box = h('input', { type: 'checkbox', id, checked: true });
    const label = h('label', { for: id }, 'Take it out of the pantry');
    const row = h('p', { class: 'make-take', hidden: true }, box, label);
    let pick = null;
    (async () => {
      const items = foodIds.length ? await matching(foodIds) : null;
      const from = items && await holding(items, foodIds);
      if (!items || (from && !from.homes.length) || !live()) return;
      if (from) {
        label.textContent = 'Take it out of the pantry at';
        box.checked = from.tick;
        pick = locationSelect(`${id}-at`, from.homes, from.home, 'Which location\'s pantry');
        pick.addEventListener('change', () => { box.checked = true; });
        row.append(pick);
      }
      row.hidden = false;
    })();
    return { row, on: () => !row.hidden && box.checked, home: () => (pick ? Number(pick.value) : null) };
  }
  async function use(lines, home) {
    const res = await request('POST', '/api/pantry/use', { items: lines, ...(home != null ? { home_id: home } : {}) });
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
    weigh: (item, trigger, home, items) => fromPage(trigger, home, items, () => showWeigh(item)),
    // An item with no photo opens the camera in the same tap.
    photo: (item, trigger, home, items) => {
      let photo;
      fromPage(trigger, home, items, () => { photo = showItemPhoto(item); });
      if (!item.photo) photo.camera();
    },
    // From the entry sheet: the grams that went from this box, and nothing saved here. give(grams, item).
    weighFor: (item, trigger, give) => fromPage(trigger, undefined, undefined, () => showWeigh(item, { mode: 'took', give })),
    takeFor, takeBox, holding, locationSelect, askWhere,
    // The one scanner (owner, 2026-12-22): Add many, the same from Add and from the Kitchen.
    scan: (trigger, home, items) => fromPage(trigger, home, items, () => showPhoto()),
    // From a receipt (js/views/receipt.js): each ticked line opens in turn as a new item, as after a photo.
    receipt: (trigger, home, items, drafts) => fromPage(trigger, home, items, () => {
      st.walk = { at: -1, added: 0, from: 'receipt', items: drafts.map((d) => ({ item: d.item, candidates: d.candidates || [], opened: false })) };
      nextInWalk();
    }),
  };
})();
