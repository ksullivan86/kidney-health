"""The recipe book (schema step 56, ``app/recipes.py``, design note 53 step 8): which saved meals are recipes, details (times,
tags, rating, favourite), the pantry check, scaling, timers in the steps, Cooked it (with and without the pantry), Missing to a
shopping list, and the checks that keep other people out."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from app import recipes as R
from conftest import TestClient
from test_household import food

ROOT = Path(__file__).resolve().parents[1]


def recipe(client: TestClient, name: str, items: list[tuple[int, float]], servings_made: float = 4, steps: list[str] | None = None) -> int:
    r = client.post("/api/meals", json={"name": name, "items": [{"food_id": f, "servings": s} for f, s in items],
                                        "servings_made": servings_made, "steps": steps})
    assert r.status_code == 201, r.text
    return int(r.json()["id"])


def book(client: TestClient, **query) -> dict:
    r = client.get("/api/recipes", params=query)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture()
def chili(client: TestClient) -> dict:
    beans = food(client, "Black beans", 100)
    rice = food(client, "Rice", 50)
    toast = food(client, "Toast", 30)
    meal_id = recipe(client, "Chili", [(beans, 4), (rice, 2)], 4, ["Brown the onion 5 minutes.", "Simmer 20 to 25 minutes."])
    plain = client.post("/api/meals", json={"name": "Breakfast", "items": [{"food_id": toast, "servings": 1}]})
    assert plain.status_code == 201
    return {"id": meal_id, "beans": beans, "rice": rice, "plain": plain.json()["id"]}


def test_only_recipes_are_listed(client: TestClient, chili) -> None:
    got = book(client)
    assert [r["name"] for r in got["recipes"]] == ["Chili"]
    first = got["recipes"][0]
    assert first == {**first, "servings_made": 4, "steps": 2, "items": 2, "have": 0, "some": 0, "missing": 2, "favourite": False,
                     "cooked_count": 0, "last_cooked": None, "tags": [], "rating": None}
    assert client.get(f"/api/recipes/{chili['plain']}").status_code == 404


def test_details_are_saved_and_tags_tidied(client: TestClient, chili) -> None:
    r = client.patch(f"/api/recipes/{chili['id']}", json={"prep_min": 10, "cook_min": 30, "tags": [" Dinner ", "dinner", "Soup  pot"],
                                                         "rating": 4, "favourite": True})
    assert r.status_code == 200, r.text
    assert (r.json()["tags"], r.json()["rating"], r.json()["favourite"], r.json()["prep_min"]) == (["dinner", "soup pot"], 4, True, 10)
    again = client.patch(f"/api/recipes/{chili['id']}", json={"rating": 0})  # 0 clears; the rest stays
    assert again.json()["rating"] is None and again.json()["tags"] == ["dinner", "soup pot"]
    assert book(client)["tags"] == ["dinner", "soup pot"]
    assert [x["name"] for x in book(client, tag="Dinner")["recipes"]] == ["Chili"]
    assert book(client, tag="lunch")["recipes"] == []
    assert [x["name"] for x in book(client, favourite=True)["recipes"]] == ["Chili"]
    assert client.patch(f"/api/recipes/{chili['id']}", json={"rating": 6}).status_code == 400
    assert client.patch(f"/api/recipes/{chili['id']}", json={"colour": "red"}).status_code == 400


def test_search_matches_name_tag_and_food(client: TestClient, chili) -> None:
    assert [x["name"] for x in book(client, q="beans")["recipes"]] == ["Chili"]
    assert [x["name"] for x in book(client, q="chi RICE")["recipes"]] == ["Chili"]
    assert book(client, q="pasta")["recipes"] == []


def test_the_pantry_check_and_what_can_i_make(client: TestClient, chili) -> None:
    client.post("/api/pantry", json={"name": "Beans", "food_id": chili["beans"], "packs": 1, "pack_g": 400})
    client.post("/api/pantry", json={"name": "Rice", "food_id": chili["rice"], "packs": 1, "pack_g": 60})
    first = book(client)["recipes"][0]
    assert (first["have"], first["some"], first["missing"]) == (1, 1, 0)  # 400 g beans is enough; 60 g of 100 g rice is some
    assert book(client, can_make=True)["recipes"] == []
    detail = client.get(f"/api/recipes/{chili['id']}", params={"servings": 2}).json()  # half: 200 g beans, 50 g rice
    assert [(i["name"], i["grams"], i["status"], i["to_buy_g"]) for i in detail["ingredients"]] == [
        ("Black beans", 200.0, "have", None), ("Rice", 50.0, "have", None)]
    client.post("/api/pantry", json={"name": "More rice", "food_id": chili["rice"], "packs": 1, "pack_g": 100})
    assert [x["name"] for x in book(client, can_make=True)["recipes"]] == ["Chili"]


def test_the_steps_carry_their_timers(client: TestClient, chili) -> None:
    detail = client.get(f"/api/recipes/{chili['id']}").json()
    assert detail["servings"] == 4
    assert [s["timers"] for s in detail["steps"]] == [[{"seconds": 300, "label": "5 minutes"}], [{"seconds": 1500, "label": "20 to 25 minutes"}]]


def test_cooked_it_keeps_the_day_and_can_take_from_the_pantry(client: TestClient, chili) -> None:
    client.post("/api/pantry", json={"name": "Beans", "food_id": chili["beans"], "packs": 1, "pack_g": 400})
    r = client.post(f"/api/recipes/{chili['id']}/cooked", json={"servings": 4})
    assert r.status_code == 201, r.text
    assert r.json()["used"] == [] and r.json()["recipe"]["cooked_count"] == 1
    shelf = client.get("/api/pantry").json()["items"][0]
    assert shelf["packs"] == 1  # without use_pantry nothing is taken
    r = client.post(f"/api/recipes/{chili['id']}/cooked", json={"servings": 2, "use_pantry": True})
    assert r.status_code == 201, r.text
    assert [(u["name"], u["grams"]) for u in r.json()["used"]] == [("Beans", 200.0)]
    assert r.json()["missing"] == [chili["rice"]]
    assert r.json()["recipe"]["cooked_count"] == 2 and r.json()["recipe"]["last_cooked"] == r.json()["cooked"]["cooked_on"]
    assert len(client.get(f"/api/recipes/{chili['id']}").json()["history"]) == 2
    assert client.post(f"/api/recipes/{chili['id']}/cooked", json={"servings": 0}).status_code == 400


def test_missing_goes_on_a_shopping_list_less_what_the_pantry_has(client: TestClient, chili) -> None:
    client.post("/api/pantry", json={"name": "Beans", "food_id": chili["beans"], "packs": 1, "pack_g": 150})
    list_id = client.get("/api/shopping-lists").json()["lists"][0]["id"]
    r = client.post(f"/api/recipes/{chili['id']}/to-list", json={"list_id": list_id, "servings": 4})
    assert r.json() == {"added": 2, "merged": 0, "skipped": 0}, r.text
    rows = {i["name"]: i["amount"] for i in client.get(f"/api/shopping-lists/{list_id}").json()["items"]}
    assert rows == {"Black beans": "250 g", "Rice": "100 g"}


def test_another_persons_recipe_and_list_are_404(two_clients) -> None:
    owner, sam = two_clients
    beans = food(owner, "Beans", 100)
    meal_id = recipe(owner, "Chili", [(beans, 2)])
    assert sam.get(f"/api/recipes/{meal_id}").status_code == 404
    assert sam.patch(f"/api/recipes/{meal_id}", json={"favourite": True}).status_code == 404
    assert sam.post(f"/api/recipes/{meal_id}/cooked", json={"servings": 1}).status_code == 404
    sams_list = sam.get("/api/shopping-lists").json()["lists"][0]["id"]
    assert sam.post(f"/api/recipes/{meal_id}/to-list", json={"list_id": sams_list, "servings": 1}).status_code == 404
    assert owner.post(f"/api/recipes/{meal_id}/to-list", json={"list_id": sams_list, "servings": 1}).status_code == 404
    assert sam.get("/api/recipes").json()["recipes"] == []


def test_deleting_the_saved_meal_takes_its_details_and_history(client: TestClient, chili) -> None:
    client.patch(f"/api/recipes/{chili['id']}", json={"favourite": True})
    client.post(f"/api/recipes/{chili['id']}/cooked", json={"servings": 1})
    assert client.delete(f"/api/meals/{chili['id']}").status_code == 204
    assert book(client)["recipes"] == []



def test_deleting_an_account_deletes_its_recipe_rows_and_only_its_own(two_clients) -> None:
    import sqlite3

    from conftest import USER_PASSWORD
    owner, sam = two_clients
    mine = recipe(owner, "Chili", [(food(owner, "Beans", 100), 2)])
    owner.patch(f"/api/recipes/{mine}", json={"favourite": True})
    owner.post(f"/api/recipes/{mine}/cooked", json={"servings": 1})
    theirs = recipe(sam, "Soup", [(food(sam, "Leek", 100), 2)])
    sam.patch(f"/api/recipes/{theirs}", json={"rating": 5})
    sam.post(f"/api/recipes/{theirs}/cooked", json={"servings": 1})
    sam_id = sam.get("/api/me").json()["id"]
    assert sam.request("DELETE", "/api/me", json={"password": USER_PASSWORD, "confirm": "DELETE"}).status_code == 204
    conn = sqlite3.connect(owner.app.state.settings.db_path)
    for table in ("recipe_details", "recipe_cooks"):
        assert conn.execute(f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (sam_id,)).fetchone()[0] == 0
        assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 1
    conn.close()


@pytest.mark.parametrize(("step", "want"), [
    ("Bake 20 to 25 minutes.", [1500]),
    ("Simmer 1 hour 30 minutes, then rest 10 min", [5400, 600]),
    ("Cook 1 1/2 hours", [5400]),
    ("Boil ½ hour", [1800]),
    ("Preheat to 350 F", []),
    ("Step 1 mix", []),
])
def test_timers_in(step: str, want: list[int]) -> None:
    assert [t["seconds"] for t in R.timers_in(step)] == want


def test_the_vectors_are_current() -> None:
    done = subprocess.run([sys.executable, str(ROOT / "tests" / "data" / "gen_recipe_vectors.py"), "--check"], capture_output=True,
                          text=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
