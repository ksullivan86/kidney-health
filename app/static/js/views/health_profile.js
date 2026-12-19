/* Kidney Diet Log — "Fill in from Apple Health" (owner, 2026-12-19: "for a lot of the profile data can't that be gotten from Apple
   Health? DOB, height, weight"). The iPhone app only: it reads the birth month, sex, latest height and latest weight once, when the
   person taps (ios/KidneyHealth/HealthSource.swift HealthProfile; nothing is kept there). Profile (js/views/profile.js) and the
   setup's About you (js/views/welcome.js) show what came back and fill the boxes only when the person says so; Save saves it. */
(() => {
  'use strict';
  const KH = window.KH;
  const device = () => (KH.flags && KH.flags.DEVICE && KH.mock && KH.mock.device ? KH.mock.device : null);

  // Whether this iPhone has Apple Health to read. False in a browser and in the demo.
  async function available() {
    const d = device();
    if (!d) return false;
    try { const s = await d.lookup({ kind: 'services' }); return !!(s && s.healthProfile); } catch (e) { return false; }
  }

  const MONTH = /^\d{4}-(0[1-9]|1[0-2])$/;
  // What the app answered, checked: only values the profile can take, in its ranges (app/models.py ProfileUpdate).
  function clean(answer) {
    if (!answer || answer.ok !== true) return null;
    const out = {};
    if (typeof answer.birth_month === 'string' && MONTH.test(answer.birth_month)) out.birth_month = answer.birth_month;
    if (answer.sex === 'female' || answer.sex === 'male') out.sex = answer.sex;
    const cm = Number(answer.height_cm);
    if (answer.height_cm != null && cm >= 100 && cm <= 250) out.height_cm = Math.round(cm * 10) / 10;
    const kg = Number(answer.weight_kg);
    if (answer.weight_kg != null && kg >= 20 && kg <= 300) {
      out.weight_kg = Math.round(kg * 100) / 100;
      if (typeof answer.weight_date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(answer.weight_date)) out.weight_date = answer.weight_date;
    }
    return out;
  }

  // { found } with what Health has (maybe nothing), or { error } in plain words.
  async function read() {
    const d = device();
    if (!d) return { error: 'Apple Health is only in the iPhone app.' };
    let answer;
    try { answer = await d.lookup({ kind: 'healthProfile' }); } catch (e) { return { error: 'Apple Health could not be read. Try again.' }; }
    if (answer && answer.error) return { error: answer.message || 'Apple Health could not be read.' };
    return { found: clean(answer) || {} };
  }

  // One line per value, in the person's units: ["Birth month: 1971-03", "Sex: female", "Height: 5 ft 10 in", "Weight: 154.3 lb (Dec 18)"].
  function lines(found, { heightUnit = 'ft_in', weightUnit = 'lb', withWeight = true } = {}) {
    const out = [];
    if (found.birth_month) out.push(`Birth month: ${found.birth_month}`);
    if (found.sex) out.push(`Sex: ${found.sex}`);
    if (found.height_cm != null) out.push(`Height: ${KH.bodyRules.formatHeight(found.height_cm, heightUnit)}`);
    if (withWeight && found.weight_kg != null) {
      const when = found.weight_date && KH.util && KH.util.fmtMonthDay ? ` (${KH.util.fmtMonthDay(found.weight_date)})` : '';
      out.push(`Weight: ${KH.bodyRules.weightBoxText(found.weight_kg, weightUnit)} ${weightUnit}${when}`);
    }
    return out;
  }

  const NOTHING = 'Apple Health has none of these, or the app may not read them. You can allow it in the Health app under Sharing → Apps.';

  KH.healthProfile = { available, read, clean, lines, NOTHING };
})();
