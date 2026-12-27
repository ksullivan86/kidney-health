"""Locations ("homes" in the code): one household, a pantry in each (design notes 47 and 68; schema step 48)."""
from __future__ import annotations

from app import homes as homes_module

from conftest import DAY, TestClient, add_user
from test_household import code, db, food, join, make
from test_household_plan import plan

DAY2 = "2026-10-06"


def homes(client: TestClient) -> dict:
    got = client.get("/api/household/homes")
    assert got.status_code == 200, got.text
    return got.json()


def add_home(client: TestClient, name: str) -> int:
    made = client.post("/api/household/homes", json={"name": name})
    assert made.status_code == 201, made.text
    return int(made.json()["id"])


def stock(client: TestClient, name: str, food_id: int, grams: float, home_id: int | None = None) -> dict:
    body = {"name": name, "food_id": food_id, "open_g": grams}
    if home_id is not None:
        body["home_id"] = home_id
    made = client.post("/api/pantry", json=body)
    assert made.status_code == 201, made.text
    return made.json()


def on_hand(client: TestClient, home_id: int | None = None) -> list[tuple[str, str | None, float]]:
    params = {"home_id": home_id} if home_id is not None else {}
    got = client.get("/api/pantry", params=params)
    assert got.status_code == 200, got.text
    return [(i["name"], i["home"], i["on_hand_g"]) for i in got.json()["items"]]


def test_a_household_starts_with_one_home(client: TestClient) -> None:
    make(client)
    listed = homes(client)
    assert [(h["name"], h["main"], h["pantry"]) for h in listed["homes"]] == [("Home", True, 0)]
    assert set(listed) == {"homes"}  # the server does not say, or know, where anyone is


def test_each_home_has_its_own_pantry(client: TestClient) -> None:
    make(client)
    lake = add_home(client, "Lake")
    home = homes(client)["homes"][0]["id"]
    rice = food(client, "Rice")
    stock(client, "Rice", rice, 500)
    stock(client, "Rice", rice, 300, home_id=lake)
    assert on_hand(client) == [("Rice", "Home", 500.0), ("Rice", "Lake", 300.0)]
    assert on_hand(client, home) == [("Rice", "Home", 500.0)]
    assert on_hand(client, lake) == [("Rice", "Lake", 300.0)]
    assert [(h["name"], h["pantry"]) for h in homes(client)["homes"]] == [("Home", 1), ("Lake", 1)]


def test_move_an_item_to_another_home(client: TestClient) -> None:
    make(client)
    lake = add_home(client, "Lake")
    item = stock(client, "Coffee", food(client, "Coffee"), 250)
    moved = client.put(f"/api/pantry/{item['id']}", json={"name": "Coffee", "food_id": item["food_id"], "open_g": 250, "home_id": lake})
    assert moved.status_code == 200 and moved.json()["home"] == "Lake"
    kept = client.put(f"/api/pantry/{item['id']}", json={"name": "Coffee", "food_id": item["food_id"], "open_g": 200})
    assert kept.json()["home"] == "Lake"  # no home_id: it stays where it is


def test_cooked_takes_from_the_home_it_names_whatever_the_day(client: TestClient) -> None:
    make(client)
    lake = add_home(client, "Lake")
    rice = food(client, "Rice", 100)
    stock(client, "Rice", rice, 500)
    stock(client, "Rice", rice, 300, home_id=lake)
    plan(client, food_id=rice, servings=1)
    plan(client, food_id=rice, servings=2, date=DAY2)
    assert client.post("/api/household/plan/cooked", json={"date": DAY, "meal": "dinner", "home_id": lake}).status_code == 200
    assert on_hand(client) == [("Rice", "Home", 500.0), ("Rice", "Lake", 200.0)]
    assert client.post("/api/household/plan/cooked", json={"date": DAY2, "meal": "dinner"}).status_code == 200  # none named: the main one
    assert on_hand(client) == [("Rice", "Home", 300.0), ("Rice", "Lake", 200.0)]


def test_use_never_takes_from_another_home(client: TestClient) -> None:
    make(client)
    lake = add_home(client, "Lake")
    oats = food(client, "Oats")
    stock(client, "Oats", oats, 400, home_id=lake)
    used = client.post("/api/pantry/use", json={"items": [{"food_id": oats, "grams": 50}]})
    assert used.status_code == 200 and used.json()["missing"] == [oats]
    used = client.post("/api/pantry/use", json={"items": [{"food_id": oats, "grams": 50}], "home_id": lake})
    assert used.json()["used"][0]["grams"] == 50.0
    assert on_hand(client) == [("Oats", "Lake", 350.0)]


def test_a_changed_entry_puts_it_right_where_it_came_from(client: TestClient) -> None:
    """Two boxes at the lake: a bigger amount comes out of the lake's pantry too, though the change names no location."""
    make(client)
    lake = add_home(client, "Lake")
    oats = food(client, "Oats")
    stock(client, "Oats", oats, 1000)
    for grams in (30, 200):
        stock(client, "Oats", oats, grams, home_id=lake)
    mark = "11111111-1111-4111-8111-111111111111"
    entry = client.post("/api/log", json={"date": DAY, "meal": "lunch", "food_id": oats, "grams": 50, "client_id": mark})
    assert entry.status_code == 201, entry.text
    client.post("/api/pantry/use", json={"items": [{"food_id": oats, "grams": 50}], "entry": mark, "home_id": lake})
    assert sum(g for _, home, g in on_hand(client) if home == "Lake") == 180.0
    assert client.put(f"/api/log/{entry.json()['id']}", json={"grams": 100}).status_code == 200
    assert sum(g for _, home, g in on_hand(client) if home == "Lake") == 130.0
    assert sum(g for _, home, g in on_hand(client) if home == "Home") == 1000.0


def test_ticked_shopping_goes_in_the_home_it_names(client: TestClient) -> None:
    make(client)
    lake = add_home(client, "Lake")
    lists = client.get("/api/shopping-lists").json()["lists"][0]["id"]
    for name in ("Tea", "Milk"):
        item = client.post(f"/api/shopping-lists/{lists}/items", json={"name": name}).json()
        item = item.get("item", item)
        assert client.patch(f"/api/shopping-lists/{lists}/items/{item['id']}", json={"ticked": True}).status_code == 200
        where = {"home_id": lake} if name == "Tea" else {}
        assert client.post(f"/api/shopping-lists/{lists}/clear-ticked", json={"to_pantry": True, **where}).status_code == 200
    assert sorted((i["name"], i["home"]) for i in client.get("/api/pantry").json()["items"]) == [("Milk", "Home"), ("Tea", "Lake")]


def test_the_menu_looks_in_the_pantry_it_is_asked_for(client: TestClient) -> None:
    make(client)
    lake = add_home(client, "Lake")
    main = homes(client)["homes"][0]["id"]
    assert client.get("/api/household/menu").json()["home_id"] == main
    assert client.get("/api/household/menu", params={"home_id": lake}).json()["home_id"] == lake


def test_the_schedule_is_gone(client: TestClient) -> None:
    """Which days the household is where: nobody asked for it (owner, 2026-12-27)."""
    make(client)
    home = homes(client)["homes"][0]["id"]
    assert client.get("/api/household/days", params={"start": DAY, "end": DAY}).status_code == 404
    assert client.put("/api/household/days", json={"start": DAY, "end": DAY, "home_id": home}).status_code in (404, 405)


def test_everyone_changes_homes(two_clients: tuple[TestClient, TestClient]) -> None:
    first, sam = two_clients
    make(first)
    join(sam, code(first))
    lake = sam.post("/api/household/homes", json={"name": "Lake"})
    assert lake.status_code == 201
    lake_id = lake.json()["id"]
    assert sam.put(f"/api/household/homes/{lake_id}", json={"name": "Cabin"}).status_code == 200
    assert first.get("/api/household/homes").json()["homes"][1]["name"] == "Cabin"


def test_where_a_home_is(two_clients: tuple[TestClient, TestClient]) -> None:
    first, sam = two_clients
    make(first)
    home = first.get("/api/household/homes").json()["homes"][0]
    assert (home["lat"], home["lon"]) == (None, None)
    path = f"/api/household/homes/{home['id']}/place"
    assert sam.put(path, json={"lat": 1, "lon": 1}).status_code == 404  # in no household
    make(sam, "Next door")
    assert sam.put(path, json={"lat": 1, "lon": 1}).status_code == 404 and sam.delete(path).status_code == 404
    placed = first.put(path, json={"lat": 47.123456, "lon": -122.987654}).json()["homes"][0]
    assert (placed["lat"], placed["lon"]) == (47.123, -122.988)  # to about 100 m, never closer
    for body in ({"lat": 91, "lon": 0}, {"lat": 0, "lon": 181}, {"lat": 0}, {"lat": 0, "lon": 0, "at": "now"}):
        assert first.put(path, json=body).status_code == 400
    assert first.delete(path).json()["homes"][0]["lat"] is None


def test_another_households_home_is_404(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    kim = add_user(owner, "kim")
    make(owner)
    lake = add_home(owner, "Lake")
    make(sam, "Next door")
    rice = food(sam, "Rice")
    assert sam.post("/api/pantry", json={"name": "Rice", "food_id": rice, "home_id": lake}).status_code == 404
    assert sam.get("/api/pantry", params={"home_id": lake}).status_code == 404
    assert sam.post("/api/pantry/use", json={"items": [{"food_id": rice, "grams": 5}], "home_id": lake}).status_code == 404
    plan(sam, food_id=rice, servings=1)
    assert sam.post("/api/household/plan/cooked", json={"date": DAY, "meal": "dinner", "home_id": lake}).status_code == 404
    assert sam.get("/api/household/menu", params={"home_id": lake}).status_code == 404
    assert sam.put(f"/api/household/homes/{lake}", json={"name": "Mine"}).status_code == 404
    assert sam.delete(f"/api/household/homes/{lake}").status_code == 404
    assert kim.get("/api/household/homes").status_code == 404  # in no household
    assert kim.post("/api/pantry/use", json={"items": [{"food_id": rice, "grams": 5}], "home_id": lake}).status_code == 404
    assert kim.post("/api/pantry", json={"name": "Rice", "home_id": lake}).status_code == 404


def test_rename_reorder_and_remove(client: TestClient) -> None:
    make(client)
    lake = add_home(client, "Lake")
    assert client.post("/api/household/homes", json={"name": "Lake"}).status_code == 409
    item = stock(client, "Tea", food(client, "Tea"), 100)  # in the main home, "Home"
    home = item["home_id"]
    renamed = client.put(f"/api/household/homes/{lake}", json={"name": "Cabin", "position": 0})
    assert renamed.status_code == 200 and renamed.json()["main"] is True
    assert [h["name"] for h in homes(client)["homes"]] == ["Cabin", "Home"]
    assert on_hand(client) == [("Tea", "Home", 100.0)]  # the item stays where it was
    assert client.delete(f"/api/household/homes/{lake}").status_code == 409  # the main home
    assert client.delete(f"/api/household/homes/{home}").status_code == 409  # it still has the tea
    assert client.delete(f"/api/pantry/{item['id']}").status_code == 204
    assert client.delete(f"/api/household/homes/{home}").status_code == 204
    assert [h["name"] for h in homes(client)["homes"]] == ["Cabin"]


def test_a_pantry_in_no_household_has_no_home(client: TestClient) -> None:
    item = stock(client, "Rice", food(client, "Rice"), 100)
    assert (item["home_id"], item["home"]) == (None, None)
    assert client.get("/api/household/homes").status_code == 404


def test_the_last_one_out_keeps_the_items_without_a_home(client: TestClient) -> None:
    make(client)
    lake = add_home(client, "Lake")
    stock(client, "Rice", food(client, "Rice"), 100, home_id=lake)
    assert client.post("/api/household/leave").status_code == 204
    assert on_hand(client) == [("Rice", None, 100.0)]


def test_two_requests_can_make_the_first_home_at_once(two_clients: tuple[TestClient, TestClient]) -> None:
    """Two screens may ask for the homes together, and a new household has no home yet."""
    owner, _ = two_clients
    make(owner)

    class SecondRequest:
        """A connection whose first look for a home comes just before another request makes it."""

        def __init__(self) -> None:
            self.conn, self.other = db(owner), db(owner)
            self.looks = 0

        def execute(self, sql: str, args: tuple = ()):
            if sql.startswith("SELECT id FROM homes"):
                self.looks += 1
                if self.looks == 1:
                    found = self.conn.execute(sql, args)
                    rows = found.fetchall()
                    assert rows == []
                    homes_module.main_home(self.other, args[0])
                    self.other.commit()
                    return self.conn.execute("SELECT id FROM homes WHERE 0")
            return self.conn.execute(sql, args)

    both = SecondRequest()
    hid = both.conn.execute("SELECT id FROM households").fetchone()[0]
    first = homes_module.main_home(both, hid)  # type: ignore[arg-type]
    both.conn.commit()
    assert first == homes_module.main_home(both.other, hid) and both.conn.execute("SELECT COUNT(*) FROM homes").fetchone()[0] == 1
