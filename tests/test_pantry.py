"""The pantry (design note 41): items on the shelf, scoped to their owner, and taking what a meal used out of stock."""
from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import pantry


def food(client: TestClient, name: str, grams: float = 100) -> int:
    made = client.post("/api/foods", json={"name": name, "category": "other", "serving_desc": f"1 serving ({grams:g} g)",
                                           "serving_g": grams, "nutrients": {"calories_kcal": 100}})
    assert made.status_code == 201, made.text
    return int(made.json()["id"])


def add(client: TestClient, **fields) -> dict:
    made = client.post("/api/pantry", json={"name": "Oats", **fields})
    assert made.status_code == 201, made.text
    return made.json()


def test_an_item_is_added_shown_changed_and_removed(client: TestClient) -> None:
    assert client.get("/api/pantry").json()["items"] == []
    oats = food(client, "Rolled oats", 40)
    item = add(client, name="  Oats  ", food_id=oats, packs=2, pack_g=500, open_g=320.04, tare_g=35, best_before="2027-03-01",
               barcode="05000112637922")
    assert item["name"] == "Oats" and item["food_name"] == "Rolled oats" and item["place"] == "cupboard"
    assert item["open_g"] == 320.0 and item["on_hand_g"] == 1320.0
    milk = add(client, name="Milk", place="fridge", packs=1)
    assert milk["on_hand_g"] is None  # a pack of unknown size
    names = [i["name"] for i in client.get("/api/pantry").json()["items"]]
    assert names == ["Oats", "Milk"]  # cupboard before fridge

    put = client.put(f"/api/pantry/{item['id']}", json={"name": "Oats", "place": "cupboard", "packs": 0, "open_g": 100})
    assert put.status_code == 200, put.text
    assert put.json()["food_id"] is None and put.json()["on_hand_g"] == 100.0 and put.json()["barcode"] is None
    assert client.delete(f"/api/pantry/{item['id']}").status_code == 204
    assert client.delete(f"/api/pantry/{item['id']}").status_code == 404
    assert [i["name"] for i in client.get("/api/pantry").json()["items"]] == ["Milk"]


@pytest.mark.parametrize("body", [
    {"name": ""}, {"name": "x" * 121}, {"name": "Oats", "place": "shed"}, {"name": "Oats", "packs": -1},
    {"name": "Oats", "packs": 1000}, {"name": "Oats", "pack_g": 0}, {"name": "Oats", "open_g": -1},
    {"name": "Oats", "open_g": 100_001}, {"name": "Oats", "best_before": "2027-02-30"}, {"name": "Oats", "barcode": "12ab5678"},
    {"name": "Oats", "barcode": "1234567"}, {"name": "Oats", "extra": 1}, {"name": "Oats", "open_g": "NaN"},
])
def test_bad_items_are_refused(client: TestClient, body: dict) -> None:
    assert client.post("/api/pantry", json=body).status_code == 400


def test_an_item_may_only_name_a_food_you_may_use(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, other = two_clients
    theirs = food(owner, "Secret oats")
    assert other.post("/api/pantry", json={"name": "Oats", "food_id": theirs}).status_code == 404
    assert other.post("/api/pantry", json={"name": "Oats", "food_id": 999_999}).status_code == 404


def test_someone_elses_item_is_not_found(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, other = two_clients
    oats = food(owner, "Rolled oats", 40)
    item = add(owner, food_id=oats, open_g=200)
    assert other.get("/api/pantry").json()["items"] == []
    assert other.put(f"/api/pantry/{item['id']}", json={"name": "Mine"}).status_code == 404
    assert other.delete(f"/api/pantry/{item['id']}").status_code == 404
    used = other.post("/api/pantry/use", json={"items": [{"food_id": oats, "grams": 50}]}).json()
    assert used["used"] == [] and used["missing"] == [oats]
    assert owner.get("/api/pantry").json()["items"][0]["open_g"] == 200


def test_using_stock_opens_packs_in_order(client: TestClient) -> None:
    oats = food(client, "Rolled oats", 40)
    later = add(client, name="Oats (new bag)", food_id=oats, packs=1, pack_g=500, best_before="2027-06-01")
    sooner = add(client, name="Oats (old bag)", food_id=oats, packs=1, pack_g=500, best_before="2027-01-01")
    open_one = add(client, name="Oats (open)", food_id=oats, open_g=30, best_before="2027-12-01")
    res = client.post("/api/pantry/use", json={"items": [{"food_id": oats, "grams": 40}]})
    assert res.status_code == 200, res.text
    body = res.json()
    # The open pack first (30 g), then the sooner best-before bag is opened for the last 10 g.
    assert [(u["id"], u["grams"], u["on_hand_g"]) for u in body["used"]] == [(open_one["id"], 30.0, 0.0), (sooner["id"], 10.0, 490.0)]
    assert body["short"] == [] and body["missing"] == [] and body["unknown"] == []
    items = {i["id"]: i for i in client.get("/api/pantry").json()["items"]}
    assert items[open_one["id"]]["open_g"] is None
    assert (items[sooner["id"]]["packs"], items[sooner["id"]]["open_g"]) == (0, 490.0)
    assert (items[later["id"]]["packs"], items[later["id"]]["open_g"]) == (1, None)


def test_running_out_is_reported_not_negative(client: TestClient) -> None:
    oats, milk, honey = food(client, "Rolled oats"), food(client, "Milk"), food(client, "Honey")
    add(client, food_id=oats, open_g=25)
    unknown = add(client, name="Milk", food_id=milk, packs=2)
    body = client.post("/api/pantry/use", json={"items": [{"food_id": oats, "grams": 40}, {"food_id": milk, "grams": 200},
                                                           {"food_id": honey, "grams": 10}]}).json()
    assert body["used"][0]["grams"] == 25.0 and body["used"][0]["on_hand_g"] == 0.0
    assert body["short"] == [{"food_id": oats, "grams": 15.0}, {"food_id": milk, "grams": 200.0}]
    assert body["unknown"] == [{"id": unknown["id"], "name": "Milk"}]
    assert body["missing"] == [honey]


@pytest.mark.parametrize("body", [{"items": []}, {"items": [{"food_id": 1, "grams": 0}]}, {"items": [{"food_id": 1}]},
                                  {"items": [{"food_id": 1, "grams": 10, "x": 1}]}, {}])
def test_bad_use_requests_are_refused(client: TestClient, body: dict) -> None:
    assert client.post("/api/pantry/use", json=body).status_code == 400


def test_take_keeps_tenths_exact() -> None:
    items = [{"id": 1, "packs": 3, "pack_g": 33.3, "open_g": 0.1, "best_before": None}]
    out = pantry.take(items, 66.7)  # 0.1 open, then two packs of 33.3: nothing left open
    assert out == {"changes": [{"id": 1, "taken": 66.7, "packs": 1, "open_g": None}], "unknown": [], "short_g": 0.0}
    assert items[0]["packs"] == 3  # the items themselves are not changed
    assert pantry.on_hand(2, None, 5) is None and pantry.on_hand(0, None, 5) == 5.0 and pantry.on_hand(0, None, None) == 0.0


def test_the_item_goes_with_the_account_and_survives_its_food(client: TestClient) -> None:
    oats = food(client, "Rolled oats")
    add(client, food_id=oats, open_g=10)
    conn = sqlite3.connect(client.app.state.settings.db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("DELETE FROM foods WHERE id = ?", (oats,))
    conn.commit()
    assert conn.execute("SELECT food_id FROM pantry_items").fetchone() == (None,)
    conn.execute("DELETE FROM users")
    conn.commit()
    assert conn.execute("SELECT COUNT(*) FROM pantry_items").fetchone()[0] == 0


ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"


def test_the_screen_is_wired_in() -> None:
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    sw = (STATIC / "sw.js").read_text(encoding="utf-8")
    assert 'id="btn-pantry"' in index and 'id="sheet-pantry"' in index
    order = [index.index(f'src="js/{p}"') for p in ("engine/pantry.js", "mock/pantry.js", "views/make.js", "views/pantry.js")]
    assert order == sorted(order)
    for path in ("/js/engine/pantry.js", "/js/mock/pantry.js", "/js/views/pantry.js"):
        assert f"'{path}'" in sw, f"{path} is not kept for offline use"
    view = (STATIC / "js" / "views" / "pantry.js").read_text(encoding="utf-8")
    assert "innerHTML" not in view  # text only, built with h()
    make = (STATIC / "js" / "views" / "make.js").read_text(encoding="utf-8")
    assert "KH.views.pantry.use(used, take.home())" in make  # Make it takes what went in out of stock, after the meal is logged
    applied = make.index("KH.api.applyMeal")
    assert applied < make.index("KH.views.pantry.use(used, take.home())")
