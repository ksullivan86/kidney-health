/* Kidney Diet Log — core: DOM helpers, icons, the API client, shared state, toasts, theme,
   view router, sheets (dialogs) and the in-page confirmation. Vanilla ES2020, no dependencies,
   no HTML string sinks (the page runs under a strict CSP with Trusted Types; build DOM with
   KH.h / KH.s and textContent only).

   Everything hangs off window.KH. Load order (index.html): js/engine/*.js, core.js, js/mock/*.js,
   js/views/*.js, pwa.js, main.js. Talks only to same-origin /api/... (see ARCHITECTURE.md);
   ?mock=1 or window.KDL_PREVIEW runs against the in-page demo API (js/mock/*). */
(() => {
  'use strict';
  const KH = window.KH || (window.KH = {});
  const { NUT, MEAL_LABEL, fmtNum, pct } = KH.rules;

  // Demo mode runs an in-page copy of the server (no backend): `?mock=1` while developing, or
  // window.KDL_PREVIEW === true in the self-contained preview built by scripts/build_preview.py
  // (the preview's host does not pass a query string to the page).
  const PREVIEW = window.KDL_PREVIEW === true;
  // Device mode (design note 38): the app packed inside the iPhone app (scripts/build_preview.py --device) runs the same in-page
  // API with no server, starts empty, and keeps its data on the phone from the first start. It is always the preview build too.
  const DEVICE = PREVIEW && window.KDL_DEVICE === true;
  const QUERY = (() => { try { return String(location.search || ''); } catch (e) { return ''; } })();
  const MOCK = PREVIEW || /[?&]mock=1(?:&|$)/.test(QUERY);
  const MOCK_HD = MOCK && /[?&]hd=1(?:&|$)/.test(QUERY); // demo profile on hemodialysis (Mon/Wed/Fri)
  const THEME_KEY = 'kdl-theme';
  const SHOP_KEY = 'kdl-shop'; // shopping-list checkboxes live only in this browser
  const SVG_NS = 'http://www.w3.org/2000/svg';

  // ---------------------------------------------------------------------------
  // UI orderings and labels
  // ---------------------------------------------------------------------------
  // The general edition (design note 46; Feed Me) leads with calories, carbs, protein and sodium. Potassium and phosphorus stay
  // as optional goals further down, so the meal planner can still aim for them.
  const GENERAL = !!(KH.brand && KH.brand.edition === 'general');
  const KEY_NUMBERS = GENERAL ? ['calories_kcal', 'carbs_g', 'protein_g', 'fat_g', 'sodium_mg', 'potassium_mg']
    : ['carbs_g', 'protein_g', 'potassium_mg', 'phosphorus_mg', 'sodium_mg'];
  const ROW_NUMBERS = GENERAL ? ['calories_kcal', 'carbs_g', 'protein_g', 'fat_g', 'sodium_mg'] : ['carbs_g', 'potassium_mg', 'phosphorus_mg', 'sodium_mg'];
  const STATUS_ORDER = GENERAL
    ? ['calories_kcal', 'carbs_g', 'protein_g', 'fat_g', 'sat_fat_g', 'sodium_mg', 'fiber_g', 'sugar_g', 'fluid_ml', 'potassium_mg', 'phosphorus_mg', 'calcium_mg']
    : ['carbs_g', 'potassium_mg', 'phosphorus_mg', 'sodium_mg', 'protein_g', 'fluid_ml', 'calories_kcal', 'fat_g', 'sat_fat_g', 'calcium_mg', 'fiber_g', 'sugar_g'];
  // Shown on Today with the day's total also when the person set no target for them.
  const ALWAYS_SHOWN = GENERAL ? ['calories_kcal', 'carbs_g', 'protein_g', 'fat_g'] : ['fat_g'];
  const TREND_ORDER = GENERAL
    ? ['calories_kcal', 'carbs_g', 'protein_g', 'fat_g', 'sat_fat_g', 'sodium_mg', 'fiber_g', 'sugar_g', 'fluid_ml', 'potassium_mg', 'phosphorus_mg', 'calcium_mg']
    : ['potassium_mg', 'phosphorus_mg', 'sodium_mg', 'protein_g', 'carbs_g', 'fluid_ml', 'calories_kcal', 'fat_g', 'sat_fat_g', 'calcium_mg', 'fiber_g', 'sugar_g'];
  const PLAN_CHIPS = GENERAL ? ['calories_kcal', 'protein_g', 'carbs_g', 'fat_g', 'sodium_mg', 'fluid_ml', 'potassium_mg']
    : ['potassium_mg', 'phosphorus_mg', 'sodium_mg', 'protein_g', 'carbs_g', 'fluid_ml'];
  const STRIP_KEYS = GENERAL ? ['calories_kcal', 'protein_g', 'carbs_g', 'fat_g', 'sodium_mg'] : ['potassium_mg', 'phosphorus_mg', 'sodium_mg', 'protein_g'];
  const INTERDIALYTIC_KEYS = ['potassium_mg', 'sodium_mg', 'fluid_ml'];
  // Feed Me calls the people who help you a "Health coach", not a "Care team" (owner, 2026-12-20: "it shouldnt be called care team it
  // should be a coach or heath coach"). The screens keep one wording; main.js rewords every text shown with these rules, in order, so
  // the longer phrases go first. A lowercase "care team" in advice means your clinicians: Feed Me says "doctor" there.
  const TEAM_WORDS = GENERAL ? [
    [/\bRemove (.+?) from your Care team\b/g, 'Remove $1 as your health coach'],
    [/\bnot on anyone's Care team\b/g, "not anyone's health coach"],
    [/\bLeave (.+?)'s Care team\b/g, "Stop being $1's health coach"],
    [/\bYou left (.+?)'s Care team\b/g, "You are no longer $1's health coach"],
    [/\bYou joined (.+?)'s Care team\b/g, "You are now $1's health coach"],
    [/\bon (\S+)'s Care team\b/g, "among $1's health coaches"],
    [/\(a Care helper on Sam’s Care team\)/g, '(a Care helper who coaches Sam)'],
    [/\bYour Care team has (\d+) people\b/g, 'You have $1 health coaches'],
    [/\bEnd your whole Care team, its links and invites, and every Care team you are on\?/g, 'Remove all your health coaches, their links and invites, and stop coaching others?'],
    [/\bEnd (.+?)'s whole Care team, its links and invites, and every Care team they are on\?/g, "Remove all of $1's health coaches, their links and invites, and stop them coaching others?"],
    [/\bEnd Care team\b/g, 'End health coaching'],
    [/\bYour Care team was ended\b/g, 'Your health coaching was ended'],
    [/\bCare team ended for\b/g, 'Health coaching ended for'],
    [/Care teams you are on/g, 'People you coach'],
    [/whose Care team you are on/g, 'you coach'],
    [/people on your Care team/g, 'your health coaches'],
    [/\bto (your|their) Care team\b/g, 'as $1 health coach'],
    [/\bremove them from your Care team\b/g, 'remove them as your health coach'],
    [/\bon their Care team\b/g, 'among their health coaches'],
    [/\bYour Care team is\b/g, 'Your health coaches are'],
    [/\bThe Care team is\b/g, 'Health coaches are'],
    [/\bon your Care team\b/g, 'among your health coaches'],
    [/\bon the Care team\b/g, 'among the health coaches'],
    [/\bthe Care team\b/g, 'your health coaches'],
    [/\byour Care team\b/g, 'your health coach'],
    [/\bCare teams\b/g, 'Health coaches'],
    [/\bCare team\b/g, 'Health coach'],
    [/\bcare teams\b/g, 'doctors'],
    [/\bcare team\b/g, 'doctor'],
  ] : [];
  // Rewords one text with [pattern, words] rules (TEAM_WORDS, and "iPhone" on an iPad or a Mac). Returns the text unchanged when no rule matches.
  function reword(text, rules) {
    let out = text;
    for (const [re, words] of rules) out = out.replace(re, words);
    return out;
  }
  // Food flags about kidney disease: the general edition does not show them. Additives stay as plain facts.
  const KIDNEY_FLAGS = new Set(['avoid_ckd', 'low_potassium_fruit', 'phosphate_additive', 'potassium_additive']);
  const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']; // 0 = Monday, as in the contract
  const WEEKDAYS_LONG = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
  const RATING_LABEL = GENERAL ? {
    green: 'Green: nothing to watch',
    yellow: 'Yellow: some sodium or carbs, watch the portion',
    red: 'Red: high in sodium or carbs',
    unknown: 'Not complete: some foods do not list this value',
  } : {
    green: 'Green: generally kidney-friendly',
    yellow: 'Yellow: moderate, watch the portion',
    red: 'Red: high, needs careful consideration',
    unknown: 'Not complete: some foods do not list this value',
  };
  // "unknown": a total under its limit that misses values some foods do not list, so it may be higher (never green).
  const LEVEL_TEXT = { ok: 'OK', caution: 'Near limit', over: 'Over limit', unknown: 'Not complete' };
  // A range whose minimum equals its maximum is "about X" (protein 0.8 g/kg with diabetes, note 05 §4.8): it is a
  // target, not a limit, so its levels read "Near target" / "Above target" (v0.3.0 review L8). The level itself
  // (and its colour) stays the server's: how far above "about" still counts as on target is a clinical decision
  // the app does not make (handbook/REVIEW.md, "Food targets").
  const ABOUT_LEVEL_TEXT = { ok: 'OK', caution: 'Near target', over: 'Above target', unknown: 'Not complete' };
  // `key` (optional): a limit (potassium, sodium, phosphorus, fluid) is never an "about" target (nutrients.is_about).
  const isAboutTarget = (st, key = null) => !!st && st.min != null && st.target != null && Number(st.min) === Number(st.target)
    && !(key && KH.rules.NUT[key] && KH.rules.NUT[key].role === 'limit');
  // Targets with a min and a max. A range the person set always shows both numbers. Without kidney disease, a suggested mineral
  // carries the official upper level as its max: that shows as one number, unless the person asked for both (kept on this device).
  const UPPER_LEVELS = { phosphorus_mg: [3000, 4000], calcium_mg: [2000, 2500, 3000] }; // IOM 1997 and 2011 (design note 46)
  const RANGES_KEY = 'kdl-target-ranges';
  function rangesAsked() {
    try { const v = JSON.parse(localStorage.getItem(RANGES_KEY)); return Array.isArray(v) ? v : []; } catch (e) { return []; }
  }
  function askRange(key, on) {
    const keys = rangesAsked().filter((k) => k !== key);
    try { localStorage.setItem(RANGES_KEY, JSON.stringify(on ? [...keys, key] : keys)); } catch (e) { /* storage unavailable: until the page is left */ }
  }
  const isUpperLevel = (key, max, kidney) => !kidney && (UPPER_LEVELS[key] || []).includes(Number(max));
  const showsRange = (key, min, max, kidney) => min != null && max != null && Number(min) !== Number(max)
    && (!isUpperLevel(key, max, kidney) || rangesAsked().includes(key));
  const levelTextFor = (st, level, key = null) => (isAboutTarget(st, key) ? ABOUT_LEVEL_TEXT : LEVEL_TEXT)[level] || level;
  const LEVEL_RATING = { ok: 'green', caution: 'yellow', over: 'red', medium: 'yellow', high: 'red', unknown: 'unknown' };

  // ---------------------------------------------------------------------------
  // Small helpers
  // ---------------------------------------------------------------------------
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  function setAttrs(el, attrs) {
    if (!attrs) return el;
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === 'class') el.setAttribute('class', v);
      else if (k === 'text') el.textContent = v;
      else if (k === 'style') el.style.cssText = String(v); // CSSOM, not a style attribute: allowed by style-src 'self'
      else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? '' : String(v));
    }
    return el;
  }
  function appendChildren(el, children) {
    for (const c of children.flat(Infinity)) {
      if (c == null || c === false) continue;
      el.append(c.nodeType ? c : document.createTextNode(String(c)));
    }
    return el;
  }
  function h(tag, attrs, ...children) {
    return appendChildren(setAttrs(document.createElement(tag), attrs), children);
  }
  function s(tag, attrs, ...children) {
    return appendChildren(setAttrs(document.createElementNS(SVG_NS, tag), attrs), children);
  }
  function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); return el; }

  function localISO(d) {
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }
  function todayStr() { return localISO(new Date()); }
  function parseDate(str) { const [y, m, d] = str.split('-').map(Number); return new Date(y, m - 1, d); }
  function addDays(str, n) { const d = parseDate(str); d.setDate(d.getDate() + n); return localISO(d); }
  // Formatters made once (toLocaleDateString made a new one on each call: slow in long lists). The text is the same.
  const MONTH_DAY = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric' });
  const WEEKDAY_MONTH_DAY = new Intl.DateTimeFormat('en-US', { weekday: 'long', month: 'short', day: 'numeric' });
  const SHORT_WEEKDAY_MONTH_DAY = new Intl.DateTimeFormat('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
  const UP_TO_1 = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 });
  const dateText = (f, d) => (Number.isNaN(d.getTime()) ? 'Invalid Date' : f.format(d)); // as toLocaleDateString
  function fmtDateLong(str) {
    const d = parseDate(str);
    const t = todayStr();
    if (str === t) return `Today, ${dateText(MONTH_DAY, d)}`;
    if (str === addDays(t, -1)) return `Yesterday, ${dateText(MONTH_DAY, d)}`;
    if (str === addDays(t, 1)) return `Tomorrow, ${dateText(MONTH_DAY, d)}`;
    return dateText(WEEKDAY_MONTH_DAY, d);
  }
  function fmtDateShort(str) {
    return dateText(SHORT_WEEKDAY_MONTH_DAY, parseDate(str));
  }
  function fmtMonthDay(str) { return dateText(MONTH_DAY, parseDate(str)); }
  function fmtRange(start, end) { return `${fmtMonthDay(start)} – ${fmtMonthDay(end)}`; }
  function weekdayMon(str) { return (parseDate(str).getDay() + 6) % 7; } // 0 = Monday … 6 = Sunday
  function weekStartOf(str, weekStart) {
    const back = weekStart === 'sunday' ? parseDate(str).getDay() : weekdayMon(str);
    return addDays(str, -back);
  }
  function daysBetween(a, b) { return Math.round((parseDate(b) - parseDate(a)) / 86400000); }
  function defaultStatusFor(date) { return date > todayStr() ? 'planned' : 'eaten'; }
  function fmtChange(pctValue) {
    if (pctValue == null || !Number.isFinite(Number(pctValue))) return null;
    const n = Math.round(Number(pctValue) * 10) / 10;
    if (Math.abs(n) < 0.05) return 'no change';
    return `${n > 0 ? '+' : '−'}${UP_TO_1.format(Math.abs(n))} %`;
  }
  function defaultMealForNow() {
    const hr = new Date().getHours();
    if (hr < 10) return 'breakfast';
    if (hr < 14) return 'lunch';
    if (hr < 17) return 'snack';
    if (hr < 21) return 'dinner';
    return 'snack';
  }
  function debounce(fn, ms) {
    let t;
    return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
  }
  function qs(params) {
    const u = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) if (v != null && v !== '') u.set(k, v);
    return u.toString();
  }
  function numOrNull(v) {
    if (v == null) return null;
    const str = String(v).trim();
    if (str === '') return null;
    const n = Number(str);
    return Number.isFinite(n) ? n : null;
  }

  // ---------------------------------------------------------------------------
  // Icons
  // ---------------------------------------------------------------------------
  function ratingIcon(ratingOrLevel, opts = {}) {
    const r = LEVEL_RATING[ratingOrLevel] || ratingOrLevel || 'green';
    const label = opts.label || RATING_LABEL[r];
    const svg = s('svg', { class: `rating ${r}`, viewBox: '0 0 24 24', focusable: 'false' });
    if (opts.decorative) svg.setAttribute('aria-hidden', 'true');
    else { svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', label); svg.append(s('title', {}, label)); }
    if (r === 'green') {
      svg.append(s('circle', { class: 'shape', cx: 12, cy: 12, r: 11 }));
      svg.append(s('path', { class: 'glyph', d: 'M6.8 12.6l1.7-1.7 2.6 2.6 5.4-5.4 1.7 1.7-7.1 7.1z' }));
    } else if (r === 'yellow') {
      svg.append(s('path', { class: 'shape', d: 'M12 2.2 23 21.5H1z' }));
      svg.append(s('rect', { class: 'glyph', x: 10.9, y: 9, width: 2.2, height: 6.2, rx: 1 }));
      svg.append(s('circle', { class: 'glyph', cx: 12, cy: 18.2, r: 1.35 }));
    } else if (r === 'unknown') {
      svg.append(s('circle', { class: 'shape', cx: 12, cy: 12, r: 11 }));
      svg.append(s('path', { class: 'glyph', d: 'M9.1 9.4a2.9 2.9 0 1 1 4.3 2.6c-.9.5-1.3 1-1.3 1.9v.6h-2.2v-.8c0-1.6.8-2.5 1.9-3.1a.8.8 0 1 0-1.2-.8z' }));
      svg.append(s('circle', { class: 'glyph', cx: 11, cy: 17.6, r: 1.35 }));
    } else {
      svg.append(s('path', { class: 'shape', d: 'M7.6 1.5h8.8l6.1 6.1v8.8l-6.1 6.1H7.6l-6.1-6.1V7.6z' }));
      svg.append(s('rect', { class: 'glyph', x: 10.9, y: 6, width: 2.2, height: 7.5, rx: 1 }));
      svg.append(s('circle', { class: 'glyph', cx: 12, cy: 16.8, r: 1.45 }));
    }
    return svg;
  }
  // Values a food does not list (most scanned products give no potassium or phosphorus). A total skips them, and
  // the server says how many entries each total misses (ARCHITECTURE.md "Foods and log changes"): such a total
  // is shown as "≥ 55" with "+ 1 not listed", never as a plain, complete number, and its "left" is not shown.
  function unknownOf(counts, key) {
    const n = Number(counts && counts[key]);
    return Number.isFinite(n) && n > 0 ? n : 0;
  }
  function notListed(n) { return `+ ${n} not listed`; }
  function foodsNotListing(n, key) {
    const word = (NUT[key] ? NUT[key].label : key).toLowerCase();
    return `${n} ${n === 1 ? 'food does' : 'foods do'} not list ${word}`;
  }
  // "≥ 55" (and "at least 55" for screen readers) when values are missing, else "55".
  function atLeast(text, n) { return n > 0 ? `≥ ${text}` : text; }
  function atLeastWords(text, n) { return n > 0 ? `at least ${text}` : text; }
  function levelPill(level, text) {
    return h('span', { class: `pill level-${level}` }, ratingIcon(level, { decorative: true }), text || LEVEL_TEXT[level] || level);
  }
  function plusIcon() {
    return s('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true', focusable: 'false' },
      s('path', { d: 'M12 5v14M5 12h14', stroke: 'currentColor', 'stroke-width': 2.2, 'stroke-linecap': 'round' }));
  }
  function dashedIcon() {
    return s('svg', { class: 'rating dashed', viewBox: '0 0 24 24', 'aria-hidden': 'true', focusable: 'false' },
      s('circle', { cx: 12, cy: 12, r: 9.5, fill: 'none', stroke: 'currentColor', 'stroke-width': 2, 'stroke-dasharray': '3.5 3' }));
  }
  function checkIcon() {
    return s('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true', focusable: 'false' },
      s('path', { d: 'M5 12.5l4.5 4.5L19 7.5', fill: 'none', stroke: 'currentColor', 'stroke-width': 2.4, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
  }
  function closeIcon() {
    return s('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true', focusable: 'false' },
      s('path', { d: 'M6 6l12 12M18 6L6 18', stroke: 'currentColor', 'stroke-width': 2.2, 'stroke-linecap': 'round' }));
  }

  // ---------------------------------------------------------------------------
  // Toast
  // ---------------------------------------------------------------------------
  const toastEl = $('#toast');
  let toastTimer = null;
  // An open sheet (a modal dialog) is drawn above the page and makes the page inert: a toast there would be hidden under the
  // sheet and not read out. So the toast goes into the open sheet, and back to the page when the sheet closes.
  function toastHost() {
    const open = $$('dialog[open]').filter((d) => { try { return d.matches(':modal'); } catch (e) { return true; } });
    return open.length ? open[open.length - 1] : document.body;
  }
  function toast(message, type = '') {
    const host = toastHost();
    if (toastEl.parentElement !== host) host.append(toastEl);
    toastEl.textContent = message;
    toastEl.className = `toast show ${type}`.trim();
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove('show'), type === 'error' ? 6000 : 3200);
  }
  function toastError(err) {
    if (err && err.handled) return; // already explained to the person (e.g. KH.auth.onUnauthorized)
    console.error(err);
    toast(err && (err.detail || err.message) ? String(err.detail || err.message) : 'Something went wrong', 'error');
  }

  // ---------------------------------------------------------------------------
  // Auth hooks. The API client hands these answers to KH.auth (js/views/auth.js replaces the
  // stubs with the in-app screens):
  //   401                                  → onUnauthorized(err): the sign-in screen
  //   403 {reauth_required: true}          → reauth(err): asks for the password, resolves true
  //                                          once POST /api/auth/reauth succeeded; the request is
  //                                          then sent again, once
  //   403 {password_change_required: true} → onPasswordChangeRequired(err)
  //   503 {setup_required: true}           → onSetupRequired(err)
  //   409 {user_changed: true}             → onUserChanged(err): this browser's session is now another person's (signed
  //                                          in elsewhere in this browser); the page starts again as that person
  // ---------------------------------------------------------------------------
  const auth = KH.auth || {};
  if (typeof auth.onUnauthorized !== 'function') {
    auth.onUnauthorized = function onUnauthorized() {
      toast('You are signed out. Reload the page to sign in again.', 'error');
    };
  }
  if (typeof auth.reauth !== 'function') auth.reauth = async () => false;
  if (typeof auth.onPasswordChangeRequired !== 'function') auth.onPasswordChangeRequired = () => toast('Choose a new password first.', 'error');
  if (typeof auth.onSetupRequired !== 'function') auth.onSetupRequired = () => toast('This server needs its first-run setup.', 'error');
  if (typeof auth.onUserChanged !== 'function') {
    auth.onUserChanged = function onUserChanged() {
      try { history.replaceState(null, '', '#today'); } catch (e) { /* sandboxed frame */ }
      window.location.reload();
    };
  }

  // ---------------------------------------------------------------------------
  // API layer
  // ---------------------------------------------------------------------------
  function errorDetail(data, res) {
    const d = data && data.detail;
    if (Array.isArray(d)) return d.map((x) => (x && x.msg ? `${(x.loc || []).slice(-1)[0] || ''}: ${x.msg}` : JSON.stringify(x))).join('; ');
    if (typeof d === 'string') return d;
    if (d && typeof d === 'object') return JSON.stringify(d);
    return res ? `${res.status} ${res.statusText || 'error'}` : 'Request failed';
  }
  // One error path for the server and the demo API: hands auth answers to KH.auth and marks the
  // error `handled` when the person has already been told (no second toast).
  function apiError(status, data, res) {
    const err = new Error(errorDetail(data, res));
    err.status = status; err.detail = err.message; err.data = data;
    return err;
  }
  async function afterError(err, retry, opts) {
    const data = err.data || {};
    if (err.status === 401 && !opts.quiet401) {
      err.handled = true;
      try { KH.auth.onUnauthorized(err); } catch (e) { console.error(e); }
    } else if (err.status === 403 && data.reauth_required && !opts.retried) {
      let ok = false;
      try { ok = await KH.auth.reauth(err); } catch (e) { console.error(e); }
      if (ok) return retry({ ...opts, retried: true });
      err.handled = true; err.cancelled = true; // the person closed the password prompt
    } else if (err.status === 403 && data.password_change_required) {
      err.handled = true;
      try { KH.auth.onPasswordChangeRequired(err); } catch (e) { console.error(e); }
    } else if (err.status === 503 && data.setup_required) {
      err.handled = true;
      try { KH.auth.onSetupRequired(err); } catch (e) { console.error(e); }
    } else if (err.status === 409 && data.user_changed) {
      err.handled = true; err.userChanged = true;
      try { KH.auth.onUserChanged(err); } catch (e) { console.error(e); }
    }
    throw err;
  }
  // Offline support (js/offline.js sets KH.net; note 02 R5). The client works without it:
  //   prepare(method, path, body) → body      adds a client_id to the writes the outbox can queue
  //   intercept(method, path, body, opts) → answer | undefined   an edit or delete that never goes to the server as asked:
  //                                           an entry still waiting here, or one with a change already queued (order holds)
  //   onConflict(method, path, body, err, opts)   a 412 (If-Match) on an edit or delete: keeps the person's change to decide on
  //   timeoutFor(method, path) → ms | 0         an AbortController timeout (a private IP can hang for minutes)
  //   offlineNow() → bool                       the demo API counts as unreachable while the browser is offline
  //   onNetworkError(method, path, body, err, opts) → answer | undefined   a saved copy, or the write queued
  //   onUnavailable(method, path, body, err, opts) → answer | undefined    the same for a 502/503/504 gateway answer
  //   afterResponse(method, path, body, data, opts) → data                 saves copies, merges waiting entries
  function networkError(timedOut = false) {
    const err = new Error(timedOut ? 'The server did not answer in time. Check your connection.' : 'Cannot reach the server. Check your connection.');
    err.status = 0; err.detail = err.message; err.offline = true; err.timedOut = timedOut;
    return err;
  }
  async function unreachable(method, path, body, opts, err) {
    const net = KH.net;
    if (net && typeof net.onNetworkError === 'function' && !opts.noQueue) {
      const answer = await net.onNetworkError(method, path, body, err, opts);
      if (answer !== undefined) return answer;
    }
    throw err;
  }
  async function answered(method, path, body, data, opts) {
    const net = KH.net;
    return net && typeof net.afterResponse === 'function' ? net.afterResponse(method, path, body, data, opts) : data;
  }
  // opts: { quiet401 } leaves a 401 to the caller (the sign-in screens), { retried } is internal,
  // { noQueue } is the outbox's own sync (never queued again, never answered from a saved copy),
  // { ifMatch, base } an edit or delete of a log entry: ifMatch is the entry's `version` as the person saw it (sent as
  // If-Match: a version that is not the entry's now answers 412 and nothing changes) and base is that entry.
  const VERSION_TEXT = /^[0-9a-f]{1,64}$/i;
  // The person this page was opened for. The server refuses a request whose session is now someone else's (409
  // user_changed: another tab of this browser signed out and in as another person), so this page never shows, or writes
  // into, another person's log. The sign-in routes go without it: they are how a page learns who is signed in.
  const expectedUser = (path) => (state.me && Number.isInteger(state.me.id) && !String(path).startsWith('/api/auth/')
    ? { 'X-Expected-User': String(state.me.id) } : {});
  async function request(method, path, body, opts = {}) {
    const net = KH.net;
    if (net && typeof net.prepare === 'function' && !opts.noQueue) body = net.prepare(method, path, body);
    if (net && typeof net.intercept === 'function' && !opts.noQueue) {
      const local = await net.intercept(method, path, body, opts);
      if (local !== undefined) return local;
    }
    if (KH.webScale && path.startsWith('/api/scale') && !opts.toServer) { // a Bluetooth scale of this browser's own (js/web_scale.js)
      const own = await KH.webScale.handle(method, path, () => request(method, path, body, { ...opts, toServer: true }));
      if (own !== undefined) return own;
    }
    const retry = (o) => request(method, path, body, o);
    const conditional = typeof opts.ifMatch === 'string' && VERSION_TEXT.test(opts.ifMatch) ? { 'If-Match': `"${opts.ifMatch}"` } : null;
    // A version that cannot be sent as a header is never sent as "no version": that would overwrite without a check.
    if (opts.ifMatch !== undefined && !conditional) throw Object.assign(new Error('This entry has no usable version. Reload the page and try again.'), { status: 400, detail: 'This entry has no usable version. Reload the page and try again.' });
    // A 412 on a change to a log entry: the outbox keeps the person's change next to the server's entry (a card in
    // Settings → This device), then the error goes on to the caller as any other.
    const noteConflict = (err) => (err.status === 412 && net && typeof net.onConflict === 'function' && !opts.noQueue
      ? net.onConflict(method, path, body, err, opts) : undefined);
    const mock = KH.mock && KH.mock.instance;
    if (mock) {
      if (net && typeof net.offlineNow === 'function' && net.offlineNow()) return unreachable(method, path, body, opts, networkError());
      let data;
      try { data = await mock.request(method, path, body, conditional || undefined); } catch (e) {
        if (!(KH.mock.ApiError && e instanceof KH.mock.ApiError)) throw e;
        const err = apiError(e.status, { detail: e.detail, ...(e.extra || {}) }, null);
        await noteConflict(err);
        return afterError(err, retry, opts);
      }
      return answered(method, path, body, data, opts);
    }
    const headers = { Accept: 'application/json', ...(conditional || {}) };
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    // Every write carries the app's own header: the server's CSRF check refuses cross-site
    // form posts, which cannot set it (note 07; plain-HTTP LANs send no Sec-Fetch-Site).
    if (method !== 'GET' && method !== 'HEAD') headers['X-Requested-With'] = KH.brand.csrfHeaderValue;
    Object.assign(headers, expectedUser(path));
    const timeout = net && typeof net.timeoutFor === 'function' ? net.timeoutFor(method, path) : 0;
    const ctrl = timeout && typeof AbortController === 'function' ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), timeout) : null;
    let res;
    let text;
    try {
      res = await fetch(path, {
        method,
        headers,
        body: body !== undefined ? JSON.stringify(body) : undefined,
        credentials: 'same-origin',
        signal: ctrl ? ctrl.signal : undefined,
      });
      // Read even an empty 204 body: an unread one is reported as net::ERR_ABORTED in DevTools.
      text = await res.text();
    } catch (e) {
      return unreachable(method, path, body, opts, networkError(!!(ctrl && ctrl.signal.aborted)));
    } finally {
      if (timer) clearTimeout(timer);
    }
    // A newer server under a cached shell (note 02 §5): let the PWA layer fetch the update and show its toast.
    if (KH.pwa && typeof KH.pwa.versionSeen === 'function') KH.pwa.versionSeen(res.headers.get(KH.brand.versionHeader));
    if (res.status === 204) return answered(method, path, body, null, opts);
    let data = null;
    let fromApp = true; // the app always answers JSON; a proxy in front of a stopped app answers HTML or nothing
    try { data = text ? JSON.parse(text) : null; } catch (e) { data = { detail: text.slice(0, 200) }; fromApp = false; }
    if (!res.ok) {
      // A gateway in front of a stopped app (502/503/504 that is not the app's own JSON) is "unreachable" too.
      if ([502, 503, 504].includes(res.status) && (!fromApp || !text) && net && typeof net.onUnavailable === 'function' && !opts.noQueue) {
        const answer = await net.onUnavailable(method, path, body, apiError(res.status, data, res), opts);
        if (answer !== undefined) return answer;
      }
      const err = apiError(res.status, data, res);
      await noteConflict(err);
      return afterError(err, retry, opts);
    }
    return answered(method, path, body, data, opts);
  }
  // A file download (GET) through the same error handling: the browser saves the body under the
  // server's Content-Disposition name. Used for the data export (re-auth may be asked first).
  async function download(path, fallbackName, opts = {}) {
    let res;
    try {
      res = await fetch(path, { method: 'GET', headers: { Accept: 'application/zip, application/json', ...expectedUser(path) }, credentials: 'same-origin' });
    } catch (e) {
      const err = new Error('Cannot reach the server. Check your connection.');
      err.status = 0; err.detail = err.message; throw err;
    }
    if (!res.ok) {
      const text = await res.text();
      let data = null;
      try { data = text ? JSON.parse(text) : null; } catch (e) { data = { detail: text.slice(0, 200) }; }
      return afterError(apiError(res.status, data, res), (o) => download(path, fallbackName, o), opts);
    }
    const blob = await res.blob();
    const cd = res.headers.get('Content-Disposition') || '';
    const m = /filename="?([^";]+)"?/i.exec(cd);
    const name = m ? m[1] : fallbackName;
    const url = URL.createObjectURL(blob);
    const a = h('a', { href: url, download: name, class: 'sr-only' });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
    return { name, bytes: blob.size };
  }
  // An entry saved by an older version of the app has no version: it is still handed on (the outbox checks it against the
  // server before sending), just without If-Match.
  const conditionOn = (base) => (base && typeof base === 'object' ? (typeof base.version === 'string' ? { ifMatch: base.version, base } : { base }) : {});
  // A change of diabetes changes the marks on foods and saved meals (rules.setCarbMarks), so the kept meals are read again.
  function noteCarbMarks(p) {
    if (KH.rules.setCarbMarks && KH.rules.setCarbMarks(p && p.diabetes !== 'none')) invalidateMeals();
    return p;
  }
  const api = {
    profile: () => request('GET', '/api/profile').then(noteCarbMarks),
    saveProfile: (b) => request('PUT', '/api/profile', b).then(noteCarbMarks),
    suggested: () => request('GET', '/api/profile/suggested-targets'),
    earlierTargets: () => request('GET', '/api/profile/earlier-targets', undefined, { noQueue: true }),
    putBackTargets: () => request('POST', '/api/profile/earlier-targets', undefined, { noQueue: true }),
    // lab results and kidney function (ARCHITECTURE.md "M2 API: targets and labs")
    labs: (params = {}) => request('GET', '/api/labs?' + qs(params)),
    addLab: (b) => request('POST', '/api/labs', b),
    importLabs: (b) => request('POST', '/api/labs/import', b),
    deleteLab: (id) => request('DELETE', `/api/labs/${id}`),
    kidneyFunction: () => request('GET', '/api/labs/kidney-function'),
    // symptoms log (ARCHITECTURE.md "Symptoms log")
    symptoms: (start, end) => request('GET', '/api/symptoms?' + qs({ start, end })),
    addSymptom: (b) => request('POST', '/api/symptoms', b),
    updateSymptom: (id, b) => request('PUT', `/api/symptoms/${id}`, b),
    deleteSymptom: (id) => request('DELETE', `/api/symptoms/${id}`),
    // blood sugar log (design note 54)
    glucose: (start, end) => request('GET', '/api/glucose?' + qs({ start, end })),
    addGlucose: (b) => request('POST', '/api/glucose', b),
    updateGlucose: (id, b) => request('PUT', `/api/glucose/${id}`, b),
    deleteGlucose: (id) => request('DELETE', `/api/glucose/${id}`),
    peptides: (start, end) => request('GET', '/api/peptides?' + qs({ start, end })), // design note 65
    addPeptide: (b) => request('POST', '/api/peptides', b),
    updatePeptide: (id, b) => request('PUT', `/api/peptides/${id}`, b),
    deletePeptide: (id) => request('DELETE', `/api/peptides/${id}`),
    peptideSchedule: (b) => request('PUT', '/api/peptides/schedule', b),
    // one number a day for everything recorded (design note 64); no start: from the first day with data
    history: (start, end) => request('GET', '/api/history?' + qs({ start, end })),
    historyYears: (end) => request('GET', '/api/history/years?' + qs({ end })),
    historyHabits: (start, end, zone) => request('GET', '/api/history/habits?' + qs({ start, end, zone })),
    // activity and recovery from Whoop and the active-day calorie extra (ARCHITECTURE.md "Activity and recovery")
    activity: (start, end) => request('GET', '/api/activity?' + qs({ start, end })),
    setActivityExtra: (b) => request('PUT', '/api/activity/extra', b),
    setMoreActive: (date, level) => request('PUT', '/api/activity/more', { date, level }),
    // weight and blood pressure log (ARCHITECTURE.md "Weight and blood pressure"); weights are in kilograms
    bodyWeights: (start, end) => request('GET', '/api/body/weights?' + qs({ start, end })),
    addWeight: (b) => request('POST', '/api/body/weights', b),
    updateWeight: (id, b) => request('PUT', `/api/body/weights/${id}`, b),
    deleteWeight: (id) => request('DELETE', `/api/body/weights/${id}`),
    importWeights: (rows) => request('POST', '/api/body/weights/batch', { rows }),
    bloodPressures: (start, end) => request('GET', '/api/body/blood-pressure?' + qs({ start, end })),
    addBloodPressure: (b) => request('POST', '/api/body/blood-pressure', b),
    updateBloodPressure: (id, b) => request('PUT', `/api/body/blood-pressure/${id}`, b),
    deleteBloodPressure: (id) => request('DELETE', `/api/body/blood-pressure/${id}`),
    importBloodPressures: (rows) => request('POST', '/api/body/blood-pressure/batch', { rows }),
    bodySummary: (date) => request('GET', '/api/body/summary?' + qs({ date })),
    foods: (params) => request('GET', '/api/foods?' + qs(params)),
    categories: () => request('GET', '/api/foods/categories'),
    food: (id) => request('GET', `/api/foods/${id}`),
    deleteFood: (id) => request('DELETE', `/api/foods/${id}`),
    usdaSearch: (q) => request('GET', '/api/foods/usda/search?' + qs({ q })),
    usdaImport: (fdc_id) => request('POST', '/api/foods/usda/import', { fdc_id }),
    day: (date) => request('GET', '/api/log?' + qs({ date })),
    addEntry: (b) => request('POST', '/api/log', b),
    // `base`: the entry as the person saw it. Its version goes as If-Match, so a change made on an out-of-date copy
    // (typically one that waited in the outbox) is refused with a 412 instead of overwriting what another device saved.
    updateEntry: (id, b, base) => request('PUT', `/api/log/${id}`, b, conditionOn(base)),
    deleteEntry: (id, base) => request('DELETE', `/api/log/${id}`, undefined, conditionOn(base)),
    // Left some (design note 52). Not queued offline: it needs the entry as the server has it. A 412 is shown, not made a card.
    leftSome: (id, b, base) => request('POST', `/api/log/${id}/left`, b, { ...conditionOn(base), base: undefined, noQueue: true }),
    undoLeft: (id, base) => request('DELETE', `/api/log/${id}/left`, undefined, { ...conditionOn(base), base: undefined, noQueue: true }),
    quick: (b) => request('POST', '/api/log/quick', b),
    range: (start, end) => request('GET', '/api/log/range?' + qs({ start, end })),
    summary: (start, end) => request('GET', '/api/log/summary?' + qs({ start, end })),
    markEaten: (b) => request('POST', '/api/log/mark-eaten', b),
    copyDay: (b) => request('POST', '/api/log/copy-day', b),
    exportUrl: (start, end) => '/api/log/export.csv?' + qs({ start, end }),
    meals: () => request('GET', '/api/meals'),
    createMeal: (b) => request('POST', '/api/meals', b),
    updateMeal: (id, b) => request('PUT', `/api/meals/${id}`, b),
    fitRecipe: (b) => request('POST', '/api/guidance/fit-recipe', b),
    deleteMeal: (id) => request('DELETE', `/api/meals/${id}`),
    mealFromLog: (b) => request('POST', '/api/meals/from-log', b),
    applyMeal: (id, b) => request('POST', `/api/meals/${id}/apply`, b),
    shopping: (start, end) => request('GET', '/api/plan/shopping?' + qs({ start, end })),
    // accounts, settings, keys (ARCHITECTURE.md "M1 API")
    authStatus: () => request('GET', '/api/auth/status'),
    me: () => request('GET', '/api/me'),
    updateMe: (b) => request('PATCH', '/api/me', b),
    mySettings: () => request('GET', '/api/me/settings'),
    updateMySettings: (b) => request('PATCH', '/api/me/settings', b),
    // food preferences (ARCHITECTURE.md "Food preferences"): the Ask screen's Remember and Undo for a taste use these, with the
    // person's own session like any other save; a preference of a food group is the "guidance" setting above
    foodPreferences: () => request('GET', '/api/guidance/preferences'),
    sendFeedback: (b) => request('POST', '/api/feedback', b), // a problem or an idea (design note 51; Ask's card, js/views/ask.js)
    setFoodPreference: (foodId, b) => request('PUT', `/api/guidance/preferences/${encodeURIComponent(foodId)}`, b),
    clearFoodPreference: (foodId) => request('DELETE', `/api/guidance/preferences/${encodeURIComponent(foodId)}`),
    myKeys: () => request('GET', '/api/me/keys'),
    setMyKey: (provider, b) => request('PUT', `/api/me/keys/${encodeURIComponent(provider)}`, b),
    deleteMyKey: (provider) => request('DELETE', `/api/me/keys/${encodeURIComponent(provider)}`),
  };

  // ---------------------------------------------------------------------------
  // State
  // ---------------------------------------------------------------------------
  const state = {
    view: 'today',
    date: todayStr(),
    profile: null,
    day: null,
    dayLoadedFor: null,
    categories: [],
    category: '',
    query: '',
    trendsDays: 14,
    trends: null,
    summary: null,
    addMealHint: null,
    addStatusHint: null,
    lastFocus: null,
    meals: null,          // saved meals cache (MealTemplate[])
    planStart: null,      // first day of the visible Plan week
    plan: null,           // { start, end, days: [...] }
    shopping: null,       // { start, end, items: [...] }
    targetsStale: null,   // { from, to } profiles: stage/dialysis changed since the targets were set
    authStatus: null,     // GET /api/auth/status (auth mode, registration, plain HTTP, instance name)
    me: null,             // the signed-in person (Me), null while signed out
  };

  // Shared caches. Profile: Today, Plan and Profile; saved meals: Add, Today and Plan.
  const stateReads = new Map();
  function loadState(key, read, force) {
    if (state[key] && !force) return Promise.resolve(state[key]);
    const previous = stateReads.get(key);
    if (!force && previous && previous.pending) return previous.promise;
    const request = { before: state[key], pending: true, value: undefined, promise: null };
    const newer = () => {
      const latest = stateReads.get(key);
      if (latest !== request) {
        if (!latest) return loadState(key, read, false); // explicitly invalidated while this read was pending
        const current = state[key];
        if (current && current !== latest.before && current !== latest.value) return current; // a completed save
        return latest.promise;
      }
      if (state[key] !== request.before) return state[key] || loadState(key, read, true);
      return null;
    };
    request.promise = read().then((data) => {
      const replacement = newer();
      if (replacement) return replacement;
      request.value = data;
      state[key] = data;
      return data;
    }, (err) => {
      const replacement = newer();
      if (replacement) return replacement;
      throw err;
    }).finally(() => { request.pending = false; });
    stateReads.set(key, request);
    return request.promise;
  }
  function invalidateState(key) { state[key] = null; stateReads.delete(key); }
  function invalidateMeals() { invalidateState('meals'); }
  function invalidateSharedCaches() { invalidateState('profile'); invalidateMeals(); }
  async function loadProfile(force = false) {
    return loadState('profile', () => api.profile(), force);
  }
  async function loadMeals(force = false) {
    return loadState('meals', async () => { const res = await api.meals(); return res.meals || []; }, force);
  }

  // ---------------------------------------------------------------------------
  // Theme
  // ---------------------------------------------------------------------------
  const root = document.documentElement;
  function storedTheme() { try { return localStorage.getItem(THEME_KEY) || 'auto'; } catch (e) { return 'auto'; } }
  // A page that embeds this one (the preview's host) may set data-theme itself; with no stored
  // choice of ours, "Match device" keeps that value instead of removing it.
  const HOST_THEME = (() => {
    const t = root.getAttribute('data-theme');
    return storedTheme() === 'auto' && (t === 'light' || t === 'dark') ? t : null;
  })();
  function effectiveTheme() {
    const t = root.getAttribute('data-theme');
    if (t === 'light' || t === 'dark') return t;
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  function syncThemeControls(mode) {
    const eff = effectiveTheme();
    $('#theme-toggle').setAttribute('aria-label', eff === 'dark' ? 'Switch to light theme' : 'Switch to dark theme');
    const sel = $('#set-theme'); if (sel && mode) sel.value = mode;
    $$('meta[name="theme-color"]').forEach((mtag) => mtag.setAttribute('content', eff === 'dark' ? '#111417' : '#f4f5f7'));
  }
  function applyTheme(mode) {
    if (mode === 'light' || mode === 'dark') root.setAttribute('data-theme', mode);
    else if (HOST_THEME) root.setAttribute('data-theme', HOST_THEME);
    else root.removeAttribute('data-theme');
    try { if (mode === 'auto') localStorage.removeItem(THEME_KEY); else localStorage.setItem(THEME_KEY, mode); } catch (e) { /* storage unavailable */ }
    syncThemeControls(mode);
  }
  // A choice the page keeps itself changed: iCloud sync takes it to the person's other devices (js/mock/icloud_settings.js).
  KH.prefChanged = () => { if (KH.mock && KH.mock.icloud) KH.mock.icloud.soon(); };
  $('#theme-toggle').addEventListener('click', () => { applyTheme(effectiveTheme() === 'dark' ? 'light' : 'dark'); KH.prefChanged(); });
  $('#set-theme').addEventListener('change', (e) => { applyTheme(e.target.value); KH.prefChanged(); });
  if (window.matchMedia) {
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const onScheme = () => syncThemeControls(null);
    if (mq.addEventListener) mq.addEventListener('change', onScheme); else if (mq.addListener) mq.addListener(onScheme);
  }
  // Keep the toggle's label right when the host switches data-theme while the page is open.
  if (window.MutationObserver) new MutationObserver(() => syncThemeControls(null)).observe(root, { attributes: true, attributeFilter: ['data-theme'] });

  // ---------------------------------------------------------------------------
  // Tabs / views. Each js/views/<name>.js registers what showing it loads.
  // ---------------------------------------------------------------------------
  // Tabbed views, then views without a tab (Settings: the header gear and Profile open it; Visit prep: Trends opens it; Labs:
  // Profile's "Lab results" button).
  // Ask is a tab too, but js/views/ask.js hides it unless the server's chat is available (arrow keys skip a hidden tab).
  // Trends has no tab since design note 53: Today's "See trends" opens it.
  const TAB_VIEWS = ['add', 'today', 'plan', 'kitchen', 'ask', 'profile']; // Add first (owner, 2026-12-22: the app opens on Add)
  const VIEWS = [...TAB_VIEWS, 'settings', 'trends', 'history', 'peptides', 'labs', 'visit', 'notes', 'admin']; // notes: design note 37 (js/views/notes.js)
  const viewLoaders = {};
  function registerView(name, onShow) { viewLoaders[name] = onShow; }
  function showView(name, { focusTab = false } = {}) {
    if (!VIEWS.includes(name)) name = 'today';
    state.view = name;
    const authView = $('#view-auth');
    if (authView) authView.hidden = true;
    for (const v of VIEWS) {
      const panel = $(`#view-${v}`);
      const tab = $(`#tab-${v}`);
      const active = v === name;
      panel.hidden = !active;
      if (tab) {
        tab.setAttribute('aria-selected', active ? 'true' : 'false');
        // With Settings open no tab is selected; the first tab stays reachable with Tab.
        tab.tabIndex = active || (!TAB_VIEWS.includes(name) && v === TAB_VIEWS[0]) ? 0 : -1;
      }
    }
    const gear = $('#settings-open');
    if (gear) { if (name === 'settings') gear.setAttribute('aria-current', 'page'); else gear.removeAttribute('aria-current'); }
    const shield = $('#admin-open');
    if (shield) { if (name === 'admin') shield.setAttribute('aria-current', 'page'); else shield.removeAttribute('aria-current'); }
    if (focusTab && $(`#tab-${name}`)) $(`#tab-${name}`).focus();
    // A view may keep a place of its own after a slash (#kitchen/recipe/12, js/views/kitchen.js): it stays while that view shows.
    try { if (location.hash.replace('#', '').split('/')[0] !== name) history.replaceState(null, '', `#${name}`); } catch (e) { /* sandboxed frame: the view still switches */ }
    window.scrollTo({ top: 0 });
    const load = viewLoaders[name];
    if (load) load();
    if (KH.fresh) KH.fresh.opened(name); // targets saved on another device (js/fresh.js)
  }
  // Loads the shown view's data again, without moving the page.
  function reloadView() { const load = viewLoaders[state.view]; if (load) load(); }
  // Open a given date in the Today view (used by the Plan grid and the week strip).
  function openDay(date) {
    state.date = date;
    showView('today');
  }
  $$('.tab').forEach((tab) => {
    tab.addEventListener('click', () => showView(tab.dataset.view));
    tab.addEventListener('keydown', (e) => {
      const shown = TAB_VIEWS.filter((v) => { const el = $(`#tab-${v}`); return el && !el.hidden; });
      const i = shown.indexOf(tab.dataset.view);
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        e.preventDefault();
        const next = shown[(i + (e.key === 'ArrowRight' ? 1 : shown.length - 1)) % shown.length];
        showView(next, { focusTab: true });
      } else if (e.key === 'Home') { e.preventDefault(); showView(shown[0], { focusTab: true }); }
      else if (e.key === 'End') { e.preventDefault(); showView(shown[shown.length - 1], { focusTab: true }); }
    });
  });
  window.addEventListener('hashchange', () => {
    const name = location.hash.replace('#', '').split('/')[0];
    // Only while the app is showing (not on a sign-in screen): #/... routes belong to js/views/auth.js.
    if (VIEWS.includes(name) && name !== state.view && state.me && state.view !== 'auth') showView(name);
  });

  // ---------------------------------------------------------------------------
  // Sheets (dialogs)
  // ---------------------------------------------------------------------------
  // Forms run their handler from the submit button's click (Enter in a field clicks the default
  // button too): a sandboxed frame without allow-forms never fires "submit", so the app does not
  // depend on it. The handler's preventDefault() stops the native submission either way.
  function onSubmit(form, handler) {
    form.addEventListener('submit', handler);
    $$('button[type="submit"]', form).forEach((b) => b.addEventListener('click', handler));
  }

  // ---------------------------------------------------------------------------
  // ---------------------------------------------------------------------------
  // Field errors (WCAG 3.3.1): the server's "<field>: <message>" parts shown under the field they
  // name, linked with aria-describedby and marked aria-invalid, so the reason is in view when the
  // field gets focus. Used by the Profile and Labs forms.
  // ---------------------------------------------------------------------------
  // "birth_month: must be …; sex: Input should be …" → [{field: 'birth_month', message: 'Must be …'}, …];
  // a message without a field prefix comes back with field null. Splits only before "<field>: ".
  function splitFieldErrors(detail) {
    const parts = String(detail || '').split(/; (?=[a-z_][a-z0-9_]*(?:\.[a-z0-9_]+)*: )/);
    return parts.filter(Boolean).map((part) => {
      const m = /^([a-z_][a-z0-9_]*(?:\.[a-z0-9_]+)*): (.*)$/s.exec(part);
      const message = m ? m[2] : part;
      return { field: m ? m[1] : null, message: message.charAt(0).toUpperCase() + message.slice(1) };
    });
  }
  function clearFieldErrors(root) {
    $$('.field-error', root).forEach((el) => {
      const input = document.getElementById(el.dataset.for || '');
      if (input) {
        const ids = (input.getAttribute('aria-describedby') || '').split(/\s+/).filter((x) => x && x !== el.id);
        if (ids.length) input.setAttribute('aria-describedby', ids.join(' ')); else input.removeAttribute('aria-describedby');
        input.removeAttribute('aria-invalid');
      }
      el.remove();
    });
  }
  // anchor: where the message goes (default: right after the input; a radio group passes its fieldset).
  function fieldError(input, message, anchor = null) {
    if (!input || !message) return;
    const id = `${input.id}-error`;
    const old = document.getElementById(id);
    if (old) old.remove();
    const el = h('p', { class: 'field-error', id, 'data-for': input.id }, message);
    (anchor || input.closest('.range-inputs') || input).after(el);
    const ids = (input.getAttribute('aria-describedby') || '').split(/\s+/).filter(Boolean);
    if (!ids.includes(id)) input.setAttribute('aria-describedby', [...ids, id].join(' '));
    input.setAttribute('aria-invalid', 'true');
  }

  // In-page confirmation. window.confirm() is never shown in a home-screen web app or a
  // sandboxed frame, so destructive actions ask inside the page: the confirm row takes the
  // place of `host` (a sheet footer or an actions row), names what will be deleted, and gets
  // focus on its confirm button; Cancel or Escape puts the host back and refocuses the trigger.
  // ---------------------------------------------------------------------------
  let confirmSeq = 0;
  function dismissConfirm(host, refocus = false) {
    if (host && host._confirmRow) host._confirmRow._close(refocus);
  }
  // `tone: 'primary'` for a confirm that deletes nothing (Add to plan); the default is the red Delete button.
  // `cancelText` and `onCancel` (a choice of two, such as "Plan it" or "Skip"): onCancel runs when the person picks the
  // other button or presses Escape. `extra` (a node, optional) goes under the message, such as a tick box that changes what happens.
  function inlineConfirm(host, trigger, { message, confirmText = 'Delete', onConfirm, tone = 'danger', cancelText = 'Cancel', onCancel = null, extra = null }) {
    dismissConfirm(host);
    const msgId = `confirm-msg-${++confirmSeq}`;
    const cancel = h('button', { class: 'btn secondary', type: 'button' }, cancelText);
    const ok = h('button', { class: `btn ${tone === 'primary' ? 'primary' : 'danger-solid'}`, type: 'button' }, confirmText);
    const row = h('div', { class: `confirm-row${host.classList.contains('sheet-foot') ? ' sheet-foot' : ''}`, role: 'group', 'aria-labelledby': msgId },
      h('p', { class: 'confirm-msg', id: msgId }, message), extra,
      h('div', { class: 'confirm-actions' }, cancel, ok));
    const close = (refocus) => {
      if (host._confirmRow !== row) return;
      host._confirmRow = null;
      row.remove();
      host.hidden = false;
      if (refocus && trigger && document.contains(trigger) && !trigger.hidden) { try { trigger.focus(); } catch (e) { /* ignore */ } }
    };
    row._close = close;
    host._confirmRow = row;
    host.hidden = true;
    host.after(row);
    const cancelled = () => { close(true); if (onCancel) onCancel(); };
    cancel.addEventListener('click', cancelled);
    row.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); cancelled(); }
    });
    ok.addEventListener('click', async () => {
      ok.disabled = true; cancel.disabled = true;
      let done = false;
      try { done = (await onConfirm()) !== false; } catch (err) { toastError(err); }
      if (done) close(false);
      else if (host._confirmRow === row) { ok.disabled = false; cancel.disabled = false; ok.focus(); }
    });
    setTimeout(() => { if (document.contains(ok)) ok.focus(); }, 0);
    return row;
  }

  function setupDialog(dlg) {
    // A press and a release both outside the sheet close it. A press inside that ends outside (selecting text with the mouse) is no
    // click on the page behind, though the browser sends one.
    const outside = (e) => {
      const box = dlg.getBoundingClientRect();
      return e.target === dlg && (e.clientX < box.left || e.clientX > box.right || e.clientY < box.top || e.clientY > box.bottom);
    };
    let pressedOutside = false;
    dlg.addEventListener('pointerdown', (e) => { pressedOutside = outside(e); });
    dlg.addEventListener('click', (e) => { if (pressedOutside && outside(e)) dlg.close(); });
    $$('[data-close]', dlg).forEach((b) => b.addEventListener('click', () => dlg.close()));
    dlg.addEventListener('close', () => {
      if (dlg.contains(toastEl)) document.body.append(toastEl); // a toast shown in the sheet stays in view (toastHost)
      $$('.sheet-foot', dlg).forEach((foot) => dismissConfirm(foot));
      const f = dlg._returnFocus;
      dlg._returnFocus = null;
      if (f && document.contains(f)) { try { f.focus(); } catch (e) { /* ignore */ } }
    });
  }
  function openDialog(dlg, trigger, focusEl) {
    dlg._returnFocus = trigger || document.activeElement;
    if (typeof dlg.showModal === 'function') { if (!dlg.open) dlg.showModal(); } else dlg.setAttribute('open', '');
    const target = focusEl || $('input, select, button:not([data-close])', dlg);
    // The first field gets focus a moment later, unless the person (or a test) has already moved into another
    // one: a delayed focus must never pull the cursor out of a field being typed in.
    const opened = document.activeElement;
    if (target) {
      setTimeout(() => {
        const now = document.activeElement;
        if (now === opened || now === dlg || !dlg.contains(now)) target.focus({ preventScroll: true });
      }, 30);
    }
    $('.sheet-body', dlg).scrollTop = 0;
  }
  function renderWarnings(container, warnings, { emptyText } = {}) {
    clear(container);
    if (!warnings.length) {
      container.append(h('div', { class: 'warning level-ok' }, ratingIcon('ok', { label: 'No warnings' }),
        h('div', {}, h('span', { class: 'w-level' }, 'No warnings. '), emptyText || 'Nothing in this amount crosses a per-serving threshold.')));
      return;
    }
    for (const w of warnings) {
      const lvl = w.level === 'high' ? 'over' : 'caution';
      const more = KH.learn ? KH.learn.forWarning(w) : null; // the handbook page (js/learn.js), when there is one
      container.append(h('div', { class: `warning level-${lvl}` }, ratingIcon(lvl, { label: w.level === 'high' ? 'High' : 'Moderate' }),
        h('div', {}, h('span', { class: 'w-level' }, w.level === 'high' ? 'High. ' : 'Moderate. '), w.message, more ? [' ', more] : null)));
    }
  }

  // Segmented radio groups (meal, eaten / planned) shared by the sheets.
  function selectedMeal(groupEl) { const r = $('input:checked', groupEl); return r ? r.value : defaultMealForNow(); }
  function setMeal(groupEl, meal) { const r = $(`input[value="${meal}"]`, groupEl); if (r) r.checked = true; }
  function selectedStatus(groupEl) { const r = $('input:checked', groupEl); return r && r.value === 'planned' ? 'planned' : 'eaten'; }
  function setStatus(groupEl, status) { const r = $(`input[value="${status === 'planned' ? 'planned' : 'eaten'}"]`, groupEl); if (r) r.checked = true; }

  function isPlanned(e) { return e.status === 'planned'; }

  // Unrounded, like the server's entry snapshot (food × servings); the display rounds and the
  // warnings evaluator rounds exactly as app/nutrient_core.py does.
  function scaledNutrients(perServing, servings) {
    const out = {};
    for (const n of KH.rules.NUTRIENTS) {
      const v = perServing ? perServing[n.key] : null;
      out[n.key] = v == null ? null : Number(v) * servings;
    }
    return out;
  }

  // Where would the day's totals land after adding `scaled` to `meal`? For a planned entry the base is the
  // projected total (eaten + planned); for an eaten entry it is the eaten total. `editing` is subtracted first.
  function impactOn(day, scaled, meal, { editing = null, status = 'eaten' } = {}) {
    const out = [];
    const wf = (state.profile && state.profile.warn_fraction) || 0.8;
    const planned = status === 'planned' && day.projected_status;
    const statusMap = planned ? day.projected_status : day.status || {};
    const suffix = planned ? ' with everything planned' : '';
    const editVal = (key) => {
      if (!editing || !editing.nutrients) return 0;
      if (planned || !isPlanned(editing)) return editing.nutrients[key] || 0; // projected totals include every entry; eaten totals only eaten ones
      return 0;
    };
    for (const [key, st] of Object.entries(statusMap)) {
      if (!NUT[key] || !st.target) continue;
      const base = (st.value || 0) - editVal(key);
      const projected = base + (scaled[key] || 0);
      const fraction = projected / st.target;
      if (fraction < wf) continue;
      // An "about" target is over only above the person's tolerance (nutrients.over_at, v0.3.1).
      const level = fraction > KH.rules.overAt(key, st.min, st.target, (state.profile && state.profile.about_tolerance_pct) || 0) ? 'over' : 'caution';
      const contribution = (scaled[key] || 0) / st.target;
      // Only worth saying when this food changes the level or adds a meaningful share (>= 5 %) of the target.
      if (st.level === level && contribution < 0.05) continue;
      if (!(scaled[key] > 0)) continue;
      // The day's total misses foods that do not list this value (the entry being edited counts only once).
      const editingUnknown = editing && editing.nutrients && editing.nutrients[key] == null && (planned || !isPlanned(editing)) ? 1 : 0;
      const unknown = Math.max(0, Number(st.unknown || 0) - editingUnknown);
      out.push({ level, message: `${NUT[key].label} would reach ${atLeastWords(fmtNum(projected, key), unknown)} / ${fmtNum(st.target, key)} ${NUT[key].unit} (${pct(fraction)} %)${suffix}`
        + (unknown ? `; ${foodsNotListing(unknown, key)}` : '') });
    }
    const snackGoal = meal === 'snack' && day.targets && typeof day.targets.carbs_per_snack_g === 'number' ? day.targets.carbs_per_snack_g : null;
    const perMeal = snackGoal != null ? snackGoal : day.targets && typeof day.targets.carbs_per_meal_g === 'number' ? day.targets.carbs_per_meal_g : null;
    // Without diabetes a meal has no carbohydrate goal (as on Today); a saved one stays hidden in Profile.
    const mealCarbs = !(state.profile && state.profile.diabetes === 'none');
    if (mealCarbs && perMeal && day.meals && day.meals[meal]) {
      let mealBase = day.meals[meal].carbs_g || 0;
      if (planned && day.planned_meals && day.planned_meals[meal]) mealBase += day.planned_meals[meal].carbs_g || 0;
      // Entries that treated a low are left out of the meal's carbohydrate (rules_kidney.meal_carb_alerts, v0.3.1);
      // an edited entry is taken out once, either way.
      const isHypo = (e) => !!e && e.purpose === 'hypo';
      const hypoBase = (day.entries || []).filter((e) => e.meal === meal && isHypo(e) && (planned || !isPlanned(e)))
        .reduce((a, e) => a + ((e.nutrients && e.nutrients.carbs_g) || 0), 0);
      const base = mealBase - hypoBase - (editing && editing.meal === meal && !isHypo(editing) ? editVal('carbs_g') : 0);
      const projected = base + (scaled.carbs_g || 0);
      const fraction = projected / perMeal;
      const tol = Number(day.carb_tolerance_g || 0);
      if (fraction >= wf && scaled.carbs_g > 0) {
        const over = projected > perMeal + tol;
        const within = !over && projected > perMeal ? `, within your ${fmtNum(tol, 'carbs_g')} g tolerance` : '';
        out.push({ level: over ? 'over' : 'caution', message: `${MEAL_LABEL[meal]} carbohydrate would be ${fmtNum(projected, 'carbs_g')} / ${perMeal} g (${pct(fraction)} %${within})${suffix}` });
      }
    }
    return out;
  }

  Object.assign(KH, {
    flags: { PREVIEW, MOCK, MOCK_HD, DEVICE },
    keys: { THEME_KEY, SHOP_KEY },
    ui: {
      GENERAL, KIDNEY_FLAGS, KEY_NUMBERS, ROW_NUMBERS, STATUS_ORDER, ALWAYS_SHOWN, TREND_ORDER, PLAN_CHIPS, STRIP_KEYS, INTERDIALYTIC_KEYS, WEEKDAYS, WEEKDAYS_LONG, TEAM_WORDS, reword,
      RATING_LABEL, LEVEL_TEXT, ABOUT_LEVEL_TEXT, LEVEL_RATING, isAboutTarget, levelTextFor, rangesAsked, askRange, isUpperLevel, showsRange,
      ratingIcon, levelPill, plusIcon, dashedIcon, checkIcon, closeIcon, unknownOf, notListed, foodsNotListing, atLeast, atLeastWords,
      renderWarnings, selectedMeal, setMeal, selectedStatus, setStatus, isPlanned, scaledNutrients, impactOn,
    },
    util: {
      localISO, todayStr, parseDate, addDays, fmtDateLong, fmtDateShort, fmtMonthDay, fmtRange, weekdayMon, weekStartOf,
      daysBetween, defaultStatusFor, fmtChange, defaultMealForNow, debounce, qs, numOrNull,
    },
    $, $$, h, s, clear,
    api, request, download, auth, state, toast, toastError, loadProfile, loadMeals, invalidateMeals, invalidateSharedCaches,
    theme: { stored: storedTheme, effective: effectiveTheme, apply: applyTheme, sync: syncThemeControls },
    router: { VIEWS, TAB_VIEWS, register: registerView, show: showView, reload: reloadView, openDay },
    sheets: { setup: setupDialog, open: openDialog, onSubmit },
    confirm: { inline: inlineConfirm, dismiss: dismissConfirm },
    forms: { splitFieldErrors, fieldError, clearFieldErrors },
    views: KH.views || {},
  });
})();
