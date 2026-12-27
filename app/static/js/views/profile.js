/* Kidney Diet Log — Profile view: about you (note 05 §4.2: birth month, sex used in formulas,
   activity, weight history, health flags), kidneys and diabetes (with the transplant date and the
   dialysis-only fields shown for the matching mode), a summary of the latest lab results, and the
   daily targets with "Suggest targets" (never auto-saved; note 05 §4.8: what changes compared with
   the saved targets, "Why this number?" with every rule's source, grade and expert-opinion badge,
   the refusals, and the inputs that would make the suggestion more personal). Theme, account,
   keys and this device are in Settings. */
(() => {
  'use strict';
  // Formatters made once (toLocale…String made a new one on each call: slow in long lists). The text is the same.
  const DATE_TIME = new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeStyle: 'short' });
  const dateText = (f, d) => (Number.isNaN(d.getTime()) ? 'Invalid Date' : f.format(d)); // as toLocale…String
  const KH = window.KH;
  const { h, $, $$, clear, api, state, toast, toastError, router, sheets } = KH;
  const { WEEKDAYS, WEEKDAYS_LONG } = KH.ui;
  const { numOrNull } = KH.util;
  const { NUT, fmtNum } = KH.rules;
  const { splitFieldErrors, fieldError, clearFieldErrors } = KH.forms;

  const profileForm = $('#profile-form');
  const SEX_TEXT = { female: 'female', male: 'male', unspecified: 'sex not set' };
  const BASIS_TEXT = {
    actual: 'your weight', actual_no_height: 'your weight (no height saved)',
    adjusted_above_bmi25: 'adjusted: above the healthy BMI range', adjusted_below_bmi18_5: 'adjusted: below the healthy BMI range',
  };
  // Where a server error about a field is shown.
  const FIELD_INPUT = {
    name: 'pf-name', weight_kg: 'pf-weight', get height_cm() { return heightInput().id; }, ckd_stage: 'pf-stage', dialysis: 'pf-dialysis', diabetes: 'pf-diabetes', gout: 'pf-gout',
    warn_fraction: 'pf-warn', about_tolerance_pct: 'pf-about-tol', week_start: 'pf-week-start', dialysis_days: 'pf-dd-0', birth_month: 'pf-birth-month', sex: 'pf-sex',
    activity: 'pf-act-none', transplant_date: 'pf-transplant-date', frail_or_sarcopenic: 'pf-frail', weight_6_months_ago_kg: 'pf-weight-6mo',
    pregnant_or_breastfeeding: 'pf-pregnant', hyperkalemia_history: 'pf-hyperk', urine_output_ml: 'pf-urine', pd_uf_ml: 'pf-uf',
    pd_dialysate_kcal: 'pf-pdkcal', targets: 'tg-potassium_mg',
  };
  // missing_inputs (note 05 §4.6) → the prompt's words and the field it opens.
  const MISSING = {
    get height_cm() { return ['your height', heightInput().id]; }, birth_month: ['your birth month', 'pf-birth-month'], sex: ['the sex used in formulas', 'pf-sex'],
    activity: ['your activity', 'pf-act-inactive'], urine_output_ml: ['your daily urine volume', 'pf-urine'],
    pd_uf_ml: ['your daily ultrafiltration', 'pf-uf'], pd_dialysate_kcal: ['the calories from dialysis fluid', 'pf-pdkcal'],
  };
  // Suggested targets in reading order; carbohydrate per meal is shown with the daily carbohydrate.
  const TARGET_ROWS = [
    ['calories_kcal', 'Calories', ['E']], ['protein_g', 'Protein', ['P']], ['carbs_g', 'Carbohydrate', ['C']], ['fiber_g', 'Fiber', ['FB']],
    ['sodium_mg', 'Sodium', ['NA']], ['potassium_mg', 'Potassium', ['K']], ['phosphorus_mg', 'Phosphorus', ['PH']],
    ['calcium_mg', 'Calcium', ['CA']], ['fluid_ml', 'Fluid', ['F']],
  ];
  const GENERAL_GROUPS = [['W', 'Weight basis'], ['N', 'Nutrition risk']];

  // ---------------------------------------------------------------------------
  // Form fields
  // ---------------------------------------------------------------------------
  (function buildDialysisDays() {
    const box = $('#pf-dialysis-days');
    WEEKDAYS.forEach((d, i) => {
      box.append(h('label', { class: 'wd-check', for: `pf-dd-${i}` },
        h('input', { type: 'checkbox', id: `pf-dd-${i}`, value: i, 'data-weekday': i }),
        h('span', {}, h('span', { class: 'sr-only' }, WEEKDAYS_LONG[i]), h('span', { 'aria-hidden': 'true' }, d))));
    });
  })();
  // Fields that only apply to one treatment (note 05 §4.8): dialysis days and urine (hemodialysis),
  // urine, ultrafiltration and dialysate calories (peritoneal), the transplant date (no dialysis).
  function syncConditionalFields() {
    const dialysis = $('#pf-dialysis').value;
    $('#pf-dialysis-days-field').hidden = dialysis !== 'hemodialysis';
    $('#pf-urine-field').hidden = dialysis === 'none';
    $('#pf-uf-field').hidden = dialysis !== 'peritoneal';
    $('#pf-pdkcal-field').hidden = dialysis !== 'peritoneal';
    $('#pf-transplant-field').hidden = dialysis !== 'none';
    // Feed Me (design note 46): no kidney choices; the server reads every profile as "No kidney disease".
    if (KH.brand && KH.brand.edition === 'general') {
      for (const id of ['#pf-stage', '#pf-dialysis']) $(id).closest('.field').hidden = true;
      $('#pf-transplant-field').hidden = true;
      $('#pf-kidney-h').textContent = 'Diabetes and gout';
      $('#pf-gout-field').hidden = false; // only Feed Me asks about gout (owner, 2026-12-27)
      $('#pf-hyperk').closest('.check').hidden = true;
    }
    const onDialysis = dialysis !== 'none';
    $('#pf-weight-label').textContent = weightLabel(onDialysis);
    $('#pf-weight-hint').textContent = onDialysis
      ? 'Your weight after a dialysis session, without extra fluid. Calories and protein are worked out from it.'
      : 'Calories and protein are worked out from it.';
    const transplant = !onDialysis && !!$('#pf-transplant-date').value;
    $('#pf-stage-label').textContent = transplant ? 'Transplant kidney stage' : 'CKD stage';
    $('#pf-stage-hint').textContent = transplant ? "The stage of your transplant's function, as your transplant team gives it." : 'The stage your nephrologist gave you.';
    // A kidney-only profile (diabetes "None", v0.3.1): meals have no carbohydrate goal, so the per-meal and per-snack
    // carbohydrate targets are hidden; their values stay and are saved unchanged. The "Not medical advice" note
    // below the form leaves out insulin decisions.
    const kidneyOnly = $('#pf-diabetes').value === 'none';
    for (const id of ['#tg-carbs_per_meal_g', '#tg-carbs_per_snack_g']) $(id).closest('.field').hidden = kidneyOnly;
    $('#pf-disclaimer-diabetes').hidden = kidneyOnly;
    showBodyHints();
  }
  $('#pf-dialysis').addEventListener('change', syncConditionalFields);
  $('#pf-diabetes').addEventListener('change', syncConditionalFields);
  $('#pf-stage').addEventListener('change', () => stageChanged());
  $('#pf-transplant-date').addEventListener('input', syncConditionalFields);
  function selectedDialysisDays() { return $$('#pf-dialysis-days input:checked').map((c) => Number(c.dataset.weekday)).sort(); }
  function setMaxDates() {
    const today = KH.util.todayStr();
    $('#pf-transplant-date').max = today;
    $('#pf-birth-month').max = today.slice(0, 7);
  }

  // ---------------------------------------------------------------------------
  // Height in feet and inches or in centimetres (user.units.height, chosen in Settings → Preferences). The profile stores
  // centimetres (KH.bodyRules.feetInchesToCm / cmToFeetInches). A height the person has not touched keeps the saved centimetres,
  // so showing it in feet and inches never changes it.
  // ---------------------------------------------------------------------------
  let heightUnit = state.heightUnit === 'cm' ? 'cm' : 'ft_in';
  let heightShown = null; // { cm, text }: the centimetres behind the boxes as they were filled, and what the boxes then held
  const heightInput = () => (heightUnit === 'cm' ? $('#pf-height') : $('#pf-height-ft'));
  const heightText = () => (heightUnit === 'cm' ? $('#pf-height').value : `${$('#pf-height-ft').value} ft ${$('#pf-height-in').value} in`);
  function fillHeight(cm) {
    $('#pf-height-cm-field').hidden = heightUnit !== 'cm';
    $('#pf-height-ftin-field').hidden = heightUnit === 'cm';
    const fi = KH.bodyRules.cmToFeetInches(cm);
    $('#pf-height').value = cm ?? '';
    $('#pf-height-ft').value = fi ? String(fi.feet) : '';
    $('#pf-height-in').value = fi ? String(fi.inches) : '';
    heightShown = { cm: cm ?? null, text: heightText() };
  }
  function readHeightCm() {
    if (heightShown && heightText() === heightShown.text) return heightShown.cm;
    if (heightUnit === 'cm') return numOrNull($('#pf-height').value);
    return KH.bodyRules.feetInchesToCm($('#pf-height-ft').value, $('#pf-height-in').value);
  }
  // Settings changed the unit, or Profile learned it: show the same height in the other unit, typed or saved.
  function setHeightUnit(unit) {
    const next = unit === 'cm' ? 'cm' : 'ft_in';
    state.heightUnit = next;
    if (next === heightUnit) return;
    const cm = readHeightCm();
    heightUnit = next;
    fillHeight(cm);
  }
  async function loadHeightUnit() {
    try {
      const res = await api.mySettings();
      const item = res && res.settings ? res.settings['user.units.height'] : null;
      if (item) setHeightUnit(item.value);
    } catch (err) { /* the boxes stay in the unit last seen */ }
  }

  // ---------------------------------------------------------------------------
  // The weights in the person's log, offered beside the two weight fields (note 10 §4.6; js/views/body.js profileHints). The latest
  // weight is not offered on dialysis, where this field is the dry weight the unit sets and a scale reading is not that. Nothing here
  // changes the profile: "Use this" fills the box, and Save profile saves it.
  // ---------------------------------------------------------------------------
  let bodyHints = null; // { units, latest, sixMonth } from the log, or null (none yet, no log, no connection)
  let bodyHintsReq = 0;
  function hintLine(box, kind, entry, selector, what) {
    clear(box);
    box.hidden = !entry;
    if (!entry) return;
    const shown = KH.bodyRules.shownWeight(entry.kg, weightUnit).toFixed(1);
    const status = h('span', { class: 'body-use-status', role: 'status' });
    const use = h('button', { class: 'link-btn', type: 'button' }, 'Use this', h('span', { class: 'sr-only' }, ` (${shown} ${weightUnit} as ${what})`));
    use.addEventListener('click', () => {
      fillWeight(selector, entry.kg); // the log's own kilograms are saved, not the rounded number in the box
      status.textContent = 'Filled in. Press Save profile to keep it.';
      $(selector).focus();
    });
    box.append(KH.bodyUi.profileWeightHint(kind, entry, KH.util.fmtMonthDay(entry.date), weightUnit), ' — ', use, status);
  }
  function showBodyHints() {
    const latest = bodyHints && $('#pf-dialysis').value === 'none' ? bodyHints.latest : null;
    hintLine($('#pf-weight-log'), 'latest', latest, '#pf-weight', 'your weight');
    hintLine($('#pf-weight-6mo-log'), 'sixmonth', bodyHints ? bodyHints.sixMonth : null, '#pf-weight-6mo', 'your weight 6 months ago');
  }
  async function loadBodyHints() {
    if (!KH.body || !KH.bodyUi) return;
    const req = ++bodyHintsReq;
    let hints = null;
    try { hints = await KH.body.profileHints(); } catch (err) { hints = null; } // a note under a field is not worth an error: it is left out
    if (req !== bodyHintsReq) return;
    bodyHints = hints && (hints.latest || hints.sixMonth) ? hints : null;
    showBodyHints();
  }

  // ---------------------------------------------------------------------------
  // The two weights in pounds or kilograms (user.units.weight, chosen in Settings → Weight and blood pressure). The profile stores
  // kilograms (KH.bodyRules.weightBoxText / weightBoxKg). A weight the person has not touched keeps the saved kilograms, so showing
  // it in pounds never changes it.
  // ---------------------------------------------------------------------------
  let weightUnit = state.weightUnit === 'kg' ? 'kg' : 'lb';
  const WEIGHT_BOXES = { '#pf-weight': [20, 300], '#pf-weight-6mo': [20, 400] }; // each box's range in kilograms
  const weightShown = {}; // box → { kg, text }: the kilograms behind the box as it was filled, and what it then held
  const weightLabel = (onDialysis) => (onDialysis ? `Dry weight (${weightUnit}, after dialysis)` : `Weight (${weightUnit})`);
  function fillWeight(selector, kg) {
    const box = $(selector);
    box.value = KH.bodyRules.weightBoxText(kg, weightUnit);
    weightShown[selector] = { kg: kg ?? null, text: box.value };
  }
  function readWeightKg(selector) {
    const shown = weightShown[selector];
    const text = $(selector).value;
    if (shown && text === shown.text) return shown.kg;
    return KH.bodyRules.weightBoxKg(text, weightUnit);
  }
  // The labels, ranges and example in the unit.
  function showWeightUnit() {
    for (const [selector, [minKg, maxKg]] of Object.entries(WEIGHT_BOXES)) {
      const range = KH.bodyRules.weightBoxRange(minKg, maxKg, weightUnit);
      const box = $(selector);
      box.min = String(range.min);
      box.max = String(range.max);
      box.step = String(range.step);
    }
    $('#pf-weight').placeholder = weightUnit === 'kg' ? 'e.g. 70' : 'e.g. 154';
    $('#pf-weight-label').textContent = weightLabel($('#pf-dialysis').value !== 'none');
    $('#pf-weight-6mo-label').textContent = `Weight 6 months ago (${weightUnit})`;
  }
  // Settings changed the unit, or Profile learned it: show the same weights in the other unit, typed or saved.
  function setWeightUnit(unit) {
    const next = unit === 'kg' ? 'kg' : 'lb';
    state.weightUnit = next;
    if (next === weightUnit) return;
    const kgs = Object.keys(WEIGHT_BOXES).map((selector) => [selector, readWeightKg(selector)]);
    weightUnit = next;
    showWeightUnit();
    for (const [selector, kg] of kgs) fillWeight(selector, kg);
    showBodyHints();
  }
  async function loadWeightUnit() {
    try {
      const res = await api.mySettings();
      const item = res && res.settings ? res.settings['user.units.weight'] : null;
      if (item) setWeightUnit(item.value);
    } catch (err) { /* the boxes stay in the unit last seen */ }
  }

  // The v0.3 fields as the form shows them (empty string = not set).
  function readAbout() {
    const activity = $('input[name="activity"]:checked', profileForm);
    return {
      birth_month: $('#pf-birth-month').value.trim() || null,
      sex: $('#pf-sex').value || 'unspecified',
      activity: activity && activity.value ? activity.value : null,
      transplant_date: $('#pf-transplant-date').value || null,
      frail_or_sarcopenic: $('#pf-frail').checked,
      weight_6_months_ago_kg: readWeightKg('#pf-weight-6mo'),
      pregnant_or_breastfeeding: $('#pf-pregnant').checked,
      hyperkalemia_history: $('#pf-hyperk').checked,
      urine_output_ml: numOrNull($('#pf-urine').value),
      pd_uf_ml: numOrNull($('#pf-uf').value),
      pd_dialysate_kcal: numOrNull($('#pf-pdkcal').value),
    };
  }
  function fillAbout(p) {
    $('#pf-birth-month').value = p.birth_month || '';
    $('#pf-sex').value = p.sex === 'female' || p.sex === 'male' ? p.sex : 'unspecified';
    const act = $(`#pf-act-${p.activity || 'none'}`) || $('#pf-act-none');
    act.checked = true;
    $('#pf-transplant-date').value = p.transplant_date || '';
    $('#pf-frail').checked = !!p.frail_or_sarcopenic;
    fillWeight('#pf-weight-6mo', p.weight_6_months_ago_kg ?? null);
    $('#pf-pregnant').checked = !!p.pregnant_or_breastfeeding;
    $('#pf-hyperk').checked = !!p.hyperkalemia_history;
    $('#pf-urine').value = p.urine_output_ml ?? '';
    $('#pf-uf').value = p.pd_uf_ml ?? '';
    $('#pf-pdkcal').value = p.pd_dialysate_kcal ?? '';
  }

  function renderProfile() {
    const p = state.profile;
    if (!p) return;
    base = p;
    showElsewhere(null);
    setMaxDates();
    $('#pf-name').value = p.name || '';
    fillWeight('#pf-weight', p.weight_kg ?? null);
    fillHeight(p.height_cm ?? null);
    // "Not chosen yet" (schema step 8): the stored default still applies until the person picks.
    $('#pf-stage').value = p.ckd_stage_chosen === false ? '' : (p.ckd_stage || '3b');
    $('#pf-dialysis').value = p.dialysis || 'none';
    $('#pf-diabetes').value = p.diabetes_chosen === false ? '' : (p.diabetes || 'type1');
    $('#pf-gout').value = p.gout ? 'yes' : 'no';
    $('#pf-warn').value = Math.round((p.warn_fraction ?? 0.8) * 100);
    $('#pf-about-tol').value = p.about_tolerance_pct ?? 0;
    $('#pf-week-start').value = p.week_start === 'sunday' ? 'sunday' : 'monday';
    const dd = new Set((p.dialysis_days || []).map(Number));
    $$('#pf-dialysis-days input').forEach((c) => { c.checked = dd.has(Number(c.dataset.weekday)); });
    fillAbout(p);
    syncConditionalFields();
    fillTargets(p.targets || {});
    try { filled = formBody(readTargets()); } catch (e) { filled = {}; }
    $('#suggest-notes').hidden = true;
    $('#suggest-refusal').hidden = true;
    clearErrors();
    setUnsaved(false);
    renderTargetsStale();
    renderTargetsReview();
    offerEarlier(p, $('#targets-earlier'));
    KH.activityViews.setting($('#targets-active')); // raise my targets on active days (js/views/activity.js)
    // A fresh database already has a profile row (with a creation timestamp); only call it
    // "saved" once the person has actually stored something.
    const hasContent = p.weight_kg != null || p.height_cm != null || !!p.name || !!p.birth_month || Object.values(p.targets || {}).some((v) => v != null);
    $('#profile-saved').textContent = p.updated_at && hasContent ? `Last saved ${dateText(DATE_TIME, new Date(p.updated_at))}` : '';
  }

  // The person has no targets now, but one of the server's own database copies has some (app/earlier_targets.py): show them with one
  // button. Today shows the same box in Daily status (js/views/today.js).
  async function offerEarlier(profile, box) {
    clear(box);
    box.hidden = true;
    if (!profile || Object.values(profile.targets || {}).some((v) => v != null)) return;
    let got;
    try { got = await api.earlierTargets(); } catch (e) { return; } // offline, or a server from before this
    if (!got || !got.targets || state.profile !== profile) return;
    const name = { carbs_per_meal_g: 'Carbohydrate per meal', carbs_per_snack_g: 'Carbohydrate per snack' };
    const button = h('button', { class: 'btn primary', type: 'button', onclick: async () => {
      button.disabled = true;
      try {
        state.profile = await api.putBackTargets();
        state.dayLoadedFor = null; state.trends = null; state.summary = null; state.plan = null; state.planStart = null;
        toast('Your targets are back', 'ok');
        if (unsaved) { fillTargets(state.profile.targets); filled = { ...(filled || {}), targets: readTargets() }; box.hidden = true; } else renderProfile();
        if (box.id !== 'targets-earlier') KH.views.today.loadDay();
      } catch (e) { button.disabled = false; toastError(e); }
    } }, 'Put them back');
    clear(box).append(h('div', { class: 'notes-title' }, 'Your daily targets are empty'),
      h('p', {}, `A copy on your server still has the ones you saved${got.saved_at ? ` (${dateText(DATE_TIME, new Date(got.saved_at))})` : ''}:`),
      h('ul', {}, Object.entries(got.targets).map(([k, v]) => h('li', {}, `${name[k] || NUT[k].label}: ${targetText(k, v)}`))), button);
    box.hidden = false;
  }

  // Unsaved changes. Typing, a tick or a suggestion marks the form. While it is marked, the Save row stays in view and says so,
  // and coming back to Profile keeps what was typed (the saved values are not filled in again over it).
  let unsaved = false;
  // What the form held when the saved profile was last filled in, or null before that. Saving sends only what the person changed: a
  // form that never loaded, or an old copy of the profile, must not clear targets or details nobody touched (owner, 2026-12-26).
  let filled = null;
  // The saved profile the form was filled from, and what the person was last told changed on another device since.
  let base = null;
  let told = null;
  const FORM_FIELDS = ['name', 'weight_kg', 'height_cm', 'ckd_stage', 'dialysis', 'diabetes', 'gout', 'warn_fraction', 'about_tolerance_pct', 'dialysis_days',
    'week_start', 'birth_month', 'sex', 'activity', 'transplant_date', 'frail_or_sarcopenic', 'weight_6_months_ago_kg', 'pregnant_or_breastfeeding',
    'hyperkalemia_history', 'urine_output_ml', 'pd_uf_ml', 'pd_dialysate_kcal'];
  // The same target or value, whatever the order of its parts.
  const tidy = (v) => (v && typeof v === 'object' && !Array.isArray(v) ? { min: v.min ?? null, max: v.max ?? null } : v ?? null);
  const sameJson = (a, b) => JSON.stringify(tidy(a)) === JSON.stringify(tidy(b));
  const valueAt = (p, key) => (key.startsWith('targets.') ? ((p && p.targets) || {})[key.slice(8)] : p && p[key]);
  function pickOnly(p, keys) {
    const out = { targets: {} };
    for (const k of keys) if (k.startsWith('targets.')) out.targets[k.slice(8)] = valueAt(p, k); else out[k] = valueAt(p, k);
    return out;
  }
  const sameValue = (a, b) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null);
  function changedOnly(body, from) {
    const out = {};
    for (const [k, v] of Object.entries(body)) if (k !== 'targets' && !sameValue(v, from[k])) out[k] = v;
    const targets = Object.fromEntries(Object.entries(body.targets || {}).filter(([k, v]) => !sameValue(v, (from.targets || {})[k])));
    if (Object.keys(targets).length) out.targets = targets;
    return out;
  }
  // What is different in the saved profile since the form was filled: field names, and "targets.<nutrient>".
  function changedElsewhere(now) {
    if (!base || !now) return [];
    const keys = FORM_FIELDS.filter((k) => !sameJson(base[k], now[k]));
    const was = base.targets || {}, is = now.targets || {};
    for (const k of new Set([...Object.keys(was), ...Object.keys(is)])) if (!sameJson(was[k], is[k])) keys.push(`targets.${k}`);
    return keys;
  }
  // The saved profile changed on another device (js/fresh.js). With nothing typed here the form shows it; else what was typed stays,
  // and a note says what is different.
  function takeFresh() {
    if (!filled) return; // Profile was not opened yet: it is filled in then
    if (!unsaved) { if (state.view === 'profile') renderProfile(); return; }
    showElsewhere(changedElsewhere(state.profile));
  }
  function showElsewhere(keys) {
    const box = clear($('#profile-elsewhere'));
    told = keys && keys.length ? JSON.stringify(keys.map((k) => [k, valueAt(state.profile, k)])) : null;
    box.hidden = !told;
    if (!told) return;
    let mine = {};
    try { mine = changedOnly(formBody(readTargets()), filled); } catch (e) { /* a box holds no number yet */ }
    const now = pickOnly(state.profile, keys), typed = pickOnly({ ...state.profile, ...mine, targets: { ...(state.profile.targets || {}), ...(mine.targets || {}) } }, keys);
    const lines = KH.views.settings.profileLines(now, typed);
    const names = new Set(lines.map(([label]) => label));
    const rest = KH.views.settings.profileLines(pickOnly(base, keys), now).filter(([label]) => !names.has(label));
    const use = h('button', { class: 'btn secondary', type: 'button', id: 'profile-elsewhere-use', onclick: () => { renderProfile(); $('#btn-save-profile').focus(); } }, 'Use the saved ones');
    const list = (rows) => (rows.length ? [h('ul', {}, ...rows.map((line) => h('li', {}, line.replace(/^Target: /, ''))))] : []);
    box.append(h('p', {}, h('b', {}, 'Your profile was changed on another device')),
      ...list(lines.map(([label, a, b]) => `${label}: ${a} saved there, ${b} typed here`)), ...list(rest.map(([label, , b]) => `${label}: now ${b}`)),
      h('p', {}, lines.length ? 'Save profile keeps what you typed here.' : 'Save profile keeps these, and adds what you typed here.'), use);
  }
  function setUnsaved(on) {
    unsaved = !!on;
    profileForm.classList.toggle('unsaved', unsaved);
    $('#profile-unsaved').hidden = !unsaved;
    if (unsaved) $('#profile-saved').textContent = '';
  }
  profileForm.addEventListener('input', () => setUnsaved(true));
  profileForm.addEventListener('change', () => setUnsaved(true));

  // ---------------------------------------------------------------------------
  // Targets editor: one number for each nutrient, or a min and a max where the person turns on "Min/max" for it.
  // ---------------------------------------------------------------------------
  const TO_REACH = new Set(['potassium_mg', 'phosphorus_mg', 'fluid_ml', 'protein_g', 'calcium_mg']); // amounts to reach without kidney disease
  const KEEPS_MAX = new Set(['potassium_mg', 'phosphorus_mg', 'calcium_mg']); // too much also matters: a saved upper number stays
  const isRange = (v) => !!v && typeof v === 'object' && v.min != null && v.max != null && v.min !== v.max;
  /** What the one number means: 'min', 'max' or 'about'. A saved target keeps its own meaning. */
  function targetKind(key, saved, kidney) {
    if (key === 'fiber_g') return 'min'; // a goal to reach, for everyone
    if (typeof saved === 'number') return 'max';
    if (saved && saved.min != null && saved.max == null) return 'min';
    if (saved && saved.min == null && saved.max != null) return 'max';
    if (saved && saved.min != null && saved.min === saved.max) return 'about';
    if (!kidney && TO_REACH.has(key)) return 'min';
    return kidney && key === 'protein_g' ? 'about' : 'max';
  }
  /** The number in the box: a saved range shows the end that matters. */
  function targetNumber(key, saved, kidney) {
    if (saved == null) return null;
    if (typeof saved === 'number') return saved;
    if (isRange(saved)) return targetKind(key, saved, kidney) === 'min' ? saved.min : saved.max;
    return saved.max ?? saved.min ?? null;
  }
  /** The target to save. A number nobody changed keeps what was saved, a range included. */
  function targetFrom(key, value, saved, kidney) {
    if (value == null) return null;
    if (saved != null && value === targetNumber(key, saved, kidney)) return saved;
    const kind = targetKind(key, saved, kidney);
    if (kind === 'about') return { min: value, max: value };
    if (kind === 'max') return value;
    return KEEPS_MAX.has(key) && isRange(saved) && saved.max > value ? { min: value, max: saved.max } : { min: value };
  }
  /** Both ends of a target, for the two boxes: { min, max }, null for an empty box. */
  function targetEnds(saved) {
    if (saved == null) return { min: null, max: null };
    return typeof saved === 'number' ? { min: null, max: saved } : { min: saved.min ?? null, max: saved.max ?? null };
  }
  /** The target to save from two boxes. Boxes nobody changed keep what was saved. */
  function targetFromEnds(min, max, saved) {
    const was = targetEnds(saved);
    if (saved != null && min === was.min && max === was.max) return saved;
    if (min == null) return max;
    return max == null ? { min } : { min, max };
  }
  const noKidneyDisease = () => !!(KH.brand && KH.brand.edition === 'general') || $('#pf-stage').value === 'none';
  let held = {}; // the targets the boxes were filled from
  // "Min/max" beside each nutrient: a second box for that one only. The targets per meal and per snack stay one number.
  const boxes = {}; // key → { inp, max, button, caps, note, on, gone }
  for (const inp of $$('input[data-target]')) {
    const key = inp.dataset.target;
    if (key === 'carbs_per_meal_g' || key === 'carbs_per_snack_g') continue;
    const name = NUT[key].label, unit = NUT[key].unit;
    const max = h('input', { id: `tg-${key}-max`, type: 'number', inputmode: 'decimal', min: '0', step: 'any', placeholder: 'not set', hidden: true,
      'aria-label': `${name}, max (${unit})` });
    const caps = [h('span', { 'aria-hidden': 'true', hidden: true }, 'Min'), h('span', { 'aria-hidden': 'true', hidden: true }, 'Max')];
    const pair = h('div', { class: 'tg-pair' });
    inp.replaceWith(pair);
    pair.append(caps[0], inp, caps[1], max);
    const note = h('span', { class: 'hint', id: `tg-${key}-note` });
    pair.after(note);
    inp.setAttribute('aria-describedby', [inp.getAttribute('aria-describedby'), note.id].filter(Boolean).join(' '));
    const button = h('button', { class: 'tg-both', type: 'button', id: `tg-${key}-both`, 'aria-pressed': 'false', 'aria-label': `${name}: set a min and a max`,
      onclick: () => switchBoth(key) }, 'Min/max');
    const label = pair.parentElement.querySelector('label');
    const head = h('div', { class: 'tg-head' });
    label.replaceWith(head);
    head.append(label, button);
    boxes[key] = { inp, max, button, caps, note, on: false, gone: null };
  }
  // A range of the person's own, not a suggested amount that carries the official upper level.
  const ownRange = (key, v, kidney) => isRange(v) && !KH.ui.isUpperLevel(key, v.max, kidney);
  // The number boxes of one nutrient, filled from held[key].
  function fillBox(inp) {
    const key = inp.dataset.target, box = boxes[key];
    if (box && box.on) {
      const ends = targetEnds(held[key]);
      inp.value = ends.min ?? '';
      box.max.value = ends.max ?? '';
    } else inp.value = targetNumber(key, held[key], kidneyBefore) ?? '';
    if (box) showBox(key);
  }
  function showBox(key) {
    const box = boxes[key], saved = held[key];
    const text = (n) => `${fmtNum(n, key)} ${NUT[key].unit}`;
    box.button.setAttribute('aria-pressed', String(box.on));
    for (const el of [box.max, ...box.caps]) el.hidden = !box.on;
    box.inp.placeholder = box.on ? 'not set' : 'not tracked';
    if (box.on) box.inp.setAttribute('aria-label', `${NUT[key].label}, min (${NUT[key].unit})`);
    else box.inp.removeAttribute('aria-label');
    box.note.textContent = box.on ? '' : box.gone ? `The ${box.gone.end} of ${text(box.gone.range[box.gone.end])} is removed when you save.`
      : isRange(saved) ? `You are also told above ${text(saved.max)}.` : '';
  }
  function readBox(inp, kidney) {
    const key = inp.dataset.target, box = boxes[key];
    if (!box || !box.on) return targetFrom(key, numOrNull(inp.value), held[key], kidney);
    const lo = numOrNull(inp.value), hi = numOrNull(box.max.value);
    if (lo != null && hi != null && lo > hi) throw Object.assign(new Error(`${NUT[key].label}: the min is above the max.`), { input: box.max });
    return targetFromEnds(lo, hi, held[key]);
  }
  // One number from a range: the end that matters. The other end goes when the profile is saved, and the note under the box says so.
  function oneFrom(key, range, kidney) {
    const kind = targetKind(key, range, kidney);
    return kind === 'min' ? { min: range.min } : kind === 'about' ? { min: range.max, max: range.max } : range.max;
  }
  function switchBoth(key) {
    const box = boxes[key], kidney = !noKidneyDisease();
    let now;
    try { now = readBox(box.inp, kidney); } catch (err) { toast(err.message, 'error'); if (err.input) err.input.focus(); return; }
    if (box.on) {
      const drops = ownRange(key, now, kidney);
      held[key] = drops ? oneFrom(key, now, kidney) : now;
      box.gone = drops ? { range: now, end: targetKind(key, now, kidney) === 'min' ? 'max' : 'min' } : null;
      if (drops) setUnsaved(true);
    } else {
      held[key] = box.gone && sameValue(now, held[key]) ? box.gone.range : now; // back on: both numbers return
      box.gone = null;
    }
    box.on = !box.on;
    KH.ui.askRange(key, box.on);
    fillBox(box.inp);
  }
  let kidneyBefore = true;

  // `onlyGiven`: leave the boxes of targets the answer does not include (a suggestion never sets the snack carb
  // goal, which comes from the person's diabetes team) as they are.
  function fillTargets(targets, { onlyGiven = false } = {}) {
    if (!onlyGiven) held = {};
    kidneyBefore = !noKidneyDisease();
    const asked = KH.ui.rangesAsked();
    for (const inp of $$('input[data-target]')) {
      const key = inp.dataset.target, box = boxes[key];
      if (onlyGiven && !(key in targets)) continue;
      held[key] = targets[key] ?? null;
      if (box) { box.on = asked.includes(key) || ownRange(key, held[key], kidneyBefore); box.gone = null; }
      fillBox(inp);
    }
  }
  // Another stage changes which end of a saved range matters. A box nobody changed follows it.
  function stageChanged() {
    const kidney = !noKidneyDisease(), before = kidneyBefore;
    kidneyBefore = kidney;
    for (const [key, box] of Object.entries(boxes)) {
      if (box.on || !isRange(held[key]) || numOrNull(box.inp.value) !== targetNumber(key, held[key], before)) continue;
      box.on = ownRange(key, held[key], kidney); // with kidney disease both numbers show
      fillBox(box.inp);
    }
  }
  function readTargets() {
    const targets = {};
    const kidney = !noKidneyDisease();
    for (const inp of $$('input[data-target]')) {
      const key = inp.dataset.target;
      targets[key] = readBox(inp, kidney);
    }
    return targets;
  }

  // ---------------------------------------------------------------------------
  // Errors: the alert at the end of the form, and each reason under its field
  // ---------------------------------------------------------------------------
  function clearErrors() { clearFieldErrors(profileForm); clear($('#profile-form-error')).classList.remove('sr-only'); }
  function showErrors(err) {
    clearErrors();
    const parts = splitFieldErrors(err.detail || err.message);
    const box = $('#profile-form-error');
    box.append(h('p', {}, parts.length > 1 ? 'Please check these fields:' : 'Please check this:'),
      h('ul', {}, parts.map((p) => h('li', {}, p.field ? `${fieldLabel(p.field)}: ${p.message}` : p.message))));
    let first = null;
    let placed = 0;
    for (const p of parts) {
      const root = p.field ? p.field.split('.')[0] : null;
      const input = root && document.getElementById(FIELD_INPUT[root] || '');
      if (!input) continue;
      fieldError(input, p.message, input.type === 'radio' || input.type === 'checkbox' || input.id === 'pf-height-ft' ? input.closest('fieldset, .field') : null);
      placed += 1;
      if (!first) first = input;
    }
    // Every reason is shown under its field: the alert stays for screen readers only.
    box.classList.toggle('sr-only', placed === parts.length);
    if (first) { revealField(first); first.focus(); }
  }
  function fieldLabel(field) {
    if (field.split('.')[0] === 'height_cm') return 'Height';
    const id = FIELD_INPUT[field.split('.')[0]];
    const input = id && document.getElementById(id);
    const label = input && (input.labels && input.labels[0] ? input.labels[0].textContent : null);
    const legend = input && input.closest('fieldset') ? input.closest('fieldset').querySelector('legend') : null;
    return (input && input.type === 'radio' && legend ? legend.textContent : label) || field;
  }
  // Hidden conditional fields are shown before focusing them (a server error can name one).
  function revealField(input) {
    for (let el = input; el && el !== profileForm; el = el.parentElement) if (el.hidden) el.hidden = false;
    try { input.scrollIntoView({ block: 'center' }); } catch (e) { /* old browsers */ }
  }

  // ---------------------------------------------------------------------------
  // Save
  // ---------------------------------------------------------------------------
  function formBody(targets) {
    const warnPct = numOrNull($('#pf-warn').value);
    const aboutPct = numOrNull($('#pf-about-tol').value);
    return {
      name: $('#pf-name').value.trim(),
      weight_kg: readWeightKg('#pf-weight'),
      height_cm: readHeightCm(),
      // Empty = "Not chosen yet": null keeps the stored value and leaves the choice open.
      ckd_stage: $('#pf-stage').value || null,
      dialysis: $('#pf-dialysis').value,
      diabetes: $('#pf-diabetes').value || null,
      gout: $('#pf-gout').value === 'yes',
      warn_fraction: warnPct != null ? Math.min(1, Math.max(0.5, warnPct / 100)) : 0.8,
      // Schema step 9: empty means 0 (the number itself); the server refuses anything outside 0–10.
      about_tolerance_pct: aboutPct != null ? aboutPct : 0,
      ...(targets ? { targets } : {}),
      dialysis_days: $('#pf-dialysis').value === 'hemodialysis' ? selectedDialysisDays() : [],
      week_start: $('#pf-week-start').value === 'sunday' ? 'sunday' : 'monday',
      ...readAbout(),
    };
  }
  sheets.onSubmit(profileForm, async (e) => {
    e.preventDefault();
    if (!filled) {
      clearErrors();
      $('#profile-form-error').append(h('p', {}, 'Your saved profile has not loaded yet, so nothing was saved. Open Profile again when your server can be reached.'));
      return;
    }
    let targets;
    try { targets = readTargets(); } catch (err) {
      clearErrors();
      $('#profile-form-error').append(h('p', {}, err.message));
      if (err.input) { fieldError(err.input, err.message); err.input.focus(); }
      return;
    }
    const body = changedOnly(formBody(targets), filled);
    const btn = $('#btn-save-profile');
    const before = state.profile;
    btn.disabled = true;
    // Another device may have saved the same thing since this form was filled. Say so once; pressing Save again keeps what was typed.
    const seen = told; // the note as it stood when Save was pressed
    if (await KH.fresh.read().catch(() => false)) {
      const mine = new Set([...Object.keys(body).filter((k) => k !== 'targets'), ...Object.keys(body.targets || {}).map((k) => `targets.${k}`)]);
      const keys = changedElsewhere(state.profile);
      const both = keys.filter((k) => mine.has(k) && !sameJson(valueAt(state.profile, k), valueAt(body, k)));
      if (both.length) {
        showElsewhere(keys);
        if (told !== seen) { btn.disabled = false; $('#profile-elsewhere').scrollIntoView({ block: 'center' }); return; }
      }
    }
    try {
      state.profile = await api.saveProfile(body);
      // Targets are not recomputed when the stage or dialysis changes (they may come from the
      // care team); say so until the targets are saved again or the notice is dismissed, and
      // offer the suggestion for the new setting to review.
      const now = state.profile;
      if (before && (before.ckd_stage !== now.ckd_stage || before.dialysis !== now.dialysis)) {
        state.targetsStale = { from: state.targetsStale ? state.targetsStale.from : before, to: now };
        if (state.targetsStale.from.ckd_stage === now.ckd_stage && state.targetsStale.from.dialysis === now.dialysis) state.targetsStale = null; // changed back
      } else if (state.targetsStale && before && JSON.stringify(before.targets) !== JSON.stringify(now.targets)) state.targetsStale = null;
      else if (state.targetsStale) state.targetsStale.to = now;
      if (state.targetsReview && before && JSON.stringify(before.targets) !== JSON.stringify(now.targets)) state.targetsReview = null;
      renderProfile();
      state.dayLoadedFor = null; state.trends = null; state.summary = null; state.plan = null; state.planStart = null; state.shopping = null;
      if (KH.labs) KH.labs.invalidate();
      toast('Profile saved', 'ok');
      loadLabsSummary();
    } catch (err) {
      if (err.handled) return;
      if (err.status === 400) showErrors(err); else toastError(err);
    } finally { btn.disabled = false; }
  });

  // ---------------------------------------------------------------------------
  // Notices: stale targets after a stage or dialysis change, and "Review suggested targets" after
  // a lab result changed the suggestion (set by js/views/labs.js; never auto-applied)
  // ---------------------------------------------------------------------------
  function settingText(p) {
    const mode = { hemodialysis: 'on hemodialysis', peritoneal: 'on peritoneal dialysis' }[p.dialysis] || 'without dialysis';
    if (KH.brand && KH.brand.edition === 'general') return 'your age, sex and size';
    if (p.ckd_stage === 'none') return 'no kidney disease';
    return `CKD stage ${p.ckd_stage} ${mode}`;
  }
  function renderTargetsStale() {
    const st = state.targetsStale;
    $('#targets-stale').hidden = !st;
    if (st) {
      $('#targets-stale-msg').textContent = `You changed from ${settingText(st.from)} to ${settingText(st.to)}. Your daily targets below have not changed. `
        + 'Suggested starting points depend on stage and dialysis: review them for the new setting, or keep the targets your care team gave you.';
    }
  }
  function renderTargetsReview() {
    const rv = state.targetsReview;
    $('#targets-review').hidden = !rv;
    const box = clear($('#targets-review-msg'));
    if (!rv) return;
    box.append(h('p', {}, `Your ${rv.what} changes the suggested targets. Nothing has changed in your saved targets.`),
      h('ul', {}, rv.changes.map((c) => h('li', {}, c))));
  }
  $('#targets-stale-keep').addEventListener('click', () => { state.targetsStale = null; renderTargetsStale(); $('#btn-suggest').focus(); });
  $('#targets-stale-suggest').addEventListener('click', () => suggestTargetsIntoForm({ from: '#targets-stale-suggest' }));
  $('#targets-review-dismiss').addEventListener('click', () => { state.targetsReview = null; renderTargetsReview(); $('#btn-suggest').focus(); });
  $('#targets-review-suggest').addEventListener('click', () => suggestTargetsIntoForm({ from: '#targets-review-suggest' }));
  $('#btn-suggest').addEventListener('click', () => suggestTargetsIntoForm());

  // ---------------------------------------------------------------------------
  // Suggest targets
  // ---------------------------------------------------------------------------
  const sameNumber = (a, b) => (a ?? null) === (b ?? null) || (a != null && b != null && Number(a) === Number(b));
  let suggestionRequest = 0;
  const suggestionButtons = () => ['#btn-suggest', '#targets-stale-suggest', '#targets-review-suggest'].map((selector) => $(selector));
  // Include targets as well as profile details: a delayed answer must not replace care-team entries.
  const suggestionForm = () => JSON.stringify($$('input, select, textarea', profileForm).map((el) => [el.value, el.checked]));
  // The fields the suggestion reads that differ between the form and the saved profile.
  function unsavedChanges(saved) {
    const body = formBody(null);
    const changed = [];
    for (const k of ['weight_kg', 'height_cm']) if (!sameNumber(body[k], saved[k])) changed.push(k);
    const savedChoice = (k) => (saved[`${k}_chosen`] === false ? null : saved[k]);
    for (const k of ['ckd_stage', 'diabetes']) if ((body[k] || null) !== (savedChoice(k) ?? null)) changed.push(k);
    if (body.dialysis !== saved.dialysis) changed.push('dialysis');
    for (const k of ['weight_6_months_ago_kg', 'urine_output_ml', 'pd_uf_ml', 'pd_dialysate_kcal']) if (!sameNumber(body[k], saved[k])) changed.push(k);
    for (const k of ['birth_month', 'sex', 'activity', 'transplant_date']) if ((body[k] || null) !== (saved[k] || null)) changed.push(k);
    for (const k of ['frail_or_sarcopenic', 'pregnant_or_breastfeeding', 'hyperkalemia_history']) if (!!body[k] !== !!saved[k]) changed.push(k);
    return changed;
  }
  async function suggestTargetsIntoForm({ from = null } = {}) {
    // The endpoint works from the *saved* profile; check the form first so the person is told
    // what to do in plain words instead of seeing the server's 400, and is not handed numbers for
    // details the form no longer shows.
    const weight = readWeightKg('#pf-weight');
    const saved = state.profile || {};
    if (weight == null) { toast(`Enter your weight (${weightUnit}) first; the suggestions are worked out from it`, 'error'); $('#pf-weight').focus(); return; }
    // The general edition has no kidney stage, and there an unanswered diabetes question means none (app/profile.py).
    const unchosen = KH.brand && KH.brand.edition === 'general' ? null : ['#pf-stage', '#pf-diabetes'].find((sel) => !$(sel).value);
    if (unchosen) { toast('Choose your CKD stage and diabetes type first; the suggestions depend on both', 'error'); $(unchosen).focus(); return; }
    const changed = unsavedChanges(saved);
    if (saved.weight_kg == null || changed.includes('weight_kg') || changed.includes('height_cm')) {
      toast('Save profile first so the suggestion uses your weight and height', 'error');
      $('#btn-save-profile').focus();
      return;
    }
    if (changed.some((k) => ['ckd_stage', 'dialysis', 'diabetes'].includes(k))) {
      toast('Save profile first so the suggestion uses your stage and dialysis setting', 'error');
      $('#btn-save-profile').focus();
      return;
    }
    if (changed.length) {
      toast('Save profile first so the suggestion uses the details you changed', 'error');
      $('#btn-save-profile').focus();
      return;
    }
    // The refusals (pregnancy, under 18, the first 12 weeks after a transplant) depend only on the
    // saved profile; the parity-tested twin of the rules says them without a request that would
    // only come back 422. The server still refuses on its own.
    const refusal = refusalFor(saved);
    if (refusal) { renderRefusal(refusal.code, refusal.message); return; }
    const request = ++suggestionRequest;
    const form = suggestionForm();
    const current = () => request === suggestionRequest && state.profile === saved && form === suggestionForm();
    const keepEntries = () => { $('#suggest-live').textContent = 'Your entries changed while the suggestion was loading. They have been kept. Suggest again when you are ready.'; };
    suggestionButtons().forEach((button) => { button.disabled = true; });
    $('#suggest-live').textContent = 'Working out suggested targets…';
    try {
      const res = await api.suggested();
      if (request !== suggestionRequest) return;
      if (!current()) { keepEntries(); return; }
      fillTargets(res.targets || {}, { onlyGiven: true });
      $('#suggest-refusal').hidden = true;
      renderSuggestion(res, saved);
      state.targetsStale = null; // the suggestion for the saved setting is in the form now
      state.targetsReview = null;
      renderTargetsStale();
      renderTargetsReview();
      $('#suggest-live').textContent = 'Suggested targets are filled in below. They are not saved yet.';
      setUnsaved(true);
      if (from) $('#suggest-notes').focus();
      toast('Targets suggested; review and save', 'ok');
    } catch (err) {
      if (request !== suggestionRequest) return;
      if (!current()) { keepEntries(); return; }
      $('#suggest-live').textContent = '';
      if (err.handled) return;
      if (err.status === 422 && err.data && err.data.code) renderRefusal(err.data.code, err.detail);
      else toastError(err);
    } finally {
      if (request === suggestionRequest) suggestionButtons().forEach((button) => { button.disabled = false; });
    }
  }

  // {code, message} when the rules refuse this saved profile (js/engine/targets.js OutOfScope), else null.
  function refusalFor(profile) {
    if (!profile || profile.weight_kg == null) return null;
    const today = KH.util.todayStr();
    try { KH.targets.suggest(KH.targets.inputsFromRecords(profile, [], today), today); } catch (e) {
      if (e instanceof KH.targets.OutOfScope) return { code: e.code, message: e.message };
    }
    return null;
  }
  // 422: pregnancy, under 18, the first 12 weeks after a transplant (note 05 §4.5). No numbers at all.
  function renderRefusal(code, message) {
    const box = clear($('#suggest-refusal'));
    $('#suggest-notes').hidden = true;
    const learn = KH.learn ? KH.learn.link('pages', 'targets') : null;
    box.append(h('div', { class: 'notes-title' }, 'No suggested targets for you'), h('p', {}, message),
      h('p', { class: 'muted small' }, 'Your saved targets have not changed. Type the targets your care team gives you below, then press Save profile.'),
      learn ? h('p', { class: 'notes-learn' }, learn) : '');
    box.dataset.code = code;
    box.hidden = false;
    $('#suggest-live').textContent = message;
    box.focus();
  }

  // ---- presenting the answer ----
  function unitOf(key) { return NUT[key] ? NUT[key].unit : 'g'; }
  // "2,300 mg/day", "56–70 g/day", "no limit": one target, as in its box. With "Min/max" on for the nutrient it says "min",
  // "max" or "about". A suggested mineral with its upper level is one number; `whole` shows both ends.
  function targetText(key, v, { whole = false } = {}) {
    const u = unitOf(key), on = !!(boxes[key] && boxes[key].on), word = (w) => (on ? `${w} ` : '');
    if (v == null) return 'no limit';
    if (key === 'carbs_per_meal_g' || key === 'carbs_per_snack_g') return `about ${fmtNum(v.max ?? v.min ?? v, key)} ${u}`;
    if (typeof v === 'number') return `${word('max')}${fmtNum(v, key)} ${u}/day`;
    if (!whole && !on && isRange(v) && !ownRange(key, v, !noKidneyDisease())) return `${fmtNum(targetNumber(key, v, false), key)} ${u}/day`;
    const lo = v.min ?? null, hi = v.max ?? null;
    if (lo != null && hi != null) return lo === hi ? `${word('about')}${fmtNum(hi, key)} ${u}/day` : `${fmtNum(lo, key)}–${fmtNum(hi, key)} ${u}/day`;
    if (lo != null) return `${word('min')}${fmtNum(lo, key)} ${u}/day`;
    return hi != null ? `${word('max')}${fmtNum(hi, key)} ${u}/day` : 'no limit';
  }
  // "50 g/day → 89 g/day". Two ranges with the same number in the box show both ends.
  function changeText(key, a, b) {
    const text = (whole) => [a, b].map((v, i) => (v == null && !i ? 'not tracked' : targetText(key, v, { whole })));
    const short = text(false);
    return short[0] === short[1] ? text(true) : short;
  }
  // Without kidney disease a person picks how much protein (design note 46 §3). The amounts come from the server.
  const PROTEIN_PICKS = [
    ['floor', 'Bare minimum', 'The least that covers nearly all healthy adults (0.8 g per kg).'],
    ['everyday', 'Everyday', 'The share of calories Nordic health authorities plan meals with.'],
    ['more', 'More, for strength training', 'The top of the same range, 20 % of your calories. With strength training it may help you gain muscle. '
      + 'Without it, probably not. The reviews that give an exact amount for muscle have ties to food companies, so the app does not use them.'],
  ];
  function proteinPicker(res, saved) {
    const amounts = res.derived.protein_choices;
    const now = res.proteinPick || 'everyday';
    return h('fieldset', { class: 'protein-picks' }, h('legend', { class: 'sr-only' }, 'How much protein'),
      PROTEIN_PICKS.map(([id, label]) => h('label', { class: 'check', for: `protein-pick-${id}` },
        h('input', { type: 'radio', name: 'protein_pick', id: `protein-pick-${id}`, value: id, checked: id === now,
          onchange: () => {
            res.proteinPick = id;
            res.targets = { ...res.targets, protein_g: { min: amounts[id] } };
            fillTargets({ protein_g: res.targets.protein_g }, { onlyGiven: true });
            setUnsaved(true);
            renderSuggestion(res, saved);
            $(`#protein-pick-${id}`).focus();
          } }),
        h('span', {}, `${label}: ${fmtNum(amounts[id], 'protein_g')} g`))),
      h('p', { class: 'hint' }, `${PROTEIN_PICKS.find(([id]) => id === now)[2]} If a kidney problem is possible, ask your doctor before you eat more protein.`));
  }
  function norm(v) {
    if (v == null) return null;
    if (typeof v === 'number') return { min: null, max: v };
    return { min: v.min ?? null, max: v.max ?? null };
  }
  const sameTarget = (a, b) => JSON.stringify(norm(a)) === JSON.stringify(norm(b));
  // The rule's note, paired with the rule (every applied rule has one note, in the same order,
  // and the last note is the "starting points only" reminder; note 05 §4.4–§4.5).
  function pairRules(res) {
    const rules = res.rules || [];
    const notes = res.notes || [];
    const paired = notes.length === rules.length + 1;
    return { items: rules.map((r, i) => ({ rule: r, note: paired ? notes[i] : null })), end: paired ? notes[notes.length - 1] : null, paired };
  }
  const prefixOf = (id) => String(id).split('-')[0];
  // The note's first sentence without its "Potassium: " lead-in (no look-behind: older Safari lacks it).
  function firstSentence(note) {
    const text = String(note || '');
    const m = /[.!?]\s+[A-Z]/.exec(text);
    return (m ? text.slice(0, m.index + 1) : text).replace(/^[A-Z][a-z]+: /, '');
  }
  function safeUrl(url) { return /^https:\/\/[^\s"<>]+$/.test(String(url || '')) ? url : null; }
  function ruleMeta(rule) {
    const url = safeUrl(rule.url);
    const source = url
      ? h('a', { class: 'src-link', href: url, target: '_blank', rel: 'noopener noreferrer' }, `Source: ${rule.source}`, h('span', { class: 'sr-only' }, ' (opens in a new tab)'))
      : h('span', {}, `Source: ${rule.source}`);
    return h('div', { class: 'why-meta' },
      h('p', {}, h('span', { class: 'rule-id' }, `Rule ${rule.id}`), ` · Grade: ${rule.grade}`,
        rule.opinion ? [' ', h('span', { class: 'badge opinion' }, 'Expert opinion'), rule.opinion_note ? h('span', { class: 'opinion-note' }, ` (${rule.opinion_note})`) : null] : null),
      h('p', {}, source));
  }
  function whyBlock(items) {
    return items.map(({ rule, note }) => h('div', { class: 'why-rule' }, note ? h('p', {}, note) : null, ruleMeta(rule)));
  }
  function renderSuggestion(res, saved) {
    const box = clear($('#suggest-notes'));
    const t = res.targets || {};
    const savedTargets = saved.targets || {};
    const derived = res.derived || {};
    const { items, end } = pairRules(res);
    const groups = {};
    for (const it of items) (groups[prefixOf(it.rule.id)] = groups[prefixOf(it.rule.id)] || []).push(it);

    box.append(h('div', { class: 'notes-title' }, `Suggested starting points for ${settingText(saved)}, filled in below and not saved yet.`),
      h('p', {}, 'Discuss them with your care team, change any number, then press Save profile.'));
    // Safety first: a very high potassium result (KDIGO 2024 Table 28), whatever the settings say.
    for (const a of res.alerts || []) box.append(KH.labs ? KH.labs.alertBanner(a) : h('p', { class: 'lab-alert', role: 'alert' }, a.message));
    if (derived.lab_rules_enabled === false) {
      box.append(h('p', { class: 'muted small' }, 'This server does not use lab results to change targets (an admin setting). A very high potassium result is still flagged.'));
    }

    // What saving would change (with the deciding rule's first sentence as the reason).
    const anySaved = Object.values(savedTargets).some((v) => v != null);
    // The suggestion is worked out from the saved profile: without diabetes it names no carbohydrate per meal.
    const mealCarbs = !(state.profile && state.profile.diabetes === 'none');
    if (anySaved) {
      const changes = [];
      for (const [key, label, prefixes] of TARGET_ROWS) {
        const keys = key === 'carbs_g' && mealCarbs ? ['carbs_g', 'carbs_per_meal_g'] : [key];
        for (const k of keys) {
          if (!(k in t) || sameTarget(savedTargets[k], t[k])) continue;
          const decisive = prefixes.flatMap((p) => groups[p] || []).filter((x) => x.note).pop();
          const name = k === 'carbs_per_meal_g' ? 'Carbohydrate per meal' : label;
          const [fromText, toText] = changeText(k, savedTargets[k], t[k]);
          const picked = k === 'protein_g' && res.proteinPick && res.proteinPick !== 'everyday';
          changes.push(h('li', {}, h('b', {}, name), `: ${fromText} → `, h('b', {}, toText),
            decisive && k !== 'carbs_per_meal_g' && !picked ? h('span', { class: 'why-short' }, `Why: ${firstSentence(decisive.note)}`) : null));
        }
      }
      box.append(h('h3', { class: 'suggest-h' }, 'Compared with your saved targets'),
        changes.length ? h('ul', { class: 'suggest-changes' }, changes) : h('p', {}, 'The suggestion is the same as your saved targets.'));
    }

    // How it was worked out, then every target with its rules ("Why this number?").
    const general = GENERAL_GROUPS.flatMap(([p]) => groups[p] || []);
    if (general.length) box.append(h('h3', { class: 'suggest-h' }, 'How the numbers were worked out'), ...whyBlock(general));
    box.append(derivedLine(derived));
    const list = h('div', { class: 'why-list' });
    for (const [key, label, prefixes] of TARGET_ROWS) {
      const its = prefixes.flatMap((p) => groups[p] || []);
      if (!(key in t) && !its.length) continue;
      const value = key === 'carbs_g' && mealCarbs && t.carbs_per_meal_g != null ? `${targetText(key, t[key])}, about ${t.carbs_per_meal_g} g per meal` : targetText(key, t[key]);
      list.append(h('div', { class: 'why-item' },
        h('div', { class: 'why-head' }, h('b', {}, label), h('span', { class: 'why-value' }, value)),
        key === 'protein_g' && derived.protein_choices ? proteinPicker(res, saved) : null,
        its.length ? h('details', { class: 'why' }, h('summary', {}, 'Why this number?', h('span', { class: 'sr-only' }, ` (${label.toLowerCase()})`)), ...whyBlock(its)) : null));
    }
    box.append(h('h3', { class: 'suggest-h' }, anySaved ? 'Each suggested target' : 'Suggested targets'), list);
    const labNotes = groups.L || [];
    if (labNotes.length) box.append(h('h3', { class: 'suggest-h' }, 'About your lab results'), ...whyBlock(labNotes));

    // The inputs that would make it more personal.
    const missing = (res.missing_inputs || []).filter((k) => MISSING[k]);
    if (missing.length) {
      box.append(h('div', { class: 'suggest-missing' },
        h('p', {}, 'For a more personal suggestion, add these, save the profile and suggest again:'),
        h('div', { class: 'missing-btns' }, missing.map((k) => {
          const [words, id] = MISSING[k];
          return h('button', { class: 'link-btn', type: 'button', onclick: () => { const el = document.getElementById(id); revealField(el); el.focus(); } },
            words.charAt(0).toUpperCase() + words.slice(1));
        }))));
    }
    if (end) box.append(h('p', { class: 'suggest-end' }, end));
    // How the numbers are worked out, and which details change them (the handbook, when there is one).
    const how = KH.learn ? [KH.learn.link('pages', 'targets'), KH.learn.link('pages', 'first_setup')].filter(Boolean) : [];
    if (how.length) box.append(h('p', { class: 'notes-learn' }, how.flatMap((a, i) => (i ? [' · ', a] : [a]))));
    box.hidden = false;
  }
  function derivedLine(d) {
    const parts = [];
    if (d.age != null) parts.push(`age ${d.age}`);
    if (d.sex) parts.push(SEX_TEXT[d.sex] || d.sex);
    if (d.reference_weight_kg != null) parts.push(`reference weight ${d.reference_weight_kg} kg (${BASIS_TEXT[d.weight_basis] || d.weight_basis})`);
    if (d.bmi != null) parts.push(`BMI ${d.bmi}`);
    if (d.kcal_per_kg != null) parts.push(`${d.kcal_per_kg} kcal/kg`);
    if (d.activity) parts.push(`activity: ${(KH.targets.ACTIVITY_LABELS || {})[d.activity] || d.activity}`);
    const used = Object.entries(d.labs_used || {}).filter(([, v]) => v);
    const labs = used.length
      ? `Lab results used: ${used.map(([a, v]) => `${KH.kidney.ANALYTES[a].label.toLowerCase()} ${v.value} ${v.unit} (${KH.kidney.displayDate(v.taken_on)})`).join(', ')}.`
      : 'No recent lab results were used.';
    return h('p', { class: 'muted small derived' }, parts.length ? `Worked out for: ${parts.join(', ')}. ` : '', labs);
  }

  // ---------------------------------------------------------------------------
  // Lab results summary (the full view is js/views/labs.js)
  // ---------------------------------------------------------------------------
  let labsSummaryRequest = 0;
  async function loadLabsSummary() {
    const req = ++labsSummaryRequest;
    const box = $('#pf-labs-summary');
    if (!KH.labs) return;
    try {
      const data = await KH.labs.load();
      if (req !== labsSummaryRequest) return;
      clear(box);
      box.append(KH.labs.summary(data));
      const alertBox = clear($('#profile-lab-alert'));
      const alert = KH.labs.currentAlert(data);
      if (alert) alertBox.append(KH.labs.alertBanner(alert, { link: true }));
    } catch (err) {
      if (req !== labsSummaryRequest || err.handled) return;
      clear(box).append(h('p', { class: 'muted small' }, `Lab results could not be loaded: ${err.detail || err.message}`));
    }
  }
  $('#pf-open-labs').addEventListener('click', () => router.show('labs'));
  $('#profile-open-settings').addEventListener('click', () => router.show('settings'));
  // Settings → Care team (design note 25): shown wherever people sign in (without sign-in there is one person).
  $('#profile-open-care').addEventListener('click', () => KH.views.settings.openSection('set-care'));

  // The iPhone app: whether the profile and targets here are the server's, in words, with the one button that fixes it when they are
  // not. They reach the server, and so the web app, only with a token both ways (js/mock/server_account.js).
  const PHONE_ONLY = {
    not_paired: 'Your profile and targets are kept on this iPhone only. They are not sent to the web app. To share them, connect your server with a token for "The iPhone app, both ways".',
    add_only: 'This iPhone sends what you log to your server, but your profile and targets stay on this iPhone. To share them with the web app, make a token for "The iPhone app, both ways" in the web app (Settings, Account, Your data, Phone shortcuts) and scan it in the phone settings. If that choice is missing, ask whoever runs the server to turn it on.',
    old_server: 'Your server is too old to share your profile and targets with this iPhone. They stay on this iPhone until the server is updated.',
    waiting: 'Your profile and targets are not shared with your server yet.',
    offline: 'Your server cannot be reached, so your targets may be out of date.',
    differ: 'Your profile and targets differ on this iPhone and your server. Your server\'s are shown until you choose.',
  };
  async function renderPhoneOnly() {
    const box = $('#profile-phone-only');
    if (!box) return;
    const M = KH.mock || {};
    if (!KH.flags.DEVICE || !M.serverApi || (M.instance && M.instance._sample === true)) { box.hidden = true; return; }
    let k = null;
    try { k = await M.serverApi.check(); } catch (e) { k = null; }
    const st = k ? k.state : null;
    const P = M.serverAccount ? M.serverAccount.status() : {};
    const when = P.profileAt ? dateText(DATE_TIME, new Date(P.profileAt)) : null;
    const syncNow = () => h('button', { class: 'btn secondary', type: 'button', id: 'profile-sync-now', onclick: () => KH.pullSync.go() }, 'Sync now');
    let text = null, button = null;
    if (st === 'not_paired' || st === 'add_only' || st === 'old_server') text = PHONE_ONLY[st];
    else if (P.card) {
      text = PHONE_ONLY.differ;
      button = h('button', { class: 'btn primary', type: 'button', id: 'profile-choose', onclick: () => KH.serverReview.open() }, 'Choose which to keep');
    } else if (st === 'offline' || st === 'error') {
      if (when) { text = `${PHONE_ONLY.offline} They are from ${when}.`; button = syncNow(); }
    } else if (st === 'both' && !P.active) {
      const ask = M.serverChanges && M.serverChanges.status().ask;
      text = ask ? `${PHONE_ONLY.waiting} This iPhone is paired with another server or account.` : PHONE_ONLY.waiting;
      button = ask ? h('button', { class: 'btn primary', type: 'button', onclick: () => KH.serverReview.open() }, 'Choose what to do') : syncNow();
    } else if (st === 'both' && P.failed === 'profile') {
      text = `Your profile and targets did not sync. ${P.message || ''}${when ? ` The ones here are from ${when}.` : ''}`;
      button = syncNow();
    }
    clear(box);
    box.classList.toggle('synced', !text && !!when);
    if (!text && st === 'both' && when) text = `Same as on your server, checked ${when}.`;
    box.hidden = !text;
    if (!text) return;
    box.append(h('p', {}, text));
    let handler = null;
    try { handler = window.webkit.messageHandlers.phone; } catch (e) { handler = null; }
    if (button) box.append(button);
    else if (handler && (st === 'not_paired' || st === 'add_only')) {
      box.append(h('button', { class: 'btn secondary', type: 'button', id: 'profile-phone-settings', onclick: () => handler.postMessage('settings') }, 'Open phone settings'));
    }
  }
  if (KH.flags.DEVICE && KH.mock && KH.mock.serverAccount) {
    KH.mock.serverAccount.subscribe(() => { if (state.view === 'profile') renderPhoneOnly().catch(() => {}); });
  }

  // ---------------------------------------------------------------------------
  // Fill in from Apple Health (the iPhone app; js/views/health_profile.js). Shows what Health has, then fills the boxes on
  // "Fill these in". Nothing is saved until Save profile. On dialysis the weight box is the dry weight, so Health's is not offered.
  // ---------------------------------------------------------------------------
  let healthTurn = 0;
  async function showHealthFill() {
    const box = $('#pf-health-fill');
    if (!box || !KH.healthProfile) return;
    box.hidden = !(await KH.healthProfile.available());
  }
  async function readHealth() {
    const turn = ++healthTurn;
    const found = $('#pf-health-found');
    const status = $('#pf-health-status');
    clear(found); found.hidden = true;
    status.textContent = 'Reading Apple Health…';
    const got = await KH.healthProfile.read();
    if (turn !== healthTurn) return;
    if (got.error) { status.textContent = got.error; return; }
    const withWeight = $('#pf-dialysis').value === 'none';
    const lines = KH.healthProfile.lines(got.found, { heightUnit, weightUnit, withWeight });
    if (!lines.length) { status.textContent = KH.healthProfile.NOTHING; return; }
    status.textContent = '';
    const use = h('button', { class: 'btn primary', type: 'button', id: 'pf-health-use' }, 'Fill these in');
    const no = h('button', { class: 'btn secondary', type: 'button' }, 'Not now');
    use.addEventListener('click', () => {
      const f = got.found;
      if (f.birth_month) $('#pf-birth-month').value = f.birth_month;
      if (f.sex) $('#pf-sex').value = f.sex;
      if (f.height_cm != null) fillHeight(f.height_cm);
      if (withWeight && f.weight_kg != null) fillWeight('#pf-weight', f.weight_kg);
      setUnsaved(true);
      clear(found); found.hidden = true;
      status.textContent = 'Filled in. Check them, then press Save profile.';
    });
    no.addEventListener('click', () => { clear(found); found.hidden = true; status.textContent = ''; $('#pf-health-read').focus(); });
    found.append(h('p', {}, 'Apple Health has:'), h('ul', {}, ...lines.map((t) => h('li', {}, t))), h('div', { class: 'row' }, use, no));
    found.hidden = false;
    use.focus();
  }
  const healthBtn = $('#pf-health-read');
  if (healthBtn) healthBtn.addEventListener('click', () => { readHealth().catch(toastError); });

  router.register('profile', () => {
    showHealthFill().catch(() => {});
    renderPhoneOnly().catch(() => {});
    $('#profile-care').hidden = ((state.authStatus || {}).auth_mode || 'local') === 'none' || !!KH.flags.DEVICE;
    if (KH.flags.DEVICE) { // the iPhone app: only while it is paired with a server, where the Care team lives (js/mock/server_care.js)
      KH.request('GET', '/api/device/care-team').then((got) => { $('#profile-care').hidden = !(got && got.paired); }).catch(() => {});
    }
    loadBodyHints();
    loadHeightUnit();
    loadWeightUnit();
    KH.loadProfile().then(() => {
      if (!unsaved) renderProfile(); // changes that are not saved yet stay in the form
      else { renderTargetsReview(); renderTargetsStale(); } // but a new lab result still offers its review
      // "Review suggested targets" in the Labs view: suggest once the saved profile is in the form.
      if (state.profileAutoSuggest) { state.profileAutoSuggest = false; suggestTargetsIntoForm({ from: '#btn-suggest' }); }
    }).catch(toastError);
    loadLabsSummary();
  });
  KH.views.profile = { takeFresh, offerEarlier, setHeightUnit, setWeightUnit, renderProfile, fillTargets, readTargets, suggestTargetsIntoForm, targetText, sameTarget, renderTargetsReview, refusalFor };
})();
