"""Meal prep (design note 56): containers made ahead, planned and eaten one at a time, scoped to their owner or household."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import preps
from conftest import DAY
from test_batches import food
from test_household import code, join
from test_household import make as household

NEXT = "2026-12-14"


def oats(client: TestClient, **fields) -> dict:
    dry = food(client, "Oats", 40, calories_kcal=150, protein_g=5)
    powder = food(client, "Protein powder", 30, calories_kcal=120, protein_g=24)
    milk = food(client, "Almond milk", 240, calories_kcal=30, protein_g=1)
    body = {"name": "Overnight oats", "containers": 3, "made": True, "items": [
        {"food_id": dry, "servings": 1}, {"food_id": powder, "servings": 1}, {"food_id": milk, "servings": 0.5, "later": True}], **fields}
    made = client.post("/api/preps", json=body)
    assert made.status_code == 201, made.text
    return made.json()


def change(prep: dict, **fields) -> dict:
    keep = {k: prep[k] for k in ("name", "containers", "gone", "meal", "place", "prep_on", "best_before")}
    items = [{k: i[k] for k in ("food_id", "servings", "later")} for i in prep["items"]]
    return {**keep, "items": items, "made": prep["made_at"] is not None, **fields}


def counts(prep: dict) -> tuple[int, int, int]:
    return prep["left"], prep["planned"], prep["eaten"]


def test_a_prep_is_made_shown_changed_and_removed(client: TestClient) -> None:
    assert client.get("/api/preps").json() == {"preps": []}
    prep = oats(client, name="  Overnight oats ", made=False, prep_on=NEXT)
    assert prep["name"] == "Overnight oats" and prep["made_at"] is None and prep["prep_on"] == NEXT
    assert [i["later"] for i in prep["items"]] == [False, False, True]
    assert prep["totals"]["calories_kcal"] == 285 and prep["totals"]["protein_g"] == 29.5  # one container, the milk included
    assert counts(prep) == (3, 0, 0) and prep["place"] == "fridge" and prep["meal"] == "breakfast"
    url = f"/api/preps/{prep['id']}"
    made = client.put(url, json=change(prep, made=True, containers=5, gone=1, place="freezer", best_before="2026-12-20")).json()
    assert made["made_at"] and counts(made) == (4, 0, 0) and made["place"] == "freezer"
    assert client.put(url, json=change(made, name="Oats")).json()["made_at"] == made["made_at"]  # a later change keeps the day it was made
    assert client.delete(url).status_code == 204 and client.delete(url).status_code == 404


def test_one_is_eaten_as_one_item(client: TestClient) -> None:
    prep = oats(client)
    done = client.post(f"/api/preps/{prep['id']}/eat", json={"date": DAY, "meal": "breakfast"})
    assert done.status_code == 201, done.text
    entries = done.json()["entries"]
    assert [(e["food_name"], e["servings"], e["status"]) for e in entries] == [
        ("Oats", 1, "eaten"), ("Protein powder", 1, "eaten"), ("Almond milk", 0.5, "eaten")]
    assert len({e["group_id"] for e in entries}) == 1 and entries[0]["group_name"] == "Overnight oats"
    assert counts(done.json()["prep"]) == (2, 0, 1)
    # What was really in it: more milk, and no powder.
    other = client.post(f"/api/preps/{prep['id']}/eat", json={"date": DAY, "meal": "snack", "amounts": [1, None, 0.75]}).json()
    assert [(e["food_name"], e["servings"]) for e in other["entries"]] == [("Oats", 1), ("Almond milk", 0.75)]
    for bad, status in (([1, 1], 422), ([0, None, 0], 422), ([-1, 1, 1], 400), ([1, 1, 1001], 400)):
        assert client.post(f"/api/preps/{prep['id']}/eat", json={"date": DAY, "meal": "snack", "amounts": bad}).status_code == status
    assert client.post(f"/api/preps/{prep['id']}/eat", json={"date": NEXT, "meal": "snack"}).status_code == 201
    empty = client.post(f"/api/preps/{prep['id']}/eat", json={"date": NEXT, "meal": "dinner"})
    assert empty.status_code == 409 and empty.json()["reason"] == "prep_empty"


def test_what_is_done_on_today_counts(client: TestClient) -> None:
    prep = oats(client)
    planned = client.post(f"/api/preps/{prep['id']}/plan", json={"dates": [NEXT, DAY, DAY], "meal": "breakfast"}).json()
    assert counts(planned["prep"]) == (3, 2, 0) and [d["date"] for d in planned["prep"]["days"]] == [DAY, NEXT]
    full = client.post(f"/api/preps/{prep['id']}/plan", json={"dates": ["2026-12-15", "2026-12-16"], "meal": "lunch"})
    assert full.status_code == 409 and full.json()["detail"] == "1 of the containers is free to plan."

    def now() -> dict:
        return client.get("/api/preps").json()["preps"][0]

    assert client.post("/api/log/mark-eaten", json={"date": DAY}).json()["updated"] == 3
    assert counts(now()) == (2, 1, 1)
    for entry in client.get(f"/api/log?date={DAY}").json()["entries"]:
        assert client.delete(f"/api/log/{entry['id']}").status_code == 204
    assert counts(now()) == (3, 1, 0)  # the container is back


def test_eating_a_planned_one_uses_that_one(client: TestClient) -> None:
    prep = oats(client)
    url = f"/api/preps/{prep['id']}"
    client.post(f"{url}/plan", json={"dates": [DAY, NEXT], "meal": "breakfast"})
    first = client.post(f"{url}/eat", json={"date": DAY, "meal": "breakfast"}).json()
    assert counts(first["prep"]) == (2, 1, 1) and len(client.get(f"/api/log?date={DAY}").json()["entries"]) == 3
    second = client.post(f"{url}/eat", json={"date": NEXT, "meal": "breakfast", "amounts": [1, 1, 1]}).json()
    day = client.get(f"/api/log?date={NEXT}").json()["entries"]
    assert counts(second["prep"]) == (1, 0, 2) and [e["servings"] for e in day] == [1, 1, 1] and {e["status"] for e in day} == {"eaten"}


def test_it_must_be_prepped_before_it_is_eaten(client: TestClient) -> None:
    prep = oats(client, made=False)
    refused = client.post(f"/api/preps/{prep['id']}/eat", json={"date": DAY, "meal": "breakfast"})
    assert refused.status_code == 409 and refused.json()["reason"] == "prep_not_made"
    assert client.post(f"/api/preps/{prep['id']}/plan", json={"dates": [NEXT], "meal": "breakfast"}).status_code == 201


def test_a_food_for_treating_a_low_stays_marked(client: TestClient) -> None:
    """Safety: a prep never hides that a food treats a low, and nothing here stops one being logged."""
    foods = client.get("/api/foods?q=glucose").json()["foods"]
    hypo = [f for f in foods if "hypo_treatment" in (f.get("flags") or [])]
    if not hypo:
        pytest.skip("the fixture foods have no low treatment")
    prep = client.post("/api/preps", json={"name": "Glucose", "containers": 2, "made": True, "items": [{"food_id": hypo[0]["id"], "servings": 1}]}).json()
    entry = client.post(f"/api/preps/{prep['id']}/eat", json={"date": DAY, "meal": "snack"}).json()["entries"][0]
    assert entry["purpose"] == "hypo" and entry["note"] == "From Glucose"


@pytest.mark.parametrize("fields", [
    {"name": " "}, {"items": []}, {"containers": 0}, {"containers": 61}, {"meal": "tea"}, {"place": "shelf"}, {"prep_on": "2026-02-30"},
    {"best_before": "soon"}, {"made": "maybe"}, {"user_id": 2}, {"items": [{"food_id": 1, "servings": 0}]}, {"items": [{"food_id": 1, "servings": 1, "x": 1}]},
])
def test_bad_preps_are_refused(client: TestClient, fields: dict) -> None:
    assert client.post("/api/preps", json={"name": "Oats", "containers": 2, "items": [{"food_id": 1, "servings": 1}], **fields}).status_code == 400


def test_at_most_fifty(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(preps, "MAX_PREPS", 1)
    prep = oats(client)
    again = {k: v for k, v in change(prep).items() if k != "gone"}
    assert client.post("/api/preps", json=again).status_code == 409


def test_someone_elses_prep_is_not_found(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, other = two_clients
    prep = oats(owner)
    url = f"/api/preps/{prep['id']}"
    assert other.get("/api/preps").json() == {"preps": []}
    banana = other.get("/api/foods?q=banana").json()["foods"][0]["id"]
    mine = {"name": "Mine", "containers": 1, "items": [{"food_id": banana, "servings": 1}]}
    assert other.put(url, json=mine).status_code == 404
    assert other.post(f"{url}/plan", json={"dates": [DAY], "meal": "lunch"}).status_code == 404
    assert other.post(f"{url}/eat", json={"date": DAY, "meal": "lunch"}).status_code == 404
    assert other.delete(url).status_code == 404
    assert other.put(f"/api/preps/{10**30}", json=mine).status_code == 404
    theirs = {**mine, "items": [{"food_id": prep["items"][0]["food_id"], "servings": 1}]}
    assert other.post("/api/preps", json=theirs).status_code == 404  # a prep may only name foods the person may use
    assert other.get(f"/api/log?date={DAY}").json()["entries"] == []
    assert owner.get("/api/preps").json()["preps"] == [prep]


def test_a_household_shares_the_containers_but_not_the_log(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, sam = two_clients
    household(owner)
    join(sam, code(owner))
    prep = oats(owner)
    url = f"/api/preps/{prep['id']}"
    assert owner.post(f"{url}/plan", json={"dates": [NEXT], "meal": "breakfast"}).status_code == 201
    eaten = sam.post(f"{url}/eat", json={"date": NEXT, "meal": "breakfast"})
    assert eaten.status_code == 201, eaten.text
    assert counts(eaten.json()["prep"]) == (2, 1, 1)  # the owner's plan for that day is still the owner's
    assert [d["status"] for d in eaten.json()["prep"]["days"]] == ["eaten"]  # only the person's own days
    assert [d["status"] for d in owner.get("/api/preps").json()["preps"][0]["days"]] == ["planned"]
    assert {e["status"] for e in owner.get(f"/api/log?date={NEXT}").json()["entries"]} == {"planned"}
    # The cook leaves: the containers stay, with copies of the foods only the cook had.
    owner_id = owner.get("/api/me").json()["id"]
    sam_id = sam.get("/api/me").json()["id"]
    assert owner.put(f"/api/household/members/{sam_id}", json={"role": "owner"}).status_code == 200
    assert owner.post("/api/household/leave").status_code in (200, 204) and owner_id != sam_id
    kept = sam.get("/api/preps").json()["preps"][0]
    assert [i["food_name"] for i in kept["items"]] == ["Oats", "Protein powder", "Almond milk"]
    assert [i["later"] for i in kept["items"]] == [False, False, True]
    assert sam.post(f"{url}/eat", json={"date": DAY, "meal": "snack"}).status_code == 201
    assert owner.get("/api/preps").json() == {"preps": []}
