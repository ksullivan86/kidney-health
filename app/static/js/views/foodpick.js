/* Kidney Diet Log — picking a food without adding it to the pantry first (owner, 2026-12-25: "the meal prep should also have a
   scanner or add from pantry").

   Meal prep (js/views/preps.js) and Cook together (js/views/cook.js) use these beside their food search:
   * KH.foodPick.scanButton(onFood): scans a barcode and hands back the food. A food in no database is added from its pack on the
     way. Nothing goes in the pantry.
   * KH.foodPick.pantryList(onFood): the pantry as a list to pick from, with a search box. An item with no food linked is not listed,
     because the app does not know what is in it.
   * KH.foodPick.more(list, { q, foods, live, onFood }): under a search of the food list, what to do when the food is not there. USDA's
     closest foods come a moment after typing stops, and "Add it as a new food" takes the numbers from a label. A picked USDA food is
     saved in the food list on the way. Without it, "No foods match" left the person stuck (a family member, 2026-12-26: "Won't find
     the item and won't let me fix it"). `live()` says whether this search is still the one on screen.
   onFood gets { id, name, serving_g, serving_desc }; serving_g is null for a food only someone else in the household can open.

   Text only, built with h(). */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, clear, toast } = KH;
  const DEVICE = () => !!(KH.flags && KH.flags.DEVICE);
  const DEMO = () => !!(KH.flags && KH.flags.MOCK) && !DEVICE();
  const canScan = () => !!(KH.scan && typeof KH.scan.open === 'function');

  function scanButton(onFood, text = 'Scan a food') {
    if (!canScan()) return null;
    return h('button', { type: 'button', class: 'btn secondary', onclick: (e) => KH.scan.open({ trigger: e.currentTarget, use: { title: 'Scan a food', save: 'Save and use it' },
      onPick: ({ food, warning = null }) => { if (!food) return; if (warning) toast(warning); onFood(food); } }) }, text);
  }

  function pantryList(onFood) {
    const status = h('p', { class: 'muted', role: 'status' }, 'Loading your pantry…');
    const q = h('input', { id: 'food-pick-q', type: 'search', maxlength: '80', autocomplete: 'off', placeholder: 'Search the pantry', 'aria-label': 'Search the pantry', hidden: true });
    const list = h('ul', { class: 'list compact-list', 'aria-label': 'Your pantry' });
    let items = [];
    const take = async (it) => {
      let food = null;
      try { food = await KH.api.food(it.food_id); } catch (e) { if (!e || e.status !== 404) { KH.toastError(e); return; } }
      onFood(food || { id: it.food_id, name: it.food_name || it.name, serving_g: null });
    };
    const draw = () => {
      const want = q.value.trim().toLowerCase();
      const found = items.filter((it) => !want || `${it.name} ${it.food_name || ''}`.toLowerCase().includes(want));
      clear(list).append(...found.map((it) => h('li', {}, h('button', { type: 'button', class: 'row-btn compact', onclick: () => take(it) },
        h('div', { class: 'row-main' }, h('div', { class: 'row-title' }, it.name), h('div', { class: 'row-sub' }, KH.pantry.amountText(it)))))));
      status.textContent = found.length ? '' : want ? 'Nothing in the pantry has that name.' : 'Your pantry has nothing to use yet. Scan or search for a food instead.';
    };
    q.addEventListener('input', draw);
    KH.request('GET', '/api/pantry').then((out) => {
      items = out.items.filter((it) => it.food_id != null && (it.packs > 0 || it.open_g > 0));
      q.hidden = items.length < 8;
      draw();
    }, (e) => { status.textContent = e && e.status === 503 && e.detail ? e.detail : 'Your pantry could not be loaded. Try again.'; });
    return h('div', {}, q, status, list);
  }

  let usdaOff = false; // the server said it has no USDA key: not asked again until the app is opened again
  const canUsda = (q) => !usdaOff && q.length >= 3 && !DEMO();
  const usdaWords = (q) => [...new Set(q.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter((w) => w.length > 2 && !['and', 'the', 'with', 'for'].includes(w)))]
    .map((w) => (w.length > 4 ? w.replace(/(es|s)$/, '') : w));
  // USDA also answers with foods that share one word ("Squash, raw" for a turkey and squash chili). Only foods with more than half of
  // the words are given, the closest first, without those already in `foods`.
  async function usdaClosest(q, foods = [], limit = 8) {
    let res;
    try { res = await KH.api.usdaSearch(q); } catch (e) { if (e.status === 503 && !DEVICE()) usdaOff = true; return []; }
    const known = new Set(foods.map((f) => f.fdc_id).filter(Boolean));
    const words = usdaWords(q);
    const share = (f) => { const t = `${f.description} ${f.brand || ''}`.toLowerCase(); return words.filter((w) => t.includes(w)).length / (words.length || 1); };
    return (res.foods || []).filter((f) => !known.has(f.fdc_id)).map((f) => ({ f, s: share(f) })).filter((x) => x.s > 0.5)
      .sort((a, b) => b.s - a.s).map((x) => x.f).slice(0, limit);
  }

  function more(list, { q, foods = [], live, onFood }) {
    const row = (title, sub, tag, onclick) => h('li', { class: 'food-pick-more' }, h('button', { type: 'button', class: 'row-btn compact', onclick },
      h('div', { class: 'row-main' }, h('div', { class: 'row-title' }, title, tag ? h('span', { class: 'food-source' }, tag) : null), sub ? h('div', { class: 'row-sub' }, sub) : null)));
    const quick = KH.views && KH.views.add && KH.views.add.openQuick;
    const fresh = quick ? row(`Add “${q}” as a new food`, 'Type its numbers from a label.', null, (e) => quick({ name: q, trigger: e.currentTarget,
      saveText: 'Save and use it', onSaved: ({ food }) => { if (live()) onFood(food); } })) : null;
    if (fresh) list.append(fresh);
    if (!canUsda(q)) return;
    const wait = foods.length ? null : h('li', { class: 'empty-state', role: 'status' }, 'Looking in USDA’s food list…');
    if (wait) list.insertBefore(wait, fresh);
    setTimeout(async () => {
      if (!live()) return;
      const found = await usdaClosest(q, foods, 6);
      if (!live()) return;
      if (wait) wait.remove();
      if (!found.length && !foods.length) list.insertBefore(h('li', { class: 'empty-state' }, 'USDA has nothing close. Try fewer or simpler words.'), fresh);
      for (const f of found) {
        list.insertBefore(row(f.description, [f.brand, f.category].filter(Boolean).join(' · ') || null, 'USDA', async (e) => {
          const b = e.currentTarget;
          b.disabled = true;
          try { const food = await KH.api.usdaImport(f.fdc_id); if (live()) onFood(food); } catch (err) { if (live()) KH.toastError(err); } finally { b.disabled = false; }
        }), fresh);
      }
    }, 600);
  }

  KH.foodPick = { scanButton, pantryList, canUsda, usdaClosest, more };
})();
