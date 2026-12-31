/* Kidney Diet Log — where food numbers come from (owner, 2026-12-31: "what data sources are enabled and explain what each one is good
   as the quality/accuracy of the database. for open food facts the open food facts tag should be red for a warning it needs to be double
   checked unless its one the user has confirmed in the past").

   * KH.foodSource.tag(food): the tag with the source's name. An Open Food Facts food is red and says "double check" until the person
     checked its numbers against the label. warn(food): that tag only, null for other sources. byId(id): the same for a screen that knows
     only the food's id; it stays hidden unless the food needs a check.
   * KH.foodSource.checkRow(food): under the warning on a food: "They match my label", or when it was checked, with Undo.
   * KH.foodSource.list(): each source, on or off, what it is good for and how far to trust it. The iPhone app's setup shows it as a step
     (js/views/welcome.js), the web app once after an account is made (firstRun), and Settings → Food data at any time (open).
   The checks are GET and PUT /api/foods/checks (app/food_checks.py). What is said about each source, and where it comes from, is in
   docs/dev/research/76-food-sources.md. It informs and never stops anything. Text only. */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, h, clear, request, state, toast, toastError } = KH;
  const C = KH.foodChecks;
  const NUT = KH.rules.NUT;
  const DEVICE = !!(KH.flags && KH.flags.DEVICE);
  const GENERAL = KH.rules.EDITION === 'general';
  const NAMES = { builtin: 'Food list', usda: 'USDA', off: 'Open Food Facts', custom: 'Your food', user: 'Your food' };
  const FRESH_MS = 60000;

  // ---- what the person checked ----
  let known = { user: null, at: 0, marks: new Map(), ids: new Set() };
  let asking = null;
  const who = () => (state.me ? state.me.id : null);
  const mine = () => (known.user === who() ? known : { marks: new Map(), ids: new Set(), at: 0 });
  function take(view) {
    known = { user: who(), at: Date.now(), marks: new Map((view.checks || []).map((c) => [c.gtin, c])), ids: new Set(view.double_check || []) };
    repaint();
  }
  function load() {
    if (asking || Date.now() - mine().at < FRESH_MS) return asking || Promise.resolve();
    asking = request('GET', '/api/foods/checks', undefined, { noQueue: true }).then(take, () => { known = { ...mine(), user: who(), at: Date.now() }; }) // offline: the tags stay as they are
      .finally(() => { asking = null; });
    return asking;
  }
  function forget() { known = { ...known, at: 0 }; load(); }

  const checkOf = (food) => { const c = food && food.gtin ? mine().marks.get(food.gtin) : null; return c && c.mark != null ? c : null; };
  function isChecked(food) { const c = checkOf(food); return !!c && c.mark === C.markOf(food); }
  const forLow = (food) => !!food && (food.flags || []).includes('hypo_treatment'); // nothing stands in the way of treating a low
  const needsCheck = (food) => (forLow(food) ? false : C.fromOff(food) ? !isChecked(food) : !!food && food.source === 'custom' && mine().ids.has(food.id));

  // ---- the tag ----
  function paint(el) {
    const { food, id } = el.khFood;
    const red = food ? needsCheck(food) : mine().ids.has(id);
    el.className = `food-source${red ? ' needs-check' : ''}`;
    el.hidden = !food && !red;
    el.textContent = red ? 'Open Food Facts: double check' : food && C.fromOff(food) ? `Open Food Facts${isChecked(food) ? ': checked' : ''}` : '';
  }
  function repaint() { for (const el of document.querySelectorAll('[data-off-tag]')) if (el.khFood) paint(el); }
  function offTag(about) {
    const el = h('span', { class: 'food-source', 'data-off-tag': '' });
    el.khFood = about;
    paint(el);
    load();
    return el;
  }
  const warn = (food) => (C.fromOff(food) || needsCheck(food) ? offTag({ food }) : null);
  const byId = (id) => (id == null ? null : offTag({ id: Number(id) }));
  const plain = (text) => h('span', { class: 'food-source' }, text);
  const nameOf = (food) => NAMES[food.source] || food.source;
  const tag = (food) => warn(food) || plain(KH.foodSource.nameOf(food));

  // ---- checking a food ----
  const LOOK_FOR = GENERAL ? ['calories_kcal', 'carbs_g', 'sodium_mg'] : ['sodium_mg', 'potassium_mg', 'phosphorus_mg'];
  function checkRow(food, { onChange = null } = {}) {
    const box = h('div', { class: 'food-check' });
    if (!C.fromOff(food) || !food.gtin) return box;
    const save = async (mark, said) => {
      for (const b of box.querySelectorAll('button')) b.disabled = true;
      try {
        take(await request('PUT', `/api/foods/checks/${food.gtin}`, { mark }, { noQueue: true }));
        toast(said);
        draw();
        if (onChange) onChange();
        const b = box.querySelector('button');
        if (b) b.focus();
      } catch (e) { for (const b of box.querySelectorAll('button')) b.disabled = false; if (!e.handled) toastError(e); }
    };
    function draw() {
      const old = checkOf(food);
      const gone = LOOK_FOR.filter((k) => (food.nutrients || {})[k] == null).map((k) => NUT[k].label.toLowerCase());
      const missing = gone.length ? `Not listed: ${gone.join(', ')}. That does not mean zero.` : '';
      if (isChecked(food)) {
        clear(box).append(h('p', { class: 'food-check-done' }, `✓ You checked these numbers on ${new Date(old.checked_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}. `,
          h('button', { class: 'link-btn', type: 'button', onclick: () => save(null, 'Marked for a double check again.') }, 'Undo')), missing ? h('p', { class: 'hint' }, missing) : '');
        return;
      }
      clear(box).append(old ? h('p', { class: 'hint' }, 'The numbers changed since you checked this food. Check them again.') : '',
        missing ? h('p', { class: 'hint' }, missing) : '',
        h('button', { class: 'btn secondary small', type: 'button', onclick: () => save(C.markOf(food), 'Thanks. This food is marked as checked.') }, 'They match my label'));
    }
    draw();
    if (!mine().at) load().then(() => { if (box.isConnected) draw(); });
    return box;
  }

  // ---- the sources ----
  async function status() {
    const out = { usda: null, off: null, ai: null, offItem: null };
    const settled = (p) => p.catch(() => null);
    const [settings, meta, keys, ai, services, server] = await Promise.all([
      settled(KH.api.mySettings()),
      DEVICE ? null : settled(request('GET', '/api/meta', undefined, { noQueue: true })),
      DEVICE ? null : settled(KH.api.myKeys()),
      KH.ai ? settled(KH.ai.api.me()) : null,
      DEVICE && KH.mock.device ? settled(KH.mock.device.lookup({ kind: 'services' })) : null,
      DEVICE && KH.mock.serverApi ? settled(KH.mock.serverApi.check()) : null]);
    const item = settings && settings.settings ? settings.settings['food.off_consent'] : null;
    out.offItem = item;
    const caps = meta && meta.capabilities;
    if (DEVICE) out.usda = !!(services && services.usda) || !!(server && server.state === 'both');
    else {
      const key = keys && (keys.providers || []).find((p) => p.provider === 'usda');
      out.usda = key ? key.effective === 'own' || key.effective === 'shared' : caps ? caps.barcode_usda : null;
    }
    if (item) { out.off = item.value === true; out.offBlocked = !!(out.off && caps && caps.barcode_off === false); }
    out.ai = !!(ai && ai.settings && ai.settings.opt_in);
    return out;
  }
  const pill = (on, no = 'Off') => (on === null ? null : h('span', { class: `state-pill ${on ? 'on' : 'off'}` }, on ? 'On' : no));
  const source = ({ id, name, on, no, good, trust, level, extra = null }) => h('li', { class: 'food-source-item', id: `source-${id}` },
    h('div', { class: 'food-source-head' }, h('b', {}, name), pill(on, no)),
    h('p', {}, h('b', {}, 'Good for: '), good),
    h('p', {}, h('b', {}, 'Accuracy: '), h('span', { class: `trust ${level[0]}` }, level[1]), ` ${trust}`), extra);

  /** The list, filled in once it is known what is on. Turning Open Food Facts on or off here is the one switch it has. */
  function list() {
    const box = h('div', { class: 'food-source-list' }, h('p', { class: 'muted' }, 'Loading…'));
    const draw = async () => {
      const s = await status();
      const more = await Promise.all(KH.foodSource.extra.map((make) => make(s, source))); // a source only the other app has
      const offHost = h('div', {});
      const usdaNo = DEVICE ? 'To turn it on, connect your server, or add your own free USDA key in Settings under Food data.' : 'It needs a USDA key. Add one in Settings under Food data, or ask your admin.';
      const items = [
        source({ id: 'list', name: 'The app\'s food list', on: true, good: 'everyday foods, such as fruit, meat, rice and milk. It works with no connection.',
          level: ['high', 'High.'], trust: 'Almost all of it is from USDA\'s own records: lab tests, published studies and calculations. The food on your plate can still differ a little.' }),
        source({ id: 'usda', name: 'USDA FoodData Central', on: s.usda, no: 'Not set up', good: 'plain foods and packaged foods sold in the US. It is always asked first.',
          level: ['high', 'High for plain foods, good for packaged ones.'], trust: 'USDA gets the numbers for plain foods from lab tests, studies and calculations. For packaged foods the food companies send the label\'s numbers, and a label can change.',
          extra: s.usda === false ? h('p', { class: 'hint' }, usdaNo) : null }),
        ...more.filter(Boolean),
        source({ id: 'off', name: 'Open Food Facts', on: s.off, good: 'barcodes USDA does not have, and photos of products. While it is off, it is never used.',
          level: ['doubt', 'Double check it.'], trust: 'Volunteers type it in, and nobody promises that it is right or complete. Its foods have a red tag until you check the numbers against the label.', extra: offHost }),
        source({ id: 'own', name: 'Your own foods', on: null, good: 'anything you copy from a label or correct yourself.',
          level: ['mid', 'As good as the label you copied.'], trust: 'Your numbers always win over the lists.' }),
        source({ id: 'ai', name: 'AI estimates', on: s.ai, good: 'a meal with no label, from a photo or your words.',
          level: ['doubt', 'A guess.'], trust: 'AI guesses what the food is and how much there is. Check it before you save, and do not count on it for a number that matters to your care.' }),
      ];
      clear(box).append(h('ul', { class: 'food-source-items', role: 'list' }, items),
        h('p', { class: 'food-source-missing' }, h('b', {}, '"Not listed" does not mean zero. '), GENERAL ? 'It means the source has no number for it.'
          : 'US labels must show sodium and potassium, but not phosphorus. A food can be high in phosphorus and not say so. Look for "phos" in the ingredients.'));
      if (s.offItem && KH.scan) {
        const st = $('.state-pill', $('#source-off', box));
        KH.scan.offSwitch(offHost, { id: 'sources-off', item: s.offItem, onSaved: () => { const on = $('#sources-off', box).checked; st.textContent = on ? 'On' : 'Off'; st.className = `state-pill ${on ? 'on' : 'off'}`; } });
      }
      if (s.offBlocked) offHost.append(h('p', { class: 'hint' }, 'Your server has it turned off for everyone.'));
    };
    draw().catch(() => { clear(box).append(h('p', { class: 'hint' }, 'The list could not be loaded. Close this and try again.')); });
    return box;
  }

  const TITLE = 'Where your food numbers come from';
  const dlg = $('#sheet-sources');
  let ready = false;
  function open({ trigger = null, setup = false } = {}) {
    if (!ready) { KH.sheets.setup(dlg); ready = true; }
    $('#sheet-sources-sub').textContent = setup ? `Setting up ${KH.brand ? KH.brand.name : 'the app'}` : 'What is on, and how far to trust it';
    clear($('#sheet-sources-body')).append(list(), setup ? h('p', { class: 'hint' }, 'You can read this again in Settings, under Food data.') : '');
    KH.sheets.open(dlg, trigger);
  }
  // Signing in with a provider leaves the page and comes back to it: this tab remembers that it did.
  const LEFT = 'kh.sources.provider';
  function toProvider() { try { sessionStorage.setItem(LEFT, '1'); } catch (e) { /* storage unavailable: Settings has the list */ } }
  function backFromProvider() { try { const left = sessionStorage.getItem(LEFT); sessionStorage.removeItem(LEFT); return !!left; } catch (e) { return false; } }
  /** The web app, once, right after an account was made. */
  function firstRun(user) {
    const age = user ? Date.now() - Date.parse(user.created_at) : NaN;
    if (DEVICE || !(age < 600000)) return;
    const key = `kh.sources.${user.id}.${user.created_at}`;
    try { if (localStorage.getItem(key)) return; localStorage.setItem(key, '1'); } catch (e) { /* storage unavailable: it can show again */ }
    open({ setup: true });
  }

  KH.foodSource = { TITLE, nameOf, tag, warn, byId, checkRow, list, open, firstRun, toProvider, backFromProvider, needsCheck, load, forget, extra: [] };
})();
