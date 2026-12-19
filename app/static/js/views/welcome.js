/* Kidney Diet Log — device mode only: the first-start setup of the iPhone app with no server (design note 38; owner, 2026-11-21:
   "on first start or if it's not set up it should walk through a simple setup and connecting to an optional server").

   Four short steps in one sheet (#sheet-welcome):
   1. Welcome: where the data lives, and the one choice of how to start: an empty log of your own (the default), or the sample
      data to try the app first. The sample data can be swapped for an empty log later (Settings → This device → Start over).
   2. About you: your name, CKD stage, dialysis and diabetes type, saved to the profile (the same choices as Profile). The general
      edition (Feed Me, design note 46) asks only name and diabetes: it reads every profile as "No kidney disease", so it never
      asks what it would throw away.
   3. Your server, optional: what connecting one adds (the log both ways, the server's AI and keys, the care team; owner,
      2026-11-21 and note 39), how to pair, a button that opens the app's own settings, and Not now.
   4. Done.
   The setup shows at every start until it is finished; Settings → This device → Run the setup again shows it once more, with a Close button.

   Shown only in device mode (KH.flags.DEVICE). Nothing leaves the page; DOM built with KH.h and textContent only. */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, h, state, toastError } = KH;
  const flags = KH.flags || {};
  if (!flags.DEVICE) {
    KH.welcome = { maybeShow: async () => false, open() {} };
    return;
  }

  const dlg = $('#sheet-welcome');
  const body = $('#welcome-body');
  const STAGES = [['', 'Not sure yet'], ['none', 'No kidney disease'], ['1', 'Stage 1'], ['2', 'Stage 2'], ['3a', 'Stage 3a'], ['3b', 'Stage 3b'], ['4', 'Stage 4'], ['5', 'Stage 5']];
  const DIALYSIS = [['none', 'No dialysis'], ['hemodialysis', 'Hemodialysis'], ['peritoneal', 'Peritoneal dialysis']];
  const DIABETES = [['', 'Not sure yet'], ['none', 'No diabetes'], ['type1', 'Type 1'], ['type2', 'Type 2']];
  let ready = false;
  let closable = false; // reopened from Settings: the sheet has a Close button (the first start has none)

  const phone = () => { try { return window.webkit.messageHandlers.phone; } catch (e) { return null; } };
  const field = (label, control) => h('div', { class: 'field' }, h('label', { for: control.id }, label), control);
  const select = (id, options, value) => h('select', { id }, ...options.map(([v, text]) => h('option', { value: v, selected: v === value }, text)));
  const actions = (...buttons) => h('div', { class: 'sheet-foot' }, ...buttons);
  const closeButton = () => {
    const b = h('button', { class: 'icon-btn', type: 'button', id: 'welcome-close', 'aria-label': 'Close' }, KH.ui.closeIcon());
    b.addEventListener('click', () => dlg.close());
    return b;
  };
  // One step: the sheet's own head (step and title, and Close when reopened from Settings), body and foot, like every other sheet.
  const step = (n, title, children, foot) => [
    h('div', { class: 'sheet-head' }, h('div', {}, h('h2', { id: 'welcome-title', class: 'sheet-title' }, title),
      h('div', { class: 'sheet-sub' }, `Setting up, step ${n} of 4`)), closable ? closeButton() : null),
    h('div', { class: 'sheet-body' }, ...children), foot];
  const choice = (input, title, hint) => h('label', { class: 'choice', for: input.id }, input,
    h('span', { class: 'choice-text' }, h('b', {}, title), h('span', { class: 'hint' }, hint)));
  const button = (text, kind, onClick, id) => h('button', { type: 'button', class: `btn ${kind}`, id, onclick: onClick }, text);

  function show(children) {
    body.replaceChildren(...children);
    const first = body.querySelector('h2');
    if (first) { first.setAttribute('tabindex', '-1'); first.focus(); }
  }

  function stepWelcome() {
    const own = h('input', { type: 'radio', name: 'welcome-start', value: 'own', id: 'welcome-own', checked: true });
    const sample = h('input', { type: 'radio', name: 'welcome-start', value: 'sample', id: 'welcome-sample' });
    show(step(1, 'Welcome to Kidney Health', [
      h('p', {}, 'Your food log, labs, weight and blood pressure stay on this iPhone. Nothing is sent anywhere unless you connect your own server or turn on a food service.'),
      h('fieldset', { class: 'field choice-list' }, h('legend', {}, 'How do you want to start?'),
        choice(own, 'An empty log of my own', 'The usual way. Add what you eat from the Add tab.'),
        choice(sample, 'The sample data', 'A sample person with a month of meals, to try the app first. You can start over with an empty log later in Settings.'))],
    actions(button('Next', 'primary', async () => {
      if (sample.checked) await startSample(); else stepAbout();
    }, 'welcome-next'))));
  }

  async function startSample() {
    try {
      await setup({ done: true, sample: true });
      await KH.mock.local.restart({ sample: true });
      window.location.reload();
    } catch (e) { toastError(e); }
  }

  function stepAbout() {
    const p = state.profile || {};
    const name = h('input', { type: 'text', id: 'welcome-name', maxlength: 100, autocomplete: 'given-name', value: p.name || '' });
    const stage = select('welcome-stage', STAGES, p.ckd_stage_chosen ? p.ckd_stage : '');
    const dialysis = select('welcome-dialysis', DIALYSIS, p.dialysis || 'none');
    const diabetes = select('welcome-diabetes', DIABETES, p.diabetes_chosen ? p.diabetes : '');
    const general = !!(KH.brand && KH.brand.edition === 'general');
    // Fill in from Apple Health (js/views/health_profile.js): shown when this iPhone has Health; what it read is saved with Next
    // only while "Save these to my profile" is ticked.
    let fromHealth = null;
    const healthStatus = h('p', { class: 'status-msg', id: 'welcome-health-status', role: 'status', 'aria-live': 'polite' });
    const healthFound = h('div', { class: 'health-found', id: 'welcome-health-found', hidden: true });
    const healthBtn = button('Fill in from Apple Health', 'secondary', async () => {
      healthStatus.textContent = 'Reading Apple Health…';
      const got = await KH.healthProfile.read();
      healthFound.replaceChildren(); healthFound.hidden = true; fromHealth = null;
      if (got.error) { healthStatus.textContent = got.error; return; }
      const withWeight = general || dialysis.value === 'none';
      const lines = KH.healthProfile.lines(got.found, { heightUnit: state.heightUnit === 'cm' ? 'cm' : 'ft_in', weightUnit: state.weightUnit === 'kg' ? 'kg' : 'lb', withWeight });
      if (!lines.length) { healthStatus.textContent = KH.healthProfile.NOTHING; return; }
      healthStatus.textContent = '';
      fromHealth = { ...got.found };
      if (!withWeight) delete fromHealth.weight_kg;
      delete fromHealth.weight_date;
      const keep = h('input', { type: 'checkbox', id: 'welcome-health-keep', checked: true });
      keep.addEventListener('change', () => { healthFound.dataset.keep = keep.checked ? '1' : '0'; });
      healthFound.dataset.keep = '1';
      healthFound.append(h('p', {}, 'Apple Health has:'), h('ul', {}, ...lines.map((t) => h('li', {}, t))),
        h('label', { class: 'check', for: 'welcome-health-keep' }, keep, h('span', { class: 'check-text' }, 'Save these to my profile')));
      healthFound.hidden = false;
    }, 'welcome-health-read');
    const healthPart = h('div', { class: 'health-fill', hidden: true }, healthBtn, healthFound, healthStatus);
    if (KH.healthProfile) KH.healthProfile.available().then((yes) => { healthPart.hidden = !yes; }).catch(() => {});
    show(step(2, 'About you', [
      h('p', {}, 'The app uses these to suggest your daily targets. Check targets with your care team. You can change all of this later in Profile.'),
      healthPart,
      field('Your name', name), general ? null : field('CKD stage', stage), general ? null : field('Dialysis', dialysis), field('Diabetes', diabetes)],
    actions(button('Back', 'secondary', stepWelcome), button('Next', 'primary', async () => {
        const update = { name: name.value.trim() };
        if (!general) update.dialysis = dialysis.value;
        if (!general && stage.value) update.ckd_stage = stage.value;
        if (diabetes.value) update.diabetes = diabetes.value;
        if (fromHealth && healthFound.dataset.keep === '1') {
          Object.assign(update, fromHealth);
          if (!general && dialysis.value !== 'none') delete update.weight_kg; // on dialysis the profile's weight is the dry weight
        }
        try {
          state.profile = await KH.api.saveProfile(update);
          stepServer();
        } catch (e) { toastError(e); }
      }, 'welcome-about-next'))));
  }

  function stepServer() {
    const handler = phone();
    show(step(3, 'Your own server (optional)', [
      h('p', {}, `You do not need a server: the app works fully on this iPhone. If you run a ${KH.brand ? KH.brand.name : 'Kidney Health'} server, connecting it adds:`),
      h('ul', {},
        h('li', {}, 'Your log on all your devices. What you add or change here reaches your server, and what you change in the web app comes back to this iPhone.'),
        h('li', {}, 'Your server\'s AI, and the keys and food services set up there. When the server cannot be reached, the app uses this iPhone\'s own.'),
        h('li', {}, 'Your care team, if you share your log with them on the server.')),
      handler ? h('p', {}, 'To connect one, open the web app on your server: Settings → Account → Your data → Phone shortcuts. Make a token for "The iPhone app, both ways". If that choice is missing, ask whoever runs the server to turn it on. Then tap Open phone settings here and scan its QR code. You can do this any time later.') : null],
    actions(
      handler ? button('Open phone settings', 'secondary', () => handler.postMessage('settings'), 'welcome-server') : null,
      button(handler ? 'Not now' : 'Next', 'primary', stepDone, 'welcome-server-next'))));
    watchPairing();
  }

  // Step 3 moves on by itself once the phone is paired (owner, 2026-12-18: it "continued to ask me to connect the app to the
  // server after i had just connected it"). The app's own settings sheet covers the page, so it is checked every few seconds
  // while step 3 is open, not on a page event.
  let watching = null;
  function watchPairing() {
    stopWatching();
    const S = KH.mock && KH.mock.serverApi;
    if (!S) return;
    const tick = async () => {
      if (!document.getElementById('welcome-server-next')) { stopWatching(); return; } // left step 3
      let k = null;
      try { k = await S.check({ force: true }); } catch (e) { k = null; }
      if (k && (k.state === 'both' || k.state === 'add_only') && document.getElementById('welcome-server-next')) {
        stopWatching();
        stepConnected(k);
      }
    };
    watching = setInterval(tick, 3000);
    tick();
  }
  function stopWatching() { if (watching) { clearInterval(watching); watching = null; } }

  function stepConnected(k) {
    const where = k.server ? k.server.replace(/^https?:\/\//, '') : 'your server';
    show(step(3, 'Your own server (optional)', [
      h('p', {}, k.state === 'both'
        ? `Connected to ${where}. What you add here also reaches your server, and the app uses your server's AI and food services.`
        : `Connected to ${where}, add only. What you add here reaches your server. For the server's AI and food services, make a token for "The iPhone app, both ways" instead.`)],
    actions(button('Next', 'primary', stepDone, 'welcome-connected-next'))));
  }

  function stepDone() {
    stopWatching();
    show(step(4, 'You are set', [
      h('p', {}, 'Add what you eat from the Add tab. After each change the app saves a copy in the Files app, under On My iPhone. Export your data now and then and keep the file somewhere safe.')],
    actions(button('Start', 'primary', async () => {
        try { await setup({ done: true }); } catch (e) { toastError(e); return; }
        dlg.close();
        KH.router.show('today', { focusTab: true }); // the focus goes to the Today tab, not to the page
      }, 'welcome-done'))));
  }

  const setup = (body) => KH.request('PUT', '/api/device/setup', body);

  // fromSettings: Settings → This device → Run the setup again, which can be closed without finishing.
  function open({ fromSettings = false } = {}) {
    closable = fromSettings;
    if (!ready) { KH.sheets.setup(dlg); ready = true; }
    stepWelcome();
    KH.sheets.open(dlg);
  }

  // At every start until the setup was finished.
  async function maybeShow() {
    try {
      const s = await KH.request('GET', '/api/device/setup');
      if (s && s.done) return false;
    } catch (e) { return false; }
    open();
    return true;
  }

  KH.welcome = { maybeShow, open };
})();
