"""The pantry's links to Grocy and Tandoor (design note 41 §5; app/pantry_links.py, app/pantry_apps.py).

A fake Grocy and a fake Tandoor answer behind the app's real checked transport (as in tests/test_list_sync.py); nothing touches
the network. Covered: the admin's switch; sign-in and isolation; a test account; the key is write-only and sealed for its owner;
a new address needs the key again; Test; bringing Grocy's stock in (units, places, barcodes, dates, updating and emptying);
taking used grams out of Grocy; Tandoor's on-hand mark by exact name; errors in short codes.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest

from app import crypto
from app.db import connect
from conftest import HTTPS_URL, TestClient, add_user, find_food, make_settings, signed_in_client
from lists_support import PUBLIC

KEY = "pantry-app-key-0123456789abcdef-test"


@dataclass
class FakeApps:
    """grocy.example.com answers like Grocy, tandoor.example.com like Tandoor. Every request is recorded."""

    stock: list[dict[str, Any]] = field(default_factory=list)
    units: list[dict[str, Any]] = field(default_factory=lambda: [{"id": 1, "name": "Piece"}, {"id": 2, "name": "g"}, {"id": 3, "name": "kg"}])
    locations: list[dict[str, Any]] = field(default_factory=lambda: [{"id": 1, "name": "Pantry", "is_freezer": 0},
                                                                     {"id": 2, "name": "Fridge", "is_freezer": 0},
                                                                     {"id": 3, "name": "Chest", "is_freezer": 1}])
    barcodes: list[dict[str, Any]] = field(default_factory=list)
    foods: list[dict[str, Any]] = field(default_factory=list)
    fail: bool = False
    calls: list[dict[str, Any]] = field(default_factory=list)

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        parts = urlsplit(str(request.url))
        body = json.loads(request.content) if request.content else None
        host = (request.headers.get("host") or "").split(":")[0]  # the checked transport connects to the checked address
        call = {"method": request.method, "host": host, "path": parts.path, "query": parse_qs(parts.query), "body": body,
                "headers": dict(request.headers)}
        self.calls.append(call)
        if self.fail:
            return httpx2.Response(500)
        if host == "grocy.example.com":
            if request.headers.get("grocy-api-key") != KEY:
                return httpx2.Response(401)
            return self._grocy(request.method, parts.path, body)
        if request.headers.get("authorization") != f"Bearer {KEY}":
            return httpx2.Response(401)
        return self._tandoor(request.method, parts.path, call["query"], body)

    def _grocy(self, method: str, path: str, body: Any) -> httpx2.Response:
        if method == "GET" and path == "/api/system/info":
            return httpx2.Response(200, json={"grocy_version": {"Version": "4.5.0"}})
        objects = {"/api/stock": self.stock, "/api/objects/quantity_units": self.units, "/api/objects/locations": self.locations,
                   "/api/objects/product_barcodes": self.barcodes}
        if method == "GET" and path in objects:
            return httpx2.Response(200, json=objects[path])
        if method == "POST" and path.startswith("/api/stock/products/") and path.endswith("/consume"):
            return httpx2.Response(200, json=[{"id": 1}])
        return httpx2.Response(404)

    def _tandoor(self, method: str, path: str, query: dict[str, list[str]], body: Any) -> httpx2.Response:
        if method == "GET" and path == "/api/food/":
            q = (query.get("query") or [""])[0].lower()
            hits = [f for f in self.foods if q in f["name"].lower()]
            return httpx2.Response(200, json={"count": len(hits), "next": None, "previous": None, "results": hits})
        if method == "PATCH" and path.startswith("/api/food/"):
            food_id = int(path.split("/")[3])
            for food in self.foods:
                if food["id"] == food_id:
                    food["food_onhand"] = body["food_onhand"]
                    return httpx2.Response(200, json=food)
        return httpx2.Response(404)


def attach(app: Any, fake: FakeApps) -> FakeApps:
    net = app.state.list_sync_net
    net.resolver = lambda host, port: [PUBLIC]
    net.direct = httpx2.MockTransport(fake.handler)
    net.use_env_proxy = False
    return fake


def db(client: TestClient) -> sqlite3.Connection:
    return connect(client.app.state.settings.db_path)


@pytest.fixture
def on(tmp_path: Path, foods_json: Path):
    s = make_settings(tmp_path, foods_json)
    with signed_in_client(s, base_url=HTTPS_URL) as admin:
        assert admin.patch("/api/admin/settings", json={"lists.sync_enabled": True}).status_code == 200
        yield admin


def link(client: TestClient, app: str) -> dict[str, Any]:
    r = client.put(f"/api/pantry/links/{app}", json={"base_url": f"https://{app}.example.com/", "key": KEY})
    assert r.status_code == 200, r.text
    return r.json()


def stock_entry(pid: int, name: str, amount: float, unit: int, location: int = 1, opened: float = 0, best: str = "2027-05-01") -> dict:
    return {"product_id": pid, "amount": amount, "amount_opened": opened, "best_before_date": best,
            "product": {"id": pid, "name": name, "qu_id_stock": unit, "location_id": location}}


# --------------------------------------------------------------------------- #
# The switch, sign-in, isolation, the key
# --------------------------------------------------------------------------- #


def test_off_by_default_answers_and_every_other_route_is_404(client: TestClient) -> None:
    assert client.get("/api/pantry/links").json() == {"enabled": False, "can_use": False, "private_hosts": False, "apps": [], "links": []}
    assert client.put("/api/pantry/links/grocy", json={"base_url": "https://grocy.example.com", "key": KEY}).status_code == 404
    assert client.delete("/api/pantry/links/grocy").status_code == 404
    assert client.post("/api/pantry/links/grocy/test").status_code == 404
    assert client.post("/api/pantry/links/grocy/import").status_code == 404
    assert client.post("/api/pantry/links/tandoor/on-hand").status_code == 404


def test_anonymous_is_401(anon_client: TestClient) -> None:
    assert anon_client.get("/api/pantry/links").status_code == 401
    assert anon_client.post("/api/pantry/links/grocy/import").status_code == 401


def test_on_lists_the_two_apps(on: TestClient) -> None:
    body = on.get("/api/pantry/links").json()
    assert body["enabled"] is True and body["links"] == [] and [a["id"] for a in body["apps"]] == ["grocy", "tandoor"]
    assert on.put("/api/pantry/links/mealie", json={"base_url": "https://x.example.com", "key": KEY}).status_code == 400


def test_another_person_never_sees_or_uses_a_link(on: TestClient) -> None:
    fake = attach(on.app, FakeApps())
    link(on, "grocy")
    link(on, "tandoor")
    sam = add_user(on)
    assert sam.get("/api/pantry/links").json()["links"] == []
    for path in ("/api/pantry/links/grocy/test", "/api/pantry/links/grocy/import", "/api/pantry/links/tandoor/on-hand"):
        assert sam.post(path).status_code == 404
    assert sam.delete("/api/pantry/links/grocy").status_code == 404
    assert fake.calls == []
    assert len(on.get("/api/pantry/links").json()["links"]) == 2


def test_a_test_account_cannot_link(on: TestClient) -> None:
    sam = add_user(on)
    with db(on) as conn:
        conn.execute("UPDATE users SET is_test_account = 1 WHERE username = 'sam'")
    assert sam.get("/api/pantry/links").json()["can_use"] is False
    r = sam.put("/api/pantry/links/grocy", json={"base_url": "https://grocy.example.com", "key": KEY})
    assert r.status_code == 403 and "Test accounts" in r.json()["detail"]


def test_the_key_is_write_only_and_sealed_for_its_owner(on: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    fake = attach(on.app, FakeApps())
    out = link(on, "grocy")
    assert out["base_url"] == "https://grocy.example.com" and out["key_set"] is True and KEY not in json.dumps(out)
    assert KEY not in on.get("/api/pantry/links").text
    assert on.post("/api/pantry/links/grocy/test").json()["ok"] is True
    assert fake.calls and all(KEY not in r.getMessage() for r in caplog.records)
    assert KEY.encode() not in Path(on.app.state.settings.db_path).read_bytes()
    with db(on) as conn:
        row = conn.execute("SELECT user_id, key_enc FROM pantry_links").fetchone()
    keyring = on.app.state.auth.require_keyring()
    assert keyring.unseal(row["key_enc"], purpose="pantry-link", owner=row["user_id"]) == {"key": KEY}
    with pytest.raises(crypto.InvalidToken):
        keyring.unseal(row["key_enc"], purpose="pantry-link", owner=row["user_id"] + 1)


def test_a_new_address_needs_the_key_again(on: TestClient) -> None:
    link(on, "grocy")
    r = on.put("/api/pantry/links/grocy", json={"base_url": "https://other.example.com"})
    assert r.status_code == 400 and "Enter the key again" in r.json()["detail"]
    r = on.put("/api/pantry/links/grocy", json={"base_url": "https://grocy.example.com"})
    assert r.status_code == 200 and r.json()["key_set"] is True
    assert on.put("/api/pantry/links/tandoor", json={"base_url": "https://tandoor.example.com"}).status_code == 400
    assert on.put("/api/pantry/links/grocy", json={"base_url": "http://10.0.0.5", "key": KEY}).status_code == 400  # no home hosts allowed
    assert on.delete("/api/pantry/links/grocy").status_code == 204
    assert on.get("/api/pantry/links").json()["links"] == []


def test_test_reports_a_short_code(on: TestClient) -> None:
    fake = attach(on.app, FakeApps())
    link(on, "tandoor")
    ok = on.post("/api/pantry/links/tandoor/test").json()
    assert ok["ok"] is True and ok["link"]["last_test_error"] is None
    assert fake.calls[-1]["path"] == "/api/food/" and fake.calls[-1]["query"] == {"page_size": ["1"]}
    fake.fail = True
    bad = on.post("/api/pantry/links/tandoor/test").json()
    assert bad["ok"] is False and bad["error"] == "app_error" and bad["link"]["last_test_error"] == "app_error"


# --------------------------------------------------------------------------- #
# Grocy
# --------------------------------------------------------------------------- #


def test_grocy_stock_is_brought_in_and_kept_up_to_date(on: TestClient) -> None:
    fake = attach(on.app, FakeApps(
        stock=[stock_entry(7, "Rolled oats", 1.25, 3), stock_entry(8, "Milk", 2, 1, location=2, opened=1, best="2999-12-31"),
               stock_entry(9, "Peas", 450, 2, location=3), {"product_id": "x", "amount": 1}],
        barcodes=[{"product_id": 7, "barcode": "05000112637922"}, {"product_id": 8, "barcode": "not-digits"}]))
    link(on, "grocy")
    r = on.post("/api/pantry/links/grocy/import")
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["added"], body["updated"], body["emptied"], body["error"]) == (3, 0, 0, None) and body["link"]["last_sync_at"]
    assert all(c["method"] == "GET" for c in fake.calls)
    items = {i["name"]: i for i in on.get("/api/pantry").json()["items"]}
    oats, milk, peas = items["Rolled oats"], items["Milk"], items["Peas"]
    assert (oats["place"], oats["packs"], oats["open_g"], oats["barcode"], oats["link_app"], oats["link_id"]) == \
        ("cupboard", 0, 1250.0, "05000112637922", "grocy", "7")
    assert (milk["place"], milk["packs"], milk["open_g"], milk["best_before"], milk["barcode"]) == ("fridge", 1, None, None, None)
    assert (peas["place"], peas["open_g"], peas["best_before"]) == ("freezer", 450.0, "2027-05-01")

    # The person links the milk to a food and weighs the open carton; Grocy then has less oats and no peas.
    milk_food = find_food(on, "juice")
    on.put(f"/api/pantry/{milk['id']}", json={"name": "Milk", "food_id": milk_food["id"], "place": "fridge", "packs": 1, "open_g": 600,
                                             "pack_g": 1000})
    fake.stock = [stock_entry(7, "Rolled oats", 0.5, 3), stock_entry(8, "Milk", 2, 1, location=2, opened=1)]
    again = on.post("/api/pantry/links/grocy/import").json()
    assert (again["added"], again["updated"], again["emptied"]) == (0, 2, 1)
    items = {i["name"]: i for i in on.get("/api/pantry").json()["items"]}
    assert items["Rolled oats"]["open_g"] == 500.0
    assert (items["Milk"]["food_id"], items["Milk"]["open_g"], items["Milk"]["pack_g"]) == (milk_food["id"], 600.0, 1000.0)
    assert (items["Peas"]["packs"], items["Peas"]["open_g"]) == (0, None)


def test_using_stock_takes_grams_out_of_grocy(on: TestClient) -> None:
    fake = attach(on.app, FakeApps(stock=[stock_entry(7, "Rolled oats", 1.25, 3), stock_entry(9, "Peas", 450, 2),
                                          stock_entry(8, "Eggs", 6, 1)]))
    link(on, "grocy")
    on.post("/api/pantry/links/grocy/import")
    items = {i["name"]: i for i in on.get("/api/pantry").json()["items"]}
    oats, peas, eggs = find_food(on, "banana"), find_food(on, "apple, raw"), find_food(on, "egg")
    for name, food in (("Rolled oats", oats), ("Peas", peas), ("Eggs", eggs)):
        it = items[name]
        assert on.put(f"/api/pantry/{it['id']}", json={"name": name, "food_id": food["id"], "packs": it["packs"], "pack_g": 60 if name == "Eggs" else None,
                                                     "open_g": it["open_g"]}).status_code == 200
    fake.calls.clear()
    res = on.post("/api/pantry/use", json={"items": [{"food_id": oats["id"], "grams": 40.04}, {"food_id": peas["id"], "grams": 80},
                                                     {"food_id": eggs["id"], "grams": 60}]}).json()
    assert res["grocy"] == {"sent": 2, "error": None, "message": None}
    sent = {c["path"]: c["body"] for c in fake.calls}
    assert sent == {"/api/stock/products/7/consume": {"amount": 0.04, "transaction_type": "consume", "spoiled": False, "exact_amount": True},
                    "/api/stock/products/9/consume": {"amount": 80.0, "transaction_type": "consume", "spoiled": False, "exact_amount": True}}
    # Grocy failing never undoes what was taken here.
    fake.fail = True
    res = on.post("/api/pantry/use", json={"items": [{"food_id": peas["id"], "grams": 10}]}).json()
    assert res["used"][0]["grams"] == 10.0 and res["grocy"]["error"] == "app_error" and res["grocy"]["sent"] == 0
    assert {i["name"]: i for i in on.get("/api/pantry").json()["items"]}["Peas"]["open_g"] == 360.0


def test_without_a_grocy_link_nothing_is_sent(on: TestClient) -> None:
    fake = attach(on.app, FakeApps())
    oats = find_food(on, "banana")
    on.post("/api/pantry", json={"name": "Oats", "food_id": oats["id"], "open_g": 100})
    assert on.post("/api/pantry/use", json={"items": [{"food_id": oats["id"], "grams": 10}]}).json()["grocy"] is None
    assert fake.calls == []


# --------------------------------------------------------------------------- #
# Tandoor
# --------------------------------------------------------------------------- #


def test_tandoor_on_hand_follows_the_pantry_by_exact_name(on: TestClient) -> None:
    fake = attach(on.app, FakeApps(foods=[{"id": 1, "name": "Oats", "food_onhand": False}, {"id": 2, "name": "Oat milk", "food_onhand": False},
                                          {"id": 3, "name": "milk", "food_onhand": True}, {"id": 4, "name": "Honey", "food_onhand": True}]))
    link(on, "tandoor")
    on.post("/api/pantry", json={"name": "Oats", "open_g": 100})
    on.post("/api/pantry", json={"name": "Milk", "packs": 0})
    on.post("/api/pantry", json={"name": "MILK", "packs": 0, "open_g": 0})
    on.post("/api/pantry", json={"name": "Honey", "packs": 1})
    on.post("/api/pantry", json={"name": "Saffron", "open_g": 1})
    body = on.post("/api/pantry/links/tandoor/on-hand").json()
    assert (body["matched"], body["changed"], body["not_found"], body["error"]) == (3, 2, ["Saffron"], None)
    assert {f["name"]: f["food_onhand"] for f in fake.foods} == {"Oats": True, "Oat milk": False, "milk": False, "Honey": True}
    patches = [c for c in fake.calls if c["method"] == "PATCH"]
    assert [(c["path"], c["body"]) for c in patches] == [("/api/food/1/", {"food_onhand": True}), ("/api/food/3/", {"food_onhand": False})]
