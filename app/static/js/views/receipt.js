/* Kidney Diet Log — Add a receipt (design note 53 step 4).

   Offered only when the server's own local AI can read one (GET /api/ai/status → features.receipt_photo or receipt_text).
   1. The person picks how: a photo of a paper receipt, an invoice PDF, or text pasted from an order email. A PDF is read on this
      device (js/engine/pdf_pages.js and pdf_text.js): only its text is sent, never the file.
   2. The AI's answer is a list of food lines, each with a price and up to three of the person's foods that match. The person checks
      every line: the name, the price, the food, and a tick. The store and the day can be changed too.
   3. "Save prices" keeps the ticked lines as prices (POST /api/prices, source "receipt"). With "Then add them to the pantry"
      ticked, each line opens in turn in the pantry sheet (KH.views.pantry.receipt), as after a photo of a shelf.
   Nothing is saved without a tap. The photo is redrawn on the device without camera data (KH.ai.prepareJpeg) and is not kept.
   Text only, built with h(). */
(() => {
  'use strict';
  const KH = window.KH;
  const { $, h, clear, request, toast, util, sheets } = KH;

  const dlg = $('#sheet-receipt');
  if (!dlg || !KH.priceRules) return;
  sheets.setup(dlg);

  const R = KH.priceRules;
  const MAX_TEXT = 20000; // app/vision.py MAX_RECEIPT_TEXT
  const MAX_PDF_PAGES = 5; // an invoice or an order; a longer PDF is not one receipt
  const WAY_LABEL = { photo: 'Photo', pdf: 'PDF', text: 'Text' };
  const st = { turn: 0, home: undefined, items: null, trigger: null, way: 'photo', lastText: '' };

  const btn = (text, cls, onclick, extra = {}) => h('button', { type: 'button', class: `btn ${cls}`, onclick, ...extra }, text);
  const field = (id, label, input, hint) => h('div', { class: 'field' }, h('label', { for: id }, label), input, hint ? h('span', { class: 'hint' }, hint) : null);

  function fillSheet(title, sub) {
    $('.sheet-title', dlg).textContent = title;
    const subEl = $('.sheet-sub', dlg);
    subEl.textContent = sub || '';
    subEl.hidden = !sub;
    const body = clear($('.sheet-body', dlg));
    body.scrollTop = 0;
    return { body, foot: clear($('.sheet-foot', dlg)) };
  }

  // Which ways the server's local AI can read a receipt now: { photo, text }. Both false when it cannot.
  async function offered() {
    if (!KH.ai || !KH.ai.status) return { photo: false, text: false };
    try {
      const s2 = await KH.ai.status();
      const f = (s2 && s2.features) || {};
      return { photo: !!f.receipt_photo && !!KH.ai.uploadPhoto, text: !!f.receipt_text };
    } catch (e) { return { photo: false, text: false }; }
  }

  const failText = (err, fallback) => (err && (err.detail || err.message)) ? String(err.detail || err.message) : fallback;

  // ---------------------------------------------------------------- 1. how
  function showStart(ways) {
    const turn = ++st.turn;
    const list = [];
    if (ways.photo) list.push('photo');
    if (ways.text && KH.pdfPages && KH.pdfText && KH.pdfPages.supported()) list.push('pdf');
    if (ways.text) list.push('text');
    if (!list.includes(st.way)) st.way = list[0];
    const { body, foot } = fillSheet('Add a receipt', 'Your own AI reads the food lines and their prices. You check each one before it is saved.');
    const seg = h('div', { class: 'segmented meal-seg', id: 'receipt-way' },
      list.map((w) => [h('input', { type: 'radio', name: 'receipt-way', id: `receipt-way-${w}`, value: w, checked: w === st.way }),
        h('label', { for: `receipt-way-${w}` }, WAY_LABEL[w])]));
    const photo = h('input', { id: 'receipt-photo', type: 'file', accept: 'image/*', capture: 'environment' });
    const pdf = h('input', { id: 'receipt-pdf', type: 'file', accept: 'application/pdf,.pdf' });
    const text = h('textarea', { id: 'receipt-text', rows: '8', maxlength: String(MAX_TEXT), placeholder: 'Paste the order email or the receipt here.' });
    text.value = st.lastText;
    const parts = {
      photo: field('receipt-photo', 'Photo of the receipt', photo, 'Lay it flat in good light, with every food line in the photo.'),
      pdf: field('receipt-pdf', 'Invoice or order PDF', pdf, 'Its text is read on this device. Only the text is sent, not the file.'),
      text: field('receipt-text', 'Receipt text', text, 'From an Amazon or Whole Foods order email, for example.'),
    };
    const status = h('p', { class: 'muted', role: 'status', 'aria-live': 'polite' });
    const error = h('p', { class: 'form-error', role: 'alert', hidden: true });
    const showWay = () => { for (const w of Object.keys(parts)) parts[w].hidden = w !== st.way; error.hidden = true; };
    seg.addEventListener('change', () => { st.way = $('input[name="receipt-way"]:checked', seg).value; showWay(); });
    body.append(list.length > 1 ? h('fieldset', { class: 'field' }, h('legend', {}, 'The receipt is a'), seg) : '',
      parts.photo, parts.pdf, parts.text,
      h('p', { class: 'hint' }, 'It goes only to the AI on your own network, never to a cloud AI, because a receipt can show a card number or a name. It is not kept.'),
      status, error);
    showWay();

    let jpeg = null;
    photo.addEventListener('change', () => { jpeg = null; error.hidden = true; });
    async function picture() {
      const f = photo.files && photo.files[0];
      if (!f) throw Object.assign(new Error('Choose a photo first.'), { status: 0 });
      if (!jpeg) jpeg = await KH.ai.prepareJpeg(f);
      return jpeg;
    }
    async function pdfText() {
      const f = pdf.files && pdf.files[0];
      if (!f) throw Object.assign(new Error('Choose a PDF first.'), { status: 0 });
      let doc;
      try { doc = await KH.pdfPages.open(f); } catch (e) {
        throw Object.assign(new Error(e && e.code === 'password' ? 'This PDF has a password. Save it without one, or paste its text.'
          : 'This PDF could not be opened. Paste its text instead.'), { status: 0 });
      }
      try {
        if (doc.numPages > MAX_PDF_PAGES) throw Object.assign(new Error(`This PDF has ${doc.numPages} pages. Paste the part with the food instead.`), { status: 0 });
        const pages = [];
        for (let n = 1; n <= doc.numPages; n += 1) pages.push(KH.pdfText.pageText(await doc.text(n)));
        const all = pages.join('\n\n').trim();
        if (!all) throw Object.assign(new Error('This PDF has no text, only pictures. Take a photo of it instead.'), { status: 0 });
        if (all.length > MAX_TEXT) throw Object.assign(new Error('This PDF is longer than one receipt. Paste the part with the food instead.'), { status: 0 });
        return all;
      } finally { doc.close(); }
    }
    const textCall = (body2, dry) => request('POST', `/api/ai/read-receipt-text${dry ? '?dry_run=true' : ''}`, { text: body2 }, { noQueue: true });
    async function send(readBtn, dry) {
      if (st.way === 'photo') {
        const blob = await picture();
        if (dry) return KH.ai.uploadPhoto('receipt', blob, true);
        return KH.ai.withConsent('photos', () => KH.ai.uploadPhoto('receipt', blob, false), () => KH.ai.uploadPhoto('receipt', blob, true), readBtn, 'photos');
      }
      let words;
      if (st.way === 'pdf') words = await pdfText();
      else {
        words = text.value.trim();
        if (!words) throw Object.assign(new Error('Paste the receipt text first.'), { status: 0 });
        st.lastText = text.value;
      }
      if (dry) return textCall(words, true);
      return KH.ai.withConsent('photos', () => textCall(words, false), () => textCall(words, true), readBtn, 'photos');
    }
    const whatBtn = btn('What will be sent?', 'link-btn', async () => {
      error.hidden = true;
      try { await KH.ai.showSent(await send(null, true), { trigger: whatBtn }); } catch (err) { if (!err.handled) { error.textContent = failText(err, 'This could not be shown.'); error.hidden = false; } }
    });
    const readBtn = btn('Read it', 'primary', async () => {
      error.hidden = true;
      readBtn.disabled = true;
      status.textContent = 'Reading the receipt… this can take a minute on your own AI.';
      let answer;
      try { answer = await send(readBtn, false); } catch (err) {
        if (turn !== st.turn) return;
        readBtn.disabled = false; status.textContent = '';
        if (!err.handled) { error.textContent = failText(err, 'The receipt could not be read.'); error.hidden = false; }
        return;
      }
      if (turn !== st.turn) return;
      readBtn.disabled = false; status.textContent = '';
      if (!answer) return; // the person said no to the consent sheet
      showLines(answer, ways);
    });
    body.append(whatBtn);
    foot.append(btn('Cancel', 'secondary', () => dlg.close()), readBtn);
  }

  // ---------------------------------------------------------------- 2. check the lines
  function showLines(answer, ways) {
    ++st.turn;
    const lines = (answer && Array.isArray(answer.lines)) ? answer.lines : [];
    const { body, foot } = fillSheet('What the receipt shows', answer.notice || 'Check each line before you save it.');
    if (!lines.length) {
      body.append(h('p', { class: 'empty-state' }, answer.message || 'No food lines were found.'));
      foot.append(btn('Try again', 'primary', () => showStart(ways)));
      return;
    }
    const store = h('input', { id: 'receipt-store', type: 'text', maxlength: String(R.LIMITS.store), autocomplete: 'off', value: answer.store || '' });
    const day = h('input', { id: 'receipt-day', type: 'date', min: R.OLDEST, max: util.addDays(util.todayStr(), 1), value: answer.date || util.todayStr() });
    const total = h('p', { class: 'receipt-total', role: 'status', 'aria-live': 'polite' });
    const rows = lines.map((ln, i) => {
      const tick = h('input', { type: 'checkbox', id: `receipt-line-${i}`, checked: ln.ticked !== false, 'aria-label': `Keep ${ln.name}` });
      const name = h('input', { type: 'text', id: `receipt-name-${i}`, maxlength: String(R.LIMITS.name), autocomplete: 'off', value: ln.name, 'aria-label': 'Name' });
      const price = h('input', { type: 'number', id: `receipt-price-${i}`, inputmode: 'decimal', min: '0', max: String(R.LIMITS.price), step: '0.01',
        value: Number(ln.price).toFixed(2), 'aria-label': `Price of ${ln.name}` });
      const food = h('select', { id: `receipt-food-${i}`, 'aria-label': `Food for ${ln.name}` },
        (ln.candidates || []).map((f, k) => h('option', { value: String(f.id), selected: k === 0 }, f.brand ? `${f.name} (${f.brand})` : f.name)),
        h('option', { value: '' }, 'No food'));
      const facts = h('div', {}); // the chosen food's numbers in one line (js/views/foodfacts.js)
      const showFacts = () => { const f = (ln.candidates || []).find((x) => String(x.id) === food.value && x.nutrients); facts.replaceChildren(...(f ? [KH.foodFacts.line(f)] : [])); };
      food.addEventListener('change', showFacts); showFacts();
      const bits = [];
      if (ln.amount && ln.unit) bits.push(`${ln.amount} ${ln.unit === 'pcs' ? 'pieces' : ln.unit}`);
      if (ln.discounted) bits.push('a discount is taken off');
      const row = h('div', { class: 'receipt-line' }, tick, h('div', { class: 'receipt-line-main' }, name,
        h('div', { class: 'receipt-line-row' }, h('span', { 'aria-hidden': 'true' }, '$'), price, food), facts,
        bits.length ? h('span', { class: 'hint' }, bits.join(' · ')) : null));
      return { ln, tick, name, price, food, row };
    });
    const sum = () => {
      let cents = 0, n = 0;
      for (const r of rows) {
        if (!r.tick.checked) continue;
        const c = R.toCents(Number(r.price.value));
        if (c != null) { cents += c; n += 1; }
      }
      total.textContent = n ? `${n} checked, ${R.money(cents)} in all.` : 'Nothing is checked.';
    };
    for (const r of rows) { r.tick.addEventListener('change', sum); r.price.addEventListener('input', sum); }
    sum();
    const toPantry = KH.views && KH.views.pantry && KH.views.pantry.receipt
      ? h('input', { type: 'checkbox', id: 'receipt-to-pantry' }) : null;
    const error = h('p', { class: 'form-error', role: 'alert', hidden: true });
    body.append(
      field('receipt-store', 'Store', store),
      field('receipt-day', 'Bought on', day),
      h('div', { class: 'receipt-lines' }, rows.map((r) => r.row)),
      total,
      ...(answer.dropped_notes || []).map((t) => h('p', { class: 'hint' }, t)),
      toPantry ? h('label', { class: 'check', for: 'receipt-to-pantry' }, toPantry, h('span', { class: 'check-text' }, 'Then add them to the pantry')) : '',
      error);

    const save = btn('Save prices', 'primary', async (e) => {
      const button = e.currentTarget;
      error.hidden = true;
      const chosen = rows.filter((r) => r.tick.checked);
      if (!chosen.length) { error.textContent = 'Check at least one line.'; error.hidden = false; return; }
      const items = [];
      for (const r of chosen) {
        const nm = R.cleanText(r.name.value, R.LIMITS.name);
        const cents = R.toCents(r.price.value === '' ? NaN : Number(r.price.value));
        if (!nm) { error.textContent = 'Each line needs a name.'; error.hidden = false; r.name.focus(); return; }
        if (cents == null) { error.textContent = `Check the price of ${nm}.`; error.hidden = false; r.price.focus(); return; }
        const item = { name: nm, price: cents / 100 };
        if (r.food.value) item.food_id = Number(r.food.value);
        if (r.ln.amount && r.ln.unit) { item.amount = r.ln.amount; item.unit = r.ln.unit; }
        items.push(item);
      }
      const payload = { store: R.cleanText(store.value, R.LIMITS.store), bought_on: day.value || util.todayStr(), source: 'receipt', items };
      button.disabled = true;
      try {
        await request('POST', '/api/prices', payload);
      } catch (err) {
        button.disabled = false;
        error.textContent = failText(err, 'The prices could not be saved.');
        error.hidden = false;
        return;
      }
      toast(items.length === 1 ? 'Saved 1 price.' : `Saved ${items.length} prices.`, 'ok');
      if (toPantry && toPantry.checked) {
        const drafts = chosen.map((r, k) => {
          const opt = r.food.selectedOptions[0];
          const draft = { name: items[k].name, food_id: items[k].food_id || null, food_name: items[k].food_id ? opt.textContent : null, packs: 1 };
          if (r.ln.amount && (r.ln.unit === 'g' || r.ln.unit === 'ml')) { draft.pack_g = r.ln.amount; draft.unit = r.ln.unit; }
          return { item: draft, candidates: r.ln.candidates || [] };
        });
        dlg.close();
        KH.views.pantry.receipt(st.trigger, st.home, st.items, drafts);
        return;
      }
      dlg.close();
    });
    foot.append(btn('Back', 'secondary', () => showStart(ways)), save);
  }

  // Open the sheet. `home` and `items` are the pantry page's, passed on to the pantry walk.
  async function open(trigger, home, items) {
    st.trigger = trigger || null; st.home = home; st.items = items || null;
    const ways = await offered();
    if (!ways.photo && !ways.text) { toast('Your server’s own AI cannot read receipts now.', 'info'); return; }
    showStart(ways);
    if (!dlg.open) sheets.open(dlg, trigger);
  }
  dlg.addEventListener('close', () => { ++st.turn; });

  KH.views = KH.views || {};
  KH.views.receipt = { open, offered };
})();
