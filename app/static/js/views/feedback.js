/* Kidney Diet Log — Report a problem or suggest something, the roadmap, and the admin's Test accounts and Feedback parts
   (design notes 26 and 51; app/feedback.py).

   * Everyone who is signed in sees the button in the header on every screen (js/views/auth.js shows it), and Settings has a
     chip for it at the top. The sheet asks "Something is wrong" (what they were trying to do, what happened, "this looked wrong
     or unsafe"; test accounts also get "was this screen useful") or "I have an idea" (a title and more about it). They
     can add up to ten saved screenshots, redrawn on the device first. The text goes first, then one screenshot at a time, and what
     failed can be sent again ("Send the rest"). Only that is sent, with the screen's name; the server
     adds the app version and the time. No numbers from the log are copied in. A screenshot is for the sender and the admins
     only: never on the roadmap, never on GitHub. Below the form: what they sent, with its status and the admin's note, and the
     roadmap ("Coming up"), where they can +1 what others asked for.
   * Server administration → Test accounts: the state of tester and tester-helper, why they could not be made (if so), and
     Reset test accounts. → Feedback: what people sent, filtered. Each has one main button: Send to GitHub, which shows
     the exact text before it goes, or Copy the report while GitHub is not set up. Save the screenshots puts them on this device, to
     hand to whoever fixes it, because they never go to GitHub. Then Mark done, and "Answer or change" for the status, a note, the
     title and the text. Export CSV and Delete done.

   Not in the demo or the preview (index.html loads this file with data-preview="omit"; js/views/settings.js leaves the
   admin parts out with ?mock=1): the demo has no accounts of its own. All text goes in with h() children (textContent). */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, $, clear, request, download, toast, toastError, confirm, sheets, state } = KH;

  // The name of each screen, as its tab or title says it.
  const SCREEN = { today: 'Today', add: 'Add', plan: 'Plan', kitchen: 'Kitchen', trends: 'Trends', ask: 'Ask AI', profile: 'Profile', labs: 'Lab results',
    visit: 'Visit prep', settings: 'Settings', admin: 'Server administration' };
  const USEFUL = { yes: 'Useful', somewhat: 'A little', no: 'Not useful' };
  const STATUS = { active: 'On', disabled: 'Off', locked: 'Locked', pending_setup: 'Not set up' };
  const ITEM_STATUS = { new: 'New', accepted: 'Accepted', declined: 'Not planned', done: 'Done' };
  const KIND = { bug: 'Problem', idea: 'Idea' };

  const A = {
    mine: () => request('GET', '/api/feedback'),
    send: (body) => request('POST', '/api/feedback', body),
    shot: (id, n, admin) => request('GET', `/api/${admin ? 'admin/' : ''}feedback/${encodeURIComponent(id)}/screenshots/${encodeURIComponent(n)}`),
    addShot: (id, jpeg) => request('POST', `/api/feedback/${encodeURIComponent(id)}/screenshots`, { screenshot: jpeg }, { noQueue: true }),
    removeShot: (id, n) => request('DELETE', `/api/feedback/${encodeURIComponent(id)}/screenshots/${encodeURIComponent(n)}`),
    roadmap: () => request('GET', '/api/feedback/roadmap'),
    vote: (id, on) => request(on ? 'POST' : 'DELETE', `/api/feedback/${encodeURIComponent(id)}/vote`),
    status: () => request('GET', '/api/admin/test-accounts'),
    reset: () => request('POST', '/api/admin/test-accounts/reset'),
    list: (f) => request('GET', `/api/admin/feedback?${listQuery(f)}`),
    change: (id, body) => request('PATCH', `/api/admin/feedback/${encodeURIComponent(id)}`, body),
    deleteDone: () => request('DELETE', '/api/admin/feedback/done'),
  };

  const screenName = () => SCREEN[state.view] || 'Other';
  const when = (iso) => { try { return new Date(iso).toLocaleString(); } catch (e) { return iso; } };
  const tester = () => !!(state.me && state.me.test_account);

  function itemBody(f) {
    return [
      f.kind === 'idea' && f.happened ? h('p', {}, f.happened) : null,
      f.kind !== 'idea' && f.trying ? h('p', {}, h('strong', {}, 'Trying to: '), f.trying) : null,
      f.kind !== 'idea' && f.happened ? h('p', {}, h('strong', {}, 'What happened: '), f.happened) : null,
    ];
  }

  // The screenshots of one item: one button shows them all, small, and a tap makes one large. The person who sent them can delete one.
  function shotsView(f, admin) {
    const shots = f.screenshots || [];
    if (!shots.length || !KH.mealPhoto) return null;
    const label = shots.length === 1 ? 'screenshot' : `${shots.length} screenshots`;
    const show = h('button', { class: 'btn secondary small', type: 'button', 'aria-expanded': 'false' }, `Show ${label}`);
    const grid = h('div', { class: 'feedback-shots', hidden: true });
    const picture = async (s, i) => {
      const name = shots.length > 1 ? `screenshot ${i + 1}` : 'screenshot';
      const got = await A.shot(f.id, s.id, admin);
      const img = h('img', { alt: `The ${name} sent with this`, src: KH.mealPhoto.url(got.jpeg) });
      img.addEventListener('load', () => URL.revokeObjectURL(img.src), { once: true });
      const big = h('button', { class: 'feedback-shot-open', type: 'button', 'aria-expanded': 'false', 'aria-label': `Make ${name} larger` }, img);
      const part = h('figure', { class: 'feedback-shot' }, big);
      big.addEventListener('click', () => {
        const on = part.classList.toggle('large');
        big.setAttribute('aria-expanded', String(on));
        big.setAttribute('aria-label', `Make ${name} ${on ? 'smaller' : 'larger'}`);
      });
      if (!admin) {
        const drop = h('button', { class: 'btn secondary small', type: 'button', 'aria-label': `Delete ${name}` }, 'Delete');
        const actions = h('div', { class: 'settings-actions' }, drop);
        drop.addEventListener('click', () => confirm.inline(actions, drop, {
          message: `Delete ${name}? What you wrote stays.`,
          onConfirm: async () => { await A.removeShot(f.id, s.id); renderMine(); return true; },
        }));
        part.append(actions);
      }
      return part;
    };
    show.addEventListener('click', async () => {
      if (!grid.childElementCount) {
        show.disabled = true;
        try { for (const [i, s] of shots.entries()) grid.append(await picture(s, i)); } catch (err) {
          clear(grid);
          if (!err.handled) toastError(err);
          return;
        } finally { show.disabled = false; }
      }
      grid.hidden = !grid.hidden;
      show.setAttribute('aria-expanded', String(!grid.hidden));
      show.textContent = `${grid.hidden ? 'Show' : 'Hide'} ${label}`;
    });
    return h('div', { class: 'feedback-sent-shots' }, h('div', { class: 'settings-actions' }, show), grid);
  }

  // One item the person sent: title (or kind), status, the admin's note.
  function mineView(f) {
    const head = `${f.title || KIND[f.kind] || 'Problem'} · ${ITEM_STATUS[f.status] || f.status}`;
    const sub = [`${f.screen} · ${when(f.created_at)}`, f.votes ? `${f.votes} +1` : null].filter(Boolean).join(' · ');
    return h('li', { class: 'feedback-item', 'data-status': f.status },
      h('span', { class: 'row-title' }, head),
      ...itemBody(f), shotsView(f, false),
      f.admin_note ? h('p', { class: 'feedback-note' }, h('strong', {}, 'Reply: '), f.admin_note) : null,
      h('span', { class: 'row-sub' }, sub));
  }

  // ---- Everyone: the sheet

  // Screenshots waiting to be sent: base64 JPEGs, prepared on this device. Text in them must stay readable, so they are larger than
  // a meal photo. The server takes at most 900,000 bytes each (app/feedback.py).
  const SHOT = { edge: 2000, maxBytes: 900000 };
  let maxShots = 0;
  let oneByOne = false; // the server takes a screenshot in a request of its own; an older one takes them with the text
  let sentId = null; // the text is sent and some screenshots are not: Send sends the rest
  let shots = [];
  let opened = 0; // which opening of the sheet, so a picture still being prepared does not land in the next report

  function renderShots() {
    const box = clear($('#feedback-shots'));
    $('#feedback-shots-field').hidden = !maxShots;
    $('#feedback-shot-add').hidden = shots.length >= maxShots || sentId != null;
    $('#feedback-shot-add').textContent = shots.length ? 'Add another screenshot' : 'Add screenshots';
    shots.forEach((jpeg, i) => {
      const img = h('img', { alt: `Screenshot ${i + 1}`, src: KH.mealPhoto.url(jpeg) });
      img.addEventListener('load', () => URL.revokeObjectURL(img.src), { once: true });
      box.append(h('figure', { class: 'feedback-shot' }, img,
        h('button', { class: 'btn secondary small', type: 'button', 'aria-label': `Remove screenshot ${i + 1}`,
          onclick: () => { shots.splice(i, 1); renderShots(); $('#feedback-shot-add').focus(); } }, 'Remove')));
    });
  }

  async function pickShots() {
    const pick = $('#feedback-shot-pick');
    const files = [...(pick.files || [])];
    pick.value = '';
    const err = clear($('#feedback-error'));
    const turn = opened;
    const send = $('#feedback-send');
    send.disabled = true;
    try {
      for (const file of files.slice(0, maxShots - shots.length)) {
        const jpeg = await KH.mealPhoto.prepare(file, SHOT);
        if (turn !== opened) return;
        shots.push(jpeg);
      }
      if (shots.length >= maxShots && files.length > maxShots) err.append(h('p', {}, `You can add ${maxShots} screenshots.`));
    } catch (ex) {
      if (turn === opened) err.append(h('p', {}, ex.message || 'This picture could not be opened.'));
    } finally {
      if (turn === opened) { send.disabled = false; renderShots(); }
    }
  }

  async function renderMine() {
    const box = clear($('#feedback-mine'));
    let res;
    try { res = await A.mine(); } catch (err) { box.append(h('p', { class: 'hint' }, 'What you sent could not be loaded.')); return; }
    oneByOne = !!res.max_screenshots_total;
    maxShots = KH.mealPhoto ? res.max_screenshots_total || res.max_screenshots || 0 : 0; // a server from before screenshots does not say it
    renderShots();
    if (!res.feedback.length) { box.append(h('p', { class: 'hint' }, 'Nothing yet.')); return; }
    box.append(h('ul', { class: 'feedback-list' }, res.feedback.slice(0, 20).map(mineView)));
  }

  async function renderRoadmap() {
    const box = clear($('#feedback-roadmap'));
    let res;
    try { res = await A.roadmap(); } catch (err) { box.append(h('p', { class: 'hint' }, 'The list could not be loaded.')); return; }
    if (!res.items.length) { box.append(h('p', { class: 'hint' }, 'Nothing yet.')); return; }
    box.append(h('ul', { class: 'feedback-list feedback-roadmap' }, res.items.map((it) => {
      const count = h('span', { class: 'row-sub' }, `${it.votes} +1 · ${ITEM_STATUS[it.status]}${it.mine ? ' · yours' : ''}`);
      const li = h('li', { class: 'feedback-item', 'data-status': it.status }, h('span', { class: 'row-title' }, it.title), count);
      if (it.status === 'accepted' && !it.mine) {
        const btn = h('button', { class: `btn ${it.voted ? 'primary' : 'secondary'} small`, type: 'button', 'aria-pressed': String(it.voted) },
          it.voted ? '+1 given' : '+1');
        btn.addEventListener('click', async () => {
          btn.disabled = true;
          try { await A.vote(it.id, !it.voted); renderRoadmap(); } catch (err) { btn.disabled = false; if (!err.handled) toastError(err); }
        });
        li.append(h('div', { class: 'settings-actions' }, btn));
      }
      return li;
    })));
  }

  function kindNow() {
    return ((($('#sheet-feedback') || document).querySelector('input[name="fkind"]:checked')) || {}).value || 'bug';
  }
  function showKind() {
    const idea = kindNow() === 'idea';
    $('#feedback-bug').hidden = idea;
    $('#feedback-idea').hidden = !idea;
  }

  // Once the text is sent, only the screenshots that failed are left to send.
  function setSent(id) {
    sentId = id;
    $('#feedback-send').textContent = id == null ? 'Send' : 'Send the rest';
    for (const el of $('#sheet-feedback').querySelectorAll('textarea, #feedback-title, input[type="radio"], #feedback-unsafe')) el.disabled = id != null;
  }

  function open(trigger, { kind = 'bug' } = {}) {
    const dlg = $('#sheet-feedback');
    if (!dlg || !state.me) return;
    const screen = trigger && trigger.dataset && trigger.dataset.screen ? trigger.dataset.screen : screenName();
    dlg.dataset.screen = screen;
    $('#feedback-screen').textContent = `About the ${screen} screen.`;
    $(`#fkind-${kind === 'idea' ? 'idea' : 'bug'}`).checked = true;
    showKind();
    const trying = $('#feedback-trying');
    trying.value = `${screen}: `;
    $('#feedback-happened').value = '';
    $('#feedback-title').value = '';
    $('#feedback-details').value = '';
    $('#feedback-useful-field').hidden = !tester();
    for (const r of dlg.querySelectorAll('input[name="fuseful"]')) r.checked = false;
    $('#feedback-unsafe').checked = false;
    clear($('#feedback-error'));
    $('#feedback-send').disabled = false;
    opened += 1;
    shots = [];
    setSent(null);
    renderShots();
    const first = kind === 'idea' ? $('#feedback-title') : trying;
    sheets.open(dlg, trigger, first);
    if (kind !== 'idea') setTimeout(() => { try { trying.setSelectionRange(trying.value.length, trying.value.length); } catch (e) { /* ignore */ } }, 40);
    renderMine();
    renderRoadmap();
  }

  async function send(e) {
    e.preventDefault();
    const dlg = $('#sheet-feedback');
    const btn = $('#feedback-send');
    if (btn.disabled) return;
    const err = clear($('#feedback-error'));
    const screen = dlg.dataset.screen || screenName();
    let body;
    if (sentId != null) body = null; // only screenshots are left
    else if (kindNow() === 'idea') {
      const title = $('#feedback-title').value.trim();
      if (!title) { err.append(h('p', {}, 'Give your idea a short title.')); $('#feedback-title').focus(); return; }
      body = { screen, kind: 'idea', title, details: $('#feedback-details').value.trim() };
    } else {
      let trying = $('#feedback-trying').value.trim();
      if (trying === `${screen}:`) trying = ''; // only the screen's name: nothing was typed
      const happened = $('#feedback-happened').value.trim();
      if (!trying && !happened) { err.append(h('p', {}, 'Say what you were trying to do or what happened.')); $('#feedback-happened').focus(); return; }
      const useful = tester() ? ((dlg.querySelector('input[name="fuseful"]:checked') || {}).value || null) : null;
      body = { screen, kind: 'bug', trying, happened, useful, unsafe: $('#feedback-unsafe').checked };
    }
    if (shots.length && !oneByOne) body.screenshots = shots.slice();
    const turn = opened;
    const here = () => turn === opened && dlg.open; // closed meanwhile: it goes on sending, and says how it went at the bottom of the screen
    let id = sentId;
    const left = oneByOne ? shots : []; // this report's own list: opening the sheet again starts another
    btn.disabled = true;
    btn.textContent = 'Sending…';
    try {
      if (id == null) {
        const item = await A.send(body);
        id = item.id;
        if (turn === opened && left.length) setSent(id);
      }
      const total = left.length;
      while (left.length) {
        if (turn === opened) btn.textContent = `Sending screenshot ${total - left.length + 1} of ${total}…`;
        await A.addShot(id, left[0]);
        left.shift();
      }
      if (turn === opened) { setSent(null); dlg.close(); }
      toast('Thank you. It was sent.', 'ok');
    } catch (ex) {
      const why = ex.detail || ex.message || 'Try again.';
      const said = id == null ? (ex.detail || ex.message || 'It was not sent. Try again.')
        : `Your report was sent, but ${left.length === 1 ? 'a screenshot was' : `${left.length} screenshots were`} not. ${why}`;
      if (!here()) toast(said, 'error');
      else if (id != null || !ex.handled) err.append(h('p', {}, said));
      if (here() && id != null) { renderShots(); renderMine(); }
    } finally {
      if (turn === opened) { btn.disabled = false; setSent(sentId); }
    }
  }

  function setup() {
    const dlg = $('#sheet-feedback');
    const btn = $('#feedback-open');
    if (!dlg || !btn) return;
    sheets.setup(dlg);
    sheets.onSubmit($('#feedback-form'), send);
    for (const r of dlg.querySelectorAll('input[name="fkind"]')) r.addEventListener('change', showKind);
    btn.addEventListener('click', () => open(btn));
    $('#feedback-shot-add').addEventListener('click', () => $('#feedback-shot-pick').click());
    $('#feedback-shot-pick').addEventListener('change', pickShots);
  }

  // ---- Admins: Server administration → Test accounts and Feedback

  // show: open (new or accepted), one status, or all. kind: '' (both), bug or idea.
  let filter = { show: 'open', kind: '', unsafe: false };
  const SHOW = [['open', 'Open'], ['new', 'New'], ['accepted', 'Accepted'], ['declined', 'Not planned'], ['done', 'Done'], ['all', 'All']];

  function listQuery(f) {
    const q = new URLSearchParams();
    if (f.show === 'open' || f.show === 'all') q.set('state', f.show); else { q.set('state', 'all'); q.set('status', f.show); }
    if (f.kind) q.set('kind', f.kind);
    if (f.unsafe) q.set('unsafe', 'true');
    return q.toString();
  }

  // The text of a report, to paste where help is asked for while GitHub is not set up: the same words an issue would have.
  async function copyReport(p) {
    try {
      await navigator.clipboard.writeText(`${p.title}\n\n${p.text}`);
      toast('Copied. Paste it where you ask for help.', 'ok');
    } catch (e) { toast('This browser did not let the app copy. Select the text and copy it yourself.', 'error'); }
  }

  // The screenshots of one report as files, to hand to whoever fixes it. A phone or tablet opens its share sheet; a computer
  // downloads them.
  async function saveShots(f, btn) {
    btn.disabled = true;
    try {
      const files = [];
      for (const [i, s] of f.screenshots.entries()) {
        const bytes = Uint8Array.from(atob((await A.shot(f.id, s.id, true)).jpeg), (c) => c.charCodeAt(0));
        files.push(new File([bytes], `report-${f.id}-screenshot-${i + 1}.jpg`, { type: 'image/jpeg' }));
      }
      if (window.matchMedia('(pointer: coarse)').matches && navigator.canShare && navigator.canShare({ files })) {
        try { await navigator.share({ files }); return; } catch (e) { if (e.name === 'AbortError') return; } // closed by the person; else download them
      }
      for (const file of files) {
        const url = URL.createObjectURL(file);
        const a = h('a', { href: url, download: file.name, hidden: true });
        document.body.append(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 60000);
        await new Promise((r) => { setTimeout(r, 250); }); // a browser drops downloads that start in the same moment
      }
      toast(files.length === 1 ? 'Saved to your downloads.' : `${files.length} screenshots saved to your downloads.`, 'ok');
    } catch (err) { if (!err.handled) toastError(err); } finally { btn.disabled = false; }
  }

  // One item for the admin: who, where, the text, then status, note, title and text to edit, and the GitHub issue.
  function adminView(f, githubOn) {
    const head = `${f.title || KIND[f.kind]} · ${f.username} · ${f.screen} · ${when(f.created_at)}`;
    const tags = [KIND[f.kind], ITEM_STATUS[f.status], f.useful ? USEFUL[f.useful] : null, f.unsafe ? 'Looked wrong or unsafe' : null,
      f.votes ? `${f.votes} +1` : null, `app ${f.app_version}`].filter(Boolean).join(' · ');
    const li = h('li', { class: 'feedback-item', 'data-status': f.status }, h('span', { class: 'row-title' }, head), ...itemBody(f),
      shotsView(f, true), h('span', { class: 'row-sub' }, tags));
    if (f.issue_url) li.append(h('p', {}, 'Sent to GitHub: ', h('a', { href: f.issue_url, target: '_blank', rel: 'noopener noreferrer' }, 'open the issue')));
    const id = `fb-${f.id}`;
    const status = h('select', { id: `${id}-status` }, Object.entries(ITEM_STATUS).map(([v, t]) => h('option', { value: v }, t)));
    status.value = f.status;
    const title = h('input', { id: `${id}-title`, type: 'text', maxlength: '120', value: f.title || '' });
    const details = h('textarea', { id: `${id}-details`, rows: '3', maxlength: '2000' });
    details.value = f.happened || '';
    const note = h('textarea', { id: `${id}-note`, rows: '2', maxlength: '1000' });
    note.value = f.admin_note || '';
    const save = h('button', { class: 'btn primary small', type: 'button' }, 'Save');
    const quick = h('button', { class: 'btn secondary small', type: 'button' }, f.done ? 'Open again' : 'Mark done');
    const edit = h('details', { class: 'feedback-edit' }, h('summary', {}, 'Answer or change'),
      h('div', { class: 'field' }, h('label', { for: status.id }, 'Status'), status),
      h('div', { class: 'field' }, h('label', { for: title.id }, 'Title (everyone sees it on the list when accepted)'), title),
      h('div', { class: 'field' }, h('label', { for: details.id }, f.kind === 'idea' ? 'More about it' : 'What happened'), details),
      h('div', { class: 'field' }, h('label', { for: note.id }, 'Reply (the person sees it)'), note));
    const run = async (btn, body, done) => {
      btn.disabled = true;
      try { await A.change(f.id, body); if (done) toast(done, 'ok'); renderFeedback(); } catch (err) { btn.disabled = false; if (!err.handled) toastError(err); }
    };
    // Done and Not planned delete the screenshots, so they ask first when there are any.
    const n = (f.screenshots || []).length;
    const askFirst = (btn, next, go) => {
      if (!n || !['done', 'declined'].includes(next)) { go(); return; }
      confirm.inline(btn.parentElement, btn, { message: `${ITEM_STATUS[next]} deletes the ${n === 1 ? 'screenshot' : `${n} screenshots`}. The text stays.`,
        confirmText: 'Go on', onConfirm: async () => { go(); return true; } });
    };
    save.addEventListener('click', () => askFirst(save, status.value, () => run(save, { status: status.value, title: title.value.trim(),
      details: details.value.trim(), admin_note: note.value.trim() }, 'Saved.')));
    quick.addEventListener('click', () => askFirst(quick, f.done ? 'new' : 'done', () => run(quick, { status: f.done ? 'new' : 'done' })));
    edit.append(h('div', { class: 'settings-actions' }, save));
    const actions = h('div', { class: 'settings-actions' });
    let preview = null;
    if (githubOn && f.issue_preview) {
      preview = h('div', { class: 'feedback-issue' },
        h('p', { class: 'hint' }, 'This exact text goes to GitHub, where everyone who can open the repository can read it.'
          + (n ? ' Screenshots are never sent there.' : '') + ' To change it, press Cancel, then “Answer or change”.'),
        h('p', {}, h('strong', {}, f.issue_preview.title)), h('p', {}, f.issue_preview.text));
      preview.id = `${id}-issue`;
      preview.hidden = true;
      const go = h('button', { class: 'btn primary small', type: 'button' }, 'Send it');
      const cancel = h('button', { class: 'btn secondary small', type: 'button' }, 'Cancel');
      const issue = h('button', { class: 'btn primary small', type: 'button', 'aria-expanded': 'false', 'aria-controls': preview.id }, 'Send to GitHub');
      const show = (on) => { preview.hidden = !on; issue.setAttribute('aria-expanded', String(on)); (on ? go : issue).focus(); };
      issue.addEventListener('click', () => show(preview.hidden));
      cancel.addEventListener('click', () => show(false));
      go.addEventListener('click', () => run(go, { open_issue: true }, 'Sent to GitHub.'));
      preview.append(h('div', { class: 'settings-actions' }, go, cancel));
      actions.append(issue);
    } else if (f.issue_preview) {
      const copy = h('button', { class: 'btn primary small', type: 'button' }, 'Copy the report');
      copy.addEventListener('click', () => copyReport(f.issue_preview));
      actions.append(copy);
    }
    if (n) {
      const keep = h('button', { class: 'btn secondary small', type: 'button' }, n === 1 ? 'Save the screenshot' : `Save the ${n} screenshots`);
      keep.addEventListener('click', () => saveShots(f, keep));
      actions.append(keep);
    }
    actions.append(quick);
    li.append(actions, ...(preview ? [preview] : []), edit);
    return li;
  }

  async function renderTesters() {
    const box = $('#set-testers');
    if (!box) return;
    let st;
    try { st = await A.status(); } catch (err) { clear(box).append(h('p', { class: 'hint' }, err.detail || 'Could not load.')); return; }
    if (!document.contains(box)) return;
    clear(box);
    box.append(h('p', { class: 'hint' }, 'Two accounts for people who test the app on this server: tester (the sample person Sam) and '
      + 'tester-helper (a Care helper on Sam’s Care team). They share one password, from the file TEST_ACCOUNT_PASSWORD_FILE. '
      + 'They are never admins and never see anyone else. The walk-through for testers is docs/test-the-full-app.md.'));
    if (!st.enabled) {
      box.append(h('p', {}, 'Test accounts are off. Turn them on in Server settings → Test accounts (or TEST_ACCOUNT_ENABLED).'));
      return;
    }
    if (st.problem) box.append(h('div', { class: 'form-error', role: 'alert' }, h('p', {}, st.problem)));
    if (st.accounts.length) {
      box.append(h('ul', { class: 'list' }, st.accounts.map((a) => h('li', {},
        h('span', { class: 'row-title' }, a.username),
        h('span', { class: 'row-sub' }, `${STATUS[a.status] || a.status} · ${a.last_login_at ? `last signed in ${when(a.last_login_at)}` : 'never signed in'}`)))));
    }
    box.append(h('p', { class: 'hint' }, `The server’s AI is ${st.ai ? 'on' : 'off'} for test accounts (Server settings → Test accounts).`));
    const reset = h('button', { class: 'btn secondary', type: 'button', id: 'testers-reset' }, 'Reset test accounts');
    const actions = h('div', { class: 'settings-actions' }, reset);
    reset.addEventListener('click', () => confirm.inline(actions, reset, {
      message: 'Delete everything tester and tester-helper did and start them again with Sam’s sample data? They are signed out. The feedback stays.',
      confirmText: 'Reset',
      onConfirm: async () => {
        await A.reset();
        toast('Test accounts reset. They start again from the sample data.', 'ok');
        renderTesters();
        return true;
      },
    }));
    box.append(actions);
  }

  async function renderFeedback() {
    const box = $('#set-feedback');
    if (!box) return;
    let res;
    try { res = await A.list(filter); } catch (err) { clear(box).append(h('p', { class: 'hint' }, err.detail || 'Could not load.')); return; }
    if (!document.contains(box)) return;
    clear(box);
    const c = res.counts;
    box.append(h('p', { class: 'hint' }, `Problems and ideas people sent: ${c.new} new, ${c.accepted} accepted, ${c.declined} not planned, `
      + `${c.done_only} done${c.unsafe_open ? `, ${c.unsafe_open} open marked “wrong or unsafe”` : ''}. Only what they typed and added is kept, `
      + 'with the screen, the app version and the time. A screenshot is deleted when its item is done or not planned. Accepted ones show on everyone’s list by title, with no names.'));
    if (!res.github_issues) box.append(h('p', { class: 'notice', id: 'feedback-no-github' }, 'This server is not connected to GitHub yet, so reports stay here. '
      + 'Until it is, press Copy the report and paste the text where you ask for help. ',
      h('a', { href: '/learn/self-hosting/configuration/#github-issues' }, 'How to connect it')));
    const pick = h('select', { id: 'feedback-filter', 'aria-label': 'Show' }, SHOW.map(([v, t]) => h('option', { value: v }, t)));
    pick.value = filter.show;
    pick.addEventListener('change', () => { filter = { ...filter, show: pick.value }; renderFeedback(); });
    const kind = h('select', { id: 'feedback-filter-kind', 'aria-label': 'Kind' },
      [['', 'Problems and ideas'], ['bug', 'Problems'], ['idea', 'Ideas']].map(([v, t]) => h('option', { value: v }, t)));
    kind.value = filter.kind;
    kind.addEventListener('change', () => { filter = { ...filter, kind: kind.value }; renderFeedback(); });
    const unsafe = h('input', { type: 'checkbox', id: 'feedback-filter-unsafe' });
    unsafe.checked = filter.unsafe;
    unsafe.addEventListener('change', () => { filter = { ...filter, unsafe: unsafe.checked }; renderFeedback(); });
    const csv = h('button', { class: 'btn secondary small', type: 'button', id: 'feedback-export' }, 'Export CSV');
    csv.addEventListener('click', () => download(`/api/admin/feedback.csv?${listQuery(filter)}`, 'feedback.csv').catch(toastError));
    const tidy = h('button', { class: 'btn secondary small', type: 'button', id: 'feedback-delete-done' }, 'Delete done');
    const filters = h('div', { class: 'feedback-filters' }, h('label', { for: 'feedback-filter' }, 'Show'), pick, kind,
      h('label', { class: 'check', for: 'feedback-filter-unsafe' }, unsafe, h('span', { class: 'check-text' }, 'Only “wrong or unsafe”')), csv, tidy);
    tidy.addEventListener('click', () => confirm.inline(filters, tidy, {
      message: 'Delete every item that is done or not planned? Export it first if you want to keep it.',
      onConfirm: async () => { const r = await A.deleteDone(); toast(`${r.deleted} deleted.`, 'ok'); renderFeedback(); return true; },
    }));
    box.append(filters);
    if (!res.feedback.length) { box.append(h('p', { class: 'hint' }, 'Nothing here.')); return; }
    box.append(h('ul', { class: 'feedback-list', 'aria-labelledby': 'set-feedback-h' }, res.feedback.map((f) => adminView(f, res.github_issues))));
  }

  function loadAdmin() {
    renderTesters().catch((err) => console.warn('Test accounts:', err));
    renderFeedback().catch((err) => console.warn('Feedback:', err));
  }

  setup();
  KH.feedback = { open, loadAdmin, SCREEN };
})();
