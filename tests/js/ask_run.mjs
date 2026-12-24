#!/usr/bin/env node
// Ask with no server (js/mock/ask_run.js and the chat route of js/mock/ai.js; design note 59). A stand-in for the app answers the
// bridge; `own` and `apple` are stand-ins for the two AIs, each a list of replies in turn or a function. tests/test_ask_run.py runs it.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadDemo } from './demo_loader.mjs';
import { createFakeIndexedDB } from './fake_idb.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const FOODS = readFileSync(join(ROOT, 'data', 'foods.json'), 'utf8');
const plain = (v) => JSON.parse(JSON.stringify(v));
const OPENAI = { ok: true, set: true, provider: 'openai', label: 'OpenAI', host: 'api.openai.com', model: 'gpt-6-luna', photos: false };
const HOME = { ok: true, set: true, provider: 'custom', label: 'Your own AI', host: '192.168.1.20:11434', model: 'qwen4', photos: false, local: true };
let checks = 0;
const same = (a, b, label) => { checks += 1; assert.deepEqual(plain(a), plain(b), label); };
const yes = (v, label) => { checks += 1; assert.ok(v, label); };
const fails = (promise, status, reason) => { checks += 1; return assert.rejects(promise, (e) => e.status === status && (!reason || (e.extra || {}).reason === reason)); };
const next = (list) => { const left = [...list]; return () => left.shift() ?? { error: 'offline' }; };

async function page({ own = null, apple = null, ownReplies = [], agree = true, optIn = true } = {}) {
  const KH = loadDemo({ navigator: { userAgent: 'node', onLine: true, storage: {} }, globals: { KDL_PREVIEW: true, KDL_DEVICE: true } });
  KH.mock.instance = new KH.mock.MockApi({ foodsData: JSON.parse(FOODS), seed: false });
  const api = KH.mock.instance;
  KH.mock.local._useIndexedDB(createFakeIndexedDB().page((v) => new KH.constructor.constructor('s', 'return JSON.parse(s)')(JSON.stringify(v))));
  await KH.mock.local.boot();
  const log = [];
  const ownNext = typeof ownReplies === 'function' ? ownReplies : next(ownReplies);
  const appleNext = typeof apple === 'function' ? apple : next(apple || []);
  const global = new KH.constructor.constructor('return globalThis')();
  global.webkit = { messageHandlers: { bridge: { postMessage: async (req) => {
    log.push(plain(req));
    if (req.kind === 'serverInfo') return { ok: true, paired: false };
    if (req.kind === 'ownAIStatus') return own || { ok: true, set: false };
    if (req.kind === 'ownAI') {
      const r = ownNext(req);
      return r.error ? { error: r.error, message: `provider: ${r.error}` } : { ok: true, content: typeof r === 'string' ? r : r.content || JSON.stringify(r), refusal: r.refusal || null };
    }
    if (req.kind === 'aiStatus') return { ok: true, available: !!apple, reason: apple ? null : 'not_eligible' };
    if (req.kind === 'ai') { const r = appleNext(req); return r.error ? r : { ok: true, answer: r }; }
    if (req.kind === 'services') return { ok: true, usda: false, off: false, scan: false };
    return { error: 'bad_request' };
  } } } };
  if (optIn) await api.request('PATCH', '/api/me/ai', { opt_in: true });
  if (agree && own) await api.request('POST', '/api/ai/consent', { provider_id: -1, purpose: 'chat', skip_preview: true });
  await api.request('PUT', '/api/profile', { name: 'Robin Quillfeather', birth_month: '1971-03', diabetes: 'type1', targets: { potassium_mg: 2000 } });
  const say = (text, q = '', before = []) => api.request('POST', `/api/ai/chat${q}`, { messages: [...before, { role: 'user', text }], request_id: 'ask-0123456789' });
  return { KH, api, say, sent: (kind) => log.filter((r) => r.kind === kind) };
}
const call = (tool, args = {}) => ({ call: { tool, arguments: args } });
const answer = (text) => ({ answer: text });

// 1. The person's own key: a tool on this device's own log, then a checked answer.
{
  const p = await page({ own: OPENAI, ownReplies: [call('check_meal', { items: [{ food: 'apple' }] }), answer('One apple has 195 mg of potassium.')] });
  const got = await p.say('How much potassium is in an apple?');
  same([got.kind, got.text, got.model_calls, got.tool_calls, got.trust, got.provider.label], ['answer', 'One apple has 195 mg of potassium.', 2, 1, 'ask', 'OpenAI (your own key)']);
  yes(/every number checked by the app/.test(got.label.notice) && got.numbers.length, 'the app\'s own numbers are under the answer');
  const [first, second] = p.sent('ownAI');
  same(Object.keys(first).sort(), ['condition', 'date', 'kind', 'messages', 'person', 'task']);
  same([first.task, first.messages], ['chat', [{ role: 'user', content: 'How much potassium is in an apple?' }]]);
  yes(!/Robin|1971/.test(JSON.stringify([first, second])), 'no name and no birth month');
  same(second.messages.map((m) => m.role), ['user', 'assistant', 'user']);
  yes(/^RESULT of check_meal\./.test(second.messages[2].content));
  const me = await p.api.request('GET', '/api/me/ai');
  same([me.phone.ask, me.phone.ask_server, me.phone.where.chat], [null, 'not_paired', 'own']);
  const st = await p.api.request('GET', '/api/ai/status');
  same([st.features.chat, st.routes.chat.available, st.trust.effective], [true, true, 'ask']);
}
// 2. The checks: a dose, a number nobody gave, a reply that is not the asked JSON (one chance), a refusal, no end.
{
  const one = async (...ownReplies) => (await page({ own: OPENAI, ownReplies })).say('What about lunch?');
  same((await one(answer('Take 4 units of insulin.'))).kind, 'withheld');
  const number = await one(answer('That has 321 mg of potassium.'));
  yes(number.kind === 'withheld' && !/321/.test(number.text));
  same((await one({ content: 'Sure!' }, answer('Have an apple.'))).text, 'Have an apple.');
  same((await one({ content: 'Sure!' }, { content: 'Hello' })).text, 'The AI answer could not be used.');
  same((await one({ refusal: 'no' })).kind, 'error');
  const loop = await (await page({ own: OPENAI, ownReplies: () => call('get_today') })).say('And today?');
  same([loop.kind, loop.model_calls, loop.tool_calls], ['unfinished', 7, 6]);
}
// 3. A low or an emergency: the app's own rules, with no AI at all, AI off, or any AI ticked. Nothing is sent.
for (const opts of [{}, { own: OPENAI }, { apple: [], optIn: false }]) {
  const p = await page(opts);
  const low = await p.say('My sugar is 50, what should I eat?');
  same([low.kind, low.ai_called, low.provider, low.label.source], ['treat_low', false, null, 'app']);
  yes(low.cards.length);
  same((await p.say('I have chest pain')).kind, 'get_help_now');
  same([p.sent('ownAI').length, p.sent('ai').length], [0, 0]);
}
// 4. Saving is always a card, and only the card's own Save writes.
{
  const p = await page({ own: OPENAI, ownReplies: [call('log_food', { items: [{ food: 'apple' }], meal: 'snack' })] });
  const got = await p.say('Log an apple as a snack');
  same([got.kind, got.pending_save.tool, got.saved], ['confirm_save', 'log_food', []]);
  const day = () => p.api.request('GET', `/api/log?date=${got.pending_save.date}`);
  same((await day()).entries.length, 0);
  await p.api.request('POST', '/api/log/batch', got.pending_save.payload);
  await p.api.request('POST', '/api/log/batch', got.pending_save.payload);
  same((await day()).entries.length, 1, 'pressed twice, saved once');
}
// 5. Name and birth month: the person's own AI is not asked; Apple's model, on the device, is.
{
  const p = await page({ own: OPENAI, apple: [{ step: 'answer', answer: 'Hello.' }] });
  same((await p.say('I am Robin, what should I eat?')).provider.host, 'this iPhone');
  same(p.sent('ownAI').length, 0);
  const alone = await page({ own: OPENAI });
  await fails(alone.say('I was born in March 1971'), 503, 'identity');
  same(alone.sent('ownAI').length, 0);
  // found in the log at a later step: that request is not sent
  const later = await page({ own: OPENAI, ownReplies: [call('search_foods', { query: 'Quillfeather soup' }), answer('x')] });
  await later.api.request('POST', '/api/foods', { name: 'Quillfeather soup', category: 'Mixed', serving_desc: '1 cup', serving_g: 240, nutrients: { potassium_mg: 100 } });
  await fails(later.say('Find my soup'), 503, 'identity');
  same(later.sent('ownAI').length, 1);
}
// 6. Agreeing first; "What will be sent?" before that; the consent is for this provider and purpose.
{
  const p = await page({ own: HOME, agree: false, ownReplies: [answer('Hello.')] });
  await assert.rejects(p.say('Hi'), (e) => e.status === 409 && e.extra.consent.purpose === 'chat' && e.extra.consent.host === '192.168.1.20:11434'
    && e.extra.consent.local === true && /Goes to the server you entered/.test(e.extra.consent.policy));
  const dry = await p.say('Hi', '?dry_run=true');
  same([dry.dry_run, dry.host, dry.body.task, p.sent('ownAI').length], [true, HOME.host, 'chat', 0]);
  await p.api.request('POST', '/api/ai/consent', { provider_id: -1, purpose: 'chat', skip_preview: true });
  same((await p.say('Hi')).provider.label, 'Your own AI');
}
// 7. The ticks on the Ask screen, and moving on only before the first answer.
{
  const p = await page({ own: OPENAI, apple: () => ({ step: 'answer', answer: 'From here.' }), ownReplies: () => ({ error: 'offline' }) });
  same((await p.say('Hi')).text, 'From here.');
  same(p.sent('ownAI').length, 1);
  same((await p.say('Hi', '?only=device')).text, 'From here.');
  same(p.sent('ownAI').length, 1, 'only This device ticked: the own AI is not asked');
  await fails(p.say('Hi', '?only=own'), 503, 'own_unreachable');
  await fails(p.say('Hi', '?only=local'), 503, 'not_available');
  await fails(p.say('Hi', '?only=robot'), 400);
  const late = await page({ own: OPENAI, apple: () => ({ step: 'answer', answer: 'x' }), ownReplies: [call('get_today')] });
  await fails(late.say('Hi'), 503, 'own_unreachable');
  same(late.sent('ai').length, 0);
  await p.api.request('PUT', '/api/device/ai-choice', { device_only: true });
  same((await p.say('Hi')).text, 'From here.');
  same(p.sent('ownAI').length, 2);
  await fails((await page()).say('Hi'), 503, 'not_available');
  const off = await page({ own: OPENAI, optIn: false });
  await fails(off.say('Hi'), 503, 'not_opted_in');
  same((await off.api.request('GET', '/api/me/ai')).phone.ask, 'turn_on');
}
// 8. The body, as the server checks it.
{
  const p = await page({ own: OPENAI, ownReplies: () => answer('Hello.') });
  const post = (body) => p.api.request('POST', '/api/ai/chat', body);
  const user = { role: 'user', text: 'Hi' };
  for (const bad of [{}, { messages: [] }, { messages: [{ role: 'system', text: 'x' }] }, { messages: [user, { role: 'assistant', text: 'x' }] },
    { messages: Array(21).fill(user) }, { messages: [{ role: 'user', text: 'x'.repeat(2001) }] }, { messages: [user], request_id: 'short' },
    { messages: [user], request_id: 'has a space in it' }, { messages: [user], extra: 1 }, { messages: [user], trust: 'always' }]) {
    await fails(post(bad), 400); // eslint-disable-line no-await-in-loop
  }
  await fails(post({ messages: [{ role: 'user', text: ' ' }] }), 400);
  same(p.sent('ownAI').length, 0);
}
// 9. Apple's model: the short form, small enough for its window, with the same tools and checks.
{
  const step = (name, rest = {}) => ({ step: name, answer: null, query: '', foods: [], ...rest });
  const p = await page({ apple: [step('check_meal', { foods: [{ name: 'apple', amount: 2, unit: 'serving' }], meal: 'null' }), step('answer', { answer: 'Two apples have 390 mg of potassium.' })] });
  const long = Array.from({ length: 12 }, (_, i) => ({ role: i % 2 ? 'assistant' : 'user', text: `${i} ${'words and more '.repeat(100)}` }));
  const got = await p.say('And two apples?', '', long);
  same([got.kind, got.text, got.provider.host], ['answer', 'Two apples have 390 mg of potassium.', 'this iPhone']);
  const asked = p.sent('ai');
  yes(asked.every((r) => r.task === 'chat' && r.text.length <= 5000 && /type 1 diabetes/.test(r.condition)));
  const data = JSON.parse(asked[1].text);
  same([data.conversation[data.conversation.length - 1].text, data.results[0].tool, data.calls_left], ['And two apples?', 'check_meal', 5]);
  same((await (await page({ apple: [step('answer', { answer: 'Take 4 units of insulin.' })] })).say('Hi')).kind, 'withheld');
  same((await (await page({ apple: [{ error: 'refused' }] })).say('Hi')).kind, 'error');
  same((await (await page({ apple: [step('log_food', { foods: [{ name: 'apple' }], meal: 'snack', status: 'planned', date: 'tomorrow' })] })).say('Plan an apple')).pending_save.status, 'planned');

  const { fromShort, shortResult } = p.KH.mock.askRun;
  const today = p.KH.util.todayStr();
  const mapped = (raw) => plain(fromShort(raw).call.arguments);
  same(mapped(step('get_today', { date: 'yesterday' })), { date: p.KH.util.addDays(today, -1) });
  same(mapped(step('find_meals', { meal: 'dinner', taste: 'savory' })), { meal: 'dinner', taste: 'savory' });
  same(mapped(step('change_entry', { name: 'Apple', foods: [{ name: 'apple', amount: 2, unit: 'serving' }] })), { entry: 'Apple', amount: 2, unit: 'serving' });
  same(mapped(step('add_to_list', { name: '', foods: [{ name: 'milk', amount: 2, unit: 'l' }, { name: 'eggs' }] })), { items: [{ name: 'milk', amount: '2 l' }, { name: 'eggs' }] });
  same(mapped(step('save_recipe', { name: 'Soup', foods: [{ name: 'rice', amount: 100, unit: 'g' }], servings: 4 })), { name: 'Soup', ingredients: [{ food: 'rice', amount: 100, unit: 'g' }], servings: 4 });
  for (const bad of [null, {}, step('answer'), step('rm')]) yes(fromShort(bad).error);

  // Cut results keep every figure whole.
  await p.api.request('POST', '/api/log/batch', { entries: [{ date: today, meal: 'lunch', status: 'eaten', food_id: 1, servings: 1 }] });
  for (const [tool, args] of [['get_today', {}], ['plan_days', { days: 7 }], ['find_meals', { meal: 'dinner' }], ['search_foods', { query: 'rice' }], ['check_meal', { items: Array(8).fill({ food: 'apple' }) }]]) {
    const { result } = await p.KH.mock.askHere.runTool(p.api, tool, args); // eslint-disable-line no-await-in-loop
    const cut = shortResult(result);
    const numbers = (v, out = new Set()) => { if (typeof v === 'number') out.add(v); else if (v && typeof v === 'object') Object.values(v).forEach((x) => numbers(x, out)); return out; };
    const all = numbers(result);
    yes(JSON.stringify(cut).length <= 1800 && [...numbers(cut)].every((n) => all.has(n)), `${tool}: ${JSON.stringify(cut).slice(0, 300)}`);
    if (process.env.SHOW) console.log(tool, JSON.stringify(cut), '\n');
  }
}
console.log(`ask with no server: ${checks} checks passed`);
