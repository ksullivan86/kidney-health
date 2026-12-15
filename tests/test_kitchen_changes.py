"""What changed in a household's pantry and meal plan, for its Kitchen Wall (design note 44 §4 point 4; schema step 46;
``GET /push/v1/kitchen/changes``)."""
from __future__ import annotations

from datetime import timedelta

from app import kitchen
from app.auth import clock
import pytest

from test_household import code, food, join, make
from test_api_tokens import db
from test_household_plan import plan
from test_kitchen import call, make_token, switch


@pytest.fixture
def house(two_clients):
    owner, sam = two_clients
    switch(owner)
    make(owner)
    join(sam, code(owner))
    return owner, sam


def read(app, token, after=None, **params):
    q = {"after": after, **params} if after is not None else params
    r = call(app, token, "GET", "/changes", params=q)
    assert r.status_code == 200, r.text
    assert r.headers["Cache-Control"] == "no-store"
    return r.json()


def test_the_wall_reads_what_changed_since_its_cursor(house):
    owner, sam = house
    token = make_token(owner, can_change=False)["token"]
    first = read(owner.app, token)
    assert first == {"changes": [], "next": "0", "more": False}
    rice = food(owner, "Rice")
    item = owner.post("/api/pantry", json={"name": "Rice", "food_id": rice, "open_g": 500}).json()
    row = plan(sam, food_id=rice, servings=2)
    got = read(owner.app, token, "0")
    assert [(c["kind"], c["id"], c["op"]) for c in got["changes"]] == [("pantry", item["id"], "put"), ("plan", row["id"], "put")]
    assert got["changes"][0]["row"] == item and got["changes"][1]["row"]["name"] == row["name"]
    cursor = got["next"]
    assert read(owner.app, token, cursor)["changes"] == []
    owner.put(f"/api/pantry/{item['id']}", json={"name": "Rice", "food_id": rice, "open_g": 300})
    sam.delete(f"/api/household/plan/{row['id']}")
    again = read(owner.app, token, cursor)
    assert [(c["kind"], c["op"]) for c in again["changes"]] == [("pantry", "put"), ("plan", "delete")]
    assert again["changes"][0]["row"]["open_g"] == 300 and "row" not in again["changes"][1]
    # only the latest state of each row: reading from the start shows the item once and the plan row as deleted
    whole = read(owner.app, token, "0")
    assert [(c["kind"], c["op"]) for c in whole["changes"]] == [("pantry", "put"), ("plan", "delete")]


def test_pages_and_a_bad_cursor(house):
    owner, _ = house
    token = make_token(owner)["token"]
    for n in range(3):
        owner.post("/api/pantry", json={"name": f"Item {n}", "packs": 1, "pack_g": 100})
    page = read(owner.app, token, "0", limit=2)
    assert len(page["changes"]) == 2 and page["more"] is True
    rest = read(owner.app, token, page["next"], limit=2)
    assert len(rest["changes"]) == 1 and rest["more"] is False
    for bad in ("-1", "abc", "01"):
        assert call(owner.app, token, "GET", "/changes", params={"after": bad}).status_code == 400


def test_a_persons_own_pantry_is_never_in_the_feed(house):
    owner, sam = house
    token = make_token(owner)["token"]
    # after Sam leaves, what Sam adds is their own pantry: the wall never sees it
    sam.post("/api/pantry", json={"name": "Sam's tea", "packs": 1, "pack_g": 50})
    cursor = read(owner.app, token, "0")["next"]
    assert sam.post("/api/household/leave").status_code == 204
    sam.post("/api/pantry", json={"name": "Sam's coffee", "packs": 1, "pack_g": 50})
    changes = read(owner.app, token, cursor)["changes"]
    names = [c["row"]["name"] for c in changes if c["op"] == "put"]
    assert "Sam's coffee" not in names


def test_old_tombstones_are_purged_and_an_old_cursor_reads_again(house):
    owner, _ = house
    token = make_token(owner)["token"]
    item = owner.post("/api/pantry", json={"name": "Old", "packs": 1, "pack_g": 100}).json()
    owner.delete(f"/api/pantry/{item['id']}")
    owner.post("/api/pantry", json={"name": "New", "packs": 1, "pack_g": 100})
    conn = db(owner)
    try:
        old = clock.iso(clock.now() - timedelta(days=kitchen.TOMBSTONE_DAYS + 1))
        conn.execute("UPDATE kitchen_changes SET at = ? WHERE deleted = 1", (old,))
        conn.commit()
        assert kitchen.purge_tombstones(conn) == 1
    finally:
        conn.close()
    r = call(owner.app, token, "GET", "/changes", params={"after": "1"})
    assert r.status_code == 410 and r.json()["resync"] is True
    assert [c["row"]["name"] for c in read(owner.app, token, "0")["changes"]] == ["New"]

