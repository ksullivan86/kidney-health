"""A food swap as a suggestion (design notes 21 and 29 §5; ``app/care_suggestions.py``, schema step 65).

Covered: sending one for a planned food, its fit without that food, taking it (the old food goes, the new one comes, in one step),
a planned food that changed since (nothing happens), a food for treating a low, eaten food, someone else's food, and the export.
"""
from __future__ import annotations

from typing import Any

import pytest

from app import care_suggestions as cs
from app import db, migrations
from conftest import TestClient, find_food
from test_care_team import TOMORROW, join, planned, uid
from test_care_team import team as team  # noqa: F401 - a fixture
from test_care_team_full import set_switches
from test_sharing import audit_rows
from test_sharing import db as open_db


GROUP = "0b6f7f0e-1111-4222-8333-444455556666"


def swap(owner: TestClient, entry: dict[str, Any], query: str = "apple", **extra: Any) -> dict[str, Any]:
    return {"date": entry["date"], "meal": entry["meal"], "items": [{"food_id": find_food(owner, query)["id"], "servings": 1}],
            "swap_entry_id": entry["id"], **extra}


@pytest.fixture
def pair(team) -> tuple[TestClient, TestClient, int]:  # noqa: F811
    ana, sam, _ = team
    sid = join(ana, sam, role="viewer", areas=["food"])
    set_switches(ana, sid, may_suggest=True)
    return ana, sam, sid


def day(client: TestClient) -> list[dict[str, Any]]:
    return client.get("/api/log", params={"date": TOMORROW}).json()["entries"]


def test_a_swap_replaces_the_planned_food_only_when_the_person_says_so(pair):
    ana, sam, sid = pair
    old = planned(ana, "banana", meal="dinner")
    other = planned(ana, "cheese", meal="dinner")
    r = sam.post(f"/api/shared/{sid}/suggestions", json=swap(ana, old, note="Less potassium at dinner"))
    assert r.status_code == 201, r.text
    sent = r.json()
    assert sent["swap"] == {"name": old["food_name"], "serving_desc": find_food(ana, "banana")["serving_desc"], "servings": 1}
    assert [e["id"] for e in day(ana)] == [old["id"], other["id"]]  # nothing changes until she answers
    got = ana.get("/api/me/suggestions").json()["suggestions"][0]
    assert got["swap"] == {**sent["swap"], "planned": True}
    r = ana.post(f"/api/me/suggestions/{sent['id']}/accept")
    assert r.status_code == 200 and r.json()["skipped"] == 0
    new = r.json()["entries"][0]
    assert {e["id"] for e in day(ana)} == {other["id"], new["id"]}
    assert new["status"] == "planned" and new["meal"] == "dinner" and new["added_by"] is None
    # the fit both sides saw is the day as it is now
    status = ana.get("/api/log", params={"date": TOMORROW}).json()["projected_status"]
    assert got["fit"]["day_status"] == status == sent["fit"]["day_status"]
    assert '"swap":true' in audit_rows(ana, "suggestion.accepted")[-1]["details_json"]
    assert sam.get(f"/api/shared/{sid}/suggestions").json()["suggestions"][0]["answer"] == "accepted"


def test_a_swap_inside_a_saved_meal_stays_in_it(pair):
    ana, sam, sid = pair
    old = planned(ana, "banana", meal="dinner")
    with open_db(ana) as conn:
        conn.execute("UPDATE log_entries SET group_id = ?, group_name = 'Fruit bowl' WHERE id = ?", (GROUP, old["id"],))
        conn.commit()
    sent = sam.post(f"/api/shared/{sid}/suggestions", json=swap(ana, old)).json()
    new = ana.post(f"/api/me/suggestions/{sent['id']}/accept").json()["entries"][0]
    with open_db(ana) as conn:
        assert tuple(conn.execute("SELECT group_id, group_name FROM log_entries WHERE id = ?", (new["id"],)).fetchone()) == (GROUP, "Fruit bowl")


@pytest.mark.parametrize("how", ["removed", "moved", "eaten", "another_food"])
def test_a_planned_food_that_changed_since_is_left_alone(pair, how):
    ana, sam, sid = pair
    old = planned(ana, "banana", meal="dinner")
    sent = sam.post(f"/api/shared/{sid}/suggestions", json=swap(ana, old)).json()
    if how == "removed":
        assert ana.delete(f"/api/log/{old['id']}").status_code == 204
    elif how == "another_food":
        with open_db(ana) as conn:
            conn.execute("UPDATE log_entries SET food_id = ? WHERE id = ?", (find_food(ana, "cheese")["id"], old["id"]))
            conn.commit()
    else:
        assert ana.put(f"/api/log/{old['id']}", json={"meal": "lunch"} if how == "moved" else {"status": "eaten"}).status_code == 200
    before = [e["id"] for e in day(ana)]
    assert ana.get("/api/me/suggestions").json()["suggestions"][0]["swap"]["planned"] is False
    r = ana.post(f"/api/me/suggestions/{sent['id']}/accept")
    assert r.status_code == 409 and r.json()["detail"] == cs.SWAP_GONE.format(old["food_name"])
    assert [e["id"] for e in day(ana)] == before
    assert ana.post(f"/api/me/suggestions/{sent['id']}/decline").status_code == 204


def test_what_cannot_be_swapped(pair, team):  # noqa: F811
    ana, sam, sid = pair
    kim = team[2]
    url = f"/api/shared/{sid}/suggestions"
    low = planned(ana, "glucose", meal="snack")
    if low["purpose"] != "hypo":
        with open_db(ana) as conn:
            conn.execute("UPDATE log_entries SET purpose = 'hypo' WHERE id = ?", (low["id"],))
            conn.commit()
    r = sam.post(url, json=swap(ana, low))
    assert r.status_code == 400 and r.json()["detail"] == cs.SWAP_LOW.format(low["food_name"], "admin")
    entry = planned(ana, "banana", meal="dinner")
    theirs = planned(kim, "banana", meal="dinner")
    for body in (swap(ana, {**entry, "id": theirs["id"]}), swap(ana, {**entry, "id": 999999}), {**swap(ana, entry), "meal": "lunch"}):
        r = sam.post(url, json=body)
        assert r.status_code == 409 and r.json()["detail"] == cs.SWAP_NOT_THERE.format("admin")
    assert ana.put(f"/api/log/{entry['id']}", json={"status": "eaten"}).status_code == 200
    assert sam.post(url, json=swap(ana, entry)).status_code == 409
    r = sam.post(url, json={**swap(ana, planned(ana, "cheese", meal="dinner")), "items": [{"food_id": find_food(ana, "glucose")["id"], "servings": 1}]})
    assert r.status_code == 400  # and a low treatment is never the new food either
    assert ana.get("/api/me/suggestions").json()["suggestions"] == []


def test_the_export_and_step_65(pair, tmp_path):
    ana, sam, sid = pair
    old = planned(ana, "banana", meal="dinner")
    sam.post(f"/api/shared/{sid}/suggestions", json=swap(ana, old))
    from app.account import export_data

    with open_db(ana) as conn:
        assert export_data(conn, uid(ana), app_version="test")["care_suggestions"][0]["swap"]["name"] == old["food_name"]
    steps = migrations.steps()
    assert steps[64].version == 65 and steps[64].atomic
    conn = db.connect(tmp_path / "old.db")
    db.migrate(conn, steps[:64])
    assert db.migrate(conn)[0] == 65
    steps[64].migrate(conn)  # again: nothing changes
    assert "swap_json" in {r["name"] for r in conn.execute("PRAGMA table_info(care_suggestions)")}
    conn.close()
