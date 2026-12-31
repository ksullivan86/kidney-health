// Run the real pantry view against the shared fake page with held saves/deletes.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { makePage, deferred, settle } from './fake_page.mjs';
import { noPhotos, noSources } from './no_photos.mjs';

async function auditPantryReplies(source, makePage, deferred, settle) {
  function setup() {
    const page = makePage(), calls = [], toasts = [];
    const dlg = page.$('#sheet-pantry');
    for (const cls of ['sheet-title', 'sheet-sub', 'sheet-body', 'sheet-foot']) dlg.append(page.h('div', {class: cls}));
    const item = {id: 1, name: 'Existing stock', food_id: null, food_name: null, place: 'cupboard', packs: 1,
      pack_g: 100, open_g: null, tare_g: null, best_before: null, barcode: null};
    const KH = { pics: noPhotos, foodSource: noSources,
      ...page,
      $(selector, scope) {
        if (selector === 'input[name="pantry-place"]:checked') return page.$$('input', scope).find(x => x.attrs.name === 'pantry-place' && x.checked);
        return page.$(selector, scope);
      },
      h(tag, attrs, ...kids) {
        const el = page.h(tag, attrs, ...kids);
        for (const name of ['value', 'checked', 'hidden', 'disabled']) if (attrs && name in attrs) el[name] = name === 'value' ? String(attrs[name]) : !!attrs[name];
        return el;
      },
      pantry: {PLACES: ['cupboard'], UNITS: ['g', 'ml', 'pcs'], amountText: () => '100 g'},
      util: {todayStr: () => '2026-12-10'},
      sheets: {setup() {}, open(d) { d.showModal(); }},
      toast: (text, kind) => toasts.push({text, kind}),
      toastError: e => toasts.push({text: e.detail || e.message, kind: 'error'}),
      api: {foods: async () => ({foods: []})},
      // Like core.js: the person says yes at once, and a failed remove is shown as a toast.
      confirm: {async inline(host, trigger, opts) {
        try { await opts.onConfirm(); } catch (e) { toasts.push({text: e.detail || e.message, kind: 'error'}); }
      }},
      request(method, path, body) {
        if (method === 'GET') return Promise.resolve(path === '/api/pantry' ? {items: [item]} : path === '/api/scale' ? {available: false} : null);
        const d = deferred(); calls.push({...d, method, path, body}); return d.promise;
      }
    };
    KH.scaleLive = {there: async () => false, picker: () => ({el: page.h('select'), draw() {}}),
      reader: () => ({open: false, start: async () => {}, stop() {}, takeOver() {}, use() {}})};
    new Function('window', source)({KH});
    const open = async mode => {
      KH.views.pantry.open(); await settle();
      if (mode === 'new') page.button(dlg, 'Add an item').click();
      else page.find(dlg, x => x.classList.contains('pantry-row'))[0].click();
      await settle();
    };
    return {...page, dlg, KH, calls, toasts, open};
  }
  const results = [];
  for (const action of ['new', 'edit', 'remove']) for (const failure of [false, true]) {
    const p = setup(); await p.open(action === 'new' ? 'new' : 'edit');
    if (action !== 'remove') p.$('#pantry-name').value = 'Earlier draft';
    p.button(p.dlg, action === 'new' ? 'Add' : action === 'edit' ? 'Save' : 'Remove').click();
    await settle();
    p.dlg.close(); await p.open('new'); p.$('#pantry-name').value = 'Keep this draft';
    if (failure) p.calls[0].reject({detail: 'Earlier save failed'}); else p.calls[0].resolve({});
    await settle();
    const field = p.$('#pantry-name');
    const kept = p.$('.sheet-title', p.dlg).textContent === 'Add to the pantry' && field.isConnected && field.value === 'Keep this draft';
    const announced = !failure || p.toasts.some(t => t.kind === 'error');
    results.push({action, failure, kept, announced, pass: kept && announced});
  }
  for (const failure of [false, true]) {
    const p = setup(); await p.open('new'); p.$('#pantry-name').value = 'Current draft';
    p.button(p.dlg, 'Add').click(); await settle();
    if (failure) p.calls[0].reject({detail: 'Check this item'}); else p.calls[0].resolve({});
    await settle();
    const pass = failure ? p.$('#pantry-name').isConnected && p.$('.form-error',p.dlg).textContent === 'Check this item'
      : p.$('.sheet-title', p.dlg).textContent === 'Pantry';
    results.push({action: 'current', failure, pass});
  }
  return results;
}

const source = readFileSync(new URL('../../app/static/js/views/pantry.js', import.meta.url), 'utf8');
const results = await auditPantryReplies(source, makePage, deferred, settle);
for (const result of results) assert.equal(result.pass, true, JSON.stringify(result));
console.log(JSON.stringify({ok: true, checks: results.length}));
