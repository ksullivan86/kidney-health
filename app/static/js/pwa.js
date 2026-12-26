/* Kidney Diet Log — PWA shell (note 02 R4, R10; note 01 §5.5): service worker registration,
   the "Update ready · Reload" toast, and the "Install this app" panel.

   * Registers /sw.js only in the installed app over a secure context (HTTPS, or localhost):
     never in the demo (?mock=1) or the preview build, which leaves this file out.
   * Trusted Types: the page's CSP has `require-trusted-types-for 'script'; trusted-types kh-sw`,
     and navigator.serviceWorker.register() is a TrustedScriptURL sink. One policy named kh-sw is
     created once and allows exactly '/sw.js'. Never add a default policy.
   * Updates: a waiting worker shows the update toast; Reload posts SKIP_WAITING and the page
     reloads on controllerchange. registration.update() runs at start and when the page becomes
     visible again, at most once an hour (a standalone app has no reload button), and at once when
     an API answer's X-KDL-Version differs from the version of the worker that served this shell
     (versionSeen, called by KH.api; note 02 §5: a cached shell and a newer server).
   * An update that is found before the person has done anything on the page, or while the page is in the background with
     nothing typed, reloads by itself (applyQuietly): a plain refresh shows the old shell once more, and without this the
     person would keep seeing the old version. Once something was typed, or a dialog is open, only the toast shows.
   * The install panel is part of Settings → This device; renderInstallPanel(container) can render
     it anywhere. On an iPhone or iPad in the browser, the same steps also show once as a dismissible
     tip at the top of the page after the third signed-in visit (countVisit, called by js/main.js;
     the count and "shown" live in localStorage, and nothing breaks when storage is blocked). deviceStatus() and clearOfflineData() serve the rest of that section
     (js/views/settings.js), which has no service-worker code of its own (the preview build leaves
     this file out). */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, $, clear } = KH;
  const { MOCK } = KH.flags;

  const SW_URL = '/sw.js';
  const UPDATE_EVERY_MS = 60 * 60 * 1000;
  const VISIBLE_EVERY_MS = 15 * 60 * 1000; // an open tab that asks the server for nothing still learns of an update
  const QUIET_KEY = 'kdl-quiet-update'; // when this tab last reloaded by itself, so it can never loop
  const QUIET_EVERY_MS = 10 * 60 * 1000;
  const HTTPS_DOC = 'docs/https.md';
  const VISITS_KEY = 'kdl-visits'; // signed-in page loads on this browser (note 02 R10)
  const TIP_KEY = 'kdl-install-tip'; // "shown" once the iOS tip has been offered
  const TIP_AFTER_VISITS = 3; // note 02 R10: "once as a dismissible tip after the third visit"
  const SHARED_KEY = 'kdl-shared'; // what another app shared, until someone is signed in
  const SHARED_MAX = 4000;
  const IOS_STEPS = ['Open this page in Safari (Chrome on iPhone works too).', 'Tap Share, then "Add to Home Screen".',
    'Keep "Open as Web App" switched on, then tap Add.'];

  let swPolicy = null;
  let registration = null;
  let lastUpdateCheck = 0;
  let reloadRequested = false;
  let used = false; // the person tapped or pressed something since the page opened
  let typed = false; // the person typed or changed something
  let updateReady = null; // brings the new version in, once there is one
  let shellVersion = null; // the controlling worker's VERSION: the release this page's shell came from
  let mismatchSeen = null; // the server version an update was already asked for
  let installPrompt = null; // Chromium's beforeinstallprompt event, kept for the Install button

  function isStandalone() {
    try { return window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true; } catch (e) { return false; }
  }
  function canUseServiceWorker() {
    return !MOCK && window.isSecureContext === true && 'serviceWorker' in navigator;
  }
  function platform() {
    const ua = navigator.userAgent || '';
    // iPadOS 13+ reports a Mac user agent; touch points tell it apart.
    if (/iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) return 'ios';
    if (/Android/.test(ua)) return 'android';
    return 'desktop';
  }

  // The only TrustedScriptURL this page ever creates.
  function serviceWorkerURL() {
    const tt = window.trustedTypes;
    if (!tt || typeof tt.createPolicy !== 'function') return SW_URL;
    if (!swPolicy) {
      swPolicy = tt.createPolicy('kh-sw', {
        createScriptURL: (url) => { if (url === SW_URL) return url; throw new TypeError('blocked script URL'); },
      });
    }
    return swPolicy.createScriptURL(SW_URL);
  }

  // ---------------------------------------------------------------------------
  // Update toast
  // ---------------------------------------------------------------------------
  function showUpdateReady(worker) {
    const bar = $('#update-toast');
    if (!bar || !worker) return;
    updateReady = () => worker.postMessage('SKIP_WAITING');
    if (applyQuietly()) return;
    bar.hidden = false;
    const btn = $('#update-reload');
    btn.disabled = false;
    btn.onclick = () => {
      btn.disabled = true;
      reloadRequested = true;
      worker.postMessage('SKIP_WAITING');
      // controllerchange normally reloads at once; do not leave the person waiting if it never comes.
      setTimeout(() => window.location.reload(), 4000);
    };
  }
  function applyQuietly() {
    if (!updateReady || reloadRequested || typed || document.querySelector('dialog[open]')) return false;
    if (used && document.visibilityState === 'visible') return false;
    try {
      const last = Number(sessionStorage.getItem(QUIET_KEY) || 0);
      if (Date.now() - last < QUIET_EVERY_MS) return false;
      sessionStorage.setItem(QUIET_KEY, String(Date.now()));
    } catch (e) { return false; } // no storage: the toast, never a loop
    reloadRequested = true;
    updateReady(); // the worker takes over and controllerchange reloads the page
    return true;
  }
  // Another tab let the new version in. This page is still the old one, so it gets the same offer.
  function showStalePage() {
    updateReady = () => window.location.reload();
    if (applyQuietly()) return;
    const bar = $('#update-toast');
    if (!bar) return;
    bar.hidden = false;
    const btn = $('#update-reload');
    btn.disabled = false;
    btn.onclick = () => window.location.reload();
  }
  function watchForUpdates(reg) {
    if (reg.waiting && navigator.serviceWorker.controller) showUpdateReady(reg.waiting);
    reg.addEventListener('updatefound', () => {
      const worker = reg.installing;
      if (!worker) return;
      worker.addEventListener('statechange', () => {
        // With no controller this is the first install, not an update: nothing to reload.
        if (worker.state === 'installed' && navigator.serviceWorker.controller) showUpdateReady(worker);
        if (worker.state === 'activated') renderInstallPanel();
      });
    });
  }
  function checkForUpdate(every = UPDATE_EVERY_MS) {
    if (!registration || Date.now() - lastUpdateCheck < every) return;
    lastUpdateCheck = Date.now();
    registration.update().catch(() => { /* offline or server unreachable: try again later */ });
  }
  // KH.api passes every answer's X-KDL-Version. A different version than the shell's means the server was
  // upgraded under a cached shell: fetch the new worker now (once per version); its install shows the toast.
  function versionSeen(serverVersion) {
    if (!serverVersion || !shellVersion || serverVersion === shellVersion || mismatchSeen === serverVersion) return false;
    mismatchSeen = serverVersion;
    if (registration) {
      lastUpdateCheck = Date.now();
      registration.update().catch(() => { /* offline or server unreachable: the hourly check tries again */ });
    }
    return true;
  }
  function askShellVersion() {
    const controller = navigator.serviceWorker && navigator.serviceWorker.controller;
    if (controller) controller.postMessage('VERSION');
  }

  // Settings → This device re-renders when the offline state changes (the first visit's worker
  // takes control a moment after the page opened), so its rows never contradict the panel below.
  const listeners = new Set();
  function onStateChange(fn) { listeners.add(fn); return () => listeners.delete(fn); }
  function notify() { for (const fn of listeners) { try { fn(); } catch (e) { /* a listener's problem */ } } }

  async function register() {
    if (!canUseServiceWorker()) return null;
    navigator.serviceWorker.addEventListener('message', (event) => {
      const data = event.data;
      if (data && data.type === 'kdl-version' && typeof data.version === 'string') shellVersion = data.version;
    });
    if (typeof navigator.serviceWorker.startMessages === 'function') navigator.serviceWorker.startMessages();
    for (const type of ['pointerdown', 'keydown']) window.addEventListener(type, () => { used = true; }, { capture: true, passive: true });
    for (const type of ['input', 'change']) window.addEventListener(type, () => { typed = true; }, { capture: true, passive: true });
    askShellVersion();
    const hadController = !!navigator.serviceWorker.controller; // false on the first visit, whose install is not an update
    navigator.serviceWorker.addEventListener('controllerchange', () => {
      // Only after the person tapped Reload; the first install's clients.claim() also fires this.
      if (reloadRequested) window.location.reload();
      else { askShellVersion(); renderInstallPanel(); notify(); if (hadController) showStalePage(); }
    });
    try {
      registration = await navigator.serviceWorker.register(serviceWorkerURL(), { scope: '/' });
    } catch (e) {
      console.warn('Service worker registration failed; the app works without offline support.', e);
      return null;
    }
    if (!registration) return null; // a browser (or test harness) that blocks service workers answers nothing
    lastUpdateCheck = Date.now(); // register() has just fetched /sw.js
    watchForUpdates(registration);
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') checkForUpdate(); else applyQuietly(); });
    setInterval(() => { if (document.visibilityState === 'visible') checkForUpdate(VISIBLE_EVERY_MS); }, VISIBLE_EVERY_MS);
    navigator.serviceWorker.ready.then(() => { renderInstallPanel(); notify(); }).catch(() => {});
    return registration;
  }

  // ---------------------------------------------------------------------------
  // "Install this app" panel (Settings → This device, R10)
  // ---------------------------------------------------------------------------
  function steps(...items) { return h('ol', { class: 'install-steps' }, items.map((t) => h('li', {}, t))); }
  function installButton(done) {
    const btn = h('button', { class: 'btn primary', type: 'button' }, 'Install app');
    btn.addEventListener('click', async () => {
      const ev = installPrompt;
      installPrompt = null;
      btn.disabled = true;
      try { ev.prompt(); await ev.userChoice; } catch (e) { /* dismissed */ }
      renderInstallPanel();
      if (done) done();
    });
    return btn;
  }
  function renderInstallPanel(container) {
    const panel = container || $('#install-panel');
    if (!panel || MOCK) return;
    const body = $('#install-body', panel) || panel;
    // Whether the app is installed and works offline is said once, in the rows above the panel
    // (Settings → This device: "This app", "Works offline"); the panel only says how to install it.
    const installed = isStandalone();
    clear(body);
    if (installed) {
      body.append(h('p', {}, 'It opens from your home screen like any other app. Your log stays on your own server; this device keeps only the app itself.'));
    } else if (installPrompt) {
      const btn = installButton();
      btn.id = 'install-app';
      body.append(h('p', {}, 'Add the app to this device so it opens in its own window, like an installed app.'), btn);
    } else if (platform() === 'ios') {
      body.append(steps(...IOS_STEPS));
    } else if (platform() === 'android') {
      body.append(steps('Open this page in Chrome.', 'Open the ⋮ menu and choose "Install app" (or "Add to Home screen").',
        'Open the app from its new icon.'));
    } else {
      body.append(steps('In Chrome or Edge: choose the install icon at the right of the address bar (or the menu → "Install").',
        'In Safari on a Mac: File → "Add to Dock".'));
    }
    if (!window.isSecureContext) {
      // The caution above the panel already says what plain HTTP cannot do (offline use, the live camera).
      body.append(h('p', { class: 'install-note' }, 'Over plain HTTP the app still goes on your home screen, but only as a shortcut that '
        + `needs the server. Your administrator can follow ${HTTPS_DOC} in the project documentation.`));
    }
    body.append(h('p', { class: 'hint' }, 'Install from the address you will keep using: the same app at a different address (another name, port or http/https) starts empty.'));
    panel.hidden = false;
  }

  // ---------------------------------------------------------------------------
  // Settings → This device (R10): state for the Settings view, and "Clear offline data"
  // ---------------------------------------------------------------------------
  async function deviceStatus() {
    const out = { installed: isStandalone(), secure: window.isSecureContext === true, platform: platform(), offline: 'off',
      storage: null, persisted: null, updateReady: !!($('#update-toast') && !$('#update-toast').hidden) };
    if (!out.secure) out.offline = 'insecure';
    else if (MOCK || !('serviceWorker' in navigator)) out.offline = 'unsupported';
    else if (navigator.serviceWorker.controller) out.offline = 'ready';
    else if (registration) out.offline = 'installing';
    const st = navigator.storage;
    if (out.secure && st) {
      try { if (st.estimate) { const e = await st.estimate(); out.storage = { usage: Number(e.usage) || 0, quota: Number(e.quota) || 0 }; } } catch (e) { /* unavailable */ }
      try { if (st.persisted) out.persisted = await st.persisted(); } catch (e) { /* unavailable */ }
    }
    return out;
  }
  // Removes what this device keeps for offline use: the app's caches, the offline database
  // (M2) and the service worker itself; the next visit installs a fresh copy. Never touches
  // the server or the sign-in.
  async function clearOfflineData() {
    let removed = 0;
    if (window.caches && caches.keys) {
      for (const key of await caches.keys()) if (key.startsWith('kdl-')) { await caches.delete(key); removed += 1; }
    }
    try { if (window.indexedDB) indexedDB.deleteDatabase(KH.brand.idbName); } catch (e) { /* not created yet */ }
    if (navigator.serviceWorker && navigator.serviceWorker.getRegistrations) {
      for (const reg of await navigator.serviceWorker.getRegistrations()) { try { await reg.unregister(); } catch (e) { /* already gone */ } }
    }
    registration = null;
    renderInstallPanel();
    return removed;
  }
  // ---------------------------------------------------------------------------
  // The iOS Home Screen tip (note 02 R10): iOS has no install prompt, so people who never open
  // Settings would not learn the app can be installed. Shown once, never as a dialog.
  // ---------------------------------------------------------------------------
  function stored(key) { try { return window.localStorage.getItem(key); } catch (e) { return null; } }
  function store(key, value) { try { window.localStorage.setItem(key, value); } catch (e) { /* private mode or blocked: no tip */ } }
  function countVisit() {
    if (MOCK) return;
    const visits = (parseInt(stored(VISITS_KEY), 10) || 0) + 1;
    store(VISITS_KEY, String(visits));
    const android = platform() === 'android' && !!installPrompt; // Chrome says it can install the app
    if (visits < TIP_AFTER_VISITS || (platform() !== 'ios' && !android) || isStandalone() || stored(TIP_KEY)) return;
    const tip = $('#install-tip');
    if (!tip) return;
    store(TIP_KEY, 'shown');
    if (stored(TIP_KEY) !== 'shown') return; // storage refused: it would come back on every visit
    $('#install-tip-steps', tip).replaceChildren(android ? installButton(() => { tip.hidden = true; }) : steps(...IOS_STEPS));
    $('#install-tip-close', tip).addEventListener('click', () => {
      tip.hidden = true;
      // Focus would otherwise fall to the top of the document: move it to the shown view's heading.
      const focus = $('#main > section:not([hidden]) h1, #main > section:not([hidden]) h2') || $('#main');
      if (focus) { if (!focus.hasAttribute('tabindex')) focus.setAttribute('tabindex', '-1'); focus.focus(); }
    }, { once: true });
    tip.hidden = false;
  }

  // Shared from another app (manifest share_target): a recipe page or its text, as /?share_url=…&share_text=…. It is taken out of the
  // address at once and kept for this tab, so signing in does not lose it. Android puts a page's link in the text.
  function takeShared() {
    let query;
    try { query = new URLSearchParams(window.location.search); } catch (e) { return; }
    if (!['share_url', 'share_text', 'share_title'].some((k) => query.has(k))) return;
    const text = (query.get('share_text') || '').trim();
    const link = [query.get('share_url') || '', text].map((v) => (v.match(/https?:\/\/\S+/) || [''])[0]).find(Boolean);
    const shared = (link || text).slice(0, SHARED_MAX);
    try { if (shared) window.sessionStorage.setItem(SHARED_KEY, shared); } catch (e) { /* storage blocked: nothing to open */ }
    try { window.history.replaceState(null, '', window.location.pathname + window.location.hash); } catch (e) { /* sandboxed frame */ }
  }
  async function openShared() {
    let shared = null;
    try { shared = window.sessionStorage.getItem(SHARED_KEY); window.sessionStorage.removeItem(SHARED_KEY); } catch (e) { return; }
    if (!shared || !KH.recipeImportView) return;
    KH.router.show('kitchen');
    await KH.recipeImportView.open({ shared });
  }

  // Note 02 R5: an app opened from the home screen asks the browser to keep its storage.
  function askPersistence() {
    try {
      if (isStandalone() && window.isSecureContext && navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
    } catch (e) { /* unsupported */ }
  }

  function init() {
    if (MOCK) return; // demo and preview: no service worker, no install panel
    takeShared();
    askPersistence();
    window.addEventListener('beforeinstallprompt', (e) => {
      e.preventDefault(); // offer it from the panel instead of the browser's mini bar
      installPrompt = e;
      renderInstallPanel();
    });
    window.addEventListener('appinstalled', () => { installPrompt = null; renderInstallPanel(); });
    renderInstallPanel();
    // Register after the page has loaded, so the first visit's requests come first.
    if (document.readyState === 'complete') register();
    else window.addEventListener('load', () => { register(); }, { once: true });
  }

  KH.pwa = { init, register, renderInstallPanel, isStandalone, checkForUpdate, versionSeen, deviceStatus, clearOfflineData, onStateChange, openShared, countVisit };
})();
