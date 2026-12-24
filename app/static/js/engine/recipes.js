/* Kidney Diet Log — recipe book rules (twin of app/recipes.py, design note 53 step 8).

   Which saved meals are recipes, how tags are tidied, the timers a step names ("Bake 20 to 25 minutes" is one 25-minute
   timer), grams for another number of servings, and whether the pantry holds what a recipe needs.
   Parity: tests/data/recipe_vectors.json (node tests/js/run_vectors.mjs). */
(() => {
  'use strict';
  const KH = (window.KH = window.KH || {});

  const LIMITS = { tags: 12, tag: 24, timers: 6, timerS: 48 * 3600, servings: 100, history: 10 };

  const isRecipe = (servingsMade, steps) => (servingsMade != null && servingsMade !== 1) || !!(steps && steps.length);

  function cleanTags(tags) {
    const out = [];
    for (const raw of tags || []) {
      if (typeof raw !== 'string') continue;
      // eslint-disable-next-line no-control-regex
      const tag = raw.replace(/[\u0000-\u001f\u007f-\u009f]/g, '').split(/\s+/).filter(Boolean).join(' ').toLowerCase().slice(0, LIMITS.tag).trim();
      if (tag && !out.includes(tag)) out.push(tag);
      if (out.length >= LIMITS.tags) break;
    }
    return out;
  }

  const WORDS = { a: 1, an: 1, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, ten: 10, fifteen: 15, twenty: 20, thirty: 30,
    'half an': 0.5, 'half a': 0.5 };
  const FRACTIONS = { '½': 0.5, '¼': 0.25, '¾': 0.75, '⅓': 1 / 3, '⅔': 2 / 3 };
  const NUM = '(?:[0-9]+(?:\\.[0-9]+)?(?: +[0-9]+/[0-9]+)?|[0-9]+/[0-9]+|[0-9]* ?[½¼¾⅓⅔]|half an|half a|an|a|one|two|three|four|five|six|ten'
    + '|fifteen|twenty|thirty)';
  const UNIT = { h: 3600, hr: 3600, hrs: 3600, hour: 3600, hours: 3600, m: 60, min: 60, mins: 60, minute: 60, minutes: 60,
    sec: 1, secs: 1, second: 1, seconds: 1 };
  const TIME = new RegExp(`(?<![A-Za-z0-9])(${NUM})(?: *(?:-|–|to) *(${NUM}))? *(hours|hour|hrs|hr|h|minutes|minute|mins|min|m|seconds|second`
    + '|secs|sec)(?![A-Za-z0-9])', 'gi');
  const JOIN = /^ *(?:and +)?$/i;

  function numberOf(text) {
    const t = text.toLowerCase().split(/\s+/).filter(Boolean).join(' ');
    if (Object.prototype.hasOwnProperty.call(WORDS, t)) return WORDS[t];
    let total = 0;
    for (const part of t.replace(/([½¼¾⅓⅔])/g, ' $1').split(/\s+/).filter(Boolean)) {
      if (part.length > 12) return null; // no recipe names a number this long
      if (FRACTIONS[part] != null) total += FRACTIONS[part];
      else if (part.includes('/')) {
        const [top, bottom] = part.split('/');
        if (!/^[0-9]+$/.test(top) || !/^[0-9]+$/.test(bottom) || Number(bottom) === 0) return null;
        total += Number(top) / Number(bottom);
      } else {
        if (!/^[0-9]+(\.[0-9]+)?$/.test(part)) return null;
        total += Number(part);
      }
    }
    return total;
  }

  function timersIn(step) {
    const text = step || '';
    const out = [];
    let lastEnd = -1;
    for (const m of text.matchAll(TIME)) {
      const low = numberOf(m[1]);
      const high = m[2] ? numberOf(m[2]) : null;
      const vals = [low, high].filter((x) => x != null);
      const value = vals.length ? Math.max(...vals) : null;
      const unit = UNIT[m[3].toLowerCase()];
      if (value == null || value <= 0) continue;
      const seconds = Math.floor(value * unit + 0.5);
      const prev = out[out.length - 1];
      if (prev && JOIN.test(text.slice(lastEnd, m.index)) && unit < prev.unit) {
        prev.seconds += seconds;
        prev.label = text.slice(prev.start, m.index + m[0].length);
        prev.unit = unit;
      } else {
        out.push({ seconds, label: m[0], start: m.index, unit });
      }
      lastEnd = m.index + m[0].length;
    }
    return out.slice(0, LIMITS.timers).map((t) => ({ seconds: Math.min(t.seconds, LIMITS.timerS), label: t.label.split(/\s+/).filter(Boolean).join(' ') }));
  }

  function scaled(grams, servingsMade, servings) {
    if (grams == null) return null;
    return Math.floor((grams * servings) / (servingsMade || 1) * 10 + 0.5) / 10;
  }
  function pantryStatus(needG, haveG, present) {
    if (needG != null && haveG != null && haveG >= needG - 0.05) return 'have';
    return present ? 'some' : 'missing';
  }
  function toBuy(needG, haveG) {
    if (needG == null) return null;
    const left = needG - (haveG || 0);
    return left > 0.05 ? Math.floor(left + 0.5) : null;
  }
  function matches(summary, names, q) {
    const hay = [summary.name, ...summary.tags, ...names].join(' ').toLowerCase();
    return q.toLowerCase().split(/\s+/).filter(Boolean).every((w) => hay.includes(w));
  }
  // A running timer as a clock: "1:30:00", "25:00", "0:45".
  function clock(seconds) {
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const s = seconds % 60;
    return h ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}` : `${m}:${String(s).padStart(2, '0')}`;
  }

  // Which of a recipe's foods a step uses, for cook mode: a food counts when the step names a main word of it. "Rice, white,
  // long-grain, cooked" is found by "rice"; "Black beans" by "black" or "beans" (or "bean"). Words under 3 letters and cooking words
  // are skipped. Screen only (the server does not need it). Indexes into `names`, in their order.
  const SKIP = new Set(['and', 'with', 'raw', 'cooked', 'boiled', 'fresh', 'frozen', 'canned', 'dried', 'whole', 'large', 'small',
    'medium', 'white', 'plain', 'unsalted', 'salted', 'chopped', 'sliced', 'the', 'for', 'from', 'without', 'skinless', 'boneless']);
  function wordsOf(text) { return String(text || '').toLowerCase().match(/[a-z]+/g) || []; }
  function stepFoods(step, names) {
    const said = new Set();
    for (const w of wordsOf(step)) { said.add(w); if (w.endsWith('es')) said.add(w.slice(0, -2)); if (w.endsWith('s')) said.add(w.slice(0, -1)); }
    const out = [];
    names.forEach((name, i) => {
      const main = String(name || '').split(',')[0];
      const keys = wordsOf(main).filter((w) => w.length >= 3 && !SKIP.has(w));
      if (keys.some((w) => said.has(w) || said.has(w.replace(/e?s$/, '')))) out.push(i);
    });
    return out;
  }

  // Text the person types (design note 55, schema step 57; twin of clean_line, clean_notes and clean_lines in app/recipes.py).
  const SECTION_MAX = 40;
  const LINE_NOTE_MAX = 80;
  const NOTES_MAX = 2000;
  const noControls = (text, keepNewlines = false) => [...text].filter((ch) => {
    const c = ch.codePointAt(0);
    return (keepNewlines && ch === '\n') || !(c < 32 || (c >= 127 && c <= 159));
  }).join('');
  // Python's str.split() with no argument: runs of whitespace, ends dropped.
  const pySplit = (t) => t.split(/[\t\n\v\f\r \u001c-\u001f\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+/u).filter(Boolean);
  function cleanLine(value, limit) {
    if (typeof value !== 'string') return '';
    return [...pySplit(noControls(value.replace(/[\t\n\r]/g, ' '))).join(' ')].slice(0, limit).join('').trim();
  }
  function cleanNotes(value) {
    if (typeof value !== 'string') return '';
    const text = noControls(value.replace(/\r\n/g, '\n').replace(/\r/g, '\n'), true);
    const joined = text.split('\n').map((line) => pySplit(line).join(' ')).join('\n').replace(/\n{3,}/g, '\n\n').trim();
    return [...joined].slice(0, NOTES_MAX).join('').trim();
  }
  function cleanLines(lines, count) {
    const out = (Array.isArray(lines) ? lines : []).slice(0, count).map((raw) => {
      const r = raw && typeof raw === 'object' && !Array.isArray(raw) ? raw : {};
      return { section: cleanLine(r.section, SECTION_MAX), note: cleanLine(r.note, LINE_NOTE_MAX) };
    });
    while (out.length < count) out.push({ section: '', note: '' });
    return out;
  }

  // Weighing one food in cook mode (screen only, no server twin): how the steady weight on the scale compares with what the
  // recipe asks for. Close enough is within WEIGH_CLOSE_G or WEIGH_CLOSE_SHARE of the amount, whichever is larger, so 5 g of salt
  // must land within 1 g and 400 g of rice within 12 g. A kitchen tolerance, not a health number.
  //   weighed(target, grams) → { state: 'empty' | 'adding' | 'done' | 'over', left, over, share }
  const WEIGH_CLOSE_G = 1;
  const WEIGH_CLOSE_SHARE = 0.03;
  const r1 = (x) => Math.round(x * 10) / 10;
  function weighed(target, grams) {
    if (!(target > 0)) return { state: 'empty', left: 0, over: 0, share: 0 };
    if (!Number.isFinite(grams) || grams < 0.5) return { state: 'empty', left: r1(target), over: 0, share: 0 };
    const band = Math.max(WEIGH_CLOSE_G, target * WEIGH_CLOSE_SHARE);
    const diff = grams - target;
    if (Math.abs(diff) <= band) return { state: 'done', left: 0, over: 0, share: 1 };
    if (diff > 0) return { state: 'over', left: 0, over: r1(diff), share: 1 };
    return { state: 'adding', left: r1(-diff), over: 0, share: Math.min(1, grams / target) };
  }

  KH.recipeRules = { LIMITS, isRecipe, cleanTags, numberOf, timersIn, scaled, pantryStatus, toBuy, matches, clock, stepFoods, weighed,
    WEIGH_CLOSE_G, WEIGH_CLOSE_SHARE, cleanLine, cleanNotes, cleanLines, SECTION_MAX, LINE_NOTE_MAX, NOTES_MAX };
})();
