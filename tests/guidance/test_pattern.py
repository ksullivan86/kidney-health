"""How a person eats (app/guidance/pattern.py): what a food's name says is in it, what the suggestions leave out, and the browser twin."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.guidance import pattern as P
from app.guidance import rules as R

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


def food(i: int, name: str, category: str | None = None, hypo: bool = False) -> SimpleNamespace:
    return SimpleNamespace(id=i, name=name, category=category, hypo=hypo)


def test_the_browser_twin_says_the_same() -> None:
    cases = [[n, c, False] for n, c, _ in NAMES] + [[n, c, i % 7 == 0] for i, (n, c) in enumerate(BUILTIN)] + [[n, c, False] for n, c in TASTE]
    js = ROOT / "app/static/js/engine"
    out = subprocess.run(["node", str(ROOT / "tests/js/pattern_twin.mjs"), *(str(js / f) for f in ("rules.js", "guidance/rules.js", "guidance/pattern.js"))],
                         input=json.dumps(cases), capture_output=True, text=True, check=True, timeout=30)
    got = json.loads(out.stdout)
    assert got["words"] == P.WORDS
    assert got["holds"] == [sorted(P.holds(n, c)) for n, c, _ in cases]
    assert got["no"] == P.NO_GRAPEFRUIT and got["grapefruit"] == [P.grapefruit(n) for n, _, _ in cases]
    assert got["typical"] == [P.typical(n, c) for n, c, _ in cases]
    assert got["out"] == [[P.out_of_place(n, c, m) for n, c, _ in cases] for m in ("breakfast", "lunch", "dinner", "snack")]
    assert got["fits"] == [[P.fits(p, n, c) for n, c, _ in cases] for p in EATS]
    assert got["taste"] == [P.SPICE_WORDS, P.ACID_WORDS, P.GOUT_WORDS]
    assert got["spicy"] == [P.spicy(n) for n, _, _ in cases]
    assert got["acidic"] == [P.acidic(n, c) for n, c, _ in cases]
    assert got["meat"] == [P.meat_or_fish(n, c) for n, c, _ in cases]
    foods = [food(i, *case) for i, case in enumerate(cases)]
    assert got["nudges"] == [[list(pair) for pair in P.nudges(*choice, foods).items()]
                             for choice in (("any", "any", False), ("like", "less", True), ("none", "none", True))]
    assert got["skipped"] == [sorted(P.skipped_ids("everything", False, foods, *choice))
                              for choice in (("any", "any"), ("none", "any"), ("any", "none"), ("none", "none"))]


FRUIT, DRINK, SAUCE, VEG = "Fruits", "Beverages", "Condiments & Sauces", "Vegetables"
SPICY = ("Chili con carne", "Salsa", "Peppers, hot chili, red, raw", "Jalapeño peppers, canned", "Kimchi", "Curry, chicken", "Hot sauce")
NOT_SPICY = ("Peppers, sweet, red, raw", "Tomato chili sauce", "Salsa, mild", "Black pepper", "Pepperoni", "Ginger root", "Hot dog", "Oatmeal")
ACIDIC = (("Orange, raw", FRUIT), ("Orange juice", DRINK), ("Tomato sauce, canned", VEG), ("Tomatoes, red, raw", VEG), ("Vinegar, cider", SAUCE),
          ("Pickles, dill", VEG), ("Strawberries, raw", FRUIT), ("Ketchup", SAUCE), ("Cream cheese", "Dairy"), ("Grapes, red", FRUIT))
# Above 4.6 on the FDA's list, or not on it at all: the app must not claim a number nobody gave.
NOT_JUDGED = (("Banana, raw", FRUIT), ("Watermelon, raw", FRUIT), ("Papaya, raw", FRUIT), ("Coffee, brewed", DRINK), ("Cola, regular", DRINK), ("Kiwi, raw", FRUIT),
              ("Ice cream, strawberry", "Sweets & Snacks"), ("Soup, tomato, canned, prepared", "Soups"), ("Tuna, canned in water", FISH_GROUP), ("Yogurt, plain", "Dairy"))
TASTE = [*((n, None) for n in SPICY + NOT_SPICY), *ACIDIC, *NOT_JUDGED]


def test_what_counts_as_spicy() -> None:
    assert [n for n in SPICY if not P.spicy(n)] == [] and [n for n in NOT_SPICY if P.spicy(n)] == []


def test_what_counts_as_acidic() -> None:
    """The FDA's approximate pH list (handbook source FDApH): 4.6 or below, by the middle of the range it gives."""
    assert [n for n, c in ACIDIC if not P.acidic(n, c)] == [] and [n for n, c in NOT_JUDGED if P.acidic(n, c)] == []


def test_what_gout_moves_down() -> None:
    yes = ("Beef liver, braised", "Chicken breast, roasted", "Salmon, baked", "Sardines, canned", "Bacon, cooked")
    no = ("Egg, scrambled", "Milk, 1%", "Lentils, boiled", "Spinach, raw", "Gelatin dessert (Jell-O)", "Tofu, firm", "Caesar dressing", "Asparagus, boiled")
    assert all(P.meat_or_fish(n, None) for n in yes) and not any(P.meat_or_fish(n, None) for n in no)


@pytest.mark.safety
def test_a_food_for_a_low_is_never_skipped_or_moved() -> None:
    foods = [food(1, "Orange juice", DRINK, True), food(2, "Orange juice", DRINK), food(3, "Jelly", None, True), food(4, "Chicken chili", None, True)]
    assert P.skipped_ids("vegetarian", True, foods, "none", "none") == {2}
    assert set(P.nudges("like", "less", True, foods)) == {2}


def test_the_points_add_up_and_nothing_chosen_is_nothing() -> None:
    foods = [food(1, "Chicken curry"), food(2, "Rice"), food(3, "Tomato sauce")]
    assert P.nudges("any", "any", False, foods) == {} and P.nudges("none", "none", False, foods) == {}
    assert P.nudges("like", "less", True, foods) == {1: R.PREF_SPICY + R.PREF_GOUT, 3: R.PREF_ACIDIC}


def test_the_words_for_the_ai_give_no_medicine_or_drinking_advice() -> None:
    assert "never tell them to drink more" in P.GOUT_WORDS and "nothing about gout medicine" in P.GOUT_WORDS
    assert "limits in this data come first" in P.GOUT_WORDS and "never advise against treating low blood sugar" in P.GOUT_WORDS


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
