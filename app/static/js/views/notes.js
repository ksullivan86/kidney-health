/* Kidney Diet Log — notes from the Care team and answers to them (design note 37; app/care_notes.py).

   * #notes, the person's own: notes from people on their Care team, newest first, each with who wrote it, when, what it is about
     (a link to that day or to Labs), the text and Delete. Showing a note on screen marks it read (POST /api/me/notes/{id}/read
     with the version shown: when the writer changed it meanwhile the answer is 412 and the list loads again, so a note marked
     read is always the text the person saw).
     Under a note you can Reply while its writer can still read it (`can_reply`), change a reply until they read it, and delete it.
   * #notes for a person whose Care team you are on with notes on (KH.notes.openAuthor): the notes you wrote for them, "Read on …"
     or "Not read yet", with Edit and Withdraw only while unread, and Write a note. Their
     replies show under each note, and showing one marks it read.
   * The Today card (KH.notes.todayCard, called by js/views/today.js): "1 new note from Dee" with Read, only while there are
     unread notes, and "1 new reply from Ana" for each person who answered a note you wrote. It sits under the day's alerts and moves nothing else.
   * The Visit prep line (KH.notes.visitLine): "2 notes from your Care team in this period", on screen only. Notes are never printed.
   * Write a note (KH.notes.write), from Open (Visit prep) and Trends of someone who shares with you: #sheet-note, with what it is
     about filled in from what you are looking at.

   * How you hear about new notes (KH.notes.alertsBlock, in Settings → Care team; app/note_alerts.py): email and notification, each
     off until you tick it. The notification tick also turns notifications on for this device (KH.reminders.here).

   Notes are plain text: every text goes in with h() children (textContent), never as HTML, and nothing in a note is made into
   a link. Notes never reach the AI. The demo answers from js/mock/care.js (Dee, a Clinician, has written you one note); the iPhone
   app paired with a server answers from that server only while it can be reached (js/mock/server_care.js). */
(() => {
  'use strict';
  // Formatters made once (toLocale…String made a new one on each call: slow in long lists). The text is the same.
  const COUNT = new Intl.NumberFormat('en-US');
  const DAY_YEAR = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  const DAY_YEAR_TIME = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit' });
  const LONG_DAY = new Intl.DateTimeFormat('en-US', { weekday: 'long', month: 'short', day: 'numeric', year: 'numeric' });
  const dateText = (f, d) => (Number.isNaN(d.getTime()) ? 'Invalid Date' : f.format(d)); // as toLocale…String
  const KH = window.KH;
  const { h, $, clear, request, toast, toastError, confirm, sheets, state, router } = KH;
  const { parseDate } = KH.util;

  const view = $('#view-notes');
  if (!view) return;

  const MAX_BODY = 1000;
  const AREA_LABEL = { food: 'food log', labs: 'lab results', body: 'weight and blood pressure', symptoms: 'symptoms',
    activity: 'activity and recovery' };
  const AREAS = Object.keys(AREA_LABEL);
  const OWN_INTRO = 'Notes are messages from people on your Care team. They are not a medical record and never change your targets, '
    + 'labs or medicines. The app does not check who someone is. People read notes when they open the app, so for anything urgent, '
    + 'call your care team.';
  const WHAT = (name) => `${name} reads this in their own app. A note is not a medical record and gives no orders: it never changes `
    + `${name}'s targets, labs, medicines or log. No insulin or medicine doses, and nothing about treating a low. Keep your own record as `
    + 'your clinic requires.';
  const REPLY_WHAT = (name) => `Only ${name} reads this, when they open the app. For anything urgent, call your care team. No insulin or `
    + 'medicine doses, and nothing about treating a low.';
  const UNDER = 'A note from your Care team. It is not a medical record and changes nothing in your app.';

  // ---------------------------------------------------------------------------
  // Pure helpers (tests/js/notes_ui.test.mjs runs them in Node)
  // ---------------------------------------------------------------------------
  function dayWords(iso) {
    return dateText(LONG_DAY, parseDate(iso));
  }
  function whenWords(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? '' : dateText(DAY_YEAR_TIME, d);
  }
  /** What a note is about, in words: "About Tuesday, Nov 10, 2026, your food log", "About your lab results", or null. `whose`
      is "your" for the person and "Ana's" for the writer. */
  function aboutText(note, whose = 'your') {
    const parts = [note.date ? dayWords(note.date) : null, note.area ? `${whose} ${AREA_LABEL[note.area] || note.area}` : null].filter(Boolean);
    return parts.length ? `About ${parts.join(', ')}` : null;
  }
  /** Who wrote it: "Dee", or "Dee (account removed)" once their account is gone. */
  function fromText(note) {
    const name = (note.from && note.from.name) || 'Someone';
    return note.from && note.from.removed ? `${name} (account removed)` : name;
  }
  /** For the writer: "Read on Nov 12, 2026" or "Not read yet". */
  function readText(note) {
    return note.read_at ? `Read on ${dateText(DAY_YEAR, new Date(note.read_at))}` : 'Not read yet';
  }
  /** The Today card: "1 new note from Dee", "2 new notes from Dee and Sam", "3 new notes from your Care team". */
  function newNotesText(unread, names) {
    const who = [...new Set(names)];
    const from = who.length === 1 ? who[0] : who.length === 2 ? `${who[0]} and ${who[1]}` : 'your Care team';
    return `${unread} new ${unread === 1 ? 'note' : 'notes'} from ${from}`;
  }
  /** The Today card, for the writer: "1 new reply from Ana". */
  function newRepliesText(count, name) { return `${count} new ${count === 1 ? 'reply' : 'replies'} from ${name}`; }
  /** "120 of 1,000 characters". */
  function counterText(text) { return `${COUNT.format([...String(text || '')].length)} of ${COUNT.format(MAX_BODY)} characters`; }
  /** How many notes were written in [start, end] (YYYY-MM-DD, by the day they were written), for Visit prep. */
  function countInPeriod(notes, start, end) {
    return (notes || []).filter((n) => { const d = String(n.created_at || '').slice(0, 10); return d >= start && d <= end; }).length;
  }
  function periodText(n) { return `${n} ${n === 1 ? 'note' : 'notes'} from your Care team in this period`; }

  // ---------------------------------------------------------------------------
  // Requests
  // ---------------------------------------------------------------------------
  const A = {
    mine: (before) => request('GET', `/api/me/notes${before ? `?before=${encodeURIComponent(before)}` : ''}`),
    read: (n) => request('POST', `/api/me/notes/${n.id}/read`, undefined, { ifMatch: String(n.version), noQueue: true }),
    remove: (id) => request('DELETE', `/api/me/notes/${id}`, undefined, { noQueue: true }),
    reply: (id, body) => request('POST', `/api/me/notes/${id}/replies`, body, { noQueue: true }),
    editReply: (id, r, body) => request('PUT', `/api/me/notes/${id}/replies/${r.id}`, body, { ifMatch: String(r.version), noQueue: true }),
    removeReply: (id, r) => request('DELETE', `/api/me/notes/${id}/replies/${r.id}`, undefined, { noQueue: true }),
    readReply: (sid, id, r) => request('POST', `/api/shared/${encodeURIComponent(sid)}/notes/${id}/replies/${r.id}/read`, undefined, { ifMatch: String(r.version), noQueue: true }),
    alerts: () => request('GET', '/api/me/notes/alerts', undefined, { noQueue: true }),
    setAlerts: (body) => request('PUT', '/api/me/notes/alerts', body, { noQueue: true }),
    written: (sid) => request('GET', `/api/shared/${encodeURIComponent(sid)}/notes`),
    write: (sid, body) => request('POST', `/api/shared/${encodeURIComponent(sid)}/notes`, body, { noQueue: true }),
    edit: (sid, n, body) => request('PUT', `/api/shared/${encodeURIComponent(sid)}/notes/${n.id}`, body, { ifMatch: String(n.version), noQueue: true }),
    withdraw: (sid, n) => request('DELETE', `/api/shared/${encodeURIComponent(sid)}/notes/${n.id}`, undefined, { ifMatch: String(n.version), noQueue: true }),
  };
  const errText = (err) => (err && (err.detail || err.message)) || 'Something went wrong. Try again.';

  // ---------------------------------------------------------------------------
  // The Notes view: your own, or what you wrote for someone (`source`)
  // ---------------------------------------------------------------------------
  // `source` is null for the person's own notes, else {id, name, areas}: a share of someone whose Care team you are on.
  const S = { source: null, pending: null, req: 0, notes: [], more: false, back: 'today' };
  const list = $('#notes-list');

  function renderHead() {
    const author = !!S.source;
    $('#notes-title').textContent = author ? `Your notes for ${S.source.name}` : 'Notes from your Care team';
    $('#notes-intro').textContent = author ? WHAT(S.source.name) : OWN_INTRO;
    $('#notes-actions').hidden = !author;
    $('#notes-back').textContent = S.back === 'settings' ? 'Back to Settings' : S.back === 'visit' ? 'Back to Visit prep' : 'Back to Today';
  }

  function noteCard(n) {
    const about = aboutText(n, S.source ? `${S.source.name}'s` : 'your');
    const actions = h('div', { class: 'note-card-actions' });
    const card = h('article', { class: `card note-card${!S.source && !n.read_at ? ' note-new' : ''}`, 'data-note': n.id },
      h('header', { class: 'note-card-head' },
        h('span', { class: 'note-from' }, S.source ? readText(n) : fromText(n)),
        h('span', { class: 'muted small' }, whenWords(n.created_at), n.edited_at ? ' · edited' : '')),
      about ? h('p', { class: 'note-about small' }, aboutLink(n, about)) : null,
      h('p', { class: 'note-body' }, n.body),
      S.source ? null : h('p', { class: 'hint note-under' }, UNDER),
      (n.replies || []).map((r) => replyBox(n, r)),
      actions);
    if (S.source) {
      if (!n.read_at) {
        const edit = h('button', { class: 'btn secondary', type: 'button', 'aria-label': 'Change this note' }, 'Edit');
        edit.addEventListener('click', () => write(S.source, { note: n, trigger: edit }));
        const withdraw = h('button', { class: 'btn secondary', type: 'button', 'aria-label': 'Withdraw this note' }, 'Withdraw');
        withdraw.addEventListener('click', () => confirm.inline(actions, withdraw, {
          message: `Withdraw this note? ${S.source.name} will not see it.`,
          confirmText: 'Withdraw',
          onConfirm: async () => {
            try { await A.withdraw(S.source.id, n); toast('Note withdrawn', 'ok'); } catch (err) { if (!err.handled) toastError(err); }
            await load();
            return true;
          },
        }));
        actions.append(edit, withdraw);
      }
    } else {
      const del = h('button', { class: 'btn secondary', type: 'button', 'aria-label': `Delete the note from ${fromText(n)}` }, 'Delete');
      del.addEventListener('click', () => confirm.inline(actions, del, {
        message: (n.replies || []).length ? 'Delete this note and your replies to it? They are gone for you and for the person who wrote the note.'
          : 'Delete this note? It is gone for you and for the person who wrote it.',
        confirmText: 'Delete',
        onConfirm: async () => {
          try { await A.remove(n.id); toast('Note deleted', 'ok'); } catch (err) { if (!err.handled) toastError(err); }
          await load();
          return true;
        },
      }));
      if (n.can_reply) {
        const answer = h('button', { class: 'btn secondary', type: 'button', 'aria-label': `Reply to ${fromText(n)}` }, 'Reply');
        answer.addEventListener('click', () => writeReply(n, { trigger: answer }));
        actions.append(answer);
      }
      actions.append(del);
    }
    return card;
  }
  /** One reply under its note. Yours: "You replied", read or not, Change while unread, Delete. The writer's view: who and when. */
  function replyBox(n, r) {
    const mine = !S.source;
    const actions = h('div', { class: 'note-card-actions' });
    if (mine) {
      if (!r.read_at && n.can_reply) {
        const edit = h('button', { class: 'btn secondary', type: 'button', 'aria-label': 'Change your reply' }, 'Edit');
        edit.addEventListener('click', () => writeReply(n, { reply: r, trigger: edit }));
        actions.append(edit);
      }
      const del = h('button', { class: 'btn secondary', type: 'button', 'aria-label': 'Delete your reply' }, 'Delete');
      del.addEventListener('click', () => confirm.inline(actions, del, {
        message: `Delete your reply? It is gone for you and for ${n.from.name}.`,
        confirmText: 'Delete',
        onConfirm: async () => {
          try { await A.removeReply(n.id, r); toast('Reply deleted', 'ok'); } catch (err) { if (!err.handled) toastError(err); }
          await load();
          return true;
        },
      }));
      actions.append(del);
    }
    return h('div', { class: `note-reply${!mine && !r.read_at ? ' note-new' : ''}`, 'data-reply': r.id },
      h('div', { class: 'note-card-head' },
        h('span', { class: 'note-from' }, mine ? 'You replied' : `${S.source.name} replied`),
        h('span', { class: 'muted small' }, whenWords(r.created_at), r.edited_at ? ' · edited' : '', mine ? ` · ${readText(r)}` : '')),
      h('p', { class: 'note-body' }, r.body), mine ? actions : null);
  }
  /** The person's own note: its day opens that day on Today, lab results open Labs. The writer's view has no links. */
  function aboutLink(n, text) {
    if (S.source) return text;
    const go = n.area === 'labs' ? () => router.show('labs') : n.date ? () => router.openDay(n.date) : null;
    if (!go) return text;
    const b = h('button', { class: 'link-btn', type: 'button' }, text);
    b.addEventListener('click', go);
    return b;
  }

  function render() {
    clear(list);
    if (!S.notes.length) {
      list.append(h('p', { class: 'empty-state' }, S.source ? `You have not written a note for ${S.source.name} yet.` : 'No notes from your Care team.'));
    }
    for (const n of S.notes) list.append(noteCard(n));
    $('#notes-more').hidden = !S.more;
  }

  async function load(older = false) {
    const req = ++S.req;
    if (!older) { clear(list).append(h('p', { class: 'muted' }, 'Loading…')); S.notes = []; }
    let got;
    try {
      got = S.source ? await A.written(S.source.id) : await A.mine(older && S.notes.length ? S.notes[S.notes.length - 1].id : null);
    } catch (err) {
      if (req !== S.req) return;
      // The iPhone app says why itself: its server cannot be reached, or the token cannot read notes (js/mock/server_care.js).
      const why = KH.flags.DEVICE && (err.status === 503 || err.status === 409) ? errText(err) : `The notes could not be loaded (${errText(err)}).`;
      clear(list).append(h('p', { class: 'form-error' }, why));
      if (err.status === 404 && S.source) list.append(h('p', { class: 'hint' }, `${S.source.name} no longer lets you write notes.`));
      return;
    }
    if (req !== S.req) return;
    if (!S.source && got.enabled === false) {
      S.notes = []; S.more = false;
      clear(list).append(h('p', { class: 'empty-state' }, 'Notes from the Care team are turned off on this server.'));
      $('#notes-more').hidden = true;
      return;
    }
    const page = got.notes || [];
    S.notes = older ? [...S.notes, ...page] : page;
    S.more = !S.source && page.length >= 50;
    render();
    await markShownRead(req, page);
  }

  /** Showing a note, or a reply to one you wrote, marks it read, with the version on screen. A 412 (the writer changed it meanwhile) loads the list again. */
  async function markShownRead(req, page) {
    let changed = false;
    const source = S.source;
    const unread = source ? page.flatMap((n) => (n.replies || []).filter((r) => !r.read_at).map((r) => () => A.readReply(source.id, n.id, r)))
      : page.filter((x) => !x.read_at).map((n) => () => A.read(n));
    for (const mark of unread) {
      if (req !== S.req || state.view !== 'notes') return;
      try { await mark(); } catch (err) {
        if (err.status === 412) { changed = true; continue; }
        if (!err.handled) console.warn('Marking a note read:', err);
      }
    }
    if (changed && req === S.req) {
      toast(`A ${source ? 'reply' : 'note'} changed while it was on screen. Here it is as it is now.`);
      await load();
    }
  }

  $('#notes-older').addEventListener('click', () => load(true));
  $('#notes-back').addEventListener('click', () => router.show(S.back || 'today'));
  $('#notes-write').addEventListener('click', (e) => { if (S.source) write(S.source, { trigger: e.currentTarget }); });

  router.register('notes', () => {
    S.source = S.pending ? S.pending.source : null;
    S.back = S.pending ? S.pending.back : 'today';
    S.pending = null;
    renderHead();
    $('#notes-title').focus();
    load();
  });

  /** Your own notes, opened from `back` ("today", "settings" or "visit"). */
  function openOwn(back = 'today') { S.pending = { source: null, back }; router.show('notes'); }
  /** The notes you wrote for `person` (an item of GET /api/shared). */
  async function openAuthor(person, back = 'settings') {
    let who = person;
    if (!who.areas) { // from Today, which knows only the name: what they share is asked, for Write a note
      try { who = ((await request('GET', '/api/shared')).people || []).find((p) => p.id === person.id) || person; } catch (err) { who = person; }
    }
    S.pending = { source: { id: who.id, name: who.name || who.username, areas: who.areas || [] }, back };
    router.show('notes');
  }

  // ---------------------------------------------------------------------------
  // Write a note (#sheet-note)
  // ---------------------------------------------------------------------------
  const dlg = $('#sheet-note');
  const W = { source: null, note: null, after: null, reply: null, sending: 0 }; // reply: {note, reply}: answering a note you were sent
  const bodyEl = $('#note-body');
  const countEl = $('#note-count');
  const errEl = $('#note-error');
  const showErr = (text) => { errEl.textContent = text || ''; errEl.hidden = !text; };
  bodyEl.addEventListener('input', () => { countEl.textContent = counterText(bodyEl.value); });

  /** Open the sheet for `person` ({id, name, areas}): a new note with `area` / `date` filled in, or `note` to change one. */
  function write(person, { note = null, area = null, date = null, trigger = null, after = null } = {}) {
    if (!dlg) return;
    W.source = { id: person.id, name: person.name || person.username, areas: person.areas || [] };
    W.note = note; W.after = after; W.reply = null; ++W.sending;
    $('#note-about').hidden = false;
    $('#note-body-label').textContent = 'Note';
    $('#sheet-note-title').textContent = note ? `Change your note for ${W.source.name}` : `Write a note for ${W.source.name}`;
    $('#note-what').textContent = WHAT(W.source.name);
    const select = clear($('#note-area'));
    select.append(h('option', { value: '' }, 'Nothing in particular'));
    const shown = AREAS.filter((a) => W.source.areas.includes(a) || (note && note.area === a));
    for (const a of shown) select.append(h('option', { value: a }, `${W.source.name}'s ${AREA_LABEL[a]}`));
    select.value = (note ? note.area : area && W.source.areas.includes(area) ? area : '') || '';
    const day = $('#note-date');
    day.max = KH.util.addDays(KH.util.todayStr(), 1);
    day.min = KH.util.addDays(KH.util.todayStr(), -365);
    day.value = (note ? note.date : date) || '';
    bodyEl.value = note ? note.body : '';
    countEl.textContent = counterText(bodyEl.value);
    showErr('');
    const send = $('#note-send');
    send.textContent = note ? 'Save' : `Send to ${W.source.name}`;
    send.disabled = false;
    sheets.open(dlg, trigger, bodyEl);
  }

  /** Answer a note you were sent, or change your answer (`reply`). The same sheet, with only the text. */
  function writeReply(note, { reply = null, trigger = null } = {}) {
    if (!dlg) return;
    const name = note.from.name;
    W.source = null; W.note = null; W.after = null; W.reply = { note, reply }; ++W.sending;
    $('#sheet-note-title').textContent = reply ? `Change your reply to ${name}` : `Reply to ${name}`;
    $('#note-what').textContent = REPLY_WHAT(name);
    $('#note-about').hidden = true;
    $('#note-body-label').textContent = 'Reply';
    bodyEl.value = reply ? reply.body : '';
    countEl.textContent = counterText(bodyEl.value);
    showErr('');
    const send = $('#note-send');
    send.textContent = reply ? 'Save' : `Send to ${name}`;
    send.disabled = false;
    sheets.open(dlg, trigger, bodyEl);
  }

  if (dlg) {
    sheets.setup(dlg);
    const send = $('#note-send');
    send.addEventListener('click', async () => {
      if (send.disabled || !(W.source || W.reply)) return;
      const text = bodyEl.value.trim();
      if (!text) { showErr(W.reply ? 'Write the reply first.' : 'Write the note first.'); bodyEl.focus(); return; }
      const areaVal = $('#note-area').value || null;
      const dateVal = $('#note-date').value || null;
      const body = { body: text, area: areaVal, date: dateVal };
      const ticket = ++W.sending;
      send.disabled = true;
      showErr('');
      try {
        if (W.reply) {
          const { note, reply } = W.reply;
          if (reply) await A.editReply(note.id, reply, { body: text }); else await A.reply(note.id, { body: text });
          if (ticket !== W.sending) return;
          dlg.close();
          toast(reply ? 'Reply saved' : `Reply sent to ${note.from.name}`, 'ok');
          if (state.view === 'notes' && !S.source) await load();
          return;
        }
        if (W.note) await A.edit(W.source.id, W.note, body);
        else await A.write(W.source.id, body);
        if (ticket !== W.sending) return;
        dlg.close();
        toast(W.note ? 'Note saved' : `Note sent to ${W.source.name}`, 'ok');
        if (state.view === 'notes' && S.source && S.source.id === W.source.id) await load();
        if (W.after) W.after();
      } catch (err) {
        if (ticket !== W.sending || err.handled) return;
        showErr(err.status === 409 && W.note ? `${errText(err)}` : err.status === 412 ? 'This changed since you opened it. Close this and open it again.' : errText(err));
      } finally { if (ticket === W.sending) send.disabled = false; }
    });
    dlg.addEventListener('close', () => { ++W.sending; });
  }

  // ---------------------------------------------------------------------------
  // The Today card and the Visit prep line (the person's own)
  // ---------------------------------------------------------------------------
  let todayReq = 0;
  async function todayCard() {
    const box = $('#today-notes');
    if (!box) return;
    const req = ++todayReq;
    let got;
    try { got = await A.mine(null); } catch (err) { if (req === todayReq) box.hidden = true; return; }
    if (req !== todayReq) return;
    clear(box);
    const card = (text, attrs, open) => {
      const read = h('button', { class: 'btn primary', type: 'button', ...attrs }, 'Read');
      read.addEventListener('click', open);
      box.append(h('div', { class: 'card today-notes-card', role: 'status' }, h('span', { class: 'today-notes-text' }, text), read));
    };
    if (got.enabled && got.unread) {
      const names = (got.notes || []).filter((n) => !n.read_at).map(fromText);
      card(newNotesText(got.unread, names.length ? names : ['your Care team']), { id: 'today-notes-read' }, () => openOwn('today'));
    }
    for (const a of (got.enabled && got.new_replies) || []) {
      card(newRepliesText(a.count, a.name), { 'aria-label': `Read the ${a.count === 1 ? 'reply' : 'replies'} from ${a.name}` },
        () => openAuthor({ id: a.share_id, name: a.name }, 'today'));
    }
    box.hidden = !box.firstChild;
  }

  let visitReq = 0;
  /** Visit prep, the person's own page: "2 notes from your Care team in this period" with a way to the notes. Screen only. */
  async function visitLine(range, shared) {
    const line = $('#visit-notes-line');
    if (!line) return;
    const req = ++visitReq;
    line.hidden = true;
    if (shared) return;
    let got;
    try { got = await A.mine(null); } catch (err) { return; }
    if (req !== visitReq || !got.enabled) return;
    const n = countInPeriod(got.notes, range.start, range.end);
    if (!n) return;
    const open = h('button', { class: 'link-btn', type: 'button', id: 'visit-notes-open' }, 'Read them');
    open.addEventListener('click', () => openOwn('visit'));
    clear(line).append(periodText(n), '. ', open);
    line.hidden = false;
  }

  /** The Write a note button of Open (Visit prep) or Trends: shown for someone who lets you write notes. `fill` gives what is in view. */
  const buttonFor = {};
  function noteButton(holderId, buttonId, source, fill) {
    const holder = $(`#${holderId}`);
    if (!holder) return;
    const btn = $(`#${buttonId}`);
    if (!buttonFor[buttonId]) {
      buttonFor[buttonId] = {};
      btn.addEventListener('click', () => {
        const cur = buttonFor[buttonId];
        if (cur.source) write(cur.source, { ...(cur.fill ? cur.fill() : {}), trigger: btn });
      });
    }
    const can = !!(source && source.may_note);
    buttonFor[buttonId] = { source: can ? source : null, fill };
    holder.hidden = !can;
  }

  // ---------------------------------------------------------------------------
  // How you hear about new notes (Settings → Care team; app/note_alerts.py)
  // ---------------------------------------------------------------------------
  const ALERTS_HINT = 'At most one a day for each. It says only that there is a new note, with no name and nothing about your health.';
  /** The two ticks, or null when this server has neither way (or notes are off). Both start off. */
  async function alertsBlock() {
    let got;
    try { got = await A.alerts(); } catch (err) { return null; }
    if (!got.enabled || (got.email.reason === 'off' && !got.push.available)) return null;
    const msg = h('p', { class: 'status-msg', id: 'set-note-alerts-msg', role: 'status', 'aria-live': 'polite' });
    const tick = (way, label, on, usable, before, why = null) => {
      const box = h('input', { type: 'checkbox', id: `set-note-alert-${way}` });
      box.checked = on;
      box.disabled = !usable && !on; // one that stopped working can still be turned off
      box.addEventListener('change', async () => {
        const want = box.checked;
        box.disabled = true;
        msg.textContent = '';
        try {
          const problem = want && before ? await before() : null;
          if (problem) { box.checked = false; msg.textContent = problem; return; }
          got = await A.setAlerts({ [way]: want });
          box.checked = got[way].on;
          msg.textContent = want ? 'Saved. You hear about new notes from now on.' : 'Saved.';
        } catch (err) { box.checked = !want; msg.textContent = errText(err); } finally { box.disabled = false; }
      });
      return h('label', { class: 'check', for: `set-note-alert-${way}` }, box,
        h('span', { class: 'check-text' }, label, why ? h('span', { class: 'hint', id: `set-note-alert-${way}-hint` }, why) : null));
    };
    const parts = [h('legend', {}, 'Tell me about new notes')];
    if (got.email.reason !== 'off') {
      parts.push(tick('email', 'By email', got.email.on, got.email.available, null, got.email.reason === 'no_address'
        ? 'First add and confirm your address in Settings → Account → Email for password resets. Without a password of this app you cannot add one.' : null));
    }
    if (got.push.available) {
      // Asked now, so the browser's own question comes straight from the tap.
      const here = KH.reminders ? await KH.reminders.here() : null;
      parts.push(tick('push', 'By notification on this device', got.push.on, true, async () => {
        if (!here || here.on()) return null;
        const problem = await here.turnOn();
        return problem && !got.push.devices ? problem : null;
      }));
    }
    return h('fieldset', { class: 'field note-alerts', id: 'set-note-alerts' }, ...parts, h('p', { class: 'hint' }, ALERTS_HINT), msg);
  }

  KH.notes = { alertsBlock, newRepliesText, todayCard, visitLine, noteButton, openOwn, openAuthor, write, aboutText, fromText, readText, newNotesText, counterText,
    countInPeriod, periodText, MAX_BODY };
})();
