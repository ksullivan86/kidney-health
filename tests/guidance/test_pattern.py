"""How a person eats (app/guidance/pattern.py): what a food's name says is in it, what the suggestions leave out, and the browser twin."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from app.guidance import pattern as P

ROOT = Path(__file__).resolve().parents[2]
BUILTIN = [(f["name"], f["category"]) for f in json.loads((ROOT / "data/foods.json").read_text(encoding="utf-8"))["foods"]]
MEAT_GROUP, FISH_GROUP = "Meat, Poultry & Eggs", "Fish & Seafood"
EATS = ("everything", "pescatarian", "vegetarian")
NAMES = [
    ("Chicken soup", None, "meat"), ("Beef and shrimp stir fry", None, "both"), ("Tuna salad", None, "fish"), ("Fish and chips", None, "fish"),
    ("Crab meat, canned", None, "fish"), ("Cod liver oil", None, "fish"), ("Lentil soup", None, ""), ("Egg, duck, whole, raw", MEAT_GROUP, ""),
    ("Omelette, cheese", MEAT_GROUP, ""), ("Sandwich steak", MEAT_GROUP, "meat"), ("Something new", MEAT_GROUP, "meat"),
    ("Something new", FISH_GROUP, "fish"), ("Rolls, hamburger or hotdog, plain", "Grains & Breads", ""), ("Hamburger bun", None, ""),
    ("Hot dog bun", None, ""), ("Hot dog on a bun", None, "meat"), ("Veggie burger", None, ""), ("Black bean burger", None, ""),
    ("Beyond Burger patty", None, ""), ("Sausage, meatless", MEAT_GROUP, ""), ("Bacon bits, imitation", None, ""), ("Tofu stir fry", None, ""),
    ("Vegetarian chili", None, ""), ("Chili sin carne", None, ""), ("Mushrooms, oyster, raw", "Vegetables", ""), ("Oyster crackers", None, ""),
    ("Oysters, raw", None, "fish"), ("Goat cheese", None, ""), ("Goat curry", None, "meat"), ("Beefsteak tomato", None, ""),
    ("Steak fries", None, ""), ("Steak sauce", None, ""), ("Peanut butter", None, ""), ("Goldfish crackers", None, ""),
    ("Swedish Fish candy", None, ""), ("Coconut meat, raw", None, ""), ("Gelatin dessert (Jell-O)", None, "meat"),
    ("Scalloped potatoes", None, ""), ("Caesar dressing", None, "fish"), ("Eggplant parmesan", None, ""), ("Hamburger, plain", None, "meat"),
]


@pytest.mark.parametrize(("name", "category", "want"), NAMES)
def test_what_a_name_says_is_in_it(name: str, category: str | None, want: str) -> None:
    assert P.holds(name, category) == {"both": {"meat", "fish"}, "": set()}.get(want, {want})


def test_the_ways_of_eating() -> None:
    assert [P.fits(p, "Salmon, baked", None) for p in (*EATS, "nonsense")] == [True, True, False, True]
    assert [P.fits(p, "Beef stew", None) for p in EATS] == [True, False, False]
    left = [n for n, c in BUILTIN if P.fits("vegetarian", n, c)]
    assert [n for n in left if any(w in n.lower() for w in ("beef", "chicken", "pork", "turkey", "salmon", "tuna", "shrimp"))] == []
    assert len(left) > 300
    assert {"Egg, hard-boiled", "Pizza, cheese, frozen", "Soup, vegetarian vegetable, canned, prepared"} <= set(left)


def test_the_browser_twin_says_the_same() -> None:
    cases = [[n, c] for n, c, _ in NAMES] + [list(b) for b in BUILTIN]
    twin = ROOT / "app/static/js/engine/guidance/pattern.js"
    out = subprocess.run(["node", str(ROOT / "tests/js/pattern_twin.mjs"), str(twin)], input=json.dumps(cases),
                         capture_output=True, text=True, check=True, timeout=30)
    got = json.loads(out.stdout)
    assert got["words"] == P.WORDS
    assert got["holds"] == [sorted(P.holds(n, c)) for n, c in cases]
    assert got["no"] == P.NO_GRAPEFRUIT and got["grapefruit"] == [P.grapefruit(n) for n, _ in cases]
    assert got["typical"] == [P.typical(n, c) for n, c in cases]
    assert got["out"] == [[P.out_of_place(n, c, m) for n, c in cases] for m in ("breakfast", "lunch", "dinner", "snack")]
    assert got["fits"] == [[P.fits(p, n, c) for n, c in cases] for p in EATS]


@pytest.mark.parametrize(("name", "category", "want"), [
    ("Pasta, cooked", "Grains & Breads", "main"), ("Chicken breast, roasted", MEAT_GROUP, "main"), ("Egg noodles, cooked", None, "main"), ("Egg roll, pork", None, "main"),
    ("Oatmeal, cooked", None, "breakfast"), ("Crisp rice cereal", None, "breakfast"), ("Breakfast burrito", None, "breakfast"),
    ("Egg, scrambled", MEAT_GROUP, None), ("Bacon, cooked", MEAT_GROUP, None), ("Rice cakes, plain", None, None), ("Rice milk", None, None), ("Cookie, oatmeal", None, None),
    ("Pancake syrup", None, None), ("Hamburger or hot dog bun", None, None), ("Apple, raw", "Fruits", None), ("Beef jerky", MEAT_GROUP, None),
])
def test_when_a_food_is_usually_eaten(name: str, category: str | None, want: str | None) -> None:
    assert P.typical(name, category) == want
    assert [P.out_of_place(name, category, m) for m in ("breakfast", "lunch", "dinner", "snack")] == {
        "main": [True, False, False, True], "breakfast": [False, True, True, False], None: [False] * 4}[want]


def test_grapefruit_and_what_may_act_like_it() -> None:
    """FDA (handbook source FDAgrapefruit): Seville oranges, pomelos and tangelos may do the same as grapefruit."""
    yes = ("Grapefruit, raw", "Grapefruit juice, white", "Pomelo", "Tangelo, raw", "Orange, Seville", "Orange marmalade")
    assert all(P.grapefruit(n) for n in yes)
    assert not any(P.grapefruit(n) for n in ("Grapes, red", "Orange, raw", "Orange juice", "Tangerine", "Lemon juice"))
    assert [n for n, _ in BUILTIN if P.grapefruit(n)] == ["Grapefruit, raw", "Grapefruit juice, fresh"]
