/* Kidney Diet Log — Plan → Import a recipe (design note 30 §3; app/recipe_import/api.py).

   Step 1: a recipe page's link (only when the server reads pages: GET /api/recipe-import says `web`), or pasted ingredients
   with a name and how many servings it makes. The server reads the page (never the browser) and answers a draft.
   Step 2: every ingredient line with the food the app chose. A line the app is sure of (`sure`, from the ingredient table,
   js/engine/recipe_kitchen.js) is one row with its weight and Change; "salt to taste" is left out and says so. Only the other
   lines are open and ask for a food, an amount or a tick (owner, 2026-12-26: "lots of ingredients need manual setting"). The
   person can choose another of the suggestions, search for another food, or leave a line out. Save waits for the open lines.
   A line with no match offers "Find this food": the search starts with the line's own words, USDA's closest foods come under the
   food list, and a food in neither can be added from its label (KH.foodPick.more). An amount can be typed in the recipe's own unit, grams or
   ounces, and "Add an ingredient" adds one the page left out (a family member, 2026-12-26: "Won't find the item and won't let me
   fix it"). One serving's key numbers and kidney warnings are worked out here from the chosen foods, as the saved-meal editor does: a food that
   does not list a nutrient makes the figure "at least" (or "not listed"), never 0. The estimate sentence is always shown. Lines
   left out go into the recipe's note. Saving is the ordinary POST /api/meals with the page's link, so every rule runs again.
   A food marked as a low treatment stays one, as in any saved meal; nothing here warns against it.

   A photo of a recipe (owner, 2026-12-19): offered when GET /api/ai/status says features.recipe_photo. The AI copies the
   ingredient lines and steps (POST /api/vision/recipe, nothing saved); the lines are then read like pasted ingredients
   (POST /api/recipe-import/text), so every amount and food match is the app's own, and step 2 checks each one.

   Recipe search (owner, 2026-12-24): when GET /api/recipe-import says `search`, a few words find recipe pages on the web
   (POST /api/recipe-import/search; the server searches, never the browser). A tapped result is read like a pasted link. A page with
   no recipe data can be read by AI from its words (POST /api/ai/read-recipe), offered with the AI ticks when the status says
   features.recipe_text; its lines are then read like pasted ingredients.

   The lines still open (owner, 2026-12-26: "maybe there can also be a local and cloud Ai help?"): when the status says
   features.recipe_lines, AI reads only those lines (POST /api/ai/recipe-lines) and names each food and its weight. It runs by
   itself once the person has agreed to it and asked not to be shown each request, else from its button. The name is looked up like
   a pasted line, so the food and its numbers are the app's own, and an amount the recipe gives wins over the AI's. A line filled in
   this way is marked "AI". One the app still does not know stays open.

   KH.recipeImportView.openDraft({ trigger, draft, onSaved }) starts at step 2 with a recipe read from the person's recipe app
   (Make it, design note 42; GET /api/recipe-apps/{app}/recipes/{id}).

   KH.recipeImportView.open({ trigger, onSaved, url }) (`url`: read this page at once, a recipe Ask found) (KH.recipeImport is the parser, js/engine/recipe_import.js). The demo answers any link with its sample page (js/mock/lists.js).
   In the iPhone app (device mode) `read_on` says who reads the page: 'phone' (the iPhone app fetches it and this page reads it,
   with no server) or 'server' (the paired server); the words on the sheet say which, and that nothing else leaves the phone.
   All text goes in with h() children (textContent), never as HTML. */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, $, clear, request, api, toast, toastError, sheets } = KH;
  const { NUT, NUTRIENTS, fmtNum, evaluateWarnings } = KH.rules;
  const { KEY_NUMBERS, ratingIcon, renderWarnings, foodsNotListing, atLeast, atLeastWords } = KH.ui;
  const { debounce } = KH.util;

  const A = {
    info: () => request('GET', '/api/recipe-import', undefined, { noQueue: true }),
    search: (q) => request('POST', '/api/recipe-import/search', { q }, { noQueue: true }),
    page: (url) => request('POST', '/api/recipe-import/page', { url }, { noQueue: true }),
    text: (body) => request('POST', '/api/recipe-import/text', body, { noQueue: true }),
  };
  const ADDITIVE_FLAGS = ['phosphate_additive', 'potassium_additive'];
  const NOTE_MAX = 1000;
  const GRAMS = { g: 1, oz: 28.349523125 }; // an amount typed by weight
  // The recipe's own units an amount can be shown and typed in. The food's weight per unit comes from the line itself.
  const RECIPE_UNITS = { tsp: 'teaspoons', tbsp: 'tablespoons', cup: 'cups', fl_oz: 'fluid ounces', clove: 'cloves', slice: 'slices', pinch: 'pinches' };

  const dlg = $('#sheet-recipe-import');
  if (!dlg) return;
  sheets.setup(dlg);
  let st = null; // each opening owns its in-flight reads and save callback
  const current = (session, turn = session.turn) => st === session && dlg.open && session.turn === turn;

  function goButton(text, disabled = false) { const b = $('#recipe-import-go'); b.textContent = text; b.disabled = disabled; }

  // `photo`: opened from Scan → Recipe, so the photo field shows and has focus at once.
  async function open({ trigger, onSaved, photo = false, url = '', shared = '' } = {}) {
    const session = st = { step: 'source', info: null, draft: null, rows: [], onSaved: onSaved || null, busy: false, turn: 0, fromApp: false };
    clear($('#recipe-import-body')).append(h('p', { class: 'muted' }, 'Loading…'));
    $('#recipe-import-back').hidden = true;
    $('#recipe-import-back').disabled = false;
    goButton('Read ingredients', true);
    sheets.open(dlg, trigger, $('[data-close]', dlg));
    try { session.info = await A.info(); } catch (e) { session.info = { web: false, estimate: '' }; }
    if (!current(session)) return;
    showSource();
    if (photo) { $('#ri-photo-box').hidden = false; $('#ri-photo').focus(); return; }
    if (url && st.info.web) { $('#ri-url').value = url; readPage(url, $('#ri-read-page')); return; }
    if (shared) { // from another app's Share menu (js/pwa.js): filled in, and read only when the person taps, as any site can make such a link
      const link = /^https?:\/\/\S+$/.test(shared);
      if (link && st.info.web) { $('#ri-url').value = shared; $('#ri-read-page').focus(); return; }
      if (!link) { $('#ri-text').value = shared; $('#ri-text').dispatchEvent(new Event('input', { bubbles: true })); $('#ri-text').focus(); return; }
    }
    (st.info.search ? $('#ri-find') : st.info.web ? $('#ri-url') : $('#ri-text')).focus();
  }

  /** Straight to step 2 with a draft read from the person's recipe app (Make it, design note 42). There is no step 1 to go
      back to: Cancel closes the sheet. */
  function openDraft({ trigger, draft, onSaved } = {}) {
    st = { step: 'review', info: { web: false, estimate: draft.estimate }, draft: null, rows: [], onSaved: onSaved || null, busy: false, turn: 0, fromApp: true };
    sheets.open(dlg, trigger, $('[data-close]', dlg));
    showReview(draft);
  }

  // ---------------------------------------------------------------------------
  // Step 1: where the recipe comes from
  // ---------------------------------------------------------------------------
  function showSource() {
    st.turn += 1;
    st.step = 'source';
    $('#recipe-import-back').hidden = true;
    $('#sheet-recipe-import-sub').textContent = st.info.search ? 'Find one on the web, or use a link or ingredients you paste.' : 'From a recipe page, or from ingredients you paste.';
    const body = clear($('#recipe-import-body'));
    const onPhone = st.info.read_on === 'phone';
    const here = KH.flags && KH.flags.DEVICE === true ? 'this iPhone' : 'this server';
    if (st.info.search) body.append(findBox());
    if (st.info.web) {
      const url = h('input', { id: 'ri-url', type: 'url', inputmode: 'url', maxlength: 900, autocomplete: 'off', placeholder: 'https://…',
        'aria-describedby': 'ri-url-hint' });
      const read = h('button', { class: 'btn secondary', type: 'button', id: 'ri-read-page' }, 'Read the page');
      read.addEventListener('click', () => readPage(url.value.trim(), read));
      url.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); readPage(url.value.trim(), read); } });
      body.append(h('div', { class: 'field' }, h('label', { for: 'ri-url' }, 'Recipe page link'), h('div', { class: 'search-row' }, url, read),
        h('span', { class: 'hint', id: 'ri-url-hint' }, onPhone
          ? 'This iPhone opens the page and reads its recipe data. Only the link goes to that site. Nothing else leaves the phone, and the page itself is not kept.'
          : st.info.read_on === 'server'
            ? 'Your server opens the page and reads its recipe data. Only the link is sent. The page itself is not kept.'
            : 'This server opens the page and reads its recipe data. Nothing about you is sent. The page itself is not kept.')),
      h('div', { id: 'ri-ai-box', hidden: true }),
      h('p', { class: 'muted' }, 'Or paste the ingredients:'));
    } else {
      body.append(h('p', { class: 'hint', id: 'ri-no-web' }, KH.flags && KH.flags.DEVICE === true
        ? 'Update the app to read recipe pages, or paste the ingredients.'
        : 'Reading recipe pages is off on this server. Paste the ingredients instead.'));
    }
    // A photo of a recipe, when the AI can read one: shown once the AI's status says so.
    const photo = h('input', { id: 'ri-photo', type: 'file', accept: 'image/*', capture: 'environment', 'aria-describedby': 'ri-photo-hint' });
    const readPhotoBtn = h('button', { class: 'btn secondary', type: 'button', id: 'ri-read-photo' }, 'Read the photo');
    readPhotoBtn.addEventListener('click', () => readPhoto(photo, readPhotoBtn));
    const photoBox = h('div', { class: 'field', id: 'ri-photo-box', hidden: true }, h('label', { for: 'ri-photo' }, 'Photo of a recipe'),
      h('div', { class: 'search-row' }, photo, readPhotoBtn),
      h('span', { class: 'hint', id: 'ri-photo-hint' }, 'A cookbook page or a recipe card. AI copies the ingredients and steps, and you check each line before it is saved.'));
    body.append(photoBox); // after the web address, before the ingredients
    const turn = st.turn;
    if (KH.ai && KH.ai.photoOptions) KH.ai.photoOptions().then((o) => { if (o.recipe && st.turn === turn && st.step === 'source') photoBox.hidden = false; }).catch(() => {});
    body.append(
      h('div', { class: 'field' }, h('label', { for: 'ri-text' }, 'Ingredients'),
        h('textarea', { id: 'ri-text', rows: 6, maxlength: 20000, placeholder: '1 lb chicken breast\n2 cups cooked rice\n1 tbsp olive oil', 'aria-describedby': 'ri-text-hint' }),
        h('span', { class: 'hint', id: 'ri-text-hint' }, `One ingredient on each line, with its amount. Nothing leaves ${here}.`)),
      h('div', { class: 'form-grid' },
        h('div', { class: 'field' }, h('label', { for: 'ri-name' }, 'Recipe name'), h('input', { id: 'ri-name', type: 'text', maxlength: 200, placeholder: 'Optional' })),
        h('div', { class: 'field' }, h('label', { for: 'ri-makes' }, 'Makes (servings)'),
          h('input', { id: 'ri-makes', type: 'number', inputmode: 'decimal', min: 0.25, max: 100, step: 0.25, placeholder: '1' }))));
    goButton('Read ingredients');
  }

  // ---------------------------------------------------------------------------
  // Find a recipe on the web
  // ---------------------------------------------------------------------------
  function findBox() {
    const q = h('input', { id: 'ri-find', type: 'search', maxlength: 100, autocomplete: 'off', enterkeyhint: 'search', placeholder: 'For example: turkey chili', 'aria-describedby': 'ri-find-hint' });
    const go = h('button', { class: 'btn primary', type: 'button', id: 'ri-find-go' }, 'Find');
    const found = h('div', { id: 'ri-found', role: 'status' });
    go.addEventListener('click', () => findRecipes(q.value.trim(), go, found));
    q.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); findRecipes(q.value.trim(), go, found); } });
    return h('div', { class: 'field' }, h('label', { for: 'ri-find' }, 'Find a recipe on the web'), h('div', { class: 'search-row' }, q, go),
      h('span', { class: 'hint', id: 'ri-find-hint' }, 'Your server searches. Only these words are sent to the web.'), found);
  }

  async function findRecipes(words, btn, found) {
    if (words.length < 2) { toast('Type what you want to cook', 'error'); $('#ri-find').focus(); return; }
    if (st.busy) return;
    const session = st, turn = st.turn;
    st.busy = true; btn.disabled = true; btn.textContent = 'Finding…';
    clear(found).append(h('p', { class: 'muted' }, 'Searching…'));
    try {
      const { recipes } = await A.search(words);
      if (!current(session, turn)) return;
      clear(found);
      if (!recipes.length) { found.append(h('p', { class: 'hint' }, 'No recipes were found. Try other words.')); return; }
      found.append(h('ul', { class: 'list ri-found', 'aria-label': 'Recipes found' }, ...recipes.map((r) => {
        const open = h('button', { type: 'button', class: 'ri-found-btn' }, h('b', {}, r.title), h('span', { class: 'muted small' }, r.site),
          r.text ? h('span', { class: 'small ri-found-text' }, r.text) : null);
        open.addEventListener('click', () => { if (st.busy) return; $('#ri-url').value = r.url; readPage(r.url, $('#ri-read-page'), open); });
        return h('li', {}, open);
      })));
    } catch (err) {
      if (current(session, turn)) { clear(found); if (!err.handled) toastError(err); }
    } finally { session.busy = false; btn.disabled = false; btn.textContent = 'Find'; }
  }

  // A page with no recipe data: AI can copy the ingredients and steps from its words. The person picks which AI and presses the button.
  async function offerAi(url, session, turn) {
    const status = KH.ai ? await KH.ai.status().catch(() => null) : null;
    const box = $('#ri-ai-box');
    if (!current(session, turn) || !box) return false;
    if (!(status && status.enabled && status.available && status.features && status.features.recipe_text)) return false;
    const read = h('button', { class: 'btn primary', type: 'button', id: 'ri-ai-read' }, 'Read it with AI');
    read.addEventListener('click', () => readWithAi(url, read));
    clear(box).append(h('p', { class: 'notice' }, 'The app could not find the recipe on this page by itself. AI can read the page and copy the ingredients and steps.'),
      KH.ai.aiSwitch('recipes'), h('div', { class: 'settings-actions' }, read));
    box.hidden = false;
    read.focus({ preventScroll: true });
    box.scrollIntoView({ block: 'start' }); // the AI ticks fill in a moment later, so the box starts at the top
    return true;
  }

  // What the AI copied (a photo or a page), read like pasted ingredients: the amounts and food matches are the app's own.
  async function draftOfCopied(recipe) {
    const body = { text: recipe.lines.join('\n'), name: recipe.name || null };
    if (recipe.servings_made > 0 && recipe.servings_made <= 100) body.servings = recipe.servings_made;
    const draft = await A.text(body);
    return { ...draft, steps: recipe.steps || [], steps_cut: !!recipe.steps_cut, lines_cut: draft.lines_cut || !!recipe.lines_cut };
  }

  async function readWithAi(url, btn) {
    if (st.busy) return;
    const session = st, turn = st.turn;
    st.busy = true; btn.disabled = true; btn.textContent = 'Reading… this can take a minute';
    try {
      const answer = await KH.ai.withConsent('text', () => KH.ai.api.readRecipe(url), () => KH.ai.api.readRecipe(url, true), btn, 'recipes');
      if (!answer || !current(session, turn)) return; // the person said no to the consent sheet
      const recipe = answer.recipe;
      if (answer.status !== 'ok' || !recipe || !recipe.lines.length) { toast(answer.message || 'No recipe was found on this page.', 'error'); return; }
      const draft = await draftOfCopied(recipe);
      if (current(session, turn)) showReview({ ...draft, source_url: url, notice: answer.notice || draft.notice });
    } catch (err) { if (current(session, turn) && !err.handled) toastError(err); } finally {
      session.busy = false; btn.disabled = false; btn.textContent = 'Read it with AI';
      if (current(session) && st.step === 'review') update();
    }
  }

  // `row`: the search result the person tapped, which says that its page is being read.
  async function readPage(url, btn, row = null) {
    if (!url) { toast('Paste the link of a recipe page', 'error'); $('#ri-url').focus(); return; }
    if (st.busy) return;
    const session = st, turn = st.turn;
    st.busy = true; btn.disabled = true; btn.textContent = 'Reading…';
    $('#ri-ai-box').hidden = true;
    const wait = row ? h('span', { class: 'ri-found-wait', role: 'status' }, 'Reading the page…') : null;
    if (wait) row.append(wait);
    try {
      const draft = await A.page(url);
      if (current(session, turn)) showReview(draft);
    } catch (err) {
      if (!current(session, turn) || err.handled) return;
      if (err.data && err.data.code === 'no_recipe' && err.data.readable && (await offerAi(url, session, turn))) return;
      if (current(session, turn)) toastError(err);
    } finally {
      session.busy = false; btn.disabled = false; btn.textContent = 'Read the page';
      if (wait) wait.remove();
      if (current(session) && st.step === 'review') update();
    }
  }
  async function readPhoto(input, btn) {
    const f = input.files && input.files[0];
    if (!f) { toast('Choose a photo of the recipe first', 'error'); input.focus(); return; }
    if (st.busy) return;
    const session = st, turn = st.turn;
    st.busy = true; btn.disabled = true; btn.textContent = 'Reading…';
    try {
      const blob = await KH.ai.prepareJpeg(f);
      const answer = await KH.ai.withConsent('photos', () => KH.ai.uploadPhoto('recipe', blob, false), () => KH.ai.uploadPhoto('recipe', blob, true), btn, 'photos');
      if (!answer || !current(session, turn)) return; // the person said no to the consent sheet
      const recipe = answer.recipe;
      if (answer.status !== 'ok' || !recipe || !recipe.lines.length) { toast(answer.message || 'No recipe was found in this photo.', 'error'); return; }
      const draft = await draftOfCopied(recipe);
      if (!current(session, turn)) return;
      showReview({ ...draft, from_photo: true, notice: answer.notice || draft.notice });
    } catch (err) { if (current(session, turn) && !err.handled) toastError(err); } finally {
      session.busy = false; btn.disabled = false; btn.textContent = 'Read the photo';
      if (current(session) && st.step === 'review') update();
    }
  }
  async function readText() {
    const session = st, turn = st.turn;
    const text = $('#ri-text').value.trim();
    if (!text) { toast('Paste the ingredients, one on each line', 'error'); $('#ri-text').focus(); return; }
    const makes = Number($('#ri-makes').value);
    const body = { text, name: $('#ri-name').value.trim() || null };
    if ($('#ri-makes').value.trim()) {
      if (!(makes > 0 && makes <= 100)) { toast('Makes is a number of servings from 0.25 to 100', 'error'); $('#ri-makes').focus(); return; }
      body.servings = makes;
    }
    st.busy = true; goButton('Reading…', true);
    try {
      const draft = await A.text(body);
      if (current(session, turn)) showReview(draft);
    } catch (err) {
      if (current(session, turn)) { if (!err.handled) toastError(err); goButton('Read ingredients'); }
    } finally {
      session.busy = false;
      if (current(session) && st.step === 'review') update();
    }
  }

  // ---------------------------------------------------------------------------
  // Step 2: check every line
  // ---------------------------------------------------------------------------
  function showReview(draft) {
    st.turn += 1;
    st.step = 'review';
    st.draft = draft;
    st.rows = draft.lines.map((line) => {
      const first = line.matches[0];
      const row = { line, options: line.matches.map((m) => m.food), choice: first ? 0 : 'skip',
        servings: first && first.servings != null ? first.servings : null, unit: null, checked: false };
      if (first && !line.leave_out && !fits(line, first.food)) { row.choice = 'skip'; row.servings = null; row.unknown = true; } // offered, not chosen
      if (line.leave_out) row.choice = 'skip'; // "salt to taste": the recipe gives no amount
      row.checked = !!line.sure && (row.choice === 'skip' || row.servings != null);
      row.open = !row.checked;
      return row;
    });
    $('#recipe-import-back').hidden = !!st.fromApp;
    $('#sheet-recipe-import-sub').textContent = draft.app_name ? `From your ${draft.app_name}` : draft.source_url ? 'From a recipe page'
      : draft.from_photo ? 'From your photo' : 'From your pasted ingredients';
    const from = draft.app_name ? 'recipe' : draft.from_photo ? 'photo' : 'page';
    const body = clear($('#recipe-import-body'));
    body.append(...[ // Element.append writes null as the text "null": leave the missing parts out
      h('div', { class: 'form-grid' },
        h('div', { class: 'field' }, h('label', { for: 'ri-review-name' }, 'Name ', h('span', { class: 'req', 'aria-hidden': 'true' }, '*')),
          h('input', { id: 'ri-review-name', type: 'text', maxlength: 200, required: true, value: draft.name || '' })),
        h('div', { class: 'field' }, h('label', { for: 'ri-review-makes' }, 'Makes (servings)'),
          h('input', { id: 'ri-review-makes', type: 'number', inputmode: 'decimal', min: 0.25, max: 100, step: 0.25, value: draft.servings_made != null ? String(draft.servings_made) : '', placeholder: '1' }))),
      draft.source_url ? h('p', { class: 'hint', id: 'ri-source' }, `Link kept with the recipe: ${draft.source_url}`) : null,
      draft.read_on === 'phone' ? h('p', { class: 'hint', id: 'ri-read-on' }, 'Read on this iPhone. Only the link went to that site, and nothing else left the phone.') : null,
      h('p', { class: 'notice', id: 'ri-notice' }, draft.notice),
      draft.lines_cut ? h('p', { class: 'hint' }, `Only the first ${draft.lines.length} ingredient lines were read.`) : null,
      h('div', { id: 'ri-fill', role: 'status', hidden: true }),
      h('ul', { class: 'list ri-lines', id: 'ri-lines', 'aria-label': 'Ingredients to check' }),
      h('div', { class: 'settings-actions' }, h('button', { class: 'btn secondary small', type: 'button', id: 'ri-add', onclick: addRow }, 'Add an ingredient')),
      h('div', { class: 'preview' }, h('div', { class: 'preview-head' }, h('h3', { class: 'preview-title' }, 'One serving'), h('span', { class: 'muted small', id: 'ri-count' })),
        h('div', { id: 'ri-key', class: 'key-numbers' }), h('p', { class: 'hint', id: 'ri-left-out' }), h('div', { id: 'ri-warnings', class: 'warnings' })),
      h('p', { class: 'hint ri-estimate', id: 'ri-estimate' }, draft.estimate),
      draft.steps.length ? h('details', { id: 'ri-steps' }, h('summary', {}, `${draft.steps.length} cooking ${draft.steps.length === 1 ? 'step' : 'steps'} from the ${from}`),
        h('ol', {}, ...draft.steps.map((s) => h('li', {}, s))),
        draft.steps_cut ? h('p', { class: 'hint' }, `The ${from} had more than 20 steps; the rest were left out.`) : null) : null].filter((part) => part != null));
    $('#ri-review-name').addEventListener('input', update);
    $('#ri-review-makes').addEventListener('input', update);
    drawRows();
    update();
    $('#ri-review-name').focus();
    offerFill();
  }

  // ---------------------------------------------------------------------------
  // The lines still open: AI names the food and the weight
  // ---------------------------------------------------------------------------
  const FILL_MAX = 40; // app/ai/schemas.py MAX_FILL_LINES
  const openLines = () => st.rows.filter((r) => !r.checked && !r.added).slice(0, FILL_MAX);
  const lineCount = (n) => (n === 1 ? '1 line' : `${n} lines`);

  async function offerFill() {
    const session = st, turn = st.turn;
    if (!openLines().length || !KH.ai) return;
    const status = await KH.ai.status().catch(() => null);
    if (!current(session, turn) || !(status && status.enabled && status.available && status.features && status.features.recipe_lines)) return;
    const agreed = status.routes && status.routes.recipes && status.routes.recipes.consent;
    if (agreed && agreed.skip_preview) { fillWithAi(null); return; } // they agreed and asked not to be shown each request
    fillBox();
  }
  function fillBox(message = '') {
    const box = $('#ri-fill'), n = openLines().length;
    if (!box) return;
    box.hidden = !n && !message;
    clear(box).append(...[message ? h('p', { class: 'notice', id: 'ri-fill-note' }, message) : null].filter(Boolean));
    if (!n) return;
    const go = h('button', { class: 'btn secondary', type: 'button', id: 'ri-fill-go' }, message ? 'Try AI again' : `Let AI fill in ${lineCount(n)}`);
    go.addEventListener('click', () => fillWithAi(go));
    box.append(...[message ? null : h('p', { class: 'hint' }, 'AI sees only the lines that are still open, and nothing about you. The numbers still come from the app\'s food list.'),
      KH.ai.aiSwitch('recipes'), h('div', { class: 'settings-actions' }, go)].filter(Boolean));
  }

  async function fillWithAi(btn) {
    if (st.filling || st.busy) return;
    const session = st, turn = st.turn;
    const asked = openLines().map((row) => ({ row, was: stateOf(row) }));
    if (!asked.length) return;
    const body = { lines: asked.map(({ row }) => row.line.text.slice(0, 300)), makes: makes() };
    st.filling = true;
    if (btn) { btn.disabled = true; btn.textContent = 'Reading…'; } else {
      const box = clear($('#ri-fill'));
      box.append(h('p', { class: 'hint' }, `AI is reading ${lineCount(asked.length)}…`));
      box.hidden = false;
    }
    let message = '';
    try {
      const send = () => KH.ai.api.recipeLines(body);
      const answer = btn ? await KH.ai.withConsent('text', send, () => KH.ai.api.recipeLines(body, true), btn, 'recipes') : await send();
      if (!current(session, turn)) return;
      if (!answer) { btn.disabled = false; btn.textContent = `Let AI fill in ${lineCount(asked.length)}`; return; } // they said no to the consent sheet
      const read = answer.status === 'ok' ? answer.lines || [] : [];
      const foods = read.length ? await foodsNamed(read) : new Map();
      if (!current(session, turn)) return;
      let done = 0;
      for (const item of read) {
        const { row, was } = asked[item.n - 1] || {};
        if (row && stateOf(row) === was && st.rows.includes(row) && fillRow(row, item, foods)) done += 1; // a line they changed meanwhile is theirs
      }
      if (done) drawRows();
      const who = { local: 'Local AI', cloud: 'Cloud AI', own: 'Your own AI' }[answer.answered_by] || 'AI';
      message = done ? `${who} filled in ${done === asked.length ? lineCount(done) : `${done} of ${lineCount(asked.length)}`}. They are marked AI: look at them before you save.`
        : answer.message || 'AI could not fill in these lines. Choose the foods yourself, or leave them out.';
    } catch (err) {
      if (!current(session, turn)) return;
      message = (err && (err.detail || err.message)) || 'The AI did not answer. Choose the foods yourself, or try again.';
    } finally { session.filling = false; }
    fillBox(message);
    update();
  }
  const stateOf = (row) => `${row.checked}|${row.choice}|${row.servings}`;

  /** The foods the AI named, looked up like pasted lines ("100 g gouda"): only one the ingredient table is sure of counts. */
  async function foodsNamed(read) {
    const names = [...new Set(read.flatMap((x) => [x.food, x.closest]).filter(Boolean))];
    const found = new Map();
    for (let i = 0; i < names.length; i += 60) {
      const part = names.slice(i, i + 60);
      const draft = await A.text({ text: part.map((n) => `100 g ${n}`).join('\n') });
      for (const line of draft.lines) {
        const m = line.matches[0];
        if (line.sure && !line.leave_out && m && m.servings != null) found.set(line.text.replace(/^100 g /, '').toLowerCase(), m.food);
      }
    }
    return found;
  }

  /** One open line with the AI's answer. True when nothing is left to ask. */
  function fillRow(row, item, foods) {
    const K = KH.recipeKitchen, line = row.line;
    const fitting = (f) => (f && !K.dryForCan(line.text, f.name) ? f : null);
    const own = line.matches[0] && K.knowsFood(line) ? fitting(line.matches[0].food) : null; // the app knew the food, not how much
    const named = (n) => (n ? fitting(foods.get(n.toLowerCase())) : null);
    const first = named(item.food), like = named(item.closest);
    const food = own || first || like || null;
    if (!food) return false;
    const bones = K.hasBones(line.text);
    const told = line.grams;
    // The recipe's own weight wins. With bones in it, the AI says how much of it is meat.
    const grams = told == null ? item.grams : !bones ? told : item.grams != null && item.grams < told && item.grams >= told * 0.25 ? item.grams : null;
    let k = row.options.findIndex((o) => o.id === food.id);
    if (k < 0) { row.options.push(food); k = row.options.length - 1; }
    row.choice = k;
    row.unknown = false;
    row.servings = grams > 0 && food.serving_g > 0 ? Math.max(0.01, Math.round(grams / food.serving_g * 100) / 100) : null;
    const m = line.matches.find((x) => x.food.id === food.id);
    if (m) m.servings = row.servings; else line.matches.push({ food, servings: row.servings });
    row.ai = own ? 'weight' : !first && like ? 'closest' : 'food';
    row.checked = row.servings != null;
    row.open = !row.checked;
    return row.checked;
  }
  function drawRows() {
    const list = clear($('#ri-lines'));
    st.rows.forEach((row, i) => list.append(lineItem(row, i)));
  }
  // An ingredient the page left out, or one more food: a line of its own that starts with the search.
  function addRow() {
    if (st.busy) return;
    st.rows.push({ line: { text: 'Another ingredient', amount: null, unit: null, food_text: '', matches: [] }, options: [], choice: 'search', servings: null,
      unit: null, checked: false, open: true, added: true });
    $('#ri-lines').append(lineItem(st.rows[st.rows.length - 1], st.rows.length - 1));
    update();
  }
  // The lines that count: an added one does only once it has a food.
  const lineRows = () => st.rows.filter((r) => !r.added || typeof r.choice === 'number');

  const dry = (food, row) => !!KH.recipeImport.soldDry && KH.recipeImport.soldDry(food.name, row.line.text);
  const needsAmount = (r) => typeof r.choice === 'number' && !(r.servings > 0);

  function lineItem(row, i) {
    const li = h('li', { class: 'ri-line', id: `ri-line-${i}` });
    const draw = () => {
      clear(li);
      li.classList.toggle('ri-line-open', !!row.open);
      if (!row.open) { li.append(settled(row, i, () => { row.open = true; draw(); const s = $(`#ri-food-${i}`); if (s) s.focus(); })); return; }
      const sel = h('select', { id: `ri-food-${i}`, 'aria-label': `Food for “${row.line.text}”` },
        ...row.options.map((f, k) => h('option', { value: String(k) }, `${f.name} (${f.serving_desc})`)),
        h('option', { value: 'search' }, 'Search for another food…'),
        h('option', { value: 'skip' }, row.added ? 'Remove this' : 'Leave this out'));
      sel.value = String(row.choice);
      const food = typeof row.choice === 'number' ? row.options[row.choice] : null;
      const byWeight = !!food && food.serving_g > 0;
      // The recipe's own unit first ("0.5 teaspoons"), then grams. Servings are only the last choice: they say nothing about a spice.
      const own = byWeight ? recipeUnit(row.line, food) : null;
      if (!byWeight) row.unit = 'servings';
      else if (!row.unit || (row.unit === 'recipe' && !own)) row.unit = own ? 'recipe' : 'g';
      const gramsOf = (u) => (u === 'recipe' ? own.grams : GRAMS[u]);
      const shown = () => {
        if (row.servings == null) return '';
        if (row.unit === 'servings') return String(row.servings);
        const v = row.servings * food.serving_g / gramsOf(row.unit);
        // Servings are kept to two decimals: do not show the recipe's "0.5 teaspoons" as 0.49.
        if (row.unit === 'recipe' && Math.abs(v - row.line.amount) * gramsOf('recipe') / food.serving_g <= 0.0051) return String(Math.round(row.line.amount * 100) / 100);
        return String(row.unit === 'recipe' ? Math.round(v * 100) / 100 : Math.round(v * 10) / 10);
      };
      const sv = h('input', { id: `ri-sv-${i}`, type: 'number', inputmode: 'decimal', min: 0.01, step: 'any', value: shown(),
        'aria-label': `Amount for “${row.line.text}”`, 'aria-describedby': `ri-sv-hint-${i}` });
      const unit = byWeight ? h('select', { id: `ri-unit-${i}`, 'aria-label': `Unit for “${row.line.text}”` },
        own ? h('option', { value: 'recipe' }, own.label) : null, h('option', { value: 'g' }, 'grams'), h('option', { value: 'oz' }, 'ounces'),
        h('option', { value: 'servings' }, 'servings')) : null;
      if (unit) {
        unit.value = row.unit;
        unit.addEventListener('change', () => { row.unit = unit.value; sv.value = shown(); one.hidden = row.unit !== 'servings'; sv.focus(); });
      }
      const one = food ? h('span', { hidden: row.unit !== 'servings' }, `${unit ? '' : 'servings. '}One serving is ${food.serving_desc}.`) : null;
      const ok = h('input', { type: 'checkbox', id: `ri-ok-${i}`, checked: row.checked || null });
      sel.addEventListener('change', () => {
        row.checked = false; row.ai = null;
        if (sel.value === 'skip' && row.added) { st.rows.splice(st.rows.indexOf(row), 1); drawRows(); update(); $('#ri-add').focus(); return; }
        if (sel.value === 'search' || sel.value === 'skip') row.choice = sel.value;
        else {
          row.choice = Number(sel.value);
          const m = row.line.matches.find((x) => x.food.id === row.options[row.choice].id);
          row.servings = m ? m.servings : null;
        }
        row.checked = row.choice === 'skip' || (typeof row.choice === 'number' && row.servings != null); // they chose it: no tick on top
        draw(); update();
        const again = $(`#ri-food-${i}`); if (again) again.focus();
      });
      sv.addEventListener('input', () => { const v = Number(sv.value); row.servings = sv.value.trim() && v > 0 ? servingsOf(v, row.unit === 'servings' ? null : gramsOf(row.unit), food) : null; row.ai = null; row.checked = ok.checked = row.servings != null; update(); });
      ok.addEventListener('change', () => {
        if (ok.checked && needsAmount(row)) { ok.checked = false; sv.focus(); toast('Enter the amount first, or leave this out.', 'error'); return; }
        row.checked = ok.checked;
        if (row.checked) { row.open = false; draw(); }
        update();
        if (row.checked) goToOpen(true);
      });
      li.append(h('div', { class: 'ri-line-text' }, food ? ratingIcon(food.kidney_rating, { decorative: true }) : null, h('b', {}, row.line.text)));
      if (!row.line.sure && !row.added) li.append(h('p', { class: 'hint ri-why' }, whyAsked(row)));
      li.append(h('div', { class: 'ri-line-choice' }, sel));
      if (row.choice === 'search') li.append(searchBox(row, i, draw));
      if (food) {
        const ask = h('span', { hidden: row.servings != null }, dry(food, row) ? ' These numbers are for the cooked food. Enter how much it is cooked.' : ' The app cannot tell the amount from this line: enter it.');
        sv.addEventListener('input', () => { ask.hidden = row.servings != null; });
        li.append(h('div', { class: 'ri-line-amount' }, sv, unit, h('span', { class: 'muted small', id: `ri-sv-hint-${i}` },
          one, ask)));
        const notes = (food.warnings || []).filter((w) => w.nutrient === 'avoid_ckd' || ADDITIVE_FLAGS.includes(w.flag)).map((w) => w.message);
        if (notes.length) li.append(h('p', { class: 'hint ri-line-warn' }, notes.join(' · ')));
      } else if (row.choice === 'skip') {
        li.append(h('p', { class: 'hint' }, row.line.matches.length && !row.unknown ? 'Left out: not counted in the numbers.' : 'Find it, or leave it out: it is then not counted.'));
        if (!row.line.matches.length || row.unknown) {
          li.append(h('div', { class: 'settings-actions' }, h('button', { class: 'btn primary small', type: 'button', id: `ri-find-${i}`, 'aria-label': `Find a food for “${row.line.text}”`,
            onclick: () => { if (st.busy) return; row.choice = 'search'; row.checked = false; draw(); update(); } }, 'Find this food')));
        }
      }
      if (!row.added || food) li.append(h('label', { class: 'check', for: `ri-ok-${i}` }, ok, ' Checked'));
    };
    draw();
    return li;
  }

  /** The first food is worth choosing: the ingredient table knows the line, or the food's name has every word of it. A food that
      shares one word only ("pepperoncini rings" and onion rings) is in the list to pick, and that is all. */
  function fits(line, food) {
    if (KH.recipeKitchen.readLine(line).fdc_id != null) return true;
    const name = `${food.name} ${food.brand || ''}`.toLowerCase();
    return KH.recipeImport.foodWords(line.food_text).every((w) => name.includes(w));
  }

  /** Why a line is asked about, in a few words. */
  function whyAsked(row) {
    if (row.ai) return 'AI chose the food. Enter how much there is.';
    if (!row.line.matches.length || row.unknown) return 'The app does not know this food.';
    if (row.line.matches[0].servings == null) return row.line.amount == null ? 'The recipe gives no amount.' : 'The app cannot tell how much this is.';
    if (/\bbone[- ]?in\b|\bon the bone\b/i.test(row.line.text)) return 'This weight has the bones in it. Enter how much meat there is without them.';
    return 'The app is not sure this is the right food.';
  }

  /** A line that needs nothing: its words, the food and its weight on one row, with Change. */
  function settled(row, i, change) {
    const food = typeof row.choice === 'number' ? row.options[row.choice] : null;
    const grams = food && food.serving_g > 0 ? row.servings * food.serving_g : null;
    const weight = grams == null ? `${fmtServings(row.servings)} × ${food ? food.serving_desc : ''}` : `${grams >= 10 ? Math.round(grams) : Math.round(grams * 10) / 10} g`;
    return h('div', { class: 'ri-done' },
      h('div', { class: 'ri-done-main' },
        h('div', { class: 'ri-line-text' }, food ? ratingIcon(food.kidney_rating, { decorative: true }) : null, h('b', {}, row.line.text)),
        h('div', { class: 'muted small' }, row.ai && food ? h('span', { class: 'ai-tag' }, 'AI') : null,
          food ? `${food.name}, ${weight}${closest(row) ? ' (closest food in the list)' : ''}` : row.line.amount == null ? 'No amount given, so it is not counted.' : 'Left out: not counted in the numbers.',
          food ? KH.foodSource.warn(food) : null)),
      h('button', { class: 'btn secondary small', type: 'button', id: `ri-change-${i}`, 'aria-label': `Change “${row.line.text}”`, onclick: () => { if (!st.busy) change(); } }, 'Change'));
  }
  /** The food stands in for one that USDA does not list: the app's own closest food, or the AI's. */
  const closest = (row) => row.ai === 'closest' || (!!row.line.close && row.choice === 0 && !row.ai && row.options[0].source === 'builtin');
  const fmtServings = (v) => String(Math.round(v * 100) / 100);

  /** The unit the recipe uses for this line and what one of it weighs for this food: {label, grams}. null when the app cannot tell. */
  function recipeUnit(line, food) {
    const label = RECIPE_UNITS[line.unit];
    if (!label || !(line.amount > 0)) return null;
    const m = line.matches.find((x) => x.food.id === food.id);
    const servings = m ? m.servings : KH.recipeKitchen.lineServings(line, food);
    return servings > 0 ? { label, grams: servings * food.serving_g / line.amount } : null;
  }

  /** An amount typed as servings of the food, at least the smallest a meal keeps. `grams`: what one of its unit weighs, null for servings. */
  function servingsOf(v, grams, food) {
    return grams == null ? v : Math.max(0.01, Math.round(v * grams / food.serving_g * 100) / 100);
  }

  function searchBox(row, i, redraw) {
    const session = st, turn = st.turn;
    let search = 0; // each ingredient row has its own requests
    const input = h('input', { id: `ri-search-${i}`, class: 'search-input', type: 'search', placeholder: 'Search foods', autocomplete: 'off',
      value: KH.recipeImport.searchText(row.line.food_text), 'aria-label': `Search for “${row.line.text}”` });
    const start = input.value; // the line's own words are looked up at once
    const ul = h('ul', { class: 'list compact-list', 'aria-label': 'Search results' });
    const use = (f) => {
      let k = row.options.findIndex((o) => o.id === f.id);
      if (k < 0) { row.options.push(f); k = row.options.length - 1; }
      row.choice = k; row.ai = null;
      if (row.added) row.line.text = f.name;
      row.servings = KH.recipeKitchen.lineServings(row.line, f);
      row.checked = row.servings != null; // they chose the food and the line says how much
      row.open = !row.checked;
      redraw(); update();
      const next = $(`#ri-sv-${i}`) || $(`#ri-change-${i}`); if (next) next.focus();
    };
    const run = async () => {
      if (!current(session, turn) || !input.isConnected) return;
      const q = input.value.trim();
      const req = ++search;
      if (!q) { clear(ul); return; }
      try {
        const res = await api.foods({ q, limit: 6 });
        if (req !== search || !current(session, turn) || !input.isConnected) return;
        clear(ul);
        const foods = res.foods || [];
        if (!foods.length) ul.append(h('li', { class: 'empty-state' }, 'Nothing in your food list matches.'));
        for (const f of foods) {
          const b = h('button', { class: 'row-btn compact', type: 'button' }, ratingIcon(f.kidney_rating, { decorative: true }),
            h('div', { class: 'row-main' }, h('div', { class: 'row-title' }, f.name, KH.foodSource.warn(f)), h('div', { class: 'row-sub' }, f.serving_desc)));
          b.addEventListener('click', () => {
            if (!current(session, turn) || !input.isConnected || st.busy) return;
            use(f);
          });
          ul.append(h('li', {}, b));
        }
        KH.foodPick.more(ul, { q, foods, live: () => req === search && current(session, turn) && input.isConnected && !st.busy, onFood: use });
      } catch (err) { if (req === search && current(session, turn) && input.isConnected) toastError(err); }
    };
    input.addEventListener('input', debounce(run, 200));
    input.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); run(); } });
    setTimeout(() => { if (current(session, turn) && input.isConnected) { input.focus(); if (start && input.value === start) run(); } }, 0);
    return h('div', { class: 'field ri-search' }, input, ul);
  }

  /** The included lines: chosen food and servings. */
  const included = () => st.rows.filter((r) => typeof r.choice === 'number').map((r) => ({ row: r, food: r.options[r.choice] }));
  function makes() { const v = Number($('#ri-review-makes').value); return $('#ri-review-makes').value.trim() && v > 0 ? v : null; }

  function update() {
    if (st.step !== 'review') return;
    const div = makes() || 1;
    const totals = Object.fromEntries(NUTRIENTS.map((n) => [n.key, 0]));
    const missing = Object.fromEntries(NUTRIENTS.map((n) => [n.key, 0]));
    const inc = included().filter((x) => x.row.servings != null);
    for (const { row, food } of inc) {
      for (const n of NUTRIENTS) {
        const v = food.nutrients ? food.nutrients[n.key] : null;
        if (v == null) missing[n.key] += 1; else totals[n.key] += v * row.servings / div;
      }
    }
    const key = clear($('#ri-key'));
    for (const k of KEY_NUMBERS) {
      const unk = missing[k], none = !inc.length || unk === inc.length;
      key.append(h('div', { class: `kn${none ? ' kn-unknown' : ''}`, title: unk ? foodsNotListing(unk, k) : null,
        'aria-label': `${NUT[k].label}: ${none ? 'not listed' : `${atLeastWords(fmtNum(totals[k], k), unk)} ${NUT[k].unit}`}${unk ? `; ${foodsNotListing(unk, k)}` : ''}` },
        h('span', { class: 'kn-v' }, none ? 'not listed' : atLeast(fmtNum(totals[k], k), unk)), none ? null : h('span', { class: 'kn-u' }, NUT[k].unit), h('span', { class: 'kn-l' }, NUT[k].short)));
    }
    const rows = lineRows();
    const left = rows.filter((r) => typeof r.choice !== 'number' || r.servings == null);
    $('#ri-count').textContent = `${inc.length} of ${rows.length} ingredients counted${div !== 1 ? `, divided by ${div}` : ''}`;
    $('#ri-left-out').textContent = left.length ? `Not counted (${left.length}): ${left.map((r) => r.line.text).join('; ')}.` : '';
    // Kidney warnings for one serving: the per-serving thresholds over the chosen foods (a "not listed" value is no warning, as on
    // Today), with each food's additive and "not for kidney disease" notes. A low-treatment food stays as it is; only when every
    // counted food is one is the carbohydrate note left out, as for any low treatment.
    const per = Object.fromEntries(NUTRIENTS.map((n) => [n.key, inc.length && missing[n.key] < inc.length ? totals[n.key] : null]));
    const flags = new Set();
    for (const { food } of inc) for (const f of food.flags || []) if (ADDITIVE_FLAGS.includes(f)) flags.add(f);
    if (inc.length && inc.every(({ food }) => (food.flags || []).includes('hypo_treatment'))) flags.add('hypo_treatment');
    const warnings = inc.length ? evaluateWarnings(per, [...flags], null, 'in one serving') : [];
    for (const { food } of inc) for (const w of food.warnings || []) if (w.nutrient === 'avoid_ckd') warnings.unshift({ ...w, message: `${food.name}: ${w.message}` });
    renderWarnings($('#ri-warnings'), warnings, { emptyText: 'Nothing in one serving crosses a per-serving threshold.' });
    const allChecked = rows.every((r) => r.checked);
    const empty = rows.filter(needsAmount).length;
    const ready = allChecked && !empty && inc.length > 0 && $('#ri-review-name').value.trim();
    const open = rows.filter((r) => !r.checked).length;
    st.ready = !!ready;
    // Not ready: the button says what is left, and pressing it goes there (a report, 2026-12-26: stuck at "14 of 14").
    goButton(st.busy ? 'Saving…' : ready ? 'Save recipe' : empty ? `Enter ${empty} ${empty === 1 ? 'amount' : 'amounts'}`
      : !allChecked ? `Check ${open} ${open === 1 ? 'line' : 'lines'}` : !inc.length ? 'Choose a food' : 'Name the recipe', st.busy);
  }

  /** The first thing that keeps the recipe from being saved: an amount, a line not checked, no food at all, or the name. */
  function goToOpen(onlyLines = false) {
    const rows = lineRows();
    const row = rows.find(needsAmount) || rows.find((r) => !r.checked) || (rows.some((r) => typeof r.choice === 'number') ? null : rows[0]);
    if (!row) { (onlyLines ? $('#recipe-import-go') : $('#ri-review-name')).focus(); return; }
    if (!row.open) { row.open = true; drawRows(); }
    const i = st.rows.indexOf(row);
    const el = needsAmount(row) ? $(`#ri-sv-${i}`) : row.checked ? $(`#ri-food-${i}`) : $(`#ri-ok-${i}`);
    if (!el) return;
    el.focus({ preventScroll: true });
    if (el.scrollIntoView) el.scrollIntoView({ block: 'center' });
  }

  async function save() {
    if (!st.ready) { goToOpen(); return; }
    const session = st, turn = st.turn, onSaved = st.onSaved;
    const name = $('#ri-review-name').value.trim();
    const inc = included();
    const left = lineRows().filter((r) => typeof r.choice !== 'number');
    let note = left.length ? `Not counted: ${left.map((r) => r.line.text).join('; ')}` : null;
    if (note && note.length > NOTE_MAX) note = `${note.slice(0, NOTE_MAX - 1)}…`;
    const body = { name, note, items: inc.map(({ row, food }) => ({ food_id: food.id, servings: row.servings })), servings_made: makes(),
      steps: st.draft.steps.length ? st.draft.steps : null, source_url: st.draft.source_url || null };
    st.busy = true; goButton('Saving…', true);
    const controls = [...$('#recipe-import-body').querySelectorAll('input, select, textarea, button')];
    controls.forEach((el) => { el.disabled = true; });
    $('#recipe-import-back').disabled = true;
    try {
      const t = await api.createMeal(body);
      if (current(session, turn)) dlg.close();
      toast(`Saved “${t.name}”`, 'ok');
      if (onSaved) await onSaved(t);
    } catch (err) { if (current(session, turn) && !err.handled) toastError(err); } finally {
      session.busy = false;
      if (current(session, turn)) {
        controls.forEach((el) => { el.disabled = false; });
        $('#recipe-import-back').disabled = false;
        update();
      }
    }
  }

  $('#recipe-import-back').addEventListener('click', () => { if (!st || st.busy || st.fromApp) return; showSource(); const f = st.info.web ? $('#ri-url') : $('#ri-text'); if (f) f.focus(); });
  sheets.onSubmit($('#recipe-import-form'), (e) => {
    e.preventDefault();
    if (!st || !dlg.open || !st.info || st.busy) return;
    if (st.step === 'source') readText(); else save();
  });

  KH.recipeImportView = { open, openDraft };
})();
