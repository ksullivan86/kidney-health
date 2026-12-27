"""What a food's name and group say. How a person eats: everything, no meat (pescatarian), or no meat and no fish (vegetarian). Note 06 §4.14; ``guidance.eating_pattern``.
Also whether a food is spicy (``guidance.spice``) or acidic (``guidance.acid``), and what gout in the profile does (note 69).

There is no list of ingredients for most foods, so :func:`holds` goes by the food's name and group. It can be wrong for a dish whose
name does not say what is in it, and it is never an allergy filter. A food for treating a low is never left out (``skipped_ids``):
gummy bears hold gelatin, and a low comes first.

The suggestions leave these foods out the way they leave out "Not for me" foods. Search, the log and the person's own saved meals do not
change. ``js/engine/guidance/pattern.js`` is the twin; ``tests/guidance/test_pattern.py`` asks both about the same names.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import TYPE_CHECKING, Iterable

from . import rules as R

if TYPE_CHECKING:
    from .vectors import FoodVec

EVERYTHING, PESCATARIAN, VEGETARIAN = "everything", "pescatarian", "vegetarian"
WORDS = {PESCATARIAN: "Pescatarian: no meat or poultry; fish is fine.", VEGETARIAN: "Vegetarian: no meat, poultry or fish."}  # for the AI

NO_GRAPEFRUIT = "No grapefruit, pomelo, tangelo or Seville orange: it does not mix with a medicine."  # for the AI; ``guidance.no_grapefruit``

_MEAT_GROUP, _FISH_GROUP = "Meat, Poultry & Eggs", "Fish & Seafood"
_FLAGS = re.ASCII
# A name with one of these is made without meat or fish.
_PLANT = re.compile(
    r"\b(vegetarian|vegan|veggie|meatless|meat[- ]free|plant[- ]based|fishless|sin carne|tofu|tempeh|seitan|falafel|beyond (meat|burger|beef|sausage)|"
    r"impossible (meat|burger|beef|sausage)|(garden|(black )?bean|lentil|chickpea|mushroom|soy) burgers?|"
    r"meat (substitute|alternative|analogue|extender)s?|(imitation|soy) (bacon|sausage|chicken|beef|meat)|(bacon|sausage|chicken|beef)( bits)?, (imitation|soy))\b", _FLAGS)
# Words that name something else: a bun, a sauce, a mushroom, an egg.
_OTHER = re.compile(
    r"\b(hamburger|burger|hot ?dog|steak|sausage)( or [a-z ]+?)? (buns?|rolls?)\b|\b(buns?|rolls?), (hamburger|burger|hot ?dog)( or [a-z ]+)?|"
    r"\bsteak (sauce|fries|seasoning)\b|\bduck sauce\b|\b(coconut|nut) meats?\b|\b(chicken|duck|goose|turkey|quail) eggs?\b|"
    r"\beggs?, (chicken|duck|goose|turkey|quail)\b|\bcrab ?apples?\b|\boyster (mushrooms?|crackers?)\b|\bmushrooms?, oyster\b|\bswedish fish\b|"
    r"\b(peanut|almond|cashew|nut) butter\b", _FLAGS)
_CRAB_MEAT = re.compile(r"\b(crab|lobster|clam|fish) ?meat\b|\bcod liver\b", _FLAGS)
_MEAT = re.compile(
    r"\b(meats?|beef|steaks?|veal|lamb|mutton|pork|ham|bacon|sausages?|salami|pepperoni|prosciutto|pancetta|chorizo|bologna|mortadella|bratwursts?|"
    r"kielbasa|andouille|liverwurst|frankfurters?|hot ?dogs?|corn ?dogs?|jerky|meatballs?|meatloaf|chicken|turkey|duck|goose|poultry|venison|bison|"
    r"rabbit|liver|pastrami|brisket|(spare|short|back)[ -]?ribs|hamburgers?|cheeseburgers?|burgers?|goat (meat|curry|stew)|curry goat|carne|carnitas|"
    r"barbacoa|birria|al pastor|pollo|gyros?|shawarma|schnitzel|bolognese|buffalo wings|lard|tallow|gelatine?|jell-?o|marshmallows?|gummy|gummies)\b", _FLAGS)
_FISH = re.compile(
    r"\b(fish|seafood|salmon|lox|tuna|cod|tilapia|haddock|pollock|flounder|halibut|trout|catfish|mackerel|sardines?|anchov(y|ies)|herring|snapper|"
    r"swordfish|mahi|sea bass|shrimps?|prawns?|crab|lobster|clams?|oysters?|scallops?|mussels?|squid|calamari|octopus|eel|caviar|surimi|crayfish|"
    r"crawfish|ceviche|worcestershire|caesar)\b", _FLAGS)


# Grapefruit, and the fruits the FDA says may act like it with some medicines (handbook source FDAgrapefruit).
_GRAPEFRUIT = re.compile(r"\b(grape ?fruits?|pomelos?|pummelos?|tangelos?|minneolas?|(seville|sour|bitter) oranges?|oranges?, (seville|sour|bitter)|marmalade)\b", _FLAGS)

# When a food is usually eaten (note 06 F10). Many people eat otherwise, so this only moves a food down a little, and what the
# person's own log shows comes first (``score.py``).
BREAKFAST, MAIN = "breakfast", "main"
_BREAKFAST = re.compile(r"\b(cereals?|oatmeal|porridge|granola|muesli|cream of wheat|grits|pancakes?|waffles?|french toast|breakfast|overnight oats)\b", _FLAGS)
_NEITHER = re.compile(r"\b(cookies?|buns?|syrup|sauce|jerky|bars?)\b", _FLAGS)
_ANY_TIME = re.compile(
    r"\b(breakfast|eggs?|omelets?|omelettes?|frittata|bacon|sausages?|ham|lox|smoked salmon|quiche|hash browns?|cakes?|cereals?|crackers?|crisps?|milk|pudding|broth|bouillon)\b", _FLAGS)
_EGG_ROLL = re.compile(r"\begg (rolls?|noodles?)\b", _FLAGS)
_MAIN = re.compile(
    r"\b(soups?|stews?|chili|chowder|ramen|noodles?|pasta|spaghetti|macaroni|lasagna|ravioli|pizza|burgers?|hamburgers?|cheeseburgers?|hot ?dogs?|nuggets?|tacos?|burritos?|nachos|enchiladas?|curry|stir[- ]fry|casserole|pot pie|egg rolls?|sushi|meatloaf|meatballs?|rice|couscous|french fries|onion rings?|coleslaw|potato salad|sandwich|sub sandwich)\b", _FLAGS)


# Spicy and acidic food, and gout (note 69). The sentences are for the AI, like the ones above.
SPICE_WORDS = {"like": "Likes spicy food.", "none": "No spicy food: no chili, hot sauce or hot peppers."}
ACID_WORDS = {"less": "Low acid: less citrus, tomato, vinegar and other sour food.",
              "none": "No acidic food: no citrus, tomato, vinegar or other sour food."}
GOUT_WORDS = ("Has gout: a little less meat, organ meat and fish, and no alcohol. Any limits in this data come first. "
              "Say nothing about gout medicine, never tell them to drink more, and never advise against treating low blood sugar.")

_MILD = re.compile(r"\b(mild|(not|non)[- ]spicy)\b|\btomato chili sauce\b", _FLAGS)
_SPICY = re.compile(
    r"\b(spicy|chil(i|e|ies|es|li|lies)|jalape(n|\u00f1)os?|serrano peppers?|habaneros?|cayenne|red pepper flakes|peppers?, hot|hot peppers?|"
    r"chipotles?|sriracha|hot sauce|hot pepper sauce|pepper sauce|salsa|buffalo (wings?|sauce|chicken)|cajun|jerk|kimchi|gochujang|sambal|harissa|"
    r"wasabi|curry|curries|vindaloo|kung pao|s[zi]e?chuan|arrabb?iata|diavolo|pepper jack|hot and sour|hot italian|chorizo|andouille|taco seasoning|"
    r"enchiladas?)\b", _FLAGS)

# Foods the FDA's list of approximate pH values puts at 4.6 or below, by the middle of the range it gives. 4.6 is where US rules draw the
# line for an acid food (21 CFR 114.3). Salsa, marinara and lemonade count because they are made from foods on it. A food the list does not
# have is not judged: soda, coffee and kiwi, for example. Note 69 has the table.
# The first set counts in any group. A fruit's name counts only for the fruit, its juice, jam or sauce: strawberry ice cream is not on the list.
_ACIDIC = re.compile(
    r"\b(tomato(es)?|tomatillos?|ketchup|catsup|marinara|spaghetti sauce|chili sauce|vegetable juice|vinegars?|vinaigrettes?|(lemon|lime) juice|"
    r"pickles?|sauerkraut|worcestershire( sauce)?|olives?, green|green olives?|(pimentos?|pimientos?), canned|marmalade|jam|jell(y|ies)|"
    r"gelatin desserts?|jell-o|sherbet|grenadine|cheese, cream|salsa|pickled (cucumbers?|onions?|red cabbage))\b|^cream cheese\b", _FLAGS)
_ACIDIC_FRUIT = re.compile(
    r"\b(apples?|applesauce|apricots?|blackberr(y|ies)|blueberr(y|ies)|cherr(y|ies)|cranberr(y|ies)|clementines?|fruit cocktail|gooseberr(y|ies)|"
    r"grapes?|grape ?fruits?|huckleberr(y|ies)|kumquats?|lemons?|lemonades?|limes?|limeades?|loganberr(y|ies)|mandarins?|mangos?|mangoes|nectarines?|"
    r"oranges?|peach(es)?|pears?|persimmons?|pineapples?|plums?|pomegranates?|prunes?|quinces?|raisins?|raspberr(y|ies)|rhubarb|strawberr(y|ies)|"
    r"tamarinds?|tangerines?)\b", _FLAGS)
# Made with a little meat or fish, or only gelatin or fat: not what gout advice is about.
_HARDLY_MEAT = re.compile(r"\b(gelatine?|jell-?o|marshmallows?|gummy|gummies|lard|tallow|worcestershire|caesar|pork rinds|seasoning)\b", _FLAGS)
_FRUIT_GROUPS = frozenset({"Fruits", "Beverages", "Condiments & Sauces"})
_NOT_ACIDIC = re.compile(
    r"\b(tomato [a-z ]*soup|soup, [a-z ,]*tomato|beans?\b.*\btomato|jelly beans?|lemon ?grass|lemon pepper|grape ?seed oil|crab ?apples?|"
    r"(lemon|lime|orange)( or (lemon|lime|orange))? (zest|peel)|prickly pears?|(iced|green|black|herbal) tea|sodas?|"
    r"sports? drinks?|energy drinks?|flavou?red)\b|^(tea|water)\b", _FLAGS)


@lru_cache(maxsize=8192)
def spicy(name: str) -> bool:
    """Whether the name says the food is hot. A dish whose name does not say so is not known to be."""
    text = name.lower()
    return bool(_SPICY.search(text)) and not _MILD.search(text)


@lru_cache(maxsize=8192)
def meat_or_fish(name: str, category: str | None) -> bool:
    """Whether the food is meat, organ meat, poultry or fish: the foods with the most purines, and the ones gout moves down a little."""
    return bool(holds(name, category)) and not _HARDLY_MEAT.search(name.lower())


@lru_cache(maxsize=8192)
def acidic(name: str, category: str | None) -> bool:
    """Whether the food is one the FDA's pH list puts at 4.6 or below. False is "not known to be", never "not acidic"."""
    text = name.lower()
    if _NOT_ACIDIC.search(text):
        return False
    return bool(_ACIDIC.search(text)) or (category in _FRUIT_GROUPS and bool(_ACIDIC_FRUIT.search(text)))


@lru_cache(maxsize=8192)
def typical(name: str, category: str | None) -> str | None:
    """``breakfast`` for a food mostly eaten then, ``main`` for one mostly eaten at lunch or dinner, else None."""
    text = name.lower()
    if _NEITHER.search(text):
        return None
    if _BREAKFAST.search(text):
        return BREAKFAST
    if _ANY_TIME.search(_EGG_ROLL.sub(" noodles ", text)):
        return None
    return MAIN if _MAIN.search(text) or category in (_MEAT_GROUP, _FISH_GROUP) else None


def out_of_place(name: str, category: str | None, meal: str) -> bool:
    """Whether the food is an unusual idea for this meal: pasta or steak at breakfast or as a snack, cereal at lunch or dinner."""
    early = meal in ("breakfast", "snack")
    when = typical(name, category)
    return early if when == MAIN else not early if when == BREAKFAST else False


@lru_cache(maxsize=8192)
def holds(name: str, category: str | None) -> frozenset[str]:
    """What the food's name and group say is in it: ``meat`` (poultry and gelatin too), ``fish`` (shellfish too), both or neither."""
    text = name.lower()
    if _PLANT.search(text):
        return frozenset()
    text = _OTHER.sub(" ", text)
    fish = bool(_FISH.search(text)) or category == _FISH_GROUP
    text = _CRAB_MEAT.sub(" ", text)
    meat = bool(_MEAT.search(text)) or (category == _MEAT_GROUP and not re.search(r"\b(eggs?|omelets?|omelettes?|frittata)\b", name.lower(), _FLAGS))
    return frozenset(k for k, on in (("meat", meat), ("fish", fish)) if on)


def fits(pattern: str, name: str, category: str | None) -> bool:
    if pattern not in (PESCATARIAN, VEGETARIAN):
        return True
    found = holds(name, category)
    return "meat" not in found and (pattern == PESCATARIAN or "fish" not in found)


def grapefruit(name: str) -> bool:
    """Whether the name is grapefruit or a fruit that may act like it with some medicines."""
    return bool(_GRAPEFRUIT.search(name.lower()))


def skipped_ids(pattern: str, no_grapefruit: bool, foods: "Iterable[FoodVec]", spice: str = "any", acid: str = "any") -> frozenset[int]:
    """The foods that suggestions leave out for how this person eats. Never one for treating a low."""
    if pattern not in (PESCATARIAN, VEGETARIAN) and not no_grapefruit and spice != "none" and acid != "none":
        return frozenset()
    return frozenset(f.id for f in foods if not f.hypo and (
        not fits(pattern, f.name, f.category) or (no_grapefruit and grapefruit(f.name))
        or (spice == "none" and spicy(f.name)) or (acid == "none" and acidic(f.name, f.category))))


def nudges(spice: str, acid: str, gout: bool, foods: "Iterable[FoodVec]") -> dict[int, float]:
    """Food id → points for the foods that "I like spicy food", "Low acid" and gout move up or down (note 69). They join the preference
    term, which only reorders foods that already passed every limit. Never a food for treating a low."""
    if spice != "like" and acid != "less" and not gout:
        return {}
    out: dict[int, float] = {}
    for f in foods:
        if f.hypo:
            continue
        v = 0.0
        if spice == "like" and spicy(f.name):
            v += R.PREF_SPICY
        if acid == "less" and acidic(f.name, f.category):
            v += R.PREF_ACIDIC
        if gout and meat_or_fish(f.name, f.category):
            v += R.PREF_GOUT
        if v:
            out[f.id] = v
    return out
