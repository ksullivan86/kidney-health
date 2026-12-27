"""Which food a spoken or typed name means, on the shipped list. The cooking foods for reading recipes (raw meat, instant coffee powder)
never stand in the way of the food people eat."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.foods import search_foods
from app.mcp import tools as T
from conftest import make_settings, signed_in_client

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def app(tmp_path_factory: pytest.TempPathFactory):
    folder = tmp_path_factory.mktemp("names")
    with signed_in_client(make_settings(folder, ROOT / "data" / "foods.json")):
        con = sqlite3.connect(next(folder.rglob("kidney.db")))
        con.row_factory = sqlite3.Row
        user = con.execute("SELECT id FROM users").fetchone()[0]
        yield SimpleNamespace(conn=con, user=SimpleNamespace(id=user))
        con.close()


@pytest.fixture(scope="module")
def find(app: SimpleNamespace):
    return lambda text: T.find_food(app, text)


@pytest.mark.parametrize("said, food", [
    ("coffee", "Coffee, brewed"), ("steak", "Beef, top sirloin steak, broiled"), ("pork chop", "Pork loin chop, broiled"),
    ("Coffee, instant, dry", "Coffee, instant, dry"),  # the exact name still finds it
])
def test_the_food_people_eat_is_found(find, said: str, food: str) -> None:
    got = find(said)
    assert isinstance(got, T.Found) and got.row["name"] == food


@pytest.mark.parametrize("said", ["flour", "rice"])
def test_a_name_for_several_foods_is_asked_about(find, said: str) -> None:
    got = find(said)
    assert not isinstance(got, T.Found) and got["reason"] == "several_matches"


# What people type or say for something they ate. Add, photo and Describe matching all use this search.
PLAIN_NAMES = """almond milk, almonds, apple, apple juice, apple pie, asparagus, avocado, bacon, bagel, baked potato, banana, beans, beef, beer,
beets, blueberries, bread, broccoli, brown rice, burger, cabbage, cake, candy, cantaloupe, carrots, cauliflower, celery, cereal, cheddar,
cheese, cherries, chicken, chicken breast, chicken soup, chickpeas, chips, cod, coffee, cola, coleslaw, cookie, corn, cottage cheese, crab,
crackers, cream cheese, cucumber, egg, eggplant, eggs, fish, french fries, granola, grapes, gravy, green beans, grits, ham, honey, hot dog,
hummus, ice cream, jam, jelly, juice, kale, ketchup, kidney beans, lasagna, lettuce, macaroni, mango, mashed potatoes, mayonnaise, melon,
milk, mozzarella, muffin, mushrooms, mustard, nuts, oatmeal, okra, onion, orange, orange juice, pancake, parmesan, pasta, peach, peanut butter,
peanuts, pear, peas, pepperoni, pineapple, pinto beans, pizza, plum, popcorn, pork, pork chop, potato, pretzels, prunes, raisins, raspberries,
rice, salad, salmon, salsa, sausage, shrimp, soup, sour cream, soy milk, spaghetti, spinach, squash, steak, strawberries, sweet potato, swiss, tea,
tofu, tomato, tomato soup, tortilla, tuna, turkey, turkey breast, turnip, vodka, waffle, water, watermelon, white rice, wine, yogurt,
zucchini""".replace("\n", " ").split(", ")


@pytest.mark.parametrize("name", PLAIN_NAMES)
def test_a_plain_name_finds_a_food_to_eat_first(app, name: str) -> None:
    first = search_foods(app.conn, app.user.id, name, limit=1)[0]
    assert "ingredient" not in first["flags"], first["name"]


@pytest.mark.parametrize("words, food", [
    ("instant coffee", "Coffee, instant, dry"), ("spaghetti squash", "Spaghetti squash, raw"), ("swiss chard", "Swiss chard, raw"),
    ("apple pie filling", "Apple pie filling, canned"), ("flour", "Flour, all-purpose"),
])
def test_a_cooking_food_is_found_when_the_words_name_it(app, words: str, food: str) -> None:
    assert search_foods(app.conn, app.user.id, words, limit=1)[0]["name"] == food
