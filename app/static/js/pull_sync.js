/* Kidney Diet Log — pull down to sync, in the iPhone and iPad app (owner, 2026-12-26: "pulling down on the ios app should activate
   sync like many apps do"). Device mode only.

   Pull down at the top of any main screen: a small pill follows the finger, says when to let go, turns while it syncs and then says
   how it went. Everything syncs (js/mock/server_sync.js sendNow, or iCloud when no server is paired), and the answer is the truth:
   when the profile and targets could not come along, it says so and offers the one button that helps. "Sync now" in Settings and on
   Profile use the same words.

   It never starts inside a sheet, from something that scrolls by itself, on a slider or a chart being read sideways, or with two
   fingers. */
(() => {
  'use strict';
  const KH = window.KH;
  if (!KH.flags || KH.flags.DEVICE !== true || !KH.mock) return;
  const { h, clear, state } = KH;
  const M = KH.mock;
  const READY = 64; // how far the pill must come down
  const MOST = 96;

  // ---- one sync, and what to say about it: { ok, text, button: null | [label, what it does] } ----
  const until = (S) => new Promise((resolve) => {
    if (!S.status().running) { resolve(); return; }
    const stop = S.subscribe(() => { if (!S.status().running) { stop(); resolve(); } });
  });
  function phoneSettings() { try { window.webkit.messageHandlers.phone.postMessage('settings'); } catch (e) { /* not in the app */ } }
  const review = () => KH.serverReview.open();

  async function icloudOnly() {
    const I = M.icloud;
    if (!I || !I.status().on) {
      return { ok: false, text: 'Not connected to a server. Everything stays on this iPhone.', button: ['Connect', phoneSettings] };
    }
    await until(I);
    await I.run({ force: true });
    const s = I.status();
    if (s.outcome !== 'done') return { ok: false, text: s.message || 'iCloud could not sync just now.', button: null };
    if (s.review) return { ok: true, text: `Synced. ${s.review} to review.`, button: ['Review', review] };
    return { ok: true, text: 'Synced with iCloud. Your profile and targets stay on this iPhone.', button: null };
  }
  function outcome() {
    const k = M.serverApi.status() || {};
    const s = M.serverSync.status();
    if (s.sample) return { ok: false, text: 'This is the sample data, so nothing is synced.', button: null };
    if (k.state === 'offline') return { ok: false, text: 'Not synced. Your server could not be reached.', button: null };
    if (k.state === 'add_only') {
      return { ok: false, text: 'What you logged was sent. Your profile and targets stay on this iPhone: it needs a token for the iPhone app, both ways.', button: ['Fix it', phoneSettings] };
    }
    if (k.state === 'old_server') return { ok: false, text: 'What you logged was sent. Your server is too old to share your targets.', button: null };
    const c = M.serverChanges.status();
    if (c.ask) return { ok: false, text: 'Not synced. This iPhone is paired with another server or account.', button: ['Choose', review] };
    if (k.state !== 'both') return { ok: false, text: 'Not synced. Your server did not answer as expected.', button: null };
    if (s.outcome !== 'done') return { ok: false, text: s.message || 'Not synced.', button: null };
    if (c.active && c.outcome !== 'done') return { ok: false, text: c.message || 'Not synced.', button: null };
    const a = M.serverAccount.status();
    if (a.failed === 'profile' || !a.profileAt) return { ok: false, text: 'Your log synced, but your profile and targets did not. Try again in a moment.', button: null };
    if (a.card) return { ok: false, text: 'Your targets differ on this iPhone and your server.', button: ['Choose', review] };
    if (a.failed) return { ok: false, text: 'Your log and targets synced, but not your settings. Try again in a moment.', button: null };
    if (c.review) return { ok: true, text: `Synced. ${c.review} to review.`, button: ['Review', review] };
    return { ok: true, text: 'Synced: your log, profile and targets.', button: null };
  }
  let going = null;
  function run() {
    if (!going) {
      going = (async () => {
        M.serverApi.forget();
        const k = await M.serverApi.check();
        if ((k.state === 'not_paired' || k.state === 'no_app') && !M.serverSync.status().sample) return icloudOnly();
        await until(M.serverSync); // a run that began before the pull does not count
        await M.serverSync.sendNow();
        if (KH.activityViews) KH.activityViews.askAgain(); // the active-day targets too
        await KH.fresh.here({ rows: true });
        return outcome();
      })().catch(() => ({ ok: false, text: 'Not synced. Something went wrong. Try again.', button: null })).finally(() => { going = null; });
    }
    return going;
  }

  // ---- the pill ----
  const icon = h('span', { class: 'pull-icon', 'aria-hidden': 'true' });
  const words = h('span', { class: 'pull-text' });
  const foot = h('span', { class: 'pull-foot' });
  const said = h('span', { class: 'sr-only', role: 'status', id: 'pull-sync-live' });
  const pill = h('div', { class: 'pull-sync', id: 'pull-sync', hidden: true }, icon, words, foot);
  document.body.append(pill, said);
  let timer = null;
  function show(kind, text) {
    clearTimeout(timer);
    pill.hidden = false;
    pill.dataset.state = kind;
    words.textContent = text;
    clear(foot);
  }
  function place(y) { pill.style.setProperty('--pull', `${Math.round(y)}px`); }
  function hide() { clearTimeout(timer); pill.hidden = true; delete pill.dataset.state; clear(foot); }

  /** Syncs and shows it: a pull, or a button. */
  async function go() {
    if (pill.dataset.state === 'busy' && !pill.hidden) return;
    show('busy', 'Syncing…');
    place(READY);
    said.textContent = '';
    const got = await run();
    show(got.ok ? 'ok' : 'bad', got.text);
    said.textContent = got.text;
    if (got.button) foot.append(h('button', { type: 'button', class: 'btn secondary', onclick: () => { hide(); got.button[1](); } }, got.button[0]));
    timer = setTimeout(hide, got.button ? 12000 : got.ok ? 2500 : 6000);
  }

  // ---- the finger ----
  const page = document.scrollingElement || document.documentElement;
  function mayPull(e) {
    if (e.touches.length !== 1 || page.scrollTop > 0 || !state.me || state.view === 'auth' || document.querySelector('dialog[open]')) return false;
    for (let el = e.target; el && el !== document.body && el.nodeType === 1; el = el.parentElement) {
      if (el === pill || el.matches('.tablist, input[type="range"], video, canvas')) return false;
      const style = getComputedStyle(el);
      if (style.touchAction === 'none' || (/(auto|scroll)/.test(style.overflowY) && el.scrollHeight > el.clientHeight + 1)) return false;
    }
    return true;
  }
  let from = null; // where the finger went down
  let pulling = false;
  let down = 0;
  function letGo(sync) {
    const was = pulling;
    from = null; pulling = false;
    if (!was) return;
    if (sync && down >= READY) go(); else hide();
  }
  document.addEventListener('touchstart', (e) => {
    if (e.touches.length > 1) { letGo(false); return; }
    from = !(pill.dataset.state === 'busy' && !pill.hidden) && mayPull(e) ? { x: e.touches[0].clientX, y: e.touches[0].clientY } : null;
    down = 0;
  }, { passive: true });
  document.addEventListener('touchmove', (e) => {
    if (!from) return;
    const dx = e.touches[0].clientX - from.x, dy = e.touches[0].clientY - from.y;
    // Decided at the first move: once the page itself scrolls, iOS does not let it be taken back.
    if (!pulling) {
      if (dy <= 0 || dy <= Math.abs(dx) || page.scrollTop > 0) { from = null; return; }
      pulling = true;
    }
    if (e.cancelable) e.preventDefault();
    down = Math.max(0, Math.min(MOST, dy * 0.5));
    show(down >= READY ? 'ready' : 'pull', down >= READY ? 'Let go to sync' : 'Pull down to sync');
    place(down);
  }, { passive: false });
  document.addEventListener('touchend', () => letGo(true), { passive: true });
  document.addEventListener('touchcancel', () => letGo(false), { passive: true });

  KH.pullSync = { run, go, outcome };
})();
