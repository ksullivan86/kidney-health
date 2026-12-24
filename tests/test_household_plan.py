"""The household's meal plan (design note 44 §2.1 and §4.3; schema step 44) and pantry amounts in millilitres or pieces."""
from __future__ import annotations

from conftest import DAY, TestClient, add_user
from test_household import code, food, join, make

DAY2 = "2026-10-06"


def plan(client: TestClient, **body) -> dict:
    made = client.post("/api/household/plan", json={"date": DAY, "meal": "dinner", **body})
    assert made.status_code == 201, made.text
    return made.json()


def listed(client: TestClient, start: str = DAY, end: str = DAY2) -> list[dict]:
    got = client.get("/api/household/plan", params={"start": start, "end": end})
    assert got.status_code == 200, got.text
    return got.json()["plan"]


def saved_meal(client: TestClient, name: str, food_id: int) -> int:
    made = client.post("/api/meals", json={"name": name, "items": [{"food_id": food_id, "servings": 2}]})
    assert made.status_code == 201, made.text
    return int(made.json()["id"])


def test_plan_a_meal_for_the_household(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    make(owner)
    join(sam, code(owner))
    stew = saved_meal(owner, "Beef stew", food(owner, "Beef", 100))
    row = plan(owner, meal_id=stew, servings=4, note="  for everyone  ")
    assert (row["name"], row["meal_id"], row["food_id"], row["servings"], row["note"]) == ("Beef stew", stew, None, 4.0, "for everyone")
    assert row["added_by"] == "admin" and row["cooked_at"] is None and row["gone"] is False
    toast = plan(sam, food_id=food(sam, "Toast", 30), meal="breakfast", date=DAY2)
    assert [(r["date"], r["meal"], r["name"]) for r in listed(owner)] == [(DAY, "dinner", "Beef stew"), (DAY2, "breakfast", "Toast")]
    assert listed(sam) == listed(owner)
    assert sam.get("/api/log", params={"date": DAY}).json()["entries"] == []  # a plan is not anyone's log

    moved = sam.put(f"/api/household/plan/{row['id']}", json={"date": DAY2, "meal": "lunch", "servings": 3})
    assert moved.status_code == 200 and (moved.json()["date"], moved.json()["meal"], moved.json()["servings"]) == (DAY2, "lunch", 3.0)
    assert owner.delete(f"/api/household/plan/{toast['id']}").status_code == 204
    assert owner.delete(f"/api/household/plan/{toast['id']}").status_code == 404
    assert [r["name"] for r in listed(owner)] == ["Beef stew"]


def test_a_dish_on_the_menu_and_a_food_you_may_use(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    make(owner)
    join(sam, code(owner))
    owners_food = food(owner, "Owner's soup")
    owners_meal = saved_meal(owner, "Owner's stew", owners_food)
    assert owner.put("/api/household/menu", json={"show": False}).status_code == 204
    assert sam.get("/api/household/menu").json()["menu"] == []
    assert sam.post("/api/household/plan", json={"date": DAY, "meal": "dinner", "meal_id": owners_meal}).status_code == 404
    assert sam.post("/api/household/plan", json={"date": DAY, "meal": "dinner", "food_id": owners_food}).status_code == 404
    assert owner.put("/api/household/menu", json={"show": True}).status_code == 204
    assert [m["meal_id"] for m in sam.get("/api/household/menu").json()["menu"]] == [owners_meal]
    row = sam.post("/api/household/plan", json={"date": DAY, "meal": "dinner", "meal_id": owners_meal, "servings": 4})
    assert row.status_code == 201
    assert sam.delete(f"/api/household/plan/{row.json()['id']}").status_code == 204
    assert sam.get(f"/api/foods/{owners_food}").status_code == 404
    owner.post("/api/pantry", json={"name": "Soup", "food_id": owners_food})  # now the household names it
    assert sam.post("/api/household/plan", json={"date": DAY, "meal": "dinner", "food_id": owners_food}).status_code == 201


def test_bad_plans_are_refused(client: TestClient) -> None:
    make(client)
    f = food(client, "Rice")
    for body in ({"date": DAY, "meal": "dinner"}, {"date": DAY, "meal": "dinner", "food_id": f, "meal_id": 1},
                 {"date": "2026-02-30", "meal": "dinner", "food_id": f}, {"date": DAY, "meal": "brunch", "food_id": f},
                 {"date": DAY, "meal": "dinner", "food_id": f, "servings": 0}, {"date": DAY, "meal": "dinner", "food_id": f, "servings": 51},
                 {"date": DAY, "meal": "dinner", "food_id": f, "note": "x" * 201}, {"date": DAY, "meal": "dinner", "food_id": f, "x": 1}):
        assert client.post("/api/household/plan", json=body).status_code == 400, body
    for start, end in ((DAY2, DAY), ("2026-08-01", "2026-10-05"), ("today", DAY)):
        assert client.get("/api/household/plan", params={"start": start, "end": end}).status_code == 400


def test_no_household_no_plan_and_another_household_sees_nothing(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    kim = add_user(owner, "kim")
    assert owner.get("/api/household/plan", params={"start": DAY, "end": DAY}).status_code == 404
    make(owner)
    row = plan(owner, food_id=food(owner, "Rice"))
    make(sam, "Next door")
    for outsider in (sam, kim):
        got = outsider.get("/api/household/plan", params={"start": DAY, "end": DAY2})
        assert got.status_code == (200 if outsider is sam else 404)
        if outsider is sam:
            assert got.json() == {"plan": []}
        assert outsider.put(f"/api/household/plan/{row['id']}", json={"date": DAY, "meal": "lunch", "servings": 1}).status_code == 404
        assert outsider.delete(f"/api/household/plan/{row['id']}").status_code == 404
    assert len(listed(owner)) == 1


def test_leaving_keeps_the_plan_and_drops_the_link_to_the_leavers_saved_meal(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    make(owner)
    join(sam, code(owner))
    beans = food(sam, "Sam's beans")
    plan(sam, meal_id=saved_meal(sam, "Sam's chili", beans))
    plan(sam, food_id=beans, meal="lunch")
    assert sam.post("/api/household/leave").status_code == 204
    rows = {r["name"]: r for r in listed(owner)}
    assert rows["Sam's chili"]["meal_id"] is None and rows["Sam's chili"]["gone"] is True
    copy = rows["Sam's beans"]["food_id"]
    assert copy != beans and owner.get(f"/api/foods/{copy}").json()["name"] == "Sam's beans"


def test_pantry_amounts_in_millilitres_and_pieces(client: TestClient) -> None:
    milk = food(client, "Milk", 100)
    carton = client.post("/api/pantry", json={"name": "Milk", "food_id": milk, "unit": "ml", "packs": 1, "pack_g": 1000, "open_g": 400})
    assert carton.status_code == 201 and carton.json()["unit"] == "ml" and carton.json()["on_hand_g"] == 1400.0
    eggs = client.post("/api/pantry", json={"name": "Eggs", "unit": "pcs", "open_g": 6}).json()
    assert eggs["unit"] == "pcs"
    assert client.post("/api/pantry", json={"name": "Oats"}).json()["unit"] == "g"
    assert client.post("/api/pantry", json={"name": "x", "unit": "cups"}).status_code == 400
    used = client.post("/api/pantry/use", json={"items": [{"food_id": milk, "grams": 100}]}).json()
    assert used["used"] == [] and used["missing"] == [] and used["unknown"] == [{"id": carton.json()["id"], "name": "Milk"}]
    assert client.get("/api/pantry").json()["items"][1]["open_g"] == 400  # left as it is
    changed = client.put(f"/api/pantry/{eggs['id']}", json={"name": "Eggs", "unit": "pcs", "open_g": 4})
    assert changed.json()["open_g"] == 4.0 and changed.json()["unit"] == "pcs"


def test_each_person_logs_their_own_share(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    make(owner)
    join(sam, code(owner))
    beef, peas = food(owner, "Owner's beef"), food(owner, "Owner's peas")
    stew = owner.post("/api/meals", json={"name": "Stew", "servings_made": 4,
                                          "items": [{"food_id": beef, "servings": 8}, {"food_id": peas, "servings": 2}]}).json()["id"]
    row = owner.post("/api/household/plan", json={"date": DAY, "meal": "dinner", "meal_id": stew, "servings": 4}).json()["id"]
    assert sam.post(f"/api/household/plan/{row}/eat", json={"servings": 0}).status_code == 400
    eaten = sam.post(f"/api/household/plan/{row}/eat", json={"servings": 1.5})
    assert eaten.status_code == 201 and len(eaten.json()["logged"]) == 2
    log = sam.get("/api/log", params={"date": DAY}).json()["entries"]
    assert [(e["food_name"], e["servings"], e["meal"], e["status"]) for e in log] == \
        [("Owner's beef", 3, "dinner", "eaten"), ("Owner's peas", 0.75, "dinner", "eaten")]
    assert owner.get("/api/log", params={"date": DAY}).json()["entries"] == []  # nobody else's log
    assert owner.get("/api/household/plan", params={"start": DAY, "end": DAY}).json()["plan"][0]["cooked_at"] is None
    soup = owner.post("/api/household/plan", json={"date": DAY, "meal": "lunch", "food_id": peas}).json()["id"]
    assert sam.post(f"/api/household/plan/{soup}/eat", json={}).status_code == 201
    owner.delete(f"/api/meals/{stew}")
    gone = sam.post(f"/api/household/plan/{row}/eat", json={})
    assert gone.status_code == 409 and "deleted" in gone.json()["detail"]


def test_a_share_of_another_households_plan_is_404(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    make(owner)
    row = owner.post("/api/household/plan", json={"date": DAY, "meal": "dinner", "food_id": food(owner, "Rice")}).json()["id"]
    assert sam.post(f"/api/household/plan/{row}/eat", json={}).status_code == 404
    assert sam.get("/api/household/menu").status_code == 404
    make(sam, "Sam's")
    assert sam.post(f"/api/household/plan/{row}/eat", json={}).status_code == 404
