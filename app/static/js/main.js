/* Kidney Diet Log — boot: start the demo API when asked for, apply the theme, check who is
   signed in (js/views/auth.js shows the setup / sign-in / invite / reset screens when needed),
   then load the profile, start the offline outbox (js/offline.js) and show the first view; finally hand over to
   the PWA shell (js/pwa.js, absent in the preview build). */
(() => {
  'use strict';

  // "The app did not start" (index.html #boot-fail): css/base.css shows it after 8 seconds with no script. Boot hides it for good
  // once a screen is showing; when boot fails it shows at once with the reason. Written without KH: a script that failed to load or
  // threw may have left KH incomplete or missing.
  const notice = document.getElementById('boot-fail');
  function booted() {
    if (notice) notice.hidden = true;
  }
  function bootFailed(err) {
    console.error('The app could not start:', err);
    if (!notice) return;
    // theme-init.js keeps the first script error of the page: usually the cause, where err is often only a result of it.
    const first = typeof window.KDL_BOOT_ERROR === 'string' ? window.KDL_BOOT_ERROR : '';
    let reason = String(first || (err && err.message) || err || 'unknown error').trim().replace(/[.\s]+$/, '');
    if (reason.length > 160) reason = `${reason.slice(0, 157)}…`;
    const line = document.getElementById('boot-fail-reason');
    if (line) line.textContent = `The app could not start: ${reason}. Try reloading.`;
    notice.classList.add('boot-fail-now');
    notice.hidden = false;
  }

  try {
    const KH = window.KH;
    if (!KH || !KH.flags || !KH.auth) throw new Error('a part of the app did not load');
    const { $, state, toastError, router } = KH;
    const { PREVIEW, MOCK, MOCK_HD, DEVICE } = KH.flags;

    // Demo mode: the in-page copy of the server answers every /api call (js/mock/*).
    if (MOCK) KH.mock.start({ hemodialysis: MOCK_HD, seed: !DEVICE });

    // Runs once per page, for the signed-in person: at boot, or after the sign-in screens.
    async function start(view) {
      // The profile, and where the handbook links go (js/learn.js; it never throws), before the first view.
      await Promise.all([KH.loadProfile().catch(toastError), KH.learn ? KH.learn.load() : null]);
      // Entries saved on this device while the server was unreachable sync now (js/offline.js, note 02 R5).
      if (KH.offline) KH.offline.start().catch((e) => console.warn('Offline outbox:', e));
      // The Ask tab appears only when the server's chat is available (opened at #ask without it, the view goes to Today).
      if (KH.views.ask && KH.views.ask.refreshTab) KH.views.ask.refreshTab().catch(() => false);
      const initial = view || location.hash.replace('#', '').split('/')[0];
      router.show(router.VIEWS.includes(initial) ? initial : 'add'); // the app opens on Add (owner, 2026-12-22)
      // A "Add this day to my plan" link from the handbook, kept in memory while signing in (js/views/menuplan.js): shows
      // its confirmation sheet now; nothing is saved until the person presses "Add to plan".
      if (KH.menuPlan) KH.menuPlan.openPending().catch((e) => console.warn('Menu day:', e));
      // A share link (#/share/<code>, js/views/sharing.js), kept the same way: asks "Accept?" before anything is saved.
      if (KH.sharing) KH.sharing.openPending().catch((e) => console.warn('Share link:', e));
      rewordPage(KH.ui.TEAM_WORDS);
      if (DEVICE) deviceWords().then(rewordPage).catch(() => {});
      // Ask the paired server what it offers now, so an admin sees the administration button at once (js/views/settings.js).
      if (DEVICE && KH.mock.serverAdmin) KH.mock.serverAdmin.check().then(KH.views.settings.syncAdminEntry).catch(() => null);
      // The iPhone app with no server (design note 38): the first-start setup, until it was finished (js/views/welcome.js).
      if (DEVICE && KH.welcome) KH.welcome.maybeShow().catch((e) => console.warn('Setup:', e));
      // With a server both ways (design note 39 step 6): rows that came from the server show on Today without a reload.
      if (DEVICE && KH.mock && KH.mock.serverChanges) {
        // Ask (and its microphone) turns on once the first both-ways sync is done, also while the Ask screen is open.
        const C = KH.mock.serverChanges;
        const syncState = () => `${C.active()}|${!!(KH.mock.instance && KH.mock.instance._serverChanges && KH.mock.instance._serverChanges.first)}`;
        let askFor = syncState();
        C.subscribe(() => {
          const now = syncState();
          if (now === askFor) return;
          askFor = now;
          if (KH.views.ask && KH.views.ask.refreshTab) KH.views.ask.refreshTab().catch(() => false);
        });
        for (const S of [C, KH.mock.icloud].filter(Boolean)) S.subscribe(() => { // and rows from the person's other devices (iCloud)
          if (!S.takeChanged()) return;
          // The profile and targets too: the page keeps its own copy, which would go on showing the old ones (owner, 2026-12-26).
          KH.fresh.here({ rows: true }).catch((e) => console.warn('After a sync:', e));
        });
      }
      // Back from a device company (#/devices/<word>/<provider>, js/views/devices.js): Settings → Withings and Whoop says how it went.
      if (KH.devices) KH.devices.openPending().catch((e) => console.warn('Withings and Whoop:', e));
      // A signed-in visit: on an iPhone or iPad the third one offers the Home Screen tip (js/pwa.js, note 02 R10).
      if (KH.pwa && KH.pwa.countVisit) KH.pwa.countVisit();
      // A recipe shared from another app on Android or a computer (js/pwa.js).
      if (KH.pwa && KH.pwa.openShared) KH.pwa.openShared().catch((e) => console.warn('Shared recipe:', e));
      startedNow();
    }
    // Siri changed the log while this page is open (js/mock/voice.js): Today and the shopping list read it again.
    function logChanged() {
      state.dayLoadedFor = null; state.plan = null; state.trends = null; state.summary = null;
      if (state.view === 'today' && KH.views.today && typeof KH.views.today.loadDay === 'function') KH.views.today.loadDay();
      // The shopping list, unless the person is typing in it.
      const typing = document.activeElement && document.activeElement.matches('input, textarea') && document.activeElement.value;
      if (state.view === 'kitchen' && KH.views.kitchen.place().startsWith('lists') && !typing) router.show('kitchen');
    }
    KH.app = { start, logChanged };

    // The app's screens say "iPhone" in many places. On an iPad or a Mac they say that device instead (owner, 2026-12-20: "it should
    // say ... ipad or something else that is correct"). The app tells the page its device ("services"). Nothing changes on an iPhone.
    async function deviceWords() {
      const s = await KH.mock.device.lookup({ kind: 'services' });
      const word = s && ['iPad', 'Mac'].includes(s.device) ? s.device : null;
      if (!word) return [];
      KH.deviceWord = word;
      return [[/iPhone/g, word]];
    }
    // Rewords every text and label shown, now and as screens draw, with [pattern, words] rules: the device's name above, and in
    // Feed Me "Health coach" for "Care team" (KH.ui.TEAM_WORDS). Each call watches the page for its own rules.
    function rewordPage(rules) {
      if (!rules.length) return;
      const ATTRS = ['aria-label', 'placeholder', 'title', 'alt'];
      const swap = (v) => KH.ui.reword(v, rules);
      const text = (n) => { const v = swap(n.nodeValue); if (v !== n.nodeValue) n.nodeValue = v; };
      const attrs = (el) => { for (const a of ATTRS) { const v = el.getAttribute(a); if (v) { const w = swap(v); if (w !== v) el.setAttribute(a, w); } } };
      const fix = (node) => {
        if (node.nodeType === 3) { text(node); return; }
        if (node.nodeType !== 1) return;
        attrs(node);
        const walk = document.createTreeWalker(node, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
        for (let n = walk.nextNode(); n; n = walk.nextNode()) { if (n.nodeType === 3) text(n); else attrs(n); }
      };
      fix(document.body);
      new MutationObserver((list) => {
        for (const m of list) {
          if (m.type === 'characterData' || m.type === 'attributes') fix(m.target);
          else for (const n of m.addedNodes) fix(n);
        }
      }).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
    }
    // The iPhone app's Home Screen shortcuts (owner, 2026-11-21: make the most-used parts quicker): the app asks for one of
    // these by name once the page has started. Each only opens a screen; nothing is saved without the person.
    let startedNow;
    const started = new Promise((resolve) => { startedNow = resolve; });
    const QUICK_ACTIONS = {
      add: () => { router.show('add'); const q = $('#food-search'); if (q) q.focus({ preventScroll: true }); }, // the first field, not the page
      scan: () => { router.show('add'); const b = $('#btn-scan'); if (b) b.click(); }, // the camera, open at once (js/scan.js)
      quick: () => { router.show('add'); KH.views.add.openQuick(); },
      // The camera's choices from Siri and the icon (owner, 2026-12-19). Each falls back to the nearest screen when its AI is off.
      // A meal photo starts at the same camera, which has the Meal photo button (owner, 2026-12-20: camera first, few taps).
      meal: () => { router.show('add'); const b = $('#btn-scan'); if (b) b.click(); },
      receipt: async () => { router.show('kitchen'); if (KH.views.receipt) await KH.views.receipt.open(null); },
      recipe: async () => { router.show('kitchen'); const o = KH.ai ? await KH.ai.photoOptions() : {}; KH.recipeImportView.open({ photo: !!o.recipe }); },
      pantry: async () => { router.show('kitchen'); const P = KH.views.pantry; if (P.canScan() || await P.photoOffered()) P.scan(); else P.add(); },
    };
    KH.quickAction = async (name) => {
      const action = DEVICE && Object.prototype.hasOwnProperty.call(QUICK_ACTIONS, name) ? QUICK_ACTIONS[name] : null;
      if (!action) return false;
      await started;
      await action();
      return true;
    };
    // A reminder tapped on the iPhone (design note 35 §7, Phone/LocalReminders.swift) opens its screen once the page has started.
    const REMINDER_SCREENS = ['add', 'plan', 'today', 'settings', 'kitchen/prep', 'peptides'];
    KH.openScreen = async (name) => {
      if (!DEVICE || !REMINDER_SCREENS.includes(name)) return false;
      await started;
      router.show(name.split('/')[0]);
      if (name === 'kitchen/prep') KH.views.kitchen.go('prep');
      return true;
    };

    async function init() {
      KH.theme.apply(KH.theme.stored());
      $('#date-input').value = state.date;
      if (MOCK) document.title = KH.brand.screenName;
      if (KH.brand.edition === 'general') { // Feed Me (design note 46): fixed screen text with kidney words has its general wording in data-general-text
        for (const el of document.querySelectorAll('[data-general-text]')) el.textContent = el.dataset.generalText;
        const homeTitle = document.querySelector('meta[name$="-web-app-title"]'); // the name under the home-screen icon
        if (homeTitle) homeTitle.setAttribute('content', KH.brand.name);
      }
      if (DEVICE) { // the iPhone app is called Kidney Health (owner, 2026-11-20): its header says so too
        document.documentElement.classList.add('device-mode'); // base.css leaves out the parts that need a server
        // Fixed screen text that speaks of "this server" has its iPhone wording in data-device-text (index.html).
        for (const el of document.querySelectorAll('[data-device-text]')) el.textContent = el.dataset.deviceText;
        document.title = KH.brand.name;
        const brandName = $('.brand-name');
        if (brandName) brandName.textContent = KH.brand.name;
      }
      if (MOCK && !DEVICE) { // the app on a phone with no server is not a demo: no pill, no banner
        const pill = $('#brand-pill');
        pill.textContent = PREVIEW ? 'Preview' : 'Demo';
        pill.hidden = false;
        const banner = $('#preview-banner');
        banner.hidden = false; // dismissing it lasts until the page reloads (nothing is stored)
        $('#preview-banner-close').addEventListener('click', () => {
          banner.hidden = true;
          const tab = $('.tab[aria-selected="true"]');
          if (tab) tab.focus();
        });
      }
      // Demo build only (js/mock/persist.js): a copy the person chose to keep in this browser is read back before the first request;
      // everywhere else this does nothing and touches no browser store.
      if (MOCK && KH.mock.local) await KH.mock.local.boot();
      if (MOCK && KH.demoLocal) KH.demoLocal.init();
      // false: a sign-in screen is showing; it calls KH.app.start() once someone is signed in.
      if (!(await KH.auth.boot())) return;
      if (KH.views.settings && KH.views.settings.onSignedIn) KH.views.settings.onSignedIn(state.me);
      await start();
    }
    // Either way a screen is showing now: the sign-in screens, or the first view.
    init().then(booted, bootFailed);
    // The service worker and install panel are extras: a failure there must not stop the app.
    if (KH.pwa) { try { KH.pwa.init(); } catch (e) { console.warn('PWA shell:', e); } }
  } catch (err) {
    bootFailed(err);
  }
})();
