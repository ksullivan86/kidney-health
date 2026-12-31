"""A household's Kitchen Wall: its tokens and /push/v1/kitchen/ (design note 44 §3 and §4; schema step 45; app/kitchen.py)."""
from __future__ import annotations

from typing import Any

import pytest

from app import kitchen
from app.db import connect
from conftest import DAY, TestClient, add_user
from test_api_tokens import audit_rows
from test_household import code, food, join, make
from test_household_plan import DAY2, plan, saved_meal
from test_push import bare

WALL = "/push/v1/kitchen"


def switch(admin: TestClient, on: bool = True) -> None:
    r = admin.patch("/api/admin/settings", json={"kitchen.enabled": on})
    assert r.status_code == 200, r.text


def make_token(owner: TestClient, can_change: bool = True, name: str = "Kitchen") -> dict[str, Any]:
    r = owner.post("/api/household/kitchen-tokens", json={"name": name, "can_change": can_change})
    assert r.status_code == 201, r.text
    return r.json()


def call(app: Any, token: str | None, method: str, path: str, *, headers: dict[str, str] | None = None, **kw: Any) -> Any:
    """A request as the wall's server sends it: the bearer token and nothing else."""
    h = dict(headers or {})
    if token is not None:
        h["Authorization"] = f"Bearer {token}"
    return bare(app).request(method, f"{WALL}{path}", headers=h, **kw)


@pytest.fixture
def house(two_clients: tuple[TestClient, TestClient]) -> tuple[TestClient, TestClient]:
    owner, sam = two_clients
    switch(owner)
    make(owner)
    join(sam, code(owner))
    return owner, sam


def test_off_by_default_no_token_can_be_made_or_used(two_clients, monkeypatch):
    owner, _ = two_clients
    assert owner.get("/api/admin/settings").json()["settings"]["kitchen.enabled"]["value"] is False
    make(owner)
    assert owner.get("/api/household/kitchen-tokens").json() == {"enabled": False, "tokens": [], "menu": True}
    r = owner.post("/api/household/kitchen-tokens", json={"name": "Kitchen"})
    assert r.status_code == 403 and r.json()["detail"] == kitchen.SWITCHED_OFF
    switch(owner)
    token = make_token(owner)["token"]
    switch(owner, False)
    looked: list[str] = []
    monkeypatch.setattr(kitchen, "hash_token", lambda t: looked.append(t) or "0" * 64)
    r = call(owner.app, token, "GET", "/pantry")
    assert r.status_code == 401 and r.headers["WWW-Authenticate"].startswith("Bearer") and looked == []


def test_anyone_in_it_makes_a_token_shown_once(house):
    owner, sam = house
    made = make_token(owner, can_change=False, name="  Wall  ")
    token, item = made["token"], made["item"]
    assert token.startswith("khk_") and len(token) == 47 and item["prefix"] == token[:12]
    assert (item["name"], item["can_change"], item["made_by"], item["last_used_at"]) == ("Wall", False, "admin", None)
    listed = sam.get("/api/household/kitchen-tokens").json()
    assert listed["enabled"] is True and listed["tokens"] == [item] and token not in str(listed)
    second = make_token(sam, name="Lake wall")["item"]  # it belongs to everyone in the household (design note 68)
    assert second["made_by"] == "sam" and owner.delete(f"/api/household/kitchen-tokens/{second['id']}").status_code == 204
    assert [r["details"].get("via") for r in audit_rows(owner, "kitchen_token.created")] == ["Wall", "Lake wall"]
    for _ in range(kitchen.MAX_TOKENS - 1):
        make_token(owner)
    r = owner.post("/api/household/kitchen-tokens", json={"name": "One more"})
    assert r.status_code == 409


def test_outside_a_household_there_are_no_tokens(two_clients):
    owner, sam = two_clients
    switch(owner)
    assert sam.get("/api/household/kitchen-tokens").status_code == 404
    assert sam.post("/api/household/kitchen-tokens", json={"name": "Wall"}).status_code == 404


def test_the_wall_reads_the_household_pantry_and_plan(house):
    owner, sam = house
    rice = food(owner, "Rice", 100)
    owner.post("/api/pantry", json={"name": "Rice", "food_id": rice, "open_g": 500})
    sam.post("/api/pantry", json={"name": "Milk", "unit": "ml", "pack_g": 1000, "packs": 1})
    plan(owner, food_id=rice)
    token = make_token(owner, can_change=False)["token"]
    about = call(owner.app, token, "GET", "/about").json()
    assert about["household"] == "Home" and about["can_change"] is False and about["units"] == ["g", "ml", "pcs"]
    got = call(owner.app, token, "GET", "/pantry")
    assert got.status_code == 200 and got.headers["Cache-Control"] == "no-store"
    assert got.json() == owner.get("/api/pantry").json()
    assert [i["name"] for i in got.json()["items"]] == ["Milk", "Rice"] or [i["name"] for i in got.json()["items"]] == ["Rice", "Milk"]
    wall_plan = call(owner.app, token, "GET", "/plan", params={"start": DAY, "end": DAY2}).json()
    assert wall_plan == owner.get("/api/household/plan", params={"start": DAY, "end": DAY2}).json()
    # read-only: every write is 403 and changes nothing
    item_id = got.json()["items"][0]["id"]
    for method, path, body in (("POST", "/pantry", {"name": "Tea"}), ("PUT", f"/pantry/{item_id}", {"name": "Tea"}),
                               ("DELETE", f"/pantry/{item_id}", None), ("POST", "/pantry/use", {"items": [{"food_id": rice, "grams": 1}]}),
                               ("POST", "/plan", {"date": DAY, "meal": "lunch", "food_id": rice}),
                               ("POST", "/plan/cooked", {"date": DAY, "meal": "dinner"})):
        r = call(owner.app, token, method, path, json=body)
        assert r.status_code == 403 and r.json()["detail"] == kitchen.READ_ONLY, (method, path)
    assert got.json() == call(owner.app, token, "GET", "/pantry").json()


def test_the_wall_changes_the_pantry_and_plan_and_each_write_is_in_the_activity(house):
    owner, sam = house
    rice = food(owner, "Rice", 100)
    token = make_token(owner)["token"]
    plan(owner, food_id=rice)  # the household's plan names it, so the wall may too
    added = call(owner.app, token, "POST", "/pantry", json={"name": "Rice", "food_id": rice, "open_g": 300, "place": "cupboard"})
    assert added.status_code == 201, added.text
    item = added.json()
    assert [i["id"] for i in sam.get("/api/pantry").json()["items"]] == [item["id"]]  # in the household's pantry
    changed = call(owner.app, token, "PUT", f"/pantry/{item['id']}", json={"name": "Brown rice", "food_id": rice, "open_g": 250})
    assert changed.status_code == 200 and changed.json()["name"] == "Brown rice"
    used = call(owner.app, token, "POST", "/pantry/use", json={"items": [{"food_id": rice, "grams": 50}]})
    assert used.status_code == 200 and used.json()["used"][0]["on_hand_g"] == 200 and used.json()["grocy"] is None
    row = call(owner.app, token, "POST", "/plan", json={"date": DAY, "meal": "dinner", "food_id": rice, "servings": 2})
    assert row.status_code == 201 and row.json()["added_by"] == "admin"
    moved = call(owner.app, token, "PUT", f"/plan/{row.json()['id']}", json={"date": DAY2, "meal": "lunch", "servings": 1})
    assert moved.status_code == 200 and moved.json()["date"] == DAY2
    assert call(owner.app, token, "DELETE", f"/plan/{row.json()['id']}").status_code == 204
    assert call(owner.app, token, "DELETE", f"/pantry/{item['id']}").status_code == 204
    assert sam.get("/api/pantry").json()["items"] == []
    rows = audit_rows(owner, "kitchen.changed")
    assert [r["details"]["what"] for r in rows] == ["pantry_added", "pantry_changed", "pantry_used", "plan_added", "plan_changed",
                                                    "plan_removed", "pantry_removed"]
    assert all(r["actor_user_id"] == 1 and r["details"]["via"] == "Kitchen" for r in rows)
    activity = owner.get("/api/me/activity").json()
    assert any(e["action"] == "kitchen.changed" for e in activity["events"])


def test_cooked_takes_the_planned_grams_out_once(house):
    owner, sam = house
    rice, beans = food(owner, "Rice", 100), food(owner, "Beans", 50)
    owner.post("/api/pantry", json={"name": "Rice", "food_id": rice, "open_g": 1000})
    owner.post("/api/pantry", json={"name": "Beans", "food_id": beans, "open_g": 400})
    stew = saved_meal(owner, "Rice and beans", beans)  # 2 servings of beans: 100 g
    plan(owner, meal_id=stew, servings=2)  # 200 g of beans
    plan(sam, food_id=rice, servings=3)  # 300 g of rice
    plan(owner, food_id=rice, meal="lunch")  # another meal: left alone
    token = make_token(owner)["token"]
    assert call(owner.app, token, "POST", "/plan/cooked", json={"date": DAY2, "meal": "dinner"}).status_code == 404
    done = call(owner.app, token, "POST", "/plan/cooked", json={"date": DAY, "meal": "dinner"})
    assert done.status_code == 200, done.text
    assert len(done.json()["cooked"]) == 2
    on_hand = {u["name"]: u["on_hand_g"] for u in done.json()["pantry"]["used"]}
    assert on_hand == {"Beans": 200, "Rice": 700}
    again = call(owner.app, token, "POST", "/plan/cooked", json={"date": DAY, "meal": "dinner"})
    assert again.status_code == 409
    rows = owner.get("/api/household/plan", params={"start": DAY, "end": DAY}).json()["plan"]
    assert sorted(r["meal"] for r in rows if r["cooked_at"]) == ["dinner", "dinner"]
    # the same from the app, for the lunch
    in_app = sam.post("/api/household/plan/cooked", json={"date": DAY, "meal": "lunch"})
    assert in_app.status_code == 200 and in_app.json()["pantry"]["used"][0]["on_hand_g"] == 600
    assert sam.get("/api/log", params={"date": DAY}).json()["entries"] == []  # nothing is in anyone's log


def test_another_household_and_bad_tokens_get_nothing(house):
    owner, sam = house
    kim = add_user(owner, "kim")
    make(kim, "Next door")
    theirs = kim.post("/api/pantry", json={"name": "Kim's flour"}).json()
    their_plan = plan(kim, food_id=food(kim, "Kim's bread"))
    token = make_token(owner)["token"]
    assert call(owner.app, token, "PUT", f"/pantry/{theirs['id']}", json={"name": "Mine now"}).status_code == 404
    assert call(owner.app, token, "DELETE", f"/pantry/{theirs['id']}").status_code == 404
    assert call(owner.app, token, "DELETE", f"/plan/{their_plan['id']}").status_code == 404
    assert call(owner.app, token, "POST", "/plan", json={"date": DAY, "meal": "dinner", "food_id": their_plan["food_id"]}).status_code == 404
    assert [i["name"] for i in kim.get("/api/pantry").json()["items"]] == ["Kim's flour"]
    for bad in (None, "", "khk_" + "x" * 43, "kha_" + token[4:], token + "x"):
        r = call(owner.app, bad, "GET", "/pantry")
        assert r.status_code == 401 and r.json()["detail"] == kitchen.DENIED, bad
    # removed: stops at once
    item = owner.get("/api/household/kitchen-tokens").json()["tokens"][0]
    assert owner.delete(f"/api/household/kitchen-tokens/{item['id']}").status_code == 204
    assert owner.delete(f"/api/household/kitchen-tokens/{item['id']}").status_code == 404
    assert call(owner.app, token, "GET", "/pantry").status_code == 401
    assert len(audit_rows(owner, "kitchen_token.removed")) == 1


@pytest.mark.parametrize("headers", [{"Origin": "https://localhost"}, {"Origin": "https://evil.example"},
                                     {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-origin"}])
def test_a_browser_is_refused_before_the_token_is_read(house, headers, monkeypatch):
    owner, _ = house
    token = make_token(owner)["token"]
    looked: list[str] = []
    monkeypatch.setattr(kitchen, "hash_token", lambda t: looked.append(t) or "0" * 64)
    for method in ("GET", "POST"):
        r = call(owner.app, token, method, "/pantry", headers=headers)
        assert r.status_code == 403, (method, headers)
    assert looked == []


def test_the_cookie_is_not_a_key(house):
    owner, _ = house
    cookie = "; ".join(f"{k}={v}" for k, v in owner.cookies.items())
    assert call(owner.app, None, "GET", "/pantry", headers={"Cookie": cookie}).status_code == 401


def test_a_token_ends_when_its_maker_leaves(house):
    owner, sam = house
    owner.post("/api/pantry", json={"name": "Rice"})
    left, stays = make_token(owner)["token"], make_token(sam, name="Sam's")["token"]
    assert owner.post("/api/household/leave").status_code == 204
    for method, path, body in (("GET", "/pantry", None), ("GET", "/about", None), ("POST", "/pantry", {"name": "Milk"})):
        assert call(owner.app, left, method, path, json=body).status_code == 401
    assert [t["name"] for t in sam.get("/api/household/kitchen-tokens").json()["tokens"]] == ["Sam's"]
    join(owner, code(sam))  # coming back does not bring it back
    assert call(owner.app, left, "GET", "/pantry").status_code == 401
    assert [i["name"] for i in call(owner.app, stays, "GET", "/pantry").json()["items"]] == ["Rice"]
    assert owner.post("/api/household/leave").status_code == sam.post("/api/household/leave").status_code == 204
    assert call(owner.app, stays, "GET", "/pantry").status_code == 401  # the last one out: the household is gone


def test_an_old_token_of_someone_who_left_is_refused_and_removed_at_the_next_start(house):
    owner, sam = house
    old, stays = make_token(sam)["token"], make_token(owner, name="Mine")["token"]
    conn = connect(owner.app.state.settings.db_path)
    try:
        conn.execute("DELETE FROM household_members WHERE user_id = (SELECT id FROM users WHERE username = 'sam')")  # as leaving did before 0.71.0
        conn.commit()
        assert call(owner.app, old, "GET", "/pantry").status_code == 401
        assert (kitchen.drop_left_behind(conn), kitchen.drop_left_behind(conn)) == (1, 0)
    finally:
        conn.close()
    assert call(owner.app, stays, "GET", "/pantry").status_code == 200


def test_the_wall_names_only_what_the_household_shares(house):
    owner, sam = house
    token = make_token(owner)["token"]
    rice, own = food(owner, "Rice", 100), food(owner, "Owner's own", 100)
    item = owner.post("/api/pantry", json={"name": "Rice", "food_id": rice, "open_g": 100}).json()
    mine = saved_meal(owner, "Owner's meal", rice)
    conn = connect(owner.app.state.settings.db_path)
    builtin = conn.execute("SELECT id FROM foods WHERE source = 'builtin'").fetchone()["id"]
    conn.close()
    owner.put("/api/household/menu", json={"show": False})
    day = {"date": DAY, "meal": "dinner"}
    for method, path, body in (("POST", "/pantry", {"name": "X", "food_id": own}), ("PUT", f"/pantry/{item['id']}", {"name": "X", "food_id": own}),
                               ("POST", "/plan", {**day, "food_id": own}), ("POST", "/plan", {**day, "meal_id": mine}),
                               ("POST", "/plan", {**day, "meal_id": 2**63 - 1}), ("POST", "/pantry", {"name": "X", "food_id": 2**63 - 1})):
        r = call(owner.app, token, method, path, json=body)
        assert r.status_code == 404 and "Owner's" not in r.text, path
    for food_id in (rice, builtin):
        assert call(owner.app, token, "POST", "/pantry", json={"name": "Y", "food_id": food_id}).status_code == 201
        assert call(owner.app, token, "POST", "/plan", json={**day, "food_id": food_id}).status_code == 201
    owner.put("/api/household/menu", json={"show": True})
    assert call(owner.app, token, "POST", "/plan", json={**day, "meal_id": mine}).status_code == 201
    owner.put("/api/household/menu", json={"show": False})  # planned already, so the household knows it
    assert call(owner.app, token, "POST", "/plan", json={**day, "meal_id": mine}).status_code == 201


def test_the_wall_sees_the_locations_and_says_whose_pantry(house):
    """Locations (design notes 47 and 68): the wall lists them and one's pantry, and names the one food comes out of. There is no schedule: a
    wall from before 0.64 still gets an empty answer when it asks for one, so its meal plan opens."""
    owner, _ = house
    lake = owner.post("/api/household/homes", json={"name": "Lake"}).json()["id"]
    rice = food(owner, "Rice", 100)
    owner.post("/api/pantry", json={"name": "Rice", "food_id": rice, "open_g": 300, "home_id": lake})
    reader = make_token(owner, can_change=False, name="Reader")["token"]
    got = call(owner.app, reader, "GET", "/homes")
    assert got.status_code == 200 and [h["name"] for h in got.json()["homes"]] == ["Home", "Lake"]
    assert owner.put(f"/api/household/homes/{lake}/place", json={"lat": 45.1234, "lon": -122.9876}).status_code == 200
    again = call(owner.app, reader, "GET", "/homes")
    assert again.json() == got.json() and "45.12" not in again.text  # where a home is stays with its people (design note 68)
    assert [i["home"] for i in call(owner.app, reader, "GET", "/pantry", params={"home_id": lake}).json()["items"]] == ["Lake"]
    writer = make_token(owner)["token"]
    assert got.json()["today"] is None and call(owner.app, reader, "GET", "/about").json()["locations"] is True
    assert call(owner.app, reader, "GET", "/days", params={"start": DAY, "end": DAY2}).json() == {"days": []}
    assert call(owner.app, writer, "PUT", "/days", json={"start": DAY, "end": DAY2, "home_id": lake}).status_code == 405
    assert call(owner.app, reader, "GET", "/menu", params={"home_id": lake}).json()["home_id"] == lake
    assert call(owner.app, reader, "GET", "/menu", params={"home_id": lake + 99}).status_code == 404
    assert call(owner.app, writer, "POST", "/pantry/use", json={"items": [{"food_id": rice, "grams": 100}], "home_id": lake}).json()["used"][0]["grams"] == 100.0
