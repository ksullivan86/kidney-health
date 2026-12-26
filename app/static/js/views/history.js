/* Kidney Diet Log — Health history (#history; design note 64): everything the person has recorded, over months and years.

   On top of the overview: the years at a glance, and an area page behind each (js/views/history_areas.js, design note 66).
   Five looks at the same numbers (GET /api/history, one number a day; the arithmetic is js/engine/history.js):
   * Overview: what changed most against the days before, and a tile per measure.
   * One measure: its chart, averages, days of the week, a calendar, what moved with it, every number in a table.
   * Compare: two measures one above the other on the same days, and against each other.
   * Before and after: every measure on each side of a day the person picks.
   * One day: everything recorded that day next to the usual.

   The page states what was recorded. It never says one thing caused another, never judges a number as good or bad, and never
   suggests an amount of anything. Only the signed-in person's own data; nothing here is sent to an AI. Two measures are never drawn on
   one chart with two scales. Every chart has its numbers in words or a table under it. All text goes in with h() children. */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, s, $, $$, clear, api, state, router } = KH;
  const H = KH.healthHistory;
  const { todayStr, addDays, parseDate } = KH.util;
  const view = $('#view-history');
  const body = $('#hh-body');
  const yearsBox = $('#hh-years');
  if (!view || !body || !yearsBox || !H || !KH.historyAreas) return;

  const GENERAL = !!(KH.brand && KH.brand.edition === 'general');
  const DATE = new Intl.DateTimeFormat('en-US', { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' });
  const DATE_SHORT = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric' });
  const DATE_YEAR = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  const MONTH = new Intl.DateTimeFormat('en-US', { month: 'short' });
  const MONTH_YEAR = new Intl.DateTimeFormat('en-US', { month: 'short', year: 'numeric' });
  const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  const NOT_CAUSE = 'Two things that move together are not proof that one causes the other.';
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

  // days and areaDays: how far back, 0 for everything. An area opens on everything.
  const my = { tab: 'overview', area: 'body', areaDays: 0, days: 90, measure: null, other: null, lag: 0, by: null, day: null, change: null, window: 30, data: null, req: 0, units: { weight: 'lb', glucose: 'mg' }, logs: [], changes: [], wanted: null, since: null };
  const TABS = ['overview', 'area', 'measure', 'compare', 'change', 'day'];
  // A measure the person can see here: the general edition has no kidney tests and no dialysis weights unless they hold data.
  const allowed = (meta) => !(GENERAL && meta.lab && meta.lab !== 'a1c');

  // ---- where we are: #history/<tab>/<what> --------------------------------------------------------------------------------
  function placeOf() {
    if (my.tab === 'area') return `area/${my.area}`;
    if (my.tab === 'measure') return `measure/${my.measure || ''}`;
    if (my.tab === 'compare') return `compare/${my.measure || ''}/${my.other || ''}`;
    if (my.tab === 'change') return `change/${my.change || ''}`;
    if (my.tab === 'day') return `day/${my.day || ''}`;
    return 'overview';
  }
  function readPlace() {
    const [name, tab, a, b] = location.hash.replace('#', '').split('/');
    if (name !== 'history' || !TABS.includes(tab)) return;
    my.tab = tab;
    if (tab === 'area' && Object.prototype.hasOwnProperty.call(areas.AREAS, a || '')) my.area = a;
    const iso = /^\d{4}-\d{2}-\d{2}$/;
    if (tab === 'measure' || tab === 'compare') { if (H.BY_KEY[a]) my.measure = a; else if (/^pep_/.test(a || '')) my.wanted = a; if (H.BY_KEY[b]) my.other = b; }
    if (tab === 'change' && iso.test(a || '')) my.change = a;
    if (tab === 'day' && iso.test(a || '')) my.day = a;
  }
  function writePlace(push) {
    const url = `#history/${placeOf()}`;
    try { if (location.hash !== url) { if (push) history.pushState(null, '', url); else history.replaceState(null, '', url); } } catch (e) { /* sandboxed frame */ }
  }
  /** Go to a look of the page. Back returns to the one before. */
  function go(changes, { focus = false } = {}) {
    Object.assign(my, changes);
    writePlace(true);
    show();
    if (focus) { window.scrollTo({ top: 0 }); $('#hh-title').focus({ preventScroll: true }); }
  }
  window.addEventListener('popstate', () => {
    if (state.view !== 'history' || location.hash.replace('#', '').split('/')[0] !== 'history') return;
    readPlace();
    show();
  });

  // ---- the numbers --------------------------------------------------------------------------------------------------------
  const col = (key) => my.data.t.columns[key];
  const range = () => (my.tab === 'area' ? my.areaDays : my.days);
  const from = () => (range() ? Math.max(0, my.data.t.days - range()) : 0);
  const iso = (n) => H.isoOf(my.data.t.origin + n);
  const place = (day) => H.dayNumber(day) - my.data.t.origin;
  const when = (n, f = DATE) => f.format(parseDate(iso(n)));
  const fmt = (meta, v, o) => H.format(meta, v, my.units, o);
  const averageFmt = (meta, v, o = {}) => fmt(meta, v, { ...o, extra: meta.group === 'journal' ? 0 : o.extra || 0 });
  const measuresHere = (inRange = true) => H.MEASURES.filter((x) => allowed(x) && col(x.key) && (!inRange || H.present(col(x.key), from()).length));
  const rangeWords = () => (my.days ? `the last ${my.days === 365 ? 'year' : my.days === 182 ? '6 months' : `${my.days} days`}` : 'all your days');

  async function readUnits() {
    if (state.weightUnit) my.units.weight = state.weightUnit;
    else {
      try {
        const res = await api.mySettings();
        const item = res && res.settings ? res.settings['user.units.weight'] : null;
        if (item) { my.units.weight = item.value === 'kg' ? 'kg' : 'lb'; state.weightUnit = my.units.weight; }
      } catch (e) { /* pounds, as everywhere until the server says otherwise */ }
    }
    try { my.units.glucose = localStorage.getItem('kh.glucoseUnit') === 'mmol' ? 'mmol' : 'mg'; } catch (e) { /* private mode */ }
  }
  // Every peptide log of the person (design note 65), empty when there are none or they cannot be read.
  const peptideLogs = (today) => api.peptides(addDays(today, -3650), today).then((res) => res.logs || [], () => []);
  const withPeptides = (t, logs) => (logs.length ? H.addPeptides(t, logs) : H.addPeptides(t, []));
  // The chosen days and as many before them, so every average has something to be set against.
  async function load() {
    const req = ++my.req;
    const today = todayStr(), days = range();
    my.data = null;
    $('#hh-range-text').textContent = '';
    clear(body).append(h('p', { class: 'card empty-state', role: 'status' }, 'Loading your history…'));
    try {
      const [answer, logs] = await Promise.all([api.history(days ? addDays(today, -(days * 2 - 1)) : null, today), peptideLogs(today), readUnits()]);
      if (req !== my.req) return;
      const t = withPeptides(H.table(answer, today), logs);
      my.logs = logs;
      my.changes = H.changes(logs);
      if (my.wanted && H.BY_KEY[my.wanted]) my.measure = my.wanted; // a place in the address that names a peptide, now that it is known
      my.wanted = null;
      my.data = { answer, t, days, today };
      show();
    } catch (e) {
      if (req !== my.req) return;
      clear(body).append(h('section', { class: 'card' }, h('p', { class: 'empty-state', role: 'status' }, 'Your history could not be loaded. It needs a connection to your server.'),
        h('button', { class: 'btn secondary', type: 'button', onclick: () => load() }, 'Try again')));
      if (e && e.status && !e.handled) console.warn('Health history:', e);
    }
  }

  // ---- charts -------------------------------------------------------------------------------------------------------------
  const width = (box = body) => Math.max(260, Math.floor((box.clientWidth || body.clientWidth || 340) - 28));
  const linePath = (points) => { // null breaks the line
    let d = '', open = false;
    for (const p of points) { if (!p) { open = false; continue; } d += `${open ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`; open = true; }
    return d;
  };
  // Places for the date labels: at least 56 px apart, on month or year starts when the stretch is long.
  function dateLabels(first, last, x) {
    const out = [];
    const span = last - first + 1;
    if (span <= 62) {
      const step = Math.max(1, Math.ceil(56 / Math.max(0.1, x(first + 1) - x(first))));
      for (let n = last; n >= first; n -= step) out.push([n, when(n, DATE_SHORT)]);
      return out;
    }
    let lastX = -Infinity;
    if (span > 800) { // years: a label on each January, as many as fit
      for (let n = first; n <= last; n += 1) if (iso(n).endsWith('-01-01') && x(n) - lastX >= 42) { out.push([n, iso(n).slice(0, 4)]); lastX = x(n); }
      return out;
    }
    for (let n = first; n <= last; n += 1) {
      const d = iso(n);
      if (!d.endsWith('-01') || x(n) - lastX < 56) continue;
      out.push([n, (d.slice(5, 7) === '01' ? MONTH_YEAR : MONTH).format(parseDate(d))]);
      lastX = x(n);
    }
    return out;
  }
  const SEVERITY = { 1: 'Mild', 2: 'Moderate', 3: 'Severe' };
  const tickText = (v, step) => (step >= 1 ? new Intl.NumberFormat('en-US').format(Math.round(v)) : v.toFixed(step >= 0.1 ? 1 : 2));

  /** One measure over time. `points`: [{ n (its place on the x axis), v (stored value), text }]. `line`: [{ n, v }] or null breaks.
      Under it, the day under the finger, the pointer or the arrow keys is read out in words (`readout`). */
  function timeChart({ meta, points, line, first, last, w, height = 210, readout, onPick, marks = [], label }) {
    const values = points.map((p) => H.shown(meta, p.v, my.units)).concat((line || []).filter(Boolean).map((p) => H.shown(meta, p.v, my.units)));
    const severity = meta.group === 'journal' && meta.sparse;
    const dom = severity ? { min: 1, max: 3, step: 1, ticks: [1, 2, 3] } : KH.bodyUi.domainOf(values);
    const pad = { l: severity ? 62 : 46, r: 12, t: 12, b: 24 };
    const x = (n) => pad.l + ((n - first + 0.5) / (last - first + 1)) * (w - pad.l - pad.r);
    const y = (v) => pad.t + (1 - (H.shown(meta, v, my.units) - dom.min) / (dom.max - dom.min || 1)) * (height - pad.t - pad.b);
    const yRaw = (v) => pad.t + (1 - (v - dom.min) / (dom.max - dom.min || 1)) * (height - pad.t - pad.b);
    const svg = s('svg', { class: 'chart-svg hh-chart', viewBox: `0 0 ${w} ${height}`, width: w, height, role: 'group', tabindex: points.length ? 0 : null,
      'aria-label': `${label || meta.label}, ${plural(points.length, 'point', 'points')} from ${when(first)} to ${when(last)}. Use the left and right arrow keys to read them.` });
    for (const tick of dom.ticks) {
      svg.append(s('line', { class: 'axis', x1: pad.l, x2: w - pad.r, y1: yRaw(tick), y2: yRaw(tick) }),
        s('text', { x: pad.l - 6, y: yRaw(tick) + 3.5, 'text-anchor': 'end' }, severity ? SEVERITY[tick] : tickText(tick, dom.step)));
    }
    for (const [n, text] of dateLabels(first, last, x)) {
      const at = x(n);
      svg.append(s('text', { x: Math.min(w - pad.r, Math.max(pad.l, at)), y: height - 6, 'text-anchor': at > w - 34 ? 'end' : at < pad.l + 18 ? 'start' : 'middle' }, text));
    }
    for (const mark of marks) if (mark.n >= first && mark.n <= last) {
      const at = x(mark.n - 0.5);
      svg.append(s('line', { class: 'target', x1: at, x2: at, y1: pad.t, y2: height - pad.b }, s('title', {}, mark.text)));
    }
    const faint = !!line;
    const r = faint ? Math.max(1.5, Math.min(3.5, (w - pad.l - pad.r) / (last - first + 1) / 2.4)) : 4;
    for (const p of points) svg.append(s('circle', { class: faint ? 'hh-dot faint' : 'hh-dot', cx: x(p.n).toFixed(1), cy: y(p.v).toFixed(1), r }));
    if (line) svg.append(s('path', { class: 'hh-line', d: linePath(line.map((p) => p && [x(p.n), y(p.v)])) }));
    else if (points.length > 1 && !meta.sparse) svg.append(s('path', { class: 'hh-line', d: linePath(points.flatMap((p) => (p.gap ? [null, [x(p.n), y(p.v)]] : [[x(p.n), y(p.v)]]))) }));
    const cross = s('line', { class: 'hh-cross', y1: pad.t, y2: height - pad.b, x1: 0, x2: 0, visibility: 'hidden' });
    const dot = s('circle', { class: 'hh-dot picked', r: 5, visibility: 'hidden' });
    svg.append(cross, dot);
    let at = -1;
    const show = (i, tell = true) => {
      if (i < 0 || i >= points.length || i === at) return;
      at = i;
      const p = points[i];
      for (const [k, v] of [['x1', x(p.n)], ['x2', x(p.n)]]) cross.setAttribute(k, v.toFixed(1));
      dot.setAttribute('cx', x(p.n).toFixed(1)); dot.setAttribute('cy', y(p.v).toFixed(1));
      cross.setAttribute('visibility', 'visible'); dot.setAttribute('visibility', 'visible');
      if (readout) readout(p);
      if (tell && onPick) onPick(p);
    };
    const nearest = (n) => { let best = -1; points.forEach((p, i) => { if (best < 0 || Math.abs(p.n - n) < Math.abs(points[best].n - n)) best = i; }); return best; };
    const under = (ev) => {
      const box = svg.getBoundingClientRect();
      const px = ((ev.clientX - box.left) / (box.width || 1)) * w;
      return nearest(((px - pad.l) / (w - pad.l - pad.r)) * (last - first + 1) + first - 0.5);
    };
    svg.addEventListener('pointerdown', (ev) => show(under(ev)));
    svg.addEventListener('pointermove', (ev) => { if (ev.pointerType === 'mouse' || ev.buttons) show(under(ev)); });
    svg.addEventListener('keydown', (ev) => {
      const to = { ArrowLeft: at < 0 ? points.length - 1 : at - 1, ArrowRight: at + 1, Home: 0, End: points.length - 1 }[ev.key];
      if (to == null) return;
      ev.preventDefault();
      show(Math.max(0, Math.min(points.length - 1, to)));
    });
    svg.hhShow = (n) => { const i = points.findIndex((p) => p.n === n); if (i >= 0) show(i, false); };
    return svg;
  }

  // A small line for a tile: the average of about 14 equal stretches.
  function sparkline(meta) {
    const c = col(meta.key), start = from(), span = c.length - start, parts = Math.min(14, span);
    const v = Array.from({ length: parts }, (_, i) => H.mean(H.present(c, start + Math.floor((i * span) / parts), start + Math.floor(((i + 1) * span) / parts))));
    const some = v.filter((q) => q != null);
    const low = Math.min(...some), high = Math.max(...some);
    const pts = v.map((q, i) => (q == null ? null : [3 + (i / Math.max(1, parts - 1)) * 94, high === low ? 14 : 25 - ((q - low) / (high - low)) * 22]));
    const svg = s('svg', { class: 'hh-spark', viewBox: '0 0 100 28', 'aria-hidden': 'true', focusable: 'false', preserveAspectRatio: 'none' }, s('path', { class: 'hh-line', d: linePath(pts.filter(Boolean)) }));
    return some.length > 1 ? svg : h('span', { class: 'hh-spark' });
  }

  // ---- Overview -----------------------------------------------------------------------------------------------------------
  // This stretch against the same number of days before it (never for All: there is nothing before).
  const change = (key) => (my.days ? H.compare(H.present(col(key), Math.max(0, from() - my.days), from()), H.present(col(key), from())) : null);
  const changeWords = (meta, c) => (Number(H.shown(meta, Math.abs(c.change), my.units, true).toFixed(H.digitsOf(meta, my.units))) === 0 && !meta.duration ? 'about the same'
    : `${c.change > 0 ? 'up' : 'down'} ${fmt(meta, Math.abs(c.change), { diff: true }).replace('+', '').replace(/ of \d+$/, '')}`);

  function drawOverview() {
    const here = measuresHere();
    if (!here.length) { body.append(emptyCard()); return; }
    const found = here.filter((x) => !x.sparse && !x.detail).map((x) => [x, change(x.key)]).filter(([, c]) => c && c.clear).sort((a, b) => b[1].size - a[1].size);
    const moved = found.filter(([x], i) => found.slice(0, i).filter(([y]) => y.family === x.family).length < 2).slice(0, 4); // calories, fat and carbohydrate move together: two of a kind are enough
    if (my.days) {
      body.append(h('section', { class: 'card', 'aria-labelledby': 'hh-moved-h' }, h('h2', { class: 'card-title', id: 'hh-moved-h' }, 'What changed most'),
        moved.length ? h('ul', { class: 'hh-list' }, moved.map(([x, c]) => h('li', {}, h('button', { class: 'hh-row', type: 'button', onclick: () => go({ tab: 'measure', measure: x.key }, { focus: true }) },
          h('span', { class: 'hh-row-main' }, h('b', {}, x.label), h('span', {}, `${averageFmt(x, c.a.mean)} → ${averageFmt(x, c.b.mean)}`)),
          h('span', { class: 'hh-row-side' }, changeWords(x, c)))))) : h('p', { class: 'muted' }, 'Nothing moved more than its usual ups and downs.'),
        h('p', { class: 'muted small' }, `Averages of ${rangeWords()} against the same number of days before.`)));
    }
    for (const [group, name] of H.GROUPS) {
      const list = here.filter((x) => x.group === group && !x.detail);
      if (!list.length) continue;
      body.append(h('section', { class: 'hh-group', 'aria-labelledby': `hh-g-${group}` }, h('h2', { class: 'hh-group-h', id: `hh-g-${group}` }, name),
        h('div', { class: 'hh-tiles' }, list.map(tile))));
    }
    if (!here.some((x) => x.group === 'recovery' && x.key !== 'sleep_level')) {
      body.append(h('p', { class: 'muted small' }, 'Sleep, recovery and activity show here once a Whoop is connected. ',
        h('button', { class: 'link-btn', type: 'button', onclick: () => router.show('settings') }, 'Open Settings')));
    }
  }
  function tile(meta) {
    const c = col(meta.key);
    const st = H.stats(c, from());
    const plainDays = plural(st.n, 'day', 'days');
    const diff = meta.sparse ? null : change(meta.key);
    const main = meta.sparse ? (meta.lab || meta.peptide ? fmt(meta, H.present(c, from()).pop()) : plainDays) : averageFmt(meta, st.mean, { diff: !!meta.signed });
    return h('button', { class: 'card hh-tile', type: 'button', onclick: () => go({ tab: 'measure', measure: meta.key, by: null }, { focus: true }) },
      h('span', { class: 'hh-tile-name' }, meta.label), h('span', { class: 'hh-tile-value' }, main),
      sparkline(meta),
      h('span', { class: 'hh-tile-foot' }, meta.lab ? `latest of ${plural(st.n, 'result', 'results')}` : meta.peptide ? `latest, ${plainDays} logged` : meta.sparse ? 'recorded' : diff ? changeWords(meta, diff) : `${plural(st.n, 'day', 'days')} recorded`));
  }
  function emptyCard() {
    return h('section', { class: 'card empty-state' }, h('p', {}, my.data.answer.first && my.days ? 'Nothing was recorded in this stretch. Try a longer one.'
      : 'Nothing is recorded yet. This page fills in as you log food, weight and blood pressure, or connect Withings or Whoop in Settings.'));
  }

  // ---- pickers ------------------------------------------------------------------------------------------------------------
  function picker(id, label, value, list, onChange) {
    const sel = h('select', { id });
    for (const [group, name] of H.GROUPS) {
      const inGroup = list.filter((x) => x.group === group);
      if (inGroup.length) sel.append(h('optgroup', { label: name }, inGroup.map((x) => h('option', { value: x.key, selected: x.key === value ? '' : null }, x.label))));
    }
    sel.value = value;
    sel.addEventListener('change', () => { onChange(sel.value); const next = document.getElementById(id); if (next) next.focus(); });
    return h('div', { class: 'field hh-pick' }, h('label', { for: id }, label), sel);
  }
  function choice(label, options, value, onChange) {
    return h('div', { class: 'segmented small-seg hh-choice', role: 'group', 'aria-label': label }, options.map(([v, text]) => h('button', { type: 'button', class: 'seg',
      'aria-pressed': v === value ? 'true' : 'false', onclick: () => onChange(v) }, text)));
  }
  function chosen(list) {
    if (!list.some((x) => x.key === my.measure)) my.measure = (list.find((x) => x.key === 'weight_kg') || list[0]).key;
    return H.BY_KEY[my.measure];
  }

  // ---- One measure --------------------------------------------------------------------------------------------------------
  const pointsOf = (key, first, by) => {
    const c = col(key), meta = H.BY_KEY[key], missing = my.data.t.missing[key];
    if (by === 'day') {
      const out = [];
      for (let n = first; n < c.length; n += 1) {
        if (c[n] == null) continue;
        const without = missing && missing.get(n);
        out.push({ n, v: c[n], text: `${when(n)}: ${fmt(meta, c[n])}${without ? ` or more (${plural(without, 'food does', 'foods do')} not list it)` : ''}` });
      }
      return out;
    }
    return H.buckets(c, my.data.t.origin, by, first).map((b, i, all) => ({ ...b, gap: i > 0 && !all[i - 1].n })).filter((b) => b.n).map((b) => ({ gap: b.gap, n: (b.from + b.to) / 2, v: b.mean, from: b.from, to: b.to,
      text: `${by === 'week' ? `${when(b.from, DATE_SHORT)} to ${when(b.to, DATE_YEAR)}` : MONTH_YEAR.format(parseDate(iso(b.from)))}: average ${averageFmt(meta, b.mean)} over ${plural(b.n, 'day', 'days')}` }));
  };
  const autoBy = (meta, days) => (meta.sparse || days <= 200 ? 'day' : days <= 800 ? 'week' : 'month');

  function drawMeasure() {
    const here = measuresHere();
    if (!here.length) { body.append(emptyCard()); return; }
    const meta = chosen(here);
    const c = col(meta.key), first = from(), st = H.stats(c, first);
    writePlace(false);
    const span = c.length - first;
    const by = my.by && !meta.sparse ? my.by : autoBy(meta, span);
    const points = pointsOf(meta.key, first, by);
    const roll = by === 'day' && !meta.sparse ? H.rolling(c).map((v, n) => (v == null || n < first ? null : { n, v })) : null;
    const read = h('p', { class: 'hh-readout', role: 'status' }, points.length ? 'Touch the chart to read a day.' : '');
    const dayBtn = h('button', { class: 'link-btn', type: 'button', hidden: true }, 'See this day');
    const chart = timeChart({ meta, points, line: roll, first, last: c.length - 1, w: width(),
      marks: meta.peptide ? [] : marksHere(),
      readout: (p) => { read.textContent = p.text; dayBtn.hidden = by !== 'day'; dayBtn.onclick = () => go({ tab: 'day', day: iso(p.n) }, { focus: true }); } });
    body.append(h('section', { class: 'card', 'aria-labelledby': 'hh-m-h' },
      h('div', { class: 'hh-controls' }, picker('hh-measure', 'Measure', meta.key, here, (v) => go({ measure: v, by: null })),
        meta.sparse ? null : choice('One point for each', [['day', 'Day'], ['week', 'Week'], ['month', 'Month']], by, (v) => go({ by: v }))),
      h('h2', { class: 'card-title', id: 'hh-m-h' }, `${meta.label} (${H.unitOf(meta, my.units)})`),
      chart, h('div', { class: 'hh-read' }, read, dayBtn),
      roll ? h('p', { class: 'muted small' }, 'Dots are days. The line is the average of each day and the six before it.') : null,
      meta.peptide ? null : marksLine(),
      my.data.t.otherUnits[meta.key] ? h('p', { class: 'muted small' }, `${plural(my.data.t.otherUnits[meta.key], 'log', 'logs')} in another unit not shown. The app does not convert units.`) : null,
      meta.sum ? h('p', { class: 'muted small' }, 'Today is left out until the day is over.') : null));

    const diff = change(meta.key), slope = meta.sparse ? null : H.slopePerWeek(c, first);
    const without = my.data.t.missing[meta.key];
    const partDays = without ? [...without.keys()].filter((n) => n >= first).length : 0;
    const facts = [['Days recorded', `${st.n} of ${span}`]];
    if (!meta.sparse || meta.lab) {
      facts.push(['Average', averageFmt(meta, st.mean)], ['Middle value', fmt(meta, st.median)]);
      if (st.n >= 8) facts.push(['Half of your days are between', `${fmt(meta, st.q1, { unit: !!meta.duration })} and ${fmt(meta, st.q3)}`]);
      facts.push(['Lowest', `${fmt(meta, c[st.low])}, ${when(st.low, DATE_YEAR)}`], ['Highest', `${fmt(meta, c[st.high])}, ${when(st.high, DATE_YEAR)}`]);
    }
    if (slope != null) facts.push(['Direction', `${fmt(meta, slope, { diff: true, extra: meta.weight ? 1 : 0 })} a week`]);
    if (diff && !meta.sparse) facts.push([`Against the ${my.days} days before`, `${fmt(meta, diff.change, { diff: true })}${diff.clear ? '' : ', within its usual ups and downs'}`]);
    body.append(h('section', { class: 'card', 'aria-labelledby': 'hh-n-h' }, h('h2', { class: 'card-title', id: 'hh-n-h' }, 'In numbers'),
      h('dl', { class: 'hh-facts' }, facts.map(([k, v]) => h('div', {}, h('dt', {}, k), h('dd', {}, v)))),
      partDays ? h('p', { class: 'muted small' }, `On ${plural(partDays, 'day', 'days')} some foods do not list ${meta.label.toLowerCase()}, so the real numbers may be higher.`) : null));

    if (meta.lab) { body.append(tableCard(meta, points)); return; }
    if (meta.peptide) { const since = sinceCard(meta); if (since) body.append(since); }
    if (meta.sparse || meta.key === 'workout_minutes') body.append(splitCard(meta));
    if (!meta.sparse) {
      if (st.n >= 14) body.append(weekdayCard(meta, first));
      body.append(calendarCard(meta));
      body.append(movesCard(meta));
    }
    body.append(tableCard(meta, points));
  }

  // ---- peptides on the charts ---------------------------------------------------------------------------------------------
  // A dashed line on the day a peptide was first logged or its amount changed. Under the chart each one is a button to Before and after.
  const changesHere = () => my.changes.filter((c) => place(c.date) >= from() && place(c.date) < my.data.t.days);
  const marksHere = () => changesHere().map((c) => ({ n: place(c.date), text: `${c.text}, ${DATE_YEAR.format(parseDate(c.date))}` }));
  function changeButtons(list) {
    return list.map((c) => h('button', { class: 'link-btn', type: 'button', onclick: () => go({ tab: 'change', change: c.date }, { focus: true }) }, `${c.text}, ${DATE_SHORT.format(parseDate(c.date))}`));
  }
  function marksLine() {
    const list = changesHere().slice(-6);
    return list.length ? h('p', { class: 'hh-marks small' }, h('span', { class: 'muted' }, 'Dashed lines:'), changeButtons(list)) : null;
  }
  // One measure by how long ago the last log was: the day itself, a day later, and so on until the next is usual.
  function sinceCard(meta) {
    const inRange = columnsInRange(), marks = inRange[meta.key];
    const gap = H.usualGap(marks);
    if (!gap || gap < 2) return null;
    const last = Math.min(gap, 14) - 1;
    const list = H.MEASURES.filter((x) => allowed(x) && !x.sparse && inRange[x.key] && H.daysSince(inRange[x.key], marks, last).filter((d) => d.n >= 3).length >= 2);
    if (!list.length) return null;
    const x = list.find((q) => q.key === my.since) || list.find((q) => q.key === 'calories_kcal') || list[0];
    const days = H.daysSince(inRange[x.key], marks, last);
    const some = days.filter((d) => d.n >= 3).map((d) => H.shown(x, d.mean, my.units));
    const zero = x.sum && !x.signed, low = zero ? 0 : Math.min(...some), high = Math.max(...some);
    const at = (d) => (((H.shown(x, d.mean, my.units) - low) / (high - low || 1)) * 100).toFixed(1);
    return h('section', { class: 'card', 'aria-labelledby': 'hh-q-h' }, h('h2', { class: 'card-title', id: 'hh-q-h' }, 'Days after a log'),
      h('div', { class: 'hh-controls' }, picker('hh-since', 'Measure', x.key, list, (v) => go({ since: v }))),
      h('ul', { class: 'hh-bars hh-since' }, days.map((d) => h('li', {}, h('span', { class: 'hh-bar-name' }, d.since === 0 ? 'Same day' : `${d.since} ${d.since === 1 ? 'day' : 'days'} after`),
        h('span', { class: `hh-bar-track${zero ? '' : ' dots'}`, 'aria-hidden': 'true' }, d.n < 3 ? null : h('span', zero ? { class: 'hh-bar-fill', style: `width:${at(d)}%` } : { class: 'hh-bar-dot', style: `left:${at(d)}%` })),
        h('span', { class: 'hh-bar-value' }, d.n < 3 ? 'too few days' : averageFmt(x, d.mean))))),
      h('p', { class: 'muted small' }, `Averages of ${rangeWords()}.${zero ? '' : ' The dots run from the lowest on the left to the highest on the right.'} ${NOT_CAUSE}`));
  }

  function weekdayCard(meta, first) {
    const days = H.weekdays(col(meta.key), my.data.t.origin, first);
    const shown = days.map((d) => (d.mean == null ? null : H.shown(meta, d.mean, my.units)));
    const some = shown.filter((v) => v != null);
    const low = Math.min(...some), high = Math.max(...some);
    const zero = meta.sum && !meta.signed, base = zero ? 0 : low; // a bar starts at zero; a measure that never gets near it is a dot on a line
    return h('section', { class: 'card', 'aria-labelledby': 'hh-w-h' }, h('h2', { class: 'card-title', id: 'hh-w-h' }, 'By day of the week'),
      h('ul', { class: 'hh-bars' }, days.map((d, i) => h('li', {}, h('span', { class: 'hh-bar-name' }, WEEKDAYS[i]),
        h('span', { class: `hh-bar-track${zero ? '' : ' dots'}`, 'aria-hidden': 'true' }, d.mean == null ? null : zero ? h('span', { class: 'hh-bar-fill', style: `width:${((shown[i] / (high || 1)) * 100).toFixed(1)}%` })
          : h('span', { class: 'hh-bar-dot', style: `left:${(((shown[i] - base) / (high - base || 1)) * 100).toFixed(1)}%` })),
        h('span', { class: 'hh-bar-value' }, averageFmt(meta, d.mean))))),
      zero ? null : h('p', { class: 'muted small' }, 'The dots run from the lowest day on the left to the highest on the right.'));
  }

  // The last year at most, a square a day, darker for a higher number.
  function calendarCard(meta) {
    const c = col(meta.key), t = my.data.t;
    const first = Math.max(from(), c.length - 371);
    const values = H.present(c, first).sort((a, b) => a - b);
    const edges = [0.2, 0.4, 0.6, 0.8].map((q) => H.quantile(values, q));
    const levelOf = (v) => 1 + edges.filter((e) => v > e).length;
    const lead = H.weekdayOf(t.origin + first), weeks = Math.ceil((c.length - first + lead) / 7), size = 15, left = 30, top = 16;
    const read = h('p', { class: 'hh-readout', role: 'status' }, 'Touch a square to read that day.');
    const btn = h('button', { class: 'link-btn', type: 'button', hidden: true }, 'See this day');
    const svg = s('svg', { class: 'chart-svg hh-cal', viewBox: `0 0 ${left + weeks * size} ${top + 7 * size}`, width: left + weeks * size, height: top + 7 * size, role: 'img',
      'aria-label': `Calendar of ${meta.label}. The table below has every number.` });
    [0, 2, 4, 6].forEach((d) => svg.append(s('text', { x: 0, y: top + d * size + 11 }, WEEKDAYS[d])));
    let lastLabel = -9;
    for (let n = first; n < c.length; n += 1) {
      const cell = n - first + lead, week = Math.floor(cell / 7), day = iso(n);
      if (day.endsWith('-01') && week - lastLabel >= 3) { svg.append(s('text', { x: left + week * size, y: 11 }, MONTH.format(parseDate(day)))); lastLabel = week; }
      const square = s('rect', { class: c[n] == null ? 'hh-cell none' : `hh-cell l${levelOf(c[n])}`, x: left + week * size, y: top + (cell % 7) * size, width: size - 2, height: size - 2, rx: 3 });
      square.append(s('title', {}, `${when(n)}: ${c[n] == null ? 'nothing recorded' : fmt(meta, c[n])}`));
      square.dataset.n = String(n);
      svg.append(square);
    }
    svg.addEventListener('click', (ev) => {
      const n = ev.target && ev.target.dataset ? Number(ev.target.dataset.n) : NaN;
      if (!Number.isFinite(n) || ev.target.dataset.n == null) return;
      read.textContent = `${when(n)}: ${c[n] == null ? 'nothing recorded' : fmt(meta, c[n])}`;
      btn.hidden = false;
      btn.onclick = () => go({ tab: 'day', day: iso(n) }, { focus: true });
    });
    const scroller = h('div', { class: 'hh-scroll', tabindex: '0', role: 'region', 'aria-label': `Calendar of ${meta.label}` }, svg);
    requestAnimationFrame(() => { scroller.scrollLeft = scroller.scrollWidth; });
    const key = s('svg', { class: 'hh-cal-key', viewBox: '0 0 75 13', width: 75, height: 13, 'aria-hidden': 'true', focusable: 'false' },
      [1, 2, 3, 4, 5].map((l, i) => s('rect', { class: `hh-cell l${l}`, x: i * 15, y: 0, width: 13, height: 13, rx: 3 })));
    return h('section', { class: 'card', 'aria-labelledby': 'hh-c-h' }, h('h2', { class: 'card-title', id: 'hh-c-h' }, 'Calendar'), scroller,
      h('p', { class: 'hh-cal-legend muted small' }, 'Lower', key, 'Higher'), h('div', { class: 'hh-read' }, read, btn));
  }

  // "the same day", "the next day", "the day before", seen from the first measure.
  const LAGS = [[-1, 'Day before'], [0, 'Same day'], [1, 'Next day']];
  function togetherWords(a, b, r, lag) {
    const time = lag === 1 ? ' the next day' : lag === -1 ? ' the day before' : '';
    return `When ${a.label} was higher, ${b.label}${time} tended to be ${r > 0 ? 'higher' : 'lower'}.`;
  }
  function movesCard(meta) {
    const found = H.movesWith(columnsInRange(), meta.key).filter((q) => allowed(H.BY_KEY[q.key]));
    return h('section', { class: 'card', 'aria-labelledby': 'hh-t-h' }, h('h2', { class: 'card-title', id: 'hh-t-h' }, 'What moved with it'),
      found.length ? h('ul', { class: 'hh-list' }, found.map((q) => { const other = H.BY_KEY[q.key]; return h('li', {}, h('button', { class: 'hh-row', type: 'button',
        onclick: () => go({ tab: 'compare', measure: meta.key, other: q.key, lag: q.lag }, { focus: true }) },
      h('span', { class: 'hh-row-main' }, h('b', {}, other.label), h('span', {}, togetherWords(meta, other, q.r, q.lag))), h('span', { class: 'hh-row-side' }, `${q.strength}, ${q.n} days`))); }))
        : h('p', { class: 'muted' }, `Nothing stood out from chance in ${rangeWords()}. It takes at least ${H.LIMITS.pairs} days with both numbers.`),
      h('p', { class: 'muted small' }, NOT_CAUSE));
  }
  const columnsInRange = () => Object.fromEntries(Object.entries(my.data.t.columns).map(([k, c]) => [k, c.slice(from())]));

  // Days with a symptom or a workout against the other days.
  function splitCard(meta) {
    const inRange = columnsInRange(), mine = inRange[meta.key];
    const start = meta.peptide ? mine.findIndex((v) => v != null) : 0; // the time before a first log is not "other days": see Before and after for that
    const mark = mine.map((v, i) => (i < start ? null : meta.sparse ? v != null : v == null ? null : v > 0));
    const word = meta.peptide ? `with ${meta.label}` : meta.sparse ? `with ${meta.label.toLowerCase()}` : 'with a workout';
    const rows = H.MEASURES.filter((x) => allowed(x) && !x.sparse && x.family !== meta.family && inRange[x.key] && !(x.from || []).includes(meta.family))
      .map((x) => [x, H.split(inRange[x.key], mark)]).filter(([, q]) => q).sort((a, b) => Number(b[1].clear) - Number(a[1].clear) || b[1].size - a[1].size);
    return h('section', { class: 'card', 'aria-labelledby': 'hh-s-h' }, h('h2', { class: 'card-title', id: 'hh-s-h' }, `Days ${word}`),
      rows.length ? twoColumns(rows, 'Other days', `Days ${word}`) : h('p', { class: 'muted' }, `It takes at least ${H.LIMITS.compare} days of each kind to compare.`),
      h('p', { class: 'muted small' }, meta.sparse ? `${meta.peptide ? 'The days you logged it, against the other days since your first log here. A' : 'A'} day with no entry counts as an other day. ${NOT_CAUSE}` : NOT_CAUSE));
  }
  // Rows of [measure, compare()]: two averages and the change. The ones that changed more than usual first, the rest folded away.
  function twoColumns(rows, nameA, nameB) {
    const clearOnes = rows.filter(([, q]) => q.clear), rest = rows.filter(([, q]) => !q.clear);
    return h('div', {}, clearOnes.length ? twoTable(clearOnes, nameA, nameB, 'Changed more than usual') : h('p', { class: 'muted' }, 'Nothing changed more than its usual ups and downs.'),
      rest.length ? h('details', { class: 'inline-details' }, h('summary', {}, `Within the usual ups and downs (${rest.length})`), twoTable(rest, nameA, nameB, 'Within the usual ups and downs')) : null);
  }
  function twoTable(rows, nameA, nameB, label) {
    const number = (x, v, o) => averageFmt(x, v, { unit: !!x.duration, ...o });
    const side = (x, q) => h('td', { class: 'num' }, number(x, q.mean), h('small', {}, plural(q.n, 'day', 'days')));
    return h('div', { class: 'hh-scroll', tabindex: '0', role: 'region', 'aria-label': label }, h('table', { class: 'data-table hh-two' },
      h('thead', {}, h('tr', {}, ['Measure', nameA, nameB, 'Change'].map((t, i) => h('th', { scope: 'col', class: i ? 'num' : null }, t)))),
      h('tbody', {}, rows.map(([x, q]) => h('tr', {}, h('th', { scope: 'row' }, h('button', { class: 'link-btn', type: 'button',
        onclick: () => go({ tab: 'measure', measure: x.key, by: null }, { focus: true }) }, x.label), x.duration ? null : h('small', {}, H.unitOf(x, my.units))),
      side(x, q.a), side(x, q.b), h('td', { class: 'num change' }, number(x, q.change, { diff: true })))))));
  }

  function tableCard(meta, points) {
    const box = h('details', { class: 'card inline-details hh-table' }, h('summary', {}, 'Every number'));
    box.addEventListener('toggle', () => { // a year of rows is made only when it is asked for
      if (!box.open || box.dataset.ready) return;
      box.dataset.ready = '1';
      box.append(h('ul', { class: 'hh-numbers' }, points.slice().reverse().map((p) => h('li', {}, p.text))));
    });
    return box;
  }

  // ---- Compare ------------------------------------------------------------------------------------------------------------
  function drawCompare() {
    const here = measuresHere().filter((x) => !x.sparse);
    if (here.length < 2) { body.append(h('section', { class: 'card empty-state' }, h('p', {}, 'Comparing needs two measures with numbers in this stretch.'))); return; }
    const a = chosen(here);
    if (!here.some((x) => x.key === my.other) || my.other === a.key) my.other = (here.find((x) => x.key !== a.key && !H.related(a, x)) || here.find((x) => x.key !== a.key)).key;
    const b = H.BY_KEY[my.other];
    writePlace(false);
    const first = from(), last = col(a.key).length - 1, w = width();
    const by = autoBy(a, last - first + 1);
    const charts = [];
    const read = h('p', { class: 'hh-readout', role: 'status' }, 'Touch a chart to read the same day on both.');
    const lineOf = (key) => (by === 'day' ? H.rolling(col(key)).map((v, n) => (v == null || n < first ? null : { n, v })) : null);
    const one = (meta) => {
      const points = pointsOf(meta.key, first, by);
      const chart = timeChart({ meta, points, line: lineOf(meta.key), first, last, w, height: 160, marks: marksHere(), readout: () => {}, onPick: (p) => {
        charts.forEach((q) => { if (q !== chart) q.hhShow(p.n); });
        const both = [a, b].map((x) => { const v = by === 'day' ? col(x.key)[p.n] : H.mean(H.present(col(x.key), p.from, p.to + 1)); return `${x.label} ${averageFmt(x, v)}`; });
        read.textContent = `${by === 'day' ? when(p.n) : p.text.split(': ')[0]}: ${both.join(', ')}`;
      } });
      charts.push(chart);
      return [h('h3', { class: 'hh-chart-h' }, `${meta.label} (${H.unitOf(meta, my.units)})`), chart];
    };
    body.append(h('section', { class: 'card', 'aria-labelledby': 'hh-x-h' }, h('h2', { class: 'card-title', id: 'hh-x-h' }, 'Side by side'),
      h('div', { class: 'hh-controls' }, picker('hh-a', 'First', a.key, here, (v) => go({ measure: v })), picker('hh-b', 'Second', b.key, here.filter((x) => x.key !== a.key), (v) => go({ other: v }))),
      one(a), one(b), h('div', { class: 'hh-read' }, read), marksLine()));

    const inRange = columnsInRange();
    const both = H.pairs(inRange[a.key], inRange[b.key], my.lag);
    const card = h('section', { class: 'card', 'aria-labelledby': 'hh-y-h' }, h('h2', { class: 'card-title', id: 'hh-y-h' }, 'Do they move together?'),
      h('p', { class: 'hh-lag-label', id: 'hh-lag-label' }, `${b.label} on the`), choice(`${b.label} on the`, LAGS, my.lag, (v) => go({ lag: v })));
    const r = H.correlate(inRange[a.key], inRange[b.key], my.lag);
    if (!r) {
      card.append(h('p', { class: 'muted' }, both.length < H.LIMITS.pairs ? `Only ${plural(both.length, 'day has', 'days have')} both numbers. It takes at least ${H.LIMITS.pairs}.`
        : 'One of them never changes, so there is nothing to compare.'));
    } else {
      const thirds = [...both].sort((p, q) => p[0] - q[0]);
      const k = Math.floor(thirds.length / 3);
      const low = thirds.slice(0, k), high = thirds.slice(-k);
      const chance = r.p > H.LIMITS.chance || Math.abs(r.r) < H.LIMITS.minStrength;
      card.append(h('p', { class: 'hh-say' }, h('b', {}, chance ? 'No clear link in these days.' : togetherWords(a, b, r.r, my.lag)), chance ? '' : ` The link is ${r.strength}.`),
        scatter(a, b, both, Math.min(w, 460)),
        h('p', {}, `On the third of days with the most ${a.label} (average ${averageFmt(a, H.mean(high.map((p) => p[0])))}), ${b.label} averaged ${averageFmt(b, H.mean(high.map((p) => p[1])))}. `
          + `On the third with the least (${averageFmt(a, H.mean(low.map((p) => p[0])))}), it averaged ${averageFmt(b, H.mean(low.map((p) => p[1])))}.`),
        h('p', { class: 'muted small' }, `${both.length} days with both. Rank correlation ${r.r.toFixed(2)}, where 0 is no link and 1 or −1 is a perfect one.${H.related(a, b) ? ' These two are partly worked out from the same readings, so a link is expected.' : ''} ${NOT_CAUSE}`));
    }
    body.append(card);
  }
  function scatter(a, b, both, w) {
    const height = 260, pad = { l: 50, r: 12, t: 10, b: 38 };
    const X = both.map((p) => H.shown(a, p[0], my.units)), Y = both.map((p) => H.shown(b, p[1], my.units));
    const dx = KH.bodyUi.domainOf(X), dy = KH.bodyUi.domainOf(Y);
    const x = (v) => pad.l + ((v - dx.min) / (dx.max - dx.min || 1)) * (w - pad.l - pad.r);
    const y = (v) => pad.t + (1 - (v - dy.min) / (dy.max - dy.min || 1)) * (height - pad.t - pad.b);
    const svg = s('svg', { class: 'chart-svg hh-scatter', viewBox: `0 0 ${w} ${height}`, width: w, height, role: 'img', 'aria-label': `One dot a day: ${a.label} across, ${b.label} up. The words below say what it shows.` });
    for (const t of dy.ticks) svg.append(s('line', { class: 'axis', x1: pad.l, x2: w - pad.r, y1: y(t), y2: y(t) }), s('text', { x: pad.l - 6, y: y(t) + 3.5, 'text-anchor': 'end' }, tickText(t, dy.step)));
    const every = dx.ticks.length > 6 && w < 400 ? 2 : 1;
    dx.ticks.forEach((t, i) => { if (i % every === 0) svg.append(s('text', { x: x(t), y: height - 22, 'text-anchor': 'middle' }, tickText(t, dx.step))); });
    svg.append(s('text', { class: 'month', x: (pad.l + w - pad.r) / 2, y: height - 5, 'text-anchor': 'middle' }, `${a.label} (${H.unitOf(a, my.units)})`));
    both.forEach((p, i) => svg.append(s('circle', { class: 'hh-dot cloud', cx: x(X[i]).toFixed(1), cy: y(Y[i]).toFixed(1), r: 4 }, s('title', {}, `${when(p[2] + from())}: ${fmt(a, p[0])}, ${fmt(b, p[1])}`))));
    return h('figure', { class: 'hh-figure' }, h('figcaption', { class: 'muted small' }, `Up: ${b.label} (${H.unitOf(b, my.units)}). One dot a day.`), svg);
  }

  // ---- Before and after ---------------------------------------------------------------------------------------------------
  const WINDOWS = [[14, '14 days'], [30, '30 days'], [60, '60 days'], [90, '90 days']];
  let changeReq = 0;
  async function drawChange() {
    const today = my.data.today;
    if (!my.change || my.change > today) my.change = addDays(today, -30);
    writePlace(false);
    const input = h('input', { type: 'date', id: 'hh-change', value: my.change, max: today });
    input.addEventListener('change', () => { if (/^\d{4}-/.test(input.value) && input.value <= today) { go({ change: input.value }); $('#hh-change').focus(); } });
    const out = h('div', { id: 'hh-change-out' }, h('p', { class: 'muted', role: 'status' }, 'Loading…'));
    body.append(h('section', { class: 'card', 'aria-labelledby': 'hh-b-h' }, h('h2', { class: 'card-title', id: 'hh-b-h' }, 'Before and after a day'),
      h('p', { class: 'muted small' }, 'Pick the day something changed, such as a new routine, and see what was different after it.'),
      h('div', { class: 'hh-controls' }, h('div', { class: 'field hh-pick' }, h('label', { for: 'hh-change' }, 'The day it changed'), input),
        choice('Days on each side', WINDOWS, my.window, (v) => go({ window: v }))),
      my.changes.length ? h('p', { class: 'hh-marks small' }, h('span', { class: 'muted' }, 'From your peptide log:'), changeButtons(my.changes.slice(-6))) : null, out));
    const req = ++changeReq, main = my.req;
    const end = [addDays(my.change, my.window - 1), today].sort()[0];
    let t;
    try { t = H.table(await api.history(addDays(my.change, -my.window), end), today); } catch (e) {
      if (req === changeReq && main === my.req) clear(out).append(h('p', { class: 'empty-state' }, 'These days could not be loaded. Try again in a moment.'));
      return;
    }
    if (req !== changeReq || main !== my.req || !document.contains(out)) return;
    const rows = H.MEASURES.filter((x) => allowed(x) && !x.sparse && t.columns[x.key]).map((x) => [x, H.beforeAfter(t.columns[x.key], my.window, my.window)]).filter(([, q]) => q)
      .sort((p, q) => Number(q[1].clear) - Number(p[1].clear) || (p[1].clear ? q[1].size - p[1].size : 0));
    clear(out).append(rows.length ? twoColumns(rows, 'Before', 'After') : h('p', { class: 'empty-state' }, `No measure has at least ${H.LIMITS.compare} days on each side. Try more days, or another day.`),
      h('p', { class: 'muted small' }, '“More than usual” means a change bigger than the normal ups and downs of that measure. Other things may have changed at the same time, so this does not show the cause.'));
  }

  // ---- One day ------------------------------------------------------------------------------------------------------------
  let dayReq = 0;
  async function drawDay() {
    const today = my.data.today;
    if (!my.day || my.day > today) my.day = today;
    writePlace(false);
    const move = (n) => () => go({ day: addDays(my.day, n) });
    const input = h('input', { type: 'date', id: 'hh-day', value: my.day, max: today, 'aria-label': 'Day' });
    input.addEventListener('change', () => { if (/^\d{4}-/.test(input.value) && input.value <= today) { go({ day: input.value }); $('#hh-day').focus(); } });
    const out = h('div', {}, h('p', { class: 'muted', role: 'status' }, 'Loading…'));
    const day = my.day;
    body.append(h('section', { class: 'card', 'aria-labelledby': 'hh-d-h' }, h('h2', { class: 'card-title', id: 'hh-d-h' }, DATE.format(parseDate(day))),
      h('div', { class: 'hh-controls hh-daynav' }, input, h('button', { class: 'btn secondary', type: 'button', onclick: move(-1) }, 'Day before'),
        h('button', { class: 'btn secondary', type: 'button', onclick: move(1), disabled: day >= today ? '' : null }, 'Day after')), out,
      h('button', { class: 'btn secondary', type: 'button', onclick: () => router.openDay(day) }, 'Open this day’s food')));
    const req = ++dayReq, main = my.req;
    let answer;
    let act = null;
    try { [answer, act] = await Promise.all([api.history(addDays(day, -30), day), api.activity(day, day).catch(() => null)]); } catch (e) {
      if (req === dayReq && main === my.req) clear(out).append(h('p', { class: 'empty-state' }, 'This day could not be loaded. Try again in a moment.'));
      return;
    }
    if (req !== dayReq || main !== my.req || !document.contains(out)) return;
    const t = H.table(answer, addDays(day, 1)); // the day itself is shown, also while it is still running
    const rows = H.MEASURES.filter((x) => allowed(x) && t.columns[x.key] && t.columns[x.key][30] != null);
    const workouts = (act && act.workouts) || [];
    clear(out);
    if (!rows.length && !workouts.length && !my.logs.some((r) => r.date === day)) { out.append(h('p', { class: 'empty-state' }, 'Nothing was recorded this day.')); return; }
    for (const [group, name] of H.GROUPS) {
      const list = rows.filter((x) => x.group === group);
      if (!list.length) continue;
      out.append(h('h3', { class: 'hh-chart-h' }, name), h('dl', { class: 'hh-facts' }, list.map((x) => {
        const usual = H.present(t.columns[x.key], 0, 30);
        return h('div', {}, h('dt', {}, x.label), h('dd', {}, h('b', {}, fmt(x, t.columns[x.key][30], { diff: !!x.signed })),
          !x.sparse && usual.length >= H.LIMITS.compare ? h('span', { class: 'muted' }, ` usual ${averageFmt(x, H.mean(usual))}`) : null));
      })));
    }
    const taken = my.logs.filter((r) => r.date === day);
    if (taken.length) {
      out.append(h('h3', { class: 'hh-chart-h' }, 'Peptides'), h('dl', { class: 'hh-facts' }, taken.map((r) => h('div', {}, h('dt', {}, r.name),
        h('dd', {}, h('b', {}, KH.peptideRules.amountText(r.amount, r.unit)), [r.time ? KH.bodyUi.fmtTime(r.time) : '', r.site_label].filter(Boolean).map((t) => ` · ${t}`).join(''))))));
    }
    if (workouts.length) {
      out.append(h('h3', { class: 'hh-chart-h' }, 'Workouts'), h('ul', { class: 'activity-workouts' }, workouts.map((w) => h('li', {},
        `${w.sport.charAt(0).toUpperCase()}${w.sport.slice(1)}, ${KH.bodyUi.fmtTime(w.start_time)}, ${w.minutes} min${w.kcal == null ? '' : `, ${w.kcal} kcal`}${w.strain == null ? '' : `, strain ${Number(w.strain).toFixed(1)}`}`))));
    }
    out.append(h('p', { class: 'muted small' }, `“Usual” is the average of the 30 days before.${day === today ? ' Today is not over, so its totals will still grow.' : ''}`));
  }

  // ---- drawing ------------------------------------------------------------------------------------------------------------
  const areas = KH.historyAreas({ my, body, go, fmt, col, from, iso, width, linePath, dateLabels, choice, weekdayCard });
  const DRAW = { overview: drawOverview, area: areas.drawArea, measure: drawMeasure, compare: drawCompare, change: drawChange, day: drawDay };
  // The days already here are used again when they cover the stretch asked for: twice its length, or everything.
  function show() {
    if (my.data && my.data.days && (!range() || range() > my.data.days)) load(); else draw();
  }
  function draw() {
    $$('#hh-tabs .seg').forEach((b) => b.setAttribute('aria-pressed', b.dataset.hh === (my.tab === 'area' ? 'overview' : my.tab) ? 'true' : 'false'));
    $$('#hh-ranges .seg').forEach((b) => b.setAttribute('aria-pressed', Number(b.dataset.days) === range() ? 'true' : 'false'));
    $('#hh-ranges').hidden = my.tab === 'change' || my.tab === 'day'; // those two pick their own days
    clear(yearsBox);
    yearsBox.hidden = my.tab !== 'overview' || !my.data || !my.data.answer.first;
    if (!my.data) return;
    if (!yearsBox.hidden) areas.drawYears(yearsBox);
    const { t, answer } = my.data;
    $('#hh-range-text').textContent = my.tab === 'change' || my.tab === 'day' ? '' : `${when(from(), DATE_YEAR)} to ${when(t.days - 1, DATE_YEAR)}${answer.first ? `. Your first day here is ${DATE_YEAR.format(parseDate(answer.first))}.` : ''}`;
    clear(body);
    DRAW[my.tab]();
  }
  $$('#hh-tabs .seg').forEach((b) => b.addEventListener('click', () => go({ tab: b.dataset.hh })));
  $$('#hh-ranges .seg').forEach((b) => b.addEventListener('click', () => { my[my.tab === 'area' ? 'areaDays' : 'days'] = Number(b.dataset.days); my.by = null; show(); }));
  $('#hh-back').addEventListener('click', () => router.show('trends'));
  for (const id of ['#week-strip-history', '#trends-history']) $(id).addEventListener('click', () => { my.tab = 'overview'; router.show('history'); });
  let raf = 0, drawnAt = 0;
  window.addEventListener('resize', () => {
    if (state.view !== 'history' || !my.data || body.clientWidth === drawnAt || ['change', 'day'].includes(my.tab)) return;
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(() => { drawnAt = body.clientWidth; draw(); });
  });

  router.register('history', () => {
    readPlace();
    writePlace(false);
    drawnAt = body.clientWidth;
    areas.forget();
    draw();
    return load();
  });
  /** js/views/peptides.js: the charts of one peptide. */
  function openPeptide(name) { Object.assign(my, { tab: 'measure', measure: null, wanted: H.peptideKey(name), by: null, days: 0 }); router.show('history'); }
  KH.views.history = { load, go, openPeptide };
})();
