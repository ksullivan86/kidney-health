/* Kidney Diet Log — Settings → Withings and Whoop (design notes 27 and 28; app/devices/api.py).

   * KH.devices.render(body) fills the section and answers whether it should show: false while the server has the feature off
     (GET /api/devices answers enabled: false then), so Settings hides the section.
   * Connect: a short "before you connect" box says what is fetched and that nothing about the person is sent; Continue asks the
     server for the Withings address and goes there. Withings sends the browser back to the server, which sends it on to
     "#/devices/<word>/<provider>". That address is taken out of the bar when the page opens (KH.devices.takeResult) and, once
     someone is signed in, Settings opens at this section with the sentence for the word (KH.devices.openPending). After
     "connected" the first sync runs at once.
   * Sync now, and Disconnect with "Also delete the readings that came from Withings" (edited readings stay).
   * Whoop (note 28): its days and workouts go to Trends (Activity and recovery); while connected, its box also holds the
     active-day calorie setting (KH.activityViews.extraBlock, js/views/activity.js).
   * The demo shows sample Withings and Whoop connections (js/mock/devices.js) and never leaves the page.
   * The iPhone app (KH.flags.DEVICE; owner, 2026-11-26): each company is connected on the paired server when it has it set up
     (Connect opens the server's own page in a browser sheet, and Start answers no address), else on this iPhone with the person's
     own developer app (Keys and services). Each box says which (`where`: server or phone). The server's own page can be opened at
     "#/devices/open/<provider>": Settings opens at this section, ready to connect.

   Sentences with {name} are said with the provider's name.

   All text goes in with h() children (textContent), never as HTML. */
(() => {
  'use strict';
  // Formatters made once (toLocale…String made a new one on each call: slow in long lists). The text is the same.
  const DAY_TIME = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
  const MONTH_YEAR = new Intl.DateTimeFormat('en-US', { month: 'long', year: 'numeric' });
  const dateText = (f, d) => (Number.isNaN(d.getTime()) ? 'Invalid Date' : f.format(d)); // as toLocale…String
  const KH = window.KH;
  const { h, $, clear, request, toast, toastError, state } = KH;
  const { MOCK, DEVICE } = KH.flags;

  const A = {
    list: () => request('GET', '/api/devices', undefined, { noQueue: true }),
    start: (p) => request('POST', `/api/devices/${encodeURIComponent(p)}/start`, undefined, { noQueue: true }),
    sync: (p) => request('POST', `/api/devices/${encodeURIComponent(p)}/sync`, undefined, { noQueue: true }),
    remove: (p, alsoReadings) => request('DELETE', `/api/devices/${encodeURIComponent(p)}${alsoReadings ? '?delete_readings=true' : ''}`, undefined, { noQueue: true }),
  };

  const INTRO = 'Connect a Withings scale or blood pressure monitor, or a Whoop strap. This server then fetches your data every few hours: '
    + 'Withings readings go to Weight and blood pressure, marked "from Withings"; Whoop days go to Trends, under Activity and recovery. '
    + 'Older data follows in the background, for Health history.';
  const NOT_SET_UP = '{name} is not set up on this server yet.';
  const DEVICE_INTRO = 'Connect a Withings scale or blood pressure monitor, or a Whoop strap. Withings readings go to Weight and blood '
    + 'pressure, marked "from Withings"; Whoop days go to Trends, under Activity and recovery. If your server has Withings or Whoop set up, '
    + 'the app connects there. If not, this iPhone connects with your own developer app.';
  const NOT_SET_UP_PHONE = 'To connect {name} on this iPhone, add your own {name} developer app in Settings → This device → Apple Health '
    + 'and server → Keys and services. If your server has {name} set up, it is used instead while this iPhone can reach it.';
  const PHONE_ERRORS = {
    auth: '{name} no longer lets this iPhone read your data. Connect again to carry on.',
    rate_limited: '{name} asked this iPhone to slow down. Try again in an hour.',
    unreachable: '{name} could not be reached at the last try. The app tries again when you open it.',
    provider_error: '{name} did not answer as expected at the last try. The app tries again when you open it.',
    scope: '{name} did not let this iPhone read what it needs. Connect again and allow it.',
  };
  const NOT_SET_UP_ADMIN = {
    withings: 'Withings is not set up on this server yet. Register a free Withings developer app, then set WITHINGS_ENABLED, '
      + 'WITHINGS_CLIENT_ID and WITHINGS_CLIENT_SECRET_FILE (see docs/devices.md).',
    whoop: 'Whoop is not set up on this server yet. Register a Whoop developer app, then set WHOOP_ENABLED, '
      + 'WHOOP_CLIENT_ID and WHOOP_CLIENT_SECRET_FILE (see docs/devices.md).',
  };
  const TEST_ACCOUNT = 'Test accounts cannot connect a device. Sign in with your own account to connect yours.';
  const ERRORS = {
    connection_changed: 'The {name} connection or its permissions changed while syncing. The old sync was stopped.',
    auth: '{name} no longer lets this server read your data. Connect again to carry on.',
    rate_limited: '{name} asked this server to slow down. It tries again in an hour.',
    unreachable: '{name} could not be reached at the last try. The server tries again later.',
    provider_error: '{name} did not answer as expected at the last try. The server tries again later.',
    scope: '{name} did not let this server read what it needs. Connect again and allow it.',
    account_taken: 'This {name} account is already connected to someone else on this server.',
  };
  const RESULTS = {
    connected: { ok: true, text: '{name} is connected. Fetching your data now.' },
    cancelled: { text: 'Nothing was connected: you said no at {name}.' },
    expired: { text: 'That took too long, or the link was already used. Press Connect {name} again.' },
    wrong_account: { text: 'You came back on another device or as someone else. Start again from this device.' },
    scope: { text: '{name} did not let this server read your data. Connect again and allow it.' },
    taken: { text: 'This {name} account is already connected to someone else on this server.' },
    test_account: { text: TEST_ACCOUNT },
    unavailable: { text: '{name} could not be reached. Try again in a few minutes.' },
    failed: { text: 'Connecting to {name} did not work. Try again.' },
  };
  const NAMES = { withings: 'Withings', whoop: 'Whoop' };
  /** A sentence above with the provider's name in it. */
  const said = (text, name) => String(text || '').split('{name}').join(name || 'Withings');
  const RESULT_RE = /^#\/devices\/([a-z_]{1,30})\/([a-z]{1,20})$/;

  const isAdmin = () => !!(state.me && state.me.role === 'admin');
  function whenText(iso) {
    const d = new Date(iso);
    if (!iso || Number.isNaN(d.getTime())) return '';
    return dateText(DAY_TIME, d);
  }
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  function countsText(c, providerId = 'withings') {
    if (!c) return '';
    if (providerId === 'whoop') return `${plural(c.days || 0, 'day', 'days')} and ${plural(c.workouts || 0, 'workout', 'workouts')}`;
    const weights = plural(c.weights || 0, 'weight', 'weights'), readings = plural(c.readings || 0, 'blood pressure reading', 'blood pressure readings');
    return c.body ? `${weights}, ${readings} and ${plural(c.body, 'body fat, muscle and water reading', 'body fat, muscle and water readings')}` : `${weights} and ${readings}`;
  }
  const countOf = (c, providerId) => (providerId === 'whoop' ? (c.days || 0) + (c.workouts || 0) : (c.weights || 0) + (c.readings || 0) + (c.body || 0));
  /** The words after a sync: what was added, or that nothing was new. */
  function syncText(result, provider = { id: 'withings', name: 'Withings' }) {
    if (!result || !result.added) return '';
    const n = countOf(result.added, provider.id);
    if (n) return `Added ${countsText(result.added, provider.id)}.`;
    if (provider.id === 'whoop' && result.updated) return 'Brought today up to date from Whoop.';
    return `Nothing new from ${provider.name}.`;
  }
  // How far back the data goes, and whether older data is still on its way (design note 66).
  function historyText(c) {
    if (!c.history || !c.last_success_at) return '';
    const back = c.history.first ? dateText(MONTH_YEAR, new Date(`${c.history.first}T12:00:00`)) : '';
    if (!c.history.done) return ` Older data is still being fetched${back ? `, back to ${back} so far` : ''}.`;
    return back ? ` It goes back to ${back}.` : '';
  }
  function statusText(provider) {
    const c = provider.connection;
    if (!c) return '';
    if (c.status === 'needs_reconnect') return `${provider.name} needs you to connect again.`;
    const last = c.last_success_at ? `Last sync ${whenText(c.last_success_at)}.` : 'Not synced yet.';
    return `${last} ${countsText(c.imported, provider.id || 'withings')} came from ${provider.name}.${historyText(c)}`; // the pill before it says Connected
  }
  function whatText(provider) {
    const what = provider.what || [];
    return what.length > 1 ? `${what.slice(0, -1).join(', ')} and ${what[what.length - 1]}` : (what[0] || '');
  }

  // ---------------------------------------------------------------------------
  // Drawing
  // ---------------------------------------------------------------------------
  let drawSeq = 0;
  /** Fill `body`; resolves to false when the feature is off on this server (the section should hide). */
  async function render(body, focusSel = null) {
    const ticket = ++drawSeq;
    let res;
    try { res = await A.list(); } catch (err) {
      if (ticket !== drawSeq) return true;
      if (err && err.status === 404) { clear(body); return false; }
      clear(body).append(h('p', { class: 'form-error' }, `Could not load this: ${(err && (err.detail || err.message)) || 'unknown error'}`));
      return true;
    }
    if (ticket !== drawSeq) return true;
    if (!res.enabled) { clear(body); return false; }
    const parts = [h('p', {}, DEVICE ? DEVICE_INTRO : INTRO)];
    if (!res.can_connect) parts.push(h('p', { class: 'hint', id: 'set-devices-test' }, TEST_ACCOUNT));
    for (const provider of res.providers || []) parts.push(providerBlock(body, res, provider));
    if (MOCK && !DEVICE) parts.push(h('p', { class: 'hint', id: 'set-devices-demo' }, 'These are samples. The demo never contacts Withings or Whoop.'));
    clear(body).append(...parts);
    if (focusSel) { const el = $(focusSel, body); if (el) el.focus(); }
    return true;
  }

  function providerBlock(body, res, provider) {
    const id = provider.id;
    const box = h('div', { class: 'device-provider', id: `set-devices-${id}` }, h('h3', { class: 'settings-subtitle' }, provider.name));
    if (!provider.available) {
      const off = DEVICE ? NOT_SET_UP_PHONE : isAdmin() && NOT_SET_UP_ADMIN[id] ? NOT_SET_UP_ADMIN[id] : NOT_SET_UP;
      box.append(h('p', { class: 'hint', id: `set-devices-${id}-off` }, said(off, provider.name)));
      return box;
    }
    const c = provider.connection;
    const onPhone = DEVICE && provider.where === 'phone';
    if (c) {
      const where = !DEVICE ? '' : onPhone ? ' On this iPhone.' : ' Through your server.';
      box.append(h('p', { class: 'setting-status', id: `set-devices-${id}-status` },
        h('span', { class: `state-pill ${c.status === 'active' ? 'on' : 'off'}` }, c.status === 'active' ? 'Connected' : 'Connect again'), ' ',
        statusText(provider), where));
      const errors = onPhone ? { ...ERRORS, ...PHONE_ERRORS } : ERRORS;
      if (c.last_error && errors[c.last_error]) box.append(h('p', { class: 'hint', id: `set-devices-${id}-error` }, said(errors[c.last_error], provider.name)));
    }
    if (DEVICE && provider.where === 'server' && provider.phone && provider.phone.connection) {
      box.append(h('p', { class: 'hint', id: `set-devices-${id}-paused` }, `Your server is connected to ${provider.name}, so this iPhone's own connection is paused. `
        + `Your ${id === 'whoop' ? 'days' : 'readings'} reach this iPhone when it syncs with your server.`));
    }
    const actions = h('div', { class: 'settings-actions' });
    const consentHost = h('div', { class: 'device-consent-host' });
    const canConnect = res.can_connect && (!c || c.status !== 'active');
    if (canConnect) {
      const label = c ? 'Connect again' : `Connect ${provider.name}`;
      const btn = h('button', { class: 'btn primary', type: 'button', id: `set-devices-${id}-connect` }, label);
      btn.addEventListener('click', () => showConsent(body, consentHost, actions, btn, provider));
      actions.append(btn);
    }
    if (c && c.status === 'active') {
      const btn = h('button', { class: 'btn secondary', type: 'button', id: `set-devices-${id}-sync` }, 'Sync now');
      btn.addEventListener('click', async () => {
        btn.disabled = true;
        try {
          const out = await A.sync(id);
          const errors = onPhone ? { ...ERRORS, ...PHONE_ERRORS } : ERRORS;
          if (out.error) toast(errors[out.error] ? said(errors[out.error], provider.name) : 'The sync did not work. The app tries again later.', 'error');
          else toast(syncText(out.result, provider), 'ok');
          await render(body, `#set-devices-${id}-sync`);
        } catch (err) { if (!err.handled) toastError(err); } finally { btn.disabled = false; }
      });
      actions.append(btn);
    }
    if (c) {
      const btn = h('button', { class: 'btn secondary', type: 'button', id: `set-devices-${id}-disconnect` }, 'Disconnect');
      btn.addEventListener('click', () => showDisconnect(body, consentHost, actions, btn, provider));
      actions.append(btn);
    }
    box.append(actions, consentHost);
    if (id === 'whoop' && c && c.status === 'active' && KH.activityViews) box.append(KH.activityViews.whereToTurnOn());
    return box;
  }

  /** What connecting means, before the person leaves for Withings. */
  function showConsent(body, host, actions, trigger, provider) {
    const go = h('button', { class: 'btn primary', type: 'button', id: `set-devices-${provider.id}-go` },
      DEVICE && provider.connect_via === 'server' ? 'Open your server' : `Continue to ${provider.name}`);
    const cancel = h('button', { class: 'btn secondary', type: 'button' }, 'Cancel');
    const close = () => { clear(host); actions.hidden = false; trigger.focus(); };
    cancel.addEventListener('click', close);
    go.addEventListener('click', async () => {
      go.disabled = true;
      try {
        const out = await A.start(provider.id);
        if (out.url) { window.location.assign(out.url); return; }
        // The iPhone app: the server's page was open in a sheet, or this iPhone connected with the person's own developer app.
        if (out.opened === 'phone') toast(out.error ? said(PHONE_ERRORS[out.error] || ERRORS[out.error] || RESULTS.failed.text, provider.name)
          : `${provider.name} is connected. ${syncText(out.result, provider)}`, out.error ? 'error' : 'ok');
        await render(body, `#set-devices-${provider.id}-status`);
      } catch (err) { go.disabled = false; if (!err.handled) toastError(err); }
    });
    actions.hidden = true;
    const viaServer = DEVICE && provider.connect_via === 'server';
    const lines = viaServer ? [
      `Your server's page opens here. Sign in to your server if it asks, then press Connect ${provider.name} there and say yes at ${provider.name}.`,
      `Your server then fetches your ${whatText(provider)} every few hours, and they reach this iPhone when it syncs. Press Done to come back.`,
    ] : DEVICE ? [
      `You sign in at ${provider.name} and say yes there. This iPhone then fetches your ${whatText(provider)} from ${provider.name} when you open the app.`,
      `Nothing about you is sent to ${provider.name}: this iPhone only signs in and reads, with your own developer app. It never changes a reading you typed.`,
    ] : [
      `You sign in at ${provider.name} and say yes there. This server then fetches your ${whatText(provider)} from ${provider.name} every few hours.`,
      `Nothing about you is sent to ${provider.name}: the server only signs in and reads. It never changes a reading you typed.`,
    ];
    clear(host).append(h('div', { class: 'device-consent', role: 'group', 'aria-labelledby': `set-devices-${provider.id}-consent-h` },
      h('h4', { id: `set-devices-${provider.id}-consent-h` }, 'Before you connect'),
      ...lines.map((line) => h('p', {}, line)),
      h('p', {}, 'You can disconnect at any time here.'),
      h('div', { class: 'settings-actions' }, cancel, go)));
    go.focus();
  }

  function showDisconnect(body, host, actions, trigger, provider) {
    const tickId = `set-devices-${provider.id}-also`;
    const tick = h('input', { type: 'checkbox', id: tickId });
    const yes = h('button', { class: 'btn danger-solid', type: 'button', id: `set-devices-${provider.id}-confirm` }, 'Disconnect');
    const no = h('button', { class: 'btn secondary', type: 'button' }, 'Keep connected');
    const close = () => { clear(host); actions.hidden = false; trigger.focus(); };
    no.addEventListener('click', close);
    yes.addEventListener('click', async () => {
      yes.disabled = true;
      try {
        const out = await A.remove(provider.id, tick.checked);
        const removed = out.removed || {};
        const n = countOf(removed, provider.id);
        toast(`${provider.name} is disconnected.${n ? ` Deleted ${countsText(removed, provider.id)}.` : ''}`, 'ok');
        await render(body);
      } catch (err) { yes.disabled = false; if (!err.handled) toastError(err); }
    });
    actions.hidden = true;
    clear(host).append(h('div', { class: 'device-consent', role: 'group', 'aria-labelledby': `set-devices-${provider.id}-off-h` },
      h('h4', { id: `set-devices-${provider.id}-off-h` }, `Disconnect ${provider.name}?`),
      h('p', {}, `${DEVICE && provider.where === 'phone' ? 'This iPhone' : DEVICE ? 'Your server' : 'The server'} stops fetching and forgets its sign-in to ${provider.name}. ${provider.id === 'whoop' ? 'Days and workouts' : 'Readings'} already here stay, unless you check the box.`),
      h('label', { class: 'check', for: tickId }, tick, provider.id === 'whoop' ? ' Also delete the days and workouts that came from Whoop'
        : ` Also delete the readings that came from ${provider.name} (readings you edited stay)`),
      h('div', { class: 'settings-actions' }, no, yes)));
    no.focus();
  }

  // ---------------------------------------------------------------------------
  // Back from the provider: #/devices/<word>/<provider>
  // ---------------------------------------------------------------------------
  let pending = null;
  function takeResult() {
    let hash = '';
    try { hash = location.hash || ''; } catch (e) { return false; }
    if (!hash.startsWith('#/devices/')) return false;
    const m = RESULT_RE.exec(hash);
    pending = m && (RESULTS[m[1]] || m[1] === 'open') && NAMES[m[2]] ? { word: m[1], provider: m[2] } : { word: 'failed', provider: 'withings' };
    try { history.replaceState(null, '', `${location.pathname}${location.search}#settings`); } catch (e) { /* sandboxed frame */ }
    return true;
  }
  /** Once someone is signed in: open Settings at this section and say how it went; after "connected", sync at once. */
  async function openPending() {
    if (!pending || !KH.router) return;
    const { word, provider } = pending;
    pending = null;
    const r = RESULTS[word];
    const name = NAMES[provider] || 'Withings';
    KH.router.show('settings');
    if (r) toast(said(r.text, name), r.ok ? 'ok' : 'error'); // "open" (the iPhone app sent the person here) says nothing
    const sec = $('#set-connected');
    const body = $('#set-devices-body');
    if (!sec || !body) return;
    const reveal = (shown) => {
      sec.hidden = !shown;
      if (!shown || state.view !== 'settings') return;
      sec.scrollIntoView({ block: 'start' });
      const head = $('h2', sec);
      if (head) { head.setAttribute('tabindex', '-1'); head.focus({ preventScroll: true }); }
    };
    if (word === 'open') { // ready to connect: the Connect button has the focus
      reveal(await render(body));
      const btn = $(`#set-devices-${provider}-connect`);
      if (btn && state.view === 'settings') btn.focus();
      return;
    }
    if (word !== 'connected') { reveal(await render(body)); return; }
    try {
      const out = await A.sync(provider);
      if (out && out.result) toast(`${name} is connected. ${syncText(out.result, { id: provider, name })}`, 'ok');
    } catch (err) { /* the server syncs again within a few hours; the section shows the state */ }
    reveal(await render(body));
  }

  takeResult(); // the address the page was opened with, before any sign-in screen rewrites it

  KH.devices = { render, takeResult, openPending, statusText, syncText, countsText, said, RESULTS, ERRORS, INTRO };
})();
