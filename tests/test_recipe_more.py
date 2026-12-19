"""More for the recipe book (design note 55 step 2, schema step 57): the person's notes, want to try, a section and a note for
each food, and collections. Each is the person's own: another person's collection is 404 and never shows."""
from __future__ import annotations

from app import recipes as R
from conftest import TestClient
from test_household import food
from test_recipes import book, recipe


def make(client: TestClient) -> int:
    garlic = food(client, "Garlic", 3)
    chicken = food(client, "Chicken breast", 150)
    return recipe(client, "Lemon chicken", [(chicken, 4), (garlic, 3)], 4, ["Cook the chicken 7 minutes a side."])


def test_notes_want_to_try_and_lines_are_saved_and_tidied(client: TestClient) -> None:
    meal_id = make(client)
    r = client.patch(f"/api/recipes/{meal_id}", json={
        "notes": "  Use the cast iron pan.\r\n\r\n\r\n\r\nKids like   extra lemon.\x07 ",
        "want_to_try": True,
        "lines": [{"section": " Chicken ", "note": "skinless"}, {"section": "Chicken", "note": "3 cloves,\tcrushed"}, {"note": "extra"}],
    })
    assert r.status_code == 200, r.text
    assert r.json()["want_to_try"] is True
    d = client.get(f"/api/recipes/{meal_id}").json()
    assert d["notes"] == "Use the cast iron pan.\n\nKids like extra lemon."
    assert [(i["section"], i["note"]) for i in d["ingredients"]] == [("Chicken", "skinless"), ("Chicken", "3 cloves, crushed")]
    assert [x["name"] for x in book(client, want_to_try="true")["recipes"]] == ["Lemon chicken"]
    # fewer lines than foods: the rest are empty
    client.patch(f"/api/recipes/{meal_id}", json={"lines": [{"section": "Sauce"}]})
    d = client.get(f"/api/recipes/{meal_id}").json()
    assert [(i["section"], i["note"]) for i in d["ingredients"]] == [("Sauce", ""), ("", "")]
    assert client.patch(f"/api/recipes/{meal_id}", json={"lines": [{"colour": "red"}]}).status_code == 400


def test_collections_hold_recipes_and_deleting_one_keeps_the_recipes(client: TestClient) -> None:
    meal_id = make(client)
    a = client.post("/api/recipes/collections", json={"name": "  Weeknight  "})
    b = client.post("/api/recipes/collections", json={"name": "Lake house"})
    assert a.status_code == 201 and a.json() == {"id": a.json()["id"], "name": "Weeknight", "position": 0, "count": 0}
    assert client.post("/api/recipes/collections", json={"name": "weeknight"}).status_code == 409
    assert client.post("/api/recipes/collections", json={"name": "   "}).status_code == 400
    ids = [a.json()["id"], b.json()["id"]]
    r = client.patch(f"/api/recipes/{meal_id}", json={"collections": ids + ids})
    assert r.status_code == 200 and r.json()["collections"] == sorted(ids)
    got = client.get("/api/recipes/collections").json()["collections"]
    assert [(c["name"], c["count"]) for c in got] == [("Weeknight", 1), ("Lake house", 1)]
    assert [x["name"] for x in book(client, collection=ids[1])["recipes"]] == ["Lemon chicken"]
    renamed = client.patch(f"/api/recipes/collections/{ids[0]}", json={"name": "Quick dinners", "position": 5})
    assert renamed.status_code == 200 and renamed.json()["name"] == "Quick dinners" and renamed.json()["position"] == 5
    assert client.delete(f"/api/recipes/collections/{ids[1]}").status_code == 204
    assert book(client)["recipes"][0]["collections"] == [ids[0]]
    assert client.patch(f"/api/recipes/{meal_id}", json={"collections": []}).json()["collections"] == []


def test_another_persons_collection_is_404(two_clients) -> None:
    owner, sam = two_clients
    meal_id = make(owner)
    cid = owner.post("/api/recipes/collections", json={"name": "Mine"}).json()["id"]
    assert sam.get("/api/recipes/collections").json()["collections"] == []
    assert sam.patch(f"/api/recipes/collections/{cid}", json={"name": "Taken"}).status_code == 404
    assert sam.delete(f"/api/recipes/collections/{cid}").status_code == 404
    sams = sam.post("/api/recipes/collections", json={"name": "Sam's"}).json()["id"]
    assert owner.patch(f"/api/recipes/{meal_id}", json={"collections": [sams]}).status_code == 404
    assert book(owner, collection=sams)["recipes"] == []


def test_deleting_an_account_deletes_its_collections_and_only_its_own(two_clients) -> None:
    import sqlite3

    from conftest import USER_PASSWORD
    owner, sam = two_clients
    mine = make(owner)
    cid = owner.post("/api/recipes/collections", json={"name": "Mine"}).json()["id"]
    owner.patch(f"/api/recipes/{mine}", json={"collections": [cid]})
    theirs = make(sam)
    sid = sam.post("/api/recipes/collections", json={"name": "Sam's"}).json()["id"]
    sam.patch(f"/api/recipes/{theirs}", json={"collections": [sid]})
    sam_id = sam.get("/api/me").json()["id"]
    assert sam.request("DELETE", "/api/me", json={"password": USER_PASSWORD, "confirm": "DELETE"}).status_code == 204
    conn = sqlite3.connect(owner.app.state.settings.db_path)
    for table in ("recipe_collections", "recipe_collection_meals"):
        assert conn.execute(f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (sam_id,)).fetchone()[0] == 0
        assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 1
    conn.close()


def test_cleaning_rules() -> None:
    assert R.clean_line("  a\tb\x00 c ", 40) == "a b c"
    assert R.clean_line(5, 40) == ""
    assert R.clean_line("x" * 50, 40) == "x" * 40
    assert R.clean_notes("a\r\nb\n\n\n\nc") == "a\nb\n\nc"
    assert R.clean_lines([{"section": "S"}, "junk"], 3) == [{"section": "S", "note": ""}, {"section": "", "note": ""}, {"section": "", "note": ""}]
