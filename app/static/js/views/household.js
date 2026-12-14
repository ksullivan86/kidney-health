/* Kidney Diet Log — Settings → Household: share one pantry and your batches with the people you live with (design note 44 §2.1;
   app/household.py).

   * KH.household.render(body) fills the Settings section and answers whether it should show: false when the server has no
     accounts (GET /api/household answers 404), in the demo and in the iPhone app (a household lives on the server).
   * Not in one: make a household, or join one with a code from an owner. Both can move your own pantry and batches in.
   * In one: who is in it, a code to invite someone (shown once), codes still waiting, and Leave. An owner can rename it, make
     someone an owner and take someone out.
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
          cancel.addEventListener('click', async () => {
            cancel.disabled = true;
            try { await A.cancel(inv.id); toast('Code cancelled', 'ok'); await render(body, '#set-house-invite'); } catch (err) { cancel.disabled = false; if (!err.handled) toastError(err); }
          });
          codes.append(h('li', { class: 'device' }, h('div', { class: 'device-main' }, h('span', { class: 'row-title' }, `Made ${fmtWhen(inv.created_at)}`),
            h('span', { class: 'row-sub' }, `Works until ${fmtWhen(inv.expires_at)}`)), h('div', { class: 'token-actions' }, cancel)));
        }
        parts.push(codes);
      }
    }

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

  KH.household = { render };
})();
