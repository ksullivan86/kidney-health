/* Kidney Diet Log — Report a problem or suggest something, the roadmap, and the admin's Test accounts and Feedback parts
   (design notes 26 and 51; app/feedback.py).

   * Everyone who is signed in sees the button in the header on every screen (js/views/auth.js shows it), and Settings has a
     chip for it at the top. The sheet asks "Something is wrong" (what they were trying to do, what happened, "this looked wrong
     or unsafe"; test accounts also get "was this screen useful") or "I have an idea" (a title and more about it). Only what
     they typed is sent, with the screen's name; the server adds the app version and the time. Nothing is copied in: no
     screenshot, no numbers from the log. Below the form: what they sent, with its status and the admin's note, and the
     roadmap ("Coming up"), where they can +1 what others asked for.
   * Server administration → Test accounts: the state of tester and tester-helper, why they could not be made (if so), and
     Reset test accounts. → Feedback: what people sent, filtered; set the status, write a note, edit the title and text, open
     a GitHub issue after reading the exact text it sends, Export CSV and Delete done.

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

  // One item the person sent: title (or kind), status, the admin's note.
  function mineView(f) {
    const head = `${f.title || KIND[f.kind] || 'Problem'} · ${ITEM_STATUS[f.status] || f.status}`;
    const sub = [`${f.screen} · ${when(f.created_at)}`, f.votes ? `${f.votes} +1` : null].filter(Boolean).join(' · ');
    return h('li', { class: 'feedback-item', 'data-status': f.status },
      h('span', { class: 'row-title' }, head),
      ...itemBody(f),
      f.admin_note ? h('p', { class: 'feedback-note' }, h('strong', {}, 'Reply: '), f.admin_note) : null,
      h('span', { class: 'row-sub' }, sub));
  }

  // ---- Everyone: the sheet

  async function renderMine() {
    const box = clear($('#feedback-mine'));
    let res;
    try { res = await A.mine(); } catch (err) { box.append(h('p', { class: 'hint' }, 'What you sent could not be loaded.')); return; }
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
    if (kindNow() === 'idea') {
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
    btn.disabled = true;
    try {
      await A.send(body);
      dlg.close();
      toast('Thank you. It was sent.', 'ok');
    } catch (ex) {
      if (!ex.handled) err.append(h('p', {}, ex.detail || ex.message || 'It was not sent. Try again.'));
    } finally {
      btn.disabled = false;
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

  // One item for the admin: who, where, the text, then status, note, title and text to edit, and the GitHub issue.
  function adminView(f, githubOn) {
    const head = `${f.title || KIND[f.kind]} · ${f.username} · ${f.screen} · ${when(f.created_at)}`;
    const tags = [KIND[f.kind], ITEM_STATUS[f.status], f.useful ? USEFUL[f.useful] : null, f.unsafe ? 'Looked wrong or unsafe' : null,
      f.votes ? `${f.votes} +1` : null, `app ${f.app_version}`].filter(Boolean).join(' · ');
    const li = h('li', { class: 'feedback-item', 'data-status': f.status }, h('span', { class: 'row-title' }, head), ...itemBody(f),
      h('span', { class: 'row-sub' }, tags));
    if (f.issue_url) li.append(h('p', {}, h('a', { href: f.issue_url, target: '_blank', rel: 'noopener noreferrer' }, 'GitHub issue')));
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
    save.addEventListener('click', () => run(save, { status: status.value, title: title.value.trim(), details: details.value.trim(),
      admin_note: note.value.trim() }, 'Saved.'));
    quick.addEventListener('click', () => run(quick, { status: f.done ? 'new' : 'done' }));
    edit.append(h('div', { class: 'settings-actions' }, save));
    if (githubOn && f.issue_preview) {
      const preview = h('div', { class: 'feedback-issue' },
        h('p', { class: 'hint' }, 'This exact text goes to GitHub, where anyone can read it. Save your changes first.'),
        h('p', {}, h('strong', {}, f.issue_preview.title)), h('p', {}, f.issue_preview.text));
      const issue = h('button', { class: 'btn secondary small', type: 'button' }, 'Open a GitHub issue');
      issue.addEventListener('click', () => run(issue, { open_issue: true }, 'GitHub issue opened.'));
      preview.append(h('div', { class: 'settings-actions' }, issue));
      edit.append(preview);
    }
    li.append(h('div', { class: 'settings-actions' }, quick), edit);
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
      + `${c.done_only} done${c.unsafe_open ? `, ${c.unsafe_open} open marked “wrong or unsafe”` : ''}. Only what they typed is kept, `
      + 'with the screen, the app version and the time. Accepted ones show on everyone’s list by title, with no names.'));
    if (!res.github_issues) box.append(h('p', { class: 'hint' }, 'To open GitHub issues from here, set GITHUB_ISSUES_TOKEN_FILE and GITHUB_ISSUES_REPO on the server.'));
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
