/* Kidney Diet Log — the pantry as a full page in the Kitchen (#kitchen/pantry, design note 55 step 4).

   The pantry sheet (js/views/pantry.js) stays the quick view in Add. This page is the whole pantry at a glance:
   * a search box, a sort, and chips: where it is kept, Use soon (best before within USE_SOON_DAYS days, or past it),
     Running low and Not linked to a food;
   * a "Use soon" strip at the top, so food is eaten before it goes off;
   * Ready to eat: the batches and meal prep that are left (js/views/preps.js). They are not pantry items; a tap opens Kitchen → Prep;
   * a card for each item with its photo (a tap changes it; an item with none has a camera button there, design note 63), its amount, what the empty box weighs, best-before date, the food it is linked to, and buttons: one
     pack fewer or more, Weigh (the box on the scale says what is left), Put it on a shopping list, and Edit (the pantry sheet opens
     at the item; Remove there asks first);
   * Scan to add (the same scanner as in Add, for barcodes and photos) and Add by hand, which open the pantry sheet at that step and
     close it when done;
   * Add a receipt (js/views/receipt.js), when the server's own AI can read one, and the last price paid on each linked item's card
     (GET /api/prices/latest, design note 53 steps 3 and 4);
   * in a household, a button to invite someone, or to start one;
   * in a household with several locations, buttons to look into each one's pantry. It opens on the one the phone is at, else the main
     one (KH.homePlace, design note 68). Looking into another one changes only what is shown, and a line says so.
   Built with h(). Nothing is stored here. */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, h, clear, request, toast, toastError, util } = KH;
  const page = $('#kx-pantry');
  if (!page || !KH.pantry) return;

  const P = KH.pantry;
  const USE_SOON_DAYS = 3;
  const LOW_SHARE = 0.25; // an open pack with a quarter or less left, and no unopened packs, is running low
  const PLACE_LABEL = { cupboard: 'Cupboard', fridge: 'Fridge', freezer: 'Freezer' };
  const els = { sub: $('#kitchen-pantry-sub'), actions: $('#kp-actions'), homes: $('#kp-homes'), q: $('#kp-q'), sort: $('#kp-sort'),
    chips: $('#kp-chips'), body: $('#kp-body') };
  const my = { turn: 0, items: [], house: null, homes: [], home: null, base: null, here: null, chip: '', q: '', lists: [], prices: {}, ready: [], canShare: false };
  const sheet = () => (KH.views && KH.views.pantry) || null;

  // ---- rules for this page ----------------------------------------------------------------------------------------------
  const soonLimit = () => util.addDays(util.todayStr(), USE_SOON_DAYS);
  const isPast = (it) => !!it.best_before && it.best_before < util.todayStr();
  const isSoon = (it) => !!it.best_before && it.best_before <= soonLimit();
  function isLow(it) {
    if ((it.packs || 0) > 0) return false;
    if (it.open_g == null || Number(it.open_g) <= 0) return true;
    return it.pack_g != null && Number(it.open_g) <= Number(it.pack_g) * LOW_SHARE;
  }
  const CHIPS = [
    ['', 'All', () => true],
    ['cupboard', 'Cupboard', (it) => it.place === 'cupboard'],
    ['fridge', 'Fridge', (it) => it.place === 'fridge'],
    ['freezer', 'Freezer', (it) => it.place === 'freezer'],
    ['soon', 'Use soon', isSoon],
    ['low', 'Running low', isLow],
    ['unlinked', 'Not linked', (it) => !it.food_id],
  ];
  const SORTS = {
    place: (a, b) => P.PLACES.indexOf(a.place) - P.PLACES.indexOf(b.place) || a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }),
    soon: (a, b) => String(a.best_before || '9999').localeCompare(String(b.best_before || '9999')) || a.name.localeCompare(b.name),
    name: (a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }),
    new: (a, b) => String(b.created_at).localeCompare(String(a.created_at)) || b.id - a.id,
  };
  const dateText = (iso) => util.fmtDateShort(iso);

  // ---- loading ----------------------------------------------------------------------------------------------------------
  async function load() {
    const turn = ++my.turn;
    drawActions();
    let out;
    try { out = await request('GET', '/api/pantry', undefined, { noQueue: true }); } catch (e) {
      if (turn !== my.turn) return;
      els.sub.textContent = '';
      clear(els.homes); clear(els.chips); // what was there is not shown as if it were now
      clear(els.body).append(h('p', { class: 'form-error', role: 'alert' }, e && e.status === 503 && e.detail ? `Your pantry is on your server. ${e.detail}` : 'Your pantry could not be loaded. Try again.'),
        h('button', { class: 'btn secondary', type: 'button', onclick: load }, 'Try again'));
      return;
    }
    if (turn !== my.turn) return;
    my.house = out.household || null;
    my.items = Array.isArray(out.items) ? out.items : [];
    KH.pics.loaded(out);
    if (my.house) {
      try {
        const res = await request('GET', '/api/household/homes', undefined, { noQueue: true });
        my.homes = res.homes || [];
        const found = await KH.homePlace.pick(my.homes, () => { if (!page.hidden && turn === my.turn) load(); });
        my.home = found.home; my.base = found.base; my.here = found.here;
      } catch (e) { my.homes = []; my.home = null; my.here = null; }
    } else { my.homes = []; my.home = null; my.here = null; }
    if (turn !== my.turn) return;
    request('GET', '/api/shopping-lists', undefined, { noQueue: true }).then((l) => { my.lists = l.lists || []; }).catch(() => { my.lists = []; });
    try { my.prices = (await request('GET', '/api/prices/latest', undefined, { noQueue: true })).foods || {}; } catch (e) { my.prices = {}; }
    const ask = (path, key) => request('GET', path, undefined, { noQueue: true }).then((r) => r[key] || []).catch(() => []);
    const [batches, preps] = await Promise.all([ask('/api/batches', 'batches'), ask('/api/preps', 'preps')]);
    if (turn !== my.turn) return;
    my.ready = [...preps.filter((p) => p.made_at != null && p.left > 0).map((p) => ({ name: p.name, best_before: p.best_before,
      sub: [`${p.left} of ${p.containers} left`, PLACE_LABEL[p.place], p.best_before ? `best before ${dateText(p.best_before)}` : ''].filter(Boolean).join(' · ') })),
    ...batches.filter((b) => b.left_g > 0).map((b) => ({ name: b.name, sub: `Batch · ${P.qty(b.left_g)} left` }))];
    draw();
    if (!my.house) KH.household.available().then((yes) => { if (yes !== my.canShare) { my.canShare = yes; draw(); } });
    if (out.photos_wanted) KH.pics.find(() => { if (!page.hidden) load(); });
  }
  const many = () => my.homes.length > 1;
  const here = () => (many() ? my.items.filter((it) => it.home_id === my.home) : my.items);

  // ---- drawing ----------------------------------------------------------------------------------------------------------
  function drawActions() {
    const S = sheet();
    const box = clear(els.actions);
    if (!S) return;
    box.append(h('button', { class: 'btn secondary', type: 'button', id: 'kp-add', onclick: (e) => S.add(e.currentTarget, homeArg(), here()) }, 'Add by hand'));
    const scan = h('button', { class: 'btn primary', type: 'button', id: 'kp-scan', hidden: !S.canScan(), onclick: (e) => S.scan(e.currentTarget, homeArg(), here()) }, 'Scan to add');
    box.append(scan);
    if (!S.canScan()) S.photoOffered().then((yes) => { if (yes) { scan.textContent = 'Add from photos'; scan.hidden = false; } }).catch(() => {});
    const RC = KH.views && KH.views.receipt;
    if (RC) {
      const receipt = h('button', { class: 'btn secondary', type: 'button', id: 'kp-receipt', hidden: true, onclick: (e) => RC.open(e.currentTarget, homeArg(), here()) }, 'Add a receipt');
      box.prepend(receipt);
      RC.offered().then((w) => { receipt.hidden = !(w.photo || w.text); }).catch(() => {});
    }
  }
  const homeArg = () => (many() ? my.home : undefined);
  const homeName = (id) => (my.homes.find((x) => x.id === id) || {}).name || 'Home';

  // Under the locations' buttons: that this is another location's pantry, with the way back; which location the phone is at, when nobody
  // has told the app yet; or the offer to open at the one the person is at.
  function placeNote() {
    const PL = KH.homePlace;
    const line = (words, ...buttons) => h('div', { class: 'kp-here', role: 'status' }, h('p', { class: 'hint' }, words), ...buttons);
    if (my.home !== my.base) {
      return line(`You are looking into the pantry at ${homeName(my.home)}.`, h('button', { class: 'btn secondary', type: 'button', id: 'kp-back',
        onclick: () => { my.home = my.base; PL.choose(my.base); draw(); } }, `Back to ${homeName(my.base)}`));
    }
    const ask = my.here == null ? PL.unknown(my.homes) : [];
    if (ask.length) {
      return line('Are you at one of these now? Tap it once, and the app knows the place from then on.', ...ask.map((x) => h('button', { class: 'btn secondary', type: 'button',
        onclick: async (e) => {
          const button = e.currentTarget;
          button.disabled = true;
          try { if (await KH.household.savePlace(x)) await load(); } catch (err) { if (!err.handled) toastError(err); } finally { button.disabled = false; }
        } }, `I am at ${x.name}`)));
    }
    if (!PL.offered() || PL.on()) return null;
    return line('The app can open the pantry where you are.', h('button', { class: 'btn secondary', type: 'button', id: 'kp-by-place',
      onclick: () => KH.household.byPlace(true).then((ok) => { if (ok) load(); }) }, 'Use my location'));
  }

  function draw() {
    const items = here();
    const counts = { all: items.length, past: items.filter(isPast).length, soon: items.filter(isSoon).length, low: items.filter(isLow).length };
    els.sub.textContent = [items.length ? `${items.length} ${items.length === 1 ? 'item' : 'items'}` : '',
      my.house ? `shared with everyone in ${my.house}` : ''].filter(Boolean).join(' · ');

    clear(els.homes);
    if (many()) {
      els.homes.append(h('div', { class: 'segmented meal-seg kp-homes', role: 'group', 'aria-label': 'Which location\'s pantry' },
        ...my.homes.map((x) => h('button', { type: 'button', class: 'seg', 'aria-pressed': x.id === my.home ? 'true' : 'false',
          onclick: () => { my.home = x.id; KH.homePlace.choose(x.id); draw(); } }, x.id === my.here ? `${x.name} (you are here)` : x.name))));
      const note = placeNote();
      if (note) els.homes.append(note);
    }
    const settings = (label) => h('button', { class: 'link-btn', type: 'button', id: 'kp-household', onclick: () => KH.household.open(my.house ? '#set-house-invite-h' : '#set-household-h') }, label);
    if (my.house) els.homes.append(settings('Invite someone'));
    else if (my.canShare) els.homes.append(settings('Join or start a household'));

    clear(els.chips);
    for (const [key, label, fn] of CHIPS) {
      const n = key ? items.filter(fn).length : null;
      if (key && !n && my.chip !== key) continue; // only chips that would show something
      els.chips.append(h('button', { class: `chip${my.chip === key ? ' on' : ''}`, type: 'button', 'aria-pressed': my.chip === key ? 'true' : 'false',
        onclick: () => { my.chip = my.chip === key ? '' : key; draw(); } }, n != null ? `${label} (${n})` : label));
    }

    const words = my.q.toLowerCase().split(/\s+/).filter(Boolean);
    const has = (text) => words.every((w) => text.toLowerCase().includes(w));
    const body = clear(els.body);
    const ready = my.chip ? [] : my.ready.filter((r) => has(r.name));
    if (ready.length) {
      body.append(h('section', { class: 'card kp-soon kp-ready', 'aria-labelledby': 'kp-ready-h' }, h('h3', { class: 'recipe-h', id: 'kp-ready-h' }, 'Ready to eat'),
        h('ul', { class: 'kp-soon-list' }, ...ready.map((r) => h('li', {}, h('button', { class: `kp-soon-item${isPast(r) ? ' past' : ''}`, type: 'button', 'aria-label': `Open ${r.name} in Prep`,
          onclick: () => KH.views.kitchen.go('prep') }, h('b', {}, r.name), h('span', {}, r.sub)))))));
    }
    if (!items.length) {
      if (ready.length) return;
      body.append(h('div', { class: 'card empty-state kp-empty' },
        h('p', {}, 'Your pantry is empty.'),
        h('p', { class: 'muted' }, 'Add the things you use most, such as oats, milk or rice. Make it and Cooked it take what you use out of stock.')));
      return;
    }
    // Use soon: at the top on the main view, so food gets eaten before it goes off.
    if (!my.chip && !my.q && counts.soon) {
      const soon = items.filter(isSoon).sort(SORTS.soon);
      body.append(h('section', { class: 'card kp-soon', 'aria-labelledby': 'kp-soon-h' },
        h('h3', { class: 'recipe-h', id: 'kp-soon-h' }, 'Use soon', h('span', { class: 'recipe-h-sub' }, counts.past ? ` · ${counts.past} past ${counts.past === 1 ? 'its' : 'their'} date` : '')),
        h('ul', { class: 'kp-soon-list' }, ...soon.slice(0, 8).map((it) => h('li', {},
          h('button', { class: `kp-soon-item${isPast(it) ? ' past' : ''}`, type: 'button', onclick: (e) => edit(it, e.currentTarget) },
            h('b', {}, it.name), h('span', {}, isPast(it) ? `was best before ${dateText(it.best_before)}` : `best before ${dateText(it.best_before)}`)))))));
    }

    const chipFn = (CHIPS.find(([k]) => k === my.chip) || CHIPS[0])[2];
    const shown = items.filter(chipFn)
      .filter((it) => has(`${it.name} ${it.food_name || ''}`))
      .sort(SORTS[els.sort.value] || SORTS.place);
    if (!shown.length) { if (!ready.length) body.append(h('p', { class: 'empty-state' }, 'Nothing matches. Try All.')); return; }
    if ((els.sort.value || 'place') === 'place') {
      for (const place of P.PLACES) {
        const group = shown.filter((it) => it.place === place);
        if (!group.length) continue;
        body.append(h('h3', { class: 'kp-place-h' }, PLACE_LABEL[place],
          h('span', { class: 'recipe-h-sub' }, ` · ${group.length}`)), grid(group));
      }
    } else body.append(grid(shown));
  }

  function grid(list) {
    return h('ul', { class: 'kp-grid' }, ...list.map((it) => h('li', {}, card(it))));
  }

  // The last price paid for the item's food, with the store and the day: "$3.49 at Safeway, Dec 18".
  function priceText(it) {
    const row = it.food_id != null ? my.prices[String(it.food_id)] : null;
    if (!row || !KH.priceRules) return '';
    return `Last paid ${KH.priceRules.money(row.price_cents)}${row.store ? ` at ${row.store}` : ''}, ${dateText(row.bought_on)}`;
  }

  // The item's photo, or a camera button. A server from before photos says nothing about them (undefined): then there is neither.
  function picture(it) {
    if (it.photo === undefined || !sheet()) return null;
    const tile = h('button', { class: `kp-photo${it.photo ? '' : ' none'}`, type: 'button', 'aria-label': it.photo ? `Change the photo of ${it.name}` : `Take a photo of ${it.name}`,
      onclick: (e) => sheet().photo(it, e.currentTarget, homeArg(), here()) }, it.photo ? KH.pics.img(it.photo.id) : KH.pics.cameraIcon());
    return tile;
  }

  function card(it) {
    const past = isPast(it), soon = !past && isSoon(it), low = isLow(it);
    const badges = [];
    if (past) badges.push(h('span', { class: 'kp-badge over' }, 'Past best before'));
    else if (soon) badges.push(h('span', { class: 'kp-badge caution' }, `Use by ${dateText(it.best_before)}`));
    if (low) badges.push(h('span', { class: 'kp-badge low' }, 'Running low'));
    const fewer = h('button', { class: 'icon-btn kp-pack', type: 'button', 'aria-label': `One pack fewer of ${it.name}`, disabled: !(it.packs > 0) }, '−');
    const more = h('button', { class: 'icon-btn kp-pack', type: 'button', 'aria-label': `One more pack of ${it.name}`, disabled: it.packs >= 999 }, '+');
    fewer.addEventListener('click', () => packs(it, -1, fewer));
    more.addEventListener('click', () => packs(it, 1, more));
    const editBtn = h('button', { class: 'btn secondary', type: 'button', 'aria-label': `Edit ${it.name}` }, 'Edit');
    editBtn.addEventListener('click', (e) => edit(it, e.currentTarget));
    const foot = h('div', { class: 'kp-card-foot' },
      h('div', { class: 'kp-packs', role: 'group', 'aria-label': `Packs of ${it.name}` }, fewer, h('span', { class: 'kp-packs-n' }, `${it.packs || 0} ${it.packs === 1 ? 'pack' : 'packs'}`), more),
      my.lists.length ? h('button', { class: 'btn secondary', type: 'button', onclick: (e) => toList(it, e.currentTarget) }, 'To the list') : null,
      (it.unit || 'g') === 'g' ? h('button', { class: 'btn secondary', type: 'button', 'aria-label': `Weigh ${it.name}`,
        onclick: (e) => { const S = sheet(); if (S) S.weigh(it, e.currentTarget, homeArg(), here()); } }, 'Weigh') : null,
      editBtn);
    return h('article', { class: `card kp-card place-${it.place}${past ? ' past' : ''}` },
      h('div', { class: 'kp-card-main' }, picture(it), h('div', { class: 'kp-card-text' },
        h('div', { class: 'kp-card-top' }, h('h4', { class: 'kp-name' }, it.name), ...badges),
        h('p', { class: 'kp-amount' }, P.amountText(it)),
        priceText(it) ? h('p', { class: 'muted small kp-price' }, priceText(it)) : null,
        h('p', { class: 'muted small' }, [it.food_name ? `Food: ${it.food_name}` : 'Not linked to a food', it.best_before && !past && !soon ? `best before ${dateText(it.best_before)}` : '',
          it.tare_g != null ? `empty box ${P.qty(it.tare_g)}` : '']
          .filter(Boolean).join(' · '), KH.foodSource.byId(it.food_id)))),
      foot);
  }

  // ---- actions ----------------------------------------------------------------------------------------------------------
  function edit(it, trigger) { const S = sheet(); if (S) S.edit(it, trigger, homeArg(), here()); }

  // One pack fewer or more: the item is sent back whole (PUT), as the sheet does.
  async function packs(it, by, button) {
    const next = Math.max(0, Math.min(999, (it.packs || 0) + by));
    if (next === it.packs) return;
    button.disabled = true;
    const body = { name: it.name, food_id: it.food_id, place: it.place, unit: it.unit, packs: next, pack_g: it.pack_g, open_g: it.open_g,
      tare_g: it.tare_g, best_before: it.best_before, barcode: it.barcode };
    if (it.home_id != null) body.home_id = it.home_id;
    try {
      const saved = await request('PUT', `/api/pantry/${it.id}`, body, { noQueue: true });
      Object.assign(it, saved);
      draw();
    } catch (e) { toastError(e); button.disabled = false; }
  }

  // Put it on a shopping list: the last list used, or the first.
  async function toList(it, button) {
    const last = (() => { try { return localStorage.getItem('kh.shoppingList'); } catch (e) { return null; } })();
    const list = my.lists.find((l) => String(l.id) === last) || my.lists[0];
    if (!list) return;
    button.disabled = true;
    try {
      await request('POST', `/api/shopping-lists/${list.id}/items`, { name: it.name, food_id: it.food_id || null }, { noQueue: true });
      toast(`${it.name} is on ${list.name}.`, 'ok');
      if (KH.views.kitchen) KH.views.kitchen.loadLists();
    } catch (e) { toastError(e); } finally { button.disabled = false; }
  }

  let timer = null;
  els.q.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => { my.q = els.q.value.trim(); draw(); }, 150); });
  els.sort.addEventListener('change', draw);
  const pantrySheet = $('#sheet-pantry');
  if (pantrySheet) pantrySheet.addEventListener('close', () => { if (!page.hidden) load(); });
  const receiptSheet = $('#sheet-receipt');
  if (receiptSheet) receiptSheet.addEventListener('close', () => { if (!page.hidden) load(); });

  KH.views = KH.views || {};
  KH.views.pantryPage = { load, isLow, isSoon };
})();
