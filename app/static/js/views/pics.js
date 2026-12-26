/* Kidney Diet Log — photos of foods (KH.pics; design note 63, app/pantry_photos.py).

   * A pantry item shows the person's own photo, else the product's from Open Food Facts when they turned that on. The other screens
     (Today, food search, Add food, the shopping list) show the photo of the same food, and nothing when there is none.
   * A picture is asked for by its id, a few at a time (GET /api/pantry/photos), and kept while the page is open. A new photo has a new id.
   * KH.pics.editor: take, retake, choose or remove a photo. It is redrawn here as a JPEG of at most EDGE px, so no location or camera
     data goes along, and it goes only to the person's own server. No AI sees it. */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, s, clear, request, state } = KH;
  const EDGE = 400;
  const MAX_BYTES = 110000; // the server takes 120,000 (app/pantry_photos.py)
  const AT_ONCE = 16;
  const CREDIT = 'Photo from Open Food Facts contributors, CC BY-SA 3.0';

  // ---- the pictures, by id ----
  const urls = new Map(); // id → a promise of its blob: address, or of null
  let waiting = [];
  function url(id) {
    if (!urls.has(id)) {
      urls.set(id, new Promise((resolve) => {
        waiting.push([id, resolve]);
        if (waiting.length === 1) setTimeout(fetchWaiting, 0); // one request for everything a screen draws at once
      }));
    }
    return urls.get(id);
  }
  async function fetchWaiting() {
    const all = waiting;
    waiting = [];
    for (let i = 0; i < all.length; i += AT_ONCE) {
      const part = all.slice(i, i + AT_ONCE);
      let photos = {};
      let failed = false;
      try { photos = (await request('GET', `/api/pantry/photos?ids=${part.map(([id]) => id).join(',')}`, undefined, { noQueue: true })).photos || {}; } catch (e) { failed = true; }
      for (const [id, resolve] of part) {
        resolve(photos[id] ? KH.mealPhoto.url(photos[id]) : null);
        if (failed) urls.delete(id); // asked again the next time it is drawn
      }
    }
  }
  // The name of the food stands beside every picture, so a screen reader is not told it twice.
  function img(id, cls = '') {
    const pic = h('img', { class: `food-pic ${cls}`.trim(), alt: '', hidden: true });
    url(id).then((src) => { if (src) { pic.src = src; pic.hidden = false; } });
    return pic;
  }

  const cameraIcon = () => s('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true', focusable: 'false' },
    s('path', { d: 'M4 8h3l1.6-2.4h6.8L17 8h3v11H4z', fill: 'none', stroke: 'currentColor', 'stroke-width': '2', 'stroke-linejoin': 'round' }),
    s('circle', { cx: '12', cy: '13.2', r: '3.4', fill: 'none', stroke: 'currentColor', 'stroke-width': '2' }));

  // ---- which foods have one ----
  let foods = null; // a promise of Map(food id → picture id)
  let version = 0;
  function index() {
    if (!foods) {
      const mine = ++version;
      foods = request('GET', '/api/pantry/photos/foods', undefined, { noQueue: true })
        .then((res) => new Map((res.foods || []).map((f) => [f.food_id, f.photo])))
        .catch(() => { if (mine === version) foods = null; return new Map(); }); // offline, or a server from before photos
    }
    return foods;
  }
  function changed() { foods = null; }
  // A loaded pantry ({ items, photos_wanted }): a server from before photos says nothing about them, so the screens offer none.
  let offered = false;
  function loaded(pantry) { offered = pantry.photos_wanted !== undefined; changed(); }
  // Puts the food's photo at the start of `host`, once it is known to have one. `host` gets the class has-pic.
  function onFood(host, foodId, cls = '') {
    if (foodId == null) return host;
    index().then((map) => { if (map.has(foodId)) put(host, map.get(foodId), cls); });
    return host;
  }
  // Puts the picture at the start of `host`.
  function put(host, id, cls = '') {
    url(id).then((src) => {
      if (!src) return;
      for (const old of host.querySelectorAll(':scope > .food-pic')) old.remove();
      host.classList.add('has-pic');
      host.prepend(h('img', { class: `food-pic ${cls}`.trim(), alt: '', src }));
    });
    return host;
  }

  // ---- product photos nobody has asked for yet ----
  // The server asks Open Food Facts, only for a person who picked it, and keeps each photo. It says how long to wait between parts.
  let finding = null;
  let timer = null;
  function find(onFound) {
    if (finding) return;
    clearTimeout(timer);
    const signedInAs = state.user && state.user.id;
    finding = request('POST', '/api/pantry/photos/find', {}, { noQueue: true }).then((res) => {
      finding = null;
      if (res.found) { changed(); onFound(); }
      if (res.more) timer = setTimeout(() => { if (!document.hidden && signedInAs === (state.user && state.user.id)) find(onFound); }, res.wait * 1000);
    }).catch(() => { finding = null; }); // the pantry works without them
  }
  // One scanned food: asked for once while the page is open.
  const askedFor = new Set();
  async function findFood(food) {
    if (!food || !food.gtin || askedFor.has(food.id) || (await index()).has(food.id)) return false;
    askedFor.add(food.id);
    try {
      const res = await request('POST', '/api/pantry/photos/find', { food_id: food.id }, { noQueue: true });
      if (res.found) changed();
      return !!res.found;
    } catch (e) { return false; }
  }

  // ---- take, retake, choose or remove one ----
  let seq = 0;
  // `photo`: what the item shows now ({ id, source, url } or null). `save(jpeg)`: keeps a new photo (base64), or removes the one shown
  // when it is null, and answers what the item shows after that. With no `save`, nothing is kept yet: `keep(send)` does it later,
  // where `send(jpeg)` is the same function.
  // → { el, camera(), keep() }. camera() opens the camera and must run in the tap itself.
  function editor({ name, photo, save = null }) {
    const id = `food-photo-${++seq}`;
    const camera = h('input', { id: `${id}-camera`, class: 'sr-only', type: 'file', accept: 'image/*', capture: 'environment', tabindex: '-1', 'aria-hidden': 'true' });
    const saved = h('input', { id: `${id}-saved`, class: 'sr-only', type: 'file', accept: 'image/*', tabindex: '-1', 'aria-hidden': 'true' });
    const view = h('div', { class: 'food-photo-view' });
    const status = h('p', { class: 'muted small', role: 'status', 'aria-live': 'polite' });
    const actions = h('div', { class: 'food-photo-actions' });
    const el = h('div', { class: 'food-photo', role: 'group', 'aria-label': 'Photo' }, camera, saved, view, h('div', { class: 'food-photo-side' }, actions, status));
    let now = photo || null;
    let fresh = null; // the address of a photo just taken
    let later; // with no `save`: the photo to keep, null to remove the one shown, undefined for no change
    const button = (text, cls, onclick) => h('button', { type: 'button', class: `btn ${cls}`, onclick }, text);
    const take = button('Take a photo', 'secondary', () => camera.click());
    const choose = button('Use a saved photo', 'secondary', () => saved.click());

    function draw() {
      const own = !!fresh || (now && now.source === 'own');
      const pic = fresh ? h('img', { class: 'food-pic', alt: `Your photo of ${name() || 'this item'}`, src: fresh }) : now ? img(now.id) : null;
      if (pic && !fresh) pic.alt = own ? `Your photo of ${name()}` : `The package of ${name()}`;
      clear(view).append(pic || h('span', { class: 'food-photo-none' }, 'No photo'));
      take.textContent = own ? 'Retake' : 'Take a photo';
      clear(actions).append(take, choose);
      if (fresh || now) {
        actions.append(h('button', { type: 'button', class: 'link-btn', onclick: (e) => KH.confirm.inline(actions, e.currentTarget, {
          message: own ? `Remove your photo of ${name() || 'this item'}?` : `Stop showing this photo for ${name()}?`, confirmText: 'Remove',
          onConfirm: async () => { await set(null); return true; },
        }) }, 'Remove photo'));
      }
      if (now && !fresh && now.source === 'off') {
        actions.append(h('p', { class: 'hint food-photo-credit' }, KH.scan && KH.off.safeHttpsUrl(now.url) ? KH.scan.newTab(now.url, CREDIT) : CREDIT));
      }
    }
    async function set(jpeg) {
      if (save) now = await save(jpeg);
      else if (jpeg) later = jpeg;
      else if (fresh) later = undefined; // the one just taken: the item's own is still there
      else { later = null; now = null; }
      if (fresh) URL.revokeObjectURL(fresh);
      fresh = jpeg ? KH.mealPhoto.url(jpeg) : null;
      if (save) changed();
      draw();
    }
    async function keep(send) {
      if (later === undefined) return;
      await send(later);
      changed();
    }
    async function picked(input) {
      const file = input.files && input.files[0];
      input.value = '';
      if (!file) return;
      status.textContent = save ? 'Saving the photo…' : 'Getting the photo ready…';
      for (const b of [take, choose]) b.disabled = true;
      try {
        await set(await KH.mealPhoto.prepare(file, { edge: EDGE, maxBytes: MAX_BYTES }));
        status.textContent = '';
      } catch (e) {
        status.textContent = `${(e && (e.detail || e.message)) || 'The photo could not be saved.'}`;
      }
      for (const b of [take, choose]) b.disabled = false;
    }
    camera.addEventListener('change', () => picked(camera));
    saved.addEventListener('change', () => picked(saved));
    // The camera was closed without a photo (owner, 2026-12-20): the saved photos are the next thing to tap.
    camera.addEventListener('cancel', () => { status.textContent = 'No photo taken. You can use a saved one.'; choose.focus(); });
    draw();
    return { el, keep, camera: () => camera.click() };
  }

  KH.pics = { img, cameraIcon, put, onFood, find, findFood, changed, loaded, offered: () => offered, editor };
})();
