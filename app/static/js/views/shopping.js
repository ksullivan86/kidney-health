/* Kidney Diet Log — Kitchen → Shopping lists (design note 53 step 2; app/shopping_lists.py).

   A row of buttons picks the list. Each title is the name only (Home, Lake, Costco run) with one tag under it: Household or Just me
   (owner, 2026-12-19). Under it: the add box (suggestions from what was added before; the same item twice is merged), the rows by
   aisle with who added them on a Household list, tick to cross off, and Clear ticked or Put ticked in the pantry. Every remove asks
   first. "Add to my list" on the plan card below adds what the week's plan needs, less what the pantry has.

   The rules (aisle names, order) are js/engine/shopping.js. Text only, built with h(). */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, h, clear, request, state, toast, toastError } = KH;
  if (!$('#kitchen-lists')) return;
  const S = KH.shoppingRules;
  const CHOSEN_KEY = 'kh.shoppingList'; // which list was open last, on this device only

  const els = {
    sub: $('#lists-sub'), chips: $('#lists-chips'), tag: $('#lists-tag'), add: $('#lists-add'), name: $('#lists-add-name'),
    amount: $('#lists-add-amount'), suggest: $('#lists-suggest'), items: $('#lists-items'), toPantry: $('#lists-to-pantry'),
    clearBtn: $('#lists-clear'), foot: $('#lists-foot'), manage: $('#lists-manage'), newBtn: $('#lists-new'), editBtn: $('#lists-edit'),
    editor: $('#lists-editor'), editName: $('#lists-edit-name'), editShared: $('#lists-edit-shared'), sharedRow: $('#lists-edit-shared-row'),
    editError: $('#lists-edit-error'), editActions: $('#lists-edit-actions'), editCancel: $('#lists-edit-cancel'), deleteBtn: $('#lists-delete'),
    toList: $('#shopping-to-list'), head: $('#lists-h'), progress: $('#lists-progress'), bar: $('#lists-bar'), barFill: $('#lists-bar-fill'),
    count: $('#lists-count'), again: $('#shop-again'), againList: $('#shop-again-list'), low: $('#shop-low'), lowList: $('#shop-low-list'),
    recipe: $('#shop-recipe'), recipePick: $('#shop-recipe-pick'), recipeAdd: $('#shop-recipe-add'),
  };
  const api = {
    lists: () => request('GET', '/api/shopping-lists', undefined, { noQueue: true }),
    list: (id) => request('GET', `/api/shopping-lists/${id}`, undefined, { noQueue: true }),
    create: (b) => request('POST', '/api/shopping-lists', b),
    change: (id, b) => request('PATCH', `/api/shopping-lists/${id}`, b),
    remove: (id) => request('DELETE', `/api/shopping-lists/${id}`),
    addItem: (id, b) => request('POST', `/api/shopping-lists/${id}/items`, b),
    changeItem: (id, itemId, b) => request('PATCH', `/api/shopping-lists/${id}/items/${itemId}`, b),
    removeItem: (id, itemId) => request('DELETE', `/api/shopping-lists/${id}/items/${itemId}`),
    clearTicked: (id, b) => request('POST', `/api/shopping-lists/${id}/clear-ticked`, b),
    fromPlan: (id, b) => request('POST', `/api/shopping-lists/${id}/from-plan`, b),
    suggest: (q) => request('GET', `/api/shopping-lists/suggest?q=${encodeURIComponent(q)}`, undefined, { noQueue: true }),
    again: (id) => request('GET', `/api/shopping-lists/${id}/again`, undefined, { noQueue: true }),
  };

  const my = { lists: [], household: null, current: null, items: [], turn: 0, editing: false };
  const tagOf = (l) => (l.shared ? 'Household' : 'Just me');
  const chosen = () => { try { return Number(localStorage.getItem(CHOSEN_KEY)) || null; } catch (e) { return null; } };
  const remember = (id) => { try { localStorage.setItem(CHOSEN_KEY, String(id)); } catch (e) { /* private mode */ } };

  async function load(pick = null) {
    const turn = ++my.turn;
    let res;
    try { res = await api.lists(); } catch (e) {
      if (turn !== my.turn) return;
      clear(els.items).append(h('li', { class: 'form-error', role: 'alert' }, 'Your lists could not be loaded. Try again.'));
      return;
    }
    if (turn !== my.turn) return;
    my.lists = res.lists || [];
    my.household = res.household || null;
    const want = pick || (my.current && my.current.id) || chosen();
    my.current = my.lists.find((l) => l.id === want) || my.lists[0] || null;
    renderChips();
    await openList();
  }

  function renderChips() {
    clear(els.chips);
    for (const l of my.lists) {
      const on = my.current && l.id === my.current.id;
      els.chips.append(h('button', { class: `chip lists-chip${on ? ' on' : ''}`, type: 'button', 'aria-pressed': on ? 'true' : 'false',
        onclick: () => { if (!my.current || my.current.id !== l.id) { my.current = l; remember(l.id); closeEditor(); renderChips(); openList(); } } },
      h('span', { class: 'lists-chip-name' }, l.name), l.open ? h('span', { class: 'lists-chip-n', 'aria-label': `, ${l.open} to get` }, String(l.open)) : null));
    }
    els.tag.textContent = my.current ? tagOf(my.current) : '';
    els.sub.textContent = my.lists.length > 1 ? `${my.lists.length} lists` : '';
    if (els.head) els.head.textContent = my.current ? my.current.name : 'Shopping lists';
    drawProgress();
  }

  // How far along the shop is: a bar and "5 to get · 3 in the cart".
  function drawProgress() {
    if (!els.progress) return;
    const all = my.items.length;
    const inCart = my.items.filter((i) => i.ticked).length;
    els.progress.hidden = !all;
    if (!all) return;
    const pct = Math.round((inCart / all) * 100);
    els.barFill.style.width = `${pct}%`;
    els.bar.setAttribute('aria-valuenow', String(pct));
    els.count.textContent = inCart === all ? 'Everything is in the cart.' : `${all - inCart} to get${inCart ? ` · ${inCart} in the cart` : ''}`;
  }

  // ---- one-tap helpers beside the list (design note 55 step 3) ----
  const keyOf = (name) => String(name || '').toLowerCase().split(/\s+/).filter(Boolean).join(' ');
  const onList = () => new Set(my.items.filter((i) => !i.ticked).map((i) => keyOf(i.name)));
  function pill(label, onclick, more = null) {
    return h('button', { class: 'shop-pill', type: 'button', 'aria-label': `Add ${label} to the list${more ? `, ${more}` : ''}`, onclick },
      h('span', { 'aria-hidden': 'true' }, '+ '), label);
  }
  async function quickAdd(body, button) {
    if (!my.current) return;
    if (button) button.disabled = true;
    try {
      const got = await api.addItem(my.current.id, body);
      my.items = S.sortItems([...my.items.filter((x) => x.id !== got.item.id), got.item]);
      renderItems();
      refreshCounts();
      drawHelpers();
      toast(`${got.item.name} is on ${my.current.name}.`, 'ok');
    } catch (e) { toastError(e); if (button) button.disabled = false; }
  }
  const helpers = { again: [], low: [], recipes: [], turn: 0 };
  async function loadHelpers() {
    if (!els.again) return;
    if (!my.current) return;
    const turn = ++helpers.turn;
    const [again, pantry, recipes] = await Promise.allSettled([
      api.again(my.current.id), request('GET', '/api/pantry', undefined, { noQueue: true }), request('GET', '/api/recipes', undefined, { noQueue: true })]);
    if (turn !== helpers.turn) return;
    helpers.again = again.status === 'fulfilled' ? again.value.items || [] : [];
    const isLow = KH.views.pantryPage && KH.views.pantryPage.isLow;
    helpers.low = pantry.status === 'fulfilled' && isLow ? (pantry.value.items || []).filter(isLow) : [];
    helpers.recipes = recipes.status === 'fulfilled' ? recipes.value.recipes || [] : [];
    drawHelpers();
  }
  function drawHelpers() {
    if (!els.again) return;
    const have = onList();
    const again = helpers.again.filter((it) => !have.has(keyOf(it.name)));
    clear(els.againList).append(...again.map((it) => pill(it.name, (e) => quickAdd({ name: it.name, food_id: it.food_id || null }, e.currentTarget),
      it.times > 1 ? `bought ${it.times} times` : null)));
    els.again.hidden = !again.length || !my.current;
    const low = helpers.low.filter((it) => !have.has(keyOf(it.name)));
    clear(els.lowList).append(...low.map((it) => pill(it.name, (e) => quickAdd({ name: it.name, food_id: it.food_id || null }, e.currentTarget))));
    els.low.hidden = !low.length || !my.current;
    const keep = els.recipePick.value;
    clear(els.recipePick).append(...helpers.recipes.map((r) => h('option', { value: String(r.id) }, r.name)));
    if (keep) els.recipePick.value = keep;
    els.recipe.hidden = !helpers.recipes.length || !my.current;
  }
  if (els.recipeAdd) {
    els.recipeAdd.addEventListener('click', async () => {
      const r = helpers.recipes.find((x) => String(x.id) === els.recipePick.value);
      if (!r || !my.current) return;
      els.recipeAdd.disabled = true;
      try {
        const res = await request('POST', `/api/recipes/${r.id}/to-list`, { list_id: my.current.id, servings: r.servings_made || 1 });
        const said = [];
        if (res.added) said.push(`${res.added} added`);
        if (res.merged) said.push(`${res.merged} already there`);
        if (res.skipped) said.push(`${res.skipped} in the pantry`);
        toast(said.length ? `${r.name}: ${said.join(', ')}.` : 'The pantry has it all already.', 'ok');
        await openList();
      } catch (e) { toastError(e); } finally { els.recipeAdd.disabled = false; }
    });
  }

  async function openList() {
    if (!my.current) { clear(els.items); return; }
    const turn = ++my.turn;
    let res;
    try { res = await api.list(my.current.id); } catch (e) {
      if (turn !== my.turn) return;
      if (e && e.status === 404) { my.current = null; load(); return; }
      clear(els.items).append(h('li', { class: 'form-error', role: 'alert' }, 'This list could not be loaded. Try again.'));
      return;
    }
    if (turn !== my.turn) return;
    my.current = res.list;
    my.items = res.items || [];
    const i = my.lists.findIndex((l) => l.id === res.list.id);
    if (i >= 0) my.lists[i] = res.list;
    renderChips();
    renderItems();
    loadHelpers();
  }

  function renderItems() {
    clear(els.items);
    const ticked = my.items.filter((i) => i.ticked).length;
    els.clearBtn.hidden = !ticked;
    els.toPantry.hidden = !ticked;
    if (!my.items.length) {
      els.items.append(h('li', { class: 'empty-state' }, 'Nothing on this list yet. Type above, or add what the week\'s plan needs below.'));
      return;
    }
    let aisle = null;
    for (const it of my.items) {
      if (!it.ticked && it.aisle !== aisle) {
        aisle = it.aisle;
        els.items.append(h('li', { class: 'lists-aisle', 'aria-hidden': 'true' }, S.AISLE_NAMES[aisle] || 'Other'));
      } else if (it.ticked && aisle !== '_ticked') {
        aisle = '_ticked';
        els.items.append(h('li', { class: 'lists-aisle', 'aria-hidden': 'true' }, 'In the cart'));
      }
      els.items.append(row(it));
    }
  }

  function row(it) {
    const id = `lists-item-${it.id}`;
    const cb = h('input', { type: 'checkbox', id, checked: it.ticked || null });
    const bits = [it.amount, it.note].filter(Boolean).join(' · ');
    const who = my.current && my.current.shared && it.added_by && !it.added_by_you ? `Added by ${it.added_by}` : '';
    const actions = h('span', { class: 'lists-row-actions' });
    const li = h('li', { class: `shop-item${it.ticked ? ' done' : ''}` },
      h('label', { class: 'check shop-check', for: id }, cb,
        KH.pics.onFood(h('span', { class: 'check-text' }, h('span', { class: 'shop-name' }, it.name),
          bits || who ? h('span', { class: 'hint' }, [bits, who].filter(Boolean).join(' · ')) : null), it.food_id)),
      actions);
    actions.append(h('button', { class: 'link-btn', type: 'button', 'aria-label': `Edit ${it.name}`, onclick: () => editRow(li, it) }, 'Edit'));
    cb.addEventListener('change', async () => {
      cb.disabled = true;
      try {
        const got = await api.changeItem(my.current.id, it.id, { ticked: cb.checked });
        Object.assign(it, got);
        my.items = S.sortItems(my.items);
        renderItems();
        refreshCounts();
        drawHelpers();
      } catch (e) { cb.checked = !cb.checked; cb.disabled = false; toastError(e); }
    });
    return li;
  }

  // The row's editor: name, amount, aisle; Save, and Remove (which asks first).
  function editRow(li, it) {
    const name = h('input', { type: 'text', maxlength: String(S.LIMITS.item), value: it.name, 'aria-label': 'Item name', required: true });
    const amount = h('input', { type: 'text', maxlength: String(S.LIMITS.amount), value: it.amount, 'aria-label': 'Amount', class: 'lists-amount' });
    const aisle = h('select', { 'aria-label': 'Aisle' }, ...S.AISLES.map((a) => h('option', { value: a, selected: a === it.aisle || null }, S.AISLE_NAMES[a])));
    const actions = h('div', { class: 'settings-actions' });
    const form = h('form', { class: 'lists-row-edit' }, name, amount, aisle, actions);
    const save = h('button', { class: 'btn primary', type: 'submit' }, 'Save');
    const cancel = h('button', { class: 'btn secondary', type: 'button', onclick: () => renderItems() }, 'Cancel');
    const removeBtn = h('button', { class: 'link-btn danger', type: 'button' }, 'Remove');
    actions.append(save, cancel, removeBtn);
    removeBtn.addEventListener('click', (e) => KH.confirm.inline(actions, e.currentTarget, {
      message: `Remove ${it.name} from ${my.current.name}?`,
      confirmText: 'Remove',
      onConfirm: async () => {
        await api.removeItem(my.current.id, it.id);
        my.items = my.items.filter((x) => x.id !== it.id);
        renderItems();
        refreshCounts();
        return true;
      },
    }));
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!name.value.trim()) { name.focus(); return; }
      save.disabled = true;
      try {
        const got = await api.changeItem(my.current.id, it.id, { name: name.value, amount: amount.value, aisle: aisle.value });
        Object.assign(it, got);
        my.items = S.sortItems(my.items);
        renderItems();
      } catch (err) { save.disabled = false; toastError(err); }
    });
    clear(li).append(form);
    name.focus();
  }

  function refreshCounts() {
    drawProgress();
    if (!my.current) return;
    my.current.open = my.items.filter((i) => !i.ticked).length;
    my.current.ticked = my.items.length - my.current.open;
    const i = my.lists.findIndex((l) => l.id === my.current.id);
    if (i >= 0) my.lists[i] = my.current;
    renderChips();
    if (KH.views.kitchen) KH.views.kitchen.loadLists(); // the count in the Kitchen menu
  }

  // ---- adding ----
  let suggestTurn = 0;
  els.name.addEventListener('input', () => {
    const q = els.name.value.trim();
    const turn = ++suggestTurn;
    if (q.length < 2) { clear(els.suggest); return; }
    api.suggest(q).then((res) => {
      if (turn !== suggestTurn) return;
      clear(els.suggest);
      for (const n of res.names || []) els.suggest.append(h('option', { value: n }));
    }).catch(() => { /* suggestions are a help, never needed */ });
  });
  els.add.addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = els.name.value.trim();
    if (!name || !my.current) { els.name.focus(); return; }
    const btn = els.add.querySelector('button[type="submit"]');
    btn.disabled = true;
    try {
      const got = await api.addItem(my.current.id, { name, amount: els.amount.value.trim() });
      els.name.value = ''; els.amount.value = ''; clear(els.suggest);
      if (got.merged) toast(`${got.item.name} was already on the list. The amounts are together now.`);
      my.items = S.sortItems([...my.items.filter((x) => x.id !== got.item.id), got.item]);
      renderItems();
      refreshCounts();
    } catch (err) { toastError(err); } finally { btn.disabled = false; els.name.focus(); }
  });

  // ---- ticked rows ----
  function askClear(trigger, toPantry) {
    const n = my.items.filter((i) => i.ticked).length;
    const extra = toPantry ? h('div', { class: 'make-take' }) : null;
    const where = toPantry ? KH.views.pantry.askWhere(extra, 'lists-pantry-at', 'The pantry at') : () => null;
    KH.confirm.inline(els.foot, trigger, {
      message: toPantry ? `Add ${n} checked ${n === 1 ? 'item' : 'items'} to the pantry and take ${n === 1 ? 'it' : 'them'} off the list?`
        : `Take ${n} checked ${n === 1 ? 'item' : 'items'} off the list?`,
      confirmText: toPantry ? 'Add to the pantry' : 'Clear',
      tone: toPantry ? 'primary' : 'danger',
      extra,
      onConfirm: async () => {
        const res = await api.clearTicked(my.current.id, { to_pantry: toPantry, ...(where() != null ? { home_id: where() } : {}) });
        if (res.to_pantry) {
          toast(`${res.to_pantry} ${res.to_pantry === 1 ? 'item is' : 'items are'} in the pantry now.`, 'ok');
          if (KH.views.kitchen) KH.views.kitchen.loadPantry();
        }
        await openList();
        return true;
      },
    });
  }
  els.clearBtn.addEventListener('click', (e) => askClear(e.currentTarget, false));
  els.toPantry.addEventListener('click', (e) => askClear(e.currentTarget, true));

  // ---- new, rename, share, delete ----
  function openEditor(list) {
    my.editing = list ? 'edit' : 'new';
    els.editName.value = list ? list.name : (my.lists.some((l) => !l.shared) ? '' : 'My list');
    els.editShared.checked = !!(list && list.shared);
    els.sharedRow.hidden = !my.household || (list && list.shared && !list.mine);
    els.deleteBtn.hidden = !list;
    els.editError.hidden = true;
    els.editor.hidden = false;
    els.manage.hidden = true;
    els.editName.focus();
  }
  function closeEditor() {
    my.editing = false;
    KH.confirm.dismiss(els.editActions);
    els.editor.hidden = true;
    els.manage.hidden = false;
  }
  els.newBtn.addEventListener('click', () => openEditor(null));
  els.editBtn.addEventListener('click', () => { if (my.current) openEditor(my.current); });
  els.editCancel.addEventListener('click', () => { closeEditor(); els.manage.querySelector('button').focus(); });
  els.editor.addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = els.editName.value.trim();
    if (!name) { els.editName.focus(); return; }
    const body = { name };
    if (!els.sharedRow.hidden) body.shared = els.editShared.checked;
    try {
      const got = my.editing === 'new' ? await api.create(body) : await api.change(my.current.id, body);
      closeEditor();
      remember(got.id);
      await load(got.id);
    } catch (err) {
      els.editError.textContent = (err && (err.detail || err.message)) || 'This could not be saved.';
      els.editError.hidden = false;
    }
  });
  els.deleteBtn.addEventListener('click', (e) => {
    if (!my.current) return;
    const list = my.current;
    const n = my.items.length;
    KH.confirm.inline(els.editActions, e.currentTarget, {
      message: `Delete ${list.name}${n ? ` and its ${n} ${n === 1 ? 'item' : 'items'}` : ''}?${list.shared ? ' It goes for everyone in your household.' : ''}`,
      confirmText: 'Delete',
      onConfirm: async () => {
        await api.remove(list.id);
        closeEditor();
        my.current = null;
        toast(`${list.name} was deleted.`, 'ok');
        await load();
        return true;
      },
    });
  });

  // ---- from the plan ----
  async function addFromPlan() {
    if (!my.current) await load();
    const sh = state.shopping;
    if (!my.current || !sh) return;
    els.toList.disabled = true;
    try {
      const res = await api.fromPlan(my.current.id, { start: sh.start, end: sh.end });
      const said = [];
      if (res.added) said.push(`${res.added} added`);
      if (res.merged) said.push(`${res.merged} already there`);
      if (res.skipped) said.push(`${res.skipped} in the pantry`);
      toast(said.length ? `${my.current.name}: ${said.join(', ')}.` : 'Nothing to add.', 'ok');
      await openList();
      KH.views.kitchen.focusShopping();
    } catch (err) { toastError(err); } finally { els.toList.disabled = false; }
  }
  if (els.toList) els.toList.addEventListener('click', addFromPlan);

  window.addEventListener('focus', () => { if (state.view === 'kitchen' && !my.editing) openList(); });
  KH.views = KH.views || {};
  KH.views.shopping = { load, addFromPlan };
})();
