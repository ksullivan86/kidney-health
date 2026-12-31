/* Kidney Diet Log — optional AI (KH.ai; ARCHITECTURE.md "M2 API: AI and photos", docs/ai.md).

   * Settings → AI features (fills the #set-ai-slot that js/views/settings.js leaves for M2): the person's
     opt-in, provider choice, own provider and write-only key, age band and sex, preferences, consents,
     AI activity; for admins the providers ("Test connection"), AI_PRIVATE_HOSTS and usage counts.
   * The consent sheet (provider, destination host, policy line, the exact request) and "What will be
     sent?" (the server's dry run: destination, headers without the key, body, photo size).
   * The Add view's AI buttons (#ai-add-slot): AI meal ideas, describe a meal, read a label, plate photo.
     Guidance can show AI ideas too: KH.ai.openIdeas({date, meal}) or KH.ai.mountIdeas(el, {date, meal}).
   * The Ask screen (js/views/ask.js) uses this file's consent flow (withConsent with purpose 'chat'), its API
     object (api.chat and the routes a saved card uses) and its alert cards (cardEl).
   * How much the person trusts the assistant to save (Settings → AI features, assistant step 2 part C): the choice
     (ask | conversation | always), and the warning sheet (confirmTrust) that comes before conversation or always.

   Rules: AI answers are rendered with textContent only (titles and sentences come from the server's
   templates; numbers from its rule check); nothing is logged or saved without a tap, and then through
   the ordinary /api/log/batch and /api/foods routes; photos are redrawn on the device as JPEG (≤ 1600 px,
   no EXIF) before they leave. Demo mode never calls a provider. In device mode (the iPhone app, design note 38 §5.6) describe a
   meal and a lab report's text run on Apple's on-device model through the in-page API, and Settings shows one switch. */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, $$, h, clear, request, toast, toastError, state, util, ui, sheets, confirm, rules } = KH;
  const { MOCK, PREVIEW } = KH.flags;
  const DEVICE = !!KH.flags.DEVICE; // the iPhone app with no server: Apple's on-device model answers through js/mock/ai.js
  const { NUTRIENTS, NUT, MEAL_LABEL, MEAL_KEYS, fmtNum } = rules;

  const PHOTO_EDGE = 1600; // note 02 R7: long edge on the device
  const PHOTO_QUALITY = 0.85;
  const STATUS_TTL_MS = 30000;
  const PURPOSE_TEXT = {
    text: 'your meal data (stage, targets, today\'s totals, candidate foods), the meal you describe, or the foods and amounts of a recipe (never its name, note, steps or link), or the ingredient lines of a recipe the app is not sure of, or the words of a web page you ask it to read a recipe from',
    photos: 'your photo (location and camera data removed)',
    chat: 'your messages in this conversation, and the app\'s own numbers the AI assistant looks up (your targets, today\'s totals, food names and nutrients)',
    voice: 'your voice recording (up to a minute)',
    labs: 'your photo of a lab report (location and camera data removed)',
  };
  // What the consent sheet adds under "Never sent", by purpose.
  const NEVER_SENT_TEXT = {
    chat: 'Never sent: your name, user name, e-mail, weight, height, exact age or notes. Each question can take several AI calls. '
      + 'AI never gives insulin doses or medicine advice, and the app checks every number in an answer before you see it.',
    voice: 'Nothing but the recording is sent: no name, user name, e-mail or account details. The words come back into the question box for you to read and edit; '
      + 'nothing goes to the AI until you press Send. The recording is not kept on this device or on the server.',
  };
  // The privacy filter (note 31): on for every AI that is not the local one, with no switch. The server does the filtering;
  // "What will be sent?" shows its result and this line says what it does.
  // The person's own AI key on the iPhone app (js/mock/ai.js): the phone has no privacy filter, so it sends only what the feature needs.
  const OWN_KEY_CONSENT_TEXT = (consent) => `${consent.custom ? 'This goes to the AI address you typed' : 'This goes with your own key'}. Only what this feature needs is sent. `
    + 'Lab reports, and anything with your name or date of birth, are never sent to it.';
  const PRIVACY_FILTER_TEXT = 'Before anything leaves, a privacy filter takes names, places, dates, phone numbers, e-mail addresses '
    + 'and record numbers out of the text and puts them back in the answer. It reads text only, not photos.';
  const FEATURE_TEXT = { next_meal: 'Meal ideas', parse_meal: 'Describe a meal', read_label: 'Read a label', plate: 'Plate photo', chat: 'AI assistant', voice: 'Voice',
    read_lab_report: 'Read a lab report', recipes: 'AI recipes' };
  const CONSENT_NAME = { text: 'Meal data', photos: 'Photos', chat: 'AI assistant conversations', voice: 'Voice recordings', labs: 'Lab report photos' };
  const CONSENT_STOP = { text: 'meal data', photos: 'photos', chat: 'your AI assistant conversations', voice: 'your voice recordings', labs: 'your lab report photos' };
  const CONFIDENCE_TEXT = { low: 'not sure', medium: 'fairly sure', high: 'sure' };
  // Why the rules left an AI idea out (app/guidance/ai_bridge.py, app/ai/guard.py reason codes).
  const DROP_TEXT = {
    not_a_candidate: 'a food the rules had not offered', quarters_out_of_range: 'an amount outside ¼ to 3 servings',
    portion_out_of_range: 'an amount outside ¼ to 3 servings', too_many_carbs: 'too much carbohydrate for this meal',
    hypo_treatment: 'a low treatment (kept for treating lows)', avoid_ckd: 'a food to avoid with kidney disease',
    high_portion_too_large: 'more than one serving of a food that is high in something', too_many_ideas: 'more than three ideas',
    too_many_items: 'more than five foods', duplicate: 'a repeat', too_many: 'more than the app shows', empty: 'no foods',
    malformed_idea: 'an answer the app could not check', malformed_item: 'an answer the app could not check',
    unexpected_field: 'an answer the app could not check', poor: 'a weak fit for this meal',
    too_many_recipes: 'more recipes than were asked for', too_few_items: 'fewer than two foods', malformed_recipe: 'an answer the app could not check',
    share_too_large: 'more than 3 servings of one food in each serving', not_for_me: 'a food you marked Not for me',
    excluded_category: 'a food from a group you do not want suggested',
    not_on_this_iphone: 'a food that is not on this iPhone yet', // design note 39: the server's AI named a food the phone does not have
  };
  // AI recipes (note 16 §8): the fixed lists the request offers.
  const DISHES = [['bowl', 'Bowl'], ['soup', 'Soup'], ['stew', 'Stew'], ['stir_fry', 'Stir-fry'], ['bake', 'Bake'], ['salad', 'Salad'],
    ['sandwich', 'Sandwich'], ['pasta', 'Pasta'], ['rice_dish', 'Rice dish'], ['egg_dish', 'Egg dish'], ['porridge', 'Oatmeal'],
    ['snack', 'Snack'], ['drink', 'Drink']];
  const MAKES = [1, 2, 4, 6];
  const RECIPE_KEYS = ['carbs_g', 'protein_g', 'potassium_mg', 'phosphorus_mg', 'sodium_mg', 'fluid_ml'];
  const UNIT_TEXT = { serving: ['serving', 'servings'], g: ['g', 'g'], ml: ['ml', 'ml'], cup: ['cup', 'cups'], tbsp: ['tbsp', 'tbsp'],
    tsp: ['tsp', 'tsp'], slice: ['slice', 'slices'], piece: ['piece', 'pieces'], oz: ['oz', 'oz'], fl_oz: ['fl oz', 'fl oz'] };
  const STATUS_TEXT = { ok: 'checked', dropped_all: 'no idea fitted', no_fit: 'nothing fitted', refused: 'declined by the AI', invalid: 'answer not usable',
    cached: 'reused (the same question within 10 minutes; no new AI call)' };
  function dropText(code) {
    const [kind, key] = String(code).split(':');
    const label = key && NUT[key] ? NUT[key].label.toLowerCase() : key;
    if (kind === 'would_exceed') return `too much ${label} for today`;
    if (kind === 'high_warning') return `high in ${label} while ${label} is not OK today`;
    if (kind === 'unknown') return `${label} not known for a food`;
    if (kind === 'text_policy') return 'text the app does not show';
    return DROP_TEXT[kind] || kind.replace(/_/g, ' ');
  }
  function statusText(raw) {
    if (STATUS_TEXT[raw]) return STATUS_TEXT[raw];
    return raw.startsWith('error:') ? `failed (${raw.slice(6).replace(/_/g, ' ')})` : raw;
  }
  let seq = 0;
  const uid = (p) => `${p}-${++seq}`;

  // ---------------------------------------------------------------------------
  // API
  // ---------------------------------------------------------------------------
  const api = {
    status: () => request('GET', '/api/ai/status'),
    me: () => request('GET', '/api/me/ai'),
    updateMe: (b) => request('PATCH', '/api/me/ai', b),
    setOwn: (b) => request('PUT', '/api/me/ai/provider', b),
    deleteOwn: () => request('DELETE', '/api/me/ai/provider'),
    probeOwn: () => request('POST', '/api/me/ai/probe'),
    routeChoice: (b) => request('PUT', '/api/me/ai/route-choice', b),
    consent: (b) => request('POST', '/api/ai/consent', b),
    withdraw: (id, purpose) => request('DELETE', `/api/ai/consent/${id}?` + util.qs({ purpose })),
    audit: (before) => request('GET', '/api/ai/audit?' + util.qs({ before, limit: 20 })),
    deleteAudit: () => request('DELETE', '/api/ai/audit'),
    nextMeal: (b, dry) => request('POST', `/api/ai/next-meal${pickQuery('meal_ideas', dry)}`, b),
    recipes: (b, dry) => request('POST', `/api/ai/recipes${pickQuery('recipes', dry)}`, b),
    readRecipe: (url, dry) => request('POST', `/api/ai/read-recipe${pickQuery('recipes', dry)}`, { url }, { noQueue: true }),
    recipeLines: (b, dry) => request('POST', `/api/ai/recipe-lines${pickQuery('recipes', dry)}`, b, { noQueue: true }),
    parseMeal: (b, dry) => request('POST', `/api/ai/parse-meal${pickQuery('describe', dry)}`, b),
    chat: (b, dry) => request('POST', `/api/ai/chat${pickQuery('chat', dry)}`, b),
    providers: () => request('GET', '/api/admin/ai-providers'),
    createProvider: (b) => request('POST', '/api/admin/ai-providers', b),
    updateProvider: (id, b) => request('PUT', `/api/admin/ai-providers/${id}`, b),
    deleteProvider: (id) => request('DELETE', `/api/admin/ai-providers/${id}`),
    probeProvider: (id) => request('POST', `/api/admin/ai-providers/${id}/probe`),
    usage: () => request('GET', '/api/admin/ai-usage?days=30'),
    routing: () => request('GET', '/api/admin/ai-routing'),
    quality: () => request('GET', '/api/admin/ai-quality'),
    setRouting: (b) => request('PUT', '/api/admin/ai-routing', b),
    probeVoice: () => request('POST', '/api/admin/ai-voice/probe'),
    logBatch: (entries) => request('POST', '/api/log/batch', { entries }),
    createFood: (b) => request('POST', '/api/foods', b),
    addEntry: (b) => request('POST', '/api/log', b),
    // The routes the Ask screen's cards use (the normal save, import and delete routes; the model is never involved).
    importUsda: (fdcId) => request('POST', '/api/foods/usda/import', { fdc_id: fdcId }),
    createMeal: (b) => request('POST', '/api/meals', b),
    deleteEntry: (id) => request('DELETE', `/api/log/${id}`),
    changeEntry: (id, b) => request('PUT', `/api/log/${id}`, b), // Ask's "change this entry" card, and its Undo
    deleteMeal: (id) => request('DELETE', `/api/meals/${id}`),
    // Ask's list card (design note 53 §10): the same routes as the Kitchen screen's lists (app/shopping_lists.py).
    shoppingLists: () => request('GET', '/api/shopping-lists', undefined, { noQueue: true }),
    shoppingList: (id) => request('GET', `/api/shopping-lists/${id}`, undefined, { noQueue: true }),
    createShoppingList: (b) => request('POST', '/api/shopping-lists', b),
    addShoppingItem: (id, b) => request('POST', `/api/shopping-lists/${id}/items`, b),
    changeShoppingItem: (id, itemId, b) => request('PATCH', `/api/shopping-lists/${id}/items/${itemId}`, b),
    deleteShoppingItem: (id, itemId) => request('DELETE', `/api/shopping-lists/${id}/items/${itemId}`),
    deleteShoppingList: (id) => request('DELETE', `/api/shopping-lists/${id}`),
  };

  // A photo goes as the raw JPEG body (no multipart, note 03 R8): the shared JSON client cannot send it. `kind` is label or
  // plate (POST /api/vision/<kind>), or lab-report (POST /api/ai/read-lab-report: a report photo, local AI only). `signal` (optional,
  // an AbortSignal) lets the caller stop the request: it rejects with the browser's AbortError, which is not turned into a message
  // (a PDF lab report is read page by page and has a Cancel button, js/views/lab_photo.js).
  async function uploadPhoto(kind, blob, dry, signal, tryAi, note) {
    // `front` is the label route reading the front of a pack (POST /api/vision/label?side=front, design note 45). `tryAi`
    // ("Try another AI"): local or cloud reads this one photo with that AI of the server; device with this iPhone's own model.
    const base = kind === 'lab-report' ? '/api/ai/read-lab-report' : kind === 'front' ? '/api/vision/label?side=front' : `/api/vision/${kind}`;
    // `note`: what the person adds about a meal photo (owner, 2026-12-20: "describe plate"), sent with the plate photo only.
    const said = kind === 'plate' && typeof note === 'string' ? note.trim().slice(0, PLATE_NOTE_CHARS) : '';
    const params = [tryAi ? `ai=${encodeURIComponent(tryAi)}` : '', said ? `note=${encodeURIComponent(said)}` : '', dry ? 'dry_run=true' : ''].filter(Boolean).join('&');
    const photoPath = `${base}${params ? `${base.includes('?') ? '&' : '?'}${params}` : ''}`;
    // The iPhone app: the in-page API hands the photo to the person's server's AI through the app (design note 39, js/mock/ai.js).
    if (MOCK && DEVICE) return request('POST', photoPath, blob, { noQueue: true });
    if (MOCK) throw Object.assign(new Error('Photos are read by AI only in the installed app.'), { status: 0 });
    let res;
    try {
      res = await fetch(photoPath, {
        method: 'POST',
        headers: { 'Content-Type': 'image/jpeg', Accept: 'application/json', 'X-Requested-With': KH.brand.csrfHeaderValue },
        body: blob,
        credentials: 'same-origin',
        ...(signal ? { signal } : {}),
      });
    } catch (e) {
      if (e && e.name === 'AbortError') throw e;
      throw Object.assign(new Error('Cannot reach the server. Check your connection.'), { status: 0 });
    }
    const text = await res.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch (e) { data = { detail: text.slice(0, 200) }; }
    if (res.ok) return data;
    const err = new Error((data && typeof data.detail === 'string' && data.detail) || `${res.status} ${res.statusText || 'error'}`);
    err.status = res.status; err.detail = err.message; err.data = data || {};
    if (res.status === 401) { err.handled = true; try { KH.auth.onUnauthorized(err); } catch (e) { console.error(e); } }
    throw err;
  }

  // The text of one page of a lab report PDF (POST /api/ai/read-lab-report-text, local AI only; design note 36): {text, page} as JSON.
  // Like uploadPhoto it takes a `signal` so Cancel can stop the request, and rejects with the browser's AbortError. In the demo and the
  // preview the request goes to the demo's own answer (js/mock/ai.js: a fixed example, nothing is sent).
  async function readLabText(text, page, dry, signal) {
    const path = `/api/ai/read-lab-report-text${dry ? '?dry_run=true' : ''}`;
    if (MOCK) return request('POST', path, { text, page }, { noQueue: true });
    let res;
    try {
      res = await fetch(path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-Requested-With': KH.brand.csrfHeaderValue },
        body: JSON.stringify({ text, page }),
        credentials: 'same-origin',
        ...(signal ? { signal } : {}),
      });
    } catch (e) {
      if (e && e.name === 'AbortError') throw e;
      throw Object.assign(new Error('Cannot reach the server. Check your connection.'), { status: 0 });
    }
    const body = await res.text();
    let data = null;
    try { data = body ? JSON.parse(body) : null; } catch (e) { data = { detail: body.slice(0, 200) }; }
    if (res.ok) return data;
    const err = new Error((data && typeof data.detail === 'string' && data.detail) || `${res.status} ${res.statusText || 'error'}`);
    err.status = res.status; err.detail = err.message; err.data = data || {};
    if (res.status === 401) { err.handled = true; try { KH.auth.onUnauthorized(err); } catch (e) { console.error(e); } }
    throw err;
  }

  // GET /api/ai/status, cached briefly (404 = AI is off on this server).
  let statusCache = null;
  let statusAt = 0;
  async function status(force = false) {
    if (MOCK && !DEVICE) return { enabled: false, demo: true };
    if (!force && statusCache && Date.now() - statusAt < STATUS_TTL_MS) return statusCache;
    try {
      // /api/me/ai is always there; /api/ai/status answers 404 while AI is off (as if not registered).
      const me = await api.me();
      statusCache = me.enabled ? await api.status() : { enabled: false };
      // The iPhone app: why Ask or a photo of a meal cannot use the server's AI now (js/mock/ai.js meView → phone).
      if (DEVICE && me.phone) statusCache = { ...statusCache, phone: me.phone };
    } catch (err) {
      if (err.status === 404) statusCache = { enabled: false };
      else { if (!err.handled) console.warn('AI status unavailable:', err.message); return statusCache || { enabled: false, error: true }; }
    }
    statusAt = Date.now();
    return statusCache;
  }
  // After a change of the AI choices, consent or switches: the Ask tab follows what the server now says.
  function forget() {
    statusCache = null;
    statusAt = 0;
    if (KH.views.ask && typeof KH.views.ask.refreshTab === 'function') KH.views.ask.refreshTab();
  }

  // ---------------------------------------------------------------------------
  // Small DOM helpers
  // ---------------------------------------------------------------------------
  function statusMsg(id) { return h('p', { class: 'status-msg', id: id || uid('ai-msg'), role: 'status', 'aria-live': 'polite' }); }
  function formError() { return h('div', { class: 'form-error', role: 'alert' }); }
  function showError(box, err) {
    clear(box);
    if (!err) return;
    box.append(h('p', {}, typeof err === 'string' ? err : (err.detail || err.message || 'Something went wrong')));
  }
  function note(kind, ...children) { return h('div', { class: `settings-note ${kind}`, role: 'note' }, ...children); }
  function subtitle(text) { return h('h3', { class: 'settings-subtitle' }, text); }
  function button(label, cls, fn, attrs = {}) {
    const btn = h('button', { class: `btn ${cls}`, type: 'button', ...attrs }, label);
    btn.addEventListener('click', async () => {
      if (btn.disabled) return;
      btn.disabled = true;
      try { await fn(btn); } catch (err) { if (!err.handled && !err.cancelled) toastError(err); } finally { if (document.contains(btn)) btn.disabled = false; }
    });
    return btn;
  }
  function field(label, input, hint) {
    const hintEl = hint ? h('span', { class: 'hint', id: `${input.id}-hint` }, hint) : null;
    if (hintEl) input.setAttribute('aria-describedby', hintEl.id);
    return h('div', { class: 'field' }, h('label', { for: input.id }, label), input, hintEl);
  }
  function check(label, input, hint) {
    return h('label', { class: 'check', for: input.id }, input, h('span', { class: 'check-text' }, label, hint ? h('span', { class: 'hint' }, hint) : null));
  }
  function pre(value) {
    return h('pre', { class: 'ai-pre', tabindex: '0' }, typeof value === 'string' ? value : JSON.stringify(value, null, 2));
  }
  function segmented(name, options, value, legend) {
    const wrap = h('div', { class: `segmented meal-seg${options.length === 2 ? ' status-seg' : ''}`, role: 'radiogroup', 'aria-label': legend });
    for (const [key, text] of options) {
      const id = uid(`${name}-${key}`);
      wrap.append(h('input', { type: 'radio', name, id, value: key, checked: key === value }), h('label', { for: id }, text));
    }
    return h('fieldset', { class: 'field' }, h('legend', {}, legend), wrap);
  }
  function segValue(root, name) { const r = $(`input[name="${name}"]:checked`, root); return r ? r.value : null; }
  function mealPicker(name, meal) { return segmented(name, MEAL_KEYS.map((k) => [k, MEAL_LABEL[k]]), meal, 'Meal'); }
  function statusPicker(name, value) { return segmented(name, [['eaten', 'Eaten'], ['planned', 'Planned']], value, 'Status'); }
  function learnLink(page) {
    const target = KH.learn && page && page.url ? KH.learn.href(page.url) : null;
    if (!target) return null;
    return h('a', { class: 'learn-more', href: target, target: '_blank', rel: 'noopener' }, `Learn: ${KH.learn.title(page)}`, h('span', { class: 'sr-only' }, ' (opens in a new tab)'));
  }
  // `unknown` lists the keys some food does not list: "≥" or "not listed", never an exact number or 0.
  function nutrientLine(values, keys, unknown = []) {
    const parts = [];
    for (const key of keys) {
      const v = values ? values[key] : null;
      if (v == null || !NUT[key]) continue;
      if (!unknown.includes(key)) parts.push(`${NUT[key].label} ${fmtNum(v, key)} ${NUT[key].unit}`);
      else parts.push(v > 0 ? `${NUT[key].label} ≥ ${fmtNum(v, key)} ${NUT[key].unit}` : `${NUT[key].label} not listed`);
    }
    return parts.join(' · ');
  }
  function refreshDayCaches() { state.dayLoadedFor = null; state.plan = null; state.trends = null; state.summary = null; }

  // ---------------------------------------------------------------------------
  // Sheets: one dialog for the features, one for consent, one for "What will be sent?"
  // ---------------------------------------------------------------------------
  const sheetEl = $('#sheet-ai');
  const consentEl = $('#sheet-ai-consent');
  const sentEl = $('#sheet-ai-sent');
  const trustEl = $('#sheet-ai-trust');
  for (const d of [sheetEl, consentEl, sentEl, trustEl]) if (d) sheets.setup(d);

  function fillSheet(dlg, title, sub) {
    $('.sheet-title', dlg).textContent = title;
    const subEl = $('.sheet-sub', dlg);
    subEl.textContent = sub || '';
    subEl.hidden = !sub;
    return { body: clear($('.sheet-body', dlg)), foot: clear($('.sheet-foot', dlg)) };
  }
  // Resolves true when `okButton` is pressed, false when the sheet closes otherwise. `focus` is the button that has
  // the focus when the sheet opens (the OK button unless a caller wants the safe choice first).
  function awaitChoice(dlg, okButton, trigger, focus = okButton) {
    return new Promise((resolve) => {
      let done = false;
      const finish = (v) => { if (!done) { done = true; resolve(v); } };
      okButton.addEventListener('click', () => { finish(true); dlg.close(); });
      dlg.addEventListener('close', () => finish(false), { once: true });
      sheets.open(dlg, trigger, focus);
    });
  }

  // "What will be sent?": the dry run (ARCHITECTURE: destination, headers without the key, body, photo size).
  function renderDryRun(container, dry) {
    container.append(
      h('dl', { class: 'kv' },
        h('div', { class: 'kv-row' }, h('dt', {}, 'Goes to'), h('dd', {}, `${dry.provider ? dry.provider.label : ''} · ${dry.host}${dry.device ? ''
          : dry.provider && dry.provider.local ? ' (your local AI, on your network)' : ''}`)),
        dry.destination ? h('div', { class: 'kv-row' }, h('dt', {}, 'Address'), h('dd', {}, `${dry.method} ${dry.destination}`)) : null,
        dry.device && dry.message ? h('div', { class: 'kv-row' }, h('dt', {}, 'Where'), h('dd', {}, dry.message)) : null,
        dry.image_bytes ? h('div', { class: 'kv-row' }, h('dt', {}, 'Photo'), h('dd', {}, `${Math.round(dry.image_bytes / 1024)} KiB JPEG, ${dry.images.map((i) => `${i.width}×${i.height}`).join(', ')}, location and camera data removed`)) : null,
        dry.trimmed_candidates ? h('div', { class: 'kv-row' }, h('dt', {}, 'Left out'), h('dd', {}, `${dry.trimmed_candidates} lower-ranked foods, to fit the provider's prompt size`)) : null,
        dry.privacy_filter ? h('div', { class: 'kv-row' }, h('dt', {}, 'Privacy filter'), h('dd', {}, dry.privacy_filter.text)) : null),
      h('details', { class: 'settings-details' }, h('summary', {}, 'Headers'), pre(dry.headers)),
      h('details', { class: 'settings-details', open: true }, h('summary', {}, 'Body (exactly as sent)'), pre(dry.body)),
      dry.cloud_fallback ? fallbackDryRun(dry.cloud_fallback) : '');
  }
  // Privacy tier 3 (local first, cloud only when the local answer fails): a second request with the same content may go to the
  // cloud AI, but only if the local AI is down or its answer fails the app's checks. Shown under the request that is sent first.
  function fallbackDryRun(f) {
    return h('section', { class: 'ai-dry-fallback' },
      h('h4', { class: 'settings-minor' }, 'Only if the local AI is down or its answer fails the app\'s checks'),
      h('p', {}, f.message),
      h('dl', { class: 'kv' },
        h('div', { class: 'kv-row' }, h('dt', {}, 'Would go to'), h('dd', {}, `${f.provider ? f.provider.label : ''} · ${f.host}`)),
        h('div', { class: 'kv-row' }, h('dt', {}, 'Address'), h('dd', {}, `${f.method} ${f.destination}`)),
        f.image_bytes ? h('div', { class: 'kv-row' }, h('dt', {}, 'Photo'), h('dd', {}, 'The same photo, location and camera data removed')) : null,
        f.privacy_filter ? h('div', { class: 'kv-row' }, h('dt', {}, 'Privacy filter'), h('dd', {}, f.privacy_filter.text)) : null),
      h('details', { class: 'settings-details' }, h('summary', {}, 'Second request (exactly as it would be sent)'), pre(f.body)));
  }
  async function showSent(dry, { trigger = null, confirmText = null } = {}) {
    const { body, foot } = fillSheet(sentEl, 'What will be sent?', 'Exactly this request leaves the server. Your key is never shown.');
    renderDryRun(body, dry);
    if (!confirmText) {
      const close = h('button', { class: 'btn primary', type: 'button', 'data-close': '' }, 'Close');
      close.addEventListener('click', () => sentEl.close());
      foot.append(h('span', { class: 'spacer' }), close);
      sheets.open(sentEl, trigger, close);
      return true;
    }
    const cancel = h('button', { class: 'btn secondary', type: 'button' }, 'Cancel');
    cancel.addEventListener('click', () => sentEl.close());
    const ok = h('button', { class: 'btn primary', type: 'button' }, confirmText);
    foot.append(h('span', { class: 'spacer' }), cancel, ok);
    return awaitChoice(sentEl, ok, trigger);
  }

  // The consent sheet (note 04 R9 step 3): provider, destination host, policy line, the exact request.
  async function askConsent(consent, dry, trigger) {
    // A voice recording goes to the speech-to-text server, not to the AI provider, and there is no request to preview
    // before it exists: its sheet says where it goes and what comes back, with no "show me the request" choice.
    const voice = consent.purpose === 'voice';
    const fb = !voice && consent.fallback ? consent.fallback : null; // local first, then this cloud AI only if the answer fails the checks
    const sub = `${consent.provider_label} · ${consent.host}`
      + (fb ? `, then ${fb.provider_label} · ${fb.host} only if the local AI is down or its answer fails the app's checks` : '');
    const { body, foot } = fillSheet(consentEl, voice ? 'Before your recording is sent' : 'Before anything is sent', sub);
    const showId = uid('ai-preview');
    const showEach = h('input', { type: 'checkbox', id: showId });
    const allowCloud = fb && !fb.given ? h('input', { type: 'checkbox', id: uid('ai-cloud-fallback') }) : null;
    // A lab report photo (purpose labs) is explained in the server's own words (consent.notice): where it goes, that a report can
    // show a name, a date of birth and record numbers, that the photo is not kept, and to crop it. The generic "never sent" line
    // is left out for it, because it would be untrue of a photo.
    const notice = consent.purpose === 'labs' && Array.isArray(consent.notice) ? consent.notice : null;
    body.append(...[ // an absent part is null: leave it out (append(null) would write the word "null")
      notice ? h('div', { class: 'ai-consent-notice' }, notice.map((line) => h('p', {}, line)))
        : voice ? null : h('p', {}, `To use AI for this, ${consent.own_key ? 'this device' : 'the server'} sends ${PURPOSE_TEXT[consent.purpose] || 'data'} to `, h('strong', {}, consent.provider_label),
          ' at ', h('strong', { class: 'ai-host' }, consent.host), consent.local ? ', which runs on your own network.' : '.'),
      consent.as_fallback ? h('p', { class: 'hint' }, `This is the cloud AI your admin set as the fallback. ${consent.rule || ''}`) : null,
      note('caution', h('p', {}, consent.policy)),
      !consent.local && !voice && !notice && !consent.own_key ? h('p', { class: 'hint ai-privacy-filter' }, PRIVACY_FILTER_TEXT) : null,
      consent.own_key ? h('p', { class: 'hint ai-own-key' }, OWN_KEY_CONSENT_TEXT(consent)) : null,
      fb ? h('div', { class: 'ai-consent-fallback' },
        h('p', {}, 'Only if the local AI is down or its answer fails the app\'s checks, the same request goes a second time to ', h('strong', {}, fb.provider_label),
          ' at ', h('strong', { class: 'ai-host' }, fb.host), ', outside your network.'),
        h('p', { class: 'hint' }, fb.rule),
        note('caution', h('p', {}, fb.policy)),
        allowCloud ? check(`Also allow the cloud AI (${fb.host}) as the fallback`, allowCloud,
          'Leave this off and the cloud AI is never asked: you see the local AI\'s answer, or that it failed.')
          : h('p', { class: 'hint' }, `You already agreed to send this to ${fb.host}.`)) : null,
      notice ? null : h('p', { class: 'hint' }, NEVER_SENT_TEXT[consent.purpose] || 'Never sent: your name, user name, e-mail, weight, height, exact age, dates or notes. AI never gives insulin doses or medicine advice, and every idea is checked against your targets before you see it.'),
      dry ? h('details', { class: 'settings-details' }, h('summary', {}, 'Exactly what will be sent'), h('div', { class: 'ai-dry' }, (() => { const box = h('div'); renderDryRun(box, dry); return box; })())) : null,
      voice ? null : check('Show me the request before every AI call to this server', showEach, 'You can change this by withdrawing and giving consent again in Settings → AI features.')].filter(Boolean));
    const cancel = h('button', { class: 'btn secondary', type: 'button' }, 'Not now');
    cancel.addEventListener('click', () => consentEl.close());
    const ok = h('button', { class: 'btn primary', type: 'button' }, voice ? 'Agree and record' : 'Agree and send');
    foot.append(h('span', { class: 'spacer' }), cancel, ok);
    const agreed = await awaitChoice(consentEl, ok, trigger);
    if (!agreed) return false;
    await api.consent({ provider_id: consent.provider_id, purpose: consent.purpose, skip_preview: !showEach.checked });
    if (allowCloud && allowCloud.checked) await api.consent({ provider_id: fb.provider_id, purpose: consent.purpose, skip_preview: !showEach.checked });
    forget();
    return true;
  }

  // Runs `send` once the person has agreed to send to this provider for `purpose` (409 → consent sheet,
  // then one more try); shows the request first when they asked for that. null = the person declined.
  // `feature` (privacy tiers: photos, meal_ideas, describe or chat) names whose provider the consent is about, since two
  // features of one purpose can run on different providers; it defaults to the purpose's usual feature.
  const FEATURE_OF = { text: 'meal_ideas', photos: 'photos', chat: 'chat', labs: 'labs' }; // AI recipes pass 'recipes'
  async function withConsent(purpose, send, preview, trigger, feature = FEATURE_OF[purpose]) {
    const st = await status();
    const route = st && st.routes && st.routes[feature];
    const given = route ? route.consent : st && st.consent && st.consent[purpose];
    if (given && !given.skip_preview) {
      const dry = await preview();
      if (!dry || !dry.dry_run) return dry; // answered without AI (a low, a red flag, no targets): nothing to send
      if (!(await showSent(dry, { trigger, confirmText: 'Send' }))) return null;
    }
    try {
      return await send();
    } catch (err) {
      if (err.status === 409 && err.data && err.data.consent_required) {
        let dry = null;
        try { dry = await preview(); } catch (e) { /* the sheet still names the host */ }
        if (dry && !dry.dry_run) dry = null;
        if (!(await askConsent(err.data.consent, dry, trigger))) return null;
        return send();
      }
      throw err;
    }
  }

  // ---------------------------------------------------------------------------
  // Answers
  // ---------------------------------------------------------------------------
  function answerHead(answer) {
    const out = [];
    if (answer.status === 'error') out.push(note('caution', h('p', {}, answer.message || 'The AI request failed.')));
    else if (answer.message) out.push(note('caution', h('p', {}, answer.message)));
    return out.concat(droppedNotes(answer));
  }
  // Privacy tier 3 (route local_then_cloud): when the local AI's answer did not pass the app's checks, say which AI answered, or why
  // the cloud AI was not asked. Without the person's consent for the cloud host nothing was sent; the button offers to agree.
  function fallbackNotes(answer) {
    const f = answer && answer.cloud_fallback;
    if (!f || !f.message) return [];
    const out = [h('p', { class: 'hint ai-fallback-line' }, f.message)];
    if (f.reason === 'no_consent' && f.consent) {
      const agree = button(`Allow the cloud AI (${f.consent.host}) as the fallback`, 'secondary', async (btn) => {
        if (await askConsent(f.consent, null, btn)) {
          btn.hidden = true;
          toast('Agreed. If the local AI is down or its answer fails the app\'s checks, the cloud AI will be asked.');
        }
      });
      out.push(h('div', { class: 'settings-actions' }, agree));
    }
    return out;
  }
  // G13: how many AI ideas or picks the rules left out and why, and how many claimed reasons they removed. The
  // guidance views' AI order, AI pick and AI plan show the same lines (KH.ai.droppedNotes).
  function droppedNotes(answer, what = null) {
    const out = [...fallbackNotes(answer)];
    const dropped = ((answer && answer.dropped) || []).length;
    if (dropped) {
      const noun = what || (answer.feature === 'next_meal' ? ['AI idea was', 'AI ideas were']
        : answer.feature === 'recipes' ? ['AI recipe was', 'AI recipes were'] : ['AI answer was', 'AI answers were']);
      out.push(h('p', { class: 'hint g-ai-dropped' }, `${dropped} ${noun[dropped === 1 ? 0 : 1]} left out by the app's rules: `
        + `${[...new Set(answer.dropped.map((d) => dropText(d.reason)))].join('; ')}.`));
    }
    if (answer && answer.claims_corrected) out.push(h('p', { class: 'hint' }, `The app removed ${answer.claims_corrected} ${answer.claims_corrected === 1 ? 'reason' : 'reasons'} the AI gave that the numbers did not support.`));
    return out;
  }
  // One rule-based card (G7 "Treating a low", G8 "Get help now"): shown instead of an AI answer, here and in the Ask screen.
  function cardEl(card, danger) {
    return h('section', { class: `ai-card-alert ${danger ? 'danger' : 'low'}`, role: 'alert' },
      h('h3', {}, card.title),
      h('ul', {}, card.lines.map((line) => h('li', {}, line))),
      learnLink({ url: card.url, title: card.title }));
  }
  function cardsBlock(answer) {
    return (answer.cards || []).map((card) => cardEl(card, answer.status === 'red_flag'));
  }

  function itemRow(it) {
    const warn = (it.warnings || []).filter((w) => w.message);
    return h('li', { class: 'ai-item' },
      ui.ratingIcon(it.renal_rating || 'green', { label: ui.RATING_LABEL[it.renal_rating] || '' }),
      h('div', { class: 'ai-item-main' },
        h('span', { class: 'ai-item-name' }, it.name),
        h('span', { class: 'muted small' }, it.portion_text || `${it.servings} × ${it.serving_desc}`),
        warn.length ? h('ul', { class: 'ai-warnings' }, warn.map((w) => h('li', { class: `w-${w.level}` }, `${w.level === 'high' ? 'High' : 'Moderate'}: ${w.message}`))) : null));
  }

  function ideaCard(idea, ctx) {
    const after = idea.after || {};
    const afterParts = [];
    for (const [key, v] of Object.entries(after)) {
      if (key === 'carbs_g') afterParts.push(`${MEAL_LABEL[ctx.meal]} carbohydrate ${fmtNum(v.meal_after, 'carbs_g')} of ${fmtNum(v.goal, 'carbs_g')} g`);
      else if (NUT[key]) afterParts.push(`${NUT[key].label} left today ${fmtNum(v.left_today_after, key)} ${NUT[key].unit}`);
    }
    const add = button('Add to plan', 'primary', async (btn) => {
      const entries = idea.items.map((it) => ({ date: ctx.date, meal: ctx.meal, food_id: it.food_id, servings: it.servings, status: 'planned' }));
      await api.logBatch(entries);
      refreshDayCaches();
      btn.textContent = 'Added to your plan';
      toast(`Added to your plan for ${MEAL_LABEL[ctx.meal].toLowerCase()}`);
    });
    return h('article', { class: 'ai-idea' },
      h('h3', { class: 'ai-idea-title' }, idea.title),
      h('p', { class: 'ai-why' }, idea.why),
      h('ul', { class: 'ai-items' }, idea.items.map(itemRow)),
      // The app's own sentence when it made a portion smaller so the idea fits (the amounts above are the smaller ones).
      idea.portion_note ? h('p', { class: 'hint ai-portion-note' }, idea.portion_note) : null,
      h('p', { class: 'small' }, nutrientLine(idea.totals, ['carbs_g', 'protein_g', 'potassium_mg', 'phosphorus_mg', 'sodium_mg'], idea.unknown || [])),
      afterParts.length ? h('p', { class: 'muted small' }, afterParts.join(' · ')) : null,
      (idea.handbook || []).length ? h('p', { class: 'ai-links' }, idea.handbook.map(learnLink).filter(Boolean)) : null,
      h('p', { class: 'ai-label' }, idea.notice),
      h('div', { class: 'settings-actions' }, add));
  }

  function fallbackBlock(fallback, ctx) {
    if (!fallback) return null;
    return h('section', { class: 'ai-fallback' },
      h('h3', { class: 'settings-minor' }, "The app's own ideas"),
      (fallback.foods || []).length ? h('ul', { class: 'ai-items' }, fallback.foods.map((f) => h('li', { class: 'ai-item' },
        ui.ratingIcon(f.renal_rating || 'green', { label: ui.RATING_LABEL[f.renal_rating] || '' }),
        h('div', { class: 'ai-item-main' }, h('span', { class: 'ai-item-name' }, f.name), f.fit_text ? h('span', { class: 'muted small' }, f.fit_text) : null),
        button('Add', 'secondary', async (btn) => {
          await api.logBatch([{ date: ctx.date, meal: ctx.meal, food_id: f.food_id, servings: f.portion, status: 'planned' }]);
          refreshDayCaches();
          btn.textContent = 'Added';
        }, { 'aria-label': `Add ${f.name} to your plan` })))) : h('p', { class: 'muted small' }, 'Nothing else fits this meal today.'));
  }

  // "Other ideas" and "Other recipes" send the foods already shown, so the AI gets other candidates. The server takes at most 60:
  // past that, it starts again from the last answer.
  const MAX_SEEN = 60;
  function foodIdsOf(items) { return [...new Set(items.map((it) => it.food_id).filter((id) => Number.isInteger(id)))]; }
  function moreSeen(seen, last) {
    const next = [...new Set([...seen, ...last])];
    return next.length > MAX_SEEN ? last.slice(0, MAX_SEEN) : next;
  }
  function renderIdeas(out, answer, ctx) {
    clear(out);
    if (!answer) return;
    out.append(...answerHead(answer), ...cardsBlock(answer));
    for (const idea of answer.ideas || []) out.append(ideaCard(idea, ctx));
    if (answer.fallback) out.append(fallbackBlock(answer.fallback, ctx));
    for (const n of answer.notes || []) out.append(h('p', { class: 'muted small' }, n));
  }

  // ---------------------------------------------------------------------------
  // AI meal ideas
  // ---------------------------------------------------------------------------
  // The person's AI ideas for one meal, as a block (guidance's "What fits now" can mount it).
  function mountIdeas(container, { date = state.date, meal = util.defaultMealForNow() } = {}) {
    const ctx = { date, meal, seen: [], last: [] }; // seen: foods of the ideas shown so far, for "Other ideas"
    let request = 0;
    const out = h('div', { class: 'ai-results', 'aria-live': 'polite' });
    const err = formError();
    async function run(btn, exclude) {
      const req = ++request;
      const requested = { date: ctx.date, meal: ctx.meal };
      clear(err);
      const label = btn.textContent;
      btn.textContent = 'Asking…';
      out.setAttribute('aria-busy', 'true');
      try {
        const body = { ...requested, mode: 'ideas', ...(exclude.length ? { exclude_food_ids: exclude } : {}) };
        const answer = await withConsent('text', () => api.nextMeal(body), () => api.nextMeal(body, true), btn);
        if (req !== request) return;
        if (answer) {
          renderIdeas(out, answer, requested);
          ctx.seen = exclude;
          ctx.last = foodIdsOf((answer.ideas || []).flatMap((i) => i.items || []));
          other.hidden = !ctx.last.length;
        }
      } catch (e) {
        if (req === request && !e.handled && !e.cancelled) showError(err, e);
      } finally {
        btn.textContent = label;
        if (req === request) out.removeAttribute('aria-busy');
      }
    }
    const ask = button('Ask AI for ideas', 'primary', (btn) => run(btn, []));
    const other = button('Other ideas', 'secondary', (btn) => run(btn, moreSeen(ctx.seen, ctx.last)), { hidden: '' });
    const what = button('What will be sent?', 'secondary', async (btn) => {
      clear(err);
      try { await showSent(await api.nextMeal({ meal: ctx.meal, date: ctx.date, mode: 'ideas' }, true), { trigger: btn }); } catch (e) { showError(err, e); }
    });
    const reset = () => { ++request; clear(out); clear(err); out.removeAttribute('aria-busy'); ctx.seen = []; ctx.last = []; other.hidden = true; };
    clear(container).append(h('div', { class: 'settings-actions' }, ask, other, what), err, out);
    return { setMeal(m) { ctx.meal = m; reset(); }, setDate(d) { ctx.date = d; reset(); } };
  }
  function openIdeas({ date = state.date, meal = state.addMealHint || util.defaultMealForNow(), trigger = null } = {}) {
    const { body, foot } = fillSheet(sheetEl, 'AI meal ideas', `Checked against your targets for ${util.fmtDateLong(date)}. Not medical advice.`);
    const box = h('div', { class: 'ai-block' });
    const name = uid('ai-ideas-meal');
    const picker = mealPicker(name, meal);
    // Which AIs meal ideas use, right here (owner, 2026-12-21: "AI meal ideas has no AI toggle").
    body.append(aiSwitch('meal_ideas'), h('p', { class: 'hint' }, "The app's rules choose the foods the AI may use and check every idea it returns; nothing is added until you tap Add to plan."), picker, box);
    const block = mountIdeas(box, { date, meal });
    picker.addEventListener('change', () => block.setMeal(segValue(picker, name)));
    foot.append(h('span', { class: 'spacer' }), closeButton(sheetEl));
    sheets.open(sheetEl, trigger);
  }
  // ---------------------------------------------------------------------------
  // AI recipes (note 16 §8, §10): suggest a recipe, or rework a saved one. The server checks and fits every recipe and saves
  // nothing; each card carries the exact body for POST /api/meals, saved only by the person's tap.
  // ---------------------------------------------------------------------------
  function recipeCard(card, ctx, onSaved) {
    const art = h('article', { class: 'ai-idea ai-recipe' });
    const unknown = Object.keys(card.unknown || {}).filter((k) => NUT[k] && RECIPE_KEYS.includes(k));
    const changes = ((card.fit && card.fit.changes) || []).filter((c) => c.code !== 'does_not_fit');
    const save = button('Save recipe', 'primary', async (btn) => {
      if (btn.dataset.saved) return; // saved once already: a second tap must not make a copy
      const saved = await api.createMeal(card.body);
      btn.dataset.saved = '1';
      btn.textContent = 'Saved';
      toast(`Saved “${saved.name}” to your saved meals`, 'ok');
      if (onSaved) await onSaved(saved);
    });
    const add = button('Add to plan', 'secondary', async (btn) => {
      // One serving at the size that fits: each food's pot amount divided by the servings the saved recipe would make.
      const n = card.body.servings_made || 1;
      const meal = ctx.meal || 'dinner';
      const entries = card.body.items.map((it) => ({ date: ctx.date, meal, food_id: it.food_id,
        servings: Math.round((it.servings / n) * 100) / 100, status: 'planned' })).filter((e) => e.servings > 0);
      await api.logBatch(entries);
      refreshDayCaches();
      btn.textContent = 'Added to your plan';
      toast(`One serving added to your plan for ${MEAL_LABEL[meal].toLowerCase()}`);
    });
    const dismiss = button('Dismiss', 'secondary', () => art.remove());
    art.append(...[
      h('h3', { class: 'ai-idea-title' }, card.title),
      h('p', { class: 'ai-why' }, card.why),
      h('p', { class: 'muted small' }, `Makes ${card.makes === 1 ? '1 serving' : `${card.makes} servings`}. The numbers are for one serving.`),
      (card.differences || []).length ? h('ul', { class: 'fit-changes' }, card.differences.map((t) => h('li', {}, t))) : null,
      h('h4', { class: 'settings-minor' }, 'Foods for the whole recipe'),
      h('ul', { class: 'compact-items' }, card.items.map((it) => h('li', {}, `${it.portion_text} ${it.name}`))),
      h('p', { class: 'small' }, nutrientLine(card.per_serving, RECIPE_KEYS)),
      unknown.length ? h('p', { class: 'muted small' }, `Some foods do not list ${unknown.map((k) => NUT[k].short.toLowerCase()).join(', ')}, so those numbers are at least what is shown.`) : null,
      card.portion_note ? h('p', { class: 'hint ai-portion-note' }, card.portion_note) : null,
      changes.length ? h('div', {}, h('h4', { class: 'settings-minor' }, 'What the app changed to fit your targets'),
        h('ul', { class: 'fit-changes' }, changes.map((c) => h('li', {}, c.text)))) : null,
      (card.steps || []).length ? h('div', { class: 'ai-steps' }, h('h4', { class: 'settings-minor' }, 'Steps'),
        h('ol', {}, card.steps.map((s) => h('li', {}, s))), h('p', { class: 'hint' }, card.steps_label)) : null,
      card.steps_note ? h('p', { class: 'hint' }, card.steps_note) : null,
      h('p', { class: 'ai-label' }, card.notice),
      h('div', { class: 'settings-actions' }, save, add, dismiss)].filter(Boolean));
    return art;
  }
  // `pantry` (from Make it's AI ideas): the recipes go in Make it's three groups by what the pantry has.
  function renderRecipes(out, answer, ctx, onSaved, pantry = null) {
    clear(out);
    if (!answer) return;
    out.append(...answerHead(answer));
    if (pantry && KH.make && KH.make.stockGroup) {
      const groups = { ready: [], few: [], shop: [] };
      for (const card of answer.recipes || []) {
        const meal = { items: (card.body && card.body.items) || [] };
        groups[KH.make.stockGroup(meal, KH.make.stock(meal, pantry))].push(card);
      }
      for (const [key, title] of [['ready', 'Ready to make'], ['few', 'Missing a few'], ['shop', 'Need to shop']]) {
        if (!groups[key].length) continue;
        out.append(h('h3', { class: 'make-h' }, title));
        for (const card of groups[key]) out.append(recipeCard(card, ctx, onSaved));
      }
    } else for (const card of answer.recipes || []) out.append(recipeCard(card, ctx, onSaved));
    for (const n of answer.notes || []) out.append(h('p', { class: 'muted small' }, n));
  }
  function openRecipes({ mode = 'suggest', mealId = null, name = '', meal = null, date = state.date, trigger = null, onSaved = null, pantry = null } = {}) {
    const change = mode === 'change';
    const { body, foot } = fillSheet(sheetEl, change ? 'Rework with AI' : 'AI recipes',
      `Checked against your targets for ${util.fmtDateLong(date)}. Not medical advice.`);
    const ctx = { date, meal: meal || util.defaultMealForNow() };
    const pickName = uid('ai-recipe-meal');
    const picker = mealPicker(pickName, ctx.meal);
    picker.addEventListener('change', () => { ctx.meal = segValue(picker, pickName); reset(); });
    const dish = h('select', { id: uid('ai-dish') }, DISHES.map(([v, label]) => h('option', { value: v }, label)));
    const makes = h('select', { id: uid('ai-makes') }, MAKES.map((n) => h('option', { value: String(n), selected: n === 4 ? '' : null }, n === 1 ? '1 serving' : `${n} servings`)));
    const out = h('div', { class: 'ai-results', 'aria-live': 'polite' });
    const err = formError();
    const reqBody = () => (change ? { mode: 'change', meal_id: mealId, meal: ctx.meal, date: ctx.date }
      : { mode: 'suggest', dish: dish.value, makes: Number(makes.value), meal: ctx.meal, date: ctx.date });
    const seen = { foods: [], last: [] }; // foods of the recipes shown so far, for "Other recipes"
    let request = 0;
    async function run(btn, exclude) {
      const req = ++request;
      const requested = { date: ctx.date, meal: ctx.meal };
      clear(err);
      const label = btn.textContent;
      btn.textContent = 'Asking…';
      out.setAttribute('aria-busy', 'true');
      try {
        const b = { ...reqBody(), ...(exclude.length ? { exclude_food_ids: exclude } : {}) };
        const answer = await withConsent('text', () => api.recipes(b), () => api.recipes(b, true), btn, 'recipes');
        if (req !== request) return;
        if (answer) {
          renderRecipes(out, answer, requested, onSaved, pantry);
          seen.foods = exclude;
          seen.last = foodIdsOf((answer.recipes || []).flatMap((r) => (r.body && r.body.items) || []));
          other.hidden = !seen.last.length;
        }
      } catch (e) {
        if (req === request && !e.handled && !e.cancelled) showError(err, e);
      } finally {
        btn.textContent = label;
        if (req === request) out.removeAttribute('aria-busy');
      }
    }
    const ask = button(change ? 'Ask AI to rework it' : 'Ask AI for recipes', 'primary', (btn) => run(btn, []));
    const other = button(change ? 'Another way' : 'Other recipes', 'secondary', (btn) => run(btn, moreSeen(seen.foods, seen.last)), { hidden: '' });
    const reset = () => { ++request; clear(out); clear(err); out.removeAttribute('aria-busy'); seen.foods = []; seen.last = []; other.hidden = true; };
    for (const el of [dish, makes]) el.addEventListener('change', reset);
    const what = button('What will be sent?', 'secondary', async (btn) => {
      clear(err);
      try { await showSent(await api.recipes(reqBody(), true), { trigger: btn }); } catch (e) { showError(err, e); }
    });
    body.append(...[
      aiSwitch('recipes'),
      h('p', { class: 'hint' }, change
        ? `The app sends the foods and amounts of “${name}” and where one serving does not fit. Its name, note, steps and link are never sent. Nothing is saved until you tap Save recipe.`
        : 'The app\'s rules choose the foods the AI may use, work out every number and fit each recipe to your targets. Nothing is saved until you tap Save recipe.'),
      picker,
      change ? null : field('Kind of dish', dish),
      change ? null : field('Makes', makes),
      h('div', { class: 'settings-actions' }, ask, other, what), err, out].filter(Boolean));
    foot.append(h('span', { class: 'spacer' }), closeButton(sheetEl));
    sheets.open(sheetEl, trigger);
  }
  function closeButton(dlg) {
    const b = h('button', { class: 'btn secondary', type: 'button' }, 'Close');
    b.addEventListener('click', () => dlg.close());
    return b;
  }


  // ---------------------------------------------------------------------------
  // Which AIs to use: tick any mix of This device, Local and Cloud
  // ---------------------------------------------------------------------------
  // Owner, 2026-12-21: "why can I only select auto, local or cloud and not local and cloud or on device, local, and cloud". Each AI
  // is a tick of its own; at least one stays ticked. Local and Cloud together is the server's "local first, then the cloud when it
  // can't answer" (PUT /api/me/ai/route-choice with local_then_cloud). In the iPhone app paired both ways, This device is Apple's
  // AI on the phone: alone it is "Use only this iPhone's AI"; with the server's AIs it is asked when the server can't answer;
  // unticked, the phone's own AI is never asked (js/mock/ai.js no_device). On a feature's own screen the ticks change that
  // feature only; at the top of Settings → AI features they change every feature. Lab report photos are never part of it: they
  // stay on the local AI.
  const SWITCH_TEXT = {
    device: ['This device', 'Apple\'s AI on this iPhone, iPad or Mac. Nothing you write leaves it.'],
    local: ['Local', 'Your server\'s own AI. Nothing leaves your network.'],
    cloud: ['Cloud', 'A company\'s AI outside your network. Names, places and dates are taken out first.'],
    own: ['Your own AI', 'The AI you set up in Keys and services, with your own key or an address you typed.'],
  };
  // The features Apple's AI on the device can do (js/mock/ai.js deviceStatus).
  const DEVICE_FEATURES = ['photos', 'describe', 'meal_ideas', 'recipes', 'chat'];
  // The AIs this person can tick here, in order. Fewer than two: nothing to choose, so no ticks are shown.
  function switchKeys(me, feature = null) {
    if (!(MOCK && DEVICE)) {
      const rc = me && me.enabled ? me.route_choice : null;
      return rc && rc.local && rc.cloud ? ['local', 'cloud'] : [];
    }
    const p = me && me.phone;
    if (!p || !p.both_ways) return [];
    const rc = p.route_choice;
    const keys = [];
    if (me.device && me.device.available && (!feature || DEVICE_FEATURES.includes(feature))) keys.push('device');
    if (rc && rc.local) keys.push('local');
    if (rc && rc.cloud) keys.push('cloud');
    return keys.length > 1 ? keys : [];
  }
  const choiceOf = (me) => (MOCK && DEVICE ? (me && me.phone && me.phone.route_choice) || null : (me && me.route_choice) || null);
  // Which of the server's AIs a feature may use (owner, 2026-12-20: the admin can keep a feature off the cloud). A server from
  // before this sends no list: both.
  const mayUse = (f, role) => !Array.isArray(f.allowed) || f.allowed.includes(role);
  // What Auto means, from the admin's route per feature (`auto`), in plain words (the per-feature list in Settings).
  const AUTO_WORDS = { local: 'your local AI', cloud: 'the cloud AI', local_then_cloud: 'your local AI first, then the cloud if it can\'t answer',
    any: 'the AI you chose above' };
  // The server's AIs a feature uses now, as ticks: what the person picked, or the admin's pick while they never picked.
  const SERVER_SETS = { local: ['local'], cloud: ['cloud'], local_then_cloud: ['local', 'cloud'], any: ['local', 'cloud'] };
  function serverSet(f) {
    const used = f.choice && f.choice !== 'default' ? f.choice : f.auto;
    return (SERVER_SETS[used] || []).filter((role) => mayUse(f, role));
  }
  // What each feature sends when it runs on the cloud AI (owner, 2026-12-18: "different warnings for the different things that
  // would be sent"). Kept true to app/ai/prompts.py (the R9 table), app/ai/recipes.py and the privacy filter, which works on text
  // only: a photo goes as it is.
  const CLOUD_SENDS = {
    photos: 'The whole photo goes as it is. Anything else in the picture goes too, like a face, a letter or a pill bottle. Lab report photos never go.',
    describe: 'The words you type go. Names, places and dates are taken out first.',
    meal_ideas: 'Your health conditions, your targets, what you ate and planned today, and the foods you like or avoid go. '
      + 'Your age band and sex go only if you chose to share them.',
    chat: 'Your questions go, and the AI can look up your targets and your food log for any day. This sends the most about you.',
    recipes: 'Your health conditions, your targets and today\'s totals go, and the foods of a recipe you ask it to rework. Never its name, notes or link.',
  };
  // A warning box for `features` (feature ids) on the cloud AI: one line for each, saying what goes.
  function cloudWarning(rc, features) {
    const by = new Map(rc.features.map((f) => [f.feature, f]));
    const shown = features.filter((f) => CLOUD_SENDS[f] && by.has(f) && !by.get(f).admin_off && mayUse(by.get(f), 'cloud'));
    if (!shown.length) return null;
    const where = rc.cloud ? `${rc.cloud.label} (${rc.cloud.host})` : 'the cloud AI';
    return note('caution', h('p', {}, h('b', {}, `Cloud sends this to ${where}, outside your network:`)),
      h('ul', { class: 'ai-cloud-sends' }, shown.map((f) => h('li', {}, h('b', {}, `${by.get(f).label}: `), CLOUD_SENDS[f]))));
  }
  // The order the ticked AIs are asked in, in words.
  function orderText(ticked) {
    const order = ['local', 'cloud', 'own', 'device'].filter((k) => ticked.has(k)).map((k) => SWITCH_TEXT[k][0]);
    if (order.length === 1) return `Only ${order[0]}. ${SWITCH_TEXT[[...ticked][0]][1]}`;
    return `${order[0]} first, then ${order.slice(1).join(', then ')} when it can't answer.`;
  }
  const switches = new Set();
  function drawSwitch(box, me) {
    clear(box);
    const feature = box.dataset.feature || null;
    if (feature && box.dataset.saves !== 'true') { drawPick(box, me, feature); return; }
    const keys = switchKeys(me, feature);
    const rc = choiceOf(me);
    const open = rc ? rc.features.filter((f) => !f.admin_off && (!feature || f.feature === feature)) : [];
    box.hidden = !keys.length || (rc && !open.length);
    if (box.hidden) return;
    const phone = MOCK && DEVICE ? me.phone : null;
    // The server's AIs every feature here uses: on a feature's own screen, that feature's; at the top of Settings, the ones they
    // share (none ticked when they differ: each feature's own ticks are listed below it).
    const ticked = new Set();
    const sets = open.map((f) => serverSet(f));
    const same = sets.every((set) => set.join() === (sets[0] || []).join());
    if (!(phone && phone.device_only) && same) for (const role of sets[0] || []) ticked.add(role);
    if (keys.includes('device') && (phone.device_only || !phone.no_device)) ticked.add('device');
    const group = h('div', { class: 'ai-ticks', role: 'group', 'aria-label': feature && rc ? `Which AI for ${open[0].label}` : 'Which AI' });
    const kept = rc ? open.filter((f) => [...ticked].some((k) => k !== 'device' && !mayUse(f, k))) : [];
    const hint = h('p', { class: 'hint ai-switch-hint' }, ticked.size ? orderText(ticked) : 'Your features use different AIs. Check here to set them all.',
      kept.length ? ` Your admin keeps ${kept.map((f) => f.label).join(', ')} off some of these.` : '');
    const only = feature ? [feature] : open.map((f) => f.feature);
    const warn = ticked.has('cloud') && rc ? cloudWarning(rc, only) : null;
    for (const key of keys) {
      const id = uid(`ai-tick-${key}`);
      const input = h('input', { type: 'checkbox', id, value: key, checked: ticked.has(key) });
      input.addEventListener('change', async () => {
        const next = new Set(ticked);
        if (input.checked) next.add(key); else next.delete(key);
        if (!next.size) { input.checked = true; toast('Keep at least one AI checked.', 'info'); return; }
        for (const el of group.querySelectorAll('input')) el.disabled = true;
        try {
          const now = await setChoice(next, rc, open, keys.includes('device'));
          forget();
          toast(`AI: ${orderText(next)}`, 'ok');
          for (const other of switches) if (other.isConnected) drawSwitch(other, now); else switches.delete(other);
          renderAddSlot();
        } catch (e) {
          if (!e.handled) toastError(e);
          drawSwitch(box, me);
        }
      });
      group.append(input, h('label', { for: id }, SWITCH_TEXT[key][0]));
    }
    box.append(h('div', { class: 'ai-switch-row' }, h('span', { class: 'ai-switch-label' }, 'AI'), group), hint);
    if (warn) box.append(warn);
  }
  // Save the ticks: the server's AIs for each feature in `open` the admin left on, and on the phone whether its own AI is asked.
  // A feature the admin keeps off a ticked AI uses the ones it may. The new GET /api/me/ai comes back, for every box on the page.
  async function setChoice(ticked, rc, open, hasDevice) {
    const server = ['local', 'cloud'].filter((k) => ticked.has(k));
    if (!server.length) { await KH.mock.aiDevice.setChoice({ device_only: true, no_device: false }); return api.me(); }
    if (rc && open.length) {
      const body = {};
      for (const f of open) {
        const may = server.filter((role) => mayUse(f, role));
        body[f.feature] = may.length === 2 ? 'local_then_cloud' : may.length ? may[0] : 'default';
      }
      await api.routeChoice(body); // on the phone this also ends "Use only this iPhone's AI" (js/mock/ai.js)
    }
    if (hasDevice) await KH.mock.aiDevice.setChoice({ device_only: false, no_device: !ticked.has('device') });
    return api.me();
  }
  // ---- A screen's pick (owner, 2026-12-22) ----------------------------------
  // "it should just be enabling them in settings and selecting the option to use in the scanner". Settings → AI features turns
  // each AI on or off for a feature (saved). A feature's own screen shows only the AIs turned on there and ticks the ones to use
  // here; that pick is not saved. Only the ticked AIs are asked. All of them ticked: the order Settings gives (local first, then
  // the cloud). One server AI: this request goes to it (?ai=local or ?ai=cloud). On the iPhone, This device alone sends a photo
  // to the phone's own AI (?ai=device), and the text features send every tick (?only=local,device; js/mock/ai.js tickedAis).
  const picks = new Map(); // feature -> Set of ticked AIs on its screen now
  const onKeys = new Map(); // feature -> the AIs turned on in Settings that can do it, as last drawn
  const PICK_NOUN = { photos: 'this photo', describe: 'this meal', meal_ideas: 'these ideas', recipes: 'these recipes', chat: 'Ask' };
  // The AIs turned on in Settings for `feature`, in order, and the ones on but unable to read photos.
  function screenKeys(me, feature) {
    const phone = MOCK && DEVICE ? me && me.phone : null;
    const rc = MOCK && DEVICE ? (phone && phone.both_ways ? phone.route_choice : null) : (me && me.enabled ? me.route_choice : null);
    const f = rc && rc.features ? rc.features.find((x) => x.feature === feature) : null;
    let on = f && !f.admin_off && !(phone && phone.device_only) ? serverSet(f).filter((role) => rc[role]) : [];
    if (phone && feature === 'chat') { // Ask on this device: the server's AIs only while they can answer it, and the person's own AI
      if (phone.ask_server) on = [];
      if (phone.own_key && !phone.device_only) on = [...on, 'own'];
    }
    if (MOCK && DEVICE && me.device && me.device.available && DEVICE_FEATURES.includes(feature) && phone && (phone.device_only || !phone.no_device)) on = [...on, 'device'];
    const noPhotos = feature === 'photos' ? on.filter((k) => rc && rc[k] && rc[k].photos === false) : [];
    return { rc, on: on.filter((k) => !noPhotos.includes(k)), noPhotos };
  }
  function drawPick(box, me, feature) {
    const { rc, on, noPhotos } = screenKeys(me, feature);
    onKeys.set(feature, on);
    box.hidden = !on.length && !noPhotos.length;
    if (box.hidden) return;
    const picked = new Set((picks.has(feature) ? [...picks.get(feature)] : on).filter((k) => on.includes(k)));
    if (!picked.size) for (const k of on) picked.add(k);
    picks.set(feature, picked);
    const where = 'Settings → AI features turns each AI on or off.';
    const row = h('div', { class: 'ai-switch-row' }, h('span', { class: 'ai-switch-label' }, 'AI'));
    if (on.length > 1) {
      const group = h('div', { class: 'ai-ticks', role: 'group', 'aria-label': `Which AI for ${PICK_NOUN[feature] || 'this'}` });
      for (const key of on) {
        const id = uid(`ai-pick-${key}`);
        const input = h('input', { type: 'checkbox', id, value: key, checked: picked.has(key) });
        input.addEventListener('change', () => {
          const next = new Set(picked);
          if (input.checked) next.add(key); else next.delete(key);
          if (!next.size) { input.checked = true; toast('Keep at least one AI checked.', 'info'); return; }
          picks.set(feature, next);
          drawPick(box, me, feature);
        });
        group.append(input, h('label', { for: id }, SWITCH_TEXT[key][0]));
      }
      row.append(group);
    } else if (on.length) row.append(h('span', {}, SWITCH_TEXT[on[0]][0]));
    box.append(row, h('p', { class: 'hint ai-switch-hint' },
      on.length > 1 ? `Just for ${PICK_NOUN[feature] || 'here'}: ${orderText(picked)} ${where}` : on.length ? `${SWITCH_TEXT[on[0]][1]} ${where}` : where));
    if (noPhotos.length) {
      box.append(h('p', { class: 'hint ai-switch-hint' }, `${noPhotos.map((k) => SWITCH_TEXT[k][0]).join(' and ')} is on in Settings but can't read photos `
        + 'on your server yet. An admin can give it a photo model in Settings → AI setup.'));
    }
    // Owner, 2026-12-25: "i am not seeing separate local and cloud options". A cloud AI that is there but off for photos says so.
    const photos = feature === 'photos' && rc && rc.cloud && !on.includes('cloud') && !noPhotos.includes('cloud')
      ? rc.features.find((x) => x.feature === 'photos') : null;
    if (photos && !photos.admin_off && !(me.phone && me.phone.device_only) && mayUse(photos, 'cloud')) {
      box.append(h('p', { class: 'hint ai-cloud-off' }, 'Cloud is off for photos. Turn it on in ', h('button', { class: 'link-btn', type: 'button', onclick: openAiSettings }, 'Settings, AI features'), '.'));
    }
    const mine = MOCK && DEVICE && picked.has('own') ? me.phone.own_key : null;
    if (mine && !mine.local) {
      box.append(note('caution', h('p', {}, h('b', {}, `Your own AI sends this to ${mine.custom ? mine.host : `${mine.label} (${mine.host})`}: `), CLOUD_SENDS[feature])));
    }
    if (picked.has('cloud') && rc) { const warn = cloudWarning(rc, [feature]); if (warn) box.append(warn); }
  }
  // To Settings, AI features, from a screen or a sheet over it. The photo and its answer stay until the next photo.
  function openAiSettings() {
    if (sheetEl.open) sheetEl.close();
    KH.router.show('settings');
    const go = (tries) => {
      const head = $('#set-ai');
      if (head && !head.closest('[hidden]')) { head.setAttribute('tabindex', '-1'); head.scrollIntoView({ block: 'start' }); head.focus({ preventScroll: true }); } else if (tries > 0) setTimeout(() => go(tries - 1), 100);
    };
    setTimeout(() => go(15), 60);
  }
  // The AI this screen's pick sends one request to, or null for the Settings order.
  function pickFor(feature) {
    const picked = picks.get(feature);
    const on = onKeys.get(feature) || [];
    if (!picked || picked.size >= on.length) return null;
    const server = [...picked].filter((k) => k !== 'device');
    if (server.length === 1) return server[0];
    return !server.length && feature === 'photos' ? 'device' : null;
  }
  function pickQuery(feature, dry) {
    const some = picks.get(feature);
    if (MOCK && DEVICE && feature !== 'photos' && some && some.size < (onKeys.get(feature) || []).length) { // any mix (js/mock/ai.js askOnly)
      return `?only=${[...some].join(',')}${dry ? '&dry_run=true' : ''}`;
    }
    const ai = pickFor(feature);
    const params = [ai && ai !== 'device' ? `ai=${ai}` : '', dry ? 'dry_run=true' : ''].filter(Boolean).join('&');
    return params ? `?${params}` : '';
  }
  // A box that fills itself: KH.ai.aiSwitch() for a sheet, or KH.ai.mountSwitch(el) for a box already on the page.
  // `feature` (photos, describe, meal_ideas, chat, recipes): the screen's own feature, the one its ticks change.
  // `saves`: a feature's row in Settings, whose ticks are saved. Without it a feature's box is a screen's pick, for here only.
  function mountSwitch(box, feature = null, { saves = false } = {}) {
    if (!box || (MOCK && !DEVICE)) { if (box) box.hidden = true; return box; }
    if (box.classList) box.classList.add('ai-switch'); // a sheet's stand-in element in the node tests has no classList
    if (feature && box.dataset) { box.dataset.feature = feature; if (saves) box.dataset.saves = 'true'; else picks.delete(feature); }
    box.hidden = true;
    switches.add(box);
    api.me().then((me) => drawSwitch(box, me), () => { box.hidden = true; });
    return box;
  }
  function aiSwitch(feature = null) { return mountSwitch(h('div', {}), feature); }

  // ---------------------------------------------------------------------------
  // Describe a meal
  // ---------------------------------------------------------------------------
  function openDescribe({ date = state.date, meal = state.addMealHint || util.defaultMealForNow(), trigger = null, say = '' } = {}) {
    const { body, foot } = fillSheet(sheetEl, 'Describe a meal', 'AI splits what you write into foods and estimates the ones not in your list.');
    const textId = uid('ai-text');
    const text = h('textarea', { id: textId, rows: '3', maxlength: '300', placeholder: 'e.g. 2 eggs, toast with butter, tea' });
    if (say) text.value = String(say).slice(0, 300);
    const mealName = uid('ai-describe-meal');
    const statusName = uid('ai-describe-status');
    const err = formError();
    const out = h('div', { class: 'ai-results', 'aria-live': 'polite' });
    const counter = h('span', { class: 'hint' }, '0 / 300');
    text.addEventListener('input', () => { counter.textContent = `${text.value.length} / 300`; });
    const payload = () => ({ text: text.value.trim(), meal: segValue(body, mealName), date });
    const find = button('Find foods', 'primary', async (btn) => {
      clear(err);
      if (!text.value.trim()) { showError(err, 'Write what you ate first.'); text.focus(); return; }
      btn.textContent = 'Asking…';
      try {
        const answer = await withConsent('text', () => api.parseMeal(payload()), () => api.parseMeal(payload(), true), btn, 'describe');
        if (!answer) return;
        renderParsed(out, answer, () => ({ date, meal: segValue(body, mealName), status: segValue(body, statusName) }));
        if (out.scrollIntoView) out.scrollIntoView({ block: 'start', behavior: 'smooth' }); // the answer is below the form
      } catch (e) { if (!e.handled && !e.cancelled) showError(err, e); } finally { btn.textContent = 'Find foods'; }
    });
    const what = button('What will be sent?', 'secondary', async (btn) => {
      clear(err);
      if (!text.value.trim()) { showError(err, 'Write what you ate first.'); text.focus(); return; }
      try {
        const dry = await api.parseMeal(payload(), true);
        if (dry.cards) { renderParsed(out, dry, () => ({})); return; } // a low or a red flag: nothing would be sent
        await showSent(dry, { trigger: btn });
      } catch (e) { showError(err, e); }
    });
    body.append(aiSwitch('describe'), field('What did you eat, or plan to eat?', text), counter, mealPicker(mealName, meal),
      statusPicker(statusName, util.defaultStatusFor(date)), h('div', { class: 'settings-actions' }, find, what), err, out);
    foot.append(h('span', { class: 'spacer' }), closeButton(sheetEl));
    sheets.open(sheetEl, trigger, text);
    counter.textContent = `${text.value.length} / 300`;
    if (say) find.click(); // from a search (js/views/add.js): the person already said what they want
  }
  function renderParsed(out, answer, where) {
    clear(out);
    out.append(...answerHead(answer), ...cardsBlock(answer));
    const items = answer.items || [];
    if (answer.cards || answer.status !== 'ok') return;
    if (!items.length) { out.append(h('p', { class: 'muted' }, 'No foods were found in that text.')); return; }
    const rows = [];
    for (const item of items) {
      const name = uid('ai-match');
      const servId = uid('ai-serv');
      const servings = h('input', { id: servId, type: 'number', inputmode: 'decimal', min: '0.25', max: '20', step: '0.25', value: '1' });
      const choices = h('div', { class: 'ai-choices' });
      item.matches.forEach((m, i) => {
        const id = uid('ai-m');
        const radio = h('input', { type: 'radio', name, id, value: String(m.food.id), checked: i === 0 });
        radio.addEventListener('change', () => { if (m.servings) servings.value = String(m.servings); });
        choices.append(h('label', { class: 'check', for: id }, radio, h('span', { class: 'check-text' }, m.food.name, KH.foodSource.warn(m.food),
          h('span', { class: 'hint' }, `${m.food.serving_desc}${m.servings ? ` · about ${m.servings} serving${m.servings === 1 ? '' : 's'}` : ''}`))));
      });
      const noneId = uid('ai-m');
      const estId = uid('ai-m');
      const est = h('input', { type: 'radio', name, id: estId, value: 'estimate', checked: !item.matches.length });
      est.addEventListener('change', () => { servings.value = '1'; });
      choices.append(h('label', { class: 'check', for: estId }, est, h('span', { class: 'check-text' }, 'AI estimate',
        h('span', { class: 'hint' }, item.matches.length ? 'Use this when none of the foods above is right' : 'Not in your foods yet: the AI worked out the numbers'))));
      choices.append(h('label', { class: 'check', for: noneId }, h('input', { type: 'radio', name, id: noneId, value: '' }),
        h('span', { class: 'check-text' }, 'Leave this out')));
      const numbers = h('p', { class: 'ai-numbers', role: 'status' });
      const estimate = estimateBox(item.estimate || { name: item.text, nutrients: {} }, () => draw());
      const draw = () => {
        const picked = segValue(choices, name);
        const m = item.matches.find((x) => String(x.food.id) === picked);
        estimate.el.hidden = picked !== 'estimate';
        numbers.textContent = !picked ? '' : `${numbersText(m ? m.food.nutrients : estimate.values(), Number(servings.value))}${m ? '' : ' · AI estimate'}`;
      };
      choices.addEventListener('change', () => queueMicrotask(draw));
      servings.addEventListener('input', draw);
      if (item.matches[0] && item.matches[0].servings) servings.value = String(item.matches[0].servings);
      const words = UNIT_TEXT[item.unit];
      const unit = item.amount != null ? ` (${item.amount}${words ? ` ${item.amount === 1 ? words[0] : words[1]}` : ''})` : '';
      const fs = h('fieldset', { class: 'ai-parse-item field' }, h('legend', {}, `${item.text}${unit}`), choices, field('Servings', servings), numbers, estimate.el);
      draw();
      rows.push({ fs, name, servings, estimate });
      out.append(fs);
    }
    const err = formError();
    const add = button('Add selected', 'primary', async (btn) => {
      clear(err);
      const w = where();
      const entries = [];
      for (const r of rows) {
        const picked = segValue(r.fs, r.name);
        if (!picked) continue;
        const s = Number(r.servings.value);
        if (!(s > 0 && s <= 20)) { showError(err, 'Servings must be between 0.25 and 20.'); r.servings.focus(); return; }
        const id = picked === 'estimate' ? (await r.estimate.save() || {}).id : Number(picked);
        if (!id) return;
        entries.push({ date: w.date, meal: w.meal, food_id: id, servings: s, status: w.status || 'eaten' });
      }
      if (!entries.length) { showError(err, 'Pick at least one food.'); return; }
      await api.logBatch(entries);
      refreshDayCaches();
      btn.textContent = `Added ${entries.length}`;
      toast(`Added ${entries.length} ${entries.length === 1 ? 'food' : 'foods'} to ${MEAL_LABEL[w.meal].toLowerCase()}`);
    });
    out.append(err, h('div', { class: 'settings-actions' }, add));
    if (answer.notice) out.append(h('p', { class: 'muted small' }, answer.notice));
  }

  // ---------------------------------------------------------------------------
  // Photos
  // ---------------------------------------------------------------------------
  // Redraw on the device: JPEG, long edge ≤ 1600 px, no EXIF/GPS (note 02 R7). The server checks again.
  async function prepareJpeg(file) {
    let source;
    try {
      source = await createImageBitmap(file, { imageOrientation: 'from-image' });
    } catch (e) {
      source = await new Promise((resolve, reject) => {
        const img = new Image();
        const url = URL.createObjectURL(file);
        img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
        img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('This photo could not be opened. Try a JPEG or PNG.')); };
        img.src = url;
      });
    }
    const w0 = source.width || source.naturalWidth;
    const h0 = source.height || source.naturalHeight;
    if (!w0 || !h0) throw new Error('This photo could not be opened.');
    const scale = Math.min(1, PHOTO_EDGE / Math.max(w0, h0));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(w0 * scale));
    canvas.height = Math.max(1, Math.round(h0 * scale));
    canvas.getContext('2d').drawImage(source, 0, 0, canvas.width, canvas.height);
    if (source.close) source.close();
    return new Promise((resolve, reject) => canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('The photo could not be prepared.'))), 'image/jpeg', PHOTO_QUALITY));
  }

  const PLATE_NOTE_CHARS = 300; // app/ai/prompts.py PLATE_NOTE_CHARS
  function photoPicker(label, onPicked) {
    const id = uid('ai-photo');
    const input = h('input', { id, type: 'file', accept: 'image/*', capture: 'environment', class: 'ai-file' });
    const preview = h('img', { class: 'ai-photo', alt: '', hidden: true });
    let url = null;
    input.addEventListener('change', () => {
      if (url) URL.revokeObjectURL(url);
      const file = input.files && input.files[0];
      url = file ? URL.createObjectURL(file) : null;
      preview.hidden = !url;
      if (url) { preview.src = url; preview.alt = 'Your photo'; }
      onPicked(file || null);
    });
    sheetEl.addEventListener('close', () => { if (url) URL.revokeObjectURL(url); url = null; }, { once: true });
    // A photo the camera already took (js/scan.js): shown as if it was chosen here.
    const set = (file) => {
      if (url) URL.revokeObjectURL(url);
      url = URL.createObjectURL(file);
      preview.hidden = false;
      preview.src = url;
      preview.alt = 'Your photo';
      onPicked(file);
    };
    return { el: h('div', { class: 'field' }, h('label', { for: id }, label), input), preview, set };
  }

  // `photo`: a photo the Scan camera took or a saved one picked there; it is read at once, with no second tap (owner, 2026-12-20).
  // `noteBox`: the plate's "Tell the AI more" box, sent with each reading of the photo.
  function photoFlow({ kind, title, sub, intro, buttonText, render, trigger, photo = null, noteBox = false }) {
    const { body, foot } = fillSheet(sheetEl, title, sub);
    let file = null;
    let jpeg = null;
    const err = formError();
    const out = h('div', { class: 'ai-results', 'aria-live': 'polite' });
    const picker = photoPicker(photo ? 'Use another photo' : 'Take or choose a photo', (f) => { file = f; jpeg = null; clear(out); clear(err); answers = new Map(); clear(tryBox); tryBox.hidden = true; });
    const noteId = uid('ai-note');
    const noteInput = noteBox ? h('textarea', { id: noteId, rows: '2', maxlength: String(PLATE_NOTE_CHARS), 'aria-describedby': `${noteId}-hint`,
      placeholder: 'e.g. brown rice, about 1 cup; I ate half' }) : null;
    const noteText = () => (noteInput ? noteInput.value.trim() : '');
    // "Add a menu photo" (owner, 2026-12-20): a photo or a screenshot of the dish on the menu. The AI copies the dish and its
    // description into the note, where the person can check it, and the note goes with the meal photo.
    const menuId = uid('ai-menu');
    const menuInput = noteBox ? h('input', { id: menuId, class: 'sr-only', type: 'file', accept: 'image/*' }) : null;
    const menuStatus = h('span', { class: 'hint', role: 'status', 'aria-live': 'polite' });
    const menuPick = h('div', { class: 'ai-menu-pick', role: 'group', 'aria-label': 'Dishes on the menu' });
    if (menuInput) {
      menuInput.addEventListener('change', async () => {
        const f = menuInput.files && menuInput.files[0];
        menuInput.value = '';
        if (!f) return;
        clear(err);
        menuStatus.textContent = 'Reading the menu…';
        try {
          const blob = await prepareJpeg(f);
          const ai = pickFor('photos');
          const answer = await withConsent('photos', () => uploadPhoto('menu', blob, false, null, ai), () => uploadPhoto('menu', blob, true, null, ai), menuBtn);
          if (!answer) { menuStatus.textContent = ''; return; }
          const dishes = answer.status === 'ok' && Array.isArray(answer.dishes) ? answer.dishes : [];
          if (!dishes.length) { menuStatus.textContent = answer.message || 'The menu could not be read.'; return; }
          // A menu shows many dishes: tap the one you ate (owner, 2026-12-20). One dish fills in by itself.
          const use = (d) => {
            clear(menuPick);
            const before = noteInput.value.trim();
            noteInput.value = (before ? `${before}; ${d.text}` : d.text).slice(0, PLATE_NOTE_CHARS);
            menuStatus.textContent = answer.notice || 'The menu is in the note. Check it.';
            noteInput.focus();
          };
          if (dishes.length === 1) { use(dishes[0]); return; }
          menuStatus.textContent = 'Which one did you have?';
          clear(menuPick);
          menuPick.append(...dishes.map((d) => h('button', { class: 'btn secondary', type: 'button', onclick: () => use(d) }, d.dish)));
          menuPick.querySelector('button').focus();
        } catch (e) { menuStatus.textContent = ''; if (!e.handled && !e.cancelled) showError(err, e); }
      });
    }
    const menuBtn = menuInput ? h('label', { class: 'btn secondary', for: menuId, id: 'ai-menu-photo' }, 'Add a menu photo or screenshot') : null;
    const noteField = noteInput ? h('div', { class: 'field' }, h('label', { for: noteId }, 'Tell the AI more (optional)'), noteInput,
      h('span', { class: 'hint', id: `${noteId}-hint` }, 'What the photo can\'t show: what a food is, how much, or what you left. Then tap Read again.'),
      noteScale(noteInput),
      h('div', { class: 'ai-menu-photo' }, menuInput, menuBtn, menuStatus), menuPick,
      // Owner, 2026-12-22: a menu photo shows many dishes; only the one you pick is used.
      h('p', { class: 'hint' }, 'A new photo, a saved one or a screenshot. The AI lists the dishes it reads; tap the one you\'re having and only that one goes in the note.')) : null;
    const ready = async () => {
      if (!file) { showError(err, 'Choose a photo first.'); return null; }
      if (!jpeg) jpeg = await prepareJpeg(file);
      return jpeg;
    };
    const go = button(buttonText, 'primary', async (btn) => {
      clear(err);
      btn.textContent = 'Reading…';
      out.setAttribute('aria-busy', 'true');
      try {
        const blob = await ready();
        if (!blob) return;
        const note = noteText();
        // The AI picked for this photo (none: the Settings order). Its answer is shown under its name.
        const ai = pickFor('photos');
        asked = ai;
        const answer = await withConsent('photos', () => uploadPhoto(kind, blob, false, null, ai, note), () => uploadPhoto(kind, blob, true, null, ai, note), btn);
        if (answer) {
          shown = KH.aiJudge.answeredBy(answer, ai, ticked());
          answers = new Map([[shown, answer]]);
          render(out, answer); drawTry(); showAnswer();
        }
      } catch (e) { if (!e.handled && !e.cancelled) { showError(err, e); drawTry(); } } finally { btn.textContent = answers.size ? 'Read again' : buttonText; out.removeAttribute('aria-busy'); }
    });
    // "Try another AI" (owner, 2026-12-19): read the same photo with each AI the person may pick, compare the answers, and keep
    // the one they like: each answer has its own Save or Add, and only what they press is saved. Cloud asks for consent first.
    const tryBox = h('div', { class: 'ai-try', hidden: true });
    let answers = new Map();
    let shown = null; // the AI whose answer is on the screen
    let asked = null; // the one AI the last reading was sent to, or null for the Settings order
    const ticked = () => [...(picks.get('photos') || [])];
    // On a phone the answer is below the photo and the note: bring it into view.
    const showAnswer = () => { try { (tryBox.hidden ? out : tryBox).scrollIntoView({ block: 'start' }); } catch (e) { /* old browsers */ } };
    const TRY_TEXT = { local: 'Local AI', cloud: 'Cloud AI', own: 'Your own AI', device: 'This device' };
    function drawTry() {
      // Only the AIs ticked for this photo may read it (owner, 2026-12-22), and only those that can read photos.
      // Each is named by itself, and one that answered is not offered again (owner, 2026-12-25). When the first reading failed, the
      // other ticked ones are still offered.
      const done = [...answers.keys()];
      const offered = KH.aiJudge.stillToTry(ticked(), done.length || !asked ? done : [asked]);
      const keys = [...done, ...offered];
      clear(tryBox);
      tryBox.hidden = !keys.length || (!done.length && ticked().length < 2);
      if (tryBox.hidden) return;
      if (done.length) tryBox.append(h('p', { class: 'ai-try-from' }, 'Answer from ', h('b', {}, TRY_TEXT[shown]), '.'));
      if (!offered.length && done.length < 2) return;
      const row = h('div', { class: 'settings-actions ai-try-row', role: 'group', 'aria-label': 'Answers from each AI' });
      for (const key of keys) {
        const have = answers.has(key);
        const b = button(have ? TRY_TEXT[key] : `Try ${TRY_TEXT[key]}`, key === shown ? 'primary' : 'secondary', async (btn) => {
          clear(err);
          if (answers.has(key)) { shown = key; render(out, answers.get(key)); drawTry(); return; }
          btn.textContent = 'Reading…';
          out.setAttribute('aria-busy', 'true');
          try {
            const blob = await ready();
            if (!blob) return;
            const note = noteText();
            const answer = await withConsent('photos', () => uploadPhoto(kind, blob, false, null, key, note), () => uploadPhoto(kind, blob, true, null, key, note), btn);
            if (answer) { answers.set(key, answer); shown = key; render(out, answer); showAnswer(); }
          } catch (e) { if (!e.handled && !e.cancelled) showError(err, e); } finally { out.removeAttribute('aria-busy'); drawTry(); }
        });
        if (key === shown) b.setAttribute('aria-pressed', 'true');
        row.append(b);
      }
      tryBox.append(h('p', { class: 'hint' }, done.length ? 'Try another checked AI on the same photo and keep the answer you like.' : 'Try the same photo with one AI.'), row);
    }
    const what = button('What will be sent?', 'secondary', async (btn) => {
      clear(err);
      try { const blob = await ready(); if (blob) await showSent(await uploadPhoto(kind, blob, true, null, null, noteText()), { trigger: btn }); } catch (e) { showError(err, e); }
    });
    // Retake (owner, 2026-12-20: "if a bad photo is taken its a 1 tap fix"): back to the Scan camera, which takes the next one.
    const retake = photo && KH.scan ? h('button', { class: 'btn secondary', type: 'button', id: uid('ai-retake') }, 'Retake') : null;
    if (retake) retake.addEventListener('click', () => { sheetEl.close(); KH.scan.open({ trigger }); });
    body.append(aiSwitch('photos'), h('div', { class: 'ai-photo-layout' },
      h('div', { class: 'ai-photo-side' }, picker.preview, retake || ''),
      h('div', { class: 'ai-photo-main' }, intro, photo ? '' : picker.el, noteField || '', h('div', { class: 'settings-actions' }, go, what), err, tryBox, out,
        photo ? picker.el : '')));
    foot.append(h('span', { class: 'spacer' }), closeButton(sheetEl));
    if (!photo) { sheets.open(sheetEl, trigger, $('input[type="file"]', body)); return; }
    picker.set(photo);
    sheets.open(sheetEl, trigger, go);
    go.click(); // read at once: the person already chose this photo
  }

  const LABEL_FIELDS = NUTRIENTS.filter((n) => n.key !== 'fluid_ml');
  function openLabel({ trigger = null, photo = null } = {}) {
    photoFlow({
      kind: 'label', title: 'Read a label', sub: 'AI copies the printed numbers; you check them and save.', buttonText: 'Read the label', trigger, photo,
      intro: h('p', { class: 'hint' }, 'Photograph the Nutrition Facts panel and, if it fits, the ingredient list. Nothing is saved until you tap Save.'),
      render: renderLabel,
    });
  }
  function renderLabel(out, answer) {
    clear(out);
    out.append(...answerHead(answer));
    if (!answer.draft) return;
    const d = answer.draft;
    const fromPhoto = new Set(answer.from_photo || []);
    const estimated = new Set(answer.estimated || []);
    const tag = (key) => (estimated.has(key) ? h('span', { class: 'ai-tag est' }, 'estimated') : fromPhoto.has(key) ? h('span', { class: 'ai-tag' }, 'from photo') : null);
    const mk = (key, attrs) => h('input', { id: uid(`ai-l-${key}`), class: fromPhoto.has(key) || estimated.has(key) ? 'from-photo' : null, ...attrs });
    const name = mk('name', { type: 'text', maxlength: '120', value: d.name || '', required: true });
    const desc = mk('serving_desc', { type: 'text', maxlength: '60', value: d.serving_desc || '' });
    const grams = mk('serving_g', { type: 'number', inputmode: 'decimal', min: '0.1', max: '100000', step: '0.1', value: d.serving_g == null ? '' : String(d.serving_g), required: true });
    const nut = {};
    const grid = h('div', { class: 'form-grid nutrient-inputs' });
    for (const n of LABEL_FIELDS) {
      const v = d.nutrients[n.key];
      nut[n.key] = mk(n.key, { type: 'number', inputmode: 'decimal', min: '0', step: 'any', value: v == null ? '' : String(v), placeholder: 'not on the label' });
      grid.append(h('div', { class: 'field' }, h('label', { for: nut[n.key].id }, `${n.label} (${n.unit})`, ' ', tag(n.key)), nut[n.key]));
    }
    const ingId = uid('ai-l-ing');
    const ing = h('textarea', { id: ingId, rows: '3', maxlength: '4000', class: fromPhoto.has('ingredients_text') ? 'from-photo' : null }, d.ingredients_text || '');
    const err = formError();
    const checks = (answer.checks || []).map((c) => h('li', {}, c.message));
    out.append(
      note('caution', h('p', {}, h('strong', {}, answer.notice || 'Check every number against the label before saving.'))),
      checks.length ? h('ul', { class: 'ai-checks' }, checks) : '',
      h('div', { class: 'form-grid' },
        h('div', { class: 'field span-2' }, h('label', { for: name.id }, 'Food name ', tag('name')), name),
        field('Serving', desc), field('Serving weight (g)', grams)),
      h('fieldset', { class: 'field' }, h('legend', {}, 'Nutrients per serving'), grid),
      h('div', { class: 'field' }, h('label', { for: ingId }, 'Ingredients ', tag('ingredients_text')), ing,
        h('span', { class: 'hint' }, 'Saving checks this text for phosphate and potassium additives. Correct it if the AI misread it.')),
      err);
    const saved = h('div', { class: 'ai-saved' });
    const save = button('Save as my food', 'primary', async (btn) => {
      clear(err);
      KH.forms.clearFieldErrors(out);
      const body = { name: name.value.trim(), serving_desc: desc.value.trim() || '1 serving', serving_g: Number(grams.value), nutrients: {}, ingredients_text: ing.value.trim() || null, flags: [] };
      if (!body.name) { KH.forms.fieldError(name, 'Enter the food name.'); name.focus(); return; }
      if (!(body.serving_g > 0)) { KH.forms.fieldError(grams, 'Enter the serving weight in grams (it is on the label, often in brackets).'); grams.focus(); return; }
      for (const n of LABEL_FIELDS) { const v = nut[n.key].value.trim(); body.nutrients[n.key] = v === '' ? null : Number(v); }
      body.nutrients.fluid_ml = null;
      try {
        const food = await api.createFood(body);
        refreshDayCaches();
        btn.hidden = true;
        renderLogIt(saved, food);
      } catch (e) {
        if (e.handled || e.cancelled) return;
        for (const p of KH.forms.splitFieldErrors(e.detail)) {
          const target = p.field === 'name' ? name : p.field === 'serving_g' ? grams : null;
          if (target) KH.forms.fieldError(target, p.message); else showError(err, p.message);
        }
      }
    });
    out.append(h('div', { class: 'settings-actions' }, save), saved);
    const needs = (answer.needs || [])[0];
    if (needs === 'name') setTimeout(() => name.focus(), 0);
    else if (needs === 'serving_g') setTimeout(() => grams.focus(), 0);
  }
  function renderLogIt(box, food) {
    const mealName = uid('ai-log-meal');
    const statusName = uid('ai-log-status');
    const servId = uid('ai-log-serv');
    const servings = h('input', { id: servId, type: 'number', inputmode: 'decimal', min: '0.25', max: '20', step: '0.25', value: '1' });
    const warnings = h('div', { class: 'warnings' });
    ui.renderWarnings(warnings, food.warnings || []);
    const logIt = button('Log it', 'primary', async (btn) => {
      const s = Number(servings.value);
      if (!(s > 0)) { KH.forms.fieldError(servings, 'Enter how many servings.'); return; }
      await api.addEntry({ date: state.date, meal: segValue(box, mealName), food_id: food.id, servings: s, status: segValue(box, statusName) });
      refreshDayCaches();
      btn.textContent = 'Logged';
      toast(`${food.name} logged`);
    });
    clear(box).append(h('p', { class: 'setting-status' }, `Saved "${food.name}" to your foods.`), warnings,
      mealPicker(mealName, state.addMealHint || util.defaultMealForNow()), statusPicker(statusName, util.defaultStatusFor(state.date)),
      field('Servings', servings), h('div', { class: 'settings-actions' }, logIt));
  }

  function openPlate({ trigger = null, photo = null } = {}) {
    photoFlow({
      kind: 'plate', title: 'Meal photo', sub: 'AI names each food and estimates its nutrition. Check it, then add it.', buttonText: 'Find the foods', trigger, photo, noteBox: true,
      intro: h('div', { class: 'settings-note caution ai-plate-banner', role: 'note' }, h('p', {}, h('strong', {}, 'AI estimate from a photo. In studies, portion estimates were off by about a third and too small for big plates. Weigh or measure when it matters, and do not dose insulin from this alone.'))),
      render: renderPlate,
    });
  }
  // The AI's own estimate of a dish (owner, 2026-12-24: "if I am eating out its not going to be there. also it needs to give
  // nutrition values"). It is one choice next to the matches from the food list, marked "AI estimate", and every number can be
  // changed. Adding it saves it as one of your foods, so it is there next time. With no numbers from the AI they can be typed.
  const EST_LINE = ['calories_kcal', 'carbs_g', 'protein_g', 'sodium_mg', ...(ui && ui.GENERAL ? [] : ['potassium_mg', 'phosphorus_mg'])];
  const EST_FIELDS = NUTRIENTS.filter((n) => n.key !== 'fluid_ml');
  function numbersText(nutrients, servings) {
    return EST_LINE.map((k) => {
      const v = nutrients ? nutrients[k] : null;
      const n = NUT[k];
      const amount = v == null ? null : `${fmtNum(v * (servings > 0 ? servings : 1), k)} ${n.unit}`;
      if (k === 'calories_kcal') return amount || 'Calories not known';
      return `${n.short || n.label} ${amount || 'not known'}`;
    }).join(' · ');
  }
  function estimateBox(draft, onChange) {
    const d = draft || { name: '', serving_desc: '1 portion', serving_g: null, nutrients: {}, checks: [] };
    const has = d.nutrients && d.nutrients.calories_kcal != null && d.serving_g;
    const name = h('input', { id: uid('ai-e-name'), type: 'text', maxlength: '120', value: d.name || '' });
    const grams = h('input', { id: uid('ai-e-g'), type: 'number', inputmode: 'decimal', min: '1', max: '5000', step: 'any', value: d.serving_g == null ? '' : String(d.serving_g) });
    const nut = {};
    const grid = h('div', { class: 'form-grid nutrient-inputs' });
    for (const n of EST_FIELDS) {
      const v = d.nutrients ? d.nutrients[n.key] : null;
      nut[n.key] = h('input', { id: uid(`ai-e-${n.key}`), type: 'number', inputmode: 'decimal', min: '0', step: 'any', value: v == null ? '' : String(v), placeholder: 'not known' });
      grid.append(field(`${n.label} (${n.unit})`, nut[n.key]));
    }
    const values = () => Object.fromEntries(EST_FIELDS.map((n) => { const v = nut[n.key].value.trim(); return [n.key, v === '' ? null : Number(v)]; }));
    const checks = (d.checks || []).map((c) => h('li', {}, c.message));
    const el = h('details', { class: 'ai-estimate' }, h('summary', {}, has ? 'Change the name, weight or numbers' : 'Fill in the numbers'),
      h('p', { class: 'hint' }, 'For the whole portion. These are guesses, and AI is furthest off on sodium and potassium. Leave a box empty when you do not know.'),
      checks.length ? h('ul', { class: 'ai-checks' }, checks) : '',
      h('div', { class: 'form-grid' }, h('div', { class: 'span-2' }, field('Name', name)), field('Total weight (g)', grams)), grid);
    if (!has) el.open = true;
    el.addEventListener('input', () => onChange());
    let saved = null; // { key, food }: a second try after a failed save does not make the food twice
    return {
      el, values,
      one: () => Number(grams.value) || 0,
      // The saved food, or null when a box has to be filled in first (it is then marked and focused).
      save: async () => {
        el.open = el.open || !name.value.trim() || !(Number(grams.value) > 0);
        if (!name.value.trim()) { KH.forms.fieldError(name, 'Enter a name.'); name.focus(); return null; }
        if (!(Number(grams.value) > 0)) { KH.forms.fieldError(grams, 'Enter about how much it weighed, in grams.'); grams.focus(); return null; }
        const bad = EST_FIELDS.find((n) => nut[n.key].value.trim() !== '' && !(Number(nut[n.key].value) >= 0));
        if (bad) { el.open = true; KH.forms.fieldError(nut[bad.key], 'Enter a number, or leave it empty.'); nut[bad.key].focus(); return null; }
        const g = Number(grams.value);
        const body = { name: name.value.trim(), brand: d.brand || 'AI estimate', serving_desc: `1 portion (about ${Math.round(g)} g)`, serving_g: g,
          nutrients: { ...values(), fluid_ml: null }, flags: [] };
        const key = JSON.stringify(body);
        if (!saved || saved.key !== key) saved = { key, food: await api.createFood(body) };
        return saved.food;
      },
    };
  }
  // A food the AI named that is not in the person's food list: one tap closes the sheet and searches for it in Add
  // (owner, 2026-12-18: the plate photo said "Tick at least one food" for a ticked food with no match).
  function searchButton(name) {
    const b = h('button', { class: 'btn secondary small', type: 'button' }, `Search for "${name}"`);
    b.addEventListener('click', () => {
      sheetEl.close();
      KH.router.show('add');
      const q = $('#food-search');
      if (!q) return;
      q.value = name;
      q.dispatchEvent(new Event('input', { bubbles: true }));
      q.focus({ preventScroll: true });
    });
    return b;
  }
  function renderPlate(out, answer) {
    clear(out);
    out.append(...answerHead(answer));
    if (answer.status !== 'ok') return;
    const banner = $('#sheet-ai .ai-plate-banner strong');
    if (answer.banner && banner) banner.textContent = answer.banner; // the server's wording, shown once
    const rows = [];
    for (const item of answer.items || []) {
      const tick = h('input', { type: 'checkbox', id: uid('ai-p-tick'), checked: item.ticked || !item.candidates.length });
      const select = h('select', { id: uid('ai-p-food') }, item.candidates.map((c) => h('option', { value: String(c.food.id) }, `${c.food.name} (${c.food.serving_desc})`)),
        h('option', { value: 'estimate' }, `AI estimate: ${item.name}`));
      const servings = h('input', { id: uid('ai-p-serv'), type: 'number', inputmode: 'decimal', min: '0.25', max: '20', step: '0.25', value: String((item.candidates[0] && item.candidates[0].servings) || 1) });
      const numbers = h('p', { class: 'ai-numbers', role: 'status' });
      const row = { tick, select, servings, item };
      row.picked = () => (select.value === 'estimate' ? null : item.candidates[select.selectedIndex].food);
      row.estimate = estimateBox(item.estimate || { name: item.name, serving_g: item.grams_estimate, nutrients: {} }, () => draw());
      row.one = () => (row.picked() ? Number(row.picked().serving_g) : row.estimate.one());
      const draw = () => {
        const f = row.picked();
        row.estimate.el.hidden = !!f;
        numbers.textContent = `${numbersText(f ? f.nutrients : row.estimate.values(), Number(servings.value))}${f ? '' : ' · AI estimate'}`;
      };
      select.addEventListener('change', () => { const c = item.candidates[select.selectedIndex]; servings.value = String((c && c.servings) || 1); draw(); });
      servings.addEventListener('input', draw);
      const head = check(`${item.name}${item.portion_text ? ` · ${item.portion_text}` : ''}`, tick, `AI was ${CONFIDENCE_TEXT[item.confidence] || item.confidence}`);
      const box = h('div', { class: 'ai-parse-item' }, head,
        h('div', { class: 'form-grid' }, item.candidates.length ? h('div', { class: 'span-2' }, field('Food', select)) : null, field('Servings', servings)), numbers, row.estimate.el,
        item.candidates.length ? null : searchButton(item.name));
      draw();
      rows.push(row);
      out.append(box);
    }
    const scaleBox = plateScale(rows);
    if (scaleBox) out.append(scaleBox);
    const mealName = uid('ai-plate-meal');
    const statusName = uid('ai-plate-status');
    const err = formError();
    const add = button('Add selected', 'primary', async (btn) => {
      clear(err);
      const meal = segValue(out, mealName);
      const st = segValue(out, statusName);
      const entries = [];
      for (const r of rows) {
        if (!r.tick.checked) continue;
        const s = Number(r.servings.value);
        if (!(s > 0 && s <= 20)) { showError(err, 'Servings must be between 0.25 and 20.'); r.servings.focus(); return; }
        const food = r.picked() || await r.estimate.save();
        if (!food) return;
        entries.push({ date: state.date, meal, food_id: food.id, servings: s, status: st });
      }
      if (!entries.length) { showError(err, 'Check at least one food.'); return; }
      await api.logBatch(entries);
      refreshDayCaches();
      btn.textContent = `Added ${entries.length}`;
      toast(`Added ${entries.length} ${entries.length === 1 ? 'food' : 'foods'}${st === 'planned' ? ' as planned. Mark them eaten on Today' : ''}`);
    });
    out.append(mealPicker(mealName, state.addMealHint || util.defaultMealForNow()), statusPicker(statusName, util.defaultStatusFor(state.date)), err,
      h('div', { class: 'settings-actions' }, add));
  }

  // The kitchen scale on a meal photo (owner, 2026-12-20: "the option to use the scale"): put one food on the scale and its weight
  // fills in that food's servings, from the matched food's serving weight. Shown only when a scale answers (js/views/scale.js).
  function plateScale(rows) {
    const weighable = rows;
    if (!weighable.length || !KH.scale || typeof KH.scale.bind !== 'function') return null;
    const p = uid('ai-plate');
    const which = h('select', { id: `${p}-which` }, weighable.map((r, i) => h('option', { value: String(i) }, r.item.name)));
    const box = h('div', { class: 'ai-plate-scale' },
      h('button', { type: 'button', class: 'link-btn scale-open', id: `${p}-scale-open`, hidden: true }, 'Weigh a food on the kitchen scale'),
      h('div', { class: 'scale-panel', id: `${p}-scale`, hidden: true },
        field('Which food is on the scale', which),
        h('div', { class: 'scale-weight', id: `${p}-scale-weight`, 'aria-hidden': 'true' }, '– g'),
        h('p', { class: 'scale-status', id: `${p}-scale-status`, role: 'status', 'aria-live': 'polite' }),
        h('div', { class: 'scale-actions' },
          h('button', { type: 'button', class: 'btn secondary', id: `${p}-scale-tare` }, 'Zero'),
          h('button', { type: 'button', class: 'btn secondary', id: `${p}-scale-take`, hidden: true }, 'Take over'),
          h('button', { type: 'button', class: 'btn secondary', id: `${p}-scale-done` }, 'Done'))));
    // bind() finds its parts by id, so the box must be in the page first.
    queueMicrotask(() => {
      if (!document.contains(box)) return;
      const r0 = () => weighable[Number(which.value) || 0];
      const bound = KH.scale.bind({
        dlg: sheetEl, field: r0().servings, prefix: p,
        put: (grams) => {
          const r = r0();
          const one = r.one();
          if (!(one > 0)) return null;
          const n = Math.round((grams / one) * 100) / 100;
          if (!(n >= 0.25 && n <= 20)) return null;
          r.servings.value = String(n);
          r.servings.dispatchEvent(new Event('input')); // its numbers follow
          r.tick.checked = true;
          return `${grams.toFixed(1)} g of ${r.item.name} is ${n} ${n === 1 ? 'serving' : 'servings'}. Filled in.`;
        },
      });
      if (bound) bound.sheetOpened();
    });
    return box;
  }

  // The kitchen scale for the meal photo's note (owner, 2026-12-22: "there is no use scale option for the scan"): weigh the food,
  // even one not in your foods yet, and its weight goes into the note for the AI. Shown only when a scale answers.
  function noteScale(noteInput) {
    if (!KH.scale || typeof KH.scale.bind !== 'function') return '';
    const p = uid('ai-note');
    const box = h('div', { class: 'ai-plate-scale' },
      h('button', { type: 'button', class: 'link-btn scale-open', id: `${p}-scale-open`, hidden: true }, 'Use the kitchen scale'),
      h('div', { class: 'scale-panel', id: `${p}-scale`, hidden: true },
        h('div', { class: 'scale-weight', id: `${p}-scale-weight`, 'aria-hidden': 'true' }, '– g'),
        h('p', { class: 'scale-status', id: `${p}-scale-status`, role: 'status', 'aria-live': 'polite' }),
        h('div', { class: 'scale-actions' },
          h('button', { type: 'button', class: 'btn secondary', id: `${p}-scale-tare` }, 'Zero'),
          h('button', { type: 'button', class: 'btn secondary', id: `${p}-scale-take`, hidden: true }, 'Take over'),
          h('button', { type: 'button', class: 'btn secondary', id: `${p}-scale-done` }, 'Done'))));
    queueMicrotask(() => {
      if (!document.contains(box)) return;
      const bound = KH.scale.bind({
        dlg: sheetEl, field: noteInput, prefix: p,
        put: (grams) => {
          const said = `on the scale: ${Math.round(grams)} g`;
          const before = noteInput.value.trim().replace(/;?\s*on the scale: \d+ g$/, '');
          noteInput.value = (before ? `${before}; ${said}` : said).slice(0, PLATE_NOTE_CHARS);
          return `${Math.round(grams)} g is in the note. Tap Read again.`;
        },
      });
      if (bound) bound.sheetOpened();
    });
    return box;
  }

  // What the Scan button offers besides the barcode: the same answer that drew the AI buttons, never a guess.
  async function photoOptions() {
    let st;
    try { st = await status(); } catch (e) { return {}; }
    if (!st || !st.enabled || !st.available) return {};
    const f = st.features || {};
    return { label: !!f.label, plate: !!f.plate, recipe: !!f.recipe_photo };
  }

  // ---------------------------------------------------------------------------
  // The Add view's AI buttons (#ai-add-slot)
  // ---------------------------------------------------------------------------
  async function renderAddSlot() {
    const slot = $('#ai-add-slot');
    if (!slot) return;
    const st = await status();
    clear(slot);
    // The iPhone app: a photo of a meal (or a label) only goes to the paired server's AI, so say where it comes from.
    const photoLine = () => {
      if (!DEVICE || (st && st.features && st.features.plate)) return null;
      const why = PHOTO_NOT_HERE[st && st.phone ? st.phone.photos || 'server_off' : 'not_paired'];
      return why ? h('p', { class: 'muted small ai-photo-where', id: 'ai-photo-where' }, why) : null;
    };
    if (!st || !st.enabled) {
      const line = photoLine();
      if (line) slot.append(line);
      slot.hidden = !line;
      return;
    }
    if (!st.available) {
      // Off by default for each person. One button turns it on right here (owner, 2026-12-19: "i didnt see where the AI photo
      // button is"); the Cloud consent sheet still asks before anything leaves the home network.
      const turnOn = async () => {
        try { await api.updateMe({ opt_in: true }); forget(); KH.toast('AI features are on. You can turn them off in Settings.'); renderAddSlot(); }
        catch (e) { if (!e.handled) KH.toastError(e); }
      };
      slot.append(h('p', { class: 'muted small' }, st.reason === 'not_opted_in' ? 'AI can read a label or a photo of your plate. It is off for you. ' : `${st.message || 'AI is not available.'} `,
        st.reason === 'not_opted_in' ? h('button', { class: 'btn secondary', type: 'button', id: 'ai-turn-on', onclick: turnOn }, 'Turn on AI') : null));
      slot.hidden = false;
      return;
    }
    const f = st.features || {};
    const btns = [];
    if (f.next_meal) btns.push(h('button', { class: 'btn secondary', type: 'button', onclick: (e) => openIdeas({ trigger: e.currentTarget }) }, 'AI meal ideas'));
    if (f.parse_meal) btns.push(h('button', { class: 'btn secondary', type: 'button', onclick: (e) => openDescribe({ trigger: e.currentTarget }) }, 'Describe a meal (AI)'));
    // A label or plate photo is under the Scan button (js/scan.js, photoOptions below), with the barcode.
    slot.append(...btns);
    if (st.remaining_today != null) slot.append(h('span', { class: 'muted small ai-left' }, `${st.remaining_today} shared AI calls left today`));
    const line = photoLine();
    if (line) slot.append(line);
    slot.hidden = !btns.length && !line;
  }
  // Why the iPhone app has no "Plate photo (AI)" now (js/mock/ai.js serverReason). The iPhone's own model reads photos only on
  // iOS 27 (note 39 §6.6); when it can, the button is there and this line is not shown.
  const PHOTO_NEEDS = `A photo of your meal or of a label needs your ${(KH.brand && KH.brand.name) || 'Kidney Health'} server's AI, your own AI key with photos turned on, or Apple's on-device AI on iOS 27.`;
  const OWN_KEY_PLACE = 'Settings → This device → Apple Health and server → Keys and services';
  const PHOTO_NOT_HERE = {
    own_photos_off: `${PHOTO_NEEDS} To send photos to your own AI key, turn on "Also send meal and label photos to this AI" in ${OWN_KEY_PLACE}.`,
    not_paired: `${PHOTO_NEEDS} With no server, add your own AI key and turn on photos in ${OWN_KEY_PLACE}.`,
    not_both_ways: `${PHOTO_NEEDS} This iPhone's token only sends your log. Make a token for the iPhone app, both ways, and pair again in Settings → This device → Apple Health and server.`,
    offline: `${PHOTO_NEEDS} Your server could not be reached just now. Try again later.`,
    device_only: `${PHOTO_NEEDS} You chose to use only this iPhone's AI in Settings → AI features.`,
    not_synced: `${PHOTO_NEEDS} Check Settings → This device → Apple Health and server.`,
    not_opted_in: `${PHOTO_NEEDS} AI features are off for you on your server. Turn them on in Settings → AI features.`,
    server_off: `${PHOTO_NEEDS} Your server does not offer it now. Your server's admin can turn on photos.`,
  };

  // ---------------------------------------------------------------------------
  // Settings → AI features
  // ---------------------------------------------------------------------------
  const isAdmin = () => !!(state.me && state.me.role === 'admin');
  // The first thing Settings → AI features says, whatever the server's state: what an AI is, that it can be wrong, and where to
  // read where it runs (the list "Where each AI feature runs" below, from the server's routing).
  const WHAT_AI_IS = 'These features use an AI language model, a computer program that writes text. It can be wrong and it is not '
    + 'medical advice. It is not allowed to give insulin or medicine doses, and the app checks its answers.';
  const WHERE_AI_RUNS = ' "Where each AI feature runs" below says whether it runs on an AI on your own server or network, or at a cloud AI company.';
  const whatAiIs = (where) => h('p', { class: 'hint ai-what', id: 'set-ai-what' }, where ? WHAT_AI_IS + WHERE_AI_RUNS : WHAT_AI_IS);

  // Renders overlap (the view is shown while an admin's AI switch change asks for a fresh one): each builds
  // its parts first and only the newest, after its last await, replaces the slot, so nothing shows twice.
  let settingsRender = 0;
  async function renderSettings() {
    const body = $('#set-ai-body');
    const slot = body && $('#set-ai-slot', body);
    if (!slot) return;
    const ticket = ++settingsRender;
    const current = () => ticket === settingsRender;
    for (const el of Array.from(body.children)) if (el !== slot) el.remove(); // the M1 placeholder text
    body.dataset.filled = '1';
    if (!slot.childElementCount) slot.append(h('p', { class: 'muted small' }, 'Loading…')); // a refresh keeps what is shown until it is ready
    if (DEVICE) {
      let me;
      try { me = await api.me(); } catch (err) {
        if (current()) clear(slot).append(h('p', { class: 'form-error' }, `Could not load this: ${err.detail || err.message}`));
        return;
      }
      if (current()) slot.replaceChildren(whatAiIs(false), ...devicePart(me));
      return;
    }
    if (MOCK) {
      clear(slot).append(whatAiIs(false), h('p', { class: 'setting-status' }, h('span', { class: 'state-pill off' }, 'Not in the preview')),
        h('p', {}, `Optional AI features run in the installed app, with an AI your admin sets up and only after you turn them on. The ${PREVIEW ? 'preview' : 'demo'} never sends anything to an AI.`));
      return;
    }
    let me;
    try { me = await api.me(); } catch (err) {
      if (current()) clear(slot).append(h('p', { class: 'form-error' }, `Could not load this: ${err.detail || err.message}`));
      return;
    }
    if (!current()) return;
    const parts = [whatAiIs(!!me.enabled)];
    if (me.enabled) parts.push(setupIntro());
    if (!me.enabled) {
      parts.push(h('p', { class: 'setting-status' }, h('span', { class: 'state-pill off' }, 'Off on this server')),
        h('p', {}, 'Optional AI help (meal ideas, describing a meal, reading a label from a photo) is switched off on this server. Nothing you log is sent to an AI service.'));
      if (isAdmin()) parts.push(h('p', { class: 'hint' }, 'Admins: switch "Optional AI features" on in Server administration → Server settings (or AI_ENABLED), and set up a provider under AI providers there (docs/ai.md).'));
    } else {
      parts.push(personalPart(me));
    }
    // v0.3.1: the shared providers are set up in Server administration (renderAdmin below), not here.
    if (isAdmin() && me.enabled) parts.push(h('p', { class: 'hint' }, 'Admins: the shared AI providers are set up in Server administration → AI providers.'));
    if (current()) slot.replaceChildren(...parts);
  }

  // Device mode (the iPhone app with no server): Apple's on-device model, and one switch. Nothing is sent anywhere, so there is no
  // provider, key, consent or activity list; prompts and answers are not kept.
  const DEVICE_TEXT = 'Describe a meal, meal ideas, AI order, AI swaps, AI day plans, AI recipes and reading the text of a lab report PDF '
    + 'use Apple\'s on-device model. '
    + 'On iOS 27 it also reads a photo of your plate or of a label. It runs on this iPhone: nothing you write, read or photograph is '
    + 'sent to any company or server, and the questions and answers are not kept. It can only look at a short list, so meal ideas, AI order '
    + 'and recipes choose from fewer of your foods. The app checks every answer, and you check each line before anything is saved.';
  // Design note 39 §6.1: with a token both ways, the server's AI runs what it can; this iPhone's runs the rest. The person may
  // choose to use only this iPhone's AI.
  const WHERE_TEXT = { server: 'your server\'s AI', iphone: 'this iPhone\'s AI', own: 'your own key' };
  const whereText = (w, p) => (w === 'own' && p.own_key ? (p.own_key.custom ? `your own AI at ${p.own_key.host}` : `your own key with ${p.own_key.label}`) : WHERE_TEXT[w]);
  // Where each feature runs now (server, own key, this iPhone), for anyone: with a server, an own key, or neither.
  function whereList(p) {
    const rows = Object.entries(p.where || {}).filter(([, w]) => w).map(([f, w]) => h('li', {}, `${(p.labels || {})[f] || f}: ${whereText(w, p)}`));
    if (!rows.length) return h('p', { class: 'hint' }, 'No AI feature can run just now. Add your own AI in Keys and services, or turn on Apple Intelligence in this device\'s Settings.');
    const list = h('ul', { class: 'list', id: 'set-ai-where' }, ...rows);
    // AI swaps and AI day plans use this iPhone's own log, so they never go to the server (js/mock/ai.js PHONE_ONLY_MODES).
    return (p.where || {}).meal_ideas !== 'server' ? list : h('div', {}, list, h('p', { class: 'hint', id: 'set-ai-swap-plan' },
      'AI swaps and AI day plans use this iPhone\'s AI or your own key, not your server\'s, because they work on this iPhone\'s own log.'));
  }
  // The person's own AI key (js/mock/ai.js; the key is set in the iPhone app, never in the page).
  function ownKeyPart(me) {
    const p = me.phone || {};
    const k = p.own_key;
    const uses = k && `Ask, describing a meal, meal ideas and AI recipes${k.photos ? ', and photos of a meal or a label,' : ''} can use `
      + `${k.custom ? `the AI at ${k.host}` : `${k.label} (${k.host}) with your own key`}${p.both_ways ? ' when your server\'s AI cannot' : ''}.`;
    return [subtitle('Your own AI'),
      h('p', { id: 'set-ai-own-key' }, k
        ? `${uses} Lab reports, and anything with your name or date of birth, are never sent to it.`
          + `${k.photos ? '' : ' Photos are not sent to it unless you turn that on.'} Change it in ${OWN_KEY_PLACE}.`
        : `You can add your own key from OpenAI, OpenRouter or Nous Portal, or type the address of an AI you run, in ${OWN_KEY_PLACE}. No server is needed.`)];
  }
  function phonePart(me) {
    const p = me.phone;
    if (!p || !p.both_ways) return [];
    const err = formError();
    const msg = statusMsg();
    const only = h('input', { type: 'checkbox', id: uid('ai-device-only'), checked: !!p.device_only });
    only.addEventListener('change', async () => {
      clear(err);
      try {
        await KH.mock.aiDevice.setOnly(only.checked);
        forget();
        msg.textContent = only.checked ? 'Only this iPhone\'s AI is used.' : 'Your server\'s AI is used where it can be.';
        renderSettings();
        renderAddSlot();
      } catch (e) { only.checked = !only.checked; if (!e.handled) showError(err, e); }
    });
    return [subtitle('Your server\'s AI'),
      h('p', {}, `This iPhone is paired with ${p.server} both ways. A feature uses your server's AI when your server can be reached and offers it, `
        + 'with the choices and consent you made there. Otherwise it uses your own AI, then this device\'s own AI, where they can. A lab report goes '
        + 'only to an AI on your own network or on this iPhone, never to a company\'s AI.'),
      whereList(p),
      // The ticks (This device, Local, Cloud) when there is a choice to make, for every feature and then one by one; the old tick
      // box when there is not.
      ...(switchKeys(me).length ? [mountSwitch(h('div', { id: 'set-ai-switch' })), routeChoicePart(me)].filter(Boolean)
        : [check('Use only this iPhone\'s AI', only, 'Nothing you write is sent to any AI, not your server\'s and not your own key. Features this iPhone\'s AI cannot do are off.')]),
      msg, err];
  }
  function devicePart(me) {
    const d = me.device || {};
    if (!me.enabled && me.phone && me.phone.both_ways) return [...phonePart(me), ...ownKeyPart(me)];
    if (!me.enabled) {
      return [h('p', { class: 'setting-status' }, h('span', { class: 'state-pill off' }, 'Not available on this iPhone')),
        h('p', {}, d.message || 'Apple\'s on-device AI is not available on this iPhone, so the AI features are off. Everything else works.'),
        ...ownKeyPart(me)];
    }
    const msg = statusMsg();
    const err = formError();
    const opt = h('input', { type: 'checkbox', id: uid('ai-opt'), checked: !!me.settings.opt_in });
    opt.addEventListener('change', async () => {
      clear(err);
      try {
        await api.updateMe({ opt_in: opt.checked });
        forget();
        msg.textContent = opt.checked ? 'AI features are on.' : 'AI features are off.';
        renderAddSlot();
        if (!(me.phone || {}).both_ways) { const list = $('#set-ai-where-box'); if (list) api.me().then((fresh) => list.replaceChildren(whereList(fresh.phone || {}))).catch(() => {}); }
      } catch (e) { opt.checked = !opt.checked; if (!e.handled) showError(err, e); }
    });
    const p = me.phone || {};
    // Owner, 2026-12-22: the tick read as "on-device AI only" and said the AI features were off while the server's AI worked. It is
    // the one switch for this person's AI everywhere: the server's, their own key and this device's.
    const noDevice = p.both_ways ? 'This device can\'t run Apple\'s on-device AI. Your server\'s AI still works.'
      : (d.message || 'Apple\'s on-device AI is not available on this iPhone.');
    return [h('p', {}, d.available ? DEVICE_TEXT : noDevice),
      check('Use AI features', opt, 'Turns AI on or off for you everywhere: your server\'s AI, your own AI key and this device\'s AI. '
        + 'The app\'s own rules always run first. The AI never gives insulin or medicine doses.'), msg, err,
      ...(p.both_ways ? phonePart(me) : [subtitle('Where each AI feature runs'), h('div', { id: 'set-ai-where-box' }, whereList(p))]), ...ownKeyPart(me)];
  }

  // "How AI help is set up": the three questions of docs/ai.md ("The setup in three questions") and the handbook's
  // "How the setup fits together", in a person's words (v0.3.1). Closed by default; the choices follow below it.
  function setupIntro() {
    const more = KH.learn ? KH.learn.link('pages', 'ai', { text: 'Learn: Optional AI' }) : null;
    return h('details', { class: 'settings-details ai-setup', id: 'set-ai-setup' },
      h('summary', {}, 'How AI help is set up: three questions'),
      h('ol', { class: 'ai-setup-list' },
        h('li', {}, h('b', {}, 'Which model answers? '),
          'Your admin chooses it: a model that runs at home, or a company\'s AI service. If your admin allows it, '
          + 'you can use your own key with a company\'s service instead (My own AI provider, below).'),
        h('li', {}, h('b', {}, 'What may it do? '),
          'Only what you switch on below: meal ideas, swaps and day plans made from foods the app\'s rules already allowed '
          + '(and checked again), turning what you describe into search words, reading a label photo into a draft you check '
          + 'and, if your admin allows it, naming the foods in a plate photo or answering a short question in the AI assistant (the app checks '
          + 'every answer before you see it). It cannot give insulin or medicine doses. The AI assistant can propose saving food or a recipe; '
          + 'by default nothing is saved until you press Save, and you can choose to trust it to save without asking if your admin allows that.'),
        h('li', {}, h('b', {}, 'Whose key pays, and who can read the request? '),
          'With the server\'s shared provider, the server\'s key pays and your admin can read what is sent. With your own key, '
          + 'your account at that company pays. Before you start, the consent step says where requests go, and '
          + '“What will be sent?” shows each request before it leaves.')),
      more ? h('p', { class: 'notes-learn' }, more) : null);
  }

  // ---------------------------------------------------------------------------
  // How much the person trusts the assistant to save (docs/dev/plans/assistant-step2.md "Part C")
  // ---------------------------------------------------------------------------
  const TRUST_CHOICES = [
    ['ask', 'Ask me before every save (recommended)',
      'The AI assistant shows a card with what it would save. Nothing is saved until you press Save.'],
    ['conversation', 'Trust it for this conversation',
      'The AI assistant saves food and recipes without asking while you chat. You turn this on in Ask AI; it ends when you start a new conversation or after 12 hours.'],
    ['always', 'Trust it always',
      'The AI assistant saves food and recipes without asking, every time, until you change this.'],
  ];
  const TRUST_DONE = {
    ask: 'The AI assistant will ask you before every save.',
    conversation: 'The AI assistant can be trusted for one conversation at a time. Turn it on in Ask AI.',
    always: 'The AI assistant will save food and recipes without asking you. Each save can be undone.',
  };
  const TRUST_WARNING = 'The AI assistant will save food and recipes without asking you first. It can pick the wrong food or the wrong amount.';
  const TRUST_POINTS = [
    'Every number still comes from the app. The low and emergency rules and the dose checks always stay on.',
    'You can undo each save, from the chat or from Today.',
    'Photo and label readings are always shown to you to check first.',
  ];
  const TRUST_SCOPE = {
    conversation: 'This lasts for one conversation: it ends when you start a new conversation or after 12 hours.',
    always: 'This stays on until you change it here.',
  };
  // The warning sheet. Resolves true only when "I understand, trust it" is pressed; closing it any other way (Keep asking
  // me, Escape, the close button) is false and changes nothing. The focus starts on the safe button.
  async function confirmTrust(kind, trigger) {
    if (!trustEl) return false;
    const { body, foot } = fillSheet(trustEl, 'Trust the AI assistant to save for you?',
      kind === 'always' ? 'Trust it always' : 'Trust it for this conversation');
    body.append(note('caution', h('p', {}, TRUST_WARNING)),
      h('ul', { class: 'trust-points' }, TRUST_POINTS.map((t) => h('li', {}, t))),
      h('p', { class: 'hint' }, TRUST_SCOPE[kind] || ''));
    const keep = h('button', { class: 'btn secondary', type: 'button' }, 'Keep asking me');
    keep.addEventListener('click', () => trustEl.close());
    const ok = h('button', { class: 'btn primary', type: 'button' }, 'I understand, trust it');
    foot.append(h('span', { class: 'spacer' }), keep, ok);
    return awaitChoice(trustEl, ok, trigger, keep);
  }

  // The choice in Settings → AI features. `save(patch, text)` is the section's own saver; the server writes the
  // activity-log row for every change. Shown only while the admin has the Ask chat on.
  function trustPart(me, save) {
    const current = () => (me.settings && me.settings.trust) || 'ask';
    const allowed = !!me.trusted_saves_allowed;
    const name = uid('ai-trust');
    const fs = h('fieldset', { class: 'field ai-trust', id: 'set-ai-trust' }, h('legend', {}, 'How much do you trust the AI assistant?'));
    fs.append(h('p', { class: 'hint' }, 'This is about the AI assistant (Ask AI). Photo and label readings are always shown to you to check, whatever you choose.'));
    const radios = new Map();
    const show = () => { for (const [value, radio] of radios) radio.checked = value === current(); };
    for (const [value, label, hint] of TRUST_CHOICES) {
      const id = uid('ai-trust-opt');
      const radio = h('input', { type: 'radio', name, id, value, checked: value === current(), disabled: value !== 'ask' && !allowed });
      radio.addEventListener('change', async () => {
        if (!radio.checked || value === current()) return;
        if (value !== 'ask' && !(await confirmTrust(value, radio))) { show(); return; }
        try {
          await save({ trust: value }, TRUST_DONE[value]);
          me.settings.trust = value;
          if (KH.views.ask && typeof KH.views.ask.endTrust === 'function') KH.views.ask.endTrust(); // a changed choice ends any trusted conversation
        } catch (e) { /* shown by save */ }
        show();
      });
      radios.set(value, radio);
      fs.append(check(label, radio, hint));
    }
    if (!allowed) {
      const kept = TRUST_CHOICES.find((c) => c[0] === current())[1].replace(' (recommended)', '');
      fs.append(note('caution', h('p', {}, current() === 'ask'
        ? 'Your admin has not turned on trusted saves, so the AI assistant always asks you before it saves.'
        : `Your admin turned trusted saves off, so the AI assistant asks you before every save for now. Your choice (${kept}) is kept and applies again if your admin turns it back on.`)));
    }
    return fs;
  }

  // Server administration → AI providers (admins only). Overlapping renders keep only the newest, as above.
  let adminRender = 0;
  async function renderAdmin() {
    const body = $('#set-admin-ai-body');
    if (!body) return;
    if (!isAdmin()) { clear(body); return; }
    const ticket = ++adminRender;
    if (MOCK) {
      clear(body).append(h('p', {}, `AI providers are set up in the installed app. The ${PREVIEW ? 'preview' : 'demo'} never sends anything to an AI service.`));
      return;
    }
    // auth.require_two_step_admins (design note 17 §10): an admin without two-step sign-in gets 403 from every admin route; the
    // page above already says why (js/views/settings.js renderAdminFrame), so this part asks for nothing.
    const two = await request('GET', '/api/me/totp').catch(() => null);
    if (two && two.required && !two.enabled) { if (ticket === adminRender) clear(body); return; }
    if (!body.childElementCount) body.append(h('p', { class: 'muted small' }, 'Loading…'));
    const part = await adminPart();
    if (ticket === adminRender) body.replaceChildren(part);
  }
  // After a provider change both the person's choices (Settings) and the admin list change.
  function refreshProviders() {
    renderSettings().catch((e) => console.warn('AI settings:', e));
    renderAdmin().catch((e) => console.warn('AI providers:', e));
  }

  function personalPart(me) {
    const wrap = h('div', { class: 'settings-body' });
    const msg = statusMsg();
    const err = formError();
    const s = me.settings;
    const save = async (patch, text) => {
      clear(err);
      try { await api.updateMe(patch); forget(); msg.textContent = text; renderAddSlot(); } catch (e) { if (!e.handled) showError(err, e); throw e; }
    };
    if (me.route_choice && me.route_choice.local && me.route_choice.cloud) {
      const box = h('div', { id: 'set-ai-switch' });
      wrap.append(mountSwitch(box));
    }
    const optId = uid('ai-opt');
    const opt = h('input', { type: 'checkbox', id: optId, checked: s.opt_in });
    opt.addEventListener('change', () => save({ opt_in: opt.checked }, opt.checked ? 'AI features are on for you.' : 'AI features are off for you. Nothing is sent.').catch(() => { opt.checked = !opt.checked; }));
    wrap.append(check('Use AI features', opt, 'Off by default. The app\'s own rules always run first and check every AI idea.'));

    // Provider choice. Once the admin has set up routing, which shared provider serves a feature is the admin's decision
    // (the lines below say where each runs); the person's choice is then the server's AI or their own provider.
    const routed = !!(me.routing && me.routing.mode === 'routed');
    const choices = [];
    if (routed && me.shared.length) choices.push(['auto', 'The server\'s AI', 'Your admin decides which AI each feature uses (below).']);
    else for (const p of me.shared) {
      choices.push([`shared:${p.id}`, `${p.label} (${p.host})`, `${p.policy}${p.usable ? '' : ' Switched off until its connection test passes.'}`]);
    }
    if (me.user_keys_allowed || me.own) choices.push(['own', 'My own provider and key', me.own ? `${me.own.label} (${me.own.host})` : 'Set it up below.']);
    if (choices.length) {
      const name = uid('ai-provider');
      const fs = h('fieldset', { class: 'field' }, h('legend', {}, 'Provider'));
      const current = routed ? (s.provider === 'own' ? 'own' : 'auto') : (s.provider === 'auto' && me.shared.length ? `shared:${me.shared[0].id}` : s.provider);
      for (const [value, label, hint] of choices) {
        const id = uid('ai-prov');
        const radio = h('input', { type: 'radio', name, id, value, checked: value === current });
        radio.addEventListener('change', () => save({ provider: value }, `Provider: ${label}.`).catch(() => {}));
        fs.append(check(label, radio, hint));
      }
      wrap.append(fs);
    } else {
      wrap.append(h('p', { class: 'muted' }, 'No AI provider is set up for your account yet.'));
    }

    const ageId = uid('ai-age');
    const age = h('input', { type: 'checkbox', id: ageId, checked: s.share_age_sex });
    age.addEventListener('change', () => save({ share_age_sex: age.checked }, age.checked ? 'Your age band and sex will be sent.' : 'Your age band and sex are not sent.').catch(() => { age.checked = !age.checked; }));
    wrap.append(check('Share my age band (10 years) and sex', age, 'Off by default. Your exact age and birth month are never sent.'));

    // The text for AI ideas moved to Settings → Meal guidance → Your food preferences (note 09 part B); same setting, ai.preferences.
    const moved = h('button', { class: 'link-btn', type: 'button' }, 'Settings → Meal guidance → Your food preferences');
    moved.addEventListener('click', () => { if (KH.guidance && typeof KH.guidance.openPreferences === 'function') KH.guidance.openPreferences(); });
    wrap.append(h('p', { class: 'hint ai-pref-moved', id: 'set-ai-pref-moved' }, 'Your food preferences for AI ideas are in ', moved, '.'));
    if (me.daily_limit) wrap.append(h('p', { class: 'muted small' }, `Shared AI calls left today: ${me.remaining_today} of ${me.daily_limit}.`));
    if (me.chat_enabled) wrap.append(trustPart(me, save));
    wrap.append(msg, err);
    const lines = KH.aiRouting ? KH.aiRouting.personLines(me.routing) : null;
    if (lines) wrap.append(lines);
    const chooser = routeChoicePart(me);
    if (chooser) wrap.append(chooser);
    if (me.user_keys_allowed || me.own) wrap.append(ownProviderPart(me));
    wrap.append(consentsPart(me), activityPart());
    return wrap;
  }

  // Design note 32: a person picks, per feature, which AIs it uses: the same ticks as at the top, one row per feature (owner,
  // 2026-12-21: any mix, not one of three). GET /api/me/ai sends `route_choice` only while the admin lets people choose (on unless
  // turned off); the server checks again on every request and on PUT /api/me/ai/route-choice, so this only shows what the server
  // says. Lab report photos are never listed.
  function routeChoicePart(me) {
    const rc = choiceOf(me);
    if (!rc) return null;
    const box = h('div', { class: 'ai-route-choice', id: 'set-ai-route-choice' });
    box.append(h('h3', { class: 'settings-subtitle' }, 'Choose the AIs for each feature'),
      h('p', { class: 'hint' }, 'Check one AI or more. With more than one, the first is asked and the next only when it can\'t answer. '
        + 'The local AI runs on your server\'s own network. The cloud AI is a company\'s service outside it: the first time a feature '
        + 'sends something there, the app asks you first. Lab report photos always stay on the local AI.'));
    if (rc.own_wins) box.append(note('caution', h('p', {}, 'You use your own AI provider, so these choices count only after you switch back to the server\'s AI above.')));
    if (!rc.local) box.append(h('p', { class: 'hint' }, 'This server has no local AI you can use, so you cannot choose it.'));
    if (!rc.cloud) box.append(h('p', { class: 'hint' }, 'This server has no cloud AI you can use, so you cannot choose it.'));
    for (const f of rc.features) {
      if (f.admin_off) { box.append(h('p', {}, h('b', {}, `${f.label}: `), 'Switched off by your admin.')); continue; }
      const allowedNow = ['local', 'cloud'].filter((role) => rc[role] && mayUse(f, role));
      const row = h('div', { class: 'field ai-feature-ticks' }, h('b', {}, f.label));
      if (allowedNow.length < 2 && !switchKeys(me, f.feature).length) {
        row.append(h('p', { class: 'hint' }, allowedNow.length ? `Only ${SWITCH_TEXT[allowedNow[0]][0]}: your admin allows no other AI for this.` : 'No AI you can use.'));
      } else row.append(mountSwitch(h('div', {}), f.feature, { saves: true }));
      box.append(row);
    }
    return box;
  }

  // "Food preferences for AI ideas" (setting ai.preferences, up to 200 characters): the field shown in Settings → Meal guidance → Your
  // food preferences (js/views/guidance.js asks for it), only when this server offers AI, like the rest of the AI choices. It saves
  // through the same call as before (PATCH /api/me/ai). Resolves to null in the demo and when AI is off.
  async function preferencesField() {
    if (MOCK) return null;
    let me;
    try { me = await api.me(); } catch (err) { return null; }
    if (!me || !me.enabled || !me.settings) return null;
    const msg = statusMsg();
    const err = formError();
    const id = uid('ai-pref');
    const pref = h('input', { type: 'text', id, maxlength: '200', value: me.settings.preferences || '', placeholder: 'e.g. vegetarian, no fish', 'aria-describedby': `${id}-hint` });
    const save = button('Save', 'secondary', async () => {
      clear(err);
      try { await api.updateMe({ preferences: pref.value.trim() }); forget(); msg.textContent = 'Preferences saved.'; } catch (e) { if (!e.handled) showError(err, e); }
    });
    pref.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); save.click(); } });
    return h('div', { class: 'field ai-pref' }, h('label', { for: id }, 'Food preferences for AI ideas'),
      h('div', { class: 'inline-row' }, pref, save), h('span', { class: 'hint', id: `${id}-hint` }, 'Up to 200 characters, sent with meal ideas when AI ideas are on for you (Settings → AI features). The app’s own suggestions do not read it.'), msg, err);
  }

  function ownProviderPart(me) {
    const own = me.own;
    const presets = me.presets;
    const box = h('details', { class: 'settings-details', open: !!own || me.settings.provider === 'own' });
    box.append(h('summary', {}, 'My own AI provider'));
    if (!me.user_keys_allowed) { box.append(note('caution', h('p', {}, 'Your admin has turned off personal AI providers. Yours is kept but not used.'))); }
    const presetId = uid('ai-own-preset');
    const presetSel = h('select', { id: presetId }, presets.map((p) => h('option', { value: p.name, selected: own ? own.preset === p.name : p.name === 'openai' }, p.label)));
    const model = h('input', { id: uid('ai-own-model'), type: 'text', maxlength: '200', value: own ? own.model : 'gpt-6-luna', autocomplete: 'off', spellcheck: 'false' });
    const vision = h('input', { id: uid('ai-own-vision'), type: 'text', maxlength: '200', value: own && own.vision_model ? own.vision_model : '', autocomplete: 'off', spellcheck: 'false', placeholder: 'empty: no photos' });
    const base = h('input', { id: uid('ai-own-base'), type: 'url', maxlength: '300', value: own ? own.base_url : '', placeholder: 'https://…/v1', autocomplete: 'off' });
    const baseField = field('Server address (https, port 443)', base, 'Only public https addresses are allowed.');
    const policy = h('p', { class: 'hint' });
    const sync = () => {
      const p = presets.find((x) => x.name === presetSel.value);
      baseField.hidden = !(p && p.kind === 'custom');
      policy.textContent = p ? p.policy : '';
      if (!own && p && p.default_model && !model.value) model.value = p.default_model;
    };
    presetSel.addEventListener('change', sync);
    const err = formError();
    const msg = statusMsg();
    const body = () => {
      const b = { preset: presetSel.value, model: model.value.trim(), vision_model: vision.value.trim() || null };
      if (!baseField.hidden) b.base_url = base.value.trim();
      return b;
    };
    const saveBtn = button(own ? 'Save' : 'Save provider', 'primary', async () => {
      clear(err);
      try { await api.setOwn(body()); forget(); msg.textContent = 'Saved.'; renderSettings(); } catch (e) { if (!e.handled && !e.cancelled) showError(err, e); }
    });
    box.append(field('Service', presetSel), policy, field('Model', model), field('Vision model (for photos)', vision), baseField);
    const keyStatus = own ? own.key : { set: false };
    const widget = KH.views.settings && KH.views.settings.keyWidget ? KH.views.settings.keyWidget({
      name: 'API key',
      // Read when a message is written, so it names the service chosen at that moment ("Saved, but OpenAI rejected …").
      get providerLabel() { const p = presets.find((x) => x.name === presetSel.value); return own ? own.label : (p ? p.label : 'Your AI service'); },
      status: keyStatus,
      addText: 'Add your key',
      removeText: 'Remove your AI key? AI calls with your own provider stop until you add one.',
      onSave: async (key, test) => {
        await api.setOwn({ ...body(), api_key: key });
        forget();
        if (!test) return null;
        const r = await api.probeOwn();
        const refused = (r.probe.errors || []).some((e) => /refused the key/.test(e));
        return { test: r.probe.ok ? 'ok' : refused ? 'rejected' : 'unreachable' };
      },
      onSaved: async (res, message) => { toast(message); renderSettings(); },
      onRemove: async () => { await api.setOwn({ ...body(), remove_key: true }); forget(); renderSettings(); },
    }) : null;
    if (widget) box.append(widget);
    const actions = h('div', { class: 'settings-actions' }, saveBtn);
    if (own) {
      actions.append(button('Test connection', 'secondary', async () => { clear(err); try { const r = await api.probeOwn(); msg.textContent = probeText(r.probe); } catch (e) { if (!e.handled) showError(err, e); } }));
      const remove = h('button', { class: 'btn danger', type: 'button' }, 'Remove my provider');
      remove.addEventListener('click', () => confirm.inline(actions, remove, {
        message: 'Remove your own AI provider and its key?', confirmText: 'Remove',
        onConfirm: async () => { await api.deleteOwn(); forget(); renderSettings(); return true; },
      }));
      actions.append(remove);
    }
    box.append(actions, msg, err);
    sync();
    return box;
  }

  function probeText(p) {
    if (!p) return '';
    if (p.ok) {
      const parts = [`Connection works (${p.structured === 'json_schema' ? 'structured JSON' : p.structured === 'json_object' ? 'JSON mode' : 'JSON in the prompt'})`];
      if (p.vision) parts.push(p.vision.ok ? 'photos work' : 'the vision model did not answer correctly');
      return `${parts.join('; ')}.${(p.warnings || []).length ? ` Note: ${p.warnings.join('; ')}.` : ''}`;
    }
    return `Connection test failed: ${(p.errors || []).join('; ') || 'unknown error'}.`;
  }

  function consentsPart(me) {
    const box = h('div', { class: 'settings-body' }, subtitle('What you agreed to send'));
    if (!me.consents.length) { box.append(h('p', { class: 'muted small' }, 'Nothing yet. You are asked before the first AI call to each server.')); return box; }
    const list = h('ul', { class: 'device-list' });
    for (const c of me.consents) {
      const row = h('li', { class: 'device' },
        h('div', { class: 'device-main' }, h('span', { class: 'row-title' }, `${CONSENT_NAME[c.purpose] || 'Meal data'} → ${c.provider_label} (${c.host})`),
          h('span', { class: 'muted small' }, `Agreed ${util.fmtDateShort(c.at.slice(0, 10))}${c.current ? '' : ' · the policy text changed: you will be asked again'}${c.skip_preview ? '' : ' · request shown before each call'}`)));
      const btn = h('button', { class: 'btn secondary', type: 'button' }, 'Withdraw');
      btn.addEventListener('click', () => confirm.inline(btn, btn, {
        message: `Stop sending ${CONSENT_STOP[c.purpose] || 'meal data'} to ${c.host}?`, confirmText: 'Withdraw',
        onConfirm: async () => { await api.withdraw(c.provider_id, c.purpose); forget(); row.remove(); toast('Consent withdrawn'); return true; },
      }));
      row.append(btn);
      list.append(row);
    }
    box.append(list);
    return box;
  }

  function activityPart() {
    const box = h('details', { class: 'settings-details' });
    const list = h('div', { class: 'ai-activity' });
    let loaded = false;
    let before = null;
    const more = button('Show older', 'secondary', () => load());
    more.hidden = true;
    const load = async () => {
      const res = await api.audit(before);
      for (const ev of res.events) list.append(activityRow(ev));
      before = res.events.length ? res.events[res.events.length - 1].id : before;
      more.hidden = res.events.length < 20;
      if (!list.children.length) list.append(h('p', { class: 'muted small' }, 'No AI calls yet.'));
    };
    box.addEventListener('toggle', () => { if (box.open && !loaded) { loaded = true; load().catch(toastError); } });
    const del = h('button', { class: 'btn danger', type: 'button' }, 'Delete my AI history');
    const actions = h('div', { class: 'settings-actions' }, del);
    del.addEventListener('click', () => confirm.inline(actions, del, {
      message: 'Delete every record of what was sent to and received from AI for your account? Usage counts stay.', confirmText: 'Delete',
      onConfirm: async () => { await api.deleteAudit(); clear(list).append(h('p', { class: 'muted small' }, 'Your AI history was deleted.')); more.hidden = true; return true; },
    }));
    box.append(h('summary', {}, 'AI activity'),
      h('p', { class: 'hint' }, 'What each AI call sent and received, kept for a limited time; then only the time, server and outcome. Admins see only counts.'),
      list, more, actions);
    return box;
  }
  // A voice row holds no content at all: the host, the model, a length bucket and the outcome.
  function voiceRow(ev, when) {
    const verdict = ev.verdict_json || {};
    return h('details', { class: 'settings-details ai-event' },
      h('summary', {}, `${when} · Voice · ${ev.destination_host} · ${ev.status === 'ok' ? 'turned into text' : statusText(ev.status)}`),
      h('dl', { class: 'kv' },
        h('div', { class: 'kv-row' }, h('dt', {}, 'Model'), h('dd', {}, ev.model || '')),
        h('div', { class: 'kv-row' }, h('dt', {}, 'Length'), h('dd', {}, String(verdict.duration || 'unknown'))),
        h('div', { class: 'kv-row' }, h('dt', {}, 'Took'), h('dd', {}, `${((ev.latency_ms || 0) / 1000).toFixed(1)} s`))),
      h('p', { class: 'hint' }, 'Your recording and its words are not kept anywhere: not on this device, not on the server.'));
  }
  const FALLBACK_ROW = { asked: 'The cloud AI was asked next (the row above this one).', no_consent: 'The cloud AI was not asked: you have not agreed to send this there.',
    quota_exhausted: 'The cloud AI was not asked: today\'s shared AI calls were used up.' };
  function fallbackRowLine(verdict) {
    if (verdict && verdict.fallback_for) return 'A second request, sent because the local AI\'s answer did not pass the app\'s checks.';
    if (verdict && verdict.cloud_fallback) return `The answer did not pass the app\'s checks. ${FALLBACK_ROW[verdict.cloud_fallback] || 'The cloud AI was not asked.'}`;
    return null;
  }
  function activityRow(ev) {
    const when = `${util.fmtDateShort(ev.created_at.slice(0, 10))} ${ev.created_at.slice(11, 16)} UTC`;
    if (ev.feature === 'voice') return voiceRow(ev, when);
    const feature = FEATURE_TEXT[ev.feature.split(':')[0]] || ev.feature;
    const fallbackLine = fallbackRowLine(ev.verdict_json);
    return h('details', { class: 'settings-details ai-event' },
      h('summary', {}, `${when} · ${feature} · ${ev.destination_host} · ${statusText(ev.status)}`),
      h('dl', { class: 'kv' },
        h('div', { class: 'kv-row' }, h('dt', {}, 'Model'), h('dd', {}, ev.model || '')),
        h('div', { class: 'kv-row' }, h('dt', {}, 'Took'), h('dd', {}, `${((ev.latency_ms || 0) / 1000).toFixed(1)} s`)),
        h('div', { class: 'kv-row' }, h('dt', {}, 'Prompt version'), h('dd', {}, ev.prompt_version))),
      fallbackLine ? h('p', { class: 'hint ai-fallback-line' }, fallbackLine) : null,
      h('h4', { class: 'settings-minor' }, 'What the rules decided'), pre(ev.verdict_json),
      h('h4', { class: 'settings-minor' }, 'What was sent'), ev.request_json ? pre(ev.request_json) : h('p', { class: 'muted small' }, 'No longer kept.'),
      h('h4', { class: 'settings-minor' }, 'What came back (before the app\'s checks)'),
      ev.response_text ? [rawCaption(), pre(KH.aiguard.maskForDisplay(ev.response_text))]
        : h('p', { class: 'muted small' }, ev.feature === 'read_lab_report' ? 'Never kept: what the AI copied from a lab report is health data, so only the photo\'s fingerprint is recorded.' : 'No longer kept.'));
  }
  // The provider's raw answer was never shown as it is: the app kept only what passed its checks. Words the app
  // never shows (about insulin, doses, medicines…) are hidden in this copy too (KH.aiguard, the server's
  // blocklist); the stored record and the export keep the full text (v0.3.0 review L4).
  function rawCaption() {
    return h('p', { class: 'hint' }, 'The AI server\'s answer as it arrived, before the app checked it. The app used only the parts '
      + `that passed its checks. Words it never shows you, such as anything about insulin, doses or medicines, read ${KH.aiguard.MASK} `
      + 'here. This is not advice: ask your care team. Your data export keeps the full text.');
  }

  // ---- admin: providers, the private-host allowlist, usage ----
  async function adminPart() {
    const box = h('div', { class: 'settings-body ai-admin' }); // the card's title says "AI providers"
    let data;
    try { data = await api.providers(); } catch (err) {
      box.append(h('p', { class: 'form-error' }, `Could not load the providers: ${err.detail || err.message}`));
      return box;
    }
    if (!data.writable) box.append(note('caution', h('p', {}, 'Sign-in is off on this server (AUTH_MODE=none), so AI providers and AI settings can be set only with environment variables (docs/ai.md).')));
    try { box.append(KH.aiRouting.adminPart(await api.routing(), refreshProviders)); } catch (err) {
      box.append(h('p', { class: 'form-error' }, `Could not load the routing: ${err.detail || err.message}`));
    }
    try { box.append(KH.aiQuality.adminPart(await api.quality(), api.quality)); } catch (err) { // js/views/ai_quality.js: how well each AI is doing
      box.append(h('p', { class: 'form-error' }, `Could not load how well each AI is doing: ${err.detail || err.message}`));
    }
    const list = h('div', { class: 'setting-list' });
    if (!data.providers.length) list.append(h('p', { class: 'muted' }, 'No shared provider yet. Add one below, or set AI_PROVIDER (and AI_CLOUD_PROVIDER for a cloud AI) in the environment.'));
    for (const p of data.providers) list.append(providerRow(p, data));
    box.append(list);
    if (data.writable) box.append(h('details', { class: 'settings-details' }, h('summary', {}, 'Add a shared provider'), providerForm(null, data)));
    box.append(h('details', { class: 'settings-details' }, h('summary', {}, 'Private hosts (AI_PRIVATE_HOSTS)'),
      h('p', { class: 'hint' }, 'Shared providers may reach these private or local addresses; set in the environment only.'),
      data.private_hosts.length ? h('ul', {}, data.private_hosts.map((x) => h('li', {}, h('code', {}, x)))) : h('p', { class: 'muted small' }, 'None.'),
      data.deny_cidrs.length ? h('p', { class: 'hint' }, `Never contacted (AI_DENY_CIDRS): ${data.deny_cidrs.join(', ')}`) : null,
      data.proxy ? h('p', { class: 'hint' }, 'AI calls go through AI_HTTP_PROXY; personal server addresses are off.') : null));
    if (data.voice) box.append(voicePart(data.voice));
    box.append(usagePart());
    return box;
  }

  // The speech-to-text server for the Ask microphone: set in the environment, shown read-only (the key never), with a
  // test that sends one second of silence.
  function voicePart(v) {
    const box = h('details', { class: 'settings-details ai-voice-admin' }, h('summary', {}, 'Speech to text (voice input)'));
    if (!v.configured) {
      box.append(h('p', { class: 'hint' }, 'No transcription server is set. Voice input for the AI assistant needs STT_BASE_URL and STT_MODEL in the environment (docs/ai.md, "Voice input").'));
      return box;
    }
    box.append(h('dl', { class: 'kv' },
      h('div', { class: 'kv-row' }, h('dt', {}, 'Server'), h('dd', {}, `${v.host} · ${v.local ? 'on your own network' : 'online service'}`)),
      h('div', { class: 'kv-row' }, h('dt', {}, 'Model'), h('dd', {}, v.model)),
      h('div', { class: 'kv-row' }, h('dt', {}, 'Key'), h('dd', {}, v.key_set ? 'set (never shown)' : 'none')),
      h('div', { class: 'kv-row' }, h('dt', {}, 'Limits'), h('dd', {}, `${v.max_seconds} seconds per recording${v.daily_limit ? `, ${v.daily_limit} per person per day` : ', no daily limit'}`)),
      h('div', { class: 'kv-row' }, h('dt', {}, 'Voice input'), h('dd', {}, v.enabled ? 'On' : 'Off (Server settings → Optional AI → Voice input for the AI assistant)'))));
    box.append(h('p', { class: 'hint' }, 'Set with STT_BASE_URL, STT_MODEL and STT_API_KEY_FILE; the address follows the same rules as an AI provider (a private host must be listed in AI_PRIVATE_HOSTS). Recordings are transcribed and deleted, never stored.'));
    if (v.problem) box.append(note('caution', h('p', {}, `This server will be refused: ${v.problem}.`)));
    const msg = statusMsg();
    box.append(h('div', { class: 'settings-actions' }, button('Test transcription', 'secondary', async (btn) => {
      btn.textContent = 'Testing…';
      try {
        const r = (await api.probeVoice()).probe;
        msg.textContent = r.ok ? `The server answered a test recording in ${(r.latency_ms / 1000).toFixed(1)} s.` : `Test failed: ${r.message}`;
      } finally { btn.textContent = 'Test transcription'; }
    })), msg);
    return box;
  }

  function providerRow(p, data) {
    const badges = [];
    if (p.locked) badges.push(h('span', { class: 'badge status-pending_setup', title: p.env ? `Set by ${p.env}` : null }, 'Set by the server'));
    if (!p.enabled) badges.push(h('span', { class: 'badge status-disabled' }, 'Off'));
    if (p.disabled_reason) badges.push(h('span', { class: 'badge status-disabled' }, p.disabled_reason === 'hermes_tools' ? 'Hermes has tools enabled' : 'Hermes check failed'));
    const keyText = p.key.source === 'env' ? (p.key.set ? 'key from the environment' : 'no key') : p.key.status === 'unreadable' ? 'key unreadable: enter it again' : p.key.set ? `key set${p.key.last4 ? ` · ends in ${p.key.last4}` : ''}` : 'no key';
    const msg = statusMsg();
    const lastTest = (probe, at) => (probe ? `Last test${at ? ` ${util.fmtDateShort(at.slice(0, 10))}` : ''}: ${probeText(probe)}` : 'Not tested yet.');
    const testLine = h('p', { class: 'small' }, lastTest(p.probe, p.probed_at));
    const row = h('div', { class: 'setting-item' },
      h('div', { class: 'user-badges' }, h('span', { class: 'row-title' }, p.label), ...badges),
      h('p', { class: 'muted small' }, `${p.preset} · ${p.host} · ${p.model}${p.vision_model ? ` · photos: ${p.vision_model}` : ' · no photos'} · ${keyText}`),
      p.upstream ? h('p', { class: 'muted small' }, p.policy) : null, // a proxy that forwards to a company: what people are told before they agree
      testLine);
    const actions = h('div', { class: 'settings-actions' });
    actions.append(button('Test connection', 'secondary', async (btn) => {
      btn.textContent = 'Testing…';
      try {
        const r = await api.probeProvider(p.id);
        testLine.textContent = lastTest(r.provider.probe, r.provider.probed_at);
        msg.textContent = r.probe.error_body ? `The server said: ${r.probe.error_body}` : '';
      } finally { btn.textContent = 'Test connection'; }
    }));
    if (!p.locked && data.writable) {
      const edit = h('details', { class: 'settings-details' }, h('summary', {}, 'Edit'), providerForm(p, data));
      const remove = h('button', { class: 'btn danger', type: 'button' }, 'Delete');
      remove.addEventListener('click', () => confirm.inline(actions, remove, {
        message: `Delete ${p.label}? People using it lose AI until they choose another provider.`, confirmText: 'Delete',
        onConfirm: async () => { await api.deleteProvider(p.id); forget(); refreshProviders(); return true; },
      }));
      actions.append(remove);
      row.append(actions, msg, edit);
    } else {
      row.append(actions, msg);
    }
    return row;
  }

  function providerForm(p, data) {
    const form = h('div', { class: 'settings-form' });
    const presetSel = h('select', { id: uid('ai-adm-preset') }, data.presets.map((x) => h('option', { value: x.name, selected: p ? p.preset === x.name : x.name === 'ollama' }, x.label)));
    const label = h('input', { id: uid('ai-adm-label'), type: 'text', maxlength: '80', value: p ? p.label : '' });
    const base = h('input', { id: uid('ai-adm-base'), type: 'text', maxlength: '300', value: p ? p.base_url : '', autocomplete: 'off', spellcheck: 'false' });
    const model = h('input', { id: uid('ai-adm-model'), type: 'text', maxlength: '200', value: p ? p.model : '', autocomplete: 'off', spellcheck: 'false' });
    const vision = h('input', { id: uid('ai-adm-vision'), type: 'text', maxlength: '200', value: p && p.vision_model ? p.vision_model : '', autocomplete: 'off', spellcheck: 'false', placeholder: 'empty: no photos' });
    const key = h('input', { id: uid('ai-adm-key'), type: 'password', maxlength: '512', autocomplete: 'off', spellcheck: 'false', placeholder: p && p.key.set ? 'leave empty to keep the stored key' : '' });
    const removeKey = h('input', { type: 'checkbox', id: uid('ai-adm-rmkey') });
    const timeout = h('input', { id: uid('ai-adm-timeout'), type: 'number', min: '5', max: '600', step: '1', value: p && p.timeout_s != null ? String(p.timeout_s) : '' });
    const maxTokens = h('input', { id: uid('ai-adm-max'), type: 'number', min: '64', max: '32768', step: '1', value: p && p.max_tokens != null ? String(p.max_tokens) : '' });
    const ctx = h('input', { id: uid('ai-adm-ctx'), type: 'number', min: '1024', max: '2000000', step: '1', value: p && p.context_tokens != null ? String(p.context_tokens) : '' });
    const structured = h('select', { id: uid('ai-adm-struct') }, ['auto', 'json_schema', 'json_object', 'prompt'].map((v) => h('option', { value: v, selected: (p ? p.structured : 'auto') === v }, v)));
    const effort = h('select', { id: uid('ai-adm-effort') }, ['', 'none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max'].map((v) => h('option', { value: v, selected: (p && p.reasoning_effort ? p.reasoning_effort : '') === v }, v || 'preset default')));
    const enabled = h('input', { type: 'checkbox', id: uid('ai-adm-on'), checked: p ? p.enabled : true });
    const help = h('p', { class: 'hint' });
    const sync = () => {
      const x = data.presets.find((y) => y.name === presetSel.value);
      help.textContent = x ? `${x.policy}${x.key_help ? ` ${x.key_help}` : ''}${x.base_url ? ` Default address: ${x.base_url}.` : ' Enter the server address (…/v1).'}` : '';
      base.placeholder = x && x.base_url ? x.base_url : 'https://…/v1';
      if (x && x.default_model) model.placeholder = x.default_model;
    };
    presetSel.addEventListener('change', sync);
    const err = formError();
    const save = button(p ? 'Save changes' : 'Add provider', 'primary', async () => {
      clear(err);
      const num = (el) => (el.value.trim() === '' ? null : Number(el.value));
      const b = {
        preset: presetSel.value, model: model.value.trim() || model.placeholder, label: label.value.trim() || null,
        base_url: base.value.trim() || null, vision_model: vision.value.trim() || null, api_key: key.value.trim() || null,
        timeout_s: num(timeout), max_tokens: num(maxTokens), context_tokens: num(ctx), structured: structured.value,
        reasoning_effort: effort.value || null, enabled: enabled.checked,
      };
      if (p) b.remove_key = removeKey.checked;
      try {
        if (p) await api.updateProvider(p.id, b); else await api.createProvider(b);
        key.value = '';
        forget();
        refreshProviders();
      } catch (e) { if (!e.handled && !e.cancelled) showError(err, e); }
    });
    form.append(field('Service', presetSel), help, field('Name shown to people', label), field('Server address', base),
      field('Model', model), field('Vision model (for photos)', vision), field(p ? 'New key' : 'Key', key, 'Stored encrypted and never shown again.'),
      p && p.key.set ? check('Remove the stored key', removeKey) : '',
      h('details', { class: 'settings-details' }, h('summary', {}, 'Advanced'),
        h('div', { class: 'form-grid' }, field('Read timeout (s)', timeout), field('Max output tokens', maxTokens), field('Prompt budget (tokens)', ctx),
          field('JSON mode', structured), field('Reasoning effort', effort))),
      check('Offer it to people', enabled), err, h('div', { class: 'settings-actions' }, save));
    sync();
    return form;
  }

  function usagePart() {
    const box = h('details', { class: 'settings-details' });
    const list = h('div', { class: 'usage-list' });
    box.addEventListener('toggle', async () => {
      if (!box.open || list.dataset.loaded) return;
      list.dataset.loaded = '1';
      try {
        const res = await api.usage();
        if (!res.usage.length) list.append(h('p', { class: 'muted small ai-pad' }, 'No AI calls in the last 30 days.'));
        for (const u of res.usage) {
          list.append(h('div', { class: 'usage' }, h('span', {}, `${u.username || `#${u.user_id}`} · ${u.provider_id === 0 ? 'speech to text' : `provider ${u.provider_id} (${u.key_scope === 'own' ? 'own key' : 'shared'})`}`),
            h('span', { class: 'num' }, `${u.requests} calls`), h('span', { class: 'num muted small' }, `${u.prompt_tokens + u.completion_tokens} tokens`)));
        }
      } catch (err) { list.append(h('p', { class: 'form-error' }, err.detail || err.message)); }
    });
    box.append(h('summary', {}, 'AI usage (last 30 days)'), h('p', { class: 'hint' }, 'Counts only: admins never see what anyone sent.'), list);
    return box;
  }

  // ---------------------------------------------------------------------------
  // Wiring: render when Settings or Add is shown (no change to their modules needed)
  // ---------------------------------------------------------------------------
  function whenShown(viewId, fn) {
    const el = $(`#${viewId}`);
    if (!el) return;
    new MutationObserver(() => { if (!el.hidden && state.me) fn(); }).observe(el, { attributes: true, attributeFilter: ['hidden'] });
  }
  whenShown('view-settings', () => { renderSettings().catch(toastError); });
  whenShown('view-admin', () => { renderAdmin().catch(toastError); });
  whenShown('view-add', () => { renderAddSlot().catch((e) => console.warn(e)); });

  KH.ai = { status, forget, cardEl, confirmTrust, refreshDayCaches, mountSwitch, aiSwitch, photoOptions, askConsent, openIdeas, openRecipes, mountIdeas, openDescribe, openLabel, openPlate, renderSettings, renderAdmin, renderAddSlot, withConsent, showSent, api, prepareJpeg, preferencesField, photoAi: () => pickFor('photos'),
    uploadPhoto, readLabText, fallbackNotes, droppedNotes }; // uploadPhoto, fallbackNotes: js/scan.js reads a label photo into Quick add; readLabText: js/views/lab_photo.js
})();
