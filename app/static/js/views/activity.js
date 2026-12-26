/* Kidney Diet Log — Activity and recovery from Whoop, and higher targets on active days (design note 28; app/activity.py).

   * KH.activityViews.show(start, end, source): the "Activity and recovery" card on Trends: calories burned, strain, recovery,
     resting heart rate, HRV, sleep and workouts for the period. It is shown only when there is something to show. A small bar
     chart of calories burned has a table under it with every value, so nothing depends on seeing the chart or on colour.
     `source` is a Care team share (js/views/sharing.js reads()); without the "activity and recovery" area the card stays hidden.
   * KH.activityViews.todayBlock(day, profile, reload): on Today, with the setting on: "I was more active today", what an active day
     raised and why, and for people with diabetes one plain line about carbs and the care team.
   * KH.activityViews.setting(box): Profile → Daily targets → "Raise my targets on active days". It saves by itself.
   * KH.activityViews.whereToTurnOn(): one line in Settings → Withings and Whoop that leads there.

   HRV, recovery, sleep and strain are shown, never acted on: nothing here suggests, warns or changes a target from them. No
   insulin advice, and nothing about treating a low. All text goes in with h() children (textContent), never as HTML. */
(() => {
  'use strict';
  // Formatters made once (toLocale…String made a new one on each call: slow in long lists). The text is the same.
  const COUNT = new Intl.NumberFormat('en-US');
  const KH = window.KH;
  const { h, s, $, clear, api, toast, toastError } = KH;
  const A = KH.activityRules;
  const { fmtDateShort, fmtMonthDay, daysBetween } = KH.util;

  const CARBS_LINE = 'Higher targets on active days change your carbs; your care team can help you plan insulin for exercise.';
  const ACCURACY = 'Tracker calories can be off by a lot, in either direction.';
  const NOT_ACTED_ON = 'Recovery, HRV, sleep and strain are shown for you and your care team. The app does not change anything because of them.';
  const fmtKcal = (n) => `${COUNT.format(Math.round(n))} kcal`;
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  const fmtSleep = (min) => (min == null ? '–' : `${Math.floor(min / 60)} h ${String(min % 60).padStart(2, '0')} min`);
  const dash = (v, unit = '') => (v == null ? '–' : `${v}${unit}`);
  const tenth = (v, unit = '') => (v == null ? '–' : `${Number(v).toFixed(1)}${unit}`);

  // ---- Today --------------------------------------------------------------------------------------------------------------
  const MORE_WORDS = { 1: 'A little more', 2: 'A lot more' };
  function targetText(key, v) {
    const { NUT, fmtNum } = KH.rules;
    const unit = NUT[key].unit;
    if (typeof v === 'number') return `${fmtNum(v, key)} ${unit}`;
    if (v.min != null && v.max != null && v.min !== v.max) return `${fmtNum(v.min, key)}–${fmtNum(v.max, key)} ${unit}`;
    return `${fmtNum(v.max ?? v.min, key)} ${unit}`;
  }
  const stays = (kidney) => `Sodium, potassium, phosphorus, calcium, fluid and carbohydrate per meal stay the same.${kidney ? ' Protein does too, because of your kidneys.' : ''}`;

  /** What Today says about an active day. `day` is GET /api/log's answer with `active_day` set. */
  function todayLines(day, profile) {
    const a = day.active_day, x = day.calorie_extra;
    if (a.source) {
      const how = a.source === 'you' ? `You said you were ${MORE_WORDS[a.level].toLowerCase()} active: about ${a.percent}% more energy, ${a.level === 2 ? 'two activity levels' : 'one activity level'} up.`
        : `Whoop has counted ${fmtKcal(x.burned_kcal)} burned so far. Your usual quiet day is ${fmtKcal(x.quiet_kcal)} `
          + `(the lowest quarter of your finished Whoop days in the last ${A.QUIET_WINDOW_DAYS}). ${x.share_pct}% of the difference counts`
          + `${x.ceiling_kcal != null ? `, at most ${fmtKcal(x.ceiling_kcal)} a day` : ''}. ${ACCURACY}`;
      return { title: a.source === 'you' ? 'Targets raised: you were more active' : 'Targets raised: Whoop counted an active day',
        lines: a.raised.map((r) => `${KH.rules.NUT[r.nutrient].label}: ${targetText(r.nutrient, r.base)} → ${targetText(r.nutrient, r.target)}`),
        why: `${how} The other targets rise in the same proportion as calories. ${stays(A.hasKidneyDisease(profile))}` };
    }
    if (x && x.quiet_kcal == null) {
      return { title: null, why: null, lines: [`Whoop raises your targets once it has ${A.QUIET_MIN_DAYS} finished days in the last ${A.QUIET_WINDOW_DAYS} (${x.history_days} so far).`] };
    }
    if (x) return { title: null, why: null, lines: [`Nothing raised from Whoop so far: ${fmtKcal(x.burned_kcal)} burned, and your usual quiet day is ${fmtKcal(x.quiet_kcal)}.`] };
    return { title: null, why: null, lines: [] };
  }

  function todayBlock(day, profile, reload) {
    const a = day.active_day;
    const t = todayLines(day, profile);
    const box = h('div', { class: 'activity-extra', id: 'today-activity-extra' });
    const isToday = day.date === KH.util.todayStr();
    const say = (level) => async () => {
      const buttons = [...box.querySelectorAll('button')];
      buttons.forEach((el) => { el.disabled = true; });
      try {
        await api.setMoreActive(day.date, level);
        toast(level ? 'Targets raised for this day.' : 'Targets are back to your usual ones.', 'ok');
        await reload();
        const next = $('#today-more-active');
        if (next) next.focus();
      } catch (e) {
        buttons.forEach((el) => { el.disabled = false; });
        if (!e.handled) toastError(e);
      }
    };
    if (!a.level) {
      const btn = h('button', { class: 'btn secondary', type: 'button', id: 'today-more-active' }, `I was more active ${isToday ? 'today' : 'this day'}`);
      btn.addEventListener('click', say(1));
      box.append(btn);
    } else {
      const seg = (level) => {
        const btn = h('button', { class: 'seg', type: 'button', id: level === a.level ? 'today-more-active' : null, 'aria-pressed': String(level === a.level) }, MORE_WORDS[level]);
        btn.addEventListener('click', say(level));
        return btn;
      };
      const undo = h('button', { class: 'link-btn', type: 'button' }, 'Take it back');
      undo.addEventListener('click', say(0));
      box.append(h('div', { class: 'activity-more' }, h('div', { class: 'segmented', role: 'group', 'aria-label': 'How much more active' }, seg(1), seg(2)), undo));
    }
    if (t.title) box.append(h('p', { class: 'activity-title' }, h('b', {}, t.title)));
    if (t.lines.length) box.append(h('ul', { class: 'activity-extra-lines' }, ...t.lines.map((line) => h('li', {}, line))));
    if (t.why) box.append(h('details', { class: 'activity-why' }, h('summary', {}, 'Why these numbers'), h('p', {}, t.why)));
    if (a.source && profile && profile.diabetes !== 'none') box.append(h('p', { class: 'hint', id: 'today-activity-carbs' }, CARBS_LINE));
    return box;
  }

  // The iPhone app works out Today itself: ask the server for the newest Whoop days now and then, and show the day again if they moved it.
  let askedAt = 0;
  function refreshOnPhone(reload) {
    if (!(KH.flags && KH.flags.DEVICE === true) || Date.now() - askedAt < 15 * 60 * 1000) return;
    askedAt = Date.now();
    api.activity().then((res) => { if (res.extra && res.extra.enabled) reload(); }).catch(() => { /* Today keeps the last copy */ });
  }

  const askAgain = () => { askedAt = 0; };

  // ---- Profile → Daily targets: "Raise my targets on active days" -----------------------------------------------------------
  function setting(box) {
    if (!box) return;
    api.activity().then((res) => fillSetting(box, res)).catch(() => { clear(box).append(h('p', { class: 'hint' }, 'The active-day setting could not be loaded.')); });
  }

  function fillSetting(box, res) {
    const extra = res.extra || { enabled: false, share_pct: A.SHARE_DEFAULT, ceiling_kcal: null };
    const on = h('input', { type: 'checkbox', id: 'pf-active-on' });
    on.checked = !!extra.enabled;
    const share = h('input', { type: 'number', id: 'pf-active-share', min: String(A.SHARE_MIN), max: String(A.SHARE_MAX), step: '5',
      inputmode: 'numeric', value: String(extra.share_pct || A.SHARE_DEFAULT) });
    const ceiling = h('input', { type: 'number', id: 'pf-active-ceiling', min: String(A.CEILING_MIN), max: String(A.CEILING_MAX), step: '50',
      inputmode: 'numeric', placeholder: 'no limit', value: extra.ceiling_kcal == null ? '' : String(extra.ceiling_kcal) });
    const err = h('p', { class: 'form-error', id: 'pf-active-error', role: 'alert' });
    const hasWhoop = (res.days || []).length > 0;
    const fields = h('div', { class: 'activity-extra-fields', id: 'pf-active-fields' },
      h('label', { class: 'label', for: 'pf-active-share' }, 'How much of Whoop\'s extra to count (%)'), share,
      h('label', { class: 'label', for: 'pf-active-ceiling' }, 'Most extra calories in a day (optional)'), ceiling);
    const show = () => { fields.hidden = !on.checked || !hasWhoop; };
    show();
    const save = async () => {
      err.textContent = '';
      const shareN = Number(share.value);
      const ceilingN = ceiling.value.trim() === '' ? null : Number(ceiling.value);
      if (!Number.isInteger(shareN) || shareN < A.SHARE_MIN || shareN > A.SHARE_MAX) { err.textContent = `The share is a whole number from ${A.SHARE_MIN} to ${A.SHARE_MAX}.`; return; }
      if (ceilingN != null && (!Number.isInteger(ceilingN) || ceilingN < A.CEILING_MIN || ceilingN > A.CEILING_MAX)) {
        err.textContent = `The most extra in a day is a whole number from ${A.CEILING_MIN} to ${A.CEILING_MAX}, or empty.`; return;
      }
      on.disabled = true;
      try {
        const out = await api.setActivityExtra({ enabled: on.checked, share_pct: shareN, ceiling_kcal: ceilingN });
        toast(out.enabled ? 'Your targets rise on active days.' : 'Your targets stay the same every day.', 'ok');
      } catch (e) { on.checked = !!extra.enabled; if (!e.handled) toastError(e); } finally { on.disabled = false; show(); }
    };
    // It saves by itself, so the rest of the form must not read as "not saved yet".
    for (const el of [on, share, ceiling]) {
      el.addEventListener('input', (e) => e.stopPropagation());
      el.addEventListener('change', (e) => { e.stopPropagation(); save(); });
    }
    clear(box).append(
      h('label', { class: 'check', for: 'pf-active-on' }, on, ' Raise my targets on active days'),
      h('p', { class: 'hint' }, `${hasWhoop ? 'Whoop does it by itself. You can also tap' : 'Tap'} "I was more active today" on Today. Calories, carbohydrate, protein, fat, fiber and sugars rise together. `
        + 'Sodium, potassium, phosphorus, calcium and fluid stay the same' + (KH.brand && KH.brand.edition === 'general' ? '.' : ', and so does protein with kidney disease.')),
      fields, err);
  }

  // Settings → Withings and Whoop → Whoop: where the switch is.
  function whereToTurnOn() {
    return h('p', { class: 'hint', id: 'set-whoop-extra' }, 'Whoop can raise your targets on active days: ',
      h('button', { class: 'link-btn', type: 'button', onclick: () => {
        KH.router.show('profile');
        const box = $('#targets-active');
        if (box) box.scrollIntoView({ block: 'center' });
      } }, 'turn it on in Profile'), '.');
  }

  // ---- Trends: the Activity and recovery card -----------------------------------------------------------------------------
  const card = $('#activity-trends');
  const body = $('#activity-trends-body');
  let req = 0;

  function average(rows, key) {
    const vals = rows.map((r) => r[key]).filter((v) => typeof v === 'number');
    return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
  }

  function kcalChart(days, start, end) {
    const width = 320, height = 120, padL = 36, padB = 18, padT = 6;
    const n = daysBetween(start, end) + 1;
    const slot = (width - padL) / n;
    const max = Math.max(...days.map((d) => d.kcal || 0), 1);
    const top = Math.ceil(max / 500) * 500;
    const y = (v) => padT + (height - padT - padB) * (1 - v / top);
    const shown = days.filter((d) => d.kcal != null);
    const svg = s('svg', { class: 'chart-svg activity-chart', viewBox: `0 0 ${width} ${height}`, role: 'img',
      'aria-label': `Calories burned each day, ${plural(shown.length, 'day', 'days')} from Whoop, between ${fmtKcal(Math.min(...shown.map((d) => d.kcal)))} `
        + `and ${fmtKcal(Math.max(...shown.map((d) => d.kcal)))}. The table under the chart lists every day.` });
    for (const tick of [0, top / 2, top]) {
      svg.append(s('line', { class: 'axis', x1: padL, x2: width, y1: y(tick), y2: y(tick) }),
        s('text', { x: padL - 4, y: y(tick) + 3.5, 'text-anchor': 'end' }, String(tick)));
    }
    for (const d of shown) {
      const i = daysBetween(start, d.date);
      const bar = s('rect', { class: `bar activity-bar${d.finished ? '' : ' ongoing'}`, x: padL + i * slot + slot * 0.15, y: y(d.kcal),
        width: Math.max(slot * 0.7, 1), height: Math.max(y(0) - y(d.kcal), 0) });
      bar.append(s('title', {}, `${fmtDateShort(d.date)}: ${fmtKcal(d.kcal)}${d.finished ? '' : ' so far'}`));
      svg.append(bar);
    }
    svg.append(s('text', { x: padL, y: height - 4 }, fmtMonthDay(start)), s('text', { x: width, y: height - 4, 'text-anchor': 'end' }, fmtMonthDay(end)));
    return svg;
  }

  function dayTable(days) {
    const head = ['Day', 'Burned', 'Strain', 'Recovery', 'Resting HR', 'HRV', 'Sleep'];
    const rows = [...days].reverse().map((d) => h('tr', {},
      h('th', { scope: 'row' }, fmtDateShort(d.date)),
      h('td', { class: 'num' }, d.kcal == null ? '–' : `${fmtKcal(d.kcal)}${d.finished ? '' : ' so far'}`),
      h('td', { class: 'num' }, tenth(d.strain)), h('td', { class: 'num' }, dash(d.recovery_pct, '%')),
      h('td', { class: 'num' }, dash(d.resting_hr, ' bpm')), h('td', { class: 'num' }, tenth(d.hrv_ms, ' ms')),
      h('td', { class: 'num' }, fmtSleep(d.sleep_minutes))));
    const table = h('table', { class: 'data-table body-table' },
      h('caption', { class: 'sr-only' }, 'Whoop days, newest first'),
      h('thead', {}, h('tr', {}, ...head.map((t, i) => h('th', { scope: 'col', class: i ? 'num' : '' }, t)))), h('tbody', {}, ...rows));
    return h('div', { class: 'body-table-wrap', tabindex: '0', role: 'region', 'aria-label': 'Whoop days, every value' }, table);
  }

  function workoutList(workouts) {
    if (!workouts.length) return null;
    return h('div', {}, h('h4', { class: 'activity-sub' }, plural(workouts.length, 'workout', 'workouts')),
      h('ul', { class: 'activity-workouts' }, ...[...workouts].reverse().map((w) => h('li', {},
        [fmtDateShort(w.date), w.sport || 'workout', w.minutes != null ? `${w.minutes} min` : null,
          w.kcal != null ? fmtKcal(w.kcal) : null, w.strain != null ? `strain ${Number(w.strain).toFixed(1)}` : null].filter(Boolean).join(' · ')))));
  }

  function summaryList(days) {
    const items = [
      ['Calories burned', average(days, 'kcal'), (v) => `${fmtKcal(v)} a day`],
      ['Strain', average(days, 'strain'), (v) => v.toFixed(1)],
      ['Recovery', average(days, 'recovery_pct'), (v) => `${Math.round(v)}%`],
      ['Resting heart rate', average(days, 'resting_hr'), (v) => `${Math.round(v)} bpm`],
      ['HRV', average(days, 'hrv_ms'), (v) => `${Math.round(v)} ms`],
      ['Sleep', average(days, 'sleep_minutes'), (v) => fmtSleep(Math.round(v))],
    ].filter(([, v]) => v != null);
    return h('dl', { class: 'activity-summary' }, ...items.flatMap(([label, v, f]) => [h('dt', {}, label), h('dd', {}, f(v))]));
  }

  async function show(start, end, source = null) {
    if (!card || !body) return;
    const my = ++req;
    if (source && !(source.areas || []).includes('activity')) { card.hidden = true; clear(body); return; }
    let res;
    try { res = await (source ? source.reads.activity(start, end) : api.activity(start, end)); } catch (e) {
      if (my === req) { card.hidden = true; clear(body); }
      return;
    }
    if (my !== req) return;
    const days = res.days || [];
    const workouts = res.workouts || [];
    if (!days.length && !workouts.length) { card.hidden = true; clear(body); return; }
    const sub = $('#activity-trends-sub');
    if (sub) sub.textContent = `from Whoop · average per day with data · ${plural(days.length, 'day', 'days')}`;
    const parts = [summaryList(days)];
    if (days.some((d) => d.kcal != null)) parts.push(kcalChart(days, start, end));
    if (days.length) parts.push(dayTable(days));
    const list = workoutList(workouts);
    if (list) parts.push(list);
    parts.push(h('p', { class: 'hint' }, `${ACCURACY} ${NOT_ACTED_ON}`));
    clear(body).append(...parts);
    card.hidden = false;
  }

  KH.activityViews = { askAgain, show, todayBlock, todayLines, refreshOnPhone, setting, whereToTurnOn, CARBS_LINE, ACCURACY, NOT_ACTED_ON };
})();
