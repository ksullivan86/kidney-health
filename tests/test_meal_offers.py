"""Someone else is eating this too (design note 60): a logged meal offered to people in the household."""
from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import meal_offers
from app.auth import clock
from conftest import DAY
from test_batches import food
from test_household import code, join
from test_household import make as household

URL = "/api/household/shared-meals"
Two = tuple[TestClient, TestClient]


def log(client: TestClient, food_id: int, servings: float = 1, **body) -> dict:
    r = client.post("/api/log", json={"date": DAY, "meal": "lunch", "food_id": food_id, "servings": servings, **body})
    assert r.status_code == 201, r.text
    return r.json()


def day(client: TestClient) -> list[dict]:
    return client.get(f"/api/log?date={DAY}").json()["entries"]


def me(client: TestClient) -> int:
    return next(
        m["user_id"] for m in client.get("/api/household").json()["household"]["members"] if m["you"])


@pytest.fixture
def home(two_clients: Two) -> Two:
    ana, ben = two_clients
    household(ana)
    join(ben, code(ana))
    return two_clients


def send(client: TestClient, to: TestClient, entries: list[dict], **body) -> dict:
    r = client.post(URL, json={"date": DAY, "meal": "lunch", "to": [me(to)], "entries": [e["id"] for e in entries], **body})
    assert r.status_code == 201, r.text
    return r.json()


def test_a_tuned_meal_reaches_the_other_log_only_when_they_add_it(home: Two) -> None:
    ana, ben = home
    stew = food(ana, "Beef stew", 300, calories_kcal=400, sodium_mg=600, protein_g=25)
    bread = food(ana, "Bread", 40, calories_kcal=100, carbs_g=20)
    entries = [log(ana, stew, 1.5, note="my private note"), log(ana, bread, 2)]
    assert send(ana, ben, entries)["sent"] and day(ben) == []
    got = ben.get(URL)
    (offer,) = got.json()["offers"]
    assert [(i["name"], i["servings"]) for i in offer["items"]] == [("Beef stew", 1.5), ("Bread", 2)]
    assert "private" not in got.text and "food_id" not in got.text and "nutrients" not in got.text
    fit = ben.get(f"{URL}/{offer['id']}/fit?portion=0.5").json()
    assert fit["totals"]["calories_kcal"] == 400 and day(ben) == []  # (600 + 200) / 2, and nothing is written
    done = ben.post(f"{URL}/{offer['id']}/add", json={"portion": 0.5})
    assert done.status_code == 201 and done.json() == {"date": DAY, "meal": "lunch", "added": 2, "skipped": 0}
    mine = day(ben)
    assert [(e["food_name"], e["servings"], e["nutrients"]["calories_kcal"], e["note"], e["status"]) for e in mine] == [
        ("Beef stew", 0.75, 300, None, "eaten"), ("Bread", 1, 100, None, "eaten")]
    assert ben.get(URL).json()["offers"] == [] and ben.post(f"{URL}/{offer['id']}/add", json={}).status_code == 404
    assert len(day(ben)) == 2 and len(day(ana)) == 2
    assert [s["state"] for s in ana.get(URL).json()["sent"]] == ["added"]
    # The food is Ben's own copy now: he finds it, and changing it changes nothing of Ana's.
    copy = next(f for f in ben.get("/api/foods?q=Beef stew").json()["foods"] if f["name"] == "Beef stew")
    assert copy["id"] != stew and copy["id"] == mine[0]["food_id"] and copy["nutrients"]["sodium_mg"] == 600
    # Sent again after Ana adds a dessert: only the dessert is new for him, and the same food is not copied twice.
    more = log(ana, bread, 1)
    assert send(ana, ben, [*entries, more])["sent"]
    (offer,) = ben.get(URL).json()["offers"]
    assert [(i["name"], i["servings"]) for i in offer["items"]] == [("Bread", 1)]
    ben.post(f"{URL}/{offer['id']}/add", json={})
    assert day(ben)[-1]["food_id"] == mine[1]["food_id"]
    assert send(ana, ben, [*entries, more]) == {"sent": [], "already": [ana.get(URL).json()["people"][0]["name"]]}


def test_the_numbers_are_the_senders_even_after_left_some(home: Two) -> None:
    ana, ben = home
    steak = food(ana, "Steak", 100, calories_kcal=250, fat_g=15)
    fat = food(ana, "Beef fat", 100, calories_kcal=900, fat_g=100)
    entry = log(ana, steak, grams=300, servings=None)
    left = ana.post(f"/api/log/{entry['id']}/left", json={"grams": 50, "food_id": fat}).json()
    assert left["nutrients"]["calories_kcal"] == 300  # 750 - 450
    send(ana, ben, [left])
    offer = ben.get(URL).json()["offers"][0]
    ben.post(f"{URL}/{offer['id']}/add", json={"portion": 2})
    assert day(ben)[0]["nutrients"]["calories_kcal"] == 600 and day(ben)[0]["grams"] == 500


def test_a_food_that_treated_a_low_is_never_sent(home: Two) -> None:
    ana, ben = home
    juice = food(ana, "Juice", 200, calories_kcal=80, carbs_g=20)
    low, lunch = log(ana, juice, purpose="hypo"), log(ana, juice)
    r = ana.post(URL, json={"date": DAY, "meal": "lunch", "to": [me(ben)], "entries": [low["id"]]})
    assert r.status_code == 400 and "low" not in r.json()["detail"]
    send(ana, ben, [low, lunch])
    offer = ben.get(URL).json()["offers"][0]
    assert len(offer["items"]) == 1
    ben.post(f"{URL}/{offer['id']}/add", json={})
    assert [e["purpose"] for e in day(ben)] == [None]


def test_the_pantry_goes_down_once_for_each_portion(home: Two) -> None:
    ana, ben = home
    rice = food(ana, "Rice", 100, calories_kcal=130)
    item = ana.post("/api/pantry", json={"name": "Rice", "food_id": rice, "packs": 0, "pack_g": 1000, "open_g": 1000}).json()
    left = lambda: next(i for i in ana.get("/api/pantry").json()["items"] if i["id"] == item["id"])["open_g"]  # noqa: E731
    taken, plain = log(ana, rice, 2, client_id="11111111-1111-4111-8111-111111111111"), log(ana, rice, 1)
    ana.post("/api/pantry/use", json={"items": [{"food_id": rice, "grams": 200}], "entry": taken["client_id"], "date": DAY})
    assert left() == 800
    send(ana, ben, [taken, plain])
    offer = ben.get(URL).json()["offers"][0]
    ben.post(f"{URL}/{offer['id']}/add", json={"portion": 0.5})
    assert left() == 700  # half of the 200 g that came from the pantry, and nothing for the food that did not
    first = next(e for e in day(ben) if e["servings"] == 1)
    ben.put(f"/api/log/{first['id']}", json={"servings": 3})  # his own amount, though the food is his own copy
    assert left() == 500
    ben.delete(f"/api/log/{first['id']}")
    assert left() == 800


def test_no_thanks_and_waiting_too_long(home: Two, monkeypatch: pytest.MonkeyPatch) -> None:
    ana, ben = home
    entry = log(ana, food(ana, "Soup", 250, calories_kcal=90))
    send(ana, ben, [entry])
    send(ana, ben, [entry])  # again: it replaces the one that waits
    (offer,) = ben.get(URL).json()["offers"]
    assert ben.post(f"{URL}/{offer['id']}/decline").status_code == 204 and day(ben) == []
    assert [s["state"] for s in ana.get(URL).json()["sent"]] == ["declined"]
    send(ana, ben, [entry])
    (offer,) = ben.get(URL).json()["offers"]
    monkeypatch.setattr(clock, "now_iso", lambda: "2099-01-01T00:00:00.000000Z")
    assert ben.get(URL).json()["offers"] == [] and ben.post(f"{URL}/{offer['id']}/add", json={}).status_code == 404


def test_only_the_household_and_only_the_person_it_was_sent_to(home: Two) -> None:
    ana, ben = home
    entry = log(ana, food(ana, "Soup", 250, calories_kcal=90))
    send(ana, ben, [entry])
    offer = ben.get(URL).json()["offers"][0]["id"]
    # The sender cannot answer for them, and nobody can send another person's entry.
    for path in ("add", "decline"):
        assert ana.post(f"{URL}/{offer}/{path}", json={}).status_code == 404
    assert ana.get(f"{URL}/{offer}/fit").status_code == 404
    assert ben.post(URL, json={"date": DAY, "meal": "lunch", "to": [me(ana)], "entries": [entry["id"]]}).status_code == 404
    assert ana.post(URL, json={"date": DAY, "meal": "lunch", "to": [me(ana)], "entries": [entry["id"]]}).status_code == 404
    # Leaving the household ends it.
    ana_id = me(ana)
    assert ben.post("/api/household/leave").status_code == 204
    assert ben.get(URL).json() == {"people": [], "offers": [], "sent": []}
    assert ben.post(f"{URL}/{offer}/add", json={}).status_code == 404
    mine = log(ben, food(ben, "Tea", 200))
    assert ben.post(URL, json={"date": DAY, "meal": "lunch", "to": [ana_id], "entries": [mine["id"]]}).status_code == 404


def test_the_phone_names_its_entries_by_client_id(home: Two) -> None:
    ana, ben = home
    cid = "22222222-2222-4222-8222-222222222222"
    log(ana, food(ana, "Soup", 250, calories_kcal=90), client_id=cid)
    body = {"date": DAY, "meal": "lunch", "to": [me(ben)]}
    assert ana.post(URL, json={**body, "client_ids": [cid]}).status_code == 201
    assert len(ben.get(URL).json()["offers"]) == 1
    assert ana.post(URL, json={**body, "client_ids": [cid], "entries": [1]}).status_code == 400
    assert ana.post(URL, json=body).status_code == 400
    assert ben.post(f"{URL}/1/add", json={"portion": 0}).status_code == 400


def test_an_answered_offer_keeps_no_food(home: Two, tmp_path) -> None:
    ana, ben = home
    send(ana, ben, [log(ana, food(ana, "Soup", 250, calories_kcal=90))])
    offer = ben.get(URL).json()["offers"][0]["id"]
    ben.post(f"{URL}/{offer}/decline")
    conn = sqlite3.connect(ben.app.state.settings.db_path)  # type: ignore[attr-defined]
    assert "Soup" not in conn.execute("SELECT items_json FROM meal_offers").fetchone()[0]
    conn.close()
    assert meal_offers.DAYS == 7
