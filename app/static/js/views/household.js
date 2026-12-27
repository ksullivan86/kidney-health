/* Kidney Diet Log — Settings → Household: share one pantry and your batches with the people you live with (design note 44 §2.1;
   app/household.py).

   * KH.household.render(body) fills the Settings section and answers whether it should show: false in the demo and when the server has no
     accounts (GET /api/household answers 404). The iPhone app always shows it: with no server, or one that is too old, it says what is
     missing and has the button for it (design note 68). A part that is only gone leaves nobody a way to find out.
   * It belongs to everyone in it (design note 68): each can rename it, invite people, look after the homes and leave. Nobody can take
     anyone else out, and it ends when the last one leaves.
   * Not in one: the invites waiting for you, how to join one, a code, or start one.
   * In one: who is in it, the people on this server to invite with one tap (or a user name to type, where the admin keeps the list
     off), who was asked, a code for anyone else, and Leave.
   * KH.household.loadInvites() shows an invite at the top of Today, and names it on Add, where the app opens.
   * Homes (design note 47; app/homes.py): the places the household cooks in, each with its own pantry, and which home the
     household is at on which days. In the iPhone app, where each home is, so the pantry can open at the one you are in.
   * Kitchen Wall (design note 44 §3; app/kitchen.py): the household's wall tokens. Anyone in it makes one (shown once) or removes one,
     while the admin has kitchen.enabled on. Not in the iPhone app.
   * Each person's food log, profile, labs and own foods are never shared. The words say so where it matters.

   All text goes in with h() children (textContent), never as HTML. */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, $, clear, request, state, toast, toastError, confirm } = KH;
  const { MOCK } = KH.flags;

  const A = {
    get: () => request('GET', '/api/household', undefined, { noQueue: true }),
    make: (body) => request('POST', '/api/household', body, { noQueue: true }),
    rename: (body) => request('PUT', '/api/household', body, { noQueue: true }),
    invite: () => request('POST', '/api/household/invites', undefined, { noQueue: true }),
    cancel: (id) => request('DELETE', `/api/household/invites/${encodeURIComponent(id)}`, undefined, { noQueue: true }),
    join: (body) => request('POST', '/api/household/join', body, { noQueue: true }),
    leave: () => request('POST', '/api/household/leave', undefined, { noQueue: true }),
    people: () => request('GET', '/api/household/people', undefined, { noQueue: true }),
    ask: (username) => request('POST', '/api/household/asks', { username }, { noQueue: true }),
    cancelAsk: (id) => request('DELETE', `/api/household/asks/${encodeURIComponent(id)}`, undefined, { noQueue: true }),
    myAsks: () => request('GET', '/api/household/asks/mine', undefined, { noQueue: true }),
    accept: (id, body) => request('POST', `/api/household/asks/${encodeURIComponent(id)}/accept`, body, { noQueue: true }),
    decline: (id) => request('POST', `/api/household/asks/${encodeURIComponent(id)}/decline`, undefined, { noQueue: true }),
    place: (id, body) => request('PUT', `/api/household/homes/${encodeURIComponent(id)}/place`, body, { noQueue: true }),
    forgetPlace: (id) => request('DELETE', `/api/household/homes/${encodeURIComponent(id)}/place`, undefined, { noQueue: true }),
    walls: () => request('GET', '/api/household/kitchen-tokens', undefined, { noQueue: true }),
    makeWall: (body) => request('POST', '/api/household/kitchen-tokens', body, { noQueue: true }),
    showMenu: (show) => request('PUT', '/api/household/menu', { show }, { noQueue: true }),
    removeWall: (id) => request('DELETE', `/api/household/kitchen-tokens/${encodeURIComponent(id)}`, undefined, { noQueue: true }),
    homes: () => request('GET', '/api/household/homes', undefined, { noQueue: true }),
    addHome: (body) => request('POST', '/api/household/homes', body, { noQueue: true }),
    changeHome: (id, body) => request('PUT', `/api/household/homes/${encodeURIComponent(id)}`, body, { noQueue: true }),
    removeHome: (id) => request('DELETE', `/api/household/homes/${encodeURIComponent(id)}`, undefined, { noQueue: true }),
    days: (start, end) => request('GET', `/api/household/days?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`, undefined, { noQueue: true }),
    setDays: (body) => request('PUT', '/api/household/days', body, { noQueue: true }),
  };

  const INTRO = 'Share one pantry and your batches of soup with the people you live with. Each person keeps their own food log, profile and lab results.';
  const isDevice = () => !!(KH.flags && KH.flags.DEVICE === true);

  function fmtWhen(iso, dayOnly = false) {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return dayOnly ? d.toLocaleDateString([], { weekday: 'long', month: 'short', day: 'numeric' }) : d.toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' });
  }
  function countText(n, one, many) { return `${n} ${n === 1 ? one : many}`; }
  function mineText(mine) {
    const parts = [];
    if (mine.pantry) parts.push(countText(mine.pantry, 'pantry item', 'pantry items'));
    if (mine.batches) parts.push(countText(mine.batches, 'batch', 'batches'));
    return parts.join(' and ');
  }
  function moveBox(id, mine) {
    if (!mine.pantry && !mine.batches) return { el: null, checked: () => false };
    const cb = h('input', { type: 'checkbox', id });
    cb.checked = true;
    return { el: h('label', { class: 'check', for: id }, cb, h('span', { class: 'check-text' }, `Move my ${mineText(mine)} into it`)), checked: () => cb.checked };
  }

  const demo = () => MOCK && !isDevice(); // the demo has nobody to share with

  let drawSeq = 0;
  async function render(body, focusSel = null) {
    if (demo()) { clear(body); return false; }
    const ticket = ++drawSeq;
    const missing = isDevice() ? await whatIsMissing() : null;
    if (ticket !== drawSeq) return true;
    if (missing) { clear(body).append(...notReady(body, missing)); watchFor(body); return true; }
    let res, asks;
    try { [res, asks] = await Promise.all([A.get(), A.myAsks()]); } catch (err) {
      if (ticket !== drawSeq) return true;
      if (err && err.status === 404 && !isDevice()) { clear(body); return false; }
      clear(body).append(h('p', { class: 'form-error' }, `Could not load this: ${(err && (err.detail || err.message)) || 'unknown error'}`));
      return true;
    }
    if (ticket !== drawSeq) return true;
    const cards = asks.asks.map((a) => inviteCard(a, asks, async (joined) => { await render(body, joined ? '#set-house-people-h' : null); loadInvites(true); }));
    clear(body).append(h('p', {}, INTRO), ...cards, ...(res.household ? inOne(body, res) : notInOne(body, res)));
    if (!res.household) await drawTellMe($('#set-house-tell', body), ticket);
    const inviteBox = $('#set-house-invite', body);
    if (inviteBox) await drawPeople(body, inviteBox, res.household, ticket);
    const homeBox = $('#set-house-homes', body);
    if (homeBox) await drawHomes(body, homeBox, ticket);
    const wallBox = $('#set-house-kitchen', body);
    if (wallBox && !isDevice()) await drawWalls(body, wallBox, ticket);
    if (focusSel) { const el = $(focusSel, body); if (el) el.focus(); }
    return true;
  }

  // ---------------------------------------------------------------------------
  // An invite for this person: a card on Today and in Settings
  // ---------------------------------------------------------------------------
  function inviteCard(ask, all, done) {
    const title = `${ask.from_name} invited you to the household ${ask.household}`;
    const here = all.current;
    const alone = !!here && here.people === 1;
    const move = here ? { el: null, checked: () => false } : moveBox(`house-ask-move-${ask.id}`, all.mine);
    if (alone) {
      const cb = h('input', { type: 'checkbox', id: `house-ask-move-${ask.id}` });
      cb.checked = true;
      move.el = h('label', { class: 'check', for: cb.id }, cb, h('span', { class: 'check-text' }, `Bring the pantry of ${here.name} with me`));
      move.checked = () => cb.checked;
    }
    const yes = h('button', { class: 'btn primary', type: 'button' }, 'Join');
    const no = h('button', { class: 'btn secondary', type: 'button' }, 'No thanks');
    const actions = h('div', { class: 'settings-actions' }, yes, no);
    const join = async () => {
      const out = await A.accept(ask.id, { move_mine: move.checked(), leave_current: !!here });
      toast(`You are in ${out.household.name}. Its pantry is your pantry now.`, 'ok');
      await done(true);
      return true;
    };
    const tap = async (work) => {
      yes.disabled = true; no.disabled = true;
      try { await work(); } catch (err) { if (!err.handled) toastError(err); await done(false); } finally { yes.disabled = false; no.disabled = false; }
    };
    yes.addEventListener('click', () => {
      if (!here) { tap(join); return; }
      confirm.inline(actions, yes, { message: alone ? `Leave ${here.name} and join ${ask.household}? You are the only one in ${here.name}, so it ends, with its homes.`
        : `Leave ${here.name} and join ${ask.household}? What you added to ${here.name} stays there.`, confirmText: 'Leave and join', onConfirm: join });
    });
    no.addEventListener('click', () => tap(async () => { await A.decline(ask.id); await done(false); }));
    return h('section', { class: 'card house-invite', 'aria-label': title }, h('h3', { class: 'card-title' }, title),
      h('p', {}, `You would share one pantry, meal plan and household shopping lists with the ${ask.people === 1 ? 'person' : `${ask.people} people`} in it. Your food log, profile and lab results stay your own.`),
      here ? h('p', {}, `You are in ${here.name} now. You can be in one household at a time.`) : null,
      move.el ? h('p', {}, move.el) : null, actions);
  }

  const EVERY_MS = 60000; // Today and Add load often; the invites are asked for at most once a minute
  let invitesAt = 0;
  let inviteTurn = 0;
  async function loadInvites(now = false) {
    const box = $('#today-house-invites');
    const pointer = $('#add-house-invites');
    if (!box || !pointer || demo() || (!now && Date.now() - invitesAt < EVERY_MS)) return;
    const auth = ((state.authStatus || {}).auth_mode || 'local') !== 'none';
    if (!isDevice() && (!auth || !state.me)) return;
    invitesAt = Date.now();
    const turn = ++inviteTurn;
    let got;
    try { got = await A.myAsks(); } catch (e) { if (e && e.status === 404) got = { asks: [] }; else return; } // offline: what is shown stays
    if (turn !== inviteTurn) return;
    clear(box).append(...got.asks.map((a) => inviteCard(a, got, () => loadInvites(true))));
    box.hidden = !got.asks.length;
    clear(pointer);
    pointer.hidden = box.hidden;
    if (!box.hidden) {
      const names = [...new Set(got.asks.map((a) => a.from_name))];
      pointer.append(h('span', { class: 'today-notes-text' }, `${new Intl.ListFormat('en-US').format(names)} invited you to a household`),
        h('button', { class: 'btn primary', type: 'button', onclick: () => { KH.router.show('today'); window.scrollTo(0, 0); } }, 'See it'));
    }
  }

  // The iPhone app tells about an invite with a notification, once iOS lets it. It asks only from this button.
  async function drawTellMe(box, ticket) {
    if (!box || !isDevice()) return;
    const ask = async (action) => { try { return await window.webkit.messageHandlers.bridge.postMessage({ kind: 'reminders', action }); } catch (e) { return null; } };
    const now = await ask('status');
    if (ticket !== drawSeq || !now || now.permission !== 'not_asked') return;
    const on = h('button', { class: 'btn secondary', type: 'button', id: 'set-house-tell-on' }, 'Tell me when someone invites me');
    on.addEventListener('click', async () => {
      on.disabled = true;
      const got = await ask('allow');
      clear(box);
      if (got && got.permission === 'allowed') toast('You will get a notification', 'ok');
    });
    box.append(h('div', { class: 'settings-actions' }, on));
  }

  // ---------------------------------------------------------------------------
  // The iPhone app with nothing to ask: no server, a server that is too old, or no answer
  // ---------------------------------------------------------------------------
  const SINCE = '0.53'; // the first version whose server shares its households with the app
  async function whatIsMissing() {
    const S = KH.mock.serverApi;
    const { state: paired, about } = await S.check();
    if (paired === 'both' && about && about.household) return null;
    if (paired === 'offline') return { why: S.offlineText(), again: true };
    if (paired === 'error') return { why: 'Your server did not answer as expected. Try again in a moment.', again: true };
    if (paired === 'add_only') return { why: 'This app can only send to your server, not read from it. Connect it again to use a household here.', connect: 'Connect again' };
    if (paired === 'both' || paired === 'old_server') return { why: `Your server does not share households with this app yet. It needs version ${SINCE} or newer. Ask whoever runs it to update it.`, again: true };
    return { why: 'A household lives on a server, so everyone in it sees the same pantry. This app is not connected to one yet.', connect: 'Connect to your server' };
  }
  // Draws the section again once the app is connected, so nobody has to leave Settings and come back.
  let watching = null;
  function watchFor(body) {
    if (watching) return;
    const S = KH.mock.serverApi;
    watching = S.subscribe(() => {
      if (!$('#set-house-missing', body)) { watching(); watching = null; return; }
      render(body);
    });
  }
  let waiting = 0;
  /** The connecting itself is in the app's own screen, which says nothing to the page: look every 2 seconds for 5 minutes. */
  function lookWhileConnecting(body) {
    clearInterval(waiting);
    const until = Date.now() + 5 * 60000;
    waiting = setInterval(() => {
      if (Date.now() > until || state.view !== 'settings' || !$('#set-house-missing', body)) { clearInterval(waiting); return; }
      KH.mock.serverApi.check({ force: true });
    }, 2000);
  }
  function notReady(body, { why, connect = '', again = false }) {
    const buttons = h('div', { class: 'settings-actions' });
    if (connect) {
      buttons.append(h('button', { class: 'btn primary', type: 'button', id: 'set-house-connect',
        onclick: () => { try { window.webkit.messageHandlers.phone.postMessage('settings'); lookWhileConnecting(body); } catch (e) { toast('Open this in the iPhone app', 'error'); } } }, connect));
    }
    if (again) {
      const btn = h('button', { class: 'btn secondary', type: 'button', id: 'set-house-again' }, 'Try again');
      btn.addEventListener('click', async () => { btn.disabled = true; KH.mock.serverApi.forget(); await render(body); });
      buttons.append(btn);
    }
    return [h('p', {}, INTRO), h('p', { class: 'setting-status', id: 'set-house-missing', role: 'status' }, why), buttons,
      h('h4', { class: 'settings-minor' }, 'How you join one'), howToJoin('your name')];
  }
  /** The same three steps wherever someone asks how it works. */
  const howToJoin = (who) => h('ol', { class: 'house-steps', id: 'set-house-how' },
    h('li', {}, 'You both have an account on the same server.'),
    h('li', {}, 'Someone in the household opens Settings → Household and taps ', h('b', {}, 'Invite'), ` next to ${who}.`),
    h('li', {}, 'The invite shows here and at the top of Today. Tap ', h('b', {}, 'Join'), '.'));

  // ---------------------------------------------------------------------------
  // Not in a household: join one or start one
  // ---------------------------------------------------------------------------
  function notInOne(body, res) {
    const me = !isDevice() && state.me ? state.me.display_name || state.me.username : '';
    const look = h('button', { class: 'btn secondary', type: 'button', id: 'set-house-look' }, 'Look for an invite');
    look.addEventListener('click', async () => {
      look.disabled = true;
      await render(body);
      const card = $('.house-invite', body);
      if (card) { card.scrollIntoView({ block: 'center' }); loadInvites(true); } else { toast('No invite yet'); const again = $('#set-house-look', body); if (again) again.focus(); }
    });
    const name = h('input', { id: 'set-house-name', type: 'text', maxlength: 60, autocomplete: 'off', value: 'Home' });
    const moveNew = moveBox('set-house-move-new', res.mine);
    const make = h('button', { class: 'btn primary', type: 'button', id: 'set-house-make' }, 'Start a household');
    make.addEventListener('click', async () => {
      make.disabled = true;
      try {
        await A.make({ name: name.value.trim(), move_mine: moveNew.checked() });
        toast('Your household is ready. Now invite someone.', 'ok');
        await render(body, '#set-house-invite-h');
      } catch (err) { if (!err.handled) toastError(err); } finally { make.disabled = false; }
    });

    const code = h('input', { id: 'set-house-code', type: 'text', maxlength: 40, autocomplete: 'off', spellcheck: 'false',
      autocapitalize: 'characters', placeholder: 'ABCD-EFGH-JKMN', 'aria-describedby': 'set-house-code-hint' });
    const moveJoin = moveBox('set-house-move-join', res.mine);
    const join = h('button', { class: 'btn primary', type: 'button', id: 'set-house-join' }, 'Join');
    join.addEventListener('click', async () => {
      if (!code.value.trim()) { code.focus(); return; }
      join.disabled = true;
      try {
        const out = await A.join({ code: code.value, move_mine: moveJoin.checked() });
        toast(`You are in ${out.household.name}. Its pantry is your pantry now.`, 'ok');
        await render(body, '#set-house-people-h');
      } catch (err) { if (!err.handled) toastError(err); } finally { join.disabled = false; }
    });

    return [
      h('h4', { class: 'settings-minor' }, 'Join a household'),
      howToJoin(me ? `your name, ${me}` : 'your name'),
      h('div', { class: 'settings-actions' }, look),
      h('div', { id: 'set-house-tell' }),
      h('h4', { class: 'settings-minor' }, 'Join with a code'),
      h('div', { class: 'form-grid' }, h('div', { class: 'field' }, h('label', { for: 'set-house-code' }, 'Code'), code,
        h('span', { class: 'hint', id: 'set-house-code-hint' }, 'Anyone in the household can make a code. It works once, for 2 days.'))),
      ...(moveJoin.el ? [h('p', {}, moveJoin.el)] : []),
      h('div', { class: 'settings-actions' }, join),
      h('h4', { class: 'settings-minor' }, 'Start a household'),
      h('p', {}, 'Nobody you live with has one yet? Start it here. Then tap Invite next to their names.'),
      h('div', { class: 'form-grid' }, h('div', { class: 'field' }, h('label', { for: 'set-house-name' }, 'Name'), name)),
      ...(moveNew.el ? [h('p', {}, moveNew.el), h('p', { class: 'hint' }, 'Anything you do not move stays yours and comes back if you leave.')] : []),
      h('div', { class: 'settings-actions' }, make),
    ];
  }

  // ---------------------------------------------------------------------------
  // In a household
  // ---------------------------------------------------------------------------
  function inOne(body, res) {
    const hh = res.household;
    const parts = [h('p', { class: 'setting-status', id: 'set-house-status' },
      `${hh.name}: ${countText(hh.members.length, 'person', 'people')}, ${countText(hh.pantry, 'pantry item', 'pantry items')}, ${countText(hh.batches, 'batch', 'batches')}. It belongs to everyone in it.`),
    h('h4', { class: 'settings-minor', id: 'set-house-people-h', tabindex: '-1' }, 'Who is in it'),
    h('ul', { class: 'list device-list', id: 'set-house-people', 'aria-labelledby': 'set-house-people-h' }, ...hh.members.map((m) => h('li', { class: 'device' },
      h('div', { class: 'device-main' }, h('span', { class: 'row-title' }, m.you ? `${m.name} (you)` : m.name))))),
    h('h4', { class: 'settings-minor', id: 'set-house-invite-h', tabindex: '-1' }, 'Invite someone'),
    h('div', { id: 'set-house-invite' })];

    parts.push(h('div', { id: 'set-house-homes' }), h('div', { id: 'set-house-kitchen' }));

    const name = h('input', { id: 'set-house-rename', type: 'text', maxlength: 60, autocomplete: 'off', value: hh.name });
    const save = h('button', { class: 'btn secondary', type: 'button', id: 'set-house-rename-save' }, 'Rename');
    save.addEventListener('click', async () => {
      save.disabled = true;
      try { await A.rename({ name: name.value.trim() }); toast('Renamed', 'ok'); await render(body, '#set-house-rename'); } catch (err) { if (!err.handled) toastError(err); } finally { save.disabled = false; }
    });
    parts.push(h('h4', { class: 'settings-minor' }, 'Name'),
      h('div', { class: 'form-grid' }, h('div', { class: 'field' }, h('label', { for: 'set-house-rename' }, 'Name of the household'), name)), h('div', { class: 'settings-actions' }, save));

    const actions = h('div', { class: 'settings-actions' });
    const leave = h('button', { class: 'btn secondary', type: 'button', id: 'set-house-leave' }, 'Leave the household');
    leave.addEventListener('click', () => confirm.inline(actions, leave, {
      message: hh.members.length > 1
        ? `Leave ${hh.name}? What you added stays in its pantry. You get back your own pantry items that you did not move in. To come back, someone in it has to invite you.`
        : `Leave ${hh.name}? You are the only one in it, so it ends, with its homes. Its pantry and batches become yours.`,
      confirmText: 'Leave',
      onConfirm: async () => { await A.leave(); toast(`You left ${hh.name}`, 'ok'); await render(body, '#set-house-make'); return true; },
    }));
    actions.append(leave);
    parts.push(h('h4', { class: 'settings-minor', id: 'set-house-other-h' }, 'Join another household, or leave'),
      h('p', {}, 'You can be in one household at a time. To join another, ask someone in it to invite you. The invite shows here and on Today, and when you tap Join you move over.'),
      h('p', { class: 'hint' }, 'Nobody can take anyone else out. The household ends when the last person leaves.'), actions);
    return parts;
  }

  // ---------------------------------------------------------------------------
  // Who to invite: everyone with an account here, one tap each
  // ---------------------------------------------------------------------------
  const FIND_FROM = 8; // more people than this get a box to find one
  async function drawPeople(body, box, hh, ticket) {
    let res;
    try { res = await A.people(); } catch (err) { res = { listed: false, people: [] }; }
    if (ticket !== drawSeq) return;
    const invite = async (username, name, btn) => {
      btn.disabled = true;
      try { await A.ask(username); toast(`${name} is invited. They say yes on their Today page.`, 'ok'); await render(body, '#set-house-invite-h'); } catch (err) { btn.disabled = false; if (!err.handled) toastError(err); }
    };
    const askedBy = new Map(hh.asked.map((a) => [a.username, a]));
    const row = (name, username, asked) => {
      const actions = h('div', { class: 'token-actions' });
      const again = !asked || asked.declined;
      if (again) {
        const btn = h('button', { class: `btn ${asked ? 'secondary' : 'primary'}`, type: 'button', 'aria-label': `Invite ${name}${asked ? ' again' : ''}` }, asked ? 'Invite again' : 'Invite');
        btn.addEventListener('click', () => invite(username, name, btn));
        actions.append(btn);
      } else {
        const cancel = h('button', { class: 'btn secondary', type: 'button', 'aria-label': `Cancel the invite to ${name}` }, 'Cancel');
        cancel.addEventListener('click', () => confirm.inline(actions, cancel, {
          message: `Cancel the invite to ${name}?`, confirmText: 'Cancel the invite', cancelText: 'Keep it',
          onConfirm: async () => { await A.cancelAsk(asked.id); toast('Invite cancelled', 'ok'); await render(body, '#set-house-invite-h'); return true; },
        }));
        actions.append(cancel);
      }
      const sub = [name.toLowerCase() === username.toLowerCase() ? '' : username, !asked ? '' : asked.declined ? 'Said no' : `Invited. Waiting until ${fmtWhen(asked.expires_at, true)}`].filter(Boolean).join(' · ');
      return h('li', { class: 'device' }, h('div', { class: 'device-main' }, h('span', { class: 'row-title' }, name), sub ? h('span', { class: 'row-sub' }, sub) : null), actions);
    };
    const parts = [];
    const ul = h('ul', { class: 'list device-list', id: 'set-house-people-list', 'aria-labelledby': 'set-house-invite-h' });
    if (res.listed) {
      const known = res.people.map((p) => ({ ...p, asked: askedBy.get(p.username.normalize('NFKC').trim().toLowerCase()) }));
      const draw = (q) => {
        clear(ul);
        const found = known.filter((p) => `${p.name} ${p.username}`.toLowerCase().includes(q));
        ul.append(...found.sort((a, b) => !!b.asked - !!a.asked).map((p) => row(p.name, p.username, p.asked)));
        if (!found.length && known.length) ul.append(h('li', { class: 'hint' }, 'Nobody by that name.'));
      };
      if (known.length > FIND_FROM) {
        const find = h('input', { type: 'search', id: 'set-house-find', autocomplete: 'off', placeholder: 'Name' });
        find.addEventListener('input', () => draw(find.value.trim().toLowerCase()));
        parts.push(h('div', { class: 'form-grid' }, h('div', { class: 'field' }, h('label', { for: 'set-house-find' }, 'Find someone'), find)));
      }
      draw('');
      parts.push(known.length ? ul : h('p', { class: 'hint' }, hh.members.length > 1 ? 'Everyone on this server is in it already.' : 'Nobody else has an account on this server yet. The admin can add people in Server administration.'));
    } else {
      const name = h('input', { id: 'set-house-ask-name', type: 'text', maxlength: 255, autocomplete: 'off', autocapitalize: 'none', spellcheck: 'false' });
      const send = h('button', { class: 'btn primary', type: 'button', id: 'set-house-ask' }, 'Invite');
      send.addEventListener('click', () => { if (!name.value.trim()) name.focus(); else invite(name.value.trim(), name.value.trim(), send); });
      parts.push(h('div', { class: 'form-grid' }, h('div', { class: 'field' }, h('label', { for: 'set-house-ask-name' }, 'Their user name on this server'), name)),
        h('div', { class: 'settings-actions' }, send));
      if (hh.asked.length) { ul.append(...hh.asked.map((a) => row(a.username, a.username, a))); parts.push(ul); }
    }
    parts.push(h('p', { class: 'hint' }, 'They choose yes or no in the app. Nothing is shared before that.'), codes(body, hh));
    clear(box).append(...parts);
  }

  // The other way in: a code to pass on by hand.
  function codes(body, hh) {
    const shown = h('div', { id: 'set-house-code-shown', 'aria-live': 'polite' });
    const make = h('button', { class: 'btn secondary', type: 'button', id: 'set-house-code-make' }, 'Make a code');
    make.addEventListener('click', async () => {
      make.disabled = true;
      try {
        const made = await A.invite();
        await render(body);
        const box = $('#set-house-code-shown', body);
        if (box) {
          $('#set-house-codes-box', body).open = true;
          clear(box).append(h('p', {}, 'Give this code to the person you want to add. They type it in Settings → Household, signed in to their own account on this server. It works once, until ',
            fmtWhen(made.expires_at), '. It is not shown again.'),
          h('p', { class: 'setting-status' }, h('code', { id: 'set-house-code-value', tabindex: '0' }, made.code)));
          $('#set-house-code-value', box).focus();
        }
      } catch (err) { if (!err.handled) toastError(err); } finally { make.disabled = false; }
    });
    const waiting = hh.invites.length ? h('ul', { class: 'list device-list', id: 'set-house-codes', 'aria-label': 'Codes nobody has used yet' }) : null;
    for (const inv of hh.invites) {
      const cancel = h('button', { class: 'btn secondary', type: 'button', 'aria-label': `Cancel the code made ${fmtWhen(inv.created_at)}` }, 'Cancel');
      cancel.addEventListener('click', () => confirm.inline(cancel.parentElement, cancel, { // every remove asks first (owner, 2026-12-19)
        message: 'Cancel this code? Nobody can join with it after that.',
        confirmText: 'Cancel the code', cancelText: 'Keep it',
        onConfirm: async () => { await A.cancel(inv.id); toast('Code cancelled', 'ok'); await render(body, '#set-house-invite-h'); return true; },
      }));
      waiting.append(h('li', { class: 'device' }, h('div', { class: 'device-main' }, h('span', { class: 'row-title' }, `Made ${fmtWhen(inv.created_at)}`),
        h('span', { class: 'row-sub' }, `Works until ${fmtWhen(inv.expires_at)}`)), h('div', { class: 'token-actions' }, cancel)));
    }
    return h('details', { class: 'settings-details', id: 'set-house-codes-box' }, h('summary', {}, 'Use a code instead'),
      h('p', { class: 'hint' }, 'Someone with an account here can also join with a code you give them.'), h('div', { class: 'settings-actions' }, make), shown, waiting);
  }

  // ---------------------------------------------------------------------------
  // Kitchen Wall: the household's wall tokens
  // ---------------------------------------------------------------------------
  async function drawWalls(body, box, ticket) {
    let res;
    try { res = await A.walls(); } catch (err) { if (ticket === drawSeq) clear(box); return; }
    if (ticket !== drawSeq) return;
    if (!res.enabled && !res.tokens.length) {
      clear(box);
      box.append(h('h4', { class: 'settings-minor' }, 'Kitchen Wall'),
        h('p', { class: 'hint', id: 'set-house-kitchen-off' }, 'A Kitchen Wall can show this household\'s pantry and meal plan. Kitchen Wall is turned off on this server. Ask your admin to turn it on in Server administration → Server settings.'));
      return;
    }
    const parts = [h('h4', { class: 'settings-minor', id: 'set-house-kitchen-h' }, 'Kitchen Wall'),
      h('p', {}, 'A Kitchen Wall can show this household\'s pantry, meal plan and menu, and mark a planned meal cooked. It never sees anyone\'s food log, profile or lab results.')];
    if (!res.enabled) parts.push(h('p', { class: 'hint' }, 'Kitchen Wall is turned off on this server, so these tokens do not work now.'));
    const mine = h('input', { type: 'checkbox', id: 'set-house-menu' });
    mine.checked = res.menu === true;
    mine.addEventListener('change', async () => {
      const show = mine.checked;
      mine.disabled = true;
      try { await A.showMenu(show); toast(show ? 'Your recipes are on the menu' : 'Your recipes are off the menu', 'ok'); } catch (err) { mine.checked = !show; if (!err.handled) toastError(err); } finally { mine.disabled = false; }
    });
    parts.push(h('label', { class: 'check', for: 'set-house-menu' }, mine, h('span', { class: 'check-text' }, 'Show my recipes on the menu')),
      h('p', { class: 'hint' }, 'The menu lists dishes by what the pantry has. It shows their names, ingredients, steps and photos, and no nutrition.'));
    if (res.tokens.length) {
      const ul = h('ul', { class: 'list device-list', id: 'set-house-walls', 'aria-labelledby': 'set-house-kitchen-h' });
      for (const t of res.tokens) {
        const actions = h('div', { class: 'token-actions' });
        if (!t.from_server) {
          const rm = h('button', { class: 'btn secondary', type: 'button', 'aria-label': `Remove the token ${t.name}` }, 'Remove');
          rm.addEventListener('click', () => confirm.inline(actions, rm, {
            message: `Remove ${t.name}? The wall that uses it stops working at once.`,
            confirmText: 'Remove',
            onConfirm: async () => { await A.removeWall(t.id); toast('Token removed', 'ok'); await render(body, '#set-house-wall-name'); return true; },
          }));
          actions.append(rm);
        }
        const used = t.last_used_at ? `last used ${fmtWhen(t.last_used_at)}` : 'not used yet';
        ul.append(h('li', { class: 'device' }, h('div', { class: 'device-main' }, h('span', { class: 'row-title' }, t.name),
          h('span', { class: 'row-sub' }, `${t.can_change ? 'Can change the pantry and plan' : 'Read only'}, ${used}. Starts ${t.prefix}…`
            + (t.from_server ? ' Your admin set this one up on the server, so it cannot be removed here.' : ''))), actions));
      }
      parts.push(ul);
    }
    if (res.enabled) {
      const name = h('input', { id: 'set-house-wall-name', type: 'text', maxlength: 60, autocomplete: 'off', value: 'Kitchen Wall' });
      const change = h('input', { type: 'checkbox', id: 'set-house-wall-change' });
      change.checked = true;
      const make = h('button', { class: 'btn primary', type: 'button', id: 'set-house-wall-make' }, 'Make a token');
      const shown = h('div', { id: 'set-house-wall-shown', 'aria-live': 'polite' });
      make.addEventListener('click', async () => {
        make.disabled = true;
        try {
          const made = await A.makeWall({ name: name.value.trim(), can_change: change.checked });
          await render(body);
          const out = $('#set-house-wall-shown', body);
          if (out) {
            clear(out).append(h('p', {}, 'Paste this token and this server\'s address into Kitchen Wall\'s settings. It is not shown again.'),
              h('p', { class: 'setting-status' }, h('code', { id: 'set-house-wall-value', tabindex: '0' }, made.token)),
              h('p', { class: 'hint' }, `Server address: ${window.location.origin}`));
            $('#set-house-wall-value', out).focus();
          }
        } catch (err) { if (!err.handled) toastError(err); } finally { make.disabled = false; }
      });
      parts.push(h('div', { class: 'form-grid' }, h('div', { class: 'field' }, h('label', { for: 'set-house-wall-name' }, 'Name for the new token'), name)),
        h('label', { class: 'check', for: 'set-house-wall-change' }, change, h('span', { class: 'check-text' }, 'Let it change the pantry and plan')),
        h('div', { class: 'settings-actions' }, make), shown);
    }
    clear(box).append(...parts);
  }

  // ---------------------------------------------------------------------------
  // Homes: a pantry in each, and where the household is each day
  // ---------------------------------------------------------------------------
  const isoDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
  const fmtDay = (iso) => { const d = new Date(`${iso}T12:00:00`); return d.toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' }); };

  // The next 14 days as runs at one home: "Lake: Thu 17 Dec to Sat 19 Dec".
  function runs(days, names) {
    const out = [];
    for (const d of days) {
      const last = out[out.length - 1];
      if (last && last.home_id === d.home_id) last.end = d.date; else out.push({ home_id: d.home_id, start: d.date, end: d.date });
    }
    return out.map((r) => `${names.get(r.home_id) || 'Home'}: ${fmtDay(r.start)}${r.end !== r.start ? ` to ${fmtDay(r.end)}` : ''}`);
  }

  async function drawHomes(body, box, ticket) {
    const today = new Date();
    let res, days;
    try { [res, days] = await Promise.all([A.homes(), A.days(isoDay(today), isoDay(addDays(today, 13)))]); } catch (err) { if (ticket === drawSeq) clear(box); return; }
    if (ticket !== drawSeq) return;
    const names = new Map(res.homes.map((x) => [x.id, x.name]));
    const parts = [h('h4', { class: 'settings-minor', id: 'set-house-homes-h', tabindex: '-1' }, 'Homes'),
      h('p', {}, 'Cook in more than one place, such as a house and a lake cabin? Each home has its own pantry. Say where you are on which days, and cooking a planned meal takes food from that home.')];
    const ul = h('ul', { class: 'list device-list', id: 'set-house-home-list', 'aria-labelledby': 'set-house-homes-h' });
    res.homes.forEach((home, i) => {
      const actions = h('div', { class: 'token-actions' });
      const rename = h('button', { class: 'btn secondary', type: 'button', 'aria-label': `Rename ${home.name}` }, 'Rename');
      rename.addEventListener('click', () => {
        const input = h('input', { type: 'text', maxlength: 40, autocomplete: 'off', value: home.name, 'aria-label': `New name for ${home.name}` });
        const save = h('button', { class: 'btn primary', type: 'button' }, 'Save');
        save.addEventListener('click', async () => {
          save.disabled = true;
          try { await A.changeHome(home.id, { name: input.value.trim() }); await render(body, '#set-house-home-list'); } catch (err) { save.disabled = false; if (!err.handled) toastError(err); }
        });
        clear(actions).append(input, save);
        input.focus();
      });
      actions.append(rename);
      if (i > 0) {
        const top = h('button', { class: 'btn secondary', type: 'button', 'aria-label': `Make ${home.name} the main home` }, 'Make main');
        top.addEventListener('click', async () => {
          top.disabled = true;
          try { await A.changeHome(home.id, { name: home.name, position: 0 }); await render(body, '#set-house-home-list'); } catch (err) { top.disabled = false; if (!err.handled) toastError(err); }
        });
        const rm = h('button', { class: 'btn secondary', type: 'button', 'aria-label': `Remove ${home.name}` }, 'Remove');
        rm.addEventListener('click', () => confirm.inline(actions, rm, {
          message: `Remove ${home.name}? Move its pantry items and planned days to another home first.`,
          confirmText: 'Remove',
          onConfirm: async () => { await A.removeHome(home.id); toast(`${home.name} removed`, 'ok'); await render(body, '#set-house-home-list'); return true; },
        }));
        actions.append(top, rm);
      }
      if (isDevice() && res.homes.length > 1) actions.append(placeButton(body, home));
      if (home.lat != null) {
        const forget = h('button', { class: 'btn secondary', type: 'button', 'aria-label': `Forget where ${home.name} is` }, 'Forget place');
        forget.addEventListener('click', () => confirm.inline(actions, forget, {
          message: `Forget where ${home.name} is? The app then no longer opens its pantry when someone is there.`, confirmText: 'Forget it',
          onConfirm: async () => { await A.forgetPlace(home.id); await render(body, '#set-house-homes-h'); return true; },
        }));
        actions.append(forget);
      }
      const sub = `${home.main ? 'Main home. ' : ''}${countText(home.pantry, 'pantry item', 'pantry items')}${home.id === res.today ? '. You are here today.' : '.'}${home.lat != null ? ' Its place is saved.' : ''}`;
      ul.append(h('li', { class: 'device' }, h('div', { class: 'device-main' }, h('span', { class: 'row-title' }, home.name), h('span', { class: 'row-sub' }, sub)), actions));
    });
    parts.push(ul);
    if (res.homes.length < 10) {
      const name = h('input', { id: 'set-house-home-name', type: 'text', maxlength: 40, autocomplete: 'off', placeholder: 'Lake' });
      const add = h('button', { class: 'btn secondary', type: 'button', id: 'set-house-home-add' }, 'Add a home');
      add.addEventListener('click', async () => {
        add.disabled = true;
        try { await A.addHome({ name: name.value.trim() }); toast('Home added', 'ok'); await render(body, '#set-house-home-name'); } catch (err) { add.disabled = false; if (!err.handled) toastError(err); }
      });
      parts.push(h('div', { class: 'form-grid' }, h('div', { class: 'field' }, h('label', { for: 'set-house-home-name' }, 'Name of a new home'), name)),
        h('div', { class: 'settings-actions' }, add));
    }
    if (res.homes.length > 1) {
      parts.push(byPlaceBlock(body, res.homes));
      parts.push(h('h4', { class: 'settings-minor', id: 'set-house-where-h' }, 'Where you are'),
        h('ul', { class: 'list', id: 'set-house-where', 'aria-labelledby': 'set-house-where-h' }, ...runs(days.days, names).map((t) => h('li', {}, t))));
      const pick = h('select', { id: 'set-house-where-home' }, ...res.homes.map((x) => h('option', { value: String(x.id) }, x.name)));
      const from = h('input', { id: 'set-house-where-from', type: 'date', value: isoDay(today) });
      const to = h('input', { id: 'set-house-where-to', type: 'date', value: isoDay(today) });
      const save = h('button', { class: 'btn primary', type: 'button', id: 'set-house-where-save' }, 'Save');
      save.addEventListener('click', async () => {
        save.disabled = true;
        try {
          await A.setDays({ start: from.value, end: to.value || from.value, home_id: Number(pick.value) });
          toast('Saved', 'ok'); await render(body, '#set-house-where');
        } catch (err) { save.disabled = false; if (!err.handled) toastError(err); }
      });
      parts.push(h('div', { class: 'form-grid' },
        h('div', { class: 'field' }, h('label', { for: 'set-house-where-home' }, 'At'), pick),
        h('div', { class: 'field' }, h('label', { for: 'set-house-where-from' }, 'From'), from),
        h('div', { class: 'field' }, h('label', { for: 'set-house-where-to' }, 'To'), to)),
      h('p', { class: 'hint' }, 'Days you have not set are at the main home. Up to 62 days at a time.'),
      h('div', { class: 'settings-actions' }, save));
    }
    clear(box).append(...parts);
  }

  // ---------------------------------------------------------------------------
  // The pantry of the home you are in (design note 68; js/engine/home_place.js)
  // ---------------------------------------------------------------------------
  const PLACE_SAYS = {
    denied: 'This device does not let the app use your location. You can still pick the home by hand.',
    rough: 'This device gives only a rough location. Turn on Precise Location for this app, then try again.',
    unknown: 'This device could not tell where it is. Try again in a moment.',
    old: 'Update the app to use this.',
  };
  // Next to the tick in Settings when it is on screen, else a toast.
  function placeProblem(key) {
    const box = $('#set-house-place-msg');
    if (!box) { toast(PLACE_SAYS[key], 'error'); return; }
    clear(box).append(h('p', { class: 'form-error' }, PLACE_SAYS[key]));
    if (key === 'denied' || key === 'rough') {
      box.append(h('div', { class: 'settings-actions' }, h('button', { class: 'btn secondary', type: 'button', onclick: () => KH.homePlace.phone('openSettings') }, 'Open this app\'s settings')));
    }
  }
  /** Turns it on, which asks for the location once, or off. Answers whether it is on. */
  async function byPlace(on) {
    const PL = KH.homePlace;
    if (!on) { PL.setOn(false); return false; }
    const got = await PL.phone('allow');
    if (!got.ok) { placeProblem('old'); return false; }
    if (got.permission !== 'allowed') { placeProblem('denied'); return false; }
    const box = $('#set-house-place-msg');
    if (box) clear(box);
    PL.setOn(true);
    return true;
  }
  function byPlaceBlock(body, homes) {
    if (!isDevice()) return h('p', { class: 'hint' }, 'The iPhone app can open the pantry of the home you are in. Turn that on in the app, in Settings → Household.');
    const cb = h('input', { type: 'checkbox', id: 'set-house-by-place', 'aria-describedby': 'set-house-by-place-hint' });
    cb.checked = KH.homePlace.on();
    cb.addEventListener('change', async () => { cb.disabled = true; cb.checked = await byPlace(cb.checked); cb.disabled = false; });
    const left = homes.filter((x) => x.lat == null).map((x) => x.name);
    return h('div', {}, h('p', {}, h('label', { class: 'check', for: 'set-house-by-place' }, cb, h('span', { class: 'check-text' }, 'Open the pantry of the home I am in'))),
      h('p', { class: 'hint', id: 'set-house-by-place-hint' }, `${left.length ? `When you are at ${new Intl.ListFormat('en-US', { type: 'disjunction' }).format(left)}, tap I am here now next to it, once for the whole household. ` : ''}Where you are stays on this device. Only the place of a home is saved, to about 100 meters, for the people in your household.`),
      h('div', { id: 'set-house-place-msg', role: 'status' }));
  }
  function placeButton(body, home) {
    const btn = h('button', { class: 'btn secondary', type: 'button', 'aria-label': `${home.lat != null ? 'Save its place again' : 'I am here now'}: ${home.name}` }, home.lat != null ? 'Save its place again' : 'I am here now');
    btn.addEventListener('click', async () => {
      btn.disabled = true;
      try {
        if (!(await byPlace(true))) return;
        const got = await KH.homePlace.phone('here');
        if (!got.ok) { placeProblem('unknown'); return; }
        if (got.accuracy > 500) { placeProblem('rough'); return; }
        await A.place(home.id, { lat: got.lat, lon: got.lon });
        toast(`The place of ${home.name} is saved`, 'ok');
        await render(body, '#set-house-homes-h');
      } catch (err) { if (!err.handled) toastError(err); } finally { btn.disabled = false; }
    });
    return btn;
  }

  // Straight to one part of the section, from the pantry. Settings draws the section itself, so wait until the part is there.
  function open(sel = '#set-household-body') {
    KH.router.show('settings');
    const until = Date.now() + 8000;
    const look = () => {
      const el = $(sel) || (Date.now() > until ? $('#set-household') : null);
      if (state.view !== 'settings') return;
      if (!el || el.closest('[hidden]')) { if (Date.now() < until) setTimeout(look, 100); return; }
      el.scrollIntoView({ block: 'start' });
      if (el.hasAttribute('tabindex')) el.focus({ preventScroll: true });
    };
    setTimeout(look, 150);
  }
  /** Settings has something to say about a household here. */
  async function available() {
    if (demo()) return false;
    if (isDevice()) return true;
    try { await A.get(); return true; } catch (e) { return false; }
  }

  KH.household = { render, loadInvites, open, available, byPlace };
})();
