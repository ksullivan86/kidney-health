/* Kidney Diet Log — "Send to Open Food Facts" (design note 62; app/off_send.py; owner, 2026-12-26: "is there any way to add editing
   open food facts for submitting custom ones that you had to edit or create?" and "you only need to add it to pages where it had to
   be fixed/ created and have a bardcode to scan").

   * The button is on the food's own sheet, for the person's own food (made or corrected here) with a barcode, and only while the
     server has an Open Food Facts account. Nowhere else.
   * Nothing is sent by itself. The sheet shows each label fact next to what Open Food Facts has now. The person ticks what to send,
     says that they read it from the package, and presses Send.
   * Notes, amounts eaten and names of people never leave. The server's account signs it.

   All text goes in with h() children (textContent). */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, $, clear, request, state, toast, sheets } = KH;
  const btn = $('#entry-off-send');
  const dlg = $('#sheet-off-send');
  if (!btn || !dlg) return;

  const URL_ = '/api/foods/off';
  const ASK_AGAIN_MS = 5 * 60 * 1000;
  const list = $('#off-send-lines');
  const error = $('#off-send-error');
  const send = $('#off-send-go');
  const honest = $('#off-send-label');
  let food = null; // the food on the entry sheet
  let seen = null; // the preview on screen
  let turn = 0;
  let known = null; // { on, at, who }

  const offered = (f) => !!f && f.source === 'custom' && !!f.gtin && (f.brand || '') !== 'AI estimate';

  async function isOn() {
    const who = state.me ? state.me.id : null;
    if (known && known.who === who && Date.now() - known.at < ASK_AGAIN_MS) return known.on;
    try { known = { on: (await request('GET', `${URL_}/send`)).on === true, at: Date.now(), who }; } catch (e) { return false; } // offline
    return known.on;
  }

  /** Shows the button for this food, or hides it. */
  async function draw(f) {
    food = f;
    btn.hidden = true;
    if (offered(f) && await isOn() && food === f) btn.hidden = false;
  }

  function body() {
    return { gtin: food.gtin, name: food.name, brand: food.brand || null, serving_desc: food.serving_desc || '1 serving', serving_g: food.serving_g,
      liquid: (food.flags || []).includes('counts_as_fluid'), ingredients: food.ingredients_text || null, nutrients: { ...food.nutrients } };
  }
  const ticked = () => [...list.querySelectorAll('input:checked')].map((i) => i.value);
  const ready = () => { send.disabled = !seen || !honest.checked || !ticked().length; };

  function line(l) {
    const id = `off-send-${l.field}`;
    const notes = [l.yours ? `Your label: ${l.yours} a serving` : '', l.now == null ? 'They have nothing here' : `They have ${l.now}`];
    return h('label', { class: 'check', for: id }, h('input', { type: 'checkbox', id, value: l.field, checked: true, onchange: ready }),
      h('span', { class: 'check-text' }, `${l.label}: ${l.send}`, h('span', { class: 'hint' }, notes.filter(Boolean).join('. '))));
  }

  async function look() {
    const mine = ++turn;
    seen = null;
    honest.checked = false;
    clear(error); clear(list);
    $('#off-send-confirm').hidden = true;
    ready();
    const intro = $('#off-send-intro');
    intro.textContent = 'Looking at what Open Food Facts has…';
    try {
      const got = await request('POST', `${URL_}/preview`, body());
      if (mine !== turn) return;
      if (!got.lines.length) { intro.textContent = 'Open Food Facts already has these facts. There is nothing to send.'; return; }
      seen = got;
      intro.textContent = `${got.exists ? 'Open Food Facts has this product.' : 'Open Food Facts does not have this product yet.'} The numbers are for ${got.amount}.`
        + ' Uncheck anything you did not read on the package.';
      for (const l of got.lines) list.append(line(l));
      for (const w of got.warnings) list.append(h('p', { class: 'hint off-send-warning' }, w));
      $('#off-send-public').textContent = `Anyone can see what you send, and it stays public. It is signed "${got.account}", this server's account. `
        + 'Your name, notes and log are not sent.';
      $('#off-send-confirm').hidden = false;
    } catch (err) {
      if (mine === turn) { intro.textContent = ''; error.textContent = err.detail || err.message || 'That did not work. Try again.'; }
    }
    ready();
  }

  btn.addEventListener('click', () => {
    if (!food) return;
    $('#off-send-food').textContent = [food.name, `barcode ${KH.gtin.offCode(food.gtin).replace(/^0(?=\d{12}$)/, '')}`].join(', ');
    sheets.open(dlg, btn);
    look();
  });
  honest.addEventListener('change', ready);
  dlg.addEventListener('close', () => { turn++; seen = null; });

  sheets.onSubmit($('#off-send-form'), async (e) => {
    e.preventDefault();
    if (send.disabled || !seen) return;
    const mine = turn;
    send.disabled = true;
    clear(error);
    try {
      await request('POST', `${URL_}/send`, { ...body(), fields: ticked(), seen: seen.seen, from_label: true });
      if (mine === turn) dlg.close();
      toast('Sent to Open Food Facts. Thank you.', 'ok');
    } catch (err) {
      if (mine !== turn) return;
      if (err.status === 409) await look(); // it changed there: show how it is now
      error.textContent = err.detail || err.message || 'That did not work. Try again.';
      ready();
    }
  });

  KH.offSend = { draw, offered };
})();
