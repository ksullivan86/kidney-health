"""Taste for "I feel like something savory, sweet or fruity" (design note 50; app/guidance/taste.py)."""
from __future__ import annotations

import json
from pathlib import Path

from app.guidance import taste as T

FOODS = {f["name"]: f for f in json.loads((Path(__file__).resolve().parents[1] / "data/foods.json").read_text(encoding="utf-8"))["foods"]}


def tastes(name: str) -> frozenset[str]:
    f = FOODS[name]
    return T.food_tastes(f["name"], f["category"], f["nutrients"])


def test_the_built_in_foods_taste_as_a_person_would_say():
    assert tastes("Apple, raw, with skin") == {"sweet", "fruity"}
    assert tastes("Yogurt, fruit, low fat") == {"sweet", "fruity"}
    assert tastes("Milk chocolate bar") == {"sweet"}
    assert tastes("Dark chocolate, 70-85% cacao") == {"sweet"}  # by its name, though its sugar share is low
    assert tastes("Muffin, blueberry, commercial") == {"sweet", "fruity"}
    for savory in ("Corn, sweet, boiled", "Sweet potato, baked", "Rice cakes, plain, unsalted", "Cheese, cheddar", "Rice, white, long-grain, cooked", "Saltine crackers", "Avocado, raw"):
        assert tastes(savory) == {"savory"}, savory
    # Lactose and tomatoes are sugar, but milk and tomato juice are not "something sweet".
    assert "sweet" not in tastes("Milk, whole")
    assert tastes("Tomato juice") == tastes("Vegetable juice cocktail (V8-type)") == frozenset()
    assert tastes("Coffee, brewed") == frozenset()  # a drink with no sugar has no taste here


def test_every_built_in_food_with_calories_has_a_taste_except_plain_drinks():
    for f in FOODS.values():
        if f["category"] in ("Beverages", "Diabetes supplies") or not f["nutrients"].get("calories_kcal"):
            continue
        assert tastes(f["name"]), f["name"]


def test_a_meal_tastes_of_what_gives_most_of_its_calories():
    savory, sweet = frozenset({"savory"}), frozenset({"sweet", "fruity"})
    assert T.meal_tastes([(savory, 500), (sweet, 100)]) == {"savory"}
    assert T.meal_tastes([(savory, 300), (sweet, 300)]) == {"savory", "sweet", "fruity"}
    assert T.meal_tastes([(savory, None), (sweet, 0)]) == frozenset()
    assert T.matches({"sweet", "fruity"}, ["fruity"]) and not T.matches({"savory"}, ["sweet"]) and T.matches({"savory"}, [])
