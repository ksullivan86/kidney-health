// The demo's twin of notes from the Care team (js/mock/care.js; app/care_notes.py, design note 37), run in Node: Dee's unread note
// for you, reading it with the version shown (412 after an edit, 428 without one), deleting it, Ana's share writing a note, the
// text check, the area and day checks, Edit and Withdraw only while unread, and the export. The pure parts are also replayed
// against tests/data/care_vectors.json by tests/js/run_vectors.mjs.
import assert from 'node:assert/strict';
import test from 'node:test';
import { loadDemo, newDemo } from './demo_loader.mjs';

function demo() {
  const KH = loadDemo();
  const api = newDemo(KH);
  const call = (method, path, body, headers) => {
    try { return { status: 200, body: JSON.parse(JSON.stringify(api.handle(method, path, body, headers) ?? null)) }; } catch (e) {
      return { status: e.status || 500, detail: e.detail || String(e), extra: e.extra ? JSON.parse(JSON.stringify(e.extra)) : null };
    }
  };
  return { KH, api, call };
}

test('Dee, a Clinician, has one unread note for you; you read it with its version and can delete it', () => {
  const { call } = demo();
  const team = call('GET', '/api/me/shares').body;
  assert.equal(team.notes, true);
  const dee = team.sharing.find((s) => s.name === 'Dee');
  assert.equal(dee.role, 'clinician');
  assert.equal(dee.last_viewed_area, 'labs');
  const mine = call('GET', '/api/me/notes').body;
  assert.equal(mine.enabled, true);
  assert.equal(mine.unread, 1);
  const n = mine.notes[0];
  assert.deepEqual(n.from, { name: 'Dee', removed: false });
  assert.equal(n.area, 'food');
  assert.equal(call('POST', `/api/me/notes/${n.id}/read`).status, 428);
  assert.equal(call('POST', `/api/me/notes/${n.id}/read`, undefined, { 'If-Match': '"9"' }).status, 412);
  assert.equal(call('POST', `/api/me/notes/${n.id}/read`, undefined, { 'If-Match': `"${n.version}"` }).status, 200);
  assert.equal(call('GET', '/api/me/notes').body.unread, 0);
  const exported = call('GET', '/api/me/export.json').body.care_notes;
  assert.deepEqual(Object.keys(exported[0]).sort(), ['area', 'body', 'created_at', 'date', 'edited_at', 'from', 'read_at', 'replies']);
  assert.equal(call('DELETE', `/api/me/notes/${n.id}`).status, 200);
  assert.equal(call('DELETE', `/api/me/notes/${n.id}`).status, 404);
  assert.deepEqual(call('GET', '/api/me/notes').body.notes, []);
});

test('you write a note for Ana: the checks, and Edit and Withdraw while unread', () => {
  const { call } = demo();
  const ana = call('GET', '/api/shared').body.people.find((p) => p.name === 'Ana');
  assert.equal(ana.may_note, true);
  const refused = call('POST', `/api/shared/${ana.id}/notes`, { body: 'Take 2 units of insulin' });
  assert.equal(refused.status, 400);
  assert.equal(refused.detail, 'Notes cannot be about lows, insulin or doses. Talk to Ana directly about those.');
  assert.equal(call('POST', `/api/shared/${ana.id}/notes`, { body: 'About labs', area: 'labs' }).status, 400); // Ana shares food only
  assert.equal(call('POST', `/api/shared/${ana.id}/notes`, { body: 'Far back', date: '2020-01-01' }).status, 400);
  assert.equal(call('POST', `/api/shared/${ana.id}/notes`, { body: 'x', extra: 1 }).status, 400);
  const sent = call('POST', `/api/shared/${ana.id}/notes`, { body: '  Rice worked well with dinner.  ', area: 'food' });
  assert.equal(sent.status, 200);
  assert.equal(sent.body.body, 'Rice worked well with dinner.');
  assert.equal(call('PUT', `/api/shared/${ana.id}/notes/${sent.body.id}`, { body: 'Again' }).status, 428);
  const edited = call('PUT', `/api/shared/${ana.id}/notes/${sent.body.id}`, { body: 'Rice and carrots worked well.' }, { 'If-Match': '"1"' });
  assert.equal(edited.body.version, 2);
  assert.equal(call('PUT', `/api/shared/${ana.id}/notes/${sent.body.id}`, { body: 'Old' }, { 'If-Match': '"1"' }).status, 412);
  const list = call('GET', `/api/shared/${ana.id}/notes`).body.notes;
  assert.equal(list[0].read_at, null);
  assert.equal(call('DELETE', `/api/shared/${ana.id}/notes/${sent.body.id}`, undefined, { 'If-Match': '"2"' }).status, 200);
  assert.deepEqual(call('GET', `/api/shared/${ana.id}/notes`).body.notes, []);
  // Your own notes list never shows what you wrote for Ana
  assert.ok(call('GET', '/api/me/notes').body.notes.every((n) => n.from.name === 'Dee'));
  // a Viewer you just joined cannot write notes: the one 404
  const lee = call('POST', '/api/shared/invites/4/accept').body;
  assert.equal(call('POST', `/api/shared/${lee.id}/notes`, { body: 'Hello' }).status, 404);
  assert.equal(call('GET', `/api/shared/${lee.id}/notes`).status, 404);
});

test('ten notes a day for one person, counting withdrawn ones', () => {
  const { call } = demo();
  for (let i = 0; i < 10; i += 1) {
    const r = call('POST', '/api/shared/3/notes', { body: `Note ${i}` });
    assert.equal(r.status, 200);
    if (i === 0) assert.equal(call('DELETE', `/api/shared/3/notes/${r.body.id}`).status, 200);
  }
  const r = call('POST', '/api/shared/3/notes', { body: 'Eleven' });
  assert.equal(r.status, 429);
  assert.match(r.detail, /^You have written 10 notes for Ana in the last 24 hours/);
});

test('you answer Dee after reading; change it while unread; delete it; it is in the export', () => {
  const { api, call } = demo();
  const n = call('GET', '/api/me/notes').body.notes[0];
  assert.equal(n.can_reply, true);
  assert.deepEqual(n.replies, []);
  const url = `/api/me/notes/${n.id}/replies`;
  assert.equal(call('POST', url, { body: 'Thank you' }).status, 409); // not read yet
  call('POST', `/api/me/notes/${n.id}/read`, undefined, { 'If-Match': '"1"' });
  assert.match(call('POST', url, { body: 'How many units?' }).detail, /^Replies cannot be about lows, insulin or doses/);
  assert.match(call('POST', url, { body: "I'm low" }).detail, /If you are low now, treat it first\.$/);
  assert.equal(call('POST', url, { body: 'x', date: null }).status, 400);
  const r = call('POST', url, { body: ' Rice is fine for me. ' }).body;
  assert.equal(r.body, 'Rice is fine for me.');
  assert.equal(call('PUT', `${url}/${r.id}`, { body: 'New' }).status, 428);
  assert.equal(call('PUT', `${url}/${r.id}`, { body: 'New' }, { 'If-Match': '"7"' }).status, 412);
  assert.equal(call('PUT', `${url}/${r.id}`, { body: 'New' }, { 'If-Match': '"1"' }).body.version, 2);
  assert.equal(call('GET', '/api/me/export.json').body.care_notes[0].replies[0].body, 'New');
  api._notes()[0].replies[0].read_at = '2026-12-01T00:00:00Z';
  assert.equal(call('PUT', `${url}/${r.id}`, { body: 'Late' }, { 'If-Match': '"2"' }).status, 409);
  assert.equal(call('DELETE', `${url}/${r.id}`).status, 200);
  assert.equal(call('DELETE', `${url}/${r.id}`).status, 404);
  call('DELETE', '/api/me/shares/5'); // Dee leaves your Care team: no more answers
  const after = call('GET', '/api/me/notes').body.notes[0];
  assert.equal(after.can_reply, false);
  assert.equal(call('POST', url, { body: 'Still there?' }).status, 409);
});

test('Ana\'s reply to your note shows on Today until you have read it', () => {
  const { api, call } = demo();
  const sent = call('POST', '/api/shared/3/notes', { body: 'Rice worked well.' }).body;
  api._notes().find((x) => x.id === sent.id).replies.push({ id: 900, body: 'Thanks', version: 1, created_at: '2026-12-01T00:00:00Z', edited_at: null, read_at: null });
  assert.deepEqual(call('GET', '/api/me/notes').body.new_replies, [{ share_id: 3, name: 'Ana', count: 1 }]);
  assert.equal(call('GET', '/api/shared/3/notes').body.notes[0].replies[0].body, 'Thanks');
  const url = `/api/shared/3/notes/${sent.id}/replies/900/read`;
  assert.equal(call('POST', url).status, 428);
  assert.equal(call('POST', url, undefined, { 'If-Match': '"1"' }).status, 200);
  assert.deepEqual(call('GET', '/api/me/notes').body.new_replies, []);
});

test('how you hear about new notes: both off, and each needs what it sends to', () => {
  const { call } = demo();
  const got = call('GET', '/api/me/notes/alerts').body;
  assert.deepEqual([got.enabled, got.email.on, got.push.on], [true, false, false]);
  assert.equal(call('PUT', '/api/me/notes/alerts', { push: true }).status, 409);
  assert.equal(call('PUT', '/api/me/notes/alerts', { push: 'yes' }).status, 400);
  call('POST', '/api/reminders/subscriptions', { endpoint: 'https://web.push.apple.com/x', keys: { p256dh: 'BDemoKeyNotUsed', auth: 'demo' } });
  assert.equal(call('PUT', '/api/me/notes/alerts', { push: true }).body.push.on, true);
  call('PUT', '/api/me/email', { email: 'me@example.org' });
  const both = call('PUT', '/api/me/notes/alerts', { email: true }).body;
  assert.deepEqual([both.email.on, both.push.on], [true, true]);
  assert.equal(call('PUT', '/api/me/notes/alerts', { email: false }).body.email.on, false);
});

test('a food swap: you suggest one for Ana; one sent to you replaces the planned food only when you take it', () => {
  const { api, call } = demo();
  const tomorrow = call('GET', '/api/me/suggestions').body.suggestions[0].date;
  const planned = call('GET', `/api/shared/3/log?date=${tomorrow}`).body.entries.find((e) => e.meal === 'lunch');
  const banana = api._foods.find((f) => /banana/i.test(f.name));
  const body = { date: tomorrow, meal: 'lunch', items: [{ food_id: banana.id, servings: 1 }], swap_entry_id: planned.id };
  const sent = call('POST', '/api/shared/3/suggestions', body);
  assert.equal(sent.status, 200, sent.detail);
  assert.equal(sent.body.swap.name, planned.food_name);
  assert.equal(call('GET', `/api/shared/3/log?date=${tomorrow}`).body.entries.some((e) => e.id === planned.id), true);
  assert.equal(call('POST', '/api/shared/3/suggestions', { ...body, meal: 'dinner' }).status, 409);
  // one from Jordan, for a food you planned
  const mine = call('POST', '/api/log', { date: tomorrow, meal: 'lunch', food_id: banana.id, servings: 2, status: 'planned' }).body;
  const row = (mine.entry || mine);
  const sg = api._careSuggestions().find((x) => x.to === 'me');
  Object.assign(sg, { meal: 'lunch', swap: { entry_id: row.id, food_id: banana.id, name: banana.name, servings: 2, serving_desc: banana.serving_desc } });
  assert.equal(call('GET', '/api/me/suggestions').body.suggestions[0].swap.planned, true);
  api._entries.find((e) => e.id === row.id).status = 'eaten';
  assert.equal(call('GET', '/api/me/suggestions').body.suggestions[0].swap.planned, false);
  assert.match(call('POST', `/api/me/suggestions/${sg.id}/accept`).detail, /nothing to swap/);
  api._entries.find((e) => e.id === row.id).status = 'planned';
  assert.equal(call('POST', `/api/me/suggestions/${sg.id}/accept`).status, 200);
  assert.equal(api._entries.some((e) => e.id === row.id), false);
});
