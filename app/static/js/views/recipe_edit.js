/* Kidney Diet Log — the recipe editor (design note 55 step 2): a full page in the Kitchen, not a small sheet.

   #kitchen/new        a new recipe
   #kitchen/edit/<id>  change a recipe

   One page holds everything about a recipe: its photo, name and description, what meal it is for, how many servings it makes,
   prep and cook times, tags, collections, "want to try", the link it came from, the foods (each with a section such as "Sauce"
   and a short note such as "finely chopped"), the steps and the person's own notes. Save sends the saved meal
   (PUT or POST /api/meals) and then the recipe's own fields (PATCH /api/recipes/{id}); the lines always go with the foods, so a
   section stays with its food. Nothing is stored in the browser. Text only, built with h(). */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, h, clear, request, toast, toastError, state } = KH;
  const R = KH.recipeRules;
  const host = $('#kx-edit');
  if (!host || !R) return;

  const STEPS_MAX = 20; // MAX_RECIPE_STEPS (app/models.py)
  const STEP_CHARS = 500; // MAX_RECIPE_STEP_CHARS
  const HINTS = [['', 'Any main meal'], ['breakfast', 'Breakfast'], ['lunch', 'Lunch'], ['dinner', 'Dinner'], ['snack', 'Snack']];
  const kitchen = () => (KH.views && KH.views.kitchen) || null;
  const num = (x) => String(Math.round(x * 100) / 100);
  const api = {
    meal: (id) => request('GET', `/api/recipes/${id}`, undefined, { noQueue: true }),
    collections: () => request('GET', '/api/recipes/collections', undefined, { noQueue: true }),
    newCollection: (name) => request('POST', '/api/recipes/collections', { name }, { noQueue: true }),
    foods: (q) => request('GET', `/api/foods?${new URLSearchParams({ q, limit: '8' })}`, undefined, { noQueue: true }),
    save: (id, b) => (id ? request('PUT', `/api/meals/${id}`, b, { noQueue: true }) : request('POST', '/api/meals', b, { noQueue: true })),
    change: (id, b) => request('PATCH', `/api/recipes/${id}`, b, { noQueue: true }),
    photo: (id, jpeg) => request('PUT', `/api/meals/${id}/photo`, { jpeg }, { noQueue: true }),
    dropPhoto: (id) => request('DELETE', `/api/meals/${id}/photo`, undefined, { noQueue: true }),
    remove: (id) => request('DELETE', `/api/meals/${id}`, undefined, { noQueue: true }),
  };

  // The recipe being edited. `turn` drops an answer that comes back after the person moved on.
  let ed = null;
  let turn = 0;

  async function show(id) {
    const mine = ++turn;
    clear(host).append(h('p', { class: 'muted' }, 'Loading…'));
    const draft = { id: id || null, name: '', note: '', hint: '', makes: '', prep: '', cook: '', tags: '', source: '', notes: '',
      want: false, cols: new Set(), items: [], steps: [], photo: null, newPhoto: null, dropPhoto: false, busy: false, search: 0 };
    let collections = [];
    try {
      const [cols, d] = await Promise.all([api.collections().catch(() => ({ collections: [] })), id ? api.meal(id) : null]);
      collections = cols.collections || [];
      if (d) {
        await KH.loadMeals(true);
        const t = (state.meals || []).find((m) => m.id === id);
        if (!t) throw Object.assign(new Error('gone'), { status: 404 });
        const r = d.recipe;
        Object.assign(draft, {
          name: t.name, note: t.note || '', hint: t.meal_hint || '', makes: t.servings_made != null ? num(t.servings_made) : '',
          prep: r.prep_min ?? '', cook: r.cook_min ?? '', tags: (r.tags || []).join(', '), source: t.source_url || '',
          notes: d.notes || '', want: !!r.want_to_try, cols: new Set(r.collections || []), photo: r.photo ? r : null,
          steps: (t.steps || []).slice(),
          items: t.items.map((it, k) => ({ food_id: it.food_id, name: it.food_name, desc: it.serving_desc, servings: it.servings,
            section: (d.ingredients[k] && d.ingredients[k].section) || '', note: (d.ingredients[k] && d.ingredients[k].note) || '' })),
        });
      }
    } catch (e) {
      if (mine !== turn) return;
      clear(host).append(h('p', { class: 'form-error', role: 'alert' }, e && e.status === 404 ? 'This recipe is not here any more.' : 'The recipe could not be loaded. Try again.'),
        h('button', { class: 'btn secondary', type: 'button', onclick: () => kitchen() && kitchen().go('recipes') }, 'All recipes'));
      return;
    }
    if (mine !== turn) return;
    ed = draft;
    ed.collections = collections;
    draw();
  }

  // ---- the page ---------------------------------------------------------------------------------------------------------
  function field(id, label, input, hint) {
    const f = h('div', { class: 'field' }, h('label', { for: id }, label), input);
    if (hint) { const hid = `${id}-hint`; input.setAttribute('aria-describedby', hid); f.append(h('span', { class: 'hint', id: hid }, hint)); }
    return f;
  }
  function textInput(id, value, attrs = {}) {
    const el = h('input', { id, type: 'text', ...attrs });
    el.value = value;
    return el;
  }
  function bind(el, key, after) { el.addEventListener('input', () => { ed[key] = el.value; if (after) after(); }); return el; }

  function draw() {
    const page = clear(host);
    const isNew = !ed.id;
    const back = h('a', { class: 'recipe-back', href: isNew ? '#kitchen/recipes' : `#kitchen/recipe/${ed.id}`,
      onclick: (e) => { e.preventDefault(); leave(); } }, isNew ? '‹ Recipes' : '‹ Back to the recipe');
    const save = h('button', { class: 'btn primary', type: 'submit', form: 'kx-edit-form' }, isNew ? 'Save recipe' : 'Save changes');
    const cancel = h('button', { class: 'btn secondary', type: 'button', onclick: leave }, 'Cancel');
    page.append(back, h('div', { class: 'kx-edit-head' }, h('h2', { id: 'kx-edit-h', tabindex: '-1' }, isNew ? 'New recipe' : 'Edit recipe'),
      h('div', { class: 'kx-edit-actions' }, cancel, save)));

    const form = h('form', { id: 'kx-edit-form', class: 'kx-edit-form', novalidate: true });
    form.addEventListener('submit', (e) => { e.preventDefault(); submit(); });
    const side = h('div', { class: 'kx-edit-side' });
    const main = h('div', { class: 'kx-edit-main' });
    form.append(h('div', { class: 'kx-edit-layout' }, side, main));
    page.append(form);

    // left: photo, the basics, collections
    side.append(photoBox());
    const name = bind(textInput('ed-name', ed.name, { maxlength: '200', required: true, autocomplete: 'off' }), 'name');
    side.append(field('ed-name', 'Name', name));
    const note = h('textarea', { id: 'ed-note', rows: '3', maxlength: '1000' });
    note.value = ed.note;
    side.append(field('ed-note', 'Description', bind(note, 'note'), 'A line or two about it. It shows under the name.'));
    const hint = h('select', { id: 'ed-hint' }, ...HINTS.map(([v, l]) => h('option', { value: v }, l)));
    hint.value = ed.hint;
    hint.addEventListener('change', () => { ed.hint = hint.value; });
    const makes = bind(h('input', { id: 'ed-makes', type: 'number', inputmode: 'decimal', min: '0.25', max: '100', step: '0.25', placeholder: '4', value: ed.makes }), 'makes');
    side.append(h('div', { class: 'kx-edit-pair' }, field('ed-hint', 'Meant for', hint), field('ed-makes', 'Makes (servings)', makes)));
    const prep = bind(h('input', { id: 'ed-prep', type: 'number', inputmode: 'numeric', min: '0', max: '1440', value: ed.prep }), 'prep');
    const cook = bind(h('input', { id: 'ed-cook', type: 'number', inputmode: 'numeric', min: '0', max: '4320', value: ed.cook }), 'cook');
    side.append(h('div', { class: 'kx-edit-pair' }, field('ed-prep', 'Prep minutes', prep), field('ed-cook', 'Cook minutes', cook)));
    side.append(field('ed-tags', 'Tags', bind(textInput('ed-tags', ed.tags, { maxlength: '300', placeholder: 'dinner, soup, quick' }), 'tags'), 'Commas between them.'));
    side.append(field('ed-source', 'Where it came from', bind(textInput('ed-source', ed.source, { type: 'url', maxlength: '900', placeholder: 'https://…', inputmode: 'url' }), 'source')));
    side.append(collectionsBox());

    // right: foods, steps, notes
    main.append(foodsBox(), stepsBox());
    const notes = h('textarea', { id: 'ed-notes', rows: '5', maxlength: String(R.NOTES_MAX) });
    notes.value = ed.notes;
    main.append(h('div', { class: 'card kx-edit-card' }, h('h3', { class: 'recipe-h' }, 'My notes'),
      field('ed-notes', 'Notes for next time', bind(notes, 'notes'), 'Only you see them. For example: use the big pan, kids like extra lemon.')));

    const foot = h('div', { class: 'kx-edit-foot' });
    foot.append(h('button', { class: 'btn primary', type: 'submit' }, isNew ? 'Save recipe' : 'Save changes'),
      h('button', { class: 'btn secondary', type: 'button', onclick: leave }, 'Cancel'));
    if (!isNew) {
      const del = h('button', { class: 'btn danger-link link-btn', type: 'button' }, 'Delete recipe');
      del.addEventListener('click', () => KH.confirm.inline(foot, del, {
        message: `Delete the recipe "${ed.name}"? Logged entries are not affected.`, confirmText: 'Delete recipe',
        onConfirm: async () => {
          try { await api.remove(ed.id); } catch (e) { toastError(e); return false; }
          toast(`Deleted "${ed.name}".`, 'ok');
          KH.invalidateMeals();
          ed = null;
          if (KH.views.recipes) KH.views.recipes.load();
          if (kitchen()) kitchen().go('recipes');
          return true;
        },
      }));
      foot.append(del);
    }
    form.append(foot);
    const head = $('#kx-edit-h');
    if (head) head.focus({ preventScroll: true });
  }

  // ---- photo ------------------------------------------------------------------------------------------------------------
  function photoBox() {
    const box = h('div', { class: 'kx-edit-photo' });
    const img = h('img', { class: 'kx-edit-img', alt: '' });
    const show = (jpeg) => { img.src = KH.mealPhoto.url(jpeg); img.onload = () => URL.revokeObjectURL(img.src); };
    const has = (ed.newPhoto || (ed.photo && !ed.dropPhoto));
    if (ed.newPhoto) { show(ed.newPhoto); img.alt = 'The new photo'; }
    else if (ed.photo && !ed.dropPhoto) {
      request('GET', `/api/meals/${ed.id}/photo`, undefined, { noQueue: true }).then((got) => { show(got.jpeg); img.alt = `Your photo of ${ed.name}`; }).catch(() => {});
    }
    const pick = h('input', { type: 'file', id: 'ed-photo', accept: 'image/*', hidden: true, 'aria-label': 'Photo of the recipe' });
    pick.addEventListener('change', async () => {
      const f = pick.files && pick.files[0];
      if (!f) return;
      try { ed.newPhoto = await KH.mealPhoto.prepare(f); ed.dropPhoto = false; } catch (e) { toastError(e); return; }
      redrawPhoto(box);
    });
    box.append(has ? img : h('div', { class: 'kx-edit-noimg' }, 'No photo yet'),
      h('div', { class: 'kx-edit-photo-btns' }, pick, h('button', { class: 'btn secondary', type: 'button', onclick: () => pick.click() }, has ? 'Change photo' : 'Add a photo'),
        has ? h('button', { class: 'btn secondary', type: 'button', onclick: (e) => {
          KH.confirm.inline(e.currentTarget.parentElement, e.currentTarget, { message: 'Take the photo off this recipe?', confirmText: 'Remove photo',
            onConfirm: async () => { ed.newPhoto = null; ed.dropPhoto = !!ed.photo; redrawPhoto(box); return true; } });
        } }, 'Remove photo') : null));
    if (!KH.mealPhoto) box.hidden = true;
    return box;
  }
  function redrawPhoto(box) { box.replaceWith(photoBox()); }

  // ---- collections ------------------------------------------------------------------------------------------------------
  function collectionsBox() {
    const box = h('fieldset', { class: 'kx-edit-cols' }, h('legend', {}, 'Collections'));
    const want = h('input', { type: 'checkbox', id: 'ed-want' });
    want.checked = ed.want;
    want.addEventListener('change', () => { ed.want = want.checked; });
    box.append(h('label', { class: 'kx-check', for: 'ed-want' }, want, ' Want to try'));
    for (const c of ed.collections) {
      const id = `ed-col-${c.id}`;
      const box1 = h('input', { type: 'checkbox', id });
      box1.checked = ed.cols.has(c.id);
      box1.addEventListener('change', () => { if (box1.checked) ed.cols.add(c.id); else ed.cols.delete(c.id); });
      box.append(h('label', { class: 'kx-check', for: id }, box1, ` ${c.name}`));
    }
    const name = h('input', { type: 'text', id: 'ed-newcol', maxlength: '40', placeholder: 'Weeknight dinners', autocomplete: 'off' });
    const add = h('button', { class: 'btn secondary', type: 'button' }, 'Add');
    const make = async () => {
      const v = name.value.trim();
      if (!v) { name.focus(); return; }
      add.disabled = true;
      try {
        const c = await api.newCollection(v);
        ed.collections.push(c);
        ed.cols.add(c.id);
        box.replaceWith(collectionsBox());
        if (kitchen()) kitchen().loadCollections();
      } catch (e) { toastError(e); add.disabled = false; }
    };
    add.addEventListener('click', make);
    name.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); make(); } });
    box.append(h('div', { class: 'kx-edit-newcol' }, h('label', { for: 'ed-newcol', class: 'sr-only' }, 'New collection'), name, add));
    return box;
  }

  // ---- foods ------------------------------------------------------------------------------------------------------------
  function foodsBox() {
    const card = h('div', { class: 'card kx-edit-card', id: 'ed-foods' });
    const sections = [...new Set(ed.items.map((i) => i.section).filter(Boolean))];
    card.append(h('h3', { class: 'recipe-h' }, 'Ingredients', h('span', { class: 'recipe-h-sub' }, ed.items.length ? ` · ${ed.items.length}` : '')),
      h('p', { class: 'hint' }, 'Amounts are for the whole recipe. A section groups foods, for example Dough or Sauce.'));
    const list = h('datalist', { id: 'ed-sections' }, ...sections.map((s) => h('option', { value: s })));
    card.append(list);
    const ol = h('ol', { class: 'kx-edit-foods' });
    if (!ed.items.length) ol.append(h('li', { class: 'empty-state' }, 'No foods yet. Search below to add them.'));
    ed.items.forEach((it, k) => {
      const sv = h('input', { type: 'number', id: `ed-sv-${k}`, inputmode: 'decimal', min: '0.25', step: '0.25', value: num(it.servings) });
      sv.setAttribute('aria-label', `Servings of ${it.name}`);
      sv.addEventListener('input', () => { const v = Number(sv.value); if (v > 0) it.servings = v; });
      const sec = textInput(`ed-sec-${k}`, it.section, { maxlength: String(R.SECTION_MAX), list: 'ed-sections', placeholder: 'Sauce', 'aria-label': `Section for ${it.name}` });
      sec.addEventListener('input', () => { it.section = sec.value; });
      sec.addEventListener('change', () => redraw('#ed-foods', foodsBox, `#ed-sec-${k}`));
      const note = textInput(`ed-fnote-${k}`, it.note, { maxlength: String(R.LINE_NOTE_MAX), placeholder: 'finely chopped', 'aria-label': `Note for ${it.name}` });
      note.addEventListener('input', () => { it.note = note.value; });
      const small = (label, input, extra) => h('label', { class: 'kx-edit-mini', for: input.id }, h('span', { class: 'kx-edit-mini-l' }, label), input, extra || null);
      ol.append(h('li', { class: 'kx-edit-food' },
        h('div', { class: 'kx-edit-food-name' }, h('b', {}, it.name), KH.foodSource.byId(it.food_id), h('span', { class: 'muted small' }, ` · ${num(it.servings)} × ${it.desc || 'serving'}`)),
        h('div', { class: 'kx-edit-food-fields' },
          small('Servings', sv),
          small('Section', sec),
          small('Note', note),
          moveButtons(ed.items, k, it.name, () => redraw('#ed-foods', foodsBox)))));
    });
    card.append(ol);

    // search to add a food
    const q = h('input', { type: 'search', id: 'ed-food-q', placeholder: 'Search foods to add', autocomplete: 'off' });
    const found = h('ul', { class: 'kx-edit-found', 'aria-live': 'polite' });
    let timer = null;
    const run = async () => {
      const mine = ++ed.search;
      const text = q.value.trim();
      clear(found);
      if (!text) return;
      let res;
      try { res = await api.foods(text); } catch (e) { if (mine === ed.search) toastError(e); return; }
      if (!ed || mine !== ed.search) return;
      const foods = res.foods || [];
      if (!foods.length) found.append(h('li', { class: 'empty-state' }, 'Nothing in your food list matches.'));
      const use = (f) => {
        const last = ed.items[ed.items.length - 1];
        ed.items.push({ food_id: f.id, name: f.name, desc: f.serving_desc, servings: 1, section: last ? last.section : '', note: '' });
        redraw('#ed-foods', foodsBox, '#ed-food-q');
      };
      for (const f of foods) {
        found.append(h('li', {}, h('button', { class: 'row-btn compact', type: 'button', onclick: () => use(f) }, h('div', { class: 'row-main' }, h('div', { class: 'row-title' }, f.name, KH.foodSource.warn(f)), h('div', { class: 'row-sub' }, f.serving_desc)), h('span', { class: 'add-word' }, '+ Add'))));
      }
      KH.foodPick.more(found, { q: text, foods, live: () => !!ed && mine === ed.search && q.isConnected, onFood: use });
    };
    q.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 200); });
    q.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); clearTimeout(timer); run(); } });
    card.append(h('div', { class: 'field' }, h('label', { for: q.id }, 'Add a food'), q), found);
    return card;
  }

  // ↑ ↓ and remove, for a food or a step.
  function moveButtons(list, k, label, after) {
    const swap = (j) => { [list[k], list[j]] = [list[j], list[k]]; after(); };
    return h('div', { class: 'kx-edit-move' },
      h('button', { class: 'icon-btn', type: 'button', 'aria-label': `Move ${label} up`, disabled: k === 0, onclick: () => swap(k - 1) }, '↑'),
      h('button', { class: 'icon-btn', type: 'button', 'aria-label': `Move ${label} down`, disabled: k === list.length - 1, onclick: () => swap(k + 1) }, '↓'),
      h('button', { class: 'icon-btn', type: 'button', 'aria-label': `Remove ${label}`, onclick: () => { list.splice(k, 1); after(); } }, '✕'));
  }
  function redraw(sel, make, focus) {
    // Leave the focused field first: its blur can fire a change that redraws this box, so look the box up after it.
    const was = $(sel);
    if (was && was.contains(document.activeElement)) document.activeElement.blur();
    const old = $(sel);
    if (!old) return;
    old.replaceWith(make());
    if (focus) { const el = $(focus); if (el) el.focus(); }
  }

  // ---- steps ------------------------------------------------------------------------------------------------------------
  function stepsBox() {
    const card = h('div', { class: 'card kx-edit-card', id: 'ed-steps' });
    card.append(h('h3', { class: 'recipe-h' }, 'Steps', h('span', { class: 'recipe-h-sub' }, ed.steps.length ? ` · ${ed.steps.length}` : '')),
      h('p', { class: 'hint' }, 'One thing to do in each step. A time such as "bake 25 minutes" gets a timer button.'));
    const ol = h('ol', { class: 'kx-edit-steps' });
    ed.steps.forEach((s, k) => {
      const ta = h('textarea', { id: `ed-step-${k}`, rows: '2', maxlength: String(STEP_CHARS) });
      ta.value = s;
      ta.addEventListener('input', () => { ed.steps[k] = ta.value; });
      ol.append(h('li', { class: 'kx-edit-step' }, h('span', { class: 'kx-edit-step-n', 'aria-hidden': 'true' }, String(k + 1)),
        h('label', { for: ta.id, class: 'sr-only' }, `Step ${k + 1}`), ta, moveButtons(ed.steps, k, `step ${k + 1}`, () => redraw('#ed-steps', stepsBox))));
    });
    card.append(ol);
    const add = h('button', { class: 'btn secondary', type: 'button', disabled: ed.steps.length >= STEPS_MAX }, '+ Add a step');
    add.addEventListener('click', () => { ed.steps.push(''); redraw('#ed-steps', stepsBox, `#ed-step-${ed.steps.length - 1}`); });
    card.append(add);
    if (ed.steps.length >= STEPS_MAX) card.append(h('p', { class: 'hint' }, `A recipe holds up to ${STEPS_MAX} steps.`));
    return card;
  }

  // ---- save -------------------------------------------------------------------------------------------------------------
  function problem(msg, sel) { toast(msg, 'error'); const el = $(sel); if (el) el.focus(); }
  async function submit() {
    if (!ed || ed.busy) return;
    const name = ed.name.trim();
    if (!name) return problem('Give the recipe a name.', '#ed-name');
    if (!ed.items.length) return problem('Add at least one food.', '#ed-food-q');
    const makes = String(ed.makes).trim();
    if (makes && !(Number(makes) >= 0.25 && Number(makes) <= 100)) return problem('Makes is a number of servings from 0.25 to 100.', '#ed-makes');
    const steps = ed.steps.map((s) => s.trim()).filter(Boolean);
    const servingsMade = makes ? Number(makes) : null;
    if (!R.isRecipe(servingsMade, steps)) return problem('Add a step, or say how many servings it makes.', '#ed-makes');
    const mins = (v, max) => (String(v).trim() === '' ? null : Math.min(max, Math.max(0, Math.round(Number(v)))));
    if ([ed.prep, ed.cook].some((v) => String(v).trim() !== '' && !Number.isFinite(Number(v)))) return problem('Times are whole minutes.', '#ed-prep');
    const body = { name, note: ed.note.trim() || null, meal_hint: ed.hint || null, servings_made: servingsMade, steps: steps.length ? steps : null,
      source_url: ed.source.trim() || null, items: ed.items.map((it) => ({ food_id: it.food_id, servings: it.servings })) };
    const extra = { prep_min: mins(ed.prep, 1440), cook_min: mins(ed.cook, 4320), tags: R.cleanTags(ed.tags.split(',')), notes: ed.notes,
      want_to_try: ed.want, lines: ed.items.map((it) => ({ section: it.section, note: it.note })), collections: [...ed.cols] };
    ed.busy = true;
    const editing = ed;
    for (const b of host.querySelectorAll('button[type=submit]')) b.disabled = true;
    try {
      const t = await api.save(editing.id, body);
      editing.id = t.id;
      await api.change(t.id, extra);
      if (editing.newPhoto) await api.photo(t.id, editing.newPhoto);
      else if (editing.dropPhoto) await api.dropPhoto(t.id);
      toast(`Saved "${t.name}".`, 'ok');
      KH.invalidateMeals();
      if (KH.views.recipes) KH.views.recipes.load();
      if (kitchen()) { kitchen().loadCollections(); if (ed === editing) kitchen().go(`recipe/${t.id}`, { replace: true }); }
      ed = null;
    } catch (e) {
      toastError(e);
    } finally {
      editing.busy = false;
      for (const b of host.querySelectorAll('button[type=submit]')) b.disabled = false;
    }
  }

  function leave() {
    const id = ed && ed.id;
    ed = null;
    turn += 1;
    if (history.length > 1) history.back();
    else if (kitchen()) kitchen().go(id ? `recipe/${id}` : 'recipes');
  }

  KH.views = KH.views || {};
  KH.views.recipeEdit = { show };
})();
