"""How a person eats: everything, no meat (pescatarian), or no meat and no fish (vegetarian). Note 06 §4.14; ``guidance.eating_pattern``.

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

if TYPE_CHECKING:
    from .vectors import FoodVec

EVERYTHING, PESCATARIAN, VEGETARIAN = "everything", "pescatarian", "vegetarian"
WORDS = {PESCATARIAN: "Pescatarian: no meat or poultry; fish is fine.", VEGETARIAN: "Vegetarian: no meat, poultry or fish."}  # for the AI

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


def skipped_ids(pattern: str, foods: "Iterable[FoodVec]") -> frozenset[int]:
    """The foods that suggestions leave out for this way of eating. Never one for treating a low."""
    if pattern not in (PESCATARIAN, VEGETARIAN):
        return frozenset()
    return frozenset(f.id for f in foods if not f.hypo and not fits(pattern, f.name, f.category))
