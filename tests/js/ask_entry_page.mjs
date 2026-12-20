#!/usr/bin/env node
// Runs app/static/js/views/ask.js against a tiny fake page and a fake server, and prints what happened as JSON, so pytest
// (tests/test_ask_entry_ui.py) can check Ask's "change this entry" card and the day-long Undo AI work without a browser.
// The page stand-ins are the same as tests/js/ask_list_page.mjs.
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

// ---- the fake server: one log entry, PUT /api/log/{id} swaps its food or amount ----------------------------------------
const server = { entry: null, calls: [], answers: [], chats: [], asked: [], toasts: [], fail: null, next: 900 };
function resetServer() { Object.assign(server, { entry: { id: 5, food_id: 11, food_name: 'Orange chicken lighter', grams: 250 }, calls: [], fail: null }); }
const take = () => { const calls = server.calls; server.calls = []; return calls; };
const store = new Map();
const localStorage = { getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => { store.set(k, String(v)); }, removeItem: (k) => { store.delete(k); } };
const NAMES = { 11: 'Orange chicken lighter', 12: 'Orange chicken sauce', 900: 'USDA sauce' };
const api = {
  changeEntry: async (id, b) => {
    server.calls.push(['PUT entry', id, b]);
    if (server.fail) { const f = server.fail; server.fail = null; throw Object.assign(new Error(f), { status: 409, detail: f }); }
    if (!server.entry || server.entry.id !== id) throw Object.assign(new Error('not found'), { status: 404 });
    if (b.food_id != null) Object.assign(server.entry, { food_id: b.food_id, food_name: NAMES[b.food_id] });
    if (b.grams != null) server.entry.grams = b.grams;
    return { ...server.entry };
  },
  importUsda: async (fdcId) => { server.calls.push(['POST import', fdcId]); return { id: 900 }; },
};
let dayReloads = 0;
const KH = {
  h, clear, toastError: () => {}, toast: (msg) => { server.toasts.push(msg); }, state: { view: 'ask', me: { id: 3 } }, flags: { MOCK: false },
  confirm: { inline: (host, trigger, opts) => { server.asked.push(opts); } },
  $: (sel) => elements[sel.slice(1)] || null,
  router: { register: () => {}, show: () => {} },
  views: {}, api: {},
  ai: {
    status: async () => ({ features: { chat: true }, trust: { setting: 'ask', allowed: false, effective: 'ask' } }),
    withConsent: async (purpose, run) => run(),
    api: { chat: async (body) => { server.chats.push(body); return server.answers.shift(); }, ...api },
    cardEl: () => h('div', {}), refreshDayCaches: () => { dayReloads += 1; },
  },
};
const elements = {};
function page() {
  for (const id of ['ask-thread', 'ask-input', 'ask-send', 'ask-new', 'ask-intro', 'ask-demo', 'ask-composer', 'ask-note', 'ask-live']) elements[id] = new El(id.includes('input') ? 'textarea' : 'div');
  elements['ask-undo-all'] = new El('button');
  new El('div').append(elements['ask-undo-all']);
  const context = vm.createContext({
    window: { KH, crypto: globalThis.crypto }, document: { createTextNode: (t) => new Text(String(t)), contains: () => true },
    console, setTimeout, clearTimeout, Promise, Date, Math, Number, String, Object, Array, Uint8Array, JSON, localStorage,
  });
  vm.runInContext(source, context, { filename: 'ask.js' });
  return KH.views.ask;
}
let Ask = page();

const NUMBERS = [{ title: 'Before', rows: [{ key: 'calories_kcal', label: 'Calories', value: 500, unit: 'kcal' }] },
  { title: 'After', rows: [{ key: 'calories_kcal', label: 'Calories', value: 375, unit: 'kcal' }] }];
const entryCard = (extra = {}) => ({ tool: 'change_entry', entry_id: 5, date: '2026-12-18', meal: 'dinner', status: 'eaten',
  before: { name: 'Orange chicken lighter', brand: null, servings: 2.5, grams: 250 },
  after: { name: 'Orange chicken sauce', brand: null, servings: 2.5, grams: 250, food_id: 12, fdc_id: null, new_food: false },
  imports: [], numbers: NUMBERS, payload: { food_id: 12, grams: 250 }, undo_payload: { food_id: 11, grams: 250 }, ...extra });
const answerWith = (card) => ({
  feature: 'chat', kind: 'confirm_save', text: 'Nothing is changed yet.', cards: [], numbers: [], notes: [], label: null, provider: null,
  ai_called: true, model_calls: 1, tool_calls: 1, prompt_version: 'x', audit_id: 1, trust: 'ask', pending_save: card, saved: [], questions: [],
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
const card = (bubble) => sections(bubble).find((s) => /ask-entry/.test(s.attrs.class || ''));
const lines = (root) => find(root, (e) => e.tag === 'p' || e.tag === 'h3' || e.tag === 'li').map(text);
const out = {};

// 1. the card shows before and after and changes nothing; Change sends the new food; Undo sends the old one back
resetServer();
Ask.newConversation();
out.button_at_start = { hidden: elements['ask-undo-all'].hidden, disabled: elements['ask-undo-all'].disabled };
let bubble = await say("change yesterday's lighter orange chicken to orange chicken sauce", entryCard());
out.pending = { lines: lines(card(bubble)), calls: take() };
await buttonNamed(card(bubble), 'Change').click(); await settle();
out.changed = { calls: take(), entry: { ...server.entry }, lines: lines(bubble), reloads: dayReloads,
  kept: JSON.parse(store.get('kh.ask.work.3') || 'null'), undo_all_disabled: elements['ask-undo-all'].disabled };
await buttonNamed(bubble, 'Undo').click(); await settle();
out.undone = { calls: take(), entry: { ...server.entry }, lines: lines(bubble), kept: store.has('kh.ask.work.3'),
  undo_all_disabled: elements['ask-undo-all'].disabled };

// 2. a USDA food is added first and its new id is sent
resetServer();
bubble = await say('make it the usda sauce', entryCard({ after: { name: 'USDA sauce', brand: null, servings: 1, grams: 250, food_id: null, fdc_id: 77, new_food: true },
  imports: [77], payload: { grams: 250 } }));
await buttonNamed(card(bubble), 'Change').click(); await settle();
out.usda = { calls: take(), entry: { ...server.entry } };

// 3. a refusal keeps the card and its buttons; Cancel changes nothing
resetServer();
server.fail = 'This entry was changed on another device';
bubble = await say('swap it', entryCard());
await buttonNamed(card(bubble), 'Change').click(); await settle();
out.refused = { lines: lines(card(bubble)), entry: { ...server.entry } };
await buttonNamed(card(bubble), 'Cancel').click();
out.cancelled = { calls: take(), lines: lines(bubble), entry: { ...server.entry } };

// 4. the day's saves outlive the page: a fresh page (after leaving Ask or a reload) still has Undo AI work for them
resetServer();
bubble = await say('swap it', entryCard());
await buttonNamed(card(bubble), 'Change').click(); await settle();
take();
Ask = page();
Ask.newConversation();
out.reloaded = { disabled: elements['ask-undo-all'].disabled, hidden: elements['ask-undo-all'].hidden };
server.asked = [];
await elements['ask-undo-all'].click();
out.reloaded_question = server.asked.map((a) => a.message);
await server.asked[0].onConfirm();
out.reloaded_undone = { calls: take(), entry: { ...server.entry }, kept: store.has('kh.ask.work.3'), disabled: elements['ask-undo-all'].disabled };

// 5. yesterday's saves are not kept
store.set('kh.ask.work.3', JSON.stringify({ day: '2000-01-01', records: [{ kind: 'entry', data: { entry_id: 5, body: { food_id: 11 } } }] }));
Ask = page();
Ask.newConversation();
out.old_day = { disabled: elements['ask-undo-all'].disabled, kept: store.has('kh.ask.work.3') };

console.log(JSON.stringify(out));
