"""What a food or a meal tastes like, for "I feel like something savory, sweet or fruity" (design note 50). Pure.

The app works taste out from data it already has, so a model never guesses it:

* **sweet**: a sweet word in the name (cookie, candy, chocolate and so on), or sugar giving at least
  :data:`SWEET_SUGAR_SHARE` of the calories in a food group that is not plain vegetables, meat, fish, legumes, dairy or sauces.
  A sugary food named after a fruit is sweet in any group (fruit yogurt). So fruit, juice, soda, sweet cereal, muffins and fruit
  yogurt are sweet; milk, plain yogurt and tomato juice are not.
* **fruity**: a fruit that is sweet, or a food named after a fruit that is sweet (fruit yogurt, lemonade, a berry muffin).
* **savory**: everything with calories that is neither sweet nor a drink: meat, fish, eggs, cheese, vegetables, grains, beans,
  crackers, chips, sauces and prepared dishes.

A meal tastes of a word when the foods with that taste give at least :data:`MEAL_SHARE` of its calories.
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

TASTES: tuple[str, ...] = ("savory", "sweet", "fruity")
SWEET_SUGAR_SHARE = 0.3  # sugar kcal (4 per gram) / food kcal
MEAL_SHARE = 0.4  # kcal share of the foods with a taste for the meal to have it

DRINKS = "Beverages"
NEVER_SWEET_BY_SUGAR = frozenset({"Vegetables", "Meat, Poultry & Eggs", "Fish & Seafood", "Legumes, Nuts & Seeds",
                                  "Dairy & Alternatives", "Condiments & Sauces"})
FRUITS = "Fruits"
SWEET_WORDS = ("cookie", "cake", "candy", "chocolate", "brownie", "donut", "doughnut", "pie", "pudding", "ice cream",
               "syrup", "honey", "jam", "jelly", "marshmallow", "caramel", "dessert", "frosting", "gummy",
               "smoothie", "milkshake", "cocoa", "sorbet", "custard", "fudge", "pastry", "cinnamon roll", "waffle", "pancake")
# Never "something sweet", whatever the sugar or other words say: tomato and vegetable juice, soups, rice cakes, sweet corn and
# sweet potato.
SAVORY_WORDS = ("tomato", "vegetable", "broth", "soup", "salsa", "rice cake", "sweet potato", "corn, sweet")
FRUIT_WORDS = ("fruit", "berry", "berries", "blueberr", "strawberr", "raspberr", "blackberr", "apple", "banana", "mango", "peach", "pear", "cherry", "cherries", "orange",
               "lemon", "lime", "pineapple", "grape", "melon", "kiwi", "plum", "apricot", "papaya", "raisin", "date",
               "fig", "pomegranate", "cranberr", "tangerine", "clementine", "nectarine", "coconut", "passion")


def _has(name: str, words: Iterable[str]) -> bool:
    text = f" {name.lower()} "
    return any(re.search(rf"\b{re.escape(w)}", text) for w in words)


def _sugar_share(nutrients: Mapping[str, Any]) -> float | None:
    kcal, sugar = nutrients.get("calories_kcal"), nutrients.get("sugar_g")
    if not kcal or sugar is None or kcal <= 0:
        return None
    return float(sugar) * 4 / float(kcal)


def food_tastes(name: str | None, category: str | None, nutrients: Mapping[str, Any]) -> frozenset[str]:
    """The tastes of one food (none for a drink with no sugar, or a food with no calories)."""
    name = name or ""
    cat = category or ""
    share = _sugar_share(nutrients)
    sugary = share is not None and share >= SWEET_SUGAR_SHARE
    sweet = not _has(name, SAVORY_WORDS) and (
        _has(name, SWEET_WORDS) or (sugary and (cat not in NEVER_SWEET_BY_SUGAR or _has(name, FRUIT_WORDS))))
    fruity = sweet and (cat == FRUITS or _has(name, FRUIT_WORDS))
    out: set[str] = set()
    if sweet:
        out.add("sweet")
    if fruity:
        out.add("fruity")
    kcal = nutrients.get("calories_kcal")
    if not sweet and cat != DRINKS and kcal and kcal > 0:
        out.add("savory")
    return frozenset(out)


def meal_tastes(items: Iterable[tuple[frozenset[str], float | None]]) -> frozenset[str]:
    """A meal's tastes from ``(tastes, kcal)`` of each food in it, as eaten."""
    total = 0.0
    by: dict[str, float] = {t: 0.0 for t in TASTES}
    for tastes, kcal in items:
        k = float(kcal or 0)
        if k <= 0:
            continue
        total += k
        for t in tastes:
            by[t] += k
    if total <= 0:
        return frozenset()
    return frozenset(t for t in TASTES if by[t] / total >= MEAL_SHARE)


def matches(tastes: Iterable[str], wanted: Iterable[str]) -> bool:
    """Every wanted taste is there (no wanted taste matches everything)."""
    have = set(tastes)
    return all(w in have for w in wanted)
