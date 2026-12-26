"""A household (design note 44 §2.1; schema step 43): people who share one pantry and its batches, each with their own log.

Making one, a one-time code to join, what is shared and what is not, the checks that keep other households and other people out,
leaving and removing someone (their rows stay with the household, with copies of their own foods), and deleting an account."""
from __future__ import annotations

import sqlite3
from dataclasses import replace

from app import household, household_asks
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
    assert home["name"] == "Our house" and "role" not in home and home["pantry"] == 1
    assert [(m["name"], m["you"]) for m in home["members"]] == [("admin", True)]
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
    assert [(m["name"], m["you"]) for m in home["members"]] == [("admin", False), ("sam", True)]
    assert home["invites"] == []  # the code was used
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


def test_everyone_in_it_is_the_same(two_clients: tuple[TestClient, TestClient]) -> None:
    first, sam = two_clients
    assert sam.post("/api/household/invites").status_code == 404  # not in one
    make(first)
    join(sam, code(first))
    assert sam.put("/api/household", json={"name": "Ours"}).json()["household"]["name"] == "Ours"
    waiting = sam.post("/api/household/invites").json()
    for client in (first, sam):  # everyone sees what is waiting, and may cancel it
        assert [i["id"] for i in client.get("/api/household").json()["household"]["invites"]] == [waiting["id"]]
    assert first.delete(f"/api/household/invites/{waiting['id']}").status_code == 204
    assert first.delete(f"/api/household/invites/{waiting['id']}").status_code == 404


def test_nobody_can_take_another_out_or_delete_the_household(two_clients: tuple[TestClient, TestClient]) -> None:
    first, sam = two_clients
    make(first)
    join(sam, code(first))
    sam_id = sam.get("/api/me").json()["id"]
    assert first.delete(f"/api/household/members/{sam_id}").status_code in (404, 405)
    assert first.put(f"/api/household/members/{sam_id}", json={"role": "member"}).status_code in (404, 405)
    assert first.delete("/api/household").status_code == 405
    assert len(sam.get("/api/household").json()["household"]["members"]) == 2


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


def test_the_one_who_made_it_can_leave_and_it_goes_on(two_clients: tuple[TestClient, TestClient]) -> None:
    first, sam = two_clients
    make(first)
    first.post("/api/pantry", json={"name": "Rice"})
    join(sam, code(first))
    assert first.post("/api/household/leave").status_code == 204
    home = sam.get("/api/household").json()["household"]
    assert [m["name"] for m in home["members"]] == ["sam"] and pantry_names(sam) == ["Rice"]
    assert sam.post("/api/household/invites").status_code == 201


def test_the_last_person_out_takes_the_rows_back(client: TestClient) -> None:
    make(client)
    client.post("/api/pantry", json={"name": "Oats"})
    assert client.post("/api/household/leave").status_code == 204
    assert pantry_names(client) == ["Oats"]
    conn = db(client)
    assert conn.execute("SELECT COUNT(*) FROM households").fetchone()[0] == 0
    assert conn.execute("SELECT household_id FROM pantry_items").fetchone()[0] is None
    conn.close()


def test_the_admin_takes_someone_out(two_clients: tuple[TestClient, TestClient]) -> None:
    admin, sam = two_clients
    kim = add_user(admin, "kim")
    make(sam)
    join(kim, code(sam))
    beans = food(kim, "Kim's beans")
    kim.post("/api/pantry", json={"name": "Beans", "food_id": beans})
    kim_id = kim.get("/api/me").json()["id"]
    assert sam.delete(f"/api/admin/users/{kim_id}/household").status_code == 403
    assert {u["username"]: u["household"] for u in admin.get("/api/admin/users").json()["users"]} == {"admin": False, "sam": True, "kim": True}
    assert admin.delete(f"/api/admin/users/{kim_id}/household").json() == {"left": True}
    assert admin.delete(f"/api/admin/users/{kim_id}/household").json() == {"left": False}
    assert kim.get("/api/household").json()["household"] is None and pantry_names(kim) == []
    [item] = sam.get("/api/pantry").json()["items"]
    assert (item["name"], item["food_name"]) == ("Beans", "Kim's beans")  # it stays, with a copy of Kim's own food
    assert "household.member_removed" in [e["action"] for e in kim.get("/api/me/activity").json()["events"]]


def test_deleting_an_account_hands_the_pantry_on(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    make(sam)  # Sam owns it
    join(owner, code(sam))
    sam.post("/api/pantry", json={"name": "Flour"})
    assert sam.request("DELETE", "/api/me", json={"password": USER_PASSWORD, "confirm": "DELETE"}).status_code == 204
    home = owner.get("/api/household").json()["household"]
    assert [(m["name"], m["you"]) for m in home["members"]] == [("admin", True)]  # the one left is now the owner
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


# --------------------------------------------------------------------------- #
# Invited by user name (design note 68)
# --------------------------------------------------------------------------- #


def ask(client: TestClient, username: str) -> dict:
    made = client.post("/api/household/asks", json={"username": username})
    assert made.status_code == 201, made.text
    return made.json()


def mine(client: TestClient) -> dict:
    return client.get("/api/household/asks/mine").json()


def people_list(admin: TestClient, on: bool) -> None:
    assert admin.patch("/api/admin/settings", json={"household.people_list": on}).status_code == 200


def test_pick_someone_and_they_accept(two_clients: tuple[TestClient, TestClient]) -> None:
    first, sam = two_clients
    kim = add_user(first, "kim")
    assert sam.get("/api/household/people").status_code == 404  # the list is for people in a household
    make(first)
    assert first.get("/api/household/people").json() == {
        "listed": True, "people": [{"username": "kim", "name": "kim"}, {"username": "sam", "name": "sam"}]}  # never itself, never more
    sam.post("/api/pantry", json={"name": "Tea"})
    made = ask(first, " SAM ")
    assert (made["username"], made["declined"]) == ("sam", False)
    assert [a["username"] for a in first.get("/api/household").json()["household"]["asked"]] == ["sam"]
    assert sam.get("/api/household").json()["household"] is None  # nothing until Sam says yes
    got = mine(sam)
    [waiting] = got["asks"]
    assert (waiting["household"], waiting["from_name"], waiting["people"]) == ("Home", "admin", 1)
    assert got["current"] is None and got["mine"] == {"pantry": 1, "batches": 0}
    # Nobody else can see or answer it.
    assert mine(kim)["asks"] == [] == mine(first)["asks"]
    for other in (kim, first):
        for answer in ("accept", "decline"):
            assert other.post(f"/api/household/asks/{waiting['id']}/{answer}", json={}).status_code == 404
    assert kim.delete(f"/api/household/asks/{waiting['id']}").status_code == 404
    joined = sam.post(f"/api/household/asks/{waiting['id']}/accept", json={"move_mine": True})
    assert joined.status_code == 201 and [m["name"] for m in joined.json()["household"]["members"]] == ["admin", "sam"]
    assert pantry_names(first) == ["Tea"] and mine(sam)["asks"] == []
    assert first.get("/api/household").json()["household"]["asked"] == []
    assert sam.post(f"/api/household/asks/{waiting['id']}/accept", json={}).status_code == 404
    assert first.post("/api/household/asks", json={"username": "sam"}).status_code == 409
    assert first.post("/api/household/asks", json={"username": "admin"}).status_code == 409


def test_no_is_shown_and_a_new_invite_starts_over(two_clients: tuple[TestClient, TestClient]) -> None:
    first, sam = two_clients
    make(first)
    ask(first, "sam")
    waiting = mine(sam)["asks"][0]["id"]
    assert sam.post(f"/api/household/asks/{waiting}/decline").status_code == 204
    assert mine(sam)["asks"] == []
    assert sam.post(f"/api/household/asks/{waiting}/accept", json={}).status_code == 404
    [asked] = first.get("/api/household").json()["household"]["asked"]
    assert asked["declined"] is True
    again = ask(first, "sam")
    assert [a["id"] for a in mine(sam)["asks"]] == [again["id"]]
    assert len(first.get("/api/household").json()["household"]["asked"]) == 1
    assert first.delete(f"/api/household/asks/{again['id']}").status_code == 204
    assert mine(sam)["asks"] == [] and first.delete(f"/api/household/asks/{again['id']}").status_code == 404


def test_an_old_invite_and_one_from_someone_who_left_are_gone(two_clients: tuple[TestClient, TestClient]) -> None:
    first, sam = two_clients
    kim = add_user(first, "kim")
    make(first)
    join(kim, code(first))
    ask(kim, "sam")
    assert len(mine(sam)["asks"]) == 1
    kim.post("/api/household/leave")
    assert mine(sam)["asks"] == []
    made = ask(first, "sam")
    conn = db(first)
    conn.execute("UPDATE household_asks SET expires_at = '2000-01-01T00:00:00.000000Z'")
    conn.commit()
    conn.close()
    assert mine(sam)["asks"] == [] and sam.post(f"/api/household/asks/{made['id']}/accept", json={}).status_code == 404


def test_from_one_household_to_another_only_on_purpose(two_clients: tuple[TestClient, TestClient]) -> None:
    first, sam = two_clients
    make(first)
    make(sam, "Sam's")
    sam.post("/api/pantry", json={"name": "Tea"})
    made = ask(first, "sam")
    assert mine(sam)["current"] == {"name": "Sam's", "people": 1}
    refused = sam.post(f"/api/household/asks/{made['id']}/accept", json={"move_mine": True})
    assert refused.status_code == 409 and sam.get("/api/household").json()["household"]["name"] == "Sam's"
    moved = sam.post(f"/api/household/asks/{made['id']}/accept", json={"move_mine": True, "leave_current": True})
    assert moved.status_code == 201 and moved.json()["household"]["name"] == "Home"
    assert pantry_names(first) == ["Tea"]  # Sam was the last one there, so its pantry came along


def test_with_the_list_off_a_name_nobody_has_looks_the_same(two_clients: tuple[TestClient, TestClient]) -> None:
    first, sam = two_clients
    make(first)
    nobody = first.post("/api/household/asks", json={"username": "nobody"})
    assert nobody.status_code == 404 and nobody.json()["detail"] == household_asks.NOBODY
    people_list(first, False)
    assert first.get("/api/household/people").json() == {"listed": False, "people": []}
    real, none = ask(first, "sam"), ask(first, "nobody")
    assert real.keys() == none.keys() and [real["declined"], none["declined"]] == [False, False]
    assert len(mine(sam)["asks"]) == 1
    people_list(first, True)
    assert first.patch("/api/admin/settings", json={"registration.mode": "open"}).status_code == 200
    assert first.get("/api/household/people").json()["listed"] is False  # strangers may register: never a list


def test_a_test_account_is_never_listed_or_asked(two_clients: tuple[TestClient, TestClient]) -> None:
    first, sam = two_clients
    make(first)
    conn = db(first)
    conn.execute("UPDATE users SET is_test_account = 1 WHERE username_norm = 'sam'")
    conn.commit()
    conn.close()
    assert first.get("/api/household/people").json()["people"] == []
    assert first.post("/api/household/asks", json={"username": "sam"}).status_code == 404


def test_the_person_is_told_without_a_name_once_a_day(two_clients: tuple[TestClient, TestClient], monkeypatch) -> None:
    first, sam = two_clients
    sam_id = sam.get("/api/me").json()["id"]
    conn = db(first)
    conn.execute("UPDATE users SET email = 'sam@example.org', email_confirmed_at = '2026-01-01T00:00:00Z' WHERE id = ?", (sam_id,))
    conn.commit()
    conn.close()
    letters, pushed = [], []

    class Mailer:
        enabled = True
        send = staticmethod(letters.append)

    class Push:
        vapid = object()

    st = first.app.state
    monkeypatch.setattr(st, "mailer", Mailer())
    monkeypatch.setattr(st, "webpush", Push())
    monkeypatch.setattr(st, "settings", replace(st.settings, reminders=replace(st.settings.reminders, enabled=True)))
    monkeypatch.setattr(household_asks.reminders, "deliver", lambda conn, push, uid, devices, payload: pushed.append((uid, payload)))
    make(first, "Secret Lake")
    made = ask(first, "sam")
    assert [x.to for x in letters] == ["sam@example.org"] and [uid for uid, _ in pushed] == [sam_id]
    for words in (letters[0].subject + letters[0].body, str(pushed[0][1])):
        assert "admin" not in words and "Lake" not in words and "idney" not in words
    first.delete(f"/api/household/asks/{made['id']}")
    ask(first, "sam")
    assert len(letters) == 1 == len(pushed)  # asking over and over tells them once
