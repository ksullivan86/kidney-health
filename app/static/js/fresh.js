/* Kidney Diet Log — the profile and targets on screen are the ones the server has now (owner, 2026-12-26: "my daily targets isnt
   syncing, both the browser and ios say they have synced very recently").

   The page keeps one copy of the profile (KH.state.profile) for Today, Plan, Trends and Profile. An app or a tab stays open for
   days, so targets saved on another device would never show. The copy is read again:
     * when the tab or the app comes to the front, and when a screen that shows targets opens;
     * at the first tap or key after a minute, for a window that stayed in view (no polling: nothing keeps a session alive);
     * in the iPhone app also after each sync (js/main.js). There a read asks the server first (js/mock/server_account.js), then takes
       the phone's own copy.
   When it changed, the screens that show it draw again. A form with changes that are not saved keeps them (views/profile.js
   takeFresh). On the web, coming back to Today after a minute also loads the day again, so food logged on the phone shows. */
(() => {
  'use strict';
  const KH = window.KH;
  const { api, state, router, $ } = KH;
  const DEVICE = KH.flags.DEVICE === true;
  const DEMO = KH.flags.MOCK === true && !DEVICE; // the demo has one page and no other device
  const SHOWS_TARGETS = ['today', 'plan', 'trends', 'profile'];
  const GAP_MS = 15 * 1000; // between two reads nobody asked for
  const AWAY_MS = 60 * 1000;
  let readAt = Date.now();
  let dayAt = Date.now();

  const ready = () => !!(state.me && state.profile && state.view !== 'auth');
  const text = (p) => JSON.stringify(p);
  function forget() { state.dayLoadedFor = null; state.plan = null; state.trends = null; state.summary = null; }

  // Takes the newest saved profile. Answers whether it could be read; `changed` below says whether it is another one.
  let changed = false;
  async function take() {
    const before = state.profile;
    const now = await api.profile();
    if (KH.offline && KH.offline.servedOffline && KH.offline.servedOffline(now)) return false; // this device's own copy, not the server's
    if (!now || state.profile !== before) return true; // saved here meanwhile: that answer is newer
    // On the web an answer kept for offline use can be older than what this page has. In the iPhone app the phone's own copy is the
    // one that counts: a change made here has the phone's clock, and one that runs ahead must not hide the server's newer targets.
    if (!DEVICE && before && now.updated_at && before.updated_at && now.updated_at < before.updated_at) return true;
    if (text(now) !== text(before)) { state.profile = now; changed = true; forget(); }
    return true;
  }
  /** Reads the profile again, from the server. Draws nothing. */
  async function read() {
    readAt = Date.now();
    if (DEVICE && KH.mock.serverAccount) await KH.mock.serverAccount.pull({ only: 'profile', force: true });
    return take();
  }
  function busy() { return !!document.querySelector('dialog[open]'); }
  // Draws the shown screen again. Not under an open sheet: closing it, or the next visit, loads what it needs.
  function draw() {
    const view = state.view;
    if (KH.views.profile) KH.views.profile.takeFresh();
    if (view === 'today') { dayAt = Date.now(); KH.views.today.loadDay(); } else if (view === 'plan' && !busy()) router.reload();
    else if (view === 'trends' && !busy()) router.reload();
  }
  function drawIfChanged() {
    if (!changed) return false;
    changed = false;
    draw();
    return true;
  }
  async function check() {
    if (DEMO || !ready() || (KH.offline && KH.offline.isOffline && KH.offline.isOffline())) return;
    await read();
    drawIfChanged();
  }
  const quietly = () => { check().catch((e) => { if (!(e && e.handled)) console.warn('Reading the profile again:', e); }); };

  /** The iPhone app: a sync changed what the phone keeps. `rows`: food or other rows may have come too. */
  async function here({ rows = false } = {}) {
    if (!ready()) return;
    await take();
    if (rows) { forget(); KH.invalidateMeals(); }
    if (drawIfChanged() || !rows) return;
    if (state.view === 'today') KH.views.today.loadDay();
    if (state.view === 'plan' && !busy()) router.reload();
    if (state.view === 'kitchen' && KH.views.kitchen) KH.views.kitchen.fresh();
  }
  /** A screen was opened (js/core.js). */
  function opened(view) {
    if (SHOWS_TARGETS.includes(view) && Date.now() - readAt >= GAP_MS) quietly();
  }
  function front() {
    if (document.visibilityState === 'hidden' || !ready()) return;
    if (!DEVICE && !DEMO && state.view === 'today' && !busy() && Date.now() - dayAt >= AWAY_MS) { dayAt = Date.now(); KH.views.today.loadDay(); }
    if (Date.now() - readAt >= 2000) quietly();
  }
  function used() { if (Date.now() - readAt >= AWAY_MS && SHOWS_TARGETS.includes(state.view)) quietly(); }

  document.addEventListener('visibilitychange', front);
  window.addEventListener('focus', front);
  window.addEventListener('pageshow', front);
  for (const type of ['pointerdown', 'keydown']) window.addEventListener(type, used, { capture: true, passive: true });

  KH.fresh = { read, check, here, opened, draw };
})();
