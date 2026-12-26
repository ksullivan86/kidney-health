"""A household (design note 44 §2.1; schema step 43): people who share one pantry and its batches, each with their own log.

Making one, a one-time code to join, what is shared and what is not, the checks that keep other households and other people out,
leaving and removing someone (their rows stay with the household, with copies of their own foods), and deleting an account."""
from __future__ import annotations

import sqlite3

from app import household
from conftest import DAY, USER_PASSWORD, TestClient, add_user, make_settings


def food(client: TestClient, name: str, grams: float = 100, **nutrients: float) -> int:
    made = client.post("/api/foods", json={"name": name, "category": "other", "serving_desc": f"1 serving ({grams:g} g)",
                                           "serving_g": grams, "nutrients": nutrients or {"calories_kcal": 100}})
    assert made.status_code == 201, made.text
    return int(made.json()["id"])


def make(client: TestClient, name: str = "Home", move_mine: bool = False) -> dict:
    made = client.post("/api/household", json={"name": name, "move_mine": move_mine})
    assert made.status_code == 201, made.text
    return made.json()["household"]


def code(owner: TestClient) -> str:
    made = owner.post("/api/household/invites")
    assert made.status_code == 201, made.text
    return made.json()["code"]


def join(client: TestClient, raw: str, move_mine: bool = False) -> dict:
    joined = client.post("/api/household/join", json={"code": raw, "move_mine": move_mine})
    assert joined.status_code == 201, joined.text
    return joined.json()["household"]


def pantry_names(client: TestClient) -> list[str]:
    return [i["name"] for i in client.get("/api/pantry").json()["items"]]


def db(client: TestClient) -> sqlite3.Connection:
    conn = sqlite3.connect(client.app.state.settings.db_path)
    conn.row_factory = sqlite3.Row
    return conn


def test_no_household_at_first(client: TestClient) -> None:
    assert client.get("/api/household").json() == {"household": None, "mine": {"pantry": 0, "batches": 0}}
    assert client.get("/api/pantry").json() == {"items": [], "household": None, "photos_wanted": 0}


def test_make_a_household_and_rename_it(client: TestClient) -> None:
    client.post("/api/pantry", json={"name": "Oats"})
    assert client.get("/api/household").json()["mine"] == {"pantry": 1, "batches": 0}
    home = make(client, "  Our house  ", move_mine=True)
    assert home["name"] == "Our house" and home["role"] == "owner" and home["pantry"] == 1
    assert [(m["role"], m["you"]) for m in home["members"]] == [("owner", True)]
    assert client.get("/api/household").json()["mine"] == {"pantry": 0, "batches": 0}
    assert pantry_names(client) == ["Oats"]
    assert client.put("/api/household", json={"name": "Home"}).json()["household"]["name"] == "Home"
    assert client.post("/api/household", json={"name": "Second"}).status_code == 409
    for body in ({"name": ""}, {"name": "x" * 61}, {"name": "Home", "move_mine": "yes"}, {"name": "Home", "extra": 1}):
        assert client.put("/api/household", json=body).status_code == 400


def test_join_with_a_code_and_share_the_pantry_but_not_the_log(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    owner.post("/api/pantry", json={"name": "Rice"})
    sam.post("/api/pantry", json={"name": "Sam's tea"})
    make(owner, move_mine=True)
    raw = code(owner)
    assert len(raw) == 14 and raw.count("-") == 2
    home = join(sam, raw.lower().replace("-", " "), move_mine=False)  # typed in any case, with spaces
    assert [(m["name"], m["role"], m["you"]) for m in home["members"]] == [("admin", "owner", False), ("sam", "member", True)]
    assert home["invites"] == []  # only an owner sees the codes
    assert pantry_names(sam) == ["Rice"]  # the household's pantry; Sam's own tea waits until they leave
    assert sam.get("/api/pantry").json()["household"] == "Home"
    assert sam.get("/api/household").json()["mine"] == {"pantry": 1, "batches": 0}

    sam.post("/api/pantry", json={"name": "Beans"})
    assert sorted(pantry_names(owner)) == ["Beans", "Rice"]
    owner.post("/api/log", json={"date": DAY, "meal": "lunch", "food_id": food(owner, "Toast"), "servings": 1})
    assert sam.get("/api/log", params={"date": DAY}).json()["entries"] == []  # a log is never shared

    # The code worked once.
    third = add_user(owner, "kim")
    assert third.post("/api/household/join", json={"code": raw}).status_code == 404


def test_a_bad_old_or_used_code_is_the_same_404(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    make(owner)
    raw = code(owner)
    bad = sam.post("/api/household/join", json={"code": "ABCD-EFGH-JKMN"})
    assert bad.status_code == 404 and bad.json()["detail"] == household.BAD_CODE
    conn = db(owner)
    conn.execute("UPDATE household_invites SET expires_at = '2000-01-01T00:00:00.000000Z'")
    conn.commit()
    conn.close()
    old = sam.post("/api/household/join", json={"code": raw})
    assert old.status_code == 404 and old.json() == bad.json()
    assert sam.get("/api/household").json()["household"] is None


def test_only_an_owner_invites_renames_and_removes(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    assert sam.post("/api/household/invites").status_code == 404  # not in one
    make(owner)
    join(sam, code(owner))
    assert sam.post("/api/household/invites").status_code == 403
    assert sam.put("/api/household", json={"name": "Mine"}).status_code == 403
    owner_id = owner.get("/api/me").json()["id"]
    assert sam.delete(f"/api/household/members/{owner_id}").status_code == 403
    assert sam.put(f"/api/household/members/{owner_id}", json={"role": "member"}).status_code == 403
    waiting = owner.post("/api/household/invites").json()
    assert [i["id"] for i in owner.get("/api/household").json()["household"]["invites"]] == [waiting["id"]]
    assert owner.delete(f"/api/household/invites/{waiting['id']}").status_code == 204
    assert owner.delete(f"/api/household/invites/{waiting['id']}").status_code == 404


def test_another_household_never_sees_or_changes_ours(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    kim = add_user(owner, "kim")
    make(owner)
    oats = food(owner, "Rolled oats", 40)
    item = owner.post("/api/pantry", json={"name": "Oats", "food_id": oats, "open_g": 200}).json()
    chicken = food(owner, "Chicken", 100, calories_kcal=200)
    batch = owner.post("/api/batches", json={"name": "Soup", "items": [{"food_id": chicken, "servings": 5}], "total_g": 2000}).json()
    make(sam, "Next door")
    owner_invite = owner.post("/api/household/invites").json()
    for outsider in (sam, kim):  # in another household, or in none
        assert outsider.get("/api/pantry").json()["items"] == []
        assert outsider.get("/api/batches").json() == {"batches": []}
        assert outsider.put(f"/api/pantry/{item['id']}", json={"name": "Mine"}).status_code == 404
        assert outsider.delete(f"/api/pantry/{item['id']}").status_code == 404
        assert outsider.post(f"/api/batches/{batch['id']}/serve", json={"grams": 100, "date": DAY, "meal": "lunch"}).status_code == 404
        assert outsider.delete(f"/api/batches/{batch['id']}").status_code == 404
        assert outsider.post("/api/pantry", json={"name": "Oats", "food_id": oats}).status_code == 404
        used = outsider.post("/api/pantry/use", json={"items": [{"food_id": oats, "grams": 50}]}).json()
        assert used["used"] == []
        assert outsider.delete(f"/api/household/invites/{owner_invite['id']}").status_code in (403, 404)
    owner_id = owner.get("/api/me").json()["id"]
    assert sam.delete(f"/api/household/members/{owner_id}").status_code == 404
    assert owner.get("/api/pantry").json()["items"][0]["open_g"] == 200


def test_a_member_logs_a_bowl_from_a_shared_batch_with_the_cooks_own_foods(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    make(owner)
    join(sam, code(owner))
    chicken = food(owner, "Owner's chicken", 100, calories_kcal=200)  # a custom food only the owner may use
    oats = food(owner, "Owner's oats", 40)
    owner.post("/api/pantry", json={"name": "Oats", "food_id": oats, "open_g": 300})
    batch = owner.post("/api/batches", json={"name": "Soup", "items": [{"food_id": chicken, "servings": 5}], "total_g": 2000}).json()
    assert sam.get(f"/api/foods/{chicken}").status_code == 404  # not in Sam's own food list
    shared = sam.get("/api/batches").json()["batches"][0]
    assert shared["items"][0]["food_name"] == "Owner's chicken" and shared["meal_id"] is None
    assert sam.get("/api/pantry").json()["items"][0]["food_name"] == "Owner's oats"
    bowl = sam.post(f"/api/batches/{batch['id']}/serve", json={"grams": 400, "date": DAY, "meal": "dinner"})
    assert bowl.status_code == 201, bowl.text
    assert [(e["food_name"], e["servings"]) for e in bowl.json()["entries"]] == [("Owner's chicken", 1.0)]
    assert len(sam.get("/api/log", params={"date": DAY}).json()["entries"]) == 1
    assert owner.get("/api/log", params={"date": DAY}).json()["entries"] == []  # in the eater's log only
    assert owner.get("/api/batches").json()["batches"][0]["left_g"] == 1600.0
    # Sam may take the shared oats out and name them on a new item, as the household's pantry already does.
    used = sam.post("/api/pantry/use", json={"items": [{"food_id": oats, "grams": 100}]}).json()
    assert [u["grams"] for u in used["used"]] == [100.0]
    assert sam.post("/api/pantry", json={"name": "More oats", "food_id": oats}).status_code == 201


def test_leaving_keeps_the_pantry_whole_and_copies_the_leavers_foods(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    make(owner)
    join(sam, code(owner))
    beans = food(sam, "Sam's beans", 100, calories_kcal=120)
    sam.post("/api/pantry", json={"name": "Beans", "food_id": beans, "open_g": 400})
    sam.post("/api/batches", json={"name": "Chili", "items": [{"food_id": beans, "servings": 4}], "total_g": 1500})
    assert sam.post("/api/household/leave").status_code == 204
    assert sam.get("/api/household").json()["household"] is None
    assert pantry_names(sam) == []
    item = owner.get("/api/pantry").json()["items"][0]
    assert item["name"] == "Beans" and item["food_id"] != beans and item["food_name"] == "Sam's beans"
    chili = owner.get("/api/batches").json()["batches"][0]
    assert chili["items"][0]["food_id"] == item["food_id"]
    copy = owner.get(f"/api/foods/{item['food_id']}")
    assert copy.status_code == 200 and copy.json()["name"] == "Sam's beans"
    assert item["food_id"] not in [f["id"] for f in owner.get("/api/foods", params={"q": "beans"}).json()["foods"]]  # hidden
    assert owner.post("/api/batches/{}/serve".format(chili["id"]), json={"grams": 150, "date": DAY, "meal": "lunch"}).status_code == 201
    assert sam.post("/api/household/leave").status_code == 404


def test_the_last_owner_cannot_leave_while_others_remain(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    make(owner)
    join(sam, code(owner))
    left = owner.post("/api/household/leave")
    assert left.status_code == 409 and left.json()["reason"] == "last_owner"
    sam_id = sam.get("/api/me").json()["id"]
    owner_id = owner.get("/api/me").json()["id"]
    assert owner.put(f"/api/household/members/{owner_id}", json={"role": "member"}).status_code == 409
    roles = owner.put(f"/api/household/members/{sam_id}", json={"role": "owner"}).json()["household"]["members"]
    assert [m["role"] for m in roles] == ["owner", "owner"]
    assert owner.post("/api/household/leave").status_code == 204
    assert sam.get("/api/household").json()["household"]["members"][0]["you"] is True


def test_the_last_person_out_takes_the_rows_back(client: TestClient) -> None:
    make(client)
    client.post("/api/pantry", json={"name": "Oats"})
    assert client.post("/api/household/leave").status_code == 204
    assert pantry_names(client) == ["Oats"]
    conn = db(client)
    assert conn.execute("SELECT COUNT(*) FROM households").fetchone()[0] == 0
    assert conn.execute("SELECT household_id FROM pantry_items").fetchone()[0] is None
    conn.close()


def test_an_owner_removes_a_member_and_gets_their_rows(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    make(owner)
    join(sam, code(owner))
    sam.post("/api/pantry", json={"name": "Tea"})
    sam_id = sam.get("/api/me").json()["id"]
    owner_id = owner.get("/api/me").json()["id"]
    assert owner.delete(f"/api/household/members/{owner_id}").status_code == 409
    assert owner.delete(f"/api/household/members/{sam_id}").status_code == 204
    assert owner.delete(f"/api/household/members/{sam_id}").status_code == 404
    assert pantry_names(owner) == ["Tea"] and pantry_names(sam) == []
    assert sam.get("/api/household").json()["household"] is None
    conn = db(owner)
    assert conn.execute("SELECT user_id FROM pantry_items").fetchone()[0] == owner_id
    conn.close()


def test_deleting_an_account_hands_the_pantry_on(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    make(sam)  # Sam owns it
    join(owner, code(sam))
    sam.post("/api/pantry", json={"name": "Flour"})
    assert sam.request("DELETE", "/api/me", json={"password": USER_PASSWORD, "confirm": "DELETE"}).status_code == 204
    home = owner.get("/api/household").json()["household"]
    assert [(m["role"], m["you"]) for m in home["members"]] == [("owner", True)]  # the one left is now the owner
    assert pantry_names(owner) == ["Flour"]


def test_a_test_account_never_joins_a_real_household(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    make(owner)
    raw = code(owner)
    conn = db(owner)
    conn.execute("UPDATE users SET is_test_account = 1 WHERE username = 'sam'")
    conn.commit()
    conn.close()
    assert sam.post("/api/household/join", json={"code": raw}).json()["detail"] == household.BAD_CODE


def test_moving_in_stops_at_the_pantry_limit(two_clients: tuple[TestClient, TestClient], monkeypatch) -> None:
    from app import pantry
    owner, sam = two_clients
    monkeypatch.setattr(pantry, "MAX_ITEMS", 2)
    owner.post("/api/pantry", json={"name": "Rice"})
    make(owner, move_mine=True)
    sam.post("/api/pantry", json={"name": "Tea"})
    sam.post("/api/pantry", json={"name": "Milk"})
    raw = code(owner)
    full = sam.post("/api/household/join", json={"code": raw, "move_mine": True})
    assert full.status_code == 409 and full.json()["reason"] == "household_full"
    assert sam.get("/api/household").json()["household"] is None  # nothing changed, and the code still works
    join(sam, raw)
    assert pantry_names(sam) == ["Rice"]


def test_no_household_without_accounts(tmp_path, foods_json) -> None:
    from app.main import create_app
    with TestClient(create_app(make_settings(tmp_path, foods_json, auth_mode="none"))) as c:
        assert c.get("/api/household").status_code == 404
        assert c.post("/api/household", json={"name": "Home"}).status_code == 404
