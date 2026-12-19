"""Food prices (design note 53 step 3, schema step 59): what a person paid, from a receipt or typed in. Each price is the
person's own: another person's price is 404 and never shows, and a food they cannot see is 404 on save."""
from __future__ import annotations

import sqlite3

from app import prices as P
from conftest import TestClient
from test_household import food


def test_a_receipt_is_saved_and_the_last_price_of_each_food_shows(client: TestClient) -> None:
    milk = food(client, "Oat milk", 240)
    r = client.post("/api/prices", json={"store": " Whole  Foods ", "bought_on": "2026-12-01", "source": "receipt", "items": [
        {"name": "Oat milk 64oz", "price": 4.49, "food_id": milk, "amount": 1.89, "unit": "l"},
        {"name": "Bag fee", "price": 0.1}]})
    assert r.status_code == 201, r.text
    first = r.json()["prices"]
    assert [(p["name"], p["price_cents"], p["amount"], p["unit"], p["store"]) for p in first] == [
        ("Oat milk 64oz", 449, 1890.0, "ml", "Whole Foods"), ("Bag fee", 10, None, None, "Whole Foods")]
    assert first[0]["per_unit"] == {"cents": 24, "per": "100", "unit": "ml"}
    client.post("/api/prices", json={"bought_on": "2026-12-08", "items": [{"name": "Oat milk", "price": 3.99, "food_id": milk}]})
    latest = client.get("/api/prices/latest").json()["foods"]
    assert list(latest) == [str(milk)] and latest[str(milk)]["price_cents"] == 399
    assert [p["price_cents"] for p in client.get(f"/api/prices?food_id={milk}").json()["prices"]] == [399, 449]
    import io
    import json
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(client.get("/api/me/export.zip").content))
    exported = json.loads(z.read("export.json"))["food_prices"]
    assert [(p["price_cents"], p["food_id"], p["source"]) for p in exported] == [(449, milk, "receipt"), (10, None, "receipt"), (399, milk, "manual")]


def test_bad_prices_days_and_names_are_refused(client: TestClient) -> None:
    def post(**item):
        return client.post("/api/prices", json={"bought_on": item.pop("day", "2026-12-01"), "items": [{"name": "x", "price": 1, **item}]})
    assert post(day="2999-01-01").json()["reason"] == "bad_day"
    assert post(day="2026-02-30").json()["reason"] == "bad_day"
    assert post(name="   ").json()["reason"] == "no_name"
    assert post(price=-1).status_code == 400
    assert post(price=100000.01).status_code == 400
    assert post(unit="cup", amount=1).status_code == 400
    assert post(food_id=999999).status_code == 404
    assert client.post("/api/prices", json={"items": []}).status_code == 400
    assert client.post("/api/prices", json={"items": [{"name": "x", "price": 1}] * 101}).status_code == 400


def test_another_persons_prices_are_404_and_never_show(two_clients) -> None:
    owner, sam = two_clients
    mine = food(owner, "Owner's bread", 50)
    pid = owner.post("/api/prices", json={"bought_on": "2026-12-01", "items": [{"name": "Bread", "price": 3, "food_id": mine}]}).json()["prices"][0]["id"]
    assert sam.get("/api/prices").json()["prices"] == []
    assert sam.get("/api/prices/latest").json()["foods"] == {}
    assert sam.delete(f"/api/prices/{pid}").status_code == 404
    assert sam.post("/api/prices", json={"bought_on": "2026-12-01", "items": [{"name": "x", "price": 1, "food_id": mine}]}).status_code == 404
    assert owner.delete(f"/api/prices/{pid}").status_code == 204
    assert owner.get("/api/prices").json()["prices"] == []


def test_deleting_an_account_deletes_its_prices_and_only_its_own(two_clients) -> None:
    from conftest import USER_PASSWORD
    owner, sam = two_clients
    owner.post("/api/prices", json={"bought_on": "2026-12-01", "items": [{"name": "Mine", "price": 1}]})
    sam.post("/api/prices", json={"bought_on": "2026-12-01", "items": [{"name": "Sam's", "price": 2}]})
    sam_id = sam.get("/api/me").json()["id"]
    assert sam.request("DELETE", "/api/me", json={"password": USER_PASSWORD, "confirm": "DELETE"}).status_code == 204
    conn = sqlite3.connect(owner.app.state.settings.db_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM food_prices WHERE user_id = ?", (sam_id,)).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM food_prices").fetchone()[0] == 1
    finally:
        conn.close()


def test_pure_rules() -> None:
    assert P.to_cents(3.495) == 350 and P.to_cents(True) is None and P.to_cents(-0.01) is None
    assert P.to_amount(1, "lb") == (453.59, "g") and P.to_amount(1, "cup") == (None, None)
    assert P.clean_day("2026-12-20", "2026-12-19") == "2026-12-20" and P.clean_day("2026-12-21", "2026-12-19") is None
    assert P.per_unit(499, 6, "pcs") == {"cents": 83, "per": "1", "unit": "pcs"}
