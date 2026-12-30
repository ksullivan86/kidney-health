"""An ingredient line → the food recipes mean by it, and what the line weighs. Pure, offline.

The words and weights are in ``data/recipe_foods.json``: about 500 cooking ingredients by the words recipes use for them, with USDA's
weights of a cup, a slice, "1 medium" and so on (``scripts/recipe_ingredients.py`` lists them, ``scripts/build_food_db.py`` writes
the file). :func:`read_line` answers::

    {"fdc_id": 170000, "sure": True, "grams": 220.0, "leave_out": False, "close": False}

* ``sure``: every word of the line that names a food was understood, so the person is not asked to check it.
* ``close``: the food is the closest one USDA has ("panko" is dry bread crumbs). It is counted, and the screen says so.
* ``grams``: what the line weighs, or ``None`` when it does not say or USDA has no weight for that measure. Never a guess.
* ``leave_out``: a line with no amount whose food hardly counts: a seasoning ("salt to taste"), or a food that is ``small`` in the table
  ("olive oil", "lettuce"). It is not counted, and the screen says so.

A line whose food is not in the table answers ``fdc_id: None``; the app then uses the person's own food search and asks.

Its JavaScript twin is ``app/static/js/engine/recipe_kitchen.js``, pinned by ``tests/data/recipe_kitchen_vectors.json``.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import parse as P

TABLE = Path(__file__).resolve().parents[2] / "data" / "recipe_foods.json"

# Words around a food that do not change which food it is.
PLAIN = frozenset(P.words_of(
    "fresh freshly large medium small extra big jumbo mini chopped diced minced sliced grated shredded peeled crushed finely fine roughly coarsely coarse "
    "thinly thin thickly thick cut cubed cubes pieces piece chunks chunk halved half halves quartered quarters trimmed rinsed drained packed firmly lightly loosely "
    "softened soft melted beaten boneless skinless skin bone bone-in skin-on uncooked raw organic ripe firm clove cloves sprig sprigs handful pinch dash heaping heaped "
    "level scant generous generously good quality can cans canned tin tinned jar jarred bottle package packages packet bunch bunches head heads stalk stalks stick sticks "
    "slice slices strip strips rib ribs fillet fillets ear ears bulb block inch inches cm few some more plus about approximately optional divided room temperature cold "
    "warm hot chilled cool toasted lightly crumbled squeezed cracked ground pure best your favorite favourite any kind type style or in into with without for to taste "
    "garnish serving serve sprinkling sprinkle drizzle drizzling dusting greasing brushing frying cooking needed as if desired like such each whole leaf leaves "
    "washed pitted seeded deseeded cored stemmed cleaned deveined tails removed free range pasture raised grass fed unpeeled julienned "
    "torn snipped zested juiced prepared store bought homemade frozen thawed defrosted additional separated sifted leftover well very just "
    "knob thumb sized size wedge wedges shelled roasted unsalted salted natural plain premium high regular real baby young tender new long "
    "head crown floret florets container bag box g ml oz ounce ounces pound pounds lb cup cups tablespoon tablespoons teaspoon teaspoons tbsp tsp gram grams kg"))
# Names on the packet and words of the writer that say nothing about the food.
PLAIN |= frozenset(P.words_of(
    "simply nature simplynature mccormick gourmet kikkoman naturally brewed diamond crystal morton maldon goldn plump lifeway kirkland trader joe bob mill king arthur "
    "farm farms cage happy egg co tb tbs t c x unit units item items temp temperature nice lovely i use used my we our you can see note notes recipe above below required "
    "variety old fashioned style day everyday tiny little several couple whole intact stem on only part parts end ends top tops bottom cook cooked at refrigerated chunky shaved ribbon ribbons "
    "pint pints quart quarts gallon gallons punnet serving servings portion portions equal approx or mashed smashed broken bashed bruised grass-fed wild caught sustainable certified "
    "dice rasher rashers picked patted wiped scrubbed shucked hulled husked quarter quarters third thirds crushed flat back light handfuls bite wedge splash drizzle glug dollop scoop square squares"))
# Colours, moods and more makers. "red onion" and "white beans" are in the table and are found first.
PLAIN |= frozenset(P.words_of(
    "red yellow purple pink golden gold orange green white rainbow colored coloured colorful tart crisp clover acacia flaky fluffy smooth velvety creamy mature tasty mild sharp info med sm lrg pcs "
    "unbleached blanched warmed whisked boiling boiled loaf sheet bar brick log wheel tub pot nub shaving shavings crumble crumbles dozen giant spoon seedless hearty rustic split segment segments "
    "flesh english persian hothouse campari vine campari bell each total weight weighing around roughly count gently tightly pressed drain rinse chop slice dice mince peel grate optional pasteurized "
    "lurpak cabot shamrock quaker duncan hines beth blends blend primal inspired sizzlefish naked marzetti mazola pam crisco land lake philadelphia hellmann heinz delallo barilla bertolli swanson "
    "pillsbury nestle toll house ghirardelli hershey baker mccann mission goya ro tel bush progresso muir glen sargento kraft tillamook crystal knorr maggi pompeian colavita carapelli frontier simply organic "
    "available deli counter also called known variety preference choice preferred usual thinner lengthwise crosswise diagonal diagonally bias matchstick matchsticks cubed bitesize lean refrigerator pre "
    "sub ok okay leaving left over yolk-free tail-on peel-on shell stringed strings string removed removing reserve reserved separate separately heaping zest season start bit add gr ozs pkt pkts sachet sachets envelope envelopes kilo unbaked prebaked cooled cooling uncut average massive huge short regular brand frank rao friendly bought ready made adjust original orginal chinese recipetin family untoasted winter slices melt melts traditional classic authentic center centre pale crusher unsweetened healthy grainy moon moons secret private reserve wide unpitted spicy combination combo eight ten mouth jumbo medium-size consistency lower colossal grater keep gorgeous beautiful lovely crunchy crushed"))
PLAIN |= frozenset(P.words_of(
    "pc pkg pack lg carton tube basic simple easy early harvest grade sashimi rough round rounds disc discs tablet stoned eating sturdy buttery shaped grind shake swish squeeze "
    "excess fully special strong unrefined refined navel jersey royal one their its so but my out up pete gerry el paso blue diamond haa juicy tossed stirred meaty fast super homestyle "
    "spooned leveled stone higher welfare better meyer globe jarred fillet filet spiral uncured kid kids slightly unsulfured aluminum section sections tip tips"))
# Said of a seasoning, these change nothing that counts. Of another food they might ("sweet", "smoked"), so the person looks.
SEASONING_PLAIN = frozenset(P.words_of(
    "grain flake flakes powder powdered sweet indian kashmiri hungarian spanish american italian mexican turkish greek thai ceylon mild smoked blend seed seeds pod pods stick granule granules kosher sea table iodized "
    "rubbed tellicherry black brown spice spices seasoning herb herbs crumbled crushed garden california himalayan light dark mix"))
# Kinds that do change the food. With the table's own entry they match ("dried basil"); without one the person looks.
CHANGES = frozenset(("dry", "dried", "cooked", "light", "canned"))
_CUT = re.compile(r"\bor\b|/|\bsuch as\b|\blike\b|\bplus\b|\bfor\b|\bto\b|\bas needed\b|\bif\b|\bfrom\b|\babout\b|\bpreferably\b|\bat room\b|\buntil\b|(?<!-)\bcut (?:in|into|to|crosswise|lengthwise|on)\b|"
                  r"\bin (?:their|its) (?:own |natural )?juices?\b|\bfollowing\b|\baccording\b|\bas per\b|\bnot\b|\bmixed with\b|\bbeaten with\b|\bwhisked with\b|\bi use\b|\bi used\b|\s-\s|\s–\s|;|:|\*|\+|\||\[", re.IGNORECASE)
_PART_FROM = re.compile(r"^(?:the )?(?:kernels|arils|seeds|leaves|florets|meat) (?:from|of) (?=(?:[0-9]|an? |one |two |three |half ))", re.IGNORECASE)  # "kernels from 1 ear corn"
_SWAP = re.compile(r"^(?:the )?(?:(?:finely )?grated |fresh(?:ly)? (?:squeezed )?)?(juice|zest|rind|peel)(?: (?:and|or) (juice|zest))?(?: ?\([^()]*\))? ?(?:of|from) (.*)$", re.IGNORECASE)
_SIZE_WORDS = frozenset(("small", "medium", "large"))
_CANNED = re.compile(r"\b(?:cans?|canned|tins?|tinned)\b", re.IGNORECASE)
_JAR = re.compile(r"\bjars?\b", re.IGNORECASE)  # beans in a jar have a liquid too
_JUICED = re.compile(r"\bjuice", re.IGNORECASE)
_SHARED = re.compile(r"\bhalf\b|\bslice|\bwedge|\brounds?\b", re.IGNORECASE)  # "2 lemons (1 juiced, 1 sliced)" is not all juice
_ZEST = re.compile(r"\bzest", re.IGNORECASE)
_NOTE_KIND = re.compile(r"\b(cooked|dried|frozen|hard[- ]boiled|unsweetened|full[- ]fat|low[- ]fat|fat[- ]free|non-?fat)\b", re.IGNORECASE)
_NOT_KIND = re.compile(r"\b(?:uncooked|un-cooked|not cooked|pre-cooked)\b", re.IGNORECASE)
# "mushrooms (washed and dried with paper towel)" are not dried mushrooms.
_WIPED_DRY = re.compile(r"\b(?:wash|rins|clean|patt?|spun|wip|scrubb|hull|trimm|drain|peel|and|then|well|thoroughly|gently)(?:ed)?,? (?:and )?dr(?:ied|y)\b(?! (?:fruit|herb|cranberr|cherr|mushroom|bean|pasta|bread|yeast|mustard))|"
                        r"\bdried (?:with|on|well|off|thoroughly|completely|using|in)\b", re.IGNORECASE)
# In a note after the food: "chicken stock, low sodium". Not when it is what somebody else may use ("or low sodium").
_LOW_SODIUM = re.compile(r"(?<!or )(?<!if )(?<!use )(?<!using )(?<!than )(?<!for )(?<!not )\b(?:low(?:er)?[- ](?:in )?(?:sodium|salt)|reduced[- ](?:sodium|salt)|(?:salt|sodium)[- ]reduced|no[- ](?:added[- ])?salt|no[- ]salt[- ]added|unsalted|salt[- ]free)\b(?! (?:if|or regular))", re.IGNORECASE)
_NO_SALT = re.compile(r"\bno[- ](?:added[- ])?salt|\bno[- ]salt[- ]added|\bunsalted\b|\bsalt[- ]free\b", re.IGNORECASE)
_OTHER = re.compile(r"\bor\b|\binstead\b|\bif\b|\bsubstitute|\bsub\b", re.IGNORECASE)  # what comes after it is another way to do it
_PAREN = re.compile(r"\(([^()]*)\)")
_BONES = re.compile(r"\bbone[- ]?in\b|\bon the bone\b", re.IGNORECASE)
_BONELESS = re.compile(r"\bboneless\b|\bbone removed\b|\bdeboned\b", re.IGNORECASE)
_SKIN_ON = re.compile(r"\bskin[- ]?on\b|\bwith (?:the )?skin\b", re.IGNORECASE)
_WHOLE_BIRD = re.compile(r"\b(?:whole|rotisserie|roaster|barbecued)\s+(?:[\w-]+\s+){0,3}(?:chickens?|turkeys?|ducks?)\b(?!\s+(?:breast|thigh|leg|wing|drum))", re.IGNORECASE)
_ABOUT = re.compile(r"^(?:about|approx(?:imately|\.)?|around|roughly|~|each about|total|weighing)\s*", re.IGNORECASE)
_WEIGHS = re.compile(r"\b(?:about|approx(?:imately|\.)?|around|roughly|weighing) (?=[0-9])", re.IGNORECASE)
_ONLY_MASS = re.compile(r"^\s*(?:about |approx\.? |~ ?)?[0-9][0-9./ ]*(?:g|grams?|oz|ounces?|lbs?|pounds?|kg)\.?(?: total)?\s*(?:/.*)?$", re.IGNORECASE)
_HALF_A = re.compile(r"^half (?:of )?(?:an? |one )?", re.IGNORECASE)  # "half of a medium red onion"
# The food's name is only part of what the line says: "gammon or ham stock", "chicken or turkey andouille sausage", "optional add-ins: …".
_MADE_OF = re.compile(r"\bor\b[^,(]*\b(?:stock|broth|sausages?|gravy|bacon|meatballs?|soup)\b", re.IGNORECASE)
_VAGUE = re.compile(r"\b(?:add[- ]ins?|mix[- ]ins?|something)\b", re.IGNORECASE)
_OR_JAM = re.compile(r"\([^()]*\bor\b[^()]*\b(?:jam|marmalade|preserves)\b", re.IGNORECASE)  # "1/3 cup orange (apricot or pineapple marmalade)"
_MASS_EACH = re.compile(r"((?<![0-9])(?:[0-9]{1,4} )?[0-9]{1,5}(?:[./][0-9]{1,3})? ?-?(?:g|grams?|oz|ounces?|lbs?|pounds?)\b)[^,(;0-9]{0,25}\beach\b", re.IGNORECASE)
_PLUS = re.compile(r"^(?:plus|\+|and|&)\s+", re.IGNORECASE)
_DRAINED = re.compile(r"\bdrained\b", re.IGNORECASE)
_LEAFY = re.compile(r"\b(?:fresh|freshly|lea(?:f|ves)|chopped|stems?|roots?|sprigs?|minced)\b", re.IGNORECASE)
_BIRD_MEAT = re.compile(r"\b(?:cooked|shredded|pulled|meat|breasts?|leftover|diced|cubed|chopped)\b", re.IGNORECASE)
CITRUS = frozenset(("lemon", "lime", "orange"))
# The recipe gives no amount and says why: it is up to the cook, so the line is left out instead of asked about.
_UP_TO_YOU = re.compile(r"\b(?:for|to) (?:serv|garnish|top|dust|greas|brush|fry|sprinkl|drizzl|roll|decorat|finish|coat|taste|deep|shallow|the pan)|\boptional|\bas (?:needed|required|desired)|"
                        r"\bif (?:needed|desired)|\bgarnish|\btoppings?\b|\bdesired\b|\bof (?:your )?choice", re.IGNORECASE)
# "1 tsp each salt, cumin and paprika": more on the line than one food and one amount.
_TWO_FOODS = re.compile(r"^[0-9./ ]+(?:[a-z]+\.? )?each\b", re.IGNORECASE)
_EACH = re.compile(r"\beach(?: of)?\b:?", re.IGNORECASE)
_LIST = re.compile(r",|;|\+|&|\band\b", re.IGNORECASE)
# Things on an ingredient list that nobody eats, or that hold nothing.
_NOT_FOOD = re.compile(r"\b(?:(?:food|gel) (?:colou?r(?:s|ing)?|dyes?)|cheesecloth|cocktail (?:stirrers?|strainers?|picks?)|martini glass(?:es)?|craft sticks?|paper straws?|trifle dish|muffin tin|cake pans?|skewers?|toothpicks?|parchment|baking paper|aluminum foil|foil|kitchen twine|twine|cupcake liners?|thermometer|piping bag|baking dish|roasting pan|"
                       r"slow cooker|instant pot|ice cubes?|popsicle sticks?|edible flowers?|liquid smoke|xanthan gum|guar gum|candy eyes|citric acid|cooler)\b", re.IGNORECASE)

SIZES = (("extra large", "extra large"), ("extra-large", "extra large"), ("jumbo", "jumbo"), ("large", "large"), ("medium", "medium"), ("small", "small"), ("big", "large"))
# Measure words a line can use for one of something. A food without a USDA weight for the word gets no amount.
COUNTS = frozenset(("stick", "stalk", "rib", "sprig", "bunch", "head", "leaf", "ear", "cob", "clove", "slice", "strip", "rasher", "spear", "wedge", "cube", "envelope", "packet",
          "package", "pkg", "pkt", "sachet", "block", "brick", "sheet", "bulb", "can", "tin", "bottle", "carton", "floret", "square", "shot", "link", "fillet", "filet", "ring", "bag", "jar", "box",
          "container", "handful", "baguette", "bowl", "knob", "inch", "cm", "loaf", "rack", "piece", "pat", "drop", "splash", "drizzle", "glug", "chunk", "scoop",
          "dollop", "punnet", "tub", "bar", "half", "thumb", "pack", "log", "ball", "wheel", "round", "tube", "sleeve", "bouquet", "batch", "recipe", "serving", "portion"))
SAME_COUNT = {"tin": "can", "packet": "package", "pkg": "package", "pkt": "package", "sachet": "package", "pack": "package", "rasher": "slice", "filet": "fillet"}
# One of these is one of the food where the table has no weight of its own for the word ("1 head cauliflower").
ONE_OF = frozenset(("stalk", "rib", "head", "ear", "cob", "bulb", "fillet", "link", "sheet"))
CUP_WORDS = (("chopped", "chopped"), ("diced", "diced"), ("cubed", "cubes"), ("cubes", "cubes"), ("sliced", "sliced"), ("shredded", "shredded"), ("grated", "grated"),
             ("crumbled", "crumbled"), ("crushed", "crushed"), ("mashed", "mashed"), ("ground", "ground"), ("flour", "ground"), ("meal", "ground"), ("whole", "whole"), ("halves", "halves"),
             ("halved", "halves"), ("slivered", "slivered"), ("packed", "packed"), ("leaves", "leaves"))
# A cup kind stands in for a close one USDA does not list.
CUP_NEAR = {"diced": ("cubes", "chopped"), "cubes": ("diced", "chopped"), "chopped": ("diced",), "grated": ("shredded",), "shredded": ("grated",)}
ML = P.VOLUME_ML
PINCH_ML = ML["tsp"] / 16
MORE_VOLUME = {"pint": ML["cup"] * 2, "quart": ML["cup"] * 4, "gallon": ML["cup"] * 16}
MAX_PHRASE = 6
MOST_COUNTED = 40  # "600 tomatoes": more of a thing than a recipe counts, so the line meant something else
MOST_SMALL, SMALL_G = 150, 12  # but 72 mini marshmallows or 60 wonton wrappers are fine
LEAST_BIRD_G = 500  # "1 - 3 pound chicken" is one chicken of 3 pounds, not a pound of it


@lru_cache(maxsize=1)
def table() -> dict[str, Any]:
    return json.loads(TABLE.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- #
# Which food
# --------------------------------------------------------------------------- #


def _phrase(words: list[str]) -> tuple[int, str, int, int] | None:
    """The longest run of ``words`` in the table, the last one of equals: ``(fdc_id, group, start, length)``. ``group`` is "words", "close"
    (USDA's closest food, counted) or "near" (a stand-in the person looks at)."""
    t = table()
    for length in range(min(MAX_PHRASE, len(words)), 0, -1):
        for start in range(len(words) - length, -1, -1):
            key = " ".join(words[start:start + length])
            for group in ("words", "close", "near"):
                if key in t[group]:
                    return t[group][key], group, start, length
    return None


def _named(text: str) -> list[str]:
    """The words of the food a line names, with "A or B" read as A: "red or yellow onion" is red onion, "fresh or frozen corn" is
    frozen corn, "chicken or vegetable broth" is chicken broth."""
    cut = _CUT.search(text)
    while cut and not set(P.words_of(text[:cut.start()])) - _SIZE_WORDS:  # "small to medium lettuce leaves"
        text = text[cut.end():]
        cut = _CUT.search(text)
    if cut is None:
        return P.words_of(text)
    first = P.words_of(text[:cut.start()])
    if cut.group(0).lower() not in ("or", "/"):
        return first
    rest = text[cut.end():]
    if _phrase(first) is None:  # "Diamond Crystal or 3/4 tsp. Morton kosher salt": the food comes after the second amount
        rest = P.take_unit(P.take_quantity(rest.strip())[1])[1]
    later = _CUT.search(rest)
    second = P.words_of(rest[:later.start()] if later else rest)
    found = _phrase(first)
    if found is None and second == ["water"]:  # "jackfruit in brine or water" is not water
        return first
    rest_found = _phrase(second)  # "grated or shredded parmesan cheese" is parmesan cheese, not grated cheese
    for size in (2, 1):  # "long grain or basmati brown rice" is long grain brown rice
        both = [*first, *second[-size:]]
        got = _phrase(both) if len(second) >= size else None
        if got and got[2] + got[3] == len(both) and got[3] > size and (found is None or got[3] > found[3]) and not (found is None and rest_found and rest_found[3] >= got[3]):
            return both
    return first if found else second


def _is_plain(word: str, food: dict[str, Any]) -> bool:
    if word in CHANGES:
        return (word in ("dry", "dried") and bool(food.get("trace") or food.get("dry"))) or word in food.get("is", ())
    return word in PLAIN or (bool(food.get("trace")) and word in SEASONING_PLAIN)


def one_line(text: str) -> str:
    """Brackets in brackets as one pair: "(juiced, (2 Tbsp))" → "(juiced, 2 Tbsp)"."""
    return re.sub(r"\(([^()]*)\(([^()]*)\)([^()]*)\)", r"(\1\2\3)", text)


def this_way(text: str) -> str:
    """The line without what it says after "or" or "if": "2 tomatoes (or one 14 oz can)" is two fresh tomatoes."""
    names = P.words_of(P.take_quantity(text)[1])
    for cut in _OTHER.finditer(text):
        before = text[:cut.start()].rstrip()
        if len(P.words_of(P.take_quantity(before)[1])) > (0 if before.endswith("(") else 1) or len(names) < 3:
            return text[:cut.start()]
    return text


def find_food(food_text: str, note: str | None, text: str) -> tuple[int | None, str, list[str], str]:
    """``(fdc_id, group, other words, the table's words for it)`` (see :func:`_phrase`; the line is sure when ``group`` is not "near" and no words are left) for a line's food words, the note after its comma and the whole line."""
    words = _named(P.no_brackets(food_text or "").strip())
    said = f"{note or ''} {food_text or ''} {' '.join(m.group(1) for m in _PAREN.finditer(this_way(one_line(text))))}"
    fruit = [w for w in words if w not in PLAIN or w in CITRUS]
    if fruit and fruit[-1] in CITRUS and not _SHARED.search(said):  # "1 lime (juiced)", "1 orange zested"
        if _JUICED.search(said):
            words = [*fruit, "juice"]
        elif _ZEST.search(said):
            words = [*fruit, "zest"]
    mine = this_way(text)
    kinds = [] if _NOT_KIND.search(mine) else [m.group(1).lower() for m in _NOTE_KIND.finditer(_WIPED_DRY.sub(" ", mine))]
    if _CANNED.search(mine):
        kinds.append("canned")
    if _LOW_SODIUM.search(text):
        kinds.append("unsalted" if _NO_SALT.search(text) and {"broth", "stock"} & set(words) else "low sodium")
    best = _phrase(words)
    kind_words: list[str] = []
    for kind in kinds:
        extra = P.words_of(kind)
        tail = [w for w in words if w not in extra]
        for skip in range(len(tail)):  # "cooked, shredded chicken": the kind goes in front of the food's own words
            other = _phrase([*extra, *tail[skip:]])
            if other and other[2] == 0 and other[3] > len(extra) and (best is None or other[3] > best[3] or (other[3] == best[3] and best[1] == "near")):
                best = (other[0], other[1], len(extra) + skip, other[3] - len(extra))
                words, kind_words = [*extra, *tail], extra
                break
    if best is None:
        return None, "near", words, ""
    fdc_id, group, start, length = best
    key = " ".join([*words[:len(kind_words)], *words[start:start + length]])
    food = table()["foods"][str(fdc_id)]
    used = set(range(start, start + length)) | set(range(len(kind_words)))
    said = {words[i] for i in used}  # "1 garlic clove, roughly 2 garlic cloves"
    left = [w for i, w in enumerate(words) if i not in used and w not in said and not w.isdigit() and not _is_plain(w, food)]
    if "full" in left and "fat" in left and not food.get("lean"):  # "full-fat sour cream" is what USDA's sour cream is
        left = [w for w in left if w not in ("full", "fat")]
    if left or group == "near":  # "canned red kidney beans": again without the words that say nothing
        bare = [w for w in words if w not in PLAIN and not w.isdigit()]
        again = _phrase(bare)
        if again and again[3] == len(bare) and again[3] > length and again[1] != "near":
            return again[0], again[1], [], " ".join(bare)
    return fdc_id, group, left, key


# --------------------------------------------------------------------------- #
# How much
# --------------------------------------------------------------------------- #


def _mass_in(text: str) -> float | None:
    """Grams of a weight that is the whole of ``text`` or its start: ``about 1 1/2 pounds``, ``120g``."""
    size, rest = P.take_quantity(_ABOUT.sub("", P.normalise_line(text).lstrip(" ,;")))
    if size is None:
        return None
    rest = rest[1:].lstrip() if rest.startswith("-") else rest
    unit, _ = P.take_unit(rest)
    return size * P.MASS_G[unit] if unit in P.MASS_G else None


def _volume_g(amount: float, ml: float, g: dict[str, float], text: str) -> float | None:
    cups = amount * ml / ML["cup"]
    low = text.lower()
    if ml >= ML["cup"] - 0.01 or re.search(r"\b(?:flour|meal)\b", low):
        for word, kind in CUP_WORDS:
            if re.search(rf"\b{word}\b", low):
                for name in (kind, *CUP_NEAR.get(kind, ())):
                    if f"cup {name}" in g:
                        return cups * g[f"cup {name}"]
    if "cup packed" in g and re.search(r"(?<!loosely )(?<!lightly )\bpacked\b", low):  # "2 tbsp packed brown sugar"
        return cups * g["cup packed"]
    if ml <= ML["tsp"] + 0.01 and "tsp" in g:
        return amount * ml / ML["tsp"] * g["tsp"]
    if ml <= ML["tbsp"] + 0.01 and "tbsp" in g:
        return amount * ml / ML["tbsp"] * g["tbsp"]
    return cups * g["cup"] if "cup" in g else None


def _size_in(text: str) -> str | None:
    """The first size word of ``text``: "medium or 3 large" is medium."""
    found = [(m.start(), -len(word), key) for word, key in SIZES if (m := re.search(rf"\b{word}\b", text))]
    return min(found)[2] if found else None


def _one_each(mass: float, amount: float, food: dict[str, Any], text: str) -> bool:
    """"4 strip steaks (7 ounces, 1 inch thick)": shared out, the weight is far too little for four, and it is right for one."""
    g = food["g"]
    known = g.get(_size_in(text.lower()) or "each", g.get("each"))
    return bool(food.get("main")) and known is not None and amount > 1 and mass / amount < 0.35 * known and 0.4 * known <= mass <= 1.3 * known


def line_grams(parsed: dict[str, Any], food: dict[str, Any], key: str = "") -> float | None:
    """What a read line weighs, for a food of the table. ``key``: the table's words the line used, for a kind with weights of its own
    ("mini marshmallow", "broccolini")."""
    amount, unit, text = parsed["amount"], parsed["unit"], parsed["text"]
    g = food["g"]
    own = table()["own"].get(key)
    if own is not None:
        g = {**{k: v for k, v in g.items() if k.startswith(("cup", "tbsp", "tsp"))}, **own}
    if amount is None or not amount > 0:
        return None
    low = text.lower()
    plain = P.no_brackets(P.take_quantity(text)[1]).split(",", 1)[0]  # without "(…)" and ", cut into large pieces"
    plain = _HALF_A.sub("", plain)
    cut = _CUT.search(plain)
    if cut and P.words_of(plain[:cut.start()]):
        plain = plain[:cut.start()]
    in_brackets = " ".join(m.group(1) for m in _PAREN.finditer(low) if not re.search("cut|piece|dice", m.group(1)))
    grams: float | None = None
    poured_off = False  # the weight on the line is already without the liquid: "(240 g drained)"
    if unit in P.MASS_G:
        grams = amount * P.MASS_G[unit]
    else:
        after = P.take_quantity(text)[1]
        second = P.take_unit(after)[1] if unit in ML else ""
        if second.startswith("/"):  # "1 cup / 150g / 5oz chicken"
            grams = _mass_in(second[1:])
        for m in _PAREN.finditer(text):
            mass = _mass_in(m.group(1)) if grams is None else None
            if mass is None and grams is None and "," in m.group(1) and not _OTHER.search(m.group(1)):  # "(~10 pieces, 75g/2.5oz)"
                mass = next((_mass_in(part) for part in m.group(1).split(",")[1:] if _ONLY_MASS.match(part)), None)
            if mass is not None:
                poured_off = _DRAINED.search(m.group(1)) is not None
                each = after.startswith(m.group(0)) or (unit == "can" and "total" not in low and mass >= 100) or re.search(r"\beach\b|\bshell-on\b", low[m.start():]) is not None or _one_each(mass, amount, food, text)
                grams = mass * (amount if each and (unit is None or unit in P.COUNT_UNITS) else 1)
                break
        apiece = _MASS_EACH.search(text) if grams is None and unit is None else None  # "4 fillets (wild caught, about 250 grams each)"
        if apiece:
            mass = _mass_in(apiece.group(1))
            grams = mass * amount if mass is not None else None
        said = _WEIGHS.search(parsed["note"] or "") if grams is None and unit is None else None
        if said:  # "2 swordfish fillets, about 6 oz each"
            tail = parsed["note"][said.end():]
            mass = _mass_in(tail)
            if mass is not None:
                grams = mass * (amount if re.match(r"[^,(;]{0,25}\beach\b", tail, re.IGNORECASE) else 1)
    if grams is not None:
        if "drained" in food and not poured_off and (unit == "can" or _CANNED.search(this_way(text)) or _JAR.search(this_way(text))):
            if food["drained"] > 0:
                grams *= food["drained"]
            elif _DRAINED.search(this_way(text)):
                return None  # what the can holds without its liquid is on the label
        if "bone" in food and not _BONELESS.search(text) and (food.get("bones") or _BONES.search(text)):
            grams *= food["bone"]  # bought with its bones: what is eaten
        return grams * food["cooked"] if "cooked" in food and not re.search(r"\bcooked\b", low) else grams
    if unit in ML:
        grams = _volume_g(amount, ML[unit], g, text)
        rest = P.take_unit(P.take_quantity(text)[1])[1]
        more = _PLUS.match(rest)  # "1 cup plus 2 tablespoons flour"
        if grams is not None and more:
            extra, tail = P.take_quantity(rest[more.end():])
            extra_unit = P.take_unit(tail)[0] if extra is not None else None
            if extra_unit in ML:
                grams += _volume_g(extra, ML[extra_unit], g, text) or 0
        return grams
    if unit in ("pinch", "dash"):
        return amount * g["dash"] if "dash" in g else _volume_g(amount, PINCH_ML, g, text)
    if unit is not None:  # clove, slice, piece, can
        word = "each" if unit == "piece" else unit
        return amount * g[word] if word in g else _said_volume(text, g)
    head = P.words_of(plain)
    if head[:1] == ["dozen"]:
        amount, head = amount * 12, head[1:]
    if amount > (MOST_SMALL if g.get("each", MOST_SMALL) <= SMALL_G else MOST_COUNTED) or {"pearl", "boiler", "cipollini"} & set(head):
        return None
    size = _size_in(plain.lower()) or _size_in(in_brackets)
    for i, word in enumerate(head[:5]):
        if word == "half" and i and head[i - 1] == "in":  # "6 tomatoes, sliced in half"
            continue
        if word in MORE_VOLUME:
            return _volume_g(amount, MORE_VOLUME[word], g, text)
        if word == "baguette" and "slice" in head:
            continue
        if word == "inch" and "inch" not in g and i and head[i - 1].isdigit():  # "8 9-inch tortillas"
            continue
        if word in COUNTS:
            name = SAME_COUNT.get(word, word)
            if name in ("stalk", "rib", "stick", "head", "slice", "fillet", "leaf", "ear", "cob", "bulb") and size in g and name in g and g[name] == g.get("each"):
                return amount * g[size]
            if name in g:
                return amount * g[name]
            if name in ONE_OF and "each" in g and "clove" not in g:  # a head of garlic is not a clove
                return amount * g[size if size in g else "each"]
            if name == "leaf" and i:  # "basil leaves": the leaves are the food, not a count of it
                continue
            return _said_volume(text, g)
    if "cucumber" in head and size is None and {"persian", "mini", "lebanese", "kirby", "baby"} & set(head):
        size = "small"
    if own and "each" in own and size is None:  # "60 mini marshmallows"
        return amount * own["each"]
    for word in ("cherry", "grape", "roma", "plum", "baby", "mini"):
        if word in head and head[-1] != word:
            named = {"grape": "cherry", "plum": "roma"}.get(word, word)
            if named in g:
                return amount * g[named]
            if word in ("baby", "mini"):
                return amount * g[size] if size in g and "cucumber" in head else None
    if size is not None and size in g:
        return amount * g[size]
    return amount * g["each"] if "each" in g else _said_volume(text, g)


def _said_volume(text: str, g: dict[str, float]) -> float | None:
    """"1 head cabbage (about 6 cups)": the measure in brackets, for a count USDA has no weight for."""
    for said in (part for match in _PAREN.finditer(text) for part in match.group(1).split(",")):
        size, rest = P.take_quantity(_ABOUT.sub("", said.strip()))
        unit = P.take_unit(rest)[0] if size is not None else None
        if unit in ML:
            return _volume_g(size, ML[unit], g, text)
    return None


def _hardly_counts(food: dict[str, Any]) -> bool:
    return bool(food.get("trace") or food.get("small"))


def _all_seasoning(words: list[str]) -> bool:
    """Every food among ``words`` hardly counts: "kosher salt and olive oil"."""
    foods = table()["foods"]
    while words:
        found = _phrase(words)
        if found is None:
            return all(w in PLAIN or w in SEASONING_PLAIN for w in words)
        if not _hardly_counts(foods[str(found[0])]):
            return False
        words = [*words[:found[2]], *words[found[2] + found[3]:]]
    return True


def same_food(name: str, food_text: str, fdc_id: int) -> bool:
    """``name`` is a food of the person's own, called what the line calls it ("WHOLE WHEAT ORZO" for "1 cup whole-wheat orzo")."""
    words = P.words_of(name)
    asked = _named(P.no_brackets(food_text or "").strip())
    if not words or any(w not in asked for w in words):
        return False
    found = _phrase(words)
    return found is not None and found[0] == fdc_id


def line_servings(line: dict[str, Any], food: dict[str, Any], *, own: bool = False) -> float | None:
    """Servings of any food for a line that :func:`read_line` weighed. ``own``: the food is the table's, so its weight is used first.
    For another food a weight or a cup on its own label counts before the table's weight. ``None``: the person types it."""
    if not own and P.sold_dry(food["name"], line["text"]):
        return None
    said = P.recipe_servings(line["amount"], line["unit"], food["serving_desc"], food["serving_g"], food.get("fdc_id"))
    grams, size = line.get("grams"), float(food["serving_g"] or 0)
    weighed = P._round2(grams / size) if grams and size > 0 else None
    if weighed is not None:
        weighed = min(max(weighed, 0.01), 1000)
    measured = line["unit"] in P.MASS_G or line["unit"] in ML
    first, second = (said, weighed) if measured and not own else (weighed, said)
    return first if first is not None else second


def split_each(line: str) -> list[str]:
    """"1/2 tsp each onion powder, garlic powder and paprika" → one line for each food. Any other line comes back as it is, and so does
    one with a part that names no food."""
    text = P.normalise_line(line)
    found = _EACH.search(text[:40])
    if found is None:
        return [line]
    amount, rest = P.take_quantity(text)
    unit, more = P.take_unit(rest) if amount is not None else (None, "")
    if amount is None or not _EACH.match(more):
        return [line]
    parts = [part.strip(" .") for part in _LIST.split(P.no_brackets(text[found.end():]))]
    parts = [part for part in parts if any(w not in PLAIN for w in P.words_of(part))]
    if not parts or any(_phrase(P.words_of(part)) is None for part in parts):
        return [line]
    return [f"{text[:found.start()].strip()} {part}" for part in parts]


def _not_that(parsed: dict[str, Any], food: dict[str, Any], key: str, grams: float | None) -> bool:
    """The words fit a food of the table and the rest of the line says it is something else, so the person looks."""
    unit, amount = parsed["unit"], parsed["amount"] or 0
    head = P.no_brackets(parsed["text"]).split(",", 1)[0]
    if _VAGUE.search(head) or (_OR_JAM.search(parsed["text"]) and not {"jam", "marmalade", "preserve"} & set(key.split())):
        return True
    made = _MADE_OF.search(head)
    if made and food.get("main") and not set(P.words_of(made.group(0))) & set(key.split()):
        return True
    ml = amount * ML.get(unit, 0)
    return (key == "vanilla" and ml > ML["tbsp"] * 3) or (key == "chili" and ml > ML["cup"] / 2) or \
        (key == "pepper" and (unit is None or grams is not None and grams > 60)) or (key == "chicken" and unit is None and grams is not None and grams >= 900 * amount)


def read_line(parsed: dict[str, Any]) -> dict[str, Any]:
    """:func:`parse.parse_line`'s answer → which food, whether that is sure, its grams, and whether to leave the line out."""
    part = _PART_FROM.match(parsed["text"]) if parsed["amount"] is None else None
    if part:
        parsed = P.parse_line(parsed["text"][part.end():])
    swap = _SWAP.match(parsed["text"])
    if swap and parsed["amount"] is None:  # "juice of 1 lemon"
        inner = P.parse_line(swap.group(3))
        kind = "juice" if "juice" in (swap.group(1).lower(), (swap.group(2) or "").lower()) else "zest"
        parsed = {**inner, "food_text": f"{inner['food_text']} {kind}"}
    text = parsed["text"]
    silent = parsed["amount"] is None
    skip = {"fdc_id": None, "sure": True, "grams": None, "leave_out": True, "close": False}
    if _NOT_FOOD.search(P.no_brackets(text)) or (silent and (P.is_heading(text) or len(re.sub(r"[^A-Za-z]", "", text)) < 3)):
        return skip
    fdc_id, group, left, key = find_food(parsed["food_text"], parsed["note"], text)
    if fdc_id is None and parsed["note"]:  # "1 red, yellow, or orange bell pepper"
        fdc_id, group, left, key = find_food(re.split(r"\bor\b", parsed["note"], flags=re.IGNORECASE)[-1], None, text)
    sure = group != "near" and not left and not _TWO_FOODS.search(P.no_brackets(text))
    if fdc_id is None:
        return skip if silent and _UP_TO_YOU.search(text) else {**skip, "sure": False, "leave_out": False}
    whole = _WHOLE_BIRD.search(this_way(text))
    if key == "chicken" and whole and (parsed["unit"] is None or parsed["unit"] in P.MASS_G) and not _BIRD_MEAT.search(whole.group(0)):  # "1.6 kg whole free-range chicken"
        key = "whole chicken"
        fdc_id = table()["words"][key]
    food = table()["foods"][str(fdc_id)]
    if "skin" in food and _SKIN_ON.search(text):
        fdc_id = food["skin"]
        food = table()["foods"][str(fdc_id)]
    if "spoon" in food and parsed["unit"] in ("tsp", "tbsp"):
        fdc_id = food["spoon"]
        food = table()["foods"][str(fdc_id)]
    if "tsp" in food and parsed["unit"] == "tsp" and key == "coriander" and not _LEAFY.search(text):  # a teaspoon of "coriander" is the spice
        fdc_id = food["tsp"]
        food = table()["foods"][str(fdc_id)]
    if (food.get("dry") or food.get("fresh")) and (parsed["unit"] == "can" or _CANNED.search(P.no_brackets(this_way(text)).split(",", 1)[0])):  # "1 can adzuki beans" for dry beans
        sure = False
    close = group == "close"
    if silent:
        out = bool(_UP_TO_YOU.search(text)) or (_hardly_counts(food) and _all_seasoning(left))
        return {"fdc_id": fdc_id, "sure": sure or out, "grams": None, "leave_out": out, "close": close}
    grams = line_grams(parsed, food, key)
    if grams is not None:
        grams = P._round2(grams)
        if not 0 < grams <= 50_000:
            grams = None
    if _not_that(parsed, food, key, grams):
        sure = False
    mine = this_way(text)
    if parsed["unit"] is not None and _BIRD_MEAT.search(mine) and "bones" not in food:  # "3 cups shredded rotisserie chicken" has no bones
        mine = ""
    if _WHOLE_BIRD.search(mine) and parsed["unit"] is None and "bones" not in food:  # USDA's weight is for one breast, and a bird's own weight has its bones
        sure = False
        grams = grams if any(_mass_in(m.group(1)) for m in _PAREN.finditer(text)) else None
    elif _WHOLE_BIRD.search(mine) and parsed["unit"] in P.MASS_G and grams is not None and grams < LEAST_BIRD_G:
        sure, grams = False, None
    elif _BONES.search(mine) and "bone" not in food:  # the weight has the bones in it: the person says how much is eaten
        sure = False
    return {"fdc_id": fdc_id, "sure": sure, "grams": grams, "leave_out": grams is None and sure and bool(food.get("trace")), "close": close}


def up_to_the_cook(parsed: list[dict[str, Any]], read: list[dict[str, Any]]) -> None:
    """Where most lines of a recipe have an amount, a line without one ("strawberries", "white rice") is something to serve with it:
    the recipe says nothing to count, so it is left out and the screen says so. Meat and fish are still asked about."""
    if sum(p["amount"] is not None for p in parsed) * 2 < len(parsed) or len(parsed) < 3:
        return
    foods = table()["foods"]
    for line, answer in zip(parsed, read):
        if line["amount"] is None and not answer["leave_out"] and not re.search(r"[0-9]", line["text"]) and not foods.get(str(answer["fdc_id"]), {}).get("main"):
            answer.update(sure=True, grams=None, leave_out=True)
