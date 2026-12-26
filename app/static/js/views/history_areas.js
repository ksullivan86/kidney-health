/* Kidney Diet Log — Health history: the years at a glance and the four areas behind them (#history, #history/area/<name>; design note 66).

   * Years: a card for Body, Food, Sleep and recovery, and Activity on top of the overview. Every small line is one point a month on the
     same stretch of years, so the cards can be read against each other. A card opens its area.
   * An area: its charts over the days picked above them, a point or bar a day, week or month as the stretch grows, and a table by year.

   js/views/history.js owns the page and hands over what these need (`page`). The rules are the same: the page states what was recorded.
   It never says one thing caused another, never judges a number and gives no advice. A stretch with nothing recorded stays empty: no
   line is drawn through it. One chart has one scale, and every chart can be read in words. All text goes in with h() children. */
(() => {
  'use strict';
  const KH = window.KH;
  const { h, s, clear, api, router } = KH;
  const H = KH.healthHistory;
  const { parseDate, addDays } = KH.util;
  const GENERAL = !!(KH.brand && KH.brand.edition === 'general');
  const NUMBER = new Intl.NumberFormat('en-US');
  const ONE = new Intl.NumberFormat('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const MONTH_YEAR = new Intl.DateTimeFormat('en-US', { month: 'short', year: 'numeric' });
  const DAY = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  const DAY_SHORT = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric' });
  const HOUR = new Intl.DateTimeFormat('en-US', { hour: 'numeric' });
  const hourText = (n) => HOUR.format(new Date(2025, 0, 1, n % 24));
  const plural = (n, one, many) => `${NUMBER.format(n)} ${n === 1 ? one : many}`;
  const pct = (x) => (x > 0 && x < 0.005 ? 'under 1%' : `${Math.round(x * 100)}%`);
  const sentence = (t) => t.charAt(0).toUpperCase() + t.slice(1);

  // Each area: the measures that say when it begins (`keys`), its small lines on the overview (`small`) and the columns of its table by year (`table`).
  const AREAS = {
    body: { name: 'Body', keys: ['weight_kg', 'body_fat_pct', 'systolic', 'pulse'], small: ['weight_kg', 'body_fat_pct', 'systolic', 'pulse'], table: ['weight_kg', 'body_fat_pct', 'systolic', 'diastolic'],
      none: 'Log your weight or blood pressure, or connect a Withings scale in Settings.' },
    food: { name: 'Food', keys: ['calories_kcal'], small: ['calories_kcal', 'protein_g', ...(GENERAL ? ['fiber_g', 'sodium_mg'] : ['sodium_mg', 'potassium_mg'])],
      table: ['calories_kcal', 'protein_g', ...(GENERAL ? ['carbs_g', 'fat_g'] : ['sodium_mg', 'potassium_mg'])], none: 'This fills in as you log food.' },
    recovery: { name: 'Sleep and recovery', keys: ['sleep_minutes', 'recovery_pct', 'hrv_ms', 'resting_hr'], small: ['sleep_minutes', 'recovery_pct', 'hrv_ms', 'resting_hr'], table: ['sleep_minutes', 'recovery_pct', 'hrv_ms', 'resting_hr'],
      none: 'Sleep and recovery come from a Whoop. Connect it in Settings.' },
    activity: { name: 'Activity', keys: ['active_day', 'burned_kcal', 'strain', 'workout_minutes'], small: ['active_day', 'burned_kcal', 'strain', 'workout_minutes'], table: ['active_day', 'burned_kcal', 'strain', 'workout_minutes'],
      none: 'Activity comes from a Whoop. Connect it in Settings.' },
  };
  const ORDER = ['body', 'food', 'recovery', 'activity'];

  KH.historyAreas = (page) => {
    const { my, body, go, fmt, col, from, iso, width, linePath, choice, weekdayCard } = page;
    // An average in words. Active days are counted, so they read as days a week.
    const average = (key, v, o = {}) => (v == null ? '–' : key === 'active_day' ? `${o.diff && v > 0 ? '+' : ''}${ONE.format(v * 7).replace('-', '−')}${o.unit === false ? '' : ' days a week'}` : fmt(H.BY_KEY[key], v, o));

    // ---- the years ----------------------------------------------------------------------------------------------------------
    let years = null; // { for: today, table } once loaded
    let asked = null;
    const yearsLoaded = () => years && years.for === my.data.today;
    // Up to yesterday: today's totals are still growing.
    function askYears() {
      const today = my.data.today;
      if (!asked || asked.for !== today) {
        asked = { for: today, answer: api.historyYears(addDays(today, -1)).then((answer) => { years = { for: today, table: H.monthTable(answer), first: answer.first }; }, () => { asked = null; }) };
      }
      return asked.answer;
    }
    function forget() { years = asked = habits = null; }

    /** Fills `box` with the cards, now or when they arrive. Without them the rest of the overview is still there. */
    function drawYears(box) {
      if (yearsLoaded()) { fillYears(box); return; }
      box.append(h('p', { class: 'card empty-state', role: 'status' }, 'Loading your years…'));
      askYears().then(() => { if (!document.contains(box)) return; clear(box); if (yearsLoaded()) fillYears(box); });
    }
    function fillYears(box) {
      const t = years.table;
      box.append(h('h2', { class: 'hh-group-h', id: 'hh-years-h' }, t.months >= 24 ? `Your last ${Math.round(t.months / 12)} years` : t.months > 12 ? 'Your last two years' : 'Your year'),
        h('p', { class: 'muted small' }, 'Each number is the average of the last 12 months. The lines have one point a month, and a space where nothing was recorded. Tap a card for its charts.'),
        h('div', { class: 'hh-years' }, ORDER.map((name) => yearCard(name, t))));
    }
    function yearCard(name, t) {
      const area = AREAS[name];
      const keys = area.small.filter((k) => t.columns[k]);
      return h('button', { class: 'card hh-year', type: 'button', onclick: () => go({ tab: 'area', area: name, areaDays: 0 }, { focus: true }) },
        h('span', { class: 'hh-year-h' }, h('b', {}, area.name), h('span', { class: 'hh-year-more' }, 'Charts')),
        keys.length ? [keys.map((k) => smallLine(k, t)), axis(t)] : h('span', { class: 'muted' }, area.none));
    }
    function smallLine(key, t) {
      const meta = H.BY_KEY[key], c = t.columns[key];
      const { now, before } = H.lastYears(c);
      let last = -1;
      c.forEach((q, i) => { if (q) last = i; });
      const diff = now && before ? now.mean - before.mean : null;
      const size = diff == null ? null : average(key, Math.abs(diff), { diff: true }).replace('+', '').replace(/ of \d+$/, '');
      const words = !now ? `last recorded ${MONTH_YEAR.format(parseDate(`${H.monthAt(t.start, last)}-01`))}` : diff == null ? '' : /^0(\.0)? /.test(`${size} `) || /^0(\.0)?%$/.test(size) ? 'the same as the year before'
        : `${diff > 0 ? 'up' : 'down'} ${size} from the year before`;
      return h('span', { class: 'hh-year-row' },
        h('span', { class: 'hh-year-name' }, meta.label), h('span', { class: 'hh-year-value' }, average(key, (now || c[last]).mean)),
        monthLine(c), h('span', { class: 'hh-year-foot' }, words));
    }
    // The space between two Januaries, as a part of the width.
    const januaries = (t) => Array.from({ length: t.months }, (_, i) => i).filter((i) => H.monthAt(t.start, i).endsWith('-01'));
    function monthLine(c) {
      const t = years.table, v = c.map((q) => q && q.mean), some = v.filter((q) => q != null);
      const low = Math.min(...some), high = Math.max(...some);
      const at = v.map((q, i) => (q == null ? null : [((i + 0.5) / t.months) * 1000, high === low ? 20 : 36 - ((q - low) / (high - low)) * 32]));
      return s('svg', { class: 'hh-months', viewBox: '0 0 1000 40', preserveAspectRatio: 'none', 'aria-hidden': 'true', focusable: 'false' },
        januaries(t).map((i) => s('line', { class: 'axis', x1: (i / t.months) * 1000, x2: (i / t.months) * 1000, y1: 0, y2: 40 })),
        s('path', { class: 'hh-line', d: linePath(at) }),
        // A month on its own, with nothing on either side, is a dot: a line needs two.
        s('path', { class: 'hh-line hh-lone', d: at.filter((p, i) => p && !at[i - 1] && !at[i + 1]).map((p) => `M${p[0].toFixed(1)},${p[1].toFixed(1)}h0.01`).join('') }));
    }
    function axis(t) {
      const at = januaries(t), every = Math.ceil(at.length / 7);
      const labels = at.length ? at.filter((_, i) => (at.length - 1 - i) % every === 0) : [0];
      return h('span', { class: 'hh-year-axis', 'aria-hidden': 'true' }, labels.map((i) => h('span', { style: `left:${((i / t.months) * 100).toFixed(2)}%` }, H.monthAt(t.start, i).slice(0, 4))));
    }

    // ---- a chart of days, weeks or months -----------------------------------------------------------------------------------
    const last = () => my.data.t.days - 1;
    // The first day drawn: with everything asked for, the month this area's first number is in, so no chart opens on empty years.
    let begin = 0;
    function findBegin(keys) {
      begin = from();
      if (my.areaDays) return;
      const firsts = keys.map((k) => (col(k) || []).findIndex((v) => v != null)).filter((n) => n >= 0);
      if (!firsts.length) return;
      begin = Math.max(0, Math.min(...firsts));
      if (stretch() > 400) begin = Math.max(0, begin - Number(iso(begin).slice(8, 10)) + 1);
    }
    const stretch = () => last() - begin + 1;
    const columns = () => (body.clientWidth >= 700 ? 2 : 1);
    const chartWidth = () => (columns() === 1 ? width() : Math.floor((body.clientWidth - 14) / 2) - 28);
    const by = () => (stretch() <= 45 ? 'day' : stretch() <= 400 ? 'week' : 'month');
    const each = () => ({ day: 'day', week: 'week', month: 'month' })[by()];
    const date = (n, f = DAY) => f.format(parseDate(iso(n)));
    const name = (b) => (by() === 'day' ? date(b.from) : by() === 'week' ? `${date(b.from, DAY_SHORT)} to ${date(b.to)}` : MONTH_YEAR.format(parseDate(iso(b.from))));
    const groups = (key) => (by() === 'day' ? Array.from({ length: stretch() }, (_, i) => { const n = begin + i, v = (col(key) || [])[n]; return { from: n, to: n, mean: v == null ? null : v, n: v == null ? 0 : 1 }; })
      : H.buckets(col(key) || new Array(my.data.t.days).fill(null), my.data.t.origin, by(), begin));

    /** rows: [{ from, to, values: [number | null, …], text }], one per day, week or month; a null is a space.
        kind 'line': each value is a line. 'bar': one bar from zero. 'stack': the values on top of each other. series: [{ name, mark }]. */
    function periodChart({ title, note, rows, series, kind, measure, max = null, ticks = [], tick = (v) => NUMBER.format(v), extra = null }) {
      const some = rows.filter((r) => r.values.some((v) => v != null));
      if (!some.length) return null;
      const w = chartWidth(), height = 200, pad = { l: 46, r: 12, t: 12, b: 24 };
      const totals = some.flatMap((r) => (kind === 'stack' ? [r.values.reduce((a, v) => a + (v || 0), 0)] : r.values.filter((v) => v != null)));
      const dom = max ? { min: 0, max, step: 1, ticks } : KH.bodyUi.domainOf(kind === 'line' ? totals : [0, Math.max(...totals)]);
      const first = begin, span = stretch();
      const x = (n) => pad.l + ((n - first) / span) * (w - pad.l - pad.r); // the left edge of a day
      const y = (v) => pad.t + (1 - (v - dom.min) / (dom.max - dom.min || 1)) * (height - pad.t - pad.b);
      const id = `hh-p-${title.toLowerCase().replace(/[^a-z]+/g, '-')}`;
      const svg = s('svg', { class: 'chart-svg hh-chart', viewBox: `0 0 ${w} ${height}`, width: w, height, role: 'group', tabindex: 0,
        'aria-label': `${title}, ${plural(some.length, by(), `${by()}s`)} from ${date(first)} to ${date(last())}. Use the left and right arrow keys to read them.` });
      for (const t of dom.ticks) svg.append(s('line', { class: 'axis', x1: pad.l, x2: w - pad.r, y1: y(t), y2: y(t) }), s('text', { x: pad.l - 6, y: y(t) + 3.5, 'text-anchor': 'end' }, tick(t, dom.step)));
      for (const [n, text] of page.dateLabels(first, last(), (n) => x(n + (span <= 62 ? 0.5 : 0)))) {
        const at = x(n + (span <= 62 ? 0.5 : 0));
        svg.append(s('text', { x: Math.min(w - pad.r, Math.max(pad.l, at)), y: height - 6, 'text-anchor': at > w - 34 ? 'end' : at < pad.l + 18 ? 'start' : 'middle' }, text));
      }
      const middle = (r) => x((r.from + r.to + 1) / 2);
      if (kind === 'line') {
        series.forEach((q, k) => {
          const at = rows.map((r) => (r.values[k] == null ? null : [middle(r), y(r.values[k])]));
          svg.append(s('path', { class: `hh-line ${q.mark}`, d: linePath(at) }));
          at.forEach((p, i) => { if (p && !at[i - 1] && !at[i + 1]) svg.append(s('circle', { class: `hh-dot ${q.mark}`, cx: p[0].toFixed(1), cy: p[1].toFixed(1), r: 4 })); });
        });
      } else {
        for (const r of some) {
          const left = x(r.from), wide = Math.max(1, x(r.to + 1) - left - Math.min(2, (x(r.to + 1) - left) * 0.25));
          let sum = 0;
          r.values.forEach((v, k) => {
            if (!v) return;
            const top = y(sum + v), bottom = y(sum);
            sum += v;
            svg.append(s('rect', { class: `hh-part ${series[k].mark}`, x: left.toFixed(1), y: top.toFixed(1), width: Math.min(wide, 40).toFixed(1), height: Math.max(0.5, bottom - top - (k && kind === 'stack' && bottom - top > 3 ? 1 : 0)).toFixed(1) }));
          });
        }
      }
      const cross = s('line', { class: 'hh-cross', y1: pad.t, y2: height - pad.b, visibility: 'hidden' });
      svg.append(cross);
      const read = h('p', { class: 'hh-readout', role: 'status' }, `Touch the chart to read a ${by()}.`);
      let at = -1;
      const show = (i) => {
        if (i < 0 || i >= some.length || i === at) return;
        at = i;
        cross.setAttribute('x1', middle(some[i]).toFixed(1)); cross.setAttribute('x2', middle(some[i]).toFixed(1));
        cross.setAttribute('visibility', 'visible');
        read.textContent = `${name(some[i])}: ${some[i].text}`;
      };
      const under = (ev) => {
        const box = svg.getBoundingClientRect(), px = ((ev.clientX - box.left) / (box.width || 1)) * w;
        let best = 0;
        some.forEach((r, i) => { if (Math.abs(middle(r) - px) < Math.abs(middle(some[best]) - px)) best = i; });
        return best;
      };
      svg.addEventListener('pointerdown', (ev) => show(under(ev)));
      svg.addEventListener('pointermove', (ev) => { if (ev.pointerType === 'mouse' || ev.buttons) show(under(ev)); });
      svg.addEventListener('keydown', (ev) => {
        const to = { ArrowLeft: at < 0 ? some.length - 1 : at - 1, ArrowRight: at + 1, Home: 0, End: some.length - 1 }[ev.key];
        if (to == null) return;
        ev.preventDefault();
        show(Math.max(0, Math.min(some.length - 1, to)));
      });
      const table = h('details', { class: 'inline-details hh-table' }, h('summary', {}, 'Every number'));
      table.addEventListener('toggle', () => {
        if (!table.open || table.dataset.ready) return;
        table.dataset.ready = '1';
        table.append(h('ul', { class: 'hh-numbers' }, some.slice().reverse().map((r) => h('li', {}, `${name(r)}: ${r.text}`))));
      });
      return h('section', { class: 'card', 'aria-labelledby': id },
        h('div', { class: 'hh-card-h' }, h('h2', { class: 'card-title', id }, title),
          measure ? h('button', { class: 'link-btn', type: 'button', 'aria-label': `Look closer at ${title}`, onclick: () => go({ tab: 'measure', measure, by: null, days: my.areaDays }, { focus: true }) }, 'Look closer') : null),
        series.length > 1 ? h('ul', { class: 'hh-key' }, series.map((q) => h('li', {}, h('span', { class: `hh-key-mark ${kind === 'line' ? 'line' : ''} ${q.mark}`, 'aria-hidden': 'true' }), q.name))) : null,
        svg, h('div', { class: 'hh-read' }, read), note ? h('p', { class: 'muted small' }, note) : null, extra, table);
    }

    const tickOf = (meta) => (v, step) => (step >= 1 ? NUMBER.format(Math.round(v)) : v.toFixed(step >= 0.1 ? 1 : 2));
    const unit = (key) => H.unitOf(H.BY_KEY[key], my.units);
    /** One measure, or several with the same unit, as lines or bars. */
    function chartOf(title, keys, { kind = 'line', names = null, note = '', marks = ['', 'second'] } = {}) {
      const here = keys.filter((k) => col(k));
      if (!here.length) return null;
      const all = here.map((k) => groups(k));
      const rows = all[0].map((b, i) => {
        const v = all.map((g) => g[i].mean);
        return { from: b.from, to: b.to, values: v.map((q, k) => (kind === 'stack' && q == null ? null : H.shown(H.BY_KEY[here[k]], q, my.units))),
          text: here.map((k, j) => `${here.length > 1 ? `${names[keys.indexOf(k)]} ` : ''}${average(k, v[j])}`).join(', ') + (by() === 'day' ? '' : ` (${plural(Math.max(...all.map((g) => g[i].n)), 'day', 'days')})`) };
      });
      return periodChart({ title: `${title} (${unit(here[0])})`, rows, kind, note, series: here.map((k) => ({ name: names ? names[keys.indexOf(k)] : '', mark: marks[keys.indexOf(k)] })),
        measure: here.length === 1 ? here[0] : null, tick: tickOf(H.BY_KEY[here[0]]) });
    }
    const averages = () => (by() === 'day' ? '' : `Averages for each ${each()}.`);

    // ---- lists of bars ------------------------------------------------------------------------------------------------------
    /** items: [{ name, part (0 to 1 of the longest), value }]. */
    const barList = (items, cls = '') => h('ul', { class: `hh-bars ${cls}` }, items.map((q) => h('li', {}, h('span', { class: 'hh-bar-name' }, q.name),
      h('span', { class: 'hh-bar-track', 'aria-hidden': 'true' }, h('span', { class: 'hh-bar-fill', style: `width:${(q.part * 100).toFixed(1)}%` })), h('span', { class: 'hh-bar-value' }, q.value))));
    const card = (id, title, ...parts) => h('section', { class: 'card', 'aria-labelledby': id }, h('h2', { class: 'card-title', id }, title), parts);

    // ---- the foods, meals and hours, and the workouts by sport (GET /api/history/habits) ------------------------------------
    let habits = null; // { of: the stretch, answer }
    function withHabits(box, fill) {
      const start = [iso(from()), my.data.answer.first || iso(from())].sort()[1], end = my.data.today;
      if (start > end) return;
      const of = `${start}/${end}`;
      const put = () => { if (document.contains(box) && habits && habits.of === of) { clear(box); fill(habits.answer); } };
      if (habits && habits.of === of) { requestAnimationFrame(put); return; }
      box.append(h('p', { class: 'card empty-state', role: 'status' }, 'Loading…'));
      const zone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
      api.historyHabits(start, end, zone).then((answer) => { habits = { of, answer }; put(); },
        () => { if (document.contains(box)) clear(box).append(h('p', { class: 'card empty-state' }, 'This part could not be loaded. Try again in a moment.')); });
    }

    function foodsCard(a) {
      const box = h('div', {});
      const draw = () => {
        const byKcal = my.foodsBy === 'kcal';
        const list = a.foods.filter((f) => !byKcal || f.kcal).sort((p, q) => (byKcal ? q.kcal - p.kcal : q.times - p.times || (q.kcal || 0) - (p.kcal || 0)));
        const top = list.length ? (byKcal ? list[0].kcal : list[0].times) : 1;
        const shown = list.slice(0, my.foodsAll ? 30 : 10);
        clear(box).append(choice('Order by', [['times', 'How often'], ['kcal', 'Calories']], byKcal ? 'kcal' : 'times', (v) => { my.foodsBy = v; draw(); }),
          barList(shown.map((f) => ({ name: f.name, part: (byKcal ? f.kcal : f.times) / top, value: byKcal ? `${pct(f.kcal / a.kcal)} of calories` : plural(f.times, 'time', 'times') })), 'hh-wide'));
        if (list.length > 10) box.append(h('button', { class: 'link-btn', type: 'button', 'aria-expanded': my.foodsAll ? 'true' : 'false', onclick: () => { my.foodsAll = !my.foodsAll; draw(); } }, my.foodsAll ? 'Show fewer' : 'Show more'));
      };
      draw();
      return card('hh-foods-h', 'Foods you eat most', box, h('p', { class: 'muted small' }, `From ${plural(a.food_days, 'day', 'days')} with food logged.`));
    }
    const MEAL = { breakfast: 'Breakfast', lunch: 'Lunch', dinner: 'Dinner', snack: 'Snacks' };
    function mealsCard(a) {
      const top = Math.max(...a.meals.map((q) => q.kcal));
      return card('hh-meals-h', 'Calories by meal', barList(a.meals.map((q) => ({ name: MEAL[q.meal] || q.meal, part: q.kcal / (top || 1), value: `${pct(q.kcal / (a.kcal || 1))}, ${NUMBER.format(Math.round(q.kcal / q.days))} kcal` })), 'hh-names'),
        h('p', { class: 'muted small' }, 'The share of all calories, and the average on days you logged that meal.'));
    }
    function hoursCard(a) {
      const hours = new Array(24).fill(0);
      for (const [n, kcal] of a.hours) hours[n] = kcal;
      const total = hours.reduce((p, q) => p + q, 0), top = Math.max(...hours);
      if (!total) return null;
      const w = chartWidth(), height = 150, pad = { l: 8, r: 8, t: 8, b: 24 }, step = (w - pad.l - pad.r) / 24;
      const svg = s('svg', { class: 'chart-svg hh-chart', viewBox: `0 0 ${w} ${height}`, width: w, height, role: 'group', tabindex: 0, 'aria-label': 'Calories by the hour they were logged. Use the left and right arrow keys to read each hour.' },
        s('line', { class: 'axis', x1: pad.l, x2: w - pad.r, y1: height - pad.b, y2: height - pad.b }));
      const bars = hours.map((v, n) => s('rect', { class: 'hh-part', x: (pad.l + n * step + 1).toFixed(1), width: (step - 2).toFixed(1), y: (height - pad.b - (v / top) * (height - pad.t - pad.b)).toFixed(1), height: ((v / top) * (height - pad.t - pad.b)).toFixed(1), rx: 2 }));
      svg.append(...bars);
      for (const n of [0, 6, 12, 18]) svg.append(s('text', { x: pad.l + n * step, y: height - 6, 'text-anchor': n ? 'middle' : 'start' }, hourText(n)));
      const read = h('p', { class: 'hh-readout', role: 'status' }, 'Touch the chart to read an hour.');
      let at = -1;
      const show = (n) => { at = Math.max(0, Math.min(23, n)); bars.forEach((b, i) => b.classList.toggle('picked', i === at)); read.textContent = `${hourText(at)} to ${hourText(at + 1)}: ${pct(hours[at] / total)} of calories`; };
      const under = (ev) => { const box = svg.getBoundingClientRect(); return Math.floor((((ev.clientX - box.left) / (box.width || 1)) * w - pad.l) / step); };
      svg.addEventListener('pointerdown', (ev) => show(under(ev)));
      svg.addEventListener('pointermove', (ev) => { if (ev.pointerType === 'mouse' || ev.buttons) show(under(ev)); });
      svg.addEventListener('keydown', (ev) => { const to = { ArrowLeft: at < 0 ? 23 : at - 1, ArrowRight: at + 1, Home: 0, End: 23 }[ev.key]; if (to != null) { ev.preventDefault(); show(to); } });
      const most = H.busiest(hours);
      return card('hh-hours-h', 'Calories by time of day', h('p', { class: 'hh-say' }, h('b', {}, `Most between ${hourText(most.from)} and ${hourText(most.to)}: ${pct(most.share)} of calories.`)),
        svg, h('div', { class: 'hh-read' }, read), h('p', { class: 'muted small' }, 'By the time you logged the food. Food added on a later day is left out here.'));
    }
    function sportsCard(a) {
      if (!a.sports.length) return null;
      const top = a.sports[0].times;
      return card('hh-sports-h', 'Workouts by kind', barList(a.sports.slice(0, 12).map((q) => ({ name: sentence(q.sport), part: q.times / top, value: `${plural(q.times, 'time', 'times')}${q.kcal ? `, ${NUMBER.format(Math.round(q.kcal / q.times))} kcal each` : ''}` })), 'hh-wide'));
    }
    const ZONES = ['Below zone 1', 'Zone 1', 'Zone 2', 'Zone 3', 'Zone 4', 'Zone 5'];
    function zonesCard(a) {
      const total = a.zone_minutes ? a.zone_minutes.reduce((p, q) => p + q, 0) : 0;
      if (!total) return null;
      const top = Math.max(...a.zone_minutes);
      return card('hh-zones-h', 'Heart rate zones in workouts', barList(a.zone_minutes.map((v, i) => ({ name: ZONES[i], part: v / top, value: `${pct(v / total)}, ${v >= 60 ? `${NUMBER.format(Math.round(v / 60))} h` : `${v} min`}` })), 'hh-names'),
        h('p', { class: 'muted small' }, 'As Whoop measured them. Zone 5 is the hardest.'));
    }

    // ---- by year ------------------------------------------------------------------------------------------------------------
    function yearTable(area) {
      const box = h('div', {});
      const fill = () => {
        const t = years.table, keys = area.table.filter((k) => t.columns[k]);
        const rows = new Map();
        for (const k of keys) for (const y of H.byYear(t.columns[k], t.start)) { if (!rows.has(y.year)) rows.set(y.year, {}); rows.get(y.year)[k] = y; }
        if (rows.size < 2) return;
        const thisYear = Number(my.data.today.slice(0, 4));
        box.append(card('hh-by-year-h', 'Year by year', h('div', { class: 'hh-scroll', tabindex: '0', role: 'region', 'aria-label': 'Averages by year' }, h('table', { class: 'data-table hh-two' },
          h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, 'Year'), keys.map((k) => h('th', { scope: 'col', class: 'num' }, H.BY_KEY[k].label.replace('Blood pressure, ', 'BP, '), h('small', {}, unit(k)))))),
          h('tbody', {}, [...rows].sort((p, q) => q[0] - p[0]).map(([year, r]) => h('tr', {}, h('th', { scope: 'row' }, String(year), year === thisYear ? h('small', {}, 'so far') : null),
            keys.map((k) => h('td', { class: 'num' }, r[k] ? [average(k, r[k].mean, { unit: !!H.BY_KEY[k].duration }), h('small', {}, plural(r[k].n, 'day', 'days'))] : '–'))))))),
        h('p', { class: 'muted small' }, 'Averages of the days with a number.')));
      };
      if (yearsLoaded()) fill(); else askYears().then(() => { if (document.contains(box) && yearsLoaded()) fill(); });
      return box;
    }

    // ---- the four areas -----------------------------------------------------------------------------------------------------
    const active = () => {
      if (!col('active_day')) return null;
      const week = by() === 'day' ? 'week' : by();
      const rows = H.buckets(col('active_day'), my.data.t.origin, week, begin).map((b) => ({ from: b.from, to: b.to, values: [b.n ? b.mean * 7 : null], text: b.n ? `${plural(Math.round(b.mean * b.n), 'active day', 'active days')} of ${b.n}` : '' }));
      return periodChart({ title: 'Active days a week', rows, kind: 'bar', max: 7, ticks: [0, 2, 4, 6, 7], series: [{ mark: '' }],
        note: 'A day counts with a workout, a Whoop strain of 10 or more, or “I was more active today”.' });
    };
    const recoveryBands = () => {
      if (!col('recovery_pct') || by() === 'day') return null;
      const rows = H.bands(col('recovery_pct'), my.data.t.origin, by(), begin, [34, 67]).map((b) => ({ from: b.from, to: b.to, values: b.shares ? [...b.shares].reverse().map((v) => v * 100) : [null, null, null],
        text: b.shares ? `${pct(b.shares[2])} high, ${pct(b.shares[1])} medium, ${pct(b.shares[0])} low (${plural(b.n, 'day', 'days')})` : '' }));
      return periodChart({ title: 'High, medium and low recovery days (%)', rows, kind: 'stack', max: 100, ticks: [0, 50, 100], series: [{ name: 'High, 67% and up', mark: 'r4' }, { name: 'Medium, 34 to 66%', mark: 'r2' }, { name: 'Low, under 34%', mark: 'r1' }], note: 'The three bands are Whoop’s own.' });
    };
    const CHARTS = new Map(Object.entries({
      body: () => [chartOf('Weight', ['weight_kg'], { note: averages() }), chartOf('Body fat', ['body_fat_pct']),
        chartOf('Muscle', ['muscle_kg']), chartOf('Body water', ['water_kg']), chartOf('Bone', ['bone_kg'], { note: 'The scale estimates fat, muscle, water and bone.' }),
        chartOf('Blood pressure', ['systolic', 'diastolic'], { names: ['Top number', 'Bottom number'], note: averages() }), chartOf('Pulse', ['pulse'])],
      food: () => [chartOf('Calories a day', ['calories_kcal'], { kind: 'bar', note: by() === 'day' ? 'Today is left out until the day is over.' : 'Averages of the days with food logged.' })],
      recovery: () => [chartOf('Sleep stages', ['deep_minutes', 'rem_minutes', 'light_minutes', 'awake_minutes'], { kind: 'stack', names: ['Deep', 'REM', 'Light', 'Awake'], marks: ['r5', 'r3', 'r1', 'r0'], note: averages() }),
        chartOf('Sleep and sleep needed', ['sleep_minutes', 'sleep_need_minutes'], { names: ['Slept', 'Needed, says Whoop'] }), recoveryBands(), chartOf('Recovery', ['recovery_pct']),
        chartOf('Heart rate variability', ['hrv_ms']), chartOf('Resting heart rate', ['resting_hr']), chartOf('Breathing rate asleep', ['respiratory_rate']),
        chartOf('Blood oxygen', ['spo2_pct']), chartOf('Skin temperature', ['skin_temp_c']), chartOf('Sleep consistency', ['sleep_consistency_pct'])],
      activity: () => [active(), chartOf('Calories burned a day', ['burned_kcal'], { kind: 'bar', note: averages() }),
        col('calories_kcal') && col('burned_kcal') ? chartOf('Calories eaten and burned', ['calories_kcal', 'burned_kcal'], { names: ['Eaten', 'Burned'], note: 'Whoop estimates what you burn. Food you did not log is missing from the other line.' }) : null,
        chartOf('Strain', ['strain'], { kind: 'bar' }), chartOf('Workout time a day', ['workout_minutes'], { kind: 'bar' })],
    }));
    function drawArea() {
      const area = AREAS[my.area] || AREAS[my.area = 'body'];
      body.append(choice('Part of your health', ORDER.map((n) => [n, n === 'recovery' ? 'Sleep' : AREAS[n].name]), my.area, (v) => go({ area: v })), h('h2', { class: 'hh-area-h' }, area.name));
      findBegin(area.keys);
      const make = CHARTS.get(my.area);
      const charts = typeof make === 'function' ? make().filter(Boolean) : [];
      const two = columns() === 2 ? 'hh-area two' : 'hh-area';
      const grid = h('div', { class: two }), late = h('div', { class: two });
      if (my.area === 'food') {
        if (charts.length && H.present(col('calories_kcal'), begin).length >= 14) charts.push(weekdayCard(H.BY_KEY.calories_kcal, begin));
        withHabits(late, (a) => late.append(...(a.food_days ? [foodsCard(a), h('div', { class: 'hh-body' }, a.kcal ? mealsCard(a) : null, hoursCard(a))] : [])));
        body.append(late);
      }
      grid.append(...charts);
      body.append(grid);
      if (my.area === 'activity') { body.append(late); withHabits(late, (a) => late.append(...[sportsCard(a), zonesCard(a)].filter(Boolean))); }
      if (!charts.length) body.append(h('section', { class: 'card empty-state' }, h('p', {}, my.areaDays ? `Nothing here in this stretch. ${area.none}` : area.none),
        my.area === 'food' ? null : h('button', { class: 'link-btn', type: 'button', onclick: () => router.show('settings') }, 'Open Settings')));
      body.append(yearTable(area));
    }
    return { AREAS, drawYears, drawArea, forget };
  };
})();
