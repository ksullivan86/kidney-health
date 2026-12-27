/* Kidney Diet Log — an ingredient line → the food recipes mean by it, and what the line weighs: the browser twin of
   app/recipe_import/kitchen.py, which says how it works. The words and weights are KH.recipeFoods (js/engine/recipe_foods.js,
   made by scripts/build_food_db.py). Pure: no DOM, no I/O. Tests: tests/data/recipe_kitchen_vectors.json through
   `node tests/js/run_vectors.mjs`, which check the word list too.

   Exposes KH.recipeKitchen = { readLine, lineServings, sameFood, PLAIN }. */
(() => {
  'use strict';
  const root = typeof window !== 'undefined' ? window : globalThis;
  const KH = root.KH || (root.KH = {});
  const P = KH.recipeImport;
  const { MASS_G, VOLUME_ML: ML, COUNT_UNITS, wordsOf } = P;
  const T = KH.recipeFoods;
  const has = (obj, k) => k != null && Object.prototype.hasOwnProperty.call(obj, k);

  // ---- twins of the constants in kitchen.py ----
  const PLAIN = new Set(('about above additional any approx approximately arthur as at baby back bag bashed beaten below best big bite block bob bone boneless bottle '
    + 'bottom bought box brewed broken bruised brushing bulb bunch c cage can canned caught certified chilled chopped chunk chunky cleaned clove cm '
    + 'co coarse coarsely cold container cook cooked cooking cool cored couple cracked crown crumbled crushed crystal cube cubed cup cut dash day '
    + 'defrosted deseeded desired deveined diamond dice diced divided dollop drained drizzle drizzling dusting each ear egg end equal everyday '
    + 'extra farm fashioned favorite favourite fed few fillet fine finely firm firmly flat floret for free fresh freshly frozen frying g gallon '
    + 'garnish generous generously glug goldn good gourmet gram grass grated greasing ground half halved handful happy head heaped heaping high '
    + 'homemade hot hulled husked i if in inch intact into item jar jarred joe juiced julienned jumbo just kg kikkoman kind king kirkland knob '
    + 'large lb leaf leftover level lifeway light lightly like little long loosely lovely maldon mashed mccormick medium melted mill minced mini ml '
    + 'more morton my natural naturally nature needed new nice note old on only optional or organic ounce our oz package packed packet part pasture '
    + 'patted peeled picked piece pinch pint pitted plain plump plus portion pound premium prepared punnet pure quality quart quarter quartered '
    + 'raised range rasher raw real recipe refrigerated regular removed required rib ribbon rinsed ripe roasted room roughly salted scant scoop '
    + 'scrubbed see seeded separated serve serving several shaved shelled shredded shucked sifted simply simplynature size sized skin skinless '
    + 'slice sliced small smashed snipped soft softened some splash sprig sprinkle sprinkling square squeezed stalk stem stemmed stick store strip '
    + 'style such sustainable t tablespoon tail taste tb tbs tbsp teaspoon temp temperature tender thawed thick thickly thin thinly third thumb tin '
    + 'tinned tiny to toasted top torn trader trimmed tsp type uncooked unit unpeeled unsalted use used variety very warm washed we wedge well '
    + 'whole wild wiped with without x you young your zested').split(' '));
  const CHANGES = new Set(('canned cooked dried dry light').split(' '));
  const CUT = /\bor\b|\/|\bsuch as\b|\blike\b|\bplus\b|\bfor\b|\bto\b|\bas needed\b|\bif\b|\bfrom\b|\babout\b|\bpreferably\b|\bat room\b|\buntil\b|(?<!-)\bcut (?:in|into|to|crosswise|lengthwise|on)\b|\bmixed with\b|\bbeaten with\b|\bwhisked with\b|\bi use\b|\bi used\b|\s-\s|\s–\s|;|:|\*|\+|\||\[/i;
  const SWAP = /^(?:the )?(?:(?:finely )?grated |fresh(?:ly)? (?:squeezed )?)?(juice|zest|rind|peel)(?: and (juice|zest))?\s*(?:\([^()]*\))?\s*(?:of|from)\s+(.*)$/i;
  const CANNED = /\b(?:cans?|canned|tins?|tinned)\b/i;
  const JUICED = /\bjuice/i;
  const ZEST = /\bzest/i;
  const NOTE_KIND = /\b(cooked|dried|frozen|hard[- ]boiled)\b/i;
  const NOT_KIND = /\b(?:uncooked|un-cooked|not cooked|pre-cooked|pat(?:ted)? dried)\b/i;
  const BONES = /\bbone[- ]?in\b|\bon the bone\b/i;
  const WHOLE_BIRD = /\b(?:whole|rotisserie|roaster|barbecued)\s+(?:\w+\s+)?(?:chickens?|turkeys?|ducks?)\b(?!\s+(?:breast|thigh|leg|wing|drum))/i;
  const PAREN = /\(([^()]*)\)/;
  const ABOUT = /^(?:about|approx(?:imately|\.)?|around|roughly|~|each about|total|weighing)\s*/i;
  const PLUS = /^(?:plus|\+|and|&)\s+/i;
  const UP_TO_YOU = /\b(?:for|to) (?:serv|garnish|top|dust|greas|brush|fry|sprinkl|drizzl|roll|decorat|finish|coat|taste|deep|shallow|the pan)|\boptional|\bas (?:needed|required|desired)|\bif (?:needed|desired)|\bgarnish|\btoppings?\b|\bdesired\b|\bof (?:your )?choice/i;
  const TWO_FOODS = /^[0-9./ ]+(?:[a-z.]+ )?each\b/i;
  const NOT_FOOD = /\b(?:food colou?ring|skewers?|toothpicks?|parchment|baking paper|aluminum foil|foil|kitchen twine|twine|cupcake liners?|thermometer|piping bag|baking dish|roasting pan|slow cooker|instant pot|ice cubes?|popsicle sticks?|edible flowers?)\b/i;
  const CITRUS = ['lemon', 'lime', 'orange'];
  const SIZES = [['extra large', 'extra large'], ['extra-large', 'extra large'], ['jumbo', 'jumbo'], ['large', 'large'], ['medium', 'medium'], ['small', 'small'], ['big', 'large']];
  const COUNTS = new Set(('bag ball bar batch block bottle bouquet bowl box brick bulb bunch can carton chunk clove cm cob container cube dollop drizzle drop ear envelope filet '
    + 'fillet floret glug half handful head inch jar knob leaf link loaf log pack package packet pat piece pkg pkt punnet rack rasher recipe rib ring round '
    + 'sachet scoop sheet shot sleeve slice spear splash sprig square stalk stick strip thumb tin tub tube wedge wheel').split(' '));
  const SAME_COUNT = {'tin': 'can', 'packet': 'package', 'pkg': 'package', 'pkt': 'package', 'sachet': 'package', 'pack': 'package', 'rasher': 'slice', 'filet': 'fillet'};
  const ONE_OF = new Set(('bulb cob ear fillet head link rib sheet stalk').split(' '));
  const CUP_WORDS = [['chopped', 'chopped'], ['diced', 'diced'], ['cubed', 'cubes'], ['cubes', 'cubes'], ['sliced', 'sliced'], ['shredded', 'shredded'], ['grated', 'grated'], ['crumbled', 'crumbled'], ['crushed', 'crushed'], ['mashed', 'mashed'], ['ground', 'ground'], ['flour', 'ground'], ['meal', 'ground'], ['whole', 'whole'], ['halves', 'halves'], ['halved', 'halves'], ['slivered', 'slivered'], ['packed', 'packed'], ['leaves', 'leaves']];
  const CUP_NEAR = {'diced': ['cubes', 'chopped'], 'cubes': ['diced', 'chopped'], 'chopped': ['diced'], 'grated': ['shredded'], 'shredded': ['grated']};
  const PINCH_ML = ML.tsp / 16;
  const MORE_VOLUME = { pint: ML.cup * 2, quart: ML.cup * 4, gallon: ML.cup * 16 };
  const MAX_PHRASE = 6;
  const PARENS = /\([^()]*\)/g;
  const noBrackets = (text) => (text || '').replace(PARENS, ' ');
  const brackets = (text) => [...text.matchAll(/\(([^()]*)\)/g)];
  const round2 = (v) => Math.floor(v * 100 + 0.5) / 100;
  const said = (word, text) => new RegExp(`\\b${word}\\b`).test(text);

  // ---- Which food ----
  // [fdc_id, near, start, length] of the longest run of words in the table, the last one of equals
  function phrase(words) {
    for (let length = Math.min(MAX_PHRASE, words.length); length > 0; length -= 1) {
      for (let start = words.length - length; start >= 0; start -= 1) {
        const key = words.slice(start, start + length).join(' ');
        if (has(T.words, key)) return [T.words[key], false, start, length];
        if (has(T.near, key)) return [T.near[key], true, start, length];
      }
    }
    return null;
  }
  // The words of the food a line names, with "A or B" read as A
  function named(whole) {
    let text = whole;
    let cut = CUT.exec(text);
    while (cut && !wordsOf(text.slice(0, cut.index)).length) { text = text.slice(cut.index + cut[0].length); cut = CUT.exec(text); }
    if (!cut) return wordsOf(text);
    const first = wordsOf(text.slice(0, cut.index));
    if (!['or', '/'].includes(cut[0].toLowerCase())) return first;
    const rest = text.slice(cut.index + cut[0].length);
    const later = CUT.exec(rest);
    const second = wordsOf(later ? rest.slice(0, later.index) : rest);
    const found = phrase(first);
    for (const size of [1, 2]) {
      const both = [...first, ...second.slice(-size)];
      const got = second.length >= size ? phrase(both) : null;
      if (got && got[2] + got[3] === both.length && got[3] > size && (!found || got[3] > found[3])) return both;
    }
    return found ? first : second;
  }
  // [fdc_id, sure, other words]
  function findFood(foodText, rawNote, text) {
    let words = named(noBrackets(foodText).trim());
    const note = rawNote || '';
    const last = words[words.length - 1];
    if (CITRUS.includes(last) && JUICED.test(note)) words = [...words, 'juice'];
    else if (CITRUS.includes(last) && ZEST.test(note)) words = [...words, 'zest'];
    const kinds = NOT_KIND.test(text) ? [] : [...text.matchAll(new RegExp(NOTE_KIND.source, 'gi'))].map((m) => m[1].toLowerCase());
    if (CANNED.test(text)) kinds.push('canned');
    let best = phrase(words);
    let kindWords = [];
    for (const kind of kinds) {
      const extra = wordsOf(kind);
      const tail = words.filter((w) => !extra.includes(w));
      for (let skip = 0; skip < tail.length; skip += 1) { // "cooked, shredded chicken": the kind goes in front of the food's own words
        const other = phrase([...extra, ...tail.slice(skip)]);
        if (other && other[2] === 0 && other[3] > extra.length && (!best || other[3] > best[3] || (other[3] === best[3] && best[1]))) {
          best = [other[0], other[1], extra.length + skip, other[3] - extra.length];
          words = [...extra, ...tail]; kindWords = extra;
          break;
        }
      }
    }
    if (!best) return [null, false, words];
    const [fdcId, near, start, length] = best;
    const food = T.foods[fdcId];
    const left = words.filter((w, i) => !(i >= start && i < start + length) && i >= kindWords.length && !/^[0-9]+$/.test(w)
      && (CHANGES.has(w) ? !((w === 'dry' || w === 'dried') && (food.trace || food.dry)) : !PLAIN.has(w)));
    return [fdcId, !near && !left.length, left];
  }

  // ---- How much ----
  function massIn(text) {
    let [size, rest] = P.takeQuantity(P.normaliseLine(text).replace(/^[ ,;]+/, '').replace(ABOUT, ''));
    if (size == null) return null;
    if (rest.startsWith('-')) rest = rest.slice(1).trimStart();
    const [unit] = P.takeUnit(rest);
    return has(MASS_G, unit) ? size * MASS_G[unit] : null;
  }
  function volumeG(amount, ml, g, text) {
    const cups = amount * ml / ML.cup;
    const low = text.toLowerCase();
    if (ml >= ML.cup - 0.01 || /\b(?:flour|meal)\b/.test(low)) {
      for (const [word, kind] of CUP_WORDS) {
        if (!said(word, low)) continue;
        for (const name of [kind, ...(CUP_NEAR[kind] || [])]) if (has(g, `cup ${name}`)) return cups * g[`cup ${name}`];
      }
    }
    if (ml <= ML.tsp + 0.01 && has(g, 'tsp')) return amount * ml / ML.tsp * g.tsp;
    if (ml <= ML.tbsp + 0.01 && has(g, 'tbsp')) return amount * ml / ML.tbsp * g.tbsp;
    return has(g, 'cup') ? cups * g.cup : null;
  }
  // "1 head cabbage (about 6 cups)": the measure in brackets, for a count USDA has no weight for
  function saidVolume(text, g) {
    for (const m of brackets(text)) {
      const [size, rest] = P.takeQuantity(m[1].trim().replace(ABOUT, ''));
      const unit = size != null ? P.takeUnit(rest)[0] : null;
      if (has(ML, unit)) return volumeG(size, ML[unit], g, text);
    }
    return null;
  }
  function lineGrams(parsed, food) {
    const { amount, unit, text } = parsed;
    const { g } = food;
    if (amount == null || !(amount > 0)) return null;
    const low = text.toLowerCase();
    const after = P.takeQuantity(text)[1];
    let plain = noBrackets(after).split(',')[0]; // without "(…)" and ", cut into large pieces"
    const cut = CUT.exec(plain);
    if (cut && wordsOf(plain.slice(0, cut.index)).length) plain = plain.slice(0, cut.index);
    const inBrackets = brackets(low).map((m) => m[1]).filter((x) => !/cut|piece|dice/.test(x)).join(' ');
    let grams = null;
    if (has(MASS_G, unit)) {
      grams = amount * MASS_G[unit];
      if (CANNED.test(text) && has(food, 'drained')) grams *= food.drained;
    } else {
      for (const m of brackets(text)) {
        const mass = massIn(m[1]);
        if (mass == null) continue;
        const each = after.startsWith(m[0]) || /\beach\b/.test(low.slice(m.index));
        grams = mass * (each && (unit == null || COUNT_UNITS.includes(unit)) ? amount : 1);
        break;
      }
    }
    if (grams != null) return has(food, 'cooked') && !/\bcooked\b/.test(low) ? grams * food.cooked : grams;
    if (has(ML, unit)) {
      grams = volumeG(amount, ML[unit], g, text);
      const rest = P.takeUnit(after)[1];
      const more = PLUS.exec(rest); // "1 cup plus 2 tablespoons flour"
      if (grams != null && more) {
        const [extra, tail] = P.takeQuantity(rest.slice(more[0].length));
        const extraUnit = extra != null ? P.takeUnit(tail)[0] : null;
        if (has(ML, extraUnit)) grams += volumeG(extra, ML[extraUnit], g, text) || 0;
      }
      return grams;
    }
    if (unit === 'pinch' || unit === 'dash') return has(g, 'dash') ? amount * g.dash : volumeG(amount, PINCH_ML, g, text);
    if (unit != null) { // clove, slice, piece, can
      const word = unit === 'piece' ? 'each' : unit;
      return has(g, word) ? amount * g[word] : saidVolume(text, g);
    }
    const head = wordsOf(plain);
    let size = null;
    for (const where of [plain.toLowerCase(), inBrackets]) {
      const hit = SIZES.find(([word]) => said(word, where));
      if (hit) { [, size] = hit; break; }
    }
    for (const [i, word] of head.slice(0, 5).entries()) {
      if (has(MORE_VOLUME, word)) return volumeG(amount, MORE_VOLUME[word], g, text);
      if (!COUNTS.has(word) || (word === 'half' && i && head[i - 1] === 'in')) continue; // "6 tomatoes, sliced in half"
      const name = SAME_COUNT[word] || word;
      if (['stalk', 'rib', 'stick', 'head', 'slice', 'fillet', 'leaf', 'ear', 'cob', 'bulb'].includes(name) && has(g, size) && has(g, name) && g[name] === g.each) return amount * g[size];
      if (has(g, name)) return amount * g[name];
      if (ONE_OF.has(name) && has(g, 'each') && !has(g, 'clove')) return amount * g[has(g, size) ? size : 'each']; // a head of garlic is not a clove
      if (name === 'leaf' && i) continue; // "basil leaves": the leaves are the food, not a count of it
      return saidVolume(text, g);
    }
    const cucumber = head.includes('cucumber');
    if (cucumber && size == null && ['persian', 'mini', 'lebanese', 'kirby', 'baby'].some((w) => head.includes(w))) size = 'small';
    for (const word of ['cherry', 'grape', 'roma', 'plum', 'baby', 'mini']) {
      if (!head.includes(word) || head[head.length - 1] === word) continue;
      const kind = { grape: 'cherry', plum: 'roma' }[word] || word;
      if (has(g, kind)) return amount * g[kind];
      if (word === 'baby' || word === 'mini') return has(g, size) && cucumber ? amount * g[size] : null;
    }
    if (has(g, size)) return amount * g[size];
    return has(g, 'each') ? amount * g.each : saidVolume(text, g);
  }

  // Every food among the words is a seasoning: "kosher salt and freshly ground pepper"
  function allSeasoning(list) {
    let words = list;
    while (words.length) {
      const found = phrase(words);
      if (!found) return words.every((w) => PLAIN.has(w));
      if (!T.foods[found[0]].trace) return false;
      words = [...words.slice(0, found[2]), ...words.slice(found[2] + found[3])];
    }
    return true;
  }
  /** Whether a food of the person's own is called what the line calls it (kitchen.same_food). */
  function sameFood(name, foodText, fdcId) {
    const words = wordsOf(name);
    const asked = named(noBrackets(foodText).trim());
    if (!words.length || words.some((w) => !asked.includes(w))) return false;
    const found = phrase(words);
    return !!found && found[0] === fdcId;
  }
  /** Servings of any food for a line readLine weighed (kitchen.line_servings); null: the person types it. */
  function lineServings(line, food, own = false) {
    if (!own && P.soldDry(food.name, line.text)) return null;
    const label = P.recipeServings(line.amount, line.unit, food.serving_desc, food.serving_g, food.fdc_id);
    const size = Number(food.serving_g || 0);
    const weighed = line.grams && size > 0 ? Math.min(Math.max(round2(line.grams / size), 0.01), 1000) : null;
    const measured = has(MASS_G, line.unit) || has(ML, line.unit);
    const [first, second] = measured && !own ? [label, weighed] : [weighed, label];
    return first != null ? first : second;
  }
  /** parseLine's answer → { fdc_id, sure, grams, leave_out } (kitchen.read_line). */
  function readLine(line) {
    let parsed = line;
    const swap = SWAP.exec(parsed.text);
    if (swap && parsed.amount == null) { // "juice of 1 lemon"
      const inner = P.parseLine(swap[3]);
      const kind = swap[1].toLowerCase() === 'juice' || (swap[2] || '').toLowerCase() === 'juice' ? 'juice' : 'zest';
      parsed = { ...inner, food_text: `${inner.food_text} ${kind}` };
    }
    const { text } = parsed;
    const silent = parsed.amount == null;
    const skip = { fdc_id: null, sure: true, grams: null, leave_out: true };
    if (NOT_FOOD.test(noBrackets(text)) || (silent && (P.isHeading(text) || text.replace(/[^A-Za-z]/g, '').length < 3))) return skip;
    let [fdcId, sure, left] = findFood(parsed.food_text, parsed.note, text);
    if (fdcId == null && parsed.note) [fdcId, sure, left] = findFood(parsed.note.split(/\bor\b/i).pop(), null, text); // "1 red, yellow, or orange bell pepper"
    if (TWO_FOODS.test(noBrackets(text))) sure = false;
    if (fdcId == null) return silent && UP_TO_YOU.test(text) ? skip : { fdc_id: null, sure: false, grams: null, leave_out: false };
    const food = T.foods[fdcId];
    if (silent) {
      const out = UP_TO_YOU.test(text) || (!!food.trace && allSeasoning(left));
      return { fdc_id: fdcId, sure: sure || out, grams: null, leave_out: out };
    }
    let grams = lineGrams(parsed, food);
    if (grams != null) {
      grams = round2(grams);
      if (!(grams > 0 && grams <= 50000)) grams = null;
    }
    if (WHOLE_BIRD.test(text) && parsed.unit == null) { // USDA's weight is for one breast, and a bird's own weight has its bones
      sure = false;
      if (!brackets(text).some((m) => massIn(m[1]))) grams = null;
    } else if (BONES.test(text)) sure = false; // the weight has the bones in it: the person says how much is eaten
    return { fdc_id: fdcId, sure, grams, leave_out: grams == null && sure && !!food.trace };
  }

  KH.recipeKitchen = { readLine, lineServings, sameFood, PLAIN };
})();
