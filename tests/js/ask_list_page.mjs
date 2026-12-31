#!/usr/bin/env node
// Runs app/static/js/views/ask.js against a tiny fake page and a fake server, and prints what happened as JSON, so pytest
// (tests/test_ask_list_ui.py) can check Ask's shopping list card without a browser: nothing is written before Add, the list is
// picked by the name Ask heard or made new, the exact requests Add and Undo make, and that Undo puts the list back as it was.
// The page stand-ins are the same as tests/js/ask_taste_page.mjs; the fake API keeps the lists in memory and records every call.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const source = readFileSync(join(ROOT, 'app', 'static', 'js', 'views', 'ask.js'), 'utf8');

class Text { constructor(t) { this.nodeType = 3; this.t = t; this.parent = null; } }
class El {
  constructor(tag) { this.checked = false; this.nodeType = 1; this.tag = tag; this.attrs = {}; this.children = []; this.handlers = {}; this.textContent = ''; this.disabled = false; this.hidden = false; this.value = ''; this.parent = null; this.focused = false; }
  setAttribute(k, v) { this.attrs[k] = v; }
  append(...kids) { for (const k of kids) { const node = typeof k === 'object' && k && k.nodeType ? k : new Text(String(k)); node.parent = this; this.children.push(node); } }
  addEventListener(type, fn) { (this.handlers[type] ||= []).push(fn); }
  replaceWith(node) { const i = this.parent.children.indexOf(this); node.parent = this.parent; this.parent.children[i] = node; this.parent = null; }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter((c) => c !== this); this.parent = null; }
  get parentElement() { return this.parent; }
  focus() { this.focused = true; }
  scrollIntoView() {}
  get lastElementChild() { const kids = this.children.filter((c) => c.nodeType === 1); return kids[kids.length - 1] || null; }
  async click() { for (const fn of this.handlers.click || []) await fn({}); await new Promise((r) => setTimeout(r, 0)); }
}
const h = (tag, attrs, ...kids) => {
  const el = new El(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    el.setAttribute(k, v === true ? '' : String(v));
    if (k === 'checked') el.checked = true;
    if (k === 'value') el.value = String(v);
  }
  const add = (k) => { if (k == null || k === false) return; if (Array.isArray(k)) { k.forEach(add); return; } el.append(k.nodeType ? k : new Text(String(k))); };
  kids.forEach(add);
  return el;
};
const clear = (el) => { el.children = []; return el; };
const text = (el) => (el.nodeType === 3 ? el.t : [el.textContent, ...el.children.map(text)].filter(Boolean).join(' ')).replace(/\s+/g, ' ').trim();
const find = (el, pred, out = []) => { if (el.nodeType === 1) { if (pred(el)) out.push(el); el.children.forEach((c) => find(c, pred, out)); } return out; };
const buttonNamed = (root, label) => find(root, (e) => e.tag === 'button' && text(e) === label)[0];
const sections = (root) => find(root, (e) => e.tag === 'section');

// ---- the fake server -------------------------------------------------------
const server = { lists: [], items: [], next: 100, calls: [], fail: null, answers: [], chats: [], asked: [], toasts: [], reloads: 0 };
function resetServer(lists = [], items = []) {
  Object.assign(server, { lists: JSON.parse(JSON.stringify(lists)), items: JSON.parse(JSON.stringify(items)), next: 100, calls: [], fail: null, reloads: 0 });
}
const note = (name, ...args) => { server.calls.push([name, ...args]); };
const failing = (name) => {
  if (server.fail && server.fail.on === name) { if (server.fail.after > 0) { server.fail.after -= 1; return; } throw Object.assign(new Error(server.fail.message), { status: server.fail.status, detail: server.fail.message }); }
};
const notFound = () => Object.assign(new Error('not found'), { status: 404 });
const listOf = (id) => { const l = server.lists.find((x) => x.id === id); if (!l) throw notFound(); return l; };
const api = {
  shoppingLists: async () => { note('GET lists'); return { lists: server.lists.map((l) => ({ ...l })) }; },
  shoppingList: async (id) => { note('GET list', id); return { list: { ...listOf(id) }, items: server.items.filter((i) => i.list_id === id).map((i) => ({ ...i })) }; },
  createShoppingList: async (b) => { note('POST list', b); failing('POST list'); const l = { id: server.next++, name: b.name, shared: b.shared }; server.lists.push(l); return { ...l }; },
  addShoppingItem: async (id, b) => {
    note('POST item', id, b); failing('POST item'); listOf(id);
    const same = server.items.find((i) => i.list_id === id && !i.ticked && i.name.toLowerCase() === b.name.toLowerCase());
    if (same) { same.amount = [same.amount, b.amount].filter(Boolean).join(' + '); return { item: { ...same }, merged: true }; }
    const item = { id: server.next++, list_id: id, name: b.name, amount: b.amount || '', ticked: false };
    server.items.push(item);
    return { item: { ...item }, merged: false };
  },
  changeShoppingItem: async (id, itemId, b) => {
    note('PATCH item', id, itemId, b); const i = server.items.find((x) => x.id === itemId && x.list_id === id); if (!i) throw notFound(); Object.assign(i, b); return { ...i };
  },
  deleteShoppingItem: async (id, itemId) => {
    note('DELETE item', id, itemId); const n = server.items.length; server.items = server.items.filter((x) => !(x.id === itemId && x.list_id === id)); if (n === server.items.length) throw notFound(); return null;
  },
  deleteShoppingList: async (id) => { note('DELETE list', id); listOf(id); server.lists = server.lists.filter((l) => l.id !== id); server.items = server.items.filter((i) => i.list_id !== id); return null; },
};
const KH = {
  h, clear, toastError: () => {}, toast: (msg) => { server.toasts.push(msg); }, state: { view: 'ask' }, flags: { MOCK: false },
  confirm: { inline: (host, trigger, opts) => { server.asked.push(opts); } },
  $: (sel) => elements[sel.slice(1)] || null,
  router: { register: () => {}, show: () => {} },
  views: { shopping: { load: () => { server.reloads += 1; } } },
  api: {},
  ai: {
    status: async () => ({ features: { chat: true }, trust: { setting: 'ask', allowed: false, effective: 'ask' } }),
    withConsent: async (purpose, run) => run(),
    api: { chat: async (body) => { server.chats.push(body); return server.answers.shift(); }, ...api },
    cardEl: () => h('div', {}), refreshDayCaches: () => {},
  },
};
const elements = {};
for (const id of ['ask-thread', 'ask-input', 'ask-send', 'ask-new', 'ask-intro', 'ask-demo', 'ask-composer', 'ask-note', 'ask-live']) elements[id] = new El(id.includes('input') ? 'textarea' : 'div');
elements['ask-undo-all'] = new El('button');
new El('div').append(elements['ask-undo-all']); // the header's row of buttons
const context = vm.createContext({
  window: { KH, crypto: globalThis.crypto }, document: { createTextNode: (t) => new Text(String(t)), contains: () => true },
  console, setTimeout, clearTimeout, Promise, Date, Math, Number, String, Object, Array, Uint8Array,
});
vm.runInContext(source, context, { filename: 'ask.js' });
const Ask = KH.views.ask;

// ---- helpers ---------------------------------------------------------------
const HOME = { id: 1, name: 'Home', shared: true };
const COSTCO = { id: 2, name: 'Costco run', shared: false };
const listCard = (extra = {}) => ({ tool: 'add_to_list', list_id: 2, new_list: null, lists: [HOME, COSTCO],
  items: [{ name: 'Milk', amount: '1 gallon' }, { name: 'Eggs', amount: '12' }, { name: 'Bananas', amount: '' }], ...extra });
const answerWith = (card) => ({
  feature: 'chat', kind: 'confirm_save', text: 'Nothing is on the list yet. Check the items, then press Add, or Cancel.', cards: [], numbers: [], notes: [],
  label: null, provider: null, ai_called: true, model_calls: 1, tool_calls: 1, prompt_version: 'x', audit_id: 1, trust: 'ask', pending_save: card, saved: [], questions: [],
});
const settle = () => new Promise((r) => setTimeout(r, 0));
async function say(message, card) {
  server.answers.push(answerWith(card));
  elements['ask-input'].value = message;
  await Ask.send();
  await settle(); await settle();
  const bubbles = elements['ask-thread'].children;
  return bubbles[bubbles.length - 1];
}
const card = (bubble) => sections(bubble).find((s) => /ask-list/.test(s.attrs.class || ''));
const lines = (root) => find(root, (e) => e.tag === 'p' || e.tag === 'h3').map(text);
const buttons = (root) => find(root, (e) => e.tag === 'button').map((b) => ({ label: text(b), disabled: b.disabled }));
const inputs = (root) => find(root, (e) => e.tag === 'input');
const select = (root) => find(root, (e) => e.tag === 'select')[0];
const options = (root) => select(root).children.map((o) => ({ value: o.attrs.value, label: text(o) }));
const take = () => { const calls = server.calls; server.calls = []; return calls; };
const items = () => server.items.map((i) => [i.list_id, i.name, i.amount]);

const out = {};

// 1. the list Ask heard: the card, nothing written; untick Bananas, change Eggs; Add; Undo removes exactly those rows
resetServer([HOME, COSTCO], [{ id: 50, list_id: 1, name: 'Bread', amount: '', ticked: false }]);
let bubble = await say('put milk eggs and bananas on the costco list', listCard());
out.pending = { lines: lines(card(bubble)), buttons: buttons(card(bubble)), options: options(card(bubble)), picked: select(card(bubble)).value, calls: take() };
const boxes = inputs(card(bubble));
boxes[6].checked = false; // Bananas
boxes[5].value = '18'; // Eggs amount
await buttonNamed(card(bubble), 'Add').click(); await settle();
out.added = { calls: take(), items: items(), lines: lines(bubble), buttons: buttons(bubble), reloads: server.reloads };
await buttonNamed(bubble, 'Undo').click(); await settle();
out.undone = { calls: take(), items: items(), lines: lines(bubble), lists: server.lists.map((l) => l.id) };

// 2. a row already on the list is merged; Undo puts its amount back as it was
resetServer([HOME, COSTCO], [{ id: 60, list_id: 2, name: 'milk', amount: '1 quart', ticked: false }]);
bubble = await say('milk on costco', listCard({ items: [{ name: 'Milk', amount: '1 gallon' }] }));
take();
await buttonNamed(card(bubble), 'Add').click(); await settle();
out.merged = { items: items(), lines: lines(bubble) };
await buttonNamed(bubble, 'Undo').click(); await settle();
out.merged_undone = { calls: take(), items: items() };

// 3. a list that does not exist: "New list: Lake trip" is picked; Add makes it Just me; Undo removes it again when empty
resetServer([HOME]);
bubble = await say('make a lake trip list with chips', listCard({ list_id: null, new_list: 'Lake trip', lists: [HOME], items: [{ name: 'Chips', amount: '' }] }));
out.new_pending = { options: options(card(bubble)), picked: select(card(bubble)).value };
take();
await buttonNamed(card(bubble), 'Add').click(); await settle();
out.new_added = { calls: take(), lists: JSON.parse(JSON.stringify(server.lists)), items: items(), lines: lines(bubble) };
await buttonNamed(bubble, 'Undo').click(); await settle();
out.new_undone = { calls: take(), lists: server.lists.map((l) => l.id), items: items() };

// 4. the iPhone: the server's id is dropped and the list is found by its name among the phone's own lists
resetServer([{ id: 7, name: 'costco run', shared: false }]);
bubble = await say('milk on costco', listCard({ list_id: null, lists: [], list_name: 'Costco run' }));
out.phone = { options: options(card(bubble)), picked: select(card(bubble)).value };

// 5. Cancel writes nothing; nothing ticked is refused on the page
resetServer([HOME, COSTCO]);
bubble = await say('milk', listCard());
for (const b of inputs(card(bubble)).filter((e) => e.attrs.type === 'checkbox')) b.checked = false;
take();
await buttonNamed(card(bubble), 'Add').click();
out.none_ticked = { calls: take(), lines: lines(card(bubble)) };
await buttonNamed(card(bubble), 'Cancel').click();
out.cancelled = { calls: take(), items: items(), lines: lines(bubble) };

// 6. the server refuses the first item (the list is full): the card stays and the buttons come back
resetServer([HOME, COSTCO]);
server.fail = { on: 'POST item', status: 409, message: 'A list holds at most 500 items. Clear the checked ones first.', after: 0 };
bubble = await say('milk', listCard());
take();
await buttonNamed(card(bubble), 'Add').click(); await settle();
out.refused = { lines: lines(card(bubble)), buttons: buttons(card(bubble)), items: items() };

// 7. Undo AI work covers list adds too
Ask.newConversation();
resetServer([HOME, COSTCO]);
server.asked = [];
bubble = await say('milk', listCard({ items: [{ name: 'Milk', amount: '' }] }));
await buttonNamed(card(bubble), 'Add').click(); await settle();
take();
await elements['ask-undo-all'].click();
await server.asked[0].onConfirm();
out.undo_all = { calls: take(), items: items() };

// what the model reads about the card on the next turn
server.answers.push({ ...answerWith(null), kind: 'answer', text: 'Okay.', pending_save: null });
elements['ask-input'].value = 'thanks';
await Ask.send();
out.thread = server.chats[server.chats.length - 1].messages.map((m) => `${m.role}: ${m.text}`);

console.log(JSON.stringify(out));
