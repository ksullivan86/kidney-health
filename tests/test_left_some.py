"""Left some (design note 52): take what was not eaten off a logged food."""
from __future__ import annotations

import pytest

from app import left
from test_data_import import export_doc, post_import


def _food(client, name, **nutrients):
    body = {"name": name, "serving_desc": "100 g", "serving_g": 100, "nutrients": nutrients}
    r = client.post("/api/foods", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _log(client, food_id, grams):
    r = client.post("/api/log", json={"date": "2026-12-19", "meal": "dinner", "food_id": food_id, "grams": grams})
    assert r.status_code == 201, r.text
    return r.json()


STEAK = {"calories_kcal": 250, "protein_g": 26, "fat_g": 16, "sodium_mg": 60, "potassium_mg": 300}
FAT = {"calories_kcal": 680, "protein_g": 9, "fat_g": 71, "sodium_mg": 25}  # lists no potassium


def test_the_same_food_shrinks_the_entry_and_undo_puts_it_back(client) -> None:
    steak = _food(client, "Test steak", **STEAK)
    e = _log(client, steak["id"], 300)
    r = client.post(f"/api/log/{e['id']}/left", json={"grams": 60}, headers={"If-Match": e["version"]})
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["grams"] == 240 and got["weighed_g"] == 300 and got["left_g"] == 60
    assert got["left_food_id"] is None and got["left_food_name"] is None
    assert got["nutrients"]["calories_kcal"] == 600 and got["nutrients"]["protein_g"] == 62.4
    # sending it again replaces the leftover: it is always taken from what was first weighed
    again = client.post(f"/api/log/{e['id']}/left", json={"grams": 100}).json()
    assert again["grams"] == 200 and again["weighed_g"] == 300 and again["left_g"] == 100
    undone = client.delete(f"/api/log/{e['id']}/left")
    assert undone.status_code == 200
    back = undone.json()
    assert back["grams"] == 300 and back["weighed_g"] is None and back["left_g"] is None
    assert back["nutrients"] == e["nutrients"] and back["version"] == e["version"]


def test_another_food_takes_off_its_own_values_and_never_goes_below_zero(client) -> None:
    steak = _food(client, "Test steak", **STEAK)
    fat = _food(client, "Test beef fat", **FAT)
    e = _log(client, steak["id"], 300)  # 750 kcal, 78 g protein, 48 g fat, 180 mg sodium, 900 mg potassium
    got = client.post(f"/api/log/{e['id']}/left", json={"grams": 50, "food_id": fat["id"]}).json()
    assert got["grams"] == 250 and got["left_food_id"] == fat["id"] and got["left_food_name"] == "Test beef fat"
    n = got["nutrients"]
    assert n["calories_kcal"] == 410 and n["fat_g"] == 12.5 and n["protein_g"] == 73.5
    assert n["potassium_mg"] == 900  # the leftover food lists none: nothing is taken off
    much = client.post(f"/api/log/{e['id']}/left", json={"grams": 100, "food_id": fat["id"]}).json()
    assert much["nutrients"]["fat_g"] == 0  # 48 - 71 would be below zero


def test_refusals(client) -> None:
    steak = _food(client, "Test steak", **STEAK)
    e = _log(client, steak["id"], 300)
    assert client.post(f"/api/log/{e['id']}/left", json={"grams": 300}).status_code == 422
    assert client.post(f"/api/log/{e['id']}/left", json={"grams": 0}).status_code == 400  # this app answers 400 for a body that fails validation
    assert client.post(f"/api/log/{e['id']}/left", json={"grams": 10, "food_id": 99999999}).status_code == 404
    assert client.post("/api/log/99999999/left", json={"grams": 10}).status_code == 404
    assert client.post(f"/api/log/{e['id']}/left", json={"grams": 10}, headers={"If-Match": "0" * 16}).status_code == 412


def test_an_edit_keeps_the_leftover_unless_the_amount_changes(client) -> None:
    steak = _food(client, "Test steak", **STEAK)
    fat = _food(client, "Test beef fat", **FAT)
    e = _log(client, steak["id"], 300)
    left_e = client.post(f"/api/log/{e['id']}/left", json={"grams": 50, "food_id": fat["id"]}).json()
    moved = client.put(f"/api/log/{e['id']}", json={"meal": "lunch", "note": "no fat"}).json()
    assert moved["meal"] == "lunch" and moved["left_g"] == 50 and moved["nutrients"] == left_e["nutrients"]
    weighed_again = client.put(f"/api/log/{e['id']}", json={"grams": 200}).json()
    assert weighed_again["left_g"] is None and weighed_again["weighed_g"] is None
    assert weighed_again["nutrients"]["calories_kcal"] == 500


def test_another_person_cannot_touch_it(two_clients) -> None:
    admin, sam = two_clients
    steak = _food(admin, "Test steak", **STEAK)
    e = _log(admin, steak["id"], 300)
    assert sam.post(f"/api/log/{e['id']}/left", json={"grams": 10}).status_code == 404
    assert sam.delete(f"/api/log/{e['id']}/left").status_code == 404
    # nor take off a food that only the other person can see
    mine = _log(sam, _food(sam, "Sam's steak", **STEAK)["id"], 300)
    assert sam.post(f"/api/log/{mine['id']}/left", json={"grams": 10, "food_id": steak["id"]}).status_code == 404


def test_the_maths_refuses_bad_weights() -> None:
    with pytest.raises(ValueError):
        left.eaten_grams(100, 100)
    with pytest.raises(ValueError):
        left.eaten_grams(100, 0)
    assert left.eaten_grams(100, 25) == 75


def test_the_export_and_import_carry_the_leftover(client) -> None:
    steak = _food(client, "Test steak", **STEAK)
    fat = _food(client, "Test beef fat", **FAT)
    e = _log(client, steak["id"], 300)
    left_e = client.post(f"/api/log/{e['id']}/left", json={"grams": 50, "food_id": fat["id"]}).json()
    export = export_doc(client)
    mine = next(x for x in export["log_entries"] if x["id"] == e["id"])
    assert mine["weighed_g"] == 300 and mine["left_g"] == 50 and mine["left_food_id"] == fat["id"]
    assert client.delete(f"/api/log/{e['id']}").status_code == 204
    r = post_import(client, export, merge=True)
    assert r.status_code == 200, r.text
    back = next(x for x in client.get("/api/log", params={"date": "2026-12-19"}).json()["entries"] if x["food_name"] == "Test steak")
    assert back["weighed_g"] == 300 and back["left_g"] == 50 and back["left_food_name"] == "Test beef fat"
    assert back["nutrients"] == left_e["nutrients"]
