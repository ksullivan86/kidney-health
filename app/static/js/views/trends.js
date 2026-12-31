/* Kidney Diet Log — Trends view: the period summary card, one inline-SVG bar chart per
   targeted nutrient (with a table twin), and CSV export (a download in the installed app, a
   copyable text sheet in the demo, which cannot download files). */
(() => {
  'use strict';
  // Formatters made once (toLocale…String made a new one on each call: slow in long lists). The text is the same.
  const MONTH = new Intl.DateTimeFormat('en-US', { month: 'short' });
  const dateText = (f, d) => (Number.isNaN(d.getTime()) ? 'Invalid Date' : f.format(d)); // as toLocale…String
  const KH = window.KH;
  const { h, s, $, $$, clear, api, state, toastError, router, sheets } = KH;
  const { NUT, ASSESSMENT, fmtNum, pct } = KH.rules;
  const { TREND_ORDER, LEVEL_TEXT, levelPill, unknownOf, foodsNotListing, atLeast, atLeastWords } = KH.ui;
  const { todayStr, addDays, parseDate, fmtDateShort, fmtMonthDay, fmtRange, fmtChange } = KH.util;
  const { MOCK } = KH.flags;

  const chartsEl = $('#charts');
  const chartTip = $('#chart-tip');
  let trendsRequest = 0;
  // What someone shares with the signed-in person (design note 19 §11): set by openShared just before the view shows; the Trends
  // tab, or any other way in, shows the person's own data. `source` = { id, name, areas, reads } (js/views/sharing.js reads(id)).
  const T = { source: null, pending: null };
  const sharedHas = (area) => !T.source || (T.source.areas || []).includes(area);
  function renderMode() {
    const shared = !!T.source;
    const banner = $('#trends-shared');
    banner.hidden = !shared;
    banner.textContent = shared
      ? `These are ${T.source.name}'s trends, shared with you. You can look, but not change anything. Where a line says "your", it means ${T.source.name}'s.` : '';
    $('#export-csv').hidden = shared; // the CSV is the person's own download
    $('#trends-history').hidden = shared; // the Health history page only ever shows the signed-in person's own data
    $('#guidance-period').hidden = shared || $('#guidance-period').hidden;
    const visit = $('#visit-open');
    if (visit) visit.closest('.period-visit').hidden = shared;
    // Write a note (design note 37; js/views/notes.js), about the food log when it is shared.
    if (KH.notes) KH.notes.noteButton('trends-note-actions', 'trends-write-note', T.source, () => (sharedHas('food') ? { area: 'food' } : {}));
  }
  $$('#view-trends .seg[data-days]').forEach((b) => b.addEventListener('click', () => {
    state.trendsDays = Number(b.dataset.days);
    $$('#view-trends .seg[data-days]').forEach((x) => x.setAttribute('aria-pressed', x === b ? 'true' : 'false'));
    loadTrends();
  }));
  async function loadTrends() {
    const reqId = ++trendsRequest;
    const end = todayStr();
    const start = addDays(end, -(state.trendsDays - 1));
    const src = T.source;
    state.trends = null;
    state.summary = null;
    hideTip();
    clear(chartsEl).append(h('p', { class: 'card empty-state', role: 'status' }, 'Loading food trends…'));
    $('#period-sub').textContent = '';
    clear($('#period-interdialytic')).hidden = true;
    clear($('#period-notes'));
    clear($('#period-body')).append(h('p', { class: 'empty-state', role: 'status' }, 'Loading food summary…'));
    $('#trends-title').textContent = src ? `${src.name}: last ${state.trendsDays} days` : `Last ${state.trendsDays} days`;
    if (KH.guidance && !src) KH.guidance.trends(state.trendsDays).catch((e) => console.warn('Insights:', e)); // js/views/guidance.js
    if (KH.symptoms) KH.symptoms.trends(start, end, src).catch((e) => console.warn('Symptoms:', e)); // js/views/symptoms.js
    if (KH.glucose) KH.glucose.trends(start, end, src).catch((e) => console.warn('Blood sugar:', e)); // js/views/glucose.js
    if (KH.bodyTrends) KH.bodyTrends.show(start, end, src).catch((e) => console.warn('Weight and blood pressure:', e)); // js/views/body_trends.js
    if (KH.activityViews) KH.activityViews.show(start, end, src).catch((e) => console.warn('Activity and recovery:', e)); // js/views/activity.js
    $('#trends-range').textContent = `${fmtDateShort(start)} – ${fmtDateShort(end)}`;
    const exportLink = $('#export-csv');
    if (MOCK) {
      // The demo cannot download (the preview's frame blocks it): show the CSV in a sheet instead.
      exportLink.removeAttribute('download');
      exportLink.setAttribute('href', '#export');
      exportLink.setAttribute('role', 'button');
      exportLink.setAttribute('aria-haspopup', 'dialog');
      exportLink.onclick = (e) => { e.preventDefault(); openCsvSheet(start, end, exportLink); };
      exportLink.onkeydown = (e) => { if (e.key === ' ') { e.preventDefault(); openCsvSheet(start, end, exportLink); } };
    } else {
      exportLink.setAttribute('download', `${KH.brand.logCsvPrefix}${start}_${end}.csv`);
      exportLink.href = api.exportUrl(start, end);
      exportLink.onclick = null;
    }
    if (src && !sharedHas('food')) {
      state.trends = null;
      clear(chartsEl).append(h('p', { class: 'empty-state' }, `${src.name} has not shared their food log with you.`));
      $('#period-sub').textContent = '';
      clear($('#period-interdialytic')).hidden = true;
      clear($('#period-notes'));
      clear($('#period-body')).append(h('p', { class: 'empty-state' }, `${src.name} has not shared their food log with you.`));
      return;
    }
    const reads = src ? src.reads : api; // the signed-in person's own reads, or the read-only routes of a share
    try {
      const [res, sum] = await Promise.all([
        reads.range(start, end),
        reads.summary(start, end).then((v) => ({ ok: v })).catch((e) => ({ err: e })),
      ]);
      if (reqId !== trendsRequest) return;
      state.trends = { start, end, days: res.days || [], targets: res.targets || null };
      state.summary = sum.ok || null;
      renderTrends();
      renderPeriodSummary(sum.ok, sum.err);
    } catch (e) {
      if (reqId !== trendsRequest) return;
      clear(chartsEl).append(h('p', { class: 'card empty-state', role: 'status' }, 'Food trends could not be loaded.'),
        h('button', { class: 'btn secondary', type: 'button', id: 'trends-retry', onclick: () => loadTrends() }, 'Retry'));
      renderPeriodSummary(null, e);
      if (!e.handled) toastError(e);
    }
  }
  // ---- CSV sheet (demo only): the text to copy, since the preview cannot download files ----
  const csvDlg = $('#sheet-csv');
  sheets.setup(csvDlg);
  async function openCsvSheet(start, end, trigger) {
    let csv;
    try { csv = await KH.mock.instance.request('GET', api.exportUrl(start, end)); } catch (err) { toastError(err); return; }
    const rows = Math.max(0, csv.split('\r\n').filter(Boolean).length - 1);
    $('#sheet-csv-sub').textContent = `${fmtRange(start, end)} · ${rows} ${rows === 1 ? 'entry' : 'entries'} · ${KH.brand.logCsvPrefix}${start}_${end}.csv`;
    $('#csv-text').value = csv;
    $('#csv-status').textContent = '';
    sheets.open(csvDlg, trigger, $('#csv-copy'));
  }
  $('#csv-copy').addEventListener('click', () => {
    const ta = $('#csv-text');
    const status = $('#csv-status');
    const selectAll = () => {
      ta.focus();
      ta.select();
      try { ta.setSelectionRange(0, ta.value.length); } catch (e) { /* ignore */ }
      let copied = false;
      try { copied = !!(document.execCommand && document.execCommand('copy')); } catch (e) { copied = false; }
      status.textContent = copied ? 'CSV copied to the clipboard.'
        : 'Copying is blocked here, so the text is selected: press Ctrl+C (⌘C on a Mac), or long-press it and choose Copy.';
    };
    // A frame without clipboard-write would reject (and log an error); skip straight to selecting.
    const policy = document.permissionsPolicy || document.featurePolicy;
    let allowed = true;
    try { allowed = !policy || typeof policy.allowsFeature !== 'function' || policy.allowsFeature('clipboard-write'); } catch (e) { allowed = true; }
    try {
      if (allowed && navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        navigator.clipboard.writeText(ta.value).then(() => { status.textContent = 'CSV copied to the clipboard.'; }, selectAll);
      } else selectAll();
    } catch (e) { selectAll(); }
  });
  function renderPeriodSummary(sum, err) {
    const body = clear($('#period-body'));
    const inter = clear($('#period-interdialytic'));
    inter.hidden = true;
    const notes = clear($('#period-notes'));
    if (err || !sum) {
      $('#period-sub').textContent = '';
      body.append(h('p', { class: 'empty-state' }, `Period summary unavailable${err ? ` (${err.detail || err.message})` : ''}.`));
      return;
    }
    $('#period-sub').textContent = `${fmtRange(sum.start, sum.end)} · ${sum.logged_days} of ${sum.days} days logged`;
    const inOrder = (map) => Object.keys(map || {}).filter((k) => NUT[k]).sort((a, b) => TREND_ORDER.indexOf(a) - TREND_ORDER.indexOf(b));
    const keys = inOrder(sum.nutrients);
    const goalKeys = inOrder(sum.goals);
    if (!keys.length && !goalKeys.length) {
      body.append(h('p', { class: 'empty-state' }, T.source ? 'No targets set yet.' : 'No targets set yet. Set targets in Profile to see a summary.'));
      return;
    }
    const grid = h('div', { class: 'period-grid' });
    for (const key of keys) {
      const nt = sum.nutrients[key];
      const n = NUT[key];
      const weekly = (nt.assessment || ASSESSMENT[key]) === 'weekly_average';
      // The tag names the period actually averaged: "weekly average" only for a 7-day range.
      const avgTag = sum.days === 7 ? 'weekly average' : `${sum.days}-day average`;
      const avgTitle = sum.days === 7 ? 'Judged on the weekly average' : `Judged on the ${sum.days}-day average`;
      // Days with foods that do not list the value: the average misses them, so it may be higher.
      const unkDays = Number(nt.unknown_days || 0);
      const level = unkDays && (nt.level || 'ok') === 'ok' ? 'unknown' : nt.level || 'ok';
      const avgText = nt.average == null ? '—' : atLeast(fmtNum(nt.average, key), unkDays);
      const avgWords = nt.average == null ? 'no data' : atLeastWords(fmtNum(nt.average, key), unkDays);
      const unkText = unkDays ? `${unkDays} ${unkDays === 1 ? 'day' : 'days'} with foods that do not list ${n.label.toLowerCase()} (${nt.unknown_entries} ${nt.unknown_entries === 1 ? 'food' : 'foods'})` : '';
      const change = fmtChange(nt.change_pct);
      const dir = nt.change_pct == null ? '' : nt.change_pct > 0.05 ? 'up' : nt.change_pct < -0.05 ? 'down' : 'flat';
      // For limits a rise is bad news; for calories/protein it is neutral.
      const tone = nt.role === 'limit' ? (dir === 'up' ? 'bad' : dir === 'down' ? 'good' : '') : '';
      const row = h('div', { class: `period-row level-${level}`, role: 'group',
        'aria-label': `${n.label}: average ${avgWords} of ${fmtNum(nt.target, key)} ${n.unit} per day${nt.level ? `, ${LEVEL_TEXT[level]}` : ''}, ${nt.days_over} days over${change ? `, ${change} versus the previous period` : ''}${unkText ? `; ${unkText}` : ''}` });
      row.append(h('div', { class: 'period-top' },
        h('div', { class: 'period-name' }, n.label,
          h('span', { class: `strip-tag ${weekly ? 'weekly' : 'daily'}`, title: weekly ? avgTitle : 'Judged day by day' }, weekly ? avgTag : 'day by day')),
        nt.level ? levelPill(level, LEVEL_TEXT[level]) : h('span', { class: 'muted small' }, 'no data')));
      row.append(h('div', { class: 'period-nums tabular' }, h('b', {}, avgText), h('span', { class: 'muted' }, ` / ${fmtNum(nt.target, key)} ${n.unit} per day`)));
      row.append(h('div', { class: 'strip-track' }, h('div', { class: 'strip-fill', style: `width:${Math.round(Math.max(0, Math.min(1, nt.fraction || 0)) * 100)}%` })));
      const facts = [];
      if (nt.average != null) facts.push(`${atLeast(String(pct(nt.fraction)), unkDays)} % of ${nt.role === 'goal' ? 'goal' : 'target'}`);
      facts.push(`${nt.days_over} ${nt.days_over === 1 ? 'day' : 'days'} over`);
      if (unkDays) facts.push(`${unkDays} ${unkDays === 1 ? 'day' : 'days'} not complete`);
      if (nt.max_day) facts.push(`highest ${fmtMonthDay(nt.max_day.date)}: ${fmtNum(nt.max_day.value, key)}`);
      const foot = h('div', { class: 'period-foot' }, facts.join(' · '));
      if (change) foot.append(h('span', { class: `period-change ${tone}` }, `${change} vs previous ${sum.days} days`));
      else if (nt.average != null) foot.append(h('span', { class: 'period-change' }, `no data in the previous ${sum.days} days`));
      row.append(foot);
      if (unkText) row.append(h('div', { class: 'period-foot not-listed' }, `${unkText[0].toUpperCase()}${unkText.slice(1)}: the average may be higher.`));
      grid.append(row);
    }
    // Amounts to reach ("at least"): how close the average came and on how many days. Going past one is never "over".
    for (const key of goalKeys) {
      const g = sum.goals[key];
      const n = NUT[key];
      const missing = Number(g.unknown_days || 0);
      const avgText = g.average == null ? '—' : atLeast(fmtNum(g.average, key), missing);
      const days = `reached on ${g.days_reached} of ${sum.logged_days} ${sum.logged_days === 1 ? 'day' : 'days'}`;
      const row = h('div', { class: 'period-row', role: 'group',
        'aria-label': `${n.label}: average ${g.average == null ? 'no data' : atLeastWords(fmtNum(g.average, key), missing)} of a goal of ${fmtNum(g.target, key)} ${n.unit} per day, ${days}` });
      row.append(h('div', { class: 'period-top' }, h('div', { class: 'period-name' }, n.label, h('span', { class: 'strip-tag weekly' }, 'goal')),
        g.average == null ? h('span', { class: 'muted small' }, 'no data') : null));
      row.append(h('div', { class: 'period-nums tabular' }, h('b', {}, avgText), h('span', { class: 'muted' }, ` / ${fmtNum(g.target, key)} ${n.unit} per day`)));
      row.append(h('div', { class: 'strip-track' }, h('div', { class: 'strip-fill', style: `width:${Math.round(Math.max(0, Math.min(1, g.fraction || 0)) * 100)}%` })));
      row.append(h('div', { class: 'period-foot' }, [g.average == null ? null : `${atLeast(String(pct(g.fraction)), missing)} % of goal`, days,
        missing ? `${missing} ${missing === 1 ? 'day' : 'days'} not complete` : null].filter(Boolean).join(' · ')));
      grid.append(row);
    }
    body.append(grid);
    if (sum.interdialytic && sum.interdialytic.nutrients && Object.keys(sum.interdialytic.nutrients).length) {
      inter.hidden = false;
      inter.append(KH.views.today.interdialyticBlock(sum.interdialytic, false));
    }
    for (const t of sum.notes || []) notes.append(h('li', {}, t));
  }
  // A day with eaten food, even when its foods list none of a value (counts from the server; older answers: any total).
  function hasData(day) {
    if (day.counts && typeof day.counts.eaten === 'number') return day.counts.eaten > 0;
    return !!(day.totals && Object.values(day.totals).some((v) => v));
  }
  function renderTrends() {
    const t = state.trends;
    if (!t) return;
    clear(chartsEl);
    const keys = new Set();
    for (const d of t.days) for (const k of Object.keys(d.status || {})) if (NUT[k]) keys.add(k);
    const ordered = [...keys].sort((a, b) => TREND_ORDER.indexOf(a) - TREND_ORDER.indexOf(b));
    if (!ordered.length) {
      chartsEl.append(h('p', { class: 'card empty-state' }, T.source ? 'No targets set yet.' : 'No targets set yet. Set targets in Profile to see trends.'));
      return;
    }
    const width = Math.max(240, Math.floor((chartsEl.clientWidth - (chartsEl.clientWidth >= 700 ? 12 : 0)) / (chartsEl.clientWidth >= 700 ? 2 : 1)) - 34);
    for (const key of ordered) chartsEl.append(chartCard(key, t.days, width, t.targets));
  }
  // How a target reads (the Today rule, ARCHITECTURE.md "Frontend (M2 targets)"): a {min}-only target is a goal
  // ("target 29", progress, never "over"); a range with min === max is "about 55"; else "target 50–60" or "limit".
  function targetKind(target, min) {
    if (target == null && min != null) return 'goal';
    if (target != null && min != null && Number(min) === Number(target)) return 'about';
    if (target != null && min != null) return 'range';
    return target != null ? 'limit' : 'none';
  }
  function chartCard(key, days, width, targets) {
    const n = NUT[key];
    const points = days.map((d) => {
      const st = (d.status && d.status[key]) || {};
      const unknown = st.unknown != null ? Number(st.unknown) : unknownOf(d.unknown, key);
      const level = unknown && (st.level || 'ok') === 'ok' ? 'unknown' : st.level || 'ok';
      return { date: d.date, value: d.totals ? d.totals[key] || 0 : 0, level, target: st.target ?? null, min: st.min ?? null, unknown, has: hasData(d) };
    });
    // The line is the usual target. A day with its own (an active day, the weekly planner) is judged by that one, as on Today.
    // Rounded as each day's own is (rules.dailyStatus), so 62.55 g is not taken for another target.
    const [low, high] = KH.rules.targetBounds(targets ? targets[key] : null);
    const least = low == null ? null : KH.rules.roundValue(key, low), most = high ? KH.rules.roundValue(key, high) : null;
    const last = least || most ? { min: least, target: most } : [...points].reverse().find((p) => p.target != null || p.min != null) || {};
    const ownDays = points.filter((p) => p.has && (p.target !== (last.target ?? null) || p.min !== (last.min ?? null))).length;
    const found = targetKind(last.target, last.min), kidney = KH.activityRules.hasKidneyDisease(state.profile);
    const kind = found === 'range' && !kidney && !KH.ui.showsRange(key, last.min, last.target, kidney) ? 'goal' : found; // as on Today
    const target = kind === 'goal' ? null : last.target;
    const goal = kind === 'goal' ? Number(last.min) : null;
    const min = kind === 'range' ? last.min : null;
    const withData = points.filter((p) => p.has);
    const avg = withData.length ? withData.reduce((a, p) => a + p.value, 0) / withData.length : null;
    const unknownDays = withData.filter((p) => p.unknown > 0).length;
    const overDays = withData.filter((p) => p.level === 'over').length;
    const reachedDays = goal != null ? withData.filter((p) => p.value >= (p.min ?? goal)).length : 0;
    const head = kind === 'goal' ? `target ${fmtNum(goal, key)}` : kind === 'about' ? `about ${fmtNum(target, key)}`
      : kind === 'range' ? `target ${fmtNum(min, key)}–${fmtNum(target, key)}` : kind === 'limit' ? `target ${fmtNum(target, key)}` : 'no target';
    const card = h('section', { class: 'card chart-card', 'aria-labelledby': `chart-h-${key}` });
    card.append(h('div', { class: 'card-head' }, h('h3', { class: 'card-title', id: `chart-h-${key}` }, `${n.label} (${n.unit})`),
      h('span', { class: 'muted small tabular' }, head)));
    const count = (k, word) => `${k} ${k === 1 ? 'day' : 'days'} ${word}`;
    card.append(h('div', { class: 'chart-sub' },
      h('span', {}, avg != null ? `Average ${atLeast(fmtNum(avg, key), unknownDays)} ${n.unit}` : 'No entries in this range'),
      withData.length ? h('span', {}, kind === 'goal' ? count(reachedDays, 'reached the goal') : count(overDays, kind === 'about' ? 'above' : 'over')) : null,
      ownDays ? h('span', {}, `${count(ownDays, 'with other targets')}`) : null,
      unknownDays ? h('span', { class: 'not-listed' }, `${count(unknownDays, 'not complete')}: some foods do not list ${n.label.toLowerCase()}`) : null));
    card.append(barChart(key, points, { target, min, goal, kind }, width));
    // Table twin (values reachable without hover)
    const base = goal != null ? goal : target;
    const table = h('table', { class: 'data-table' },
      h('thead', {}, h('tr', {}, h('th', {}, 'Date'), h('th', { class: 'num' }, n.unit), h('th', { class: 'num' }, goal != null ? '% of goal' : '% of target'), h('th', {}, 'Level'))));
    const tb = h('tbody');
    for (const p of points) {
      const levelCell = !p.has ? h('span', { class: 'muted' }, 'no entries')
        : goal != null ? h('span', { class: 'lvl level-ok' }, h('i', { class: 'swatch' }), p.value >= (p.min ?? goal) ? 'Goal reached' : 'Below goal')
          : h('span', { class: `lvl level-${p.level}` }, h('i', { class: 'swatch' }), LEVEL_TEXT[p.level]);
      tb.append(h('tr', {},
        h('td', {}, fmtDateShort(p.date)),
        h('td', { class: 'num' }, p.has ? atLeast(fmtNum(p.value, key), p.unknown) : '—'),
        h('td', { class: 'num' }, p.has && base ? `${atLeast(String(pct(p.value / ((goal != null ? p.min : p.target) ?? base))), p.unknown)} %` : '—'),
        h('td', {}, levelCell, p.has && p.unknown ? h('span', { class: 'muted small' }, ` (${foodsNotListing(p.unknown, key)})`) : null)));
    }
    table.append(tb);
    card.append(h('details', { class: 'inline-details' }, h('summary', {}, 'Show as table'), table));
    return card;
  }
  function barChart(key, points, { target, min, goal, kind }, width) {
    // Across a month boundary the day numbers restart at 1, so a second label line names the
    // month under the first labelled bar of each month (padB grows to make room for it).
    const spansMonths = new Set(points.map((p) => p.date.slice(0, 7))).size > 1;
    const padL = 46, padR = 10, padT = 14, padB = spansMonths ? 34 : 22, H = 128 + padB;
    const W = Math.max(220, width);
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const line = target || goal || 0; // the limit, "about" or goal line
    const maxV = Math.max(line, ...points.map((p) => p.value), 1);
    const yMax = line ? Math.max(line * 1.25, maxV * 1.05) : maxV * 1.1;
    const y = (v) => padT + plotH - (v / yMax) * plotH;
    const slot = plotW / points.length;
    const barW = Math.min(24, Math.max(3, slot - 4));
    const svg = s('svg', { class: 'chart-svg', viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'group',
      'aria-label': `${NUT[key].label} per day for the last ${points.length} days${goal ? `, target ${fmtNum(goal, key)} ${NUT[key].unit}`
        : target ? `, ${kind === 'about' ? 'about' : 'target'} ${fmtNum(target, key)} ${NUT[key].unit}` : ''}` });
    // baseline + y labels
    svg.append(s('line', { class: 'axis', x1: padL, x2: W - padR, y1: y(0) + 0.5, y2: y(0) + 0.5 }));
    svg.append(s('text', { x: padL - 6, y: y(0) + 3, 'text-anchor': 'end' }, '0'));
    if (goal) {
      svg.append(s('line', { class: 'target goal', x1: padL, x2: W - padR, y1: y(goal), y2: y(goal) }));
      svg.append(s('text', { x: padL - 6, y: y(goal) + 3.5, 'text-anchor': 'end' }, fmtNum(goal, key)));
    } else if (target) {
      svg.append(s('line', { class: 'target', x1: padL, x2: W - padR, y1: y(target), y2: y(target) }));
      svg.append(s('text', { x: padL - 6, y: y(target) + 3.5, 'text-anchor': 'end' }, fmtNum(target, key)));
      if (min != null) {
        svg.append(s('line', { class: 'target-min', x1: padL, x2: W - padR, y1: y(min), y2: y(min) }));
        svg.append(s('text', { x: padL - 6, y: y(min) + 3.5, 'text-anchor': 'end' }, fmtNum(min, key)));
      }
    }
    const labelEvery = slot >= 22 ? 1 : slot >= 12 ? 2 : slot >= 8 ? 3 : 5;
    let lastLabelledMonth = null;
    const cells = [];
    points.forEach((p, i) => {
      const x0 = padL + i * slot;
      const bx = x0 + (slot - barW) / 2;
      const bar = p.has ? roundedBar(bx, y(p.value), barW, y(0) - y(p.value), 4) : s('line', { class: 'nodata', x1: bx + 1, x2: bx + barW - 1, y1: y(0) - 1, y2: y(0) - 1 });
      // A goal is progress, never a warning (as on Today); a day whose foods do not all list the value gets a dashed edge.
      bar.setAttribute('class', p.has ? `bar level-${goal ? 'ok' : p.level}${p.unknown ? ' incomplete' : ''}` : 'nodata');
      const amount = `${atLeastWords(fmtNum(p.value, key), p.unknown)} ${NUT[key].unit}`;
      const judged = goal ? ` (${pct(p.value / goal)} % of goal${p.value >= goal ? ', reached' : ''})`
        : target ? ` (${pct(p.value / target)} % of target), ${LEVEL_TEXT[p.level]}` : '';
      const missing = p.unknown ? `; ${foodsNotListing(p.unknown, key)}` : '';
      const text = p.has ? `${fmtDateShort(p.date)}: ${amount}${judged}${missing}` : `${fmtDateShort(p.date)}: no entries`;
      const hit = s('rect', { class: 'hit', x: x0, y: padT - 4, width: slot, height: plotH + 4, rx: 4, tabindex: 0, role: 'img', 'aria-label': text });
      hit.append(s('title', {}, text));
      const show = () => { bar.style.opacity = '0.7'; showTip(hit, text, p); };
      const hide = () => { bar.style.opacity = ''; hideTip(); };
      // A mouse hovers each bar; touch and pen are handled for the whole chart below.
      hit.addEventListener('pointerenter', (ev) => { if (ev.pointerType === 'mouse') show(); });
      hit.addEventListener('pointerleave', (ev) => { if (ev.pointerType === 'mouse') hide(); });
      hit.addEventListener('focus', show); hit.addEventListener('blur', hide);
      cells.push({ bar, hit, text, p });
      svg.append(bar, hit);
      if ((points.length - 1 - i) % labelEvery === 0) {
        const d = parseDate(p.date);
        const labelY = spansMonths ? H - 18 : H - 6;
        svg.append(s('text', { x: x0 + slot / 2, y: labelY, 'text-anchor': 'middle' }, String(d.getDate())));
        const month = p.date.slice(0, 7);
        if (spansMonths && month !== lastLabelledMonth) {
          lastLabelledMonth = month;
          svg.append(s('text', { class: 'month', x: x0 + slot / 2, y: H - 6, 'text-anchor': 'middle' }, dateText(MONTH, d)));
        }
      }
    });
    // Touch and pen: press anywhere on the chart and slide sideways to read each day. At 30 days
    // a phone gives each bar about 8 px, too narrow to tap one reliably. The value stays shown
    // until the next tap elsewhere or a scroll.
    let active = -1;
    const release = () => { if (active >= 0) cells[active].bar.style.opacity = ''; active = -1; hideTip(); };
    const activate = (i) => {
      if (i === active) return;
      if (active >= 0) cells[active].bar.style.opacity = '';
      active = i;
      const c = cells[i];
      c.bar.style.opacity = '0.7';
      showTip(c.hit, c.text, c.p);
      touchTip = { svg, release };
    };
    const indexAt = (ev) => {
      const r = svg.getBoundingClientRect();
      const x = ((ev.clientX - r.left) / (r.width || 1)) * W;
      return Math.max(0, Math.min(points.length - 1, Math.floor((x - padL) / slot)));
    };
    svg.addEventListener('pointerdown', (ev) => { if (ev.pointerType !== 'mouse') activate(indexAt(ev)); });
    svg.addEventListener('pointermove', (ev) => { if (ev.pointerType !== 'mouse' && active >= 0 && ev.buttons) activate(indexAt(ev)); });
    return svg;
  }
  let touchTip = null; // { svg, release } of the chart whose value a touch is showing
  function releaseTouchTip(ev) {
    if (!touchTip || (ev && ev.type === 'pointerdown' && touchTip.svg.contains(ev.target))) return;
    const t = touchTip;
    touchTip = null;
    t.release();
  }
  document.addEventListener('pointerdown', releaseTouchTip, true);
  window.addEventListener('scroll', () => releaseTouchTip(), { passive: true });
  function roundedBar(x, yTop, w, hgt, r) {
    if (hgt <= r || w <= 2 * r) return s('rect', { x, y: yTop, width: w, height: Math.max(hgt, 1), rx: Math.min(r, hgt / 2) });
    const d = `M${x},${yTop + hgt} V${yTop + r} Q${x},${yTop} ${x + r},${yTop} H${x + w - r} Q${x + w},${yTop} ${x + w},${yTop + r} V${yTop + hgt} Z`;
    return s('path', { d });
  }
  function showTip(anchor, text, p) {
    clear(chartTip);
    const [datePart, rest] = text.split(': ');
    chartTip.append(h('div', {}, h('b', {}, rest || datePart)), rest ? h('div', { class: 'small' }, datePart) : '');
    chartTip.hidden = false;
    const r = anchor.getBoundingClientRect();
    const tw = chartTip.offsetWidth, th = chartTip.offsetHeight;
    let left = r.left + r.width / 2 - tw / 2;
    left = Math.max(8, Math.min(window.innerWidth - tw - 8, left));
    let top = r.top - th - 8;
    if (top < 8) top = r.bottom + 8;
    chartTip.style.left = `${left}px`; chartTip.style.top = `${top}px`;
    void p;
  }
  function hideTip() { chartTip.hidden = true; }
  let resizeRaf = 0;
  window.addEventListener('resize', () => {
    if (state.view !== 'trends' || !state.trends) return;
    cancelAnimationFrame(resizeRaf);
    resizeRaf = requestAnimationFrame(renderTrends);
  });

  router.register('trends', () => {
    T.source = T.pending; // set by openShared just before; the Trends tab shows the person's own data
    T.pending = null;
    state.trends = null;
    renderMode();
    return loadTrends();
  });
  function openShared(person) {
    T.pending = { id: person.id, name: person.name || person.username, areas: person.areas || [], reads: person.reads, may_note: !!person.may_note };
    router.show('trends');
  }
  KH.views.trends = { loadTrends, renderTrends, renderPeriodSummary, openShared };
})();
