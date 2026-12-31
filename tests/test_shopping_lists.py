"""Stored shopping lists (schema step 55, ``app/shopping_lists.py``, design note 53 step 2): starting lists, Household and
Just me, merging, aisles, ticking, Clear checked into the pantry, Add from plan, and the checks that keep other people out."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app import shopping_lists as S
from conftest import TestClient
from test_household import code, food, join, make


def lists(client: TestClient) -> list[dict]:
    r = client.get("/api/shopping-lists")
    assert r.status_code == 200, r.text
    return r.json()["lists"]


def items(client: TestClient, list_id: int) -> list[dict]:
    r = client.get(f"/api/shopping-lists/{list_id}")
    assert r.status_code == 200, r.text
    return r.json()["items"]


def add(client: TestClient, list_id: int, name: str, **extra) -> dict:
    r = client.post(f"/api/shopping-lists/{list_id}/items", json={"name": name, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def test_a_person_on_their_own_starts_with_my_list(client: TestClient) -> None:
    got = lists(client)
    assert [(x["name"], x["shared"], x["mine"]) for x in got] == [("My list", False, True)]
    assert lists(client) == got  # made once


def test_a_household_starts_with_one_list_per_home(two_clients) -> None:
    owner, sam = two_clients
    make(owner, "Sullivans")
    r = owner.post("/api/household/homes", json={"name": "Lake"})
    assert r.status_code == 201, r.text
    join(sam, code(owner))
    got = lists(sam)
    assert [(x["name"], x["shared"]) for x in got] == [("Home", True), ("Lake", True)]
    assert [x["name"] for x in lists(owner)] == ["Home", "Lake"]


def test_household_lists_are_shared_and_just_me_lists_are_not(two_clients) -> None:
    owner, sam = two_clients
    make(owner)
    join(sam, code(owner))
    home = lists(owner)[0]["id"]
    add(owner, home, "Milk")
    add(sam, home, "Bread")
    seen = {i["name"]: i for i in items(owner, home)}
    assert seen["Bread"]["added_by"] == "sam" and seen["Milk"]["added_by_you"] is True
    mine = owner.post("/api/shopping-lists", json={"name": "Gifts"})
    assert mine.status_code == 201 and mine.json()["shared"] is False
    assert "Gifts" not in [x["name"] for x in lists(sam)]
    assert sam.get(f"/api/shopping-lists/{mine.json()['id']}").status_code == 404
    assert sam.post(f"/api/shopping-lists/{mine.json()['id']}/items", json={"name": "x"}).status_code == 404
    assert sam.delete(f"/api/shopping-lists/{mine.json()['id']}").status_code == 404
    shared = owner.patch(f"/api/shopping-lists/{mine.json()['id']}", json={"shared": True})
    assert shared.status_code == 200 and shared.json()["shared"] is True
    assert "Gifts" in [x["name"] for x in lists(sam)]
    assert sam.patch(f"/api/shopping-lists/{mine.json()['id']}", json={"shared": False}).status_code == 403


def test_another_persons_list_is_404(two_clients) -> None:
    owner, sam = two_clients
    theirs = lists(owner)[0]["id"]
    item = add(owner, theirs, "Eggs")["item"]["id"]
    lists(sam)
    for method, path, body in [("get", f"/api/shopping-lists/{theirs}", None),
                               ("patch", f"/api/shopping-lists/{theirs}", {"name": "Mine"}),
                               ("delete", f"/api/shopping-lists/{theirs}", None),
                               ("post", f"/api/shopping-lists/{theirs}/items", {"name": "x"}),
                               ("patch", f"/api/shopping-lists/{theirs}/items/{item}", {"ticked": True}),
                               ("delete", f"/api/shopping-lists/{theirs}/items/{item}", None),
                               ("post", f"/api/shopping-lists/{theirs}/clear-ticked", {}),
                               ("post", f"/api/shopping-lists/{theirs}/from-plan", {"start": "2026-12-01", "end": "2026-12-02"}),
                               ("get", "/api/shopping-lists/99999999999999999999", None)]:
        r = getattr(sam, method)(path, **({"json": body} if body is not None else {}))
        assert r.status_code in (404, 422), (method, path, r.status_code)
    assert [i["name"] for i in items(owner, theirs)] == ["Eggs"]
    assert "Eggs" not in sam.get("/api/shopping-lists/suggest", params={"q": "eg"}).json()["names"]


def test_sharing_needs_a_household(client: TestClient) -> None:
    r = client.post("/api/shopping-lists", json={"name": "Lake", "shared": True})
    assert r.status_code == 409 and r.json()["reason"] == "no_household"


def test_the_same_item_twice_is_merged(client: TestClient) -> None:
    list_id = lists(client)[0]["id"]
    first = add(client, list_id, "Milk", amount="1")
    again = add(client, list_id, "  milk ", amount="2 l")
    assert again["merged"] is True and again["item"]["id"] == first["item"]["id"] and again["item"]["amount"] == "1 + 2 l"
    assert len(items(client, list_id)) == 1


def test_rows_sort_by_aisle_and_ticked_rows_go_last(client: TestClient) -> None:
    list_id = lists(client)[0]["id"]
    ids = {n: add(client, list_id, n)["item"]["id"] for n in ["Zucchini", "Milk", "Apples", "Frozen peas", "Bread"]}
    assert [i["name"] for i in items(client, list_id)] == ["Apples", "Zucchini", "Bread", "Milk", "Frozen peas"]
    client.patch(f"/api/shopping-lists/{list_id}/items/{ids['Apples']}", json={"ticked": True})
    got = items(client, list_id)
    assert got[-1]["name"] == "Apples" and got[-1]["ticked"] is True and got[-1]["ticked_at"]
    client.patch(f"/api/shopping-lists/{list_id}/items/{ids['Milk']}", json={"aisle": "other"})
    add(client, list_id, "milk")  # merged, keeps its aisle
    other = client.post("/api/shopping-lists", json={"name": "Costco run"}).json()["id"]
    assert add(client, other, "Milk")["item"]["aisle"] == "other"  # learned from the person's last choice


def test_clear_ticked_can_put_them_in_the_pantry(client: TestClient) -> None:
    list_id = lists(client)[0]["id"]
    oats = food(client, "Rolled oats")
    a = add(client, list_id, "Rolled oats", food_id=oats)["item"]["id"]
    b = add(client, list_id, "Paper towels")["item"]["id"]
    add(client, list_id, "Lemons")
    for item_id in (a, b):
        client.patch(f"/api/shopping-lists/{list_id}/items/{item_id}", json={"ticked": True})
    r = client.post(f"/api/shopping-lists/{list_id}/clear-ticked", json={"to_pantry": True})
    assert r.json() == {"removed": 2, "to_pantry": 2}
    assert [i["name"] for i in items(client, list_id)] == ["Lemons"]
    shelf = {i["name"]: i for i in client.get("/api/pantry").json()["items"]}
    assert shelf["Rolled oats"]["food_id"] == oats and shelf["Rolled oats"]["unit"] == "pcs" and "Paper towels" in shelf


def test_add_from_plan_takes_off_what_the_pantry_has(client: TestClient) -> None:
    list_id = lists(client)[0]["id"]
    rice = food(client, "Rice", 100)
    beans = food(client, "Beans", 100)
    day = (date.today() + timedelta(days=1)).isoformat()
    for food_id, servings in ((rice, 3), (beans, 1)):
        r = client.post("/api/log", json={"date": day, "meal": "dinner", "food_id": food_id, "servings": servings, "status": "planned"})
        assert r.status_code == 201, r.text
    client.post("/api/pantry", json={"name": "Beans", "food_id": beans, "packs": 1, "pack_g": 400})
    client.post("/api/pantry", json={"name": "Rice", "food_id": rice, "packs": 1, "pack_g": 100})
    r = client.post(f"/api/shopping-lists/{list_id}/from-plan", json={"start": day, "end": day})
    assert r.status_code == 200, r.text
    assert r.json() == {"added": 1, "merged": 0, "skipped": 1}
    got = items(client, list_id)
    assert [(i["name"], i["amount"], i["food_id"]) for i in got] == [("Rice", "200 g", rice)]


def test_a_household_list_stays_when_its_maker_leaves(two_clients) -> None:
    owner, sam = two_clients
    make(owner)
    join(sam, code(owner))
    assert sam.post("/api/shopping-lists", json={"name": "Party", "shared": True}).status_code == 201
    own = sam.post("/api/shopping-lists", json={"name": "Sam's"}).json()["id"]
    assert sam.post("/api/household/leave").status_code == 204
    assert "Party" in [x["name"] for x in lists(owner)]
    assert [x["id"] for x in lists(sam)] == [own]


def test_delete_a_list_and_an_item(client: TestClient) -> None:
    list_id = client.post("/api/shopping-lists", json={"name": "Lake"}).json()["id"]
    item = add(client, list_id, "Ice")["item"]["id"]
    assert client.delete(f"/api/shopping-lists/{list_id}/items/{item}").status_code == 204
    assert client.delete(f"/api/shopping-lists/{list_id}").status_code == 204
    assert client.get(f"/api/shopping-lists/{list_id}").status_code == 404


def test_suggestions_come_from_past_items(client: TestClient) -> None:
    list_id = lists(client)[0]["id"]
    for name in ("Greek yogurt", "Grapes", "Bread"):
        add(client, list_id, name)
    assert client.get("/api/shopping-lists/suggest", params={"q": "gr"}).json()["names"][:2] == ["Grapes", "Greek yogurt"]
    assert client.get("/api/shopping-lists/suggest", params={"q": "%"}).json()["names"] == []


@pytest.mark.parametrize("name,aisle", [("Bananas", "produce"), ("Sourdough bread", "bakery"), ("Chicken thighs", "meat"),
                                        ("Oat milk", "dairy"), ("Frozen berries", "frozen"), ("Canned tomatoes", "produce"),
                                        ("Olive oil", "pantry"), ("Sparkling water", "drinks"), ("Dish soap", "household"),
                                        ("Birthday candles", "other")])
def test_aisle_guess(name: str, aisle: str) -> None:
    assert S.aisle_for(name) == aisle


def test_merge_amount() -> None:
    assert S.merge_amount("", "2") == "2" and S.merge_amount("1", "") == "1" and S.merge_amount("1 bag", " 2 ") == "1 bag + 2"
    assert len(S.merge_amount("x" * 30, "y" * 30)) == S.AMOUNT_MAX


def test_deleting_an_account_deletes_its_own_lists_and_keeps_the_households(two_clients) -> None:
    import sqlite3
    from conftest import USER_PASSWORD
    owner, sam = two_clients
    make(owner)
    join(sam, code(owner))
    sam_id = sam.get("/api/me").json()["id"]
    party = sam.post("/api/shopping-lists", json={"name": "Party", "shared": True}).json()["id"]
    add(sam, party, "Balloons")
    add(sam, sam.post("/api/shopping-lists", json={"name": "Sam's"}).json()["id"], "Socks")
    assert sam.request("DELETE", "/api/me", json={"password": USER_PASSWORD, "confirm": "DELETE"}).status_code == 204
    conn = sqlite3.connect(owner.app.state.settings.db_path)
    assert conn.execute("SELECT COUNT(*) FROM shopping_lists WHERE user_id = ?", (sam_id,)).fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM shopping_items WHERE name = 'Socks'").fetchone()[0] == 0
    conn.close()
    got = {i["name"]: i for i in items(owner, party)}
    assert got["Balloons"]["added_by"] is None


def tick(client: TestClient, list_id: int, item_id: int) -> None:
    assert client.patch(f"/api/shopping-lists/{list_id}/items/{item_id}", json={"ticked": True}).status_code == 200


def test_cleared_rows_leave_the_list_and_come_back_as_buy_again(client: TestClient) -> None:
    # design note 55 step 3, schema step 58: a cleared row is kept for Buy again but is not on the list any more.
    lid = lists(client)[0]["id"]
    for week in range(3):
        for name in (["Milk", "Bread"] if week else ["Milk", "Bread", "Eggs"]):
            tick(client, lid, add(client, lid, name)["item"]["id"])
        assert client.post(f"/api/shopping-lists/{lid}/clear-ticked", json={}).json()["removed"] in (2, 3)
    assert items(client, lid) == [] and lists(client)[0]["ticked"] == 0
    again = client.get(f"/api/shopping-lists/{lid}/again").json()["items"]
    assert [(x["name"], x["times"]) for x in again] == [("Bread", 3), ("Milk", 3), ("Eggs", 1)]
    add(client, lid, "milk")
    assert [x["name"] for x in client.get(f"/api/shopping-lists/{lid}/again").json()["items"]] == ["Bread", "Eggs"]
    assert "Eggs" in client.get("/api/shopping-lists/suggest?q=eg").json()["names"]


def test_only_the_newest_cleared_rows_are_kept(client: TestClient, monkeypatch) -> None:
    import sqlite3

    monkeypatch.setattr(S, "KEEP_CLEARED", 3)
    lid = lists(client)[0]["id"]
    for n in range(5):
        tick(client, lid, add(client, lid, f"Thing {n}")["item"]["id"])
    client.post(f"/api/shopping-lists/{lid}/clear-ticked", json={})
    conn = sqlite3.connect(client.app.state.settings.db_path)
    assert conn.execute("SELECT COUNT(*) FROM shopping_items WHERE list_id = ?", (lid,)).fetchone()[0] == 3
    conn.close()


def test_buy_again_is_the_households_and_never_another_persons(two_clients) -> None:
    owner, sam = two_clients
    mine = lists(owner)[0]["id"]
    tick(owner, mine, add(owner, mine, "Secret snacks")["item"]["id"])
    owner.post(f"/api/shopping-lists/{mine}/clear-ticked", json={})
    sams = lists(sam)[0]["id"]
    assert sam.get(f"/api/shopping-lists/{mine}/again").status_code == 404
    assert sam.get(f"/api/shopping-lists/{sams}/again").json()["items"] == []
    make(owner)
    join(sam, code(owner))
    home = owner.post("/api/shopping-lists", json={"name": "Home", "shared": True}).json()["id"]
    tick(sam, home, add(sam, home, "Coffee")["item"]["id"])
    owner.post(f"/api/shopping-lists/{home}/clear-ticked", json={})
    assert [x["name"] for x in owner.get(f"/api/shopping-lists/{home}/again").json()["items"]] == ["Coffee", "Secret snacks"]
    assert [x["name"] for x in sam.get(f"/api/shopping-lists/{home}/again").json()["items"]] == ["Coffee"]


def test_the_shopping_vectors_are_current() -> None:
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, str(root / "tests" / "data" / "gen_shopping_vectors.py"), "--check"],
                          capture_output=True, text=True, timeout=300, cwd=root)
    assert done.returncode == 0, done.stderr[-2000:]
