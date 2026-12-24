/* Kidney Diet Log — one Ask message answered on this device, with no server (design note 58): the twin of app/ai/routes.py chat.

   js/mock/ai.js decides which AI may be asked (the person's own AI, then Apple's on-device model) and hands each one here as
   { kind, provider, send }. This file runs the message in the server's order: the app's own rules first, for a low or an emergency,
   with no AI; then the loop of js/engine/askjudge.js, whose tools and cards are js/mock/ask_here.js. Every answer passes the same
   checks for doses and numbers, whichever AI wrote it. Nothing is saved and nothing about a prompt or a reply is kept.

   The two forms:
   * Full, for the person's own AI: the server's step protocol. The app sends the rules, the tools and the conversation
     (ios/.../OwnAI.swift); a reply that is not the asked JSON gets one chance to be put right, as on the server.
   * Short, for Apple's on-device model, which reads about 4,096 tokens in all: one block of data with the last few messages and
     what was looked up, cut to fit, and a flat answer that fromShort turns into the same step.

   No DOM. Exposes KH.mock.askRun = { checkBody, rules, run, fromShort, shortResult }. */
(() => {
  'use strict';
  const KH = window.KH;
  const M = KH.mock;
  const A = KH.askJudge;
  const J = KH.aiJudge;
  const T = KH.textclean;
  const { isDict, fail } = M;

  const REQUEST_ID = /^[A-Za-z0-9_-]+$/;
  const REPAIR_REPLY_CHARS = 4000; // app/ai/client.py: how much of a bad reply goes back
  const REPAIR_SUMMARY_CHARS = 300;
  // The conversation sent to the person's own AI, in characters. A company's AI has room for the app's largest request
  // (OwnAI.swift maxText, with room for a repair). A model at home often has a window of 16,000 tokens, and the rules and tools take about 5,000 of them.
  const FULL_CHARS = { cloud: 55000, local: 24000 };
  // Apple's model: the data block, one result in it, and how much of the conversation (ios/.../OnDeviceAI.swift maxTextChars).
  const SHORT_CHARS = 5000;
  const SHORT_RESULT_CHARS = 1800;
  const SHORT_MESSAGES = 5;
  const SHORT_REPLY_CHARS = 300;
  const ERROR_TEXT = { schema: 'The AI answer could not be used.' }; // app/ai/routes.py ERROR_TEXT
  const WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  const FAILED = 'The AI request failed.';

  // app/ai/routes.py ChatBody
  function checkBody(body) {
    const c = new M.Check(body);
    for (const k of Object.keys(body)) if (!['messages', 'request_id', 'trust'].includes(k)) c.err(k, 'Extra inputs are not permitted');
    c.models('messages', (m) => {
      m.choice('role', ['user', 'assistant'], { required: true });
      m.str('text', { required: true, max: A.MAX_MESSAGE_CHARS, nullable: false });
    }, { minLength: 1 });
    const messages = c.out.messages || [];
    if (messages.length > A.MAX_MESSAGES) c.err('messages', `List should have at most ${A.MAX_MESSAGES} items after validation, not ${messages.length}`);
    if (messages.length && messages[messages.length - 1].role !== 'user') c.err('messages', 'Value error, the last message must be from the person');
    c.str('request_id', { min: 8, max: 48 });
    if (typeof c.out.request_id === 'string' && !REQUEST_ID.test(c.out.request_id)) c.err('request_id', 'String should match pattern \'^[A-Za-z0-9_-]+$\'');
    c.choice('trust', ['ask', 'conversation'], { nullable: true });
    return c.done();
  }

  // app/ai/routes.py _chat_answer. `provider` null: the app's own rules answered.
  function view(kind, text, provider, rest = {}) {
    return { feature: 'chat', kind, text, cards: [], numbers: [], notes: [],
      label: provider ? { source: 'ai', provider_label: provider.label, model: provider.model, checked: true, notice: A.fill(A.TEXT.NOTICE, provider) }
        : { source: 'app', checked: true, notice: 'From the app\'s own rules. The AI was not asked.' },
      provider, ai_called: !!provider, model_calls: 0, tool_calls: 0, prompt_version: J.PROMPT_VERSION, audit_id: null,
      trust: 'ask', pending_save: null, saved: [], questions: [], web_recipes: [], ...rest };
  }

  // The rules first, on every message and before any AI is looked for: Treating a low, or Get help now. Null: neither.
  function rules(api, text) {
    const found = A.safetyOutcome(text, api._guidancePrefs().hypo_dose_g);
    return found && view(found.kind, found.text, null, { cards: found.cards, trust: null });
  }

  // ---------------------------------------------------------------------------
  // The full form
  // ---------------------------------------------------------------------------
  const size = (messages) => messages.reduce((n, m) => n + m.content.length, 0);
  // One model call: { step }, or { status, error } as app/ai/client.py complete_json gives it.
  function fullStep(send) {
    return async (messages, index) => {
      let asked = messages;
      for (let attempt = 0; ; attempt += 1) {
        const got = await send({ messages: asked }, index); // eslint-disable-line no-await-in-loop
        if (got.refused) return { status: 'refused', error: 'refused' };
        if (got.error) return { status: 'error', error: got.error };
        const data = J.extractJson(got.content);
        const step = data === null ? { error: 'the reply was not a JSON object' } : A.checkStep(data);
        if (!step.error) return { step };
        if (attempt) return { status: 'invalid', error: 'schema' };
        asked = [...messages, { role: 'assistant', content: T.cpSlice(String(got.content || ''), 0, REPAIR_REPLY_CHARS) || '(empty)' },
          { role: 'user', content: A.fill(A.PROMPT.REPAIR_TEXT, { summary: T.cpSlice(step.error, 0, REPAIR_SUMMARY_CHARS) }) }];
      }
    };
  }

  // ---------------------------------------------------------------------------
  // The short form
  // ---------------------------------------------------------------------------
  // One nutrient of get_today or check_meal, down to its figures (askjudge.js checks a number against the whole result).
  const isNutrient = (v) => isDict(v) && isDict(v.eaten) && 'unit' in v;
  function shortNutrient(v) {
    const vs = v.eaten_and_planned_vs_target || v.eaten_vs_target || {};
    const target = v.target || {};
    return { unit: v.unit, eaten: v.eaten.value, planned: (v.planned || {}).value, max: target.max, min: target.min, left: vs.left, over_by: vs.over_by };
  }
  const LEFT_OUT = new Set(['source', 'reminder', 'note', 'units', 'alternatives', 'brand', 'how_matched', 'category', 'saved']);
  function prune(value, rows, depth) {
    if (Array.isArray(value)) {
      if (!depth) return undefined;
      const kept = value.slice(0, rows).map((v) => prune(v, rows, depth - 1)).filter((v) => v !== undefined);
      return kept.length < value.length ? [...kept, 'more, not shown here'] : kept;
    }
    if (isNutrient(value)) return prune(shortNutrient(value), rows, 1);
    if (!isDict(value)) return typeof value === 'string' ? T.cpSlice(value, 0, 120) : value;
    if (!depth) return undefined;
    const nutrients = Object.keys(value).some((k) => A.SHOWN_NUTRIENTS.includes(k));
    const out = {};
    for (const [k, v] of Object.entries(value)) {
      if (v === undefined || LEFT_OUT.has(k) || (nutrients && KH.rules.NUT[k] && !A.SHOWN_NUTRIENTS.includes(k))) continue;
      if (v === null && !nutrients && !KH.rules.NUT[k]) continue; // a null figure stays: it says "not known"
      const kept = prune(v, rows, depth - 1);
      if (kept !== undefined) out[k] = kept;
    }
    return out;
  }
  // A tool's result cut to `limit` characters by leaving whole parts out, never by cutting through a figure.
  function shortResult(result, limit = SHORT_RESULT_CHARS) {
    for (const [rows, depth] of [[6, 9], [4, 9], [3, 7], [2, 6], [2, 5], [1, 5], [1, 4], [1, 3], [1, 2]]) {
      const out = prune(result, rows, depth);
      if (J.dataPayload(out).length <= limit) return out;
    }
    return { cut: 'This result was too long to show here.' };
  }
  function shortData(history, person, found, left) {
    const today = KH.util.todayStr();
    const tastes = Object.fromEntries(['likes', 'less_often', 'not_for_me', 'preferences'].map((k) => [k, person[k]])
      .filter(([, v]) => (Array.isArray(v) ? v.length : v)));
    const say = history.map((m, i) => ({ from: m.role === 'user' ? 'person' : 'you',
      text: i === history.length - 1 ? m.content : T.cpSlice(m.content, 0, SHORT_REPLY_CHARS) })).slice(-SHORT_MESSAGES);
    let results = found.map((f) => ({ tool: f.tool, ...(f.result ? { result: shortResult(f.result) } : { error: f.error }) })).slice(-3);
    for (;;) {
      const text = J.dataPayload({ today: { date: today, weekday: WEEKDAYS[new Date(`${today}T12:00:00Z`).getUTCDay()], yesterday: KH.util.addDays(today, -1) },
        ...(Object.keys(tastes).length ? { person: tastes } : {}), conversation: say, results, calls_left: left });
      if (text.length <= SHORT_CHARS) return text;
      if (say.length > 1) say.shift();
      else if (results.length > 1) results = results.slice(1);
      else if (Object.keys(tastes).length) for (const k of Object.keys(tastes)) delete tastes[k];
      else return text; // one message of 2,000 characters and one result: always inside the app's own cap
    }
  }

  const BLANK = /^(null|none|n\/a|nil|unknown)?$/i;
  const DAY_WORDS = { today: 0, tomorrow: 1, yesterday: -1 };
  // The short form's flat answer (OnDeviceAI.swift AskReply) as a step of the full form: { call } | { answer } | { error }.
  function fromShort(raw) {
    if (!isDict(raw) || typeof raw.step !== 'string') return { error: 'the reply was not a step' };
    if (raw.step === 'answer') return A.checkStep({ answer: typeof raw.answer === 'string' ? raw.answer : '' });
    const str = (k, from = raw) => (typeof from[k] === 'string' && !BLANK.test(from[k].trim()) ? from[k].trim() : undefined);
    const num = (k, from = raw) => (typeof from[k] === 'number' && Number.isFinite(from[k]) && from[k] > 0 ? from[k] : undefined);
    const date = str('date') && str('date').toLowerCase() in DAY_WORDS ? KH.util.addDays(KH.util.todayStr(), DAY_WORDS[str('date').toLowerCase()]) : str('date');
    const foods = (Array.isArray(raw.foods) ? raw.foods : []).filter((f) => isDict(f) && str('name', f))
      .map((f) => ({ food: str('name', f), amount: num('amount', f), unit: num('amount', f) ? str('unit', f) : undefined }));
    const first = foods[0] || {};
    const same = (a, b) => String(a).toLowerCase() === String(b).toLowerCase();
    const make = {
      get_today: () => ({ date }),
      search_foods: () => ({ query: str('query') || first.food }),
      check_meal: () => ({ items: foods, meal: str('meal'), date }),
      find_meals: () => ({ meal: str('meal'), taste: str('taste'), date }),
      get_pantry: () => ({}),
      plan_days: () => ({ days: num('days'), start: date }),
      log_food: () => ({ items: foods, meal: str('meal'), date, status: str('status') }),
      save_recipe: () => ({ name: str('name'), ingredients: foods, servings: num('servings') }),
      add_idea: () => ({ idea: str('id'), name: str('name'), meal: str('meal'), date, status: str('status') }),
      add_plan: () => ({ plan: str('id') }),
      add_to_list: () => ({ list: str('name'), items: foods.map((f) => ({ name: f.food, amount: f.amount ? [f.amount, f.unit].filter(Boolean).join(' ') : undefined })) }),
      change_entry: () => ({ entry: str('name'), date, meal: str('meal'), food: first.food && !same(first.food, str('name')) ? first.food : undefined,
        amount: first.amount, unit: first.unit }),
    }[raw.step];
    if (!make) return { error: 'the reply named no tool' };
    return A.checkStep({ call: { tool: raw.step, arguments: JSON.parse(JSON.stringify(make())) } }); // leaves out what is undefined
  }
  function shortStep(send, history, person, found) {
    return async (messages, index) => {
      const got = await send({ text: shortData(history, person, found, A.MAX_TOOL_CALLS - index) }, index);
      if (got.refused) return { status: 'refused', error: 'refused' };
      if (got.error) return { status: 'error', error: got.error };
      const step = fromShort(got.answer);
      return step.error ? { status: 'invalid', error: 'schema' } : { step };
    };
  }

  // ---------------------------------------------------------------------------
  // One message with one AI. ai: { kind: 'own' | 'iphone', local, provider: { id, label, model, host }, send(request, index) }. send
  // answers { content } or { answer }, { refused } or { error }; what it throws ends the message (js/mock/ai.js moves on from an AI
  // that could not be reached at its first call).
  // ---------------------------------------------------------------------------
  async function run(api, b, ai, person) {
    const all = A.historyMessages(b.messages);
    if (!all.length || all[all.length - 1].role !== 'user') fail(400, 'The last message is empty');
    const short = ai.kind === 'iphone';
    const fits = short ? () => true : (messages) => size(messages) <= FULL_CHARS[ai.local ? 'local' : 'cloud'];
    const history = A.fitHistory(all, fits);
    const newest = b.messages[b.messages.length - 1].text;
    const requestId = b.request_id || `ask-${KH.util.todayStr()}-${Math.random().toString(16).slice(2)}`; // the screen always sends one
    const found = []; // what was looked up for this message, for the short form
    const noted = (tool, got) => { found.push({ tool, result: got.result || null, error: got.error || null }); return got; };
    const out = await A.converse(history, {
      personTexts: b.messages.filter((m) => m.role === 'user').map((m) => m.text), newest, fits,
      complete: short ? shortStep(ai.send, history, person, found) : fullStep(ai.send),
      runTool: async (tool, args) => noted(tool, await M.askHere.runTool(api, tool, args)),
      propose: async (tool, args) => noted(tool, await M.askHere.propose(api, tool, args, requestId)),
    });
    const text = out.kind !== 'error' ? out.text : out.refused ? J.REFUSED_TEXT : ERROR_TEXT[out.error] || FAILED;
    return view(out.kind, text, ai.provider, { numbers: A.numbersView(out.runs), notes: out.notes, model_calls: out.model_calls,
      tool_calls: out.tool_calls, pending_save: out.pending, questions: out.pending ? [] : out.questions });
  }

  M.askRun = { checkBody, rules, run, fromShort, shortResult, SHORT_CHARS };
})();
