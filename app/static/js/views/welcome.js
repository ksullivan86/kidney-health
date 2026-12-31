/* Kidney Diet Log — device mode only: the first-start setup of the iPhone app with no server (design note 38; owner, 2026-11-21:
   "on first start or if it's not set up it should walk through a simple setup and connecting to an optional server").

   Six short steps in one sheet (#sheet-welcome), in the order the owner asked for on 2026-12-20 ("first offer to add a server
   where it would grab the name and other data and then do the i cloud sync and also it should walk through enabling AI"):
   1. Welcome and your server: where the data lives, then "Do you have a server?". Connecting one (the log both ways, the server's
      AI and keys, the care team; note 39) brings your name and profile from it. No server, or try the sample data first.
   2. About you: your name, CKD stage, dialysis and diabetes type, filled in from the server when one is connected. The general
      edition (Feed Me, design note 46) asks only name and diabetes: it reads every profile as "No kidney disease".
   3. Backups and your other devices: iCloud backups include the log; the server keeps your other devices in step.
   4. AI, optional: what each AI this device can use means for privacy and accuracy (on the device, the server's local AI, the
      server's cloud AI), Turn on AI or Not now, then the one Auto | On device | Local | Cloud switch.
   5. Your food sources (owner, 2026-12-31): which are on, what each is good for and how accurate it is (js/views/food_sources.js).
   6. Done.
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
      h('div', { class: 'sheet-sub' }, `Setting up, step ${n} of 6`)), closable ? closeButton() : null),
    h('div', { class: 'sheet-body' }, ...children), foot];
  const choice = (input, title, hint) => h('label', { class: 'choice', for: input.id }, input,
    h('span', { class: 'choice-text' }, h('b', {}, title), h('span', { class: 'hint' }, hint)));
  const button = (text, kind, onClick, id) => h('button', { type: 'button', class: `btn ${kind}`, id, onclick: onClick }, text);

  function show(children) {
    body.replaceChildren(...children);
    const first = body.querySelector('h2');
    if (first) { first.setAttribute('tabindex', '-1'); first.focus(); }
  }

  const appName = () => (KH.brand ? KH.brand.name : 'Kidney Health');
  function stepWelcome() {
    show(step(1, `Welcome to ${appName()}`, [
      h('p', {}, 'Your food log, labs, weight and blood pressure stay on this iPhone. Nothing is sent anywhere unless you connect your own server or turn on a food service.'),
      h('p', {}, h('b', {}, `Do you have a ${appName()} server?`), ' Connecting it brings your name and profile, keeps your log the same on all your devices, and lets the app use your server\'s AI.')],
    actions(
      button('Try the sample data', 'secondary', startSample, 'welcome-sample'),
      button('No server', 'secondary', stepAbout, 'welcome-next'),
      button('Connect my server', 'primary', stepServer, 'welcome-connect'))));
  }

  async function startSample() {
    try {
      await setup({ done: true, sample: true });
      await KH.mock.local.restart({ sample: true });
      window.location.reload();
    } catch (e) { toastError(e); }
  }

  // The name on the person's account at their server, for a profile without one.
  const accountName = () => { const k = KH.mock && KH.mock.serverApi ? KH.mock.serverApi.status() : null; return (k && k.about && k.about.name) || ''; };
  function stepAbout() {
    const p = state.profile || {};
    // autocomplete "name": iOS offers the person's own name above the keyboard. An app cannot read it by itself.
    const name = h('input', { type: 'text', id: 'welcome-name', name: 'name', maxlength: 100, autocomplete: 'name', value: p.name || accountName() });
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
          stepBackups();
        } catch (e) { toastError(e); }
      }, 'welcome-about-next'))));
  }

  function stepServer() {
    const handler = phone();
    show(step(1, 'Connect your server', [
      h('p', {}, `You do not need a server: the app works fully on this iPhone. If you run a ${appName()} server, connecting it adds:`),
      h('ul', {},
        h('li', {}, 'Your log on all your devices. What you add or change here reaches your server, and what you change in the web app comes back to this iPhone.'),
        h('li', {}, 'Your server\'s AI, and the keys and food services set up there. When the server cannot be reached, the app uses this iPhone\'s own.'),
        h('li', {}, 'Your care team, if you share your log with them on the server.')),
      handler ? h('p', {}, 'To connect one, open the web app on your server: Settings → Account → Your data → Phone shortcuts. Make a token for "The iPhone app, both ways". If that choice is missing, ask whoever runs the server to turn it on. Then tap Open phone settings here and scan its QR code. You can do this any time later.') : null],
    actions(
      button('Back', 'secondary', stepWelcome),
      handler ? button('Open phone settings', 'secondary', () => handler.postMessage('settings'), 'welcome-server') : null,
      button(handler ? 'Not now' : 'Next', 'primary', stepAbout, 'welcome-server-next'))));
    watchPairing();
  }

  // The server step moves on by itself once the phone is paired (owner, 2026-12-18: it "continued to ask me to connect the app to the
  // server after i had just connected it"). The app's own settings sheet covers the page, so it is checked every few seconds
  // while the server step is open, not on a page event.
  let watching = null;
  function watchPairing() {
    stopWatching();
    const S = KH.mock && KH.mock.serverApi;
    if (!S) return;
    const tick = async () => {
      if (!document.getElementById('welcome-server-next')) { stopWatching(); return; } // left the server step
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

  // Connected: the profile, targets and settings come from the server (note 39 step 8), so About you starts filled in.
  async function stepConnected(k) {
    const where = k.server ? k.server.replace(/^https?:\/\//, '') : 'your server';
    const S = KH.mock || {};
    try { if (S.serverAccount) await S.serverAccount.pull({ force: true }); await KH.loadProfile(true); } catch (e) { /* About you still works */ }
    const name = (state.profile && state.profile.name) || accountName();
    show(step(1, 'Connect your server', [
      h('p', {}, k.state === 'both'
        ? `Connected to ${where}. What you add here also reaches your server, and the app uses your server's AI and food services.`
        : `Connected to ${where}, add only. What you add here reaches your server. For the server's AI and food services, make a token for "The iPhone app, both ways" instead.`),
      name ? h('p', {}, `Your name came from your server: ${name}. Check it on the next step.`) : null],
    actions(button('Next', 'primary', stepAbout, 'welcome-connected-next'))));
  }

  // Backups and your other devices (owner, 2026-12-20: "then do the i cloud sync"): an iCloud backup includes the log. A paired
  // server keeps several devices in step; without one, iCloud sync can (js/mock/icloud_sync.js, design note 58).
  async function stepBackups() {
    stopWatching();
    let paired = false;
    try { const k = KH.mock && KH.mock.serverApi ? await KH.mock.serverApi.check() : null; paired = !!(k && k.state === 'both'); } catch (e) { paired = false; }
    const I = (KH.mock && KH.mock.icloud) || null;
    let offer = null;
    if (I && !paired) {
      let can = false;
      try { can = (await I.check()).available; } catch (e) { can = false; }
      if (can) {
        const said = h('p', { class: 'status-msg', role: 'status', id: 'welcome-icloud-status' }, I.status().on ? 'iCloud sync is on.' : '');
        const on = button('Turn on iCloud sync', 'secondary', async () => {
          on.disabled = true;
          said.textContent = 'Turning on…';
          const s = await I.turnOn();
          said.textContent = s.on ? 'iCloud sync is on.' : s.message;
          on.hidden = s.on; on.disabled = false;
        }, 'welcome-icloud');
        on.hidden = I.status().on;
        offer = [h('p', {}, 'iCloud sync keeps your food log, foods, saved meals, recipes, pantry, shopping lists, meal prep, Journal notes and settings the same on all your own devices. Weight, blood pressure, symptoms '
          + 'and other health information stay on each device, because Apple does not let apps keep it in iCloud.'), on, said];
      }
    }
    show(step(3, 'Backups and your other devices', [
      h('ul', {},
        h('li', {}, 'Your iCloud backup of this iPhone includes your log. To lock it with a key only your devices have, turn on Advanced Data Protection in iPhone Settings → your name → iCloud.'),
        h('li', {}, 'After each change the app also saves a copy in the Files app, under On My iPhone.'),
        h('li', {}, paired
          ? 'Your server keeps your log the same on this iPhone, your other iPhones, iPads and Macs, and the web app.'
          : `To keep everything the same on another iPhone, iPad or Mac, connect each of them to a ${appName()} server. You can do it later in Settings → This device.`)),
      ...(offer || [])],
    actions(button('Back', 'secondary', stepAbout), button('Next', 'primary', stepAi, 'welcome-backup-next'))));
  }

  // AI, optional (owner, 2026-12-20: "walk through enabling Ai and if the device offers on device Ai say there are different
  // levels of privacy and accuracy available"). Each AI this device can use gets one line; nothing is turned on without the person.
  async function stepAi() {
    let me = null;
    try { me = KH.ai ? await KH.ai.api.me() : null; } catch (e) { me = null; }
    const onDevice = !!(me && me.device && me.device.available);
    const rc = me && me.phone && me.phone.route_choice;
    const local = rc && rc.local;
    const cloud = rc && rc.cloud;
    const levels = [
      onDevice ? ['On device', 'The most private. Nothing you write leaves this iPhone. Its answers are simpler, and some features are off.'] : null,
      local ? ['Your server\'s local AI', `Private. It runs on your own network (${local.host}). Better answers than on the device.`] : null,
      cloud ? ['Your server\'s cloud AI', `Usually the best answers. What a feature sends goes to ${cloud.host}, outside your network. The app tells you what goes first, and takes names, places and dates out of text.`] : null,
    ].filter(Boolean);
    const on = !!(me && me.settings && me.settings.opt_in);
    const said = h('p', { class: 'status-msg', role: 'status', 'aria-live': 'polite' });
    const switchBox = h('div', { id: 'welcome-ai-switch' });
    const next = button(levels.length && !on ? 'Not now' : 'Next', 'primary', stepSources, 'welcome-ai-next');
    const turnOn = levels.length && !on ? button('Turn on AI', 'secondary', async () => {
      turnOn.disabled = true;
      try {
        await KH.request('PATCH', '/api/me/ai', { opt_in: true });
        if (KH.ai) KH.ai.forget();
        turnOn.hidden = true;
        next.textContent = 'Next';
        said.textContent = 'AI is on. Pick which AI to use below, or leave it on Auto.';
        if (KH.ai) KH.ai.mountSwitch(switchBox);
      } catch (e) { turnOn.disabled = false; toastError(e); }
    }, 'welcome-ai-on') : null;
    if (on && KH.ai) KH.ai.mountSwitch(switchBox);
    show(step(4, 'AI features (optional)', levels.length ? [
      h('p', {}, 'AI can read a meal photo or a label, turn what you describe into foods, suggest meals and answer in Ask. You check every answer before anything is saved.'),
      h('p', {}, levels.length > 1 ? 'You have a choice of AI. More private means simpler answers:' : 'This AI is available:'),
      h('ul', { class: 'welcome-ai-levels' }, ...levels.map(([t, d]) => h('li', {}, h('b', {}, `${t}: `), d))),
      said, switchBox,
    ] : [
      h('p', {}, 'No AI is available here yet. This iPhone has no AI of its own, and no server with AI is connected. You can add your own AI later in Settings → Keys and services.'),
    ], actions(button('Back', 'secondary', stepBackups), turnOn, next)));
  }

  // Which food sources are on, what each is good for and how accurate it is. After the server and the AI, which decide what is on.
  function stepSources() {
    show(step(5, KH.foodSource.TITLE, [KH.foodSource.list()],
      actions(button('Back', 'secondary', stepAi), button('Next', 'primary', stepDone, 'welcome-sources-next'))));
  }

  function stepDone() {
    stopWatching();
    show(step(6, 'You are set', [
      h('p', {}, 'Add what you eat from the Add tab. Export your data now and then and keep the file somewhere safe.')],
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
