"""Food logged and taken out of the pantry (owner, 2026-12-25): the stock follows the entry. Schema step 66.

The request script in ``tests/data/pantry_vectors.json`` checks the amounts here and in the phone's twin."""
from __future__ import annotations

import uuid

from app import db, migrations
from app.migrations import m066_pantry_takes as m066
from conftest import TestClient


def _jar(client, food_id: int, **more) -> dict:
    r = client.post("/api/pantry", json={"name": "Jar", "food_id": food_id, "packs": 0, "pack_g": 500, "open_g": 300, "tare_g": 50, **more})
    assert r.status_code == 201, r.text
    return r.json()


def _left(client) -> list:
    return [i["open_g"] for i in client.get("/api/pantry").json()["items"]]


def test_an_entry_takes_from_the_pantry_once_and_gives_it_back(client: TestClient) -> None:
    food = client.get("/api/foods", params={"limit": 1}).json()["foods"][0]
    jar = _jar(client, food["id"])
    entry = client.post("/api/log", json={"date": "2026-12-20", "meal": "snack", "food_id": food["id"], "grams": 40, "client_id": str(uuid.uuid4())}).json()
    use = {"items": [{"food_id": food["id"], "grams": 40, "item_id": jar["id"]}], "entry": entry["client_id"]}
    assert client.post("/api/pantry/use", json=use).status_code == 200 and client.post("/api/pantry/use", json=use).status_code == 200
    assert _left(client) == [260]
    client.put(f"/api/log/{entry['id']}", json={"grams": 100})
    assert _left(client) == [200]
    # Left some: what was left is not back in the jar.
    client.post(f"/api/log/{entry['id']}/left", json={"grams": 20})
    assert _left(client) == [200]
    assert client.delete(f"/api/log/{entry['id']}").status_code == 204
    assert _left(client) == [300]
    two = {**use, "items": [*use["items"], *use["items"]]}
    assert client.post("/api/pantry/use", json=two).status_code == 400
    assert client.put(f"/api/pantry/{jar['id']}", json={"name": "Jar", "weighed": True}).json()["weighed_at"]


def test_another_person_cannot_touch_it(two_clients: tuple[TestClient, TestClient]) -> None:
    admin, sam = two_clients
    food = admin.get("/api/foods", params={"limit": 1}).json()["foods"][0]
    jar = _jar(admin, food["id"])
    mark = str(uuid.uuid4())
    admin.post("/api/pantry/use", json={"items": [{"food_id": food["id"], "grams": 40}], "entry": mark})
    assert _left(admin) == [260]
    # The same mark and the item's id, from someone else: nothing of the first person's changes.
    r = sam.post("/api/pantry/use", json={"items": [{"food_id": food["id"], "grams": 10, "item_id": jar["id"]}], "entry": mark})
    assert r.status_code == 200 and r.json()["used"] == []
    assert _left(admin) == [260]


def test_the_step_runs_twice(tmp_path) -> None:
    assert migrations.steps()[65].version == 66 and migrations.steps()[65].atomic
    conn = db.connect(tmp_path / "kidney.db")
    db.migrate(conn)
    m066.migrate(conn)
    assert "weighed_at" in {r["name"] for r in conn.execute("PRAGMA table_info(pantry_items)")}
