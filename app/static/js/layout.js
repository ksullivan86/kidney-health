/* Kidney Diet Log — arrange a page's cards (owner, 2026-12-17: "can we make it so the items on the page can be moved so the
   display grouping can be custom and edited? for example on the today page maybe I want to have the meal ideas on the top").

   KH.layout.setup({ page, container, cards: [{ id, label, keep }], button }) makes the cards inside `container` movable:
   * "Arrange" (`button`) opens a list of the cards with Up, Down and a Show box, and Reset.
   * The order and the hidden cards are kept on this device, and by iCloud sync on the person's others, for the signed-in person (like the theme), and in memory when the
     browser keeps nothing.
   * A card with `keep: true` can move but not be hidden. Today's Meal ideas holds Treating a low, so it is always there.
   * A card with `with: [ids]` brings those along right after it. They have no row of their own: Peptides shows only to someone who logs one.
   * A card the saved order does not name, such as one added since the layout was saved, keeps its place after the card it follows by default.

   Only the order and the hidden ids are stored; nothing about the person's health. */
(() => {
  'use strict';
  const KH = (window.KH = window.KH || {});
  const PREFIX = 'kdl-layout';
  const memory = new Map();
  const pages = new Map();

  const who = () => (KH.state && KH.state.me && Number.isInteger(KH.state.me.id) ? String(KH.state.me.id) : 'anon');
  const keyOf = (page) => `${PREFIX}:${who()}:${page}`;

  function read(page) {
    const key = keyOf(page);
    let v = memory.get(key);
    if (v === undefined) {
      try { v = JSON.parse(localStorage.getItem(key) || 'null'); } catch (e) { v = null; }
    }
    if (!v || typeof v !== 'object') return { order: [], hidden: [] };
    const ids = (x) => (Array.isArray(x) ? x.filter((i) => typeof i === 'string' && i.length <= 64) : []);
    return { order: ids(v.order), hidden: ids(v.hidden) };
  }

  function write(page, v) {
    const key = keyOf(page);
    memory.set(key, v);
    try {
      if (!v.order.length && !v.hidden.length) localStorage.removeItem(key);
      else localStorage.setItem(key, JSON.stringify(v));
    } catch (e) { /* storage unavailable: memory only */ }
  }

  // The full order: saved ids that still exist, then each new card after the card it follows by default.
  function orderFor(cards, saved) {
    const known = new Set(cards.map((c) => c.id));
    const out = saved.filter((id, i) => known.has(id) && saved.indexOf(id) === i);
    cards.forEach((c, i) => {
      if (out.includes(c.id)) return;
      const before = i > 0 ? out.indexOf(cards[i - 1].id) : -1;
      out.splice(before + 1, 0, c.id);
    });
    return out;
  }

  function hiddenFor(cards, saved) {
    const can = new Set(cards.filter((c) => !c.keep).map((c) => c.id));
    return saved.filter((id) => can.has(id));
  }

  function apply(page) {
    const p = pages.get(page);
    if (!p) return;
    const v = read(page);
    const order = orderFor(p.cards, v.order);
    const hidden = new Set(hiddenFor(p.cards, v.hidden));
    const byId = new Map(p.cards.map((c) => [c.id, c]));
    for (const id of order) {
      const el = p.container.querySelector(`#${id}`);
      if (!el) continue;
      p.container.append(el);
      for (const follower of byId.get(id).with || []) { const f = p.container.querySelector(`#${follower}`); if (f) p.container.append(f); }
      el.classList.toggle('layout-hidden', hidden.has(id));
    }
    if (p.panel && !p.panel.hidden) drawPanel(page);
  }

  function save(page, order, hidden) {
    const p = pages.get(page);
    const isDefault = order.every((id, i) => id === p.cards[i].id) && !hidden.length;
    write(page, isDefault ? { order: [], hidden: [] } : { order, hidden });
    apply(page);
    if (KH.prefChanged) KH.prefChanged();
  }

  function drawPanel(page) {
    const p = pages.get(page);
    const { h } = KH;
    const v = read(page);
    const order = orderFor(p.cards, v.order);
    const hidden = hiddenFor(p.cards, v.hidden);
    const byId = new Map(p.cards.map((c) => [c.id, c]));
    const list = h('ol', { class: 'layout-list' });
    p.rows = new Map();
    order.forEach((id, i) => {
      const c = byId.get(id);
      const move = (to) => {
        const next = order.slice();
        next.splice(i, 1);
        next.splice(to, 0, id);
        save(page, next, hidden);
        const row = p.rows.get(id); // keep the focus on the card that moved
        if (row) (row[to < i ? 'up' : 'down'].disabled ? row[to < i ? 'down' : 'up'] : row[to < i ? 'up' : 'down']).focus();
      };
      const show = h('input', { type: 'checkbox', id: `layout-show-${page}-${id}` });
      show.checked = !hidden.includes(id);
      show.disabled = !!c.keep;
      show.addEventListener('change', () => {
        save(page, order, show.checked ? hidden.filter((x) => x !== id) : hidden.concat(id));
      });
      const up = h('button', { type: 'button', class: 'btn secondary layout-up', id: `layout-up-${page}-${id}`, 'aria-label': `Move ${c.label} up`, disabled: i === 0, onclick: () => move(i - 1) }, 'Up');
      const down = h('button', { type: 'button', class: 'btn secondary layout-down', id: `layout-down-${page}-${id}`, 'aria-label': `Move ${c.label} down`, disabled: i === order.length - 1, onclick: () => move(i + 1) }, 'Down');
      up.disabled = i === 0;
      down.disabled = i === order.length - 1;
      p.rows.set(id, { up, down, show });
      list.append(h('li', { class: 'layout-row', 'data-layout-id': id },
        h('span', { class: 'layout-name' }, c.label),
        h('label', { class: 'layout-show', for: show.id }, show, c.keep ? ' Always shown' : ' Show'),
        up, down));
    });
    KH.clear(p.panel).append(
      h('div', { class: 'card-head' }, h('h2', { class: 'card-title', id: `layout-h-${page}` }, 'Arrange this page')),
      h('p', { class: 'muted small' }, `Move cards up or down, or hide the ones you don’t use. ${KH.mock && KH.mock.icloud && KH.mock.icloud.status().on ? 'iCloud keeps this the same on your devices.' : 'This is saved on this device.'}`),
      list,
      h('div', { class: 'layout-actions' },
        h('button', { type: 'button', class: 'btn secondary', id: `layout-reset-${page}`, onclick: () => save(page, p.cards.map((c) => c.id), []) }, 'Reset'),
        h('button', { type: 'button', class: 'btn', id: `layout-done-${page}`, onclick: () => toggle(page, false) }, 'Done')));
  }

  function toggle(page, open) {
    const p = pages.get(page);
    p.panel.hidden = !open;
    p.button.setAttribute('aria-expanded', String(open));
    if (open) {
      drawPanel(page);
      const first = p.rows.values().next().value;
      if (first) first.down.focus();
    } else {
      p.button.focus();
    }
  }

  function setup({ page, container, cards, button, panel }) {
    if (!container || !button || !panel) return;
    pages.set(page, { container, cards, button, panel });
    panel.setAttribute('aria-labelledby', `layout-h-${page}`);
    button.setAttribute('aria-controls', panel.id);
    button.setAttribute('aria-expanded', 'false');
    button.addEventListener('click', () => toggle(page, panel.hidden));
    apply(page);
  }

  // For iCloud sync (js/mock/icloud_settings.js): whether it is known whose layout this is, and a layout chosen on another device.
  const ready = () => who() !== 'anon';
  function put(page, v) { write(page, v); apply(page); }

  KH.layout = { setup, apply, orderFor, hiddenFor, read, ready, put };
})();
