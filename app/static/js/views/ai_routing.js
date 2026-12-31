/* Kidney Diet Log — which AI each feature uses (KH.aiRouting; ARCHITECTURE.md "Privacy tiers", docs/ai.md
   "Which AI does each feature use?").

   * Server administration → AI providers: the table "Which AI does each feature use?" (photos, meal ideas, describe a meal,
     Ask: local, cloud or off; photos, meal ideas and describe a meal can also be "Local, then cloud": the cloud AI is asked
     only if the local AI is down or its answer fails the app's checks; lab report photos: local or off only, because a report shows a name
     and a date of birth that cannot be removed from an image), the shared provider that is the local AI and the one that is
     the cloud AI, and a warning for every feature that sends something to the cloud. Saved with PUT /api/admin/ai-routing
     (through KH.ai.api), which refuses a local AI that is not on a private address and "Local, then cloud" for Ask and lab
     report photos. When the environment defines the cloud AI (AI_CLOUD_PROVIDER, `env_cloud`), that choice is fixed and says so.
   * Settings → AI (a person): one line per feature saying where it runs ("Runs on your local AI (host)"), ending "You chose this."
     where the person chose the server's local or cloud AI themselves (design note 32; the choice itself is drawn by js/views/ai.js).

   Rules: everything the server sends is drawn with textContent (the h() helper); no inline scripts or handlers;
   nothing here sends health data anywhere, it only edits the admin's routing and reads the person's status. */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, clear, toast } = KH;

  const ROUTE_TEXT = { local: 'Local', cloud: 'Cloud', off: 'Off', any: 'As before', local_then_cloud: 'Local, then cloud' };
  const FALLBACK = 'local_then_cloud';
  // The one rule for "Local, then cloud" (the same words as the server's consent sheet and docs/ai.md).
  const FALLBACK_RULE = 'The cloud AI is asked only if the local AI cannot be reached, takes too long or has an error, or if its answer '
    + 'fails the app\'s checks. It is not asked when the local AI is over its limit or declines the question.';
  let seq = 0;
  const uid = (p) => `${p}-${++seq}`;
  const api = () => KH.ai.api;

  function note(kind, ...children) { return h('div', { class: `settings-note ${kind}`, role: 'note' }, ...children); }

  // The sentence an admin reads when a feature goes (or stays) outside the network.
  function warningFor(feature, route, cloud, hasLocal = true) {
    if (route === 'cloud') {
      return `${feature.label}: this sends ${feature.sends} to ${cloud ? cloud.host : 'the cloud AI you choose below'}, outside your network.`;
    }
    if (route === 'any') {
      return `${feature.label}: as before, this goes to whichever shared provider each person chose, which may be a cloud AI outside your network.`;
    }
    if (route === FALLBACK && cloud && hasLocal) { // with no cloud AI chosen it behaves as local, with no local AI it is off: nothing leaves the network
      return `${feature.label}: local first. If the local AI is down or its answer fails the app's checks, this sends ${feature.sends} to ${cloud.host}, `
        + 'outside your network, for people who agreed to that.';
    }
    return null;
  }

  // Settings → AI (a person): where each feature runs.
  function personLines(routing) {
    if (!routing || !Array.isArray(routing.features)) return null;
    const list = h('ul', { class: 'ai-routing-lines' });
    for (const f of routing.features) {
      const li = h('li', {}, h('b', {}, `${f.label}: `), f.text);
      const fb = f.fallback;
      if (fb && fb.request && !fb.given && KH.ai && typeof KH.ai.askConsent === 'function') { // local, then cloud: the person can agree to the cloud AI later
        const host = fb.runs_on.host;
        const line = h('span', { class: 'hint ai-fallback-line' }, ` You have not agreed to send this to ${host}, so the cloud AI is never asked.`);
        const agree = h('button', { class: 'btn secondary', type: 'button' }, `Allow the cloud AI (${host}) as the fallback`);
        agree.addEventListener('click', async () => {
          try {
            if (!(await KH.ai.askConsent(fb.request, null, agree))) return;
            fb.given = true;
            agree.hidden = true;
            clear(line).append(` Agreed: if the local AI is down or its answer fails the app's checks, ${host} is asked.`);
          } catch (e) { if (!e.handled && !e.cancelled && KH.toastError) KH.toastError(e); }
        });
        li.append(line, ' ', agree);
      }
      list.append(li);
    }
    return h('div', { class: 'ai-routing-person' },
      h('h3', { class: 'settings-subtitle' }, 'Where each AI feature runs'),
      list,
      routing.features.some((f) => f.chosen) // design note 32: the person chose the server's local or cloud AI for a feature
        ? h('p', { class: 'hint' }, 'Your admin decides this, except for the features where you chose an AI below. A feature your admin switched off is off for everyone.')
        : routing.mode === 'routed'
        ? h('p', { class: 'hint' }, 'Your admin decides this. A feature that is switched off here is off for everyone, whatever provider they use.')
        : h('p', { class: 'hint' }, 'Your admin has not set up local and cloud routing, so the server uses the provider chosen above, as before.'));
  }

  // Server administration → AI providers: the routing table. `data` is GET /api/admin/ai-routing; `after` runs once a change is saved.
  function adminPart(data, after) {
    const wrap = h('div', { class: 'ai-routing', id: 'ai-routing' });
    wrap.append(h('h3', { class: 'settings-subtitle' }, 'Which AI does each feature use?'));
    wrap.append(h('p', { class: 'hint' },
      'A local AI runs on your own network (for example Ollama on a home computer): what a feature sends never leaves it. '
      + 'A cloud AI is a company\'s service outside your network. Check the AIs each feature may use. Uncheck both to switch it off. '
      + 'Lab report photos can only be local or off: a report shows your name and date of birth, which cannot be removed from a photo.'));
    if (data.as_before) {
      wrap.append(note('caution', h('p', {},
        'Routing is not set up yet, so a feature marked "As before" uses the shared provider each person chose, as it did before this table existed. '
        + 'Choose a row below to pin it. On a new server every feature starts on local and stays off until a local AI is chosen.')));
    }
    if (!data.writable) {
      wrap.append(note('caution', h('p', {}, 'Sign-in is off on this server (AUTH_MODE=none), so routing can be set only with the environment variables AI_ROUTE_PHOTOS, AI_ROUTE_MEAL_IDEAS, AI_ROUTE_DESCRIBE, AI_ROUTE_CHAT, AI_ROUTE_LABS, AI_PROVIDER_ROLE and AI_CLOUD_PROVIDER (docs/ai.md).')));
    }

    // Owner, 2026-12-20: "allow both cloud and or local not just one and not sure what auto is doing there". Each feature ticks the
    // AIs it may use (ai.route_allow). With both ticked, "Auto uses" is what it uses for people who have not picked an AI themselves
    // (the route). Lab report photos have only Local: on or off.
    const state = {}; // feature → { local, cloud, auto } as on screen now
    const boxes = {}; // feature → { local, cloud, auto } inputs
    const routeOf = (f) => {
      const st = state[f.feature];
      if (st.local && st.cloud) return st.auto;
      return st.local ? 'local' : st.cloud ? 'cloud' : 'off';
    };
    const allowOf = (f) => {
      const st = state[f.feature];
      return st.local && st.cloud ? 'both' : st.local ? 'local' : st.cloud ? 'cloud' : null; // none ticked: off, the ticks stay as they were
    };
    const startAllow = (f) => { const m = f.may_use || ['local', 'cloud']; return m.length === 2 ? 'both' : m[0]; };
    const isLabs = (f) => f.feature === 'labs' || (!!f.allowed && !f.allowed.includes('cloud')); // lab report photos: local or off
    // Rows the server's own settings file fixes cannot be changed here: say so once, by name, and offer no button that does nothing.
    const fixed = data.features.filter((f) => f.locked_by_env);
    const allFixed = data.features.every((f) => f.locked_by_env || isLabs(f));
    if (fixed.length) {
      wrap.append(note('caution', h('p', {}, allFixed ? 'These choices are fixed in your server\'s settings file, so they cannot be changed here. '
        : 'Some of these choices are fixed in your server\'s settings file and cannot be changed here. ',
      `To change them on this page, take these lines out of that file and restart the server: ${fixed.map((f) => f.locked_by_env).join(', ')}.`)));
    }
    const table = h('table', { class: 'ai-routing-table' });
    table.append(h('caption', { class: 'sr-only' }, 'Which AI does each feature use?'));
    table.append(h('thead', {}, h('tr', {}, ...['Feature', 'Local AI', 'Cloud AI', 'Auto uses'].map((t) => h('th', { scope: 'col' }, t)))));
    const body = h('tbody');
    const autoWord = (route) => ROUTE_TEXT[route] || route;
    function drawAuto(f) {
      const cell = boxes[f.feature].autoCell;
      clear(cell);
      const st = state[f.feature];
      if (!(st.local && st.cloud)) { cell.append(h('span', { class: 'ai-route-auto' }, autoWord(routeOf(f)))); return; }
      const sel = h('select', { 'aria-label': `${f.label}: Auto uses` });
      const offered = ['local', 'cloud', ...((f.allowed || []).includes(FALLBACK) ? [FALLBACK] : []), ...(f.route === 'any' ? ['any'] : [])];
      if (!offered.includes(st.auto)) st.auto = 'local';
      for (const r of offered) sel.append(h('option', { value: r, selected: st.auto === r }, autoWord(r)));
      sel.disabled = !data.writable || !!f.locked_by_env;
      sel.addEventListener('change', () => { st.auto = sel.value; refresh(); });
      boxes[f.feature].auto = sel;
      cell.append(sel);
    }
    for (const f of data.features) {
      const may = f.may_use || ['local', 'cloud'];
      const on = f.route !== 'off';
      state[f.feature] = { local: on && may.includes('local'), cloud: on && !isLabs(f) && may.includes('cloud'),
        auto: ['local', 'cloud', 'off'].includes(f.route) ? 'local' : f.route };
      if (on && f.route === 'cloud' && !may.includes('cloud')) state[f.feature].cloud = true; // stored before the ticks existed
      boxes[f.feature] = { autoCell: h('td', { class: 'ai-route-uses' }) };
      const row = h('tr', {}, h('th', { scope: 'row' }, f.label,
        isLabs(f) ? h('span', { class: 'hint ai-route-lock' }, 'Local or off, never sent to a cloud AI') : null,
        f.locked_by_env && !allFixed ? h('span', { class: 'hint ai-route-lock' }, 'Fixed in the server\'s settings file') : null));
      for (const role of ['local', 'cloud']) {
        if (role === 'cloud' && isLabs(f)) {
          row.append(h('td', { class: 'ai-route-na' }, h('span', { 'aria-hidden': 'true' }, '–'), h('span', { class: 'sr-only' }, `${f.label}: never the cloud AI`)));
          continue;
        }
        const input = h('input', { type: 'checkbox', checked: state[f.feature][role], 'aria-label': `${f.label}: ${role === 'local' ? 'Local AI' : 'Cloud AI'}` });
        input.disabled = !data.writable || !!f.locked_by_env;
        input.addEventListener('change', () => { state[f.feature][role] = !!input.checked; drawAuto(f); refresh(); });
        boxes[f.feature][role] = input;
        row.append(h('td', {}, input));
      }
      row.append(boxes[f.feature].autoCell);
      drawAuto(f);
      body.append(row);
    }
    table.append(body);
    // Every feature at once (owner, 2026-12-14). It only changes the table; nothing is saved until Save. Lab report photos and rows
    // the server's environment sets are left alone.
    if (data.writable && !allFixed) {
      const all = h('div', { class: 'settings-actions ai-route-all', role: 'group', 'aria-label': 'Set every feature at once' });
      const said = h('div', { class: 'hint ai-route-all-said', role: 'status', 'aria-live': 'polite' });
      const setAll = (local, cloud, word) => {
        let left = 0;
        for (const f of data.features) {
          if (isLabs(f)) continue;
          const b = boxes[f.feature];
          if (!b.local || b.local.disabled) { left += 1; continue; }
          Object.assign(state[f.feature], { local, cloud });
          if (local && cloud && (f.allowed || []).includes(FALLBACK)) state[f.feature].auto = FALLBACK; // both means both are used, on every screen
          b.local.checked = local;
          b.cloud.checked = cloud;
          drawAuto(f);
        }
        refresh();
        said.textContent = `Every feature may use ${word} now${left ? `, except ${left} that the server sets` : ''}. `
          + 'Lab report photos stay as they are. Nothing is saved until you press Save.';
      };
      for (const [local, cloud, text, word] of [[true, false, 'Local only', 'the local AI only'], [true, true, 'Local and cloud', 'both AIs'],
        [false, true, 'Cloud only', 'the cloud AI only']]) {
        const b = h('button', { class: 'btn secondary', type: 'button', 'data-route-all': text }, text);
        b.addEventListener('click', () => setAll(local, cloud, word));
        all.append(b);
      }
      wrap.append(h('p', { class: 'ai-route-all-h' }, h('b', {}, 'All features:')), all, said);
    }
    wrap.append(table);
    const how = h('details', { class: 'ai-route-how' }, h('summary', {}, 'How this works'));
    wrap.append(how);
    how.append(h('p', { class: 'hint ai-route-rule' }, h('b', {}, 'Auto uses: '),
      'what a feature uses for people who have not picked an AI. Anyone can pick another checked AI in Settings → AI features, '
      + 'and is told what goes to the cloud before anything is sent. Uncheck Cloud AI to keep a feature off the cloud for everyone.'));
    if (data.features.some((f) => (f.allowed || []).includes(FALLBACK))) {
      how.append(h('p', { class: 'hint ai-route-rule' }, h('b', {}, 'Local, then cloud: '), FALLBACK_RULE,
        ' Only people who agreed to send that to the cloud host are affected. Ask moves to the cloud AI only when the local AI is'
        + ' down as a message starts. Lab report photos cannot use it.'));
    }
    // Roles: which shared provider is the local AI and which is the cloud AI.
    const roleSel = {};
    const roleBox = h('div', { class: 'form-grid' });
    for (const role of ['local', 'cloud']) {
      const sel = h('select', { id: uid(`ai-role-${role}`) });
      sel.append(h('option', { value: '0' }, 'None'));
      for (const p of data.providers) {
        if (role === 'local' && !p.private) continue; // only a provider on the private network can be the local AI
        if (p.role && p.role !== role) continue; // already holds the other role
        sel.append(h('option', { value: String(p.id), selected: data.roles[role] && data.roles[role].id === p.id }, `${p.model ? `${p.model} · ` : ''}${p.label} (${p.host})`)); // the model tells two providers behind one proxy apart
      }
      const fromCloudVar = role === 'cloud' && !!data.env_cloud; // AI_CLOUD_PROVIDER is always the cloud AI
      const fixed = data.env_role === role || fromCloudVar;
      sel.disabled = !data.writable || fixed;
      sel.addEventListener('change', refresh);
      roleSel[role] = sel;
      roleBox.append(h('div', { class: 'field' },
        h('label', { for: sel.id }, role === 'local' ? 'The local AI' : 'The cloud AI'), sel,
        h('span', { class: 'hint' }, role === 'local'
          ? (fixed ? 'The server\'s own provider (AI_PROVIDER_ROLE=local).'
            : 'Only a provider on your own network can be chosen: its host and port must be listed in AI_PRIVATE_HOSTS (a name must be listed by name).')
          : (fromCloudVar ? 'The server\'s own cloud provider (AI_CLOUD_PROVIDER). Set it in the environment.'
            : fixed ? 'The server\'s own provider (AI_PROVIDER_ROLE=cloud).'
              : 'A company\'s service outside your network. What a feature sends there leaves your network.'))));
    }
    wrap.append(roleBox);
    if (!data.providers.some((p) => p.private)) {
      wrap.append(h('p', { class: 'hint' }, 'No shared provider is on a private address yet. Add your local AI below (Add a shared provider) after listing its host and port in AI_PRIVATE_HOSTS.'));
    }

    const warnings = h('div', { class: 'ai-routing-warnings', 'aria-live': 'polite' });
    wrap.append(warnings);
    const err = h('div', { class: 'form-error', role: 'alert' });
    const msg = h('p', { class: 'status-msg', role: 'status', 'aria-live': 'polite' });
    const save = h('button', { class: 'btn primary', type: 'button' }, 'Save routing');
    save.disabled = !data.writable;

    function cloudProvider() {
      const id = Number(roleSel.cloud.value);
      return data.providers.find((p) => p.id === id) || null;
    }
    function refresh() {
      // A feature pinned to cloud with no cloud AI chosen yet: if one provider is left over, offer it (visibly) rather than leave the feature off.
      if (data.features.some((f) => ['cloud', FALLBACK].includes(routeOf(f))) && roleSel.cloud.value === '0') {
        const free = data.providers.filter((p) => !p.role || p.role === 'cloud').filter((p) => Number(roleSel.local.value) !== p.id);
        if (free.length === 1) roleSel.cloud.value = String(free[0].id);
      }
      clear(warnings);
      const cloud = cloudProvider();
      for (const f of data.features) {
        const route = routeOf(f);
        const text = warningFor(f, route, cloud, roleSel.local.value !== '0');
        if (text) warnings.append(note('caution', h('p', {}, text)));
        else if (route === 'local' && roleSel.local.value === '0') {
          warnings.append(h('p', { class: 'hint' }, `${f.label}: local, but no local AI is chosen, so it is off until you choose one.`));
        } else if (route === 'cloud' && !cloud) {
          warnings.append(h('p', { class: 'hint' }, `${f.label}: cloud, but no cloud AI is chosen, so it is off until you choose one.`));
        }
        if (route === FALLBACK && roleSel.local.value === '0') { // both roles must be held: with no local AI it is off, with no cloud AI it is local
          warnings.append(h('p', { class: 'hint' }, `${f.label}: local, then cloud, but no local AI is chosen, so it is off until you choose one.`));
        } else if (route === FALLBACK && !cloud) {
          warnings.append(h('p', { class: 'hint' }, `${f.label}: local, then cloud, but no cloud AI is chosen, so it works as local: the cloud AI is never asked.`));
        }
      }
    }

    save.addEventListener('click', async () => {
      clear(err);
      msg.textContent = '';
      const body = {};
      const allow = {};
      for (const f of data.features) {
        if (routeOf(f) !== f.route) body[f.feature] = routeOf(f);
        const a = allowOf(f);
        if (!isLabs(f) && a && a !== startAllow(f)) allow[f.feature] = a;
      }
      if (Object.keys(allow).length) body.allow = allow;
      for (const role of ['local', 'cloud']) {
        if (roleSel[role].disabled) continue;
        const now = Number(roleSel[role].value);
        const before = data.roles[role] ? data.roles[role].id : 0;
        if (now !== before) body[`${role}_provider`] = now;
      }
      if (!Object.keys(body).length) { msg.textContent = 'Nothing changed.'; return; }
      save.disabled = true;
      try {
        await api().setRouting(body);
        KH.ai.forget();
        toast('Routing saved', 'ok');
        if (typeof after === 'function') after();
      } catch (e) {
        if (!e.handled && !e.cancelled) err.append(h('p', {}, e.detail || e.message || 'Something went wrong'));
      } finally { if (document.contains(save)) save.disabled = !data.writable; }
    });
    wrap.append(err, msg, h('div', { class: 'settings-actions' }, save));
    refresh();
    return wrap;
  }

  KH.aiRouting = { adminPart, personLines };
})();
