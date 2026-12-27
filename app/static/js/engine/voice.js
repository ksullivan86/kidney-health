/* Kidney Diet Log — what a person says to Siri, turned into foods, amounts and numbers (design note 67).

   Pure text work, with no AI and no network. js/mock/voice.js uses it on the log. tests/js/voice.test.mjs pins it.
   * digits: "two and a half cups" → "2.5 cups". Siri writes some numbers as words.
   * heard: takes off what is not food ("I had", "in Kidney Health") and reads the meal ("for lunch").
   * parts: "eggs, toast and coffee" → three foods. The caller first asks whether the whole is one food ("mac and cheese").
   * portion: the food words, the amount, the measure, and whether the number was only "a" or "an".
   * weight and pressure: "82.4 kilos", "120 over 80".
   Exposes KH.voiceText. Needs askfood.js. */
(() => {
  'use strict';
  const root = typeof window !== 'undefined' ? window : globalThis;
  const KH = root.KH || (root.KH = {});
  const F = KH.askFood;

  const ONES = { zero: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12,
    thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18, nineteen: 19 };
  const TENS = { twenty: 20, thirty: 30, forty: 40, fifty: 50, sixty: 60, seventy: 70, eighty: 80, ninety: 90 };
  const ONE = Object.keys(ONES).join('|');
  const TEN = Object.keys(TENS).join('|');
  const NUM = String.raw`\d+(?:\.\d+)?`;
  const glyphs = { '½': '1/2', '¼': '1/4', '¾': '3/4', '⅓': '1/3', '⅔': '2/3', '⅛': '1/8' };
  const show = (n) => String(Math.round(n * 1000) / 1000);

  function digits(text) {
    let t = ` ${String(text == null ? '' : text).toLowerCase().replace(/[’‘]/g, "'").replace(/[½¼¾⅓⅔⅛]/g, (g) => ` ${glyphs[g]}`)} `;
    t = t.replace(/(\d),(?=\d{3}\b)/g, '$1').replace(/\s+/g, ' ');
    // "one twenty over eighty" is 120 over 80; "one eighty one" is 181
    t = t.replace(new RegExp(String.raw`\b(one|two|three) (${TEN})(?:[ -](${ONE}))?\b`, 'g'), (m, h, a, b) => (b && ONES[b] > 9 ? m : String(ONES[h] * 100 + TENS[a] + (b ? ONES[b] : 0))));
    t = t.replace(new RegExp(String.raw`\b(${TEN})(?:[ -](${ONE}))?\b`, 'g'), (m, a, b) => String(TENS[a] + (b && ONES[b] < 10 ? ONES[b] : 0)) + (b && ONES[b] >= 10 ? ` ${b}` : ''));
    t = t.replace(new RegExp(String.raw`\b(${ONE})\b`, 'g'), (m) => String(ONES[m]));
    t = t.replace(new RegExp(String.raw`\b(?:(\d+)|an?) hundred(?: (?:and )?(\d{1,2})\b)?`, 'g'), (m, a, b) => String(Number(a || 1) * 100 + Number(b || 0)));
    t = t.replace(/\b(\d+) percent\b/g, '$1%');
    t = t.replace(/\b(\d+) point (\d+)\b/g, '$1.$2');
    t = t.replace(/\ba couple(?: of)?\b/g, '2').replace(/\b(?:half a|a half) dozen\b/g, '6').replace(/\b(\d+) dozen\b/g, (m, n) => String(12 * n)).replace(/\ba dozen\b/g, '12');
    t = t.replace(/\b(\d+) and (?:a |1 )?(half|quarter)\b/g, (m, n, f) => show(Number(n) + (f === 'half' ? 0.5 : 0.25)));
    t = t.replace(/\b(?:3|three) quarters(?: of)?(?: an?)?\b/g, '0.75');
    t = t.replace(/\b(?:(?:an? |1 )?half(?: of)?(?: an?)?)\b(?=\s+[a-z])(?! and half)/g, '0.5').replace(/\b(?:a |1 )quarter(?: of)?(?: an?)?\b|\bquarter (?=cup|teaspoon|pound)/g, '0.25 ');
    return t.replace(/\s+/g, ' ').trim();
  }

  const MEAL = String.raw`(breakfast|lunch|dinner|supper|an? snack|snack)`;
  const mealKey = (w) => (w == null ? null : /snack/.test(w) ? 'snack' : w === 'supper' ? 'dinner' : w);
  const escape = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  // "4 glucose tablets for a low", "juice to treat my low blood sugar", "I was low and had juice". Never "low fat milk" or "low sodium soup".
  const LOW = String.raw`low(?: (?:blood (?:sugar|glucose)|treatment))?|hypo(?:glyc\w+)?`;
  const LOW_TAIL = new RegExp(String.raw`,? (?:(?:for|to treat|to fix|treating|because of|as)(?: an?| my| the| this)? (?:${LOW})|(?:because|when|while|since) (?:i was|i'm|i am|i went) (?:${LOW}))(?: now| today)?$`);
  const LOW_HEAD = new RegExp(String.raw`^(?:(?:i am|i'm|i was|i went|i had an?) (?:${LOW})|(?:for|to treat)(?: an?| my| the| this)? (?:${LOW})),? (?:(?:so|and) )?`);
  // { text, meal, special, low }: low is true when the food treated a low. special is { kind: 'usual' | 'planned', meal } for "my usual breakfast" and "my planned lunch".
  function heard(said, appName = '') {
    let t = digits(said).replace(/[.!?]+$/, '');
    if (appName) t = t.replace(new RegExp(String.raw`(?:^| )(?:in|to|with|into) (?:my )?${escape(appName.toLowerCase())}(?: app)?$`), '').trim();
    t = t.replace(/^(?:please |hey |um+ |uh+ |ok(?:ay)? )+/, '');
    let low = LOW_HEAD.test(t);
    if (low) t = t.replace(LOW_HEAD, '').replace(/^(?:had|ate|drank|took) /, '');
    t = t.replace(/^(?:can you |could you )?(?:(?:i|we)(?:'ve| have)? (?:just )?(?:had|ate|eaten|drank|drunk|took|taken|have)|just had|log(?: that i (?:had|ate|drank|took))?|add|it was) /, '');
    if (LOW_TAIL.test(t)) { low = true; t = t.replace(LOW_TAIL, ''); }
    const special = new RegExp(String.raw`^(?:my |the )?(usual|regular|planned)(?: ${MEAL})?(?: again)?$`).exec(t);
    if (special) return { text: t, meal: mealKey(special[2]), special: { kind: special[1] === 'planned' ? 'planned' : 'usual', meal: mealKey(special[2]) }, low };
    let meal = null;
    const tail = new RegExp(String.raw`,? (?:for|as|at|with|to)(?: my)? ${MEAL}(?: today)?$`).exec(t);
    if (tail) { meal = mealKey(tail[1]); t = t.slice(0, tail.index); }
    const head = !tail && new RegExp(String.raw`^for ${MEAL},?(?: i (?:had|ate))? `).exec(t);
    if (head) { meal = mealKey(head[1]); t = t.slice(head[0].length); }
    if (LOW_TAIL.test(t)) { low = true; t = t.replace(LOW_TAIL, ''); } // "juice for a low at lunch"
    return { text: t.replace(/ today$/, '').trim(), meal, special: null, low };
  }

  const parts = (text) => String(text).split(/\s*(?:,|;|&|\+|\band\b|\bplus\b|\bwith\b)\s*/).map((p) => p.trim()).filter(Boolean);

  // "Ham and cheese sandwich" is one thing to eat, also when no food in the app has all its words.
  const oneDish = (text) => /\b(?:sandwich|sub|wrap|omelette?|burrito|quesadilla)(?:e?s)?$/.test(text) && !/,|\band (?:an?|\d)/.test(text);
  // { food, amount, unit, article }. "a banana" is one banana, but "a" is not a number the person chose: `article` says so.
  function portion(text) {
    let t = String(text).replace(/^(?:some|the|my) /, '').trim();
    t = t.replace(/^(?:an? |\d+ )?(?:handfuls?|plates?|bits?|little)(?: bit)? of (?=[a-z])/, (m) => (/^\d/.test(m) ? m : '')); // no measure: ask or use the last amount
    const article = /^an? /.test(t);
    const metric = new RegExp(String.raw`^(${NUM}|\d+ \d+/\d+|\d+/\d+|an?) ?(pounds?|lbs?|kg|kilos?|kilograms?|ml|milliliters?|millilitres?|liters?|litres?) (?:of )?(.+)$`).exec(t);
    if (metric) return { food: metric[3], amount: /^a/.test(metric[1]) ? 1 : F.parseQuantity(metric[1]), unit: metric[2], article: false };
    let [food, amount, unit] = F.splitAmount(t);
    food = String(food || '').replace(/^(?:of|an?|some|the) /, '').trim();
    return { food, amount, unit: unit || null, article: article && !unit };
  }
  // Only an amount, as the answer to "How much?": "2 cups", "150 grams", "3".
  function amountOnly(text) {
    const m = new RegExp(String.raw`^(?:about |around |just )?(${NUM}|\d+/\d+)?\s*(?:an? )?([a-z][a-z. ]*?)?(?: of (?:it|them))?$`).exec(digits(text).replace(/[.!?]+$/, ''));
    if (!m || (!m[1] && !m[2])) return null;
    const amount = m[1] ? F.parseQuantity(m[1]) : 1;
    return amount > 0 ? { amount, unit: m[2] && !/^(?:of them|servings?)$/.test(m[2]) ? m[2] : null } : null;
  }

  // Kilograms from "82.4 kilos" or "181 pounds"; a bare number is in the person's own unit. null when it is not a weight.
  function weight(text, unit) {
    const t = digits(text);
    const m = new RegExp(String.raw`(?:^| )(${NUM})\s*(kg|kgs|kilos?|kilograms?|lbs?|pounds?)?(?: and (${NUM}) (?:oz|ounces?))?[.!]?$`).exec(t);
    if (!m || (t.match(/\d+(?:\.\d+)?/g) || []).length > (m[3] ? 2 : 1)) return null;
    const lb = m[2] ? /^(?:lb|pound)/.test(m[2]) : unit === 'lb';
    if (m[3] && !lb) return null;
    const n = Number(m[1]) + (m[3] ? Number(m[3]) / 16 : 0);
    return { kg: lb ? KH.bodyRules.lbToKg(n) : KH.bodyRules.roundKg(n), said: n, unit: lb ? 'lb' : 'kg' };
  }
  // "120 over 80", "120/80", "120 80, pulse 64" → { systolic, diastolic, pulse }.
  function pressure(text) {
    const t = digits(text).replace(/[.!]+$/, '');
    const m = /(?:^| )(\d{2,3})\s*(?:over|\/|,|by|and| )\s*(\d{2,3})(?:[, ]+(?:and )?(?:(?:with )?(?:an? )?(?:pulse|heart rate)(?: of| is| was)?)? ?(\d{2,3}))?$/.exec(t);
    return m ? { systolic: Number(m[1]), diastolic: Number(m[2]), pulse: m[3] ? Number(m[3]) : null } : null;
  }

  KH.voiceText = { digits, heard, parts, oneDish, portion, amountOnly, weight, pressure };
})();
