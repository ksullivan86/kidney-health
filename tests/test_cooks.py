"""Cook together (design note 57): one pot that several people fill, scoped to its owner or their household."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app import batches, cooks
from conftest import DAY
from test_batches import food
from test_household import code, join
from test_household import make as household


def recipe(client: TestClient) -> dict:
    onion = food(client, "Onion", 100, calories_kcal=40)
    beef = food(client, "Beef", 100, calories_kcal=250, protein_g=26)
    made = client.post("/api/meals", json={"name": "Stew", "items": [{"food_id": onion, "servings": 2}, {"food_id": beef, "servings": 5}]})
    assert made.status_code == 201, made.text
    return made.json()


def pot(client: TestClient, **body) -> dict:
    made = client.post("/api/cooks", json={"name": "Stew", **body})
    assert made.status_code == 201, made.text
    return made.json()


def shown(cook: dict) -> list[tuple]:
    return [(i["id"], i["food_name"], i["servings"], i["added"], i["by"]) for i in cook["items"]]


def test_a_recipe_goes_in_the_pot_and_becomes_a_batch(client: TestClient) -> None:
    assert client.get("/api/cooks").json() == {"cooks": [], "shared": False}
    meal = recipe(client)
    cook = pot(client, meal_id=meal["id"])
    assert shown(cook) == [(1, "Onion", 2, False, None), (2, "Beef", 5, False, None)]
    url = f"/api/cooks/{cook['id']}"
    assert client.post(f"{url}/finish", json={"total_g": 900}).status_code == 422  # nothing is in it yet
    assert shown(client.put(f"{url}/items/2", json={"servings": 4.5, "adding": True}).json())[1] == (2, "Beef", 4.5, True, "You")
    salt = food(client, "Broth", 240, sodium_mg=700)
    more = client.post(f"{url}/items", json={"food_id": salt, "servings": 2}).json()
    assert shown(more)[2] == (3, "Broth", 2, True, "You")
    client.post(f"{url}/items", json={"food_id": salt, "servings": 1})
    assert client.delete(f"{url}/items/3").json()["items"][-1]["id"] == 4  # an id is not used twice
    assert client.post(f"{url}/items", json={"food_id": salt, "servings": 1}).json()["items"][-1]["id"] == 5
    done = client.post(f"{url}/finish", json={"total_g": 930})
    assert done.status_code == 201, done.text
    batch = done.json()
    # The onion nobody added is left out, and the broth added twice is one food.
    assert [(i["food_name"], i["servings"]) for i in batch["items"]] == [("Beef", 4.5), ("Broth", 2)]
    assert batch["total_g"] == batch["left_g"] == 930 and batch["meal_id"] == meal["id"]
    assert client.get("/api/batches").json()["batches"] == [batch]
    assert client.get("/api/cooks").json()["cooks"] == [] and client.get(url).status_code == 404
    assert client.get(f"/api/log?date={DAY}").json()["entries"] == []  # nothing is logged


def test_bad_requests_are_refused(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert client.post("/api/cooks", json={"name": " "}).status_code == 400
    assert client.post("/api/cooks", json={"name": "Soup", "meal_id": 999}).status_code == 404
    cook = pot(client)
    url = f"/api/cooks/{cook['id']}"
    onion = food(client, "Onion", 100)
    for body in ({"food_id": onion, "servings": 0}, {"food_id": onion}, {"food_id": onion, "servings": 1, "by": 1}):
        assert client.post(f"{url}/items", json=body).status_code == 400
    assert client.post(f"{url}/items", json={"food_id": 999_999, "servings": 1}).status_code == 404
    assert client.put(f"{url}/items/7", json={"servings": 1}).status_code == 404
    monkeypatch.setattr(cooks, "MAX_ITEMS", 1)
    assert client.post(f"{url}/items", json={"food_id": onion, "servings": 1}).status_code == 201
    assert client.post(f"{url}/items", json={"food_id": onion, "servings": 1}).json()["detail"] == "A pot can hold at most 1 ingredients."
    monkeypatch.setattr(cooks, "MAX_COOKS", 1)
    assert client.post("/api/cooks", json={"name": "Soup"}).status_code == 409
    monkeypatch.setattr(cooks, "MAX_BATCHES", 0)
    assert client.post(f"{url}/finish", json={"total_g": 100}).status_code == 409
    assert client.get(url).status_code == 200  # still there to finish later
    assert batches.MAX_BATCHES > 0


def test_a_household_fills_one_pot(two_clients: tuple[TestClient, TestClient]) -> None:
    ana, ben = two_clients
    household(ana)
    join(ben, code(ana))
    names = {m["you"]: m["name"] for m in ana.get("/api/household").json()["household"]["members"]}
    cook = pot(ana, meal_id=recipe(ana)["id"])
    url = f"/api/cooks/{cook['id']}"
    seen = ben.get("/api/cooks").json()
    assert seen["shared"] and [c["id"] for c in seen["cooks"]] == [cook["id"]] and seen["cooks"][0]["meal_id"] is None
    # Ben puts in Ana's own food, and something of his own.
    assert shown(ben.put(f"{url}/items/1", json={"servings": 2.2, "adding": True}).json())[0] == (1, "Onion", 2.2, True, "You")
    assert shown(ana.get(url).json())[0] == (1, "Onion", 2.2, True, names[False])
    late = ana.put(f"{url}/items/1", json={"servings": 2, "adding": True})
    assert late.status_code == 409 and late.json()["detail"] == f"{names[False]} already added this."
    assert shown(ana.put(f"{url}/items/1", json={"servings": 2.1}).json())[0] == (1, "Onion", 2.1, True, names[False])  # a correction
    carrot = food(ben, "Ben's carrots", 100)
    assert ben.post(f"{url}/items", json={"food_id": carrot, "servings": 3}).status_code == 201
    batch = ana.post(f"{url}/finish", json={"total_g": 510}).json()
    assert [i["food_name"] for i in batch["items"]] == ["Onion", "Ben's carrots"]
    # Each eats from it into their own log.
    bowl = {"grams": 51, "date": DAY, "meal": "dinner"}
    assert ben.post(f"/api/batches/{batch['id']}/serve", json=bowl).status_code == 201
    assert len(ben.get(f"/api/log?date={DAY}").json()["entries"]) == 2 and ana.get(f"/api/log?date={DAY}").json()["entries"] == []


def test_adding_at_the_same_time_loses_nothing(client: TestClient) -> None:
    url = f"/api/cooks/{pot(client)['id']}"
    onion = food(client, "Onion", 100)
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(lambda n: client.post(f"{url}/items", json={"food_id": onion, "servings": n}).status_code, range(1, 9)))
    assert codes == [201] * 8
    items = client.get(url).json()["items"]
    assert sorted(i["servings"] for i in items) == list(range(1, 9)) and len({i["id"] for i in items}) == 8


def test_someone_elses_pot_is_not_found(two_clients: tuple[TestClient, TestClient]) -> None:
    ana, ben = two_clients
    cook = pot(ana, meal_id=recipe(ana)["id"])
    url = f"/api/cooks/{cook['id']}"
    assert ben.get("/api/cooks").json() == {"cooks": [], "shared": False}
    onion = food(ben, "Onion", 100)
    for method, path, body in (("GET", url, None), ("DELETE", url, None), ("POST", f"{url}/items", {"food_id": onion, "servings": 1}),
                               ("PUT", f"{url}/items/1", {"servings": 1, "adding": True}), ("DELETE", f"{url}/items/1", None),
                               ("POST", f"{url}/finish", {"total_g": 100})):
        assert ben.request(method, path, json=body).status_code == 404, (method, path)
    assert ben.post("/api/cooks", json={"name": "Stew", "meal_id": recipe(ana)["id"]}).status_code == 404  # nor their recipe
    assert ana.get(url).json() == cook


def test_leaving_hands_the_pot_on_and_hides_the_name(two_clients: tuple[TestClient, TestClient]) -> None:
    ana, ben = two_clients
    household(ana)
    join(ben, code(ana))
    cook = pot(ben, meal_id=recipe(ben)["id"])
    url = f"/api/cooks/{cook['id']}"
    ben.put(f"{url}/items/1", json={"servings": 2, "adding": True})
    assert ben.post("/api/household/leave").status_code == 204
    assert ben.get(url).status_code == 404
    kept = ana.get(url).json()
    assert shown(kept)[0] == (1, "Onion", 2, True, None)  # added, but no longer by whom
    assert ana.post(f"{url}/finish", json={"total_g": 200}).status_code == 201
