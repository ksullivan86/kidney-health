// Arrange this page (app/static/js/layout.js) on a fake page: Today's cards move, hide and reset; the order is kept per person;
// Meal ideas (which holds Treating a low) can move but never hide.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import test from 'node:test';
import { makePage } from './fake_page.mjs';

const source = readFileSync(new URL('../../app/static/js/layout.js', import.meta.url), 'utf8');
const today = readFileSync(new URL('../../app/static/js/views/today.js', import.meta.url), 'utf8');
const CARDS = JSON.parse(
  today.slice(today.indexOf('const TODAY_CARDS = [') + 'const TODAY_CARDS = '.length, today.indexOf('];', today.indexOf('const TODAY_CARDS = [')) + 1)
    .replace(/(\w+):/g, '"$1":').replace(/'/g, '"').replace(/,\s*]/, ']'),
);

function storage(blocked = false) {
  const m = new Map();
  const no = () => { throw new Error('blocked'); };
  return blocked ? { getItem: no, setItem: no, removeItem: no }
    : { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: (k) => m.delete(k), m };
}

function setup({ me = 1, store = storage() } = {}) {
  const page = makePage();
  const { $, h } = page;
  const container = $('#today-cards');
  for (const c of CARDS) container.append(h('section', { id: c.id }));
  const KH = { h, clear: page.clear, state: { me: { id: me } } };
  const context = vm.createContext({ window: { KH }, localStorage: store, JSON, Map, Set, String, Number, Array });
  vm.runInContext(source, context);
  const panel = $('#today-layout');
  panel.hidden = true;
  KH.layout.setup({ page: 'today', container, cards: CARDS, button: $('#today-arrange'), panel });
  const order = () => container.children.map((c) => c.id);
  const shown = () => container.children.filter((c) => !c.classList.contains('layout-hidden')).map((c) => c.id);
  return { page, $, KH, container, panel, order, shown, store };
}

test('the Today list names every card and Meal ideas is kept', () => {
  assert.deepEqual(CARDS.map((c) => c.id), ['status-card', 'guidance-today', 'meals', 'symptoms-today', 'body-today', 'guidance-day-insights', 'totals-details', 'week-strip']);
  assert.equal(CARDS.find((c) => c.id === 'guidance-today').keep, true);
});

test('Arrange opens the list; Up moves Meal ideas to the top and it stays there', () => {
  const s = setup();
  s.$('#today-arrange').click();
  assert.equal(s.panel.hidden, false);
  s.$('#layout-up-today-guidance-today').click();
  assert.equal(s.order()[0], 'guidance-today');
  assert.ok(s.$('#layout-up-today-guidance-today').disabled, 'the top card cannot move up');
  // A new page load on the same device keeps it.
  const again = setup({ store: s.store });
  assert.equal(again.order()[0], 'guidance-today');
});

test('Show hides a card, Meal ideas cannot be hidden, Reset puts everything back', () => {
  const s = setup();
  s.$('#today-arrange').click();
  const box = s.$('#layout-show-today-week-strip');
  box.checked = false;
  box.fire('change');
  assert.ok(!s.shown().includes('week-strip'));
  assert.ok(s.$('#layout-show-today-guidance-today').disabled);
  // Even a hand-edited store cannot hide Meal ideas.
  s.store.setItem('kdl-layout:1:today', JSON.stringify({ order: [], hidden: ['guidance-today'] }));
  s.KH.layout.apply('today');
  assert.ok(s.shown().includes('guidance-today'));
  s.$('#layout-reset-today').click();
  assert.deepEqual(s.order(), CARDS.map((c) => c.id));
  assert.deepEqual(s.shown(), CARDS.map((c) => c.id));
  assert.equal(s.store.m.size, 0, 'the default layout stores nothing');
});

test('the peptide card has no row of its own and follows Weight and blood pressure', () => {
  const s = setup();
  s.container.append(s.page.h('section', { id: 'peptides-today' }));
  s.KH.layout.apply('today');
  const after = () => s.order()[s.order().indexOf('body-today') + 1];
  assert.equal(after(), 'peptides-today');
  s.$('#today-arrange').click();
  s.$('#layout-up-today-body-today').click();
  assert.equal(after(), 'peptides-today');
  assert.ok(!JSON.stringify([...s.store.m.values()]).includes('peptides'), 'nothing about peptides is stored or synced');
});

test('each person on the device has their own layout', () => {
  const store = storage();
  const a = setup({ me: 1, store });
  a.$('#today-arrange').click();
  a.$('#layout-down-today-status-card').click();
  const b = setup({ me: 2, store });
  assert.deepEqual(b.order(), CARDS.map((c) => c.id));
});

test('a card a later version adds keeps its default place; unknown ids are dropped', () => {
  const store = storage();
  store.setItem('kdl-layout:1:today', JSON.stringify({ order: ['meals', 'gone', 'status-card'], hidden: ['gone'] }));
  const s = setup({ store });
  const o = s.order();
  assert.equal(o.length, CARDS.length);
  assert.equal(o[0], 'meals');
  assert.ok(o.indexOf('meals') < o.indexOf('status-card'), 'the saved order stands');
  assert.equal(o.indexOf('guidance-today'), o.indexOf('status-card') + 1, 'a card not saved follows its default neighbour');
});

test('with storage blocked the layout still works for the visit', () => {
  const s = setup({ store: storage(true) });
  s.$('#today-arrange').click();
  s.$('#layout-down-today-status-card').click();
  assert.equal(s.order()[1], 'status-card');
});
