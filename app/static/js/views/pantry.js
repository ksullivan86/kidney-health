/* Kidney Diet Log — the Pantry sheet (design note 41).

   1. The list: what is in the cupboard, fridge and freezer, with how much is left.
   2. One item: its name, the food it is (so Make it can take what it used), where it is kept, unopened packs and their size,
      the grams left in the open pack, the empty container's weight, a best-before date and a barcode. With a kitchen scale,
      "Weigh it" fills in the open grams once the weight holds still: the weight less the container.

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
  const POLL_MS = 250;
  const st = { turn: 0, items: [] };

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
    try { const v = await scaleReq('GET', '/api/scale'); return !!(v && v.available); } catch (e) { return false; }
  }
  function scaleStop() {
    scale.open = false;
    if (scale.timer) { clearTimeout(scale.timer); scale.timer = null; }
    if (scale.mine) scaleReq('POST', '/api/scale/release').catch(() => {});
    scale.mine = false;
  }
  async function weigh(statusEl, onSteady) {
    scaleStop();
    scale.open = true;
    try { await scaleReq('POST', '/api/scale/claim', { take_over: false }); scale.mine = true; } catch (e) { scale.mine = false; }
    const poll = async () => {
      scale.timer = null;
      if (!scale.open) return;
      let view = null;
      try { view = await scaleReq('GET', '/api/scale?live=true'); } catch (e) { view = null; }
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
    foot.append(btn('Close', 'secondary', () => dlg.close()), btn('Add an item', 'primary', () => showItem(null)));
    let items;
    try { items = (await request('GET', '/api/pantry')).items; } catch (e) {
      if (turn === st.turn) { clear(body); body.append(h('p', { class: 'form-error', role: 'alert' }, 'Your pantry could not be loaded. Try again.')); }
      return;
    }
    if (turn !== st.turn) return;
    st.items = items;
    clear(body);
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

  // ---------------------------------------------------------------- 2. one item
  function field(id, label, input, hint) {
    return h('div', { class: 'field' }, h('label', { for: id }, label), input, hint ? h('span', { class: 'hint' }, hint) : null);
  }
  function numberInput(id, value, step = '0.1') {
    return h('input', { id, type: 'number', inputmode: 'decimal', min: '0', step, value: value == null ? '' : String(value) });
  }
  const numOrNull = (input) => (input.value.trim() === '' ? null : Number(input.value));

  async function showItem(item) {
    ++st.turn;
    scaleStop();
    const isNew = !item;
    const it = item || { name: '', food_id: null, food_name: null, place: 'cupboard', packs: 0, pack_g: null, open_g: null, tare_g: null, best_before: null, barcode: null };
    const { body, foot } = fillSheet(isNew ? 'Add to the pantry' : it.name, it.link_app === 'grocy' ? 'Brought in from Grocy.' : '');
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

    const placeSeg = h('div', { class: 'segmented meal-seg', id: 'pantry-place' },
      P.PLACES.map((p) => [h('input', { type: 'radio', name: 'pantry-place', id: `pantry-place-${p}`, value: p, checked: p === it.place }),
        h('label', { for: `pantry-place-${p}` }, PLACE_LABEL[p])]));
    const packs = h('input', { id: 'pantry-packs', type: 'number', inputmode: 'numeric', min: '0', max: '999', step: '1', value: String(it.packs || 0) });
    const packG = numberInput('pantry-pack-g', it.pack_g);
    const openG = numberInput('pantry-open-g', it.open_g);
    const tareG = numberInput('pantry-tare-g', it.tare_g);
    const best = h('input', { id: 'pantry-best', type: 'date', value: it.best_before || '' });
    const barcode = h('input', { id: 'pantry-barcode', type: 'text', inputmode: 'numeric', maxlength: '14', autocomplete: 'off', value: it.barcode || '' });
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
    scaleAvailable().then((ok) => { weighBtn.hidden = !ok; });
    const error = h('p', { class: 'form-error', role: 'alert', hidden: true });

    body.append(
      field('pantry-name', 'Name', name),
      h('div', { class: 'field' }, h('label', { for: 'pantry-food' }, 'Food'), h('p', { class: 'pantry-food-row' }, foodShown, ' ', unlink), search, results,
        h('span', { class: 'hint' }, 'Link it to a food so Make it can take what you use.')),
      h('fieldset', { class: 'field' }, h('legend', {}, 'Kept in'), placeSeg),
      field('pantry-packs', 'Unopened packs', packs),
      field('pantry-pack-g', 'Grams in a full pack', packG, 'From the label. Leave it empty if you do not know.'),
      field('pantry-open-g', 'Grams left in the open pack', openG, 'Leave it empty if none is open.'),
      weighBtn, weighStatus,
      field('pantry-tare-g', 'Weight of the empty container, in grams', tareG, 'Taken off when you weigh the open pack.'),
      field('pantry-best', 'Best before', best),
      field('pantry-barcode', 'Barcode', barcode),
      error);

    const save = btn(isNew ? 'Add' : 'Save', 'primary', async (e) => {
      const button = e.currentTarget;
      const payload = {
        name: name.value.trim(), food_id: foodId, place: $('input[name="pantry-place"]:checked', dlg).value,
        packs: Number(packs.value || 0), pack_g: numOrNull(packG), open_g: numOrNull(openG), tare_g: numOrNull(tareG),
        best_before: best.value || null, barcode: barcode.value.trim() || null,
      };
      if (!payload.name) { error.textContent = 'Give it a name.'; error.hidden = false; name.focus(); return; }
      button.disabled = true;
      try {
        await request(isNew ? 'POST' : 'PUT', isNew ? '/api/pantry' : `/api/pantry/${it.id}`, payload);
        toast(isNew ? `Added ${payload.name}.` : `Saved ${payload.name}.`, 'ok');
        showList();
      } catch (err) {
        button.disabled = false;
        error.textContent = (err && (err.detail || err.message)) ? String(err.detail || err.message) : 'This could not be saved.';
        error.hidden = false;
      }
    });
    const remove = isNew ? null : btn('Remove', 'link-btn', async () => {
      try { await request('DELETE', `/api/pantry/${it.id}`); toast(`Removed ${it.name}.`, 'ok'); showList(); } catch (err) { toastError(err); }
    });
    foot.append(btn('Back', 'secondary', showList), remove, save);
    if (isNew) name.focus();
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
      const remove = current ? btn('Remove', 'link-btn', async () => {
        try { await request('DELETE', `/api/pantry/links/${app.id}`); const fresh = await loadLinks(); if (fresh) showLinks(fresh); } catch (err) { toastError(err); }
      }) : null;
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
  openBtn.addEventListener('click', (e) => { showList(); sheets.open(dlg, e.currentTarget); });
  dlg.addEventListener('close', () => { ++st.turn; scaleStop(); });

  KH.views = KH.views || {};
  KH.views.pantry = { open: (trigger) => { showList(); sheets.open(dlg, trigger || openBtn); }, matching, use };
})();
