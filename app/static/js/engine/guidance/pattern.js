/* Kidney Diet Log — meal guidance: how a person eats, everything, no meat (pescatarian), or no meat and no fish (vegetarian).
   Twin of app/guidance/pattern.py, which explains the rules; tests/guidance/test_pattern.py asks both about the same names.
   It goes by the food's name and group, so it can be wrong, and it is never an allergy filter. A food for treating a low is never
   left out. Plain script; needs rules.js. KH.guidanceEngine.pattern = { holds, fits, skippedIds, typical, outOfPlace, grapefruit, WORDS, NO_GRAPEFRUIT }. */
(function (root) {
  'use strict';
  const KH = root.KH || (root.KH = {});
  const GE = KH.guidanceEngine || (KH.guidanceEngine = {});
  const WORDS = { pescatarian: 'Pescatarian: no meat or poultry; fish is fine.', vegetarian: 'Vegetarian: no meat, poultry or fish.' };
  const NO_GRAPEFRUIT = 'No grapefruit, pomelo, tangelo or Seville orange: it does not mix with a medicine.';
  const GRAPEFRUIT = /\b(grape ?fruits?|pomelos?|pummelos?|tangelos?|minneolas?|(seville|sour|bitter) oranges?|oranges?, (seville|sour|bitter)|marmalade)\b/;
  const PLANT = new RegExp('\\b(vegetarian|vegan|veggie|meatless|meat[- ]free|plant[- ]based|fishless|sin carne|tofu|tempeh|seitan|falafel|beyond (meat|'
    + 'burger|beef|sausage)|impossible (meat|burger|beef|sausage)|(garden|(black )?bean|lentil|chickpea|mushroom|soy) burgers?|'
    + 'meat (substitute|alternative|analogue|extender)s?|(imitation|soy) (bacon|sausage|chicken|beef|meat)|(bacon|sausage|chicken|'
    + 'beef)( bits)?, (imitation|soy))\\b');
  const OTHER = new RegExp('\\b(hamburger|burger|hot ?dog|steak|sausage)( or [a-z ]+?)? (buns?|rolls?)\\b|\\b(buns?|rolls?), (hamburger|burger|'
    + 'hot ?dog)( or [a-z ]+)?|\\bsteak (sauce|fries|seasoning)\\b|\\bduck sauce\\b|\\b(coconut|nut) meats?\\b|\\b(chicken|duck|goose|'
    + 'turkey|quail) eggs?\\b|\\beggs?, (chicken|duck|goose|turkey|quail)\\b|\\bcrab ?apples?\\b|\\boyster (mushrooms?|crackers?)\\b|'
    + '\\bmushrooms?, oyster\\b|\\bswedish fish\\b|\\b(peanut|almond|cashew|nut) butter\\b', 'g');
  const CRAB_MEAT = new RegExp('\\b(crab|lobster|clam|fish) ?meat\\b|\\bcod liver\\b', 'g');
  const MEAT = new RegExp('\\b(meats?|beef|steaks?|veal|lamb|mutton|pork|ham|bacon|sausages?|salami|pepperoni|prosciutto|pancetta|chorizo|bologna|mortadella|'
    + 'bratwursts?|kielbasa|andouille|liverwurst|frankfurters?|hot ?dogs?|corn ?dogs?|jerky|meatballs?|meatloaf|chicken|turkey|duck|'
    + 'goose|poultry|venison|bison|rabbit|liver|pastrami|brisket|(spare|short|back)[ -]?ribs|hamburgers?|cheeseburgers?|burgers?|'
    + 'goat (meat|curry|stew)|curry goat|carne|carnitas|barbacoa|birria|al pastor|pollo|gyros?|shawarma|schnitzel|bolognese|'
    + 'buffalo wings|lard|tallow|gelatine?|jell-?o|marshmallows?|gummy|gummies)\\b');
  const FISH = new RegExp('\\b(fish|seafood|salmon|lox|tuna|cod|tilapia|haddock|pollock|flounder|halibut|trout|catfish|mackerel|sardines?|anchov(y|ies)|'
    + 'herring|snapper|swordfish|mahi|sea bass|shrimps?|prawns?|crab|lobster|clams?|oysters?|scallops?|mussels?|squid|calamari|octopus|'
    + 'eel|caviar|surimi|crayfish|crawfish|ceviche|worcestershire|caesar)\\b');
  const EGG = /\b(eggs?|omelets?|omelettes?|frittata)\b/;

  // When a food is usually eaten (note 06 F10): 'breakfast', 'main' (lunch or dinner) or null.
  const BREAKFAST = /\b(cereals?|oatmeal|porridge|granola|muesli|cream of wheat|grits|pancakes?|waffles?|french toast|breakfast|overnight oats)\b/;
  const NEITHER = /\b(cookies?|buns?|syrup|sauce|jerky|bars?)\b/;
  const ANY_TIME = /\b(breakfast|eggs?|omelets?|omelettes?|frittata|bacon|sausages?|ham|lox|smoked salmon|quiche|hash browns?|cakes?|cereals?|crackers?|crisps?|milk|pudding|broth|bouillon)\b/;
  const MAIN = /\b(soups?|stews?|chili|chowder|ramen|noodles?|pasta|spaghetti|macaroni|lasagna|ravioli|pizza|burgers?|hamburgers?|cheeseburgers?|hot ?dogs?|nuggets?|tacos?|burritos?|nachos|enchiladas?|curry|stir[- ]fry|casserole|pot pie|egg rolls?|sushi|meatloaf|meatballs?|rice|couscous|french fries|onion rings?|coleslaw|potato salad|sandwich|sub sandwich)\b/;
  const seen = new Map();
  function typical(name, category) {
    const key = `${name}|${category}`;
    if (seen.has(key)) return seen.get(key);
    const text = String(name).toLowerCase();
    let when = null;
    if (NEITHER.test(text)) when = null;
    else if (BREAKFAST.test(text)) when = 'breakfast';
    else if (!ANY_TIME.test(text.replace(/\begg (rolls?|noodles?)\b/g, ' noodles ')) && (MAIN.test(text) || ['Meat, Poultry & Eggs', 'Fish & Seafood'].includes(category))) when = 'main';
    if (seen.size > 8000) seen.clear();
    seen.set(key, when);
    return when;
  }
  function outOfPlace(name, category, meal) {
    const early = meal === 'breakfast' || meal === 'snack';
    const when = typical(name, category);
    return when === 'main' ? early : when === 'breakfast' ? !early : false;
  }

  // What the food's name and group say is in it: 'meat' (poultry and gelatin too), 'fish' (shellfish too), both or neither.
  function holds(name, category) {
    const whole = String(name).toLowerCase();
    if (PLANT.test(whole)) return new Set();
    const text = whole.replace(OTHER, ' ');
    const out = new Set();
    if (MEAT.test(text.replace(CRAB_MEAT, ' ')) || (category === 'Meat, Poultry & Eggs' && !EGG.test(whole))) out.add('meat');
    if (FISH.test(text) || category === 'Fish & Seafood') out.add('fish');
    return out;
  }
  function fits(pattern, name, category) {
    if (!Object.hasOwn(WORDS, pattern || '')) return true;
    const found = holds(name, category);
    return !found.has('meat') && (pattern === 'pescatarian' || !found.has('fish'));
  }
  const grapefruit = (name) => GRAPEFRUIT.test(String(name).toLowerCase());
  // The foods that suggestions leave out for this way of eating. Never one for treating a low.
  function skippedIds(pattern, noGrapefruit, foods) {
    if (!Object.hasOwn(WORDS, pattern || '') && !noGrapefruit) return [];
    return [...foods].filter((f) => !f.hypo && (!fits(pattern, f.name, f.category) || (noGrapefruit && grapefruit(f.name)))).map((f) => f.id);
  }

  GE.pattern = { holds, fits, skippedIds, typical, outOfPlace, grapefruit, WORDS, NO_GRAPEFRUIT };
})(typeof window !== 'undefined' ? window : globalThis);
