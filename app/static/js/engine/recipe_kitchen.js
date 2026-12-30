/* Kidney Diet Log — an ingredient line → the food recipes mean by it, and what the line weighs: the browser twin of
   app/recipe_import/kitchen.py, which says how it works. The words and weights are KH.recipeFoods (js/engine/recipe_foods.js,
   made by scripts/build_food_db.py). Pure: no DOM, no I/O. Tests: tests/data/recipe_kitchen_vectors.json through
   `node tests/js/run_vectors.mjs`, which check the word list too.

   Exposes KH.recipeKitchen = { readLine, upToTheCook, splitEach, lineServings, sameFood, knowsFood, dryForCan, hasBones, PLAIN }. */
(() => {
  'use strict';
  const root = typeof window !== 'undefined' ? window : globalThis;
  const KH = root.KH || (root.KH = {});
  const P = KH.recipeImport;
  const { MASS_G, VOLUME_ML: ML, COUNT_UNITS, wordsOf } = P;
  const T = KH.recipeFoods;
  const has = (obj, k) => k != null && Object.prototype.hasOwnProperty.call(obj, k);

  // ---- twins of the constants in kitchen.py ----
  const PLAIN = new Set(('about above acacia add additional adjust also aluminum any approx approximately around arthur as at authentic available '
    + 'average baby back bag baker bar barilla bashed basic beaten beautiful bell below bertolli best beth better bia big bit bite '
    + 'bitesize blanched blend block blue bob boiled boiling bone boneless bottle bottom bought box brand brewed brick broken '
    + 'bruised brushing bulb bunch bush but buttery c cabot cage called campari can canned carapelli carton caught center centre '
    + 'certified chilled chinese choice chop chopped chunk chunky classic cleaned clove clover cm co coarse coarsely colavita cold '
    + 'colored colorful colossal coloured combination combo consistency container cook cooked cooking cool cooled cooling cored '
    + 'count counter couple cracked creamy crisco crisp crosswise crown crumble crumbled crunchy crushed crusher crystal cube cubed '
    + 'cup cut dash day defrosted delallo deli deseeded desired deveined diagonal diagonally diamond dice diced disc divided dollop '
    + 'dozen drain drained drizzle drizzling duncan dusting each ear early easy eating egg eight el end english envelope equal '
    + 'everyday excess extra family farm fashioned fast favorite favourite fed few filet fillet fine finely firm firmly flaky flat '
    + 'flesh floret fluffy for frank free fresh freshly friendly frontier frozen frying fully g gallon garnish generous generously '
    + 'gently gerry ghirardelli giant glen globe glug gold golden goldn good gorgeous gourmet goya gr grade grainy gram grass grate '
    + 'grated grater greasing green grind ground haa half halved handful happy harvest head healthy heaped heaping hearty heinz '
    + 'hellmann hershey high higher hine homemade homestyle hot hothouse house huge hulled husked i if in inch info inspired intact '
    + 'into item its jar jarred jersey joe juiced juicy julienned jumbo just keep kg kid kikkoman kilo kind king kirkland knob knorr '
    + 'known kraft lake land large lb leaf lean leaving left leftover lengthwise level leveled lg lifeway light lightly like little '
    + 'loaf log long loosely lovely lower lrg lurpak made maggi maldon marzetti mashed massive matchstick mature mazola mccann '
    + 'mccormick meaty med medium melt melted meyer mild mill mince minced mini mission ml moon more morton mouth muir my naked '
    + 'natural naturally nature navel needed nestle new nice note nub ok okay old on one only optional or orange organic orginal '
    + 'original ounce our out over oz ozs pack package packed packet pale pam part paso pasteurized pasture patted pc pcs peel '
    + 'peeled persian pete philadelphia picked piece pillsbury pinch pink pint pitted pkg pkt plain plump plus pompeian portion pot '
    + 'pound pre prebaked preference preferred premium prepared pressed primal private progresso punnet pure purple quaker quality '
    + 'quart quarter quartered rainbow raised range rao rasher raw ready real recipe recipetin red refined refrigerated refrigerator '
    + 'regular removed removing required reserve reserved rib ribbon rinse rinsed ripe ro roasted room rough roughly round royal '
    + 'rustic sachet salted sargento sashimi scant scoop scrubbed season secret section see seeded seedless segment separate '
    + 'separated separately serve serving several shake shamrock shaped sharp shaved shaving sheet shell shelled short shredded '
    + 'shucked sifted simple simply simplynature size sized sizzlefish skin skinless slice sliced slightly sm small smashed smooth '
    + 'snipped so soft softened some special spicy spiral splash split spoon spooned sprig sprinkle sprinkling square squeeze '
    + 'squeezed stalk start stem stemmed stick stirred stone stoned store string stringed strip strong sturdy style sub such super '
    + 'sustainable swanson swish t tablespoon tablet tail tart taste tasty tb tbs tbsp teaspoon tel temp temperature ten tender '
    + 'thawed their thick thickly thin thinly thinner third thumb tightly tillamook tin tinned tiny tip to toasted toll top torn '
    + 'tossed total trader traditional trimmed tsp tub tube type unbaked unbleached uncooked uncured uncut unit unpeeled unpitted '
    + 'unrefined unsalted unsulfured unsweetened untoasted up use used usual variety velvety very vine warm warmed washed we wedge '
    + 'weighing weight welfare well wheel whisked white whole wide wild winter wiped with without x yellow yolk you young your zest '
    + 'zested').split(' '));
  const SEASONING_PLAIN = new Set(('american black blend brown california ceylon crumbled crushed dark flake garden grain granule greek herb himalayan hungarian '
    + 'indian iodized italian kashmiri kosher light mexican mild mix pod powder powdered rubbed sea seasoning seed smoked spanish '
    + 'spice stick sweet table tellicherry thai turkish').split(' '));
  const CHANGES = new Set(('canned cooked dried dry light').split(' '));
  const CUT = /\bor\b|\/|\bsuch as\b|\blike\b|\bplus\b|\bfor\b|\bto\b|\bas needed\b|\bif\b|\bfrom\b|\babout\b|\bpreferably\b|\bat room\b|\buntil\b|(?<!-)\bcut (?:in|into|to|crosswise|lengthwise|on)\b|\bin (?:their|its) (?:own |natural )?juices?\b|\bfollowing\b|\baccording\b|\bas per\b|\bnot\b|\bmixed with\b|\bbeaten with\b|\bwhisked with\b|\bi use\b|\bi used\b|\s-\s|\s–\s|;|:|\*|\+|\||\[/i;
  const SWAP = /^(?:the )?(?:(?:finely )?grated |fresh(?:ly)? (?:squeezed )?)?(juice|zest|rind|peel)(?: (?:and|or) (juice|zest))?(?: ?\([^()]*\))? ?(?:of|from) (.*)$/i;
  const PART_FROM = /^(?:the )?(?:kernels|arils|seeds|leaves|florets|meat) (?:from|of) (?=(?:[0-9]|an? |one |two |three |half ))/i; // "kernels from 1 ear corn"
  const JAR = /\bjars?\b/i; // beans in a jar have a liquid too
  const NO_SALT = /\bno[- ](?:added[- ])?salt|\bno[- ]salt[- ]added|\bunsalted\b|\bsalt[- ]free\b/i;
  const SHARED = /\bhalf\b|\bslice|\bwedge|\brounds?\b/i; // "2 lemons (1 juiced, 1 sliced)" is not all juice
  const WIPED_DRY = /\b(?:wash|rins|clean|patt?|spun|wip|scrubb|hull|trimm|drain|peel|and|then|well|thoroughly|gently)(?:ed)?,? (?:and )?dr(?:ied|y)\b(?! (?:fruit|herb|cranberr|cherr|mushroom|bean|pasta|bread|yeast|mustard))|\bdried (?:with|on|well|off|thoroughly|completely|using|in)\b/i; // "mushrooms (washed and dried)" are not dried mushrooms
  const LOW_SODIUM = /(?<!or )(?<!if )(?<!use )(?<!using )(?<!than )(?<!for )(?<!not )\b(?:low(?:er)?[- ](?:in )?(?:sodium|salt)|reduced[- ](?:sodium|salt)|(?:salt|sodium)[- ]reduced|no[- ](?:added[- ])?salt|no[- ]salt[- ]added|unsalted|salt[- ]free)\b(?! (?:if|or regular))/i;
  const OTHER = /\bor\b|\binstead\b|\bif\b|\bsubstitute|\bsub\b/i; // what comes after it is another way to do it
  const ONLY_MASS = /^\s*(?:about |approx\.? |~ ?)?[0-9][0-9./ ]*(?:g|grams?|oz|ounces?|lbs?|pounds?|kg)\.?(?: total)?\s*(?:\/.*)?$/i;
  const HALF_A = /^half (?:of )?(?:an? |one )?/i;
  const MADE_OF = /\bor\b[^,(]*\b(?:stock|broth|sausages?|gravy|bacon|meatballs?|soup)\b/i; // "gammon or ham stock"
  const VAGUE = /\b(?:add[- ]ins?|mix[- ]ins?|something)\b/i;
  const OR_JAM = /\([^()]*\bor\b[^()]*\b(?:jam|marmalade|preserves)\b/i;
  const MASS_EACH = /((?<![0-9])(?:[0-9]{1,4} )?[0-9]{1,5}(?:[./][0-9]{1,3})? ?-?(?:g|grams?|oz|ounces?|lbs?|pounds?)\b)[^,(;0-9]{0,25}\beach\b/i;
  const DRAINED = /\bdrained\b/i;
  const LEAFY = /\b(?:fresh|freshly|lea(?:f|ves)|chopped|stems?|roots?|sprigs?|minced)\b/i;
  const BIRD_MEAT = /\b(?:cooked|shredded|pulled|meat|breasts?|leftover|diced|cubed|chopped)\b/i;
  const SIZE_WORDS = ['small', 'medium', 'large'];
  const CANNED = /\b(?:cans?|canned|tins?|tinned)\b/i;
  const JUICED = /\bjuice/i;
  const ZEST = /\bzest/i;
  const NOTE_KIND = /\b(cooked|dried|frozen|hard[- ]boiled|unsweetened|full[- ]fat|low[- ]fat|fat[- ]free|non-?fat)\b/i;
  const NOT_KIND = /\b(?:uncooked|un-cooked|not cooked|pre-cooked)\b/i;
  const BONES = /\bbone[- ]?in\b|\bon the bone\b/i;
  const BONELESS = /\bboneless\b|\bbone removed\b|\bdeboned\b/i;
  const SKIN_ON = /\bskin[- ]?on\b|\bwith (?:the )?skin\b/i;
  const WHOLE_BIRD = /\b(?:whole|rotisserie|roaster|barbecued)\s+(?:[\w-]+\s+){0,3}(?:chickens?|turkeys?|ducks?)\b(?!\s+(?:breast|thigh|leg|wing|drum))/i;
  const PAREN = /\(([^()]*)\)/;
  const ABOUT = /^(?:about|approx(?:imately|\.)?|around|roughly|~|each about|total|weighing)\s*/i;
  const WEIGHS = /\b(?:about|approx(?:imately|\.)?|around|roughly|weighing) (?=[0-9])/i;
  const PLUS = /^(?:plus|\+|and|&)\s+/i;
  const UP_TO_YOU = /\b(?:for|to) (?:serv|garnish|top|dust|greas|brush|fry|sprinkl|drizzl|roll|decorat|finish|coat|taste|deep|shallow|the pan)|\boptional|\bas (?:needed|required|desired)|\bif (?:needed|desired)|\bgarnish|\btoppings?\b|\bdesired\b|\bof (?:your )?choice/i;
  const TWO_FOODS = /^[0-9./ ]+(?:[a-z]+\.? )?each\b/i;
  const EACH = /\beach(?: of)?\b:?/i;
  const LIST = /,|;|\+|&|\band\b/i;
  const NOT_FOOD = /\b(?:(?:food|gel) (?:colou?r(?:s|ing)?|dyes?)|cheesecloth|cocktail (?:stirrers?|strainers?|picks?)|martini glass(?:es)?|craft sticks?|paper straws?|trifle dish|muffin tin|cake pans?|skewers?|toothpicks?|parchment|baking paper|aluminum foil|foil|kitchen twine|twine|cupcake liners?|thermometer|piping bag|baking dish|roasting pan|slow cooker|instant pot|ice cubes?|popsicle sticks?|edible flowers?|liquid smoke|xanthan gum|guar gum|candy eyes|citric acid|cooler)\b/i;
  const CITRUS = ['lemon', 'lime', 'orange'];
  const SIZES = [['extra large', 'extra large'], ['extra-large', 'extra large'], ['jumbo', 'jumbo'], ['large', 'large'], ['medium', 'medium'], ['small', 'small'], ['big', 'large']];
  const COUNTS = new Set(('bag baguette ball bar batch block bottle bouquet bowl box brick bulb bunch can carton chunk clove cm cob container cube '
    + 'dollop drizzle drop ear envelope filet fillet floret glug half handful head inch jar knob leaf link loaf log pack package '
    + 'packet pat piece pkg pkt portion punnet rack rasher recipe rib ring round sachet scoop serving sheet shot sleeve slice spear '
    + 'splash sprig square stalk stick strip thumb tin tub tube wedge wheel').split(' '));
  const SAME_COUNT = {'tin': 'can', 'packet': 'package', 'pkg': 'package', 'pkt': 'package', 'sachet': 'package', 'pack': 'package', 'rasher': 'slice', 'filet': 'fillet'};
  const ONE_OF = new Set(('bulb cob ear fillet head link rib sheet stalk').split(' '));
  const CUP_WORDS = [['chopped', 'chopped'], ['diced', 'diced'], ['cubed', 'cubes'], ['cubes', 'cubes'], ['sliced', 'sliced'], ['shredded', 'shredded'], ['grated', 'grated'], ['crumbled', 'crumbled'], ['crushed', 'crushed'], ['mashed', 'mashed'], ['ground', 'ground'], ['flour', 'ground'], ['meal', 'ground'], ['whole', 'whole'], ['halves', 'halves'], ['halved', 'halves'], ['slivered', 'slivered'], ['packed', 'packed'], ['leaves', 'leaves']];
  const CUP_NEAR = {'diced': ['cubes', 'chopped'], 'cubes': ['diced', 'chopped'], 'chopped': ['diced'], 'grated': ['shredded'], 'shredded': ['grated']};
  const PINCH_ML = ML.tsp / 16;
  const MORE_VOLUME = { pint: ML.cup * 2, quart: ML.cup * 4, gallon: ML.cup * 16 };
  const MAX_PHRASE = 6;
  const MOST_SMALL = 150; // 72 mini marshmallows or 60 wonton wrappers are fine
  const SMALL_G = 12;
  const MOST_COUNTED = 40; // "600 tomatoes": more of a thing than a recipe counts, so the line meant something else
  const LEAST_BIRD_G = 500; // "1 - 3 pound chicken" is one chicken of 3 pounds, not a pound of it
  const { noBrackets } = P;
  const brackets = (text) => [...text.matchAll(/\(([^()]*)\)/g)];
  const round2 = (v) => Math.floor(v * 100 + 0.5) / 100;
  const said = (word, text) => new RegExp(`\\b${word}\\b`).test(text);

  // ---- Which food ----
  // [fdc_id, group, start, length] of the longest run of words in the table, the last one of equals. group: words, close (USDA's
  // closest food, counted) or near (a stand-in the person looks at)
  function phrase(words) {
    for (let length = Math.min(MAX_PHRASE, words.length); length > 0; length -= 1) {
      for (let start = words.length - length; start >= 0; start -= 1) {
        const key = words.slice(start, start + length).join(' ');
        for (const group of ['words', 'close', 'near']) if (has(T[group], key)) return [T[group][key], group, start, length];
      }
    }
    return null;
  }
  // The words of the food a line names, with "A or B" read as A
  function named(whole) {
    let text = whole;
    let cut = CUT.exec(text);
    while (cut && wordsOf(text.slice(0, cut.index)).every((w) => SIZE_WORDS.includes(w))) { // "small to medium lettuce leaves"
      text = text.slice(cut.index + cut[0].length); cut = CUT.exec(text); }
    if (!cut) return wordsOf(text);
    const first = wordsOf(text.slice(0, cut.index));
    if (!['or', '/'].includes(cut[0].toLowerCase())) return first;
    let rest = text.slice(cut.index + cut[0].length);
    if (!phrase(first)) rest = P.takeUnit(P.takeQuantity(rest.trim())[1])[1]; // "Diamond Crystal or 3/4 tsp. Morton kosher salt"
    const later = CUT.exec(rest);
    const second = wordsOf(later ? rest.slice(0, later.index) : rest);
    const found = phrase(first);
    if (!found && second.length === 1 && second[0] === 'water') return first; // "jackfruit in brine or water" is not water
    const restFound = phrase(second); // "grated or shredded parmesan cheese" is parmesan cheese, not grated cheese
    for (const size of [2, 1]) { // "long grain or basmati brown rice" is long grain brown rice
      const both = [...first, ...second.slice(-size)];
      const got = second.length >= size ? phrase(both) : null;
      if (got && got[2] + got[3] === both.length && got[3] > size && (found ? got[3] > found[3] : !restFound || restFound[3] < got[3])) return both;
    }
    return found ? first : second;
  }
  function isPlain(word, food) {
    if (CHANGES.has(word)) return ((word === 'dry' || word === 'dried') && !!(food.trace || food.dry)) || (food.is || []).includes(word);
    return PLAIN.has(word) || (!!food.trace && SEASONING_PLAIN.has(word));
  }
  /** Brackets in brackets as one pair: "(juiced, (2 Tbsp))" is "(juiced, 2 Tbsp)" (kitchen.one_line). */
  const oneLine = (text) => text.replace(/\(([^()]*)\(([^()]*)\)([^()]*)\)/g, '($1$2$3)');
  /** The line without what it says after "or" or "if": "2 tomatoes (or one 14 oz can)" is two fresh tomatoes (kitchen.this_way). */
  function thisWay(text) {
    const names = wordsOf(P.takeQuantity(text)[1]);
    for (const cut of text.matchAll(new RegExp(OTHER.source, 'gi'))) {
      const before = text.slice(0, cut.index).trimEnd();
      if (names.length < 3 || wordsOf(P.takeQuantity(before)[1]).length > (before.endsWith('(') ? 0 : 1)) return text.slice(0, cut.index);
    }
    return text;
  }
  // [fdc_id, group, other words, the table's words for it]
  function findFood(foodText, rawNote, text) {
    let words = named(noBrackets(foodText).trim());
    const about = `${rawNote || ''} ${foodText || ''} ${brackets(thisWay(oneLine(text))).map((m) => m[1]).join(' ')}`;
    const fruit = words.filter((w) => !PLAIN.has(w) || CITRUS.includes(w));
    if (CITRUS.includes(fruit[fruit.length - 1]) && !SHARED.test(about)) { // "1 lime (juiced)", "1 orange zested"
      if (JUICED.test(about)) words = [...fruit, 'juice'];
      else if (ZEST.test(about)) words = [...fruit, 'zest'];
    }
    const mine = thisWay(text);
    const kinds = NOT_KIND.test(mine) ? [] : [...mine.replace(new RegExp(WIPED_DRY.source, 'gi'), ' ').matchAll(new RegExp(NOTE_KIND.source, 'gi'))].map((m) => m[1].toLowerCase());
    if (CANNED.test(mine)) kinds.push('canned');
    if (LOW_SODIUM.test(text)) kinds.push(NO_SALT.test(text) && (words.includes('broth') || words.includes('stock')) ? 'unsalted' : 'low sodium');
    let best = phrase(words);
    let kindWords = [];
    for (const kind of kinds) {
      const extra = wordsOf(kind);
      const tail = words.filter((w) => !extra.includes(w));
      for (let skip = 0; skip < tail.length; skip += 1) { // "cooked, shredded chicken": the kind goes in front of the food's own words
        const other = phrase([...extra, ...tail.slice(skip)]);
        if (other && other[2] === 0 && other[3] > extra.length && (!best || other[3] > best[3] || (other[3] === best[3] && best[1] === 'near'))) {
          best = [other[0], other[1], extra.length + skip, other[3] - extra.length];
          words = [...extra, ...tail]; kindWords = extra;
          break;
        }
      }
    }
    if (!best) return [null, 'near', words, ''];
    const [fdcId, group, start, length] = best;
    const key = [...words.slice(0, kindWords.length), ...words.slice(start, start + length)].join(' ');
    const food = T.foods[fdcId];
    const said = new Set(words.filter((w, i) => (i >= start && i < start + length) || i < kindWords.length)); // "1 garlic clove, roughly 2 garlic cloves"
    let left = words.filter((w, i) => !said.has(w) && !(i >= start && i < start + length) && i >= kindWords.length && !/^[0-9]+$/.test(w) && !isPlain(w, food));
    if (left.includes('full') && left.includes('fat') && !food.lean) left = left.filter((w) => w !== 'full' && w !== 'fat'); // USDA's sour cream is full-fat
    if (left.length || group === 'near') { // "canned red kidney beans": again without the words that say nothing
      const bare = words.filter((w) => !PLAIN.has(w) && !/^[0-9]+$/.test(w));
      const again = phrase(bare);
      if (again && again[3] === bare.length && again[3] > length && again[1] !== 'near') return [again[0], again[1], [], bare.join(' ')];
    }
    return [fdcId, group, left, key];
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
    if (has(g, 'cup packed') && /(?<!loosely )(?<!lightly )\bpacked\b/.test(low)) return cups * g['cup packed']; // "2 tbsp packed brown sugar"
    if (ml <= ML.tsp + 0.01 && has(g, 'tsp')) return amount * ml / ML.tsp * g.tsp;
    if (ml <= ML.tbsp + 0.01 && has(g, 'tbsp')) return amount * ml / ML.tbsp * g.tbsp;
    return has(g, 'cup') ? cups * g.cup : null;
  }
  // "1 head cabbage (about 6 cups)": the measure in brackets, for a count USDA has no weight for
  function saidVolume(text, g) {
    for (const part of brackets(text).flatMap((m) => m[1].split(','))) {
      const [size, rest] = P.takeQuantity(part.trim().replace(ABOUT, ''));
      const unit = size != null ? P.takeUnit(rest)[0] : null;
      if (has(ML, unit)) return volumeG(size, ML[unit], g, text);
    }
    return null;
  }
  // The first size word of a text: "medium or 3 large" is medium
  function sizeIn(text) {
    const found = SIZES.map(([word, key]) => [text.search(new RegExp(`\\b${word}\\b`)), -word.length, key]).filter(([at]) => at >= 0);
    found.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    return found.length ? found[0][2] : null;
  }
  // "4 strip steaks (7 ounces, 1 inch thick)": shared out, the weight is far too little for four, and it is right for one
  function oneEach(mass, amount, food, text) {
    const { g } = food;
    const size = sizeIn(text.toLowerCase()) || 'each';
    const known = has(g, size) ? g[size] : g.each;
    return !!food.main && known != null && amount > 1 && mass / amount < 0.35 * known && 0.4 * known <= mass && mass <= 1.3 * known;
  }
  // key: the table's words the line used, for a kind with weights of its own ("mini marshmallow", "broccolini")
  function lineGrams(parsed, food, key = '') {
    let { amount } = parsed;
    const { unit, text } = parsed;
    let { g } = food;
    if (has(T.own, key)) g = { ...Object.fromEntries(Object.entries(g).filter(([k]) => /^(?:cup|tbsp|tsp)/.test(k))), ...T.own[key] };
    if (amount == null || !(amount > 0)) return null;
    const low = text.toLowerCase();
    const after = P.takeQuantity(text)[1];
    let plain = noBrackets(after).split(',')[0]; // without "(…)" and ", cut into large pieces"
    plain = plain.replace(HALF_A, '');
    const cut = CUT.exec(plain);
    if (cut && wordsOf(plain.slice(0, cut.index)).length) plain = plain.slice(0, cut.index);
    const inBrackets = brackets(low).map((m) => m[1]).filter((x) => !/cut|piece|dice/.test(x)).join(' ');
    let grams = null;
    let pouredOff = false; // the weight on the line is already without the liquid: "(240 g drained)"
    if (has(MASS_G, unit)) grams = amount * MASS_G[unit];
    else {
      const second = has(ML, unit) ? P.takeUnit(after)[1] : '';
      if (second.startsWith('/')) grams = massIn(second.slice(1)); // "1 cup / 150g / 5oz chicken"
      for (const m of brackets(text)) {
        let mass = grams == null ? massIn(m[1]) : null;
        if (mass == null && grams == null && m[1].includes(',') && !OTHER.test(m[1])) { // "(~10 pieces, 75g/2.5oz)"
          const part = m[1].split(',').slice(1).find((x) => ONLY_MASS.test(x));
          if (part != null) mass = massIn(part);
        }
        if (mass == null) continue;
        pouredOff = DRAINED.test(m[1]);
        const each = after.startsWith(m[0]) || (unit === 'can' && !low.includes('total') && mass >= 100) || /\beach\b|\bshell-on\b/.test(low.slice(m.index)) || oneEach(mass, amount, food, text);
        grams = mass * (each && (unit == null || COUNT_UNITS.includes(unit)) ? amount : 1);
        break;
      }
      const apiece = grams == null && unit == null ? MASS_EACH.exec(text) : null; // "4 fillets (wild caught, about 250 grams each)"
      if (apiece) { const mass = massIn(apiece[1]); if (mass != null) grams = mass * amount; }
      const weighs = grams == null && unit == null ? WEIGHS.exec(parsed.note || '') : null;
      if (weighs) { // "2 swordfish fillets, about 6 oz each"
        const tail = parsed.note.slice(weighs.index + weighs[0].length);
        const mass = massIn(tail);
        if (mass != null) grams = mass * (/^[^,(;]{0,25}\beach\b/i.test(tail) ? amount : 1);
      }
    }
    if (grams != null && has(food, 'drained') && !pouredOff && (unit === 'can' || CANNED.test(thisWay(text)) || JAR.test(thisWay(text)))) {
      if (food.drained > 0) grams *= food.drained;
      else if (DRAINED.test(thisWay(text))) return null; // what the can holds without its liquid is on the label
    }
    if (grams != null && has(food, 'bone') && !BONELESS.test(text) && (food.bones || BONES.test(text))) grams *= food.bone; // bought with its bones: what is eaten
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
    let head = wordsOf(plain);
    if (head[0] === 'dozen') { amount *= 12; head = head.slice(1); }
    if (amount > ((has(g, 'each') ? g.each : MOST_SMALL) <= SMALL_G ? MOST_SMALL : MOST_COUNTED) || ['pearl', 'boiler', 'cipollini'].some((w) => head.includes(w))) return null;
    let size = sizeIn(plain.toLowerCase()) || sizeIn(inBrackets);
    for (const [i, word] of head.slice(0, 5).entries()) {
      if (has(MORE_VOLUME, word)) return volumeG(amount, MORE_VOLUME[word], g, text);
      if (word === 'baguette' && head.includes('slice')) continue;
      if (word === 'inch' && !has(g, 'inch') && i && /^[0-9]+$/.test(head[i - 1])) continue; // "8 9-inch tortillas"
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
    if (has(T.own, key) && has(T.own[key], 'each') && size == null) return amount * T.own[key].each; // "60 mini marshmallows"
    for (const word of ['cherry', 'grape', 'roma', 'plum', 'baby', 'mini']) {
      if (!head.includes(word) || head[head.length - 1] === word) continue;
      const kind = { grape: 'cherry', plum: 'roma' }[word] || word;
      if (has(g, kind)) return amount * g[kind];
      if (word === 'baby' || word === 'mini') return has(g, size) && cucumber ? amount * g[size] : null;
    }
    if (has(g, size)) return amount * g[size];
    return has(g, 'each') ? amount * g.each : saidVolume(text, g);
  }

  const hardlyCounts = (food) => !!(food.trace || food.small);
  // Every food among the words hardly counts: "kosher salt and olive oil"
  function allSeasoning(list) {
    let words = list;
    while (words.length) {
      const found = phrase(words);
      if (!found) return words.every((w) => PLAIN.has(w) || SEASONING_PLAIN.has(w));
      if (!hardlyCounts(T.foods[found[0]])) return false;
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
  /** "1/2 tsp each onion powder, garlic powder and paprika" → one line for each food (kitchen.split_each). */
  function splitEach(line) {
    const text = P.normaliseLine(line);
    const found = EACH.exec(text.slice(0, 40));
    if (!found) return [line];
    const [amount, rest] = P.takeQuantity(text);
    const more = amount != null ? P.takeUnit(rest)[1] : '';
    if (amount == null || !/^each(?: of)?\b/i.test(more)) return [line];
    const parts = noBrackets(text.slice(found.index + found[0].length)).split(LIST).map((p) => p.replace(/^[ .]+|[ .]+$/g, ''))
      .filter((p) => wordsOf(p).some((w) => !PLAIN.has(w)));
    if (!parts.length || parts.some((p) => !phrase(wordsOf(p)))) return [line];
    return parts.map((p) => `${text.slice(0, found.index).trim()} ${p}`);
  }
  // The words fit a food of the table and the rest of the line says it is something else, so the person looks (kitchen._not_that)
  function notThat(parsed, food, key, grams) {
    const { unit, text } = parsed;
    const amount = parsed.amount || 0;
    const head = noBrackets(text).split(',')[0];
    if (VAGUE.test(head) || (OR_JAM.test(text) && !key.split(' ').some((w) => ['jam', 'marmalade', 'preserve'].includes(w)))) return true;
    const made = MADE_OF.exec(head);
    if (made && food.main && !wordsOf(made[0]).some((w) => key.split(' ').includes(w))) return true;
    const ml = amount * (has(ML, unit) ? ML[unit] : 0);
    return (key === 'vanilla' && ml > ML.tbsp * 3) || (key === 'chili' && ml > ML.cup / 2)
      || (key === 'pepper' && (unit == null || (grams != null && grams > 60))) || (key === 'chicken' && unit == null && grams != null && grams >= 900 * amount);
  }
  /** parseLine's answer → { fdc_id, sure, grams, leave_out, close } (kitchen.read_line). */
  function readLine(line) {
    let parsed = line;
    const part = parsed.amount == null ? PART_FROM.exec(parsed.text) : null;
    if (part) parsed = P.parseLine(parsed.text.slice(part[0].length));
    const swap = SWAP.exec(parsed.text);
    if (swap && parsed.amount == null) { // "juice of 1 lemon"
      const inner = P.parseLine(swap[3]);
      const kind = swap[1].toLowerCase() === 'juice' || (swap[2] || '').toLowerCase() === 'juice' ? 'juice' : 'zest';
      parsed = { ...inner, food_text: `${inner.food_text} ${kind}` };
    }
    const { text } = parsed;
    const silent = parsed.amount == null;
    const skip = { fdc_id: null, sure: true, grams: null, leave_out: true, close: false };
    if (NOT_FOOD.test(noBrackets(text)) || (silent && (P.isHeading(text) || text.replace(/[^A-Za-z]/g, '').length < 3))) return skip;
    let [fdcId, group, left, key] = findFood(parsed.food_text, parsed.note, text);
    if (fdcId == null && parsed.note) [fdcId, group, left, key] = findFood(parsed.note.split(/\bor\b/i).pop(), null, text); // "1 red, yellow, or orange bell pepper"
    let sure = group !== 'near' && !left.length && !TWO_FOODS.test(noBrackets(text));
    if (fdcId == null) return silent && UP_TO_YOU.test(text) ? skip : { ...skip, sure: false, leave_out: false };
    const bird = WHOLE_BIRD.exec(thisWay(text));
    if (key === 'chicken' && bird && (parsed.unit == null || has(MASS_G, parsed.unit)) && !BIRD_MEAT.test(bird[0])) { // "1.6 kg whole free-range chicken"
      key = 'whole chicken'; fdcId = T.words[key]; }
    let food = T.foods[fdcId];
    if (has(food, 'skin') && SKIN_ON.test(text)) { fdcId = food.skin; food = T.foods[fdcId]; }
    if (has(food, 'spoon') && (parsed.unit === 'tsp' || parsed.unit === 'tbsp')) { fdcId = food.spoon; food = T.foods[fdcId]; }
    if (has(food, 'tsp') && parsed.unit === 'tsp' && key === 'coriander' && !LEAFY.test(text)) { fdcId = food.tsp; food = T.foods[fdcId]; } // a teaspoon of "coriander" is the spice
    if ((food.dry || food.fresh) && (parsed.unit === 'can' || CANNED.test(noBrackets(thisWay(text)).split(',')[0]))) sure = false; // "1 can adzuki beans" for dry beans
    const close = group === 'close';
    if (silent) {
      const out = UP_TO_YOU.test(text) || (hardlyCounts(food) && allSeasoning(left));
      return { fdc_id: fdcId, sure: sure || out, grams: null, leave_out: out, close };
    }
    let grams = lineGrams(parsed, food, key);
    if (grams != null) {
      grams = round2(grams);
      if (!(grams > 0 && grams <= 50000)) grams = null;
    }
    if (notThat(parsed, food, key, grams)) sure = false;
    let mine = thisWay(text);
    if (parsed.unit != null && BIRD_MEAT.test(mine) && !food.bones) mine = ''; // "3 cups shredded rotisserie chicken" has no bones
    if (WHOLE_BIRD.test(mine) && parsed.unit == null && !food.bones) { // USDA's weight is for one breast, and a bird's own weight has its bones
      sure = false;
      if (!brackets(text).some((m) => massIn(m[1]))) grams = null;
    } else if (WHOLE_BIRD.test(mine) && has(MASS_G, parsed.unit) && grams != null && grams < LEAST_BIRD_G) { sure = false; grams = null;
    } else if (BONES.test(mine) && !has(food, 'bone')) sure = false; // the weight has the bones in it: the person says how much is eaten
    return { fdc_id: fdcId, sure, grams, leave_out: grams == null && sure && !!food.trace, close };
  }

  /** Where most lines of a recipe have an amount, a line without one ("white rice") is something to serve with it: left out, and the
      screen says so. Meat and fish are still asked about (kitchen.up_to_the_cook). Changes the answers in place. */
  function upToTheCook(parsed, read) {
    if (parsed.length < 3 || parsed.filter((p) => p.amount != null).length * 2 < parsed.length) return;
    parsed.forEach((line, i) => {
      const answer = read[i];
      if (line.amount != null || answer.leave_out || /[0-9]/.test(line.text) || (T.foods[answer.fdc_id] || {}).main) return;
      Object.assign(answer, { sure: true, grams: null, leave_out: true });
    });
  }

  // For the lines AI fills in (js/views/recipe_import.js); the server never asks these.
  /** "1 can adzuki beans" and dry beans: a can's weight is of cooked food. */
  const dryForCan = (text, name) => CANNED.test(noBrackets(text).split(',')[0]) && /\bdry\b|\bdried\b/i.test(name);
  /** The weight on the line has bones in it. */
  const hasBones = (text) => BONES.test(text) || WHOLE_BIRD.test(text);
  /** The table is sure which food the line means, whatever it says of the amount. */
  function knowsFood(parsed) {
    const [id, group, left] = findFood(parsed.food_text, parsed.note, parsed.text);
    return id != null && group !== 'near' && !left.length && !TWO_FOODS.test(noBrackets(parsed.text));
  }
  KH.recipeKitchen = { readLine, upToTheCook, splitEach, lineServings, sameFood, knowsFood, dryForCan, hasBones, PLAIN };
})();
