/* Kidney Diet Log — Settings → Household: share one pantry and your batches with the people you live with (design note 44 §2.1;
   app/household.py).

   * KH.household.render(body) fills the Settings section and answers whether it should show: false when the server has no
     accounts (GET /api/household answers 404), in the demo and in the iPhone app (a household lives on the server).
   * Not in one: make a household, or join one with a code from an owner. Both can move your own pantry and batches in.
   * In one: who is in it, a code to invite someone (shown once), codes still waiting, and Leave. An owner can rename it, make
     someone an owner and take someone out.
   * Homes (design note 47; app/homes.py): the places the household cooks in, each with its own pantry, and which home the
     household is at on which days. An owner adds, renames, moves and removes homes; anyone in it sets the days.
   * Kitchen Wall (design note 44 §3; app/kitchen.py): the household's wall tokens. An owner makes one (shown once) or removes one,
     while the admin has kitchen.enabled on. Everyone in the household sees the list.
   * Each person's food log, profile, labs and own foods are never shared. The words say so where it matters.

   All text goes in with h() children (textContent), never as HTML. */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, $, clear, request, toast, toastError, confirm } = KH;
  const { MOCK } = KH.flags;

  const A = {
    get: () => request('GET', '/api/household', undefined, { noQueue: true }),
    make: (body) => request('POST', '/api/household', body, { noQueue: true }),
    rename: (body) => request('PUT', '/api/household', body, { noQueue: true }),
    invite: () => request('POST', '/api/household/invites', undefined, { noQueue: true }),
    cancel: (id) => request('DELETE', `/api/household/invites/${encodeURIComponent(id)}`, undefined, { noQueue: true }),
    join: (body) => request('POST', '/api/household/join', body, { noQueue: true }),
    leave: () => request('POST', '/api/household/leave', undefined, { noQueue: true }),
    role: (id, role) => request('PUT', `/api/household/members/${encodeURIComponent(id)}`, { role }, { noQueue: true }),
    remove: (id) => request('DELETE', `/api/household/members/${encodeURIComponent(id)}`, undefined, { noQueue: true }),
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

  function fmtWhen(iso) {
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? iso : d.toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' });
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

  let drawSeq = 0;
  async function render(body, focusSel = null) {
    if (MOCK || isDevice()) { clear(body); return false; }
    const ticket = ++drawSeq;
    let res;
    try { res = await A.get(); } catch (err) {
      if (ticket !== drawSeq) return true;
      if (err && err.status === 404) { clear(body); return false; }
      clear(body).append(h('p', { class: 'form-error' }, `Could not load this: ${(err && (err.detail || err.message)) || 'unknown error'}`));
      return true;
    }
    if (ticket !== drawSeq) return true;
    clear(body).append(h('p', {}, INTRO), ...(res.household ? inOne(body, res) : notInOne(body, res)));
    const homeBox = $('#set-house-homes', body);
    if (homeBox) await drawHomes(body, homeBox, res.household.role === 'owner', ticket);
    const wallBox = $('#set-house-kitchen', body);
    if (wallBox) await drawWalls(body, wallBox, res.household.role === 'owner', ticket);
    if (focusSel) { const el = $(focusSel, body); if (el) el.focus(); }
    return true;
  }

  // ---------------------------------------------------------------------------
  // Not in a household: make one or join one
  // ---------------------------------------------------------------------------
  function notInOne(body, res) {
    const name = h('input', { id: 'set-house-name', type: 'text', maxlength: 60, autocomplete: 'off', value: 'Home' });
    const moveNew = moveBox('set-house-move-new', res.mine);
    const make = h('button', { class: 'btn primary', type: 'button', id: 'set-house-make' }, 'Make a household');
    make.addEventListener('click', async () => {
      make.disabled = true;
      try {
        await A.make({ name: name.value.trim(), move_mine: moveNew.checked() });
        toast('Your household is ready. Make a code to invite someone.', 'ok');
        await render(body, '#set-house-invite');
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
        await render(body, '#set-house-leave');
      } catch (err) { if (!err.handled) toastError(err); } finally { join.disabled = false; }
    });

    return [
      h('h4', { class: 'settings-minor' }, 'Make a household'),
      h('div', { class: 'form-grid' }, h('div', { class: 'field' }, h('label', { for: 'set-house-name' }, 'Name'), name)),
      ...(moveNew.el ? [h('p', {}, moveNew.el)] : []),
      h('div', { class: 'settings-actions' }, make),
      h('h4', { class: 'settings-minor' }, 'Join a household'),
      h('div', { class: 'form-grid' }, h('div', { class: 'field' }, h('label', { for: 'set-house-code' }, 'Code'), code,
        h('span', { class: 'hint', id: 'set-house-code-hint' }, 'Ask an owner of the household for a code. It works once, for 2 days.'))),
      ...(moveJoin.el ? [h('p', {}, moveJoin.el)] : []),
      h('p', { class: 'hint' }, 'Anything you do not move stays yours and comes back if you leave.'),
      h('div', { class: 'settings-actions' }, join),
    ];
  }

  // ---------------------------------------------------------------------------
  // In a household
  // ---------------------------------------------------------------------------
  function inOne(body, res) {
    const hh = res.household;
    const owner = hh.role === 'owner';
    const parts = [h('p', { class: 'setting-status', id: 'set-house-status' }, h('span', { class: 'state-pill on' }, owner ? 'Owner' : 'Member'), ' ',
      `${hh.name}: ${countText(hh.members.length, 'person', 'people')}, ${countText(hh.pantry, 'pantry item', 'pantry items')}, ${countText(hh.batches, 'batch', 'batches')}.`)];

    if (owner) {
      const name = h('input', { id: 'set-house-rename', type: 'text', maxlength: 60, autocomplete: 'off', value: hh.name });
      const save = h('button', { class: 'btn secondary', type: 'button', id: 'set-house-rename-save' }, 'Rename');
      save.addEventListener('click', async () => {
        save.disabled = true;
        try { await A.rename({ name: name.value.trim() }); toast('Renamed', 'ok'); await render(body, '#set-house-rename'); } catch (err) { if (!err.handled) toastError(err); } finally { save.disabled = false; }
      });
      parts.push(h('div', { class: 'form-grid' }, h('div', { class: 'field' }, h('label', { for: 'set-house-rename' }, 'Name'), name)),
        h('div', { class: 'settings-actions' }, save));
    }

    parts.push(h('h4', { class: 'settings-minor', id: 'set-house-people-h' }, 'Who is in it'));
    const ul = h('ul', { class: 'list device-list', id: 'set-house-people', 'aria-labelledby': 'set-house-people-h' });
    for (const m of hh.members) {
      const actions = h('div', { class: 'token-actions' });
      if (owner && !m.you) {
        const other = m.role === 'owner' ? 'member' : 'owner';
        const roleBtn = h('button', { class: 'btn secondary', type: 'button', 'aria-label': `Make ${m.name} ${other === 'owner' ? 'an owner' : 'a member'}` },
          other === 'owner' ? 'Make owner' : 'Make member');
        roleBtn.addEventListener('click', async () => {
          roleBtn.disabled = true;
          try { await A.role(m.user_id, other); await render(body, '#set-house-people'); } catch (err) { roleBtn.disabled = false; if (!err.handled) toastError(err); }
        });
        const out = h('button', { class: 'btn secondary', type: 'button', 'aria-label': `Take ${m.name} out of the household` }, 'Take out');
        out.addEventListener('click', () => confirm.inline(actions, out, {
          message: `Take ${m.name} out of ${hh.name}? What they added stays in the pantry. Their own food log is not changed.`,
          confirmText: 'Take out',
          onConfirm: async () => { await A.remove(m.user_id); toast(`${m.name} is no longer in ${hh.name}`, 'ok'); await render(body, '#set-house-people'); return true; },
        }));
        actions.append(roleBtn, out);
      }
      ul.append(h('li', { class: 'device' }, h('div', { class: 'device-main' }, h('span', { class: 'row-title' }, m.you ? `${m.name} (you)` : m.name),
        h('span', { class: 'row-sub' }, m.role === 'owner' ? 'Owner' : 'Member')), actions));
    }
    parts.push(ul);

    if (owner) {
      const shown = h('div', { id: 'set-house-code-shown', 'aria-live': 'polite' });
      const invite = h('button', { class: 'btn primary', type: 'button', id: 'set-house-invite' }, 'Make a code to invite someone');
      invite.addEventListener('click', async () => {
        invite.disabled = true;
        try {
          const made = await A.invite();
          await render(body);
          const box = $('#set-house-code-shown', body);
          if (box) {
            clear(box).append(h('p', {}, 'Give this code to the person you want to add. They type it in Settings → Household, signed in to their own account on this server. It works once, until ',
              fmtWhen(made.expires_at), '. It is not shown again.'),
            h('p', { class: 'setting-status' }, h('code', { id: 'set-house-code-value', tabindex: '0' }, made.code)));
            $('#set-house-code-value', box).focus();
          }
        } catch (err) { if (!err.handled) toastError(err); } finally { invite.disabled = false; }
      });
      parts.push(h('h4', { class: 'settings-minor' }, 'Invite someone'), h('p', { class: 'hint' }, 'They need an account on this server.'),
        h('div', { class: 'settings-actions' }, invite), shown);
      if (hh.invites.length) {
        parts.push(h('h4', { class: 'settings-minor', id: 'set-house-codes-h' }, 'Codes nobody has used yet'));
        const codes = h('ul', { class: 'list device-list', id: 'set-house-codes', 'aria-labelledby': 'set-house-codes-h' });
        for (const inv of hh.invites) {
          const cancel = h('button', { class: 'btn secondary', type: 'button', 'aria-label': `Cancel the code made ${fmtWhen(inv.created_at)}` }, 'Cancel');
          cancel.addEventListener('click', () => confirm.inline(cancel.parentElement, cancel, { // every remove asks first (owner, 2026-12-19)
            message: 'Cancel this code? Nobody can join with it after that.',
            confirmText: 'Cancel the code', cancelText: 'Keep it',
            onConfirm: async () => { await A.cancel(inv.id); toast('Code cancelled', 'ok'); await render(body, '#set-house-invite'); return true; },
          }));
          codes.append(h('li', { class: 'device' }, h('div', { class: 'device-main' }, h('span', { class: 'row-title' }, `Made ${fmtWhen(inv.created_at)}`),
            h('span', { class: 'row-sub' }, `Works until ${fmtWhen(inv.expires_at)}`)), h('div', { class: 'token-actions' }, cancel)));
        }
        parts.push(codes);
      }
    }

    parts.push(h('div', { id: 'set-house-homes' }), h('div', { id: 'set-house-kitchen' }));

    const actions = h('div', { class: 'settings-actions' });
    const leave = h('button', { class: 'btn secondary', type: 'button', id: 'set-house-leave' }, 'Leave the household');
    leave.addEventListener('click', () => confirm.inline(actions, leave, {
      message: hh.members.length > 1
        ? `Leave ${hh.name}? What you added stays in its pantry. You get back your own pantry items that you did not move in.`
        : `Leave ${hh.name}? You are the only one in it, so it ends and its pantry and batches become yours.`,
      confirmText: 'Leave',
      onConfirm: async () => { await A.leave(); toast(`You left ${hh.name}`, 'ok'); await render(body, '#set-house-make'); return true; },
    }));
    actions.append(leave);
    parts.push(h('h4', { class: 'settings-minor' }, 'Leave'), actions);
    return parts;
  }

  // ---------------------------------------------------------------------------
  // Kitchen Wall: the household's wall tokens
  // ---------------------------------------------------------------------------
  async function drawWalls(body, box, owner, ticket) {
    let res;
    try { res = await A.walls(); } catch (err) { if (ticket === drawSeq) clear(box); return; }
    if (ticket !== drawSeq) return;
    if (!res.enabled && !res.tokens.length) {
      clear(box);
      if (owner) box.append(h('h4', { class: 'settings-minor' }, 'Kitchen Wall'),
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
        if (owner && !t.from_server) {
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
    if (owner && res.enabled) {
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

  async function drawHomes(body, box, owner, ticket) {
    const today = new Date();
    let res, days;
    try { [res, days] = await Promise.all([A.homes(), A.days(isoDay(today), isoDay(addDays(today, 13)))]); } catch (err) { if (ticket === drawSeq) clear(box); return; }
    if (ticket !== drawSeq) return;
    const names = new Map(res.homes.map((x) => [x.id, x.name]));
    const parts = [h('h4', { class: 'settings-minor', id: 'set-house-homes-h' }, 'Homes'),
      h('p', {}, 'Cook in more than one place, such as a house and a lake cabin? Each home has its own pantry. Say where you are on which days, and cooking a planned meal takes food from that home.')];
    const ul = h('ul', { class: 'list device-list', id: 'set-house-home-list', 'aria-labelledby': 'set-house-homes-h' });
    res.homes.forEach((home, i) => {
      const actions = h('div', { class: 'token-actions' });
      if (owner) {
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
      }
      const sub = `${home.main ? 'Main home. ' : ''}${countText(home.pantry, 'pantry item', 'pantry items')}${home.id === res.today ? '. You are here today.' : '.'}`;
      ul.append(h('li', { class: 'device' }, h('div', { class: 'device-main' }, h('span', { class: 'row-title' }, home.name), h('span', { class: 'row-sub' }, sub)), actions));
    });
    parts.push(ul);
    if (owner && res.homes.length < 10) {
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

  KH.household = { render };
})();
