"""The pantry in the person's data export and back through the import (design note 41 §4; app/account.py, app/data_import.py)."""
from __future__ import annotations

import csv
import io
import json
import sqlite3
import zipfile
from typing import Any

import pytest

from conftest import TestClient, make_settings, signed_in_client
from test_data_import import export_doc, post_import

ITEM_KEYS = ["id", "name", "food_id", "food_name", "place", "unit", "packs", "pack_g", "open_g", "tare_g", "best_before", "barcode",
             "link_app", "link_id", "link_unit", "created_at", "updated_at"]


@pytest.fixture
def fresh(tmp_path, foods_json):
    """A second, empty server with the same built-in foods."""
    with signed_in_client(make_settings(tmp_path / "second", foods_json)) as c:
        yield c


def own_food(client: TestClient, name: str, grams: float = 40) -> int:
    made = client.post("/api/foods", json={"name": name, "category": "other", "serving_desc": f"1 serving ({grams:g} g)",
                                           "serving_g": grams, "nutrients": {"calories_kcal": 150}})
    assert made.status_code == 201, made.text
    return int(made.json()["id"])


def banana(client: TestClient) -> int:
    return next(f["id"] for f in client.get("/api/foods", params={"q": "banana"}).json()["foods"] if f["source"] == "builtin")


def add(client: TestClient, **fields: Any) -> dict[str, Any]:
    made = client.post("/api/pantry", json={"name": "Oats", **fields})
    assert made.status_code == 201, made.text
    return made.json()


def fill(client: TestClient) -> dict[str, int]:
    oats = own_food(client, "Rolled oats")
    fruit = banana(client)
    add(client, name="Oats", food_id=oats, packs=2, pack_g=500, open_g=320.04, tare_g=35, best_before="2027-03-01",
        barcode="05000112637922")
    add(client, name="Bananas", food_id=fruit, place="fridge", packs=6)
    add(client, name="=Mystery tin, \"old\"", place="freezer")
    return {"oats": oats, "banana": fruit}


def db(client: TestClient) -> sqlite3.Connection:
    conn = sqlite3.connect(client.app.state.settings.db_path)
    conn.row_factory = sqlite3.Row
    return conn


def shown(client: TestClient) -> list[tuple]:
    """What the pantry screen shows, without ids and times (they differ between servers)."""
    return [(i["name"], i["food_name"], i["place"], i["packs"], i["pack_g"], i["open_g"], i["tare_g"], i["on_hand_g"], i["best_before"],
             i["barcode"], i["link_app"], i["link_id"]) for i in client.get("/api/pantry").json()["items"]]


def test_the_export_holds_the_pantry_oldest_first_with_its_foods_named(client):
    ids = fill(client)
    doc = export_doc(client)
    assert list(doc)[-2:] == ["pantry", "pantry_links"]
    items = doc["pantry"]
    assert [list(i) for i in items] == [ITEM_KEYS] * 3 and "user_id" not in items[0]
    assert [i["name"] for i in items] == ["Oats", "Bananas", "=Mystery tin, \"old\""]
    oats, fruit, tin = items
    assert (oats["food_id"], oats["food_name"], oats["packs"], oats["pack_g"], oats["open_g"], oats["tare_g"]) == \
        (ids["oats"], "Rolled oats", 2, 500.0, 320.0, 35.0)
    assert (tin["food_id"], tin["food_name"], tin["place"]) == (None, None, "freezer")
    # the import finds each food again: an own food in custom_foods, a built-in one by its FoodData Central number
    assert ids["oats"] in [f["id"] for f in doc["custom_foods"]]
    assert fruit["food_id"] in [b["id"] for b in doc["builtin_foods"]]
    # pantry.csv, with text a spreadsheet would run escaped
    r = client.get("/api/me/export.zip")
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert z.namelist()[-2:] == ["pantry.csv", "README.txt"]
        rows = list(csv.reader(io.StringIO(z.read("pantry.csv").decode("utf-8"))))
        readme = z.read("README.txt").decode("utf-8")
    assert rows[0] == ["id", "name", "food_id", "food_name", "place", "unit", "packs", "pack_g", "open_g", "tare_g", "best_before", "barcode",
                       "created_at", "updated_at"]
    assert rows[3][1] == "'=Mystery tin, \"old\"" and rows[1][7:10] == ["500.0", "320.0", "35.0"] and len(rows) == 4
    assert "pantry.csv" in readme and "never their keys" in readme


def test_someone_elses_pantry_is_never_in_your_export(two_clients):
    admin, sam = two_clients
    add(sam, name="Sam's secret biscuits", food_id=own_food(sam, "Sam's biscuits"))
    add(admin, name="Mine")
    doc = export_doc(admin)
    assert [i["name"] for i in doc["pantry"]] == ["Mine"]
    assert "Sam" not in json.dumps(doc)


def test_a_food_you_may_no_longer_use_is_left_out(client):
    add(client, name="Oats", food_id=own_food(client, "Rolled oats"))
    with db(client) as conn:  # an item pointing at a food that is not the person's (as an old bug might have left)
        other = conn.execute("SELECT id FROM foods WHERE source = 'custom'").fetchone()[0]
        conn.execute("UPDATE foods SET owner_user_id = NULL, source = 'usda' WHERE id = ?", (other,))
    item = export_doc(client)["pantry"][0]
    assert (item["food_id"], item["food_name"]) == (None, None)


def test_link_keys_are_never_exported(client):
    add(client, name="Oats")
    with db(client) as conn:
        uid = conn.execute("SELECT id FROM users").fetchone()[0]
        conn.execute("""INSERT INTO pantry_links (user_id, app, base_url, key_enc, key_id, last_test_at, last_test_error, created_at,
                        updated_at) VALUES (?, 'grocy', 'http://grocy.home', X'DEADBEEF0042', 'key-id-7', NULL, 'secret-ish words', 't', 't')""",
                     (uid,))
    r = client.get("/api/me/export.zip")
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        everything = b"".join(z.read(n) for n in z.namelist())
    doc = export_doc(client)
    assert doc["pantry_links"] == [{"app": "grocy", "base_url": "http://grocy.home"}]
    for secret in (b"key_enc", b"key-id-7", b"key_id", b"DEADBEEF", b"secret-ish", bytes.fromhex("DEADBEEF0042")):
        assert secret not in everything


def test_round_trip_into_a_fresh_server(client, fresh):
    fill(client)
    with db(client) as conn:  # an item brought in from Grocy
        conn.execute("UPDATE pantry_items SET link_app = 'grocy', link_id = '17', link_unit = 'g' WHERE name = 'Oats'")
    doc = export_doc(client)
    dry = post_import(fresh, doc, dry_run=True).json()
    assert dry["counts"]["pantry"] == 3 and dry["file"]["records"]["pantry"] == 3 and fresh.get("/api/pantry").json()["items"] == []
    r = post_import(fresh, doc)
    assert r.status_code == 200, r.text
    answer = r.json()
    assert answer["counts"] == dry["counts"] and answer["skipped"]["total"] == 0
    # everything comes back, except Grocy's product id: the Grocy link is not moved
    assert shown(fresh) == [(*row[:10], None, None) for row in shown(client)]
    assert shown(fresh)[0][:2] == ("Oats", "Rolled oats")
    times = [(i["created_at"], i["updated_at"]) for i in doc["pantry"]]
    assert sorted((i["created_at"], i["updated_at"]) for i in fresh.get("/api/pantry").json()["items"]) == sorted(times)
    with db(fresh) as conn:
        assert conn.execute("SELECT COUNT(*) FROM pantry_items WHERE link_app IS NOT NULL OR link_unit IS NOT NULL").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM pantry_links").fetchone()[0] == 0
    events = [e for e in fresh.get("/api/me/activity").json()["events"] if e["action"] == "data.imported"]
    assert events[0]["details"]["pantry"] == 3
    assert any("Grocy and Tandoor" in line for line in answer["not_imported"])


def test_links_in_a_file_are_never_read(client, fresh):
    fill(client)
    doc = export_doc(client)
    doc["pantry_links"] = [{"app": "grocy", "base_url": "http://grocy.home", "key_enc": "x", "api_key": "secret"}, "anything"]
    assert post_import(fresh, doc).status_code == 200
    with db(fresh) as conn:
        assert conn.execute("SELECT COUNT(*) FROM pantry_links").fetchone()[0] == 0


def test_adding_to_existing_data_leaves_out_items_already_here(client, fresh):
    fill(client)
    doc = export_doc(client)
    add(fresh, name="Rice", packs=1)
    blocked = post_import(fresh, doc, dry_run=True).json()
    assert blocked["can_import"] is False and blocked["blocked"]["existing"]["pantry"] == 1
    assert post_import(fresh, doc).status_code == 409
    first = post_import(fresh, doc, merge=True).json()
    assert first["counts"]["pantry"] == 3 and first["already_there"]["pantry"] == 0
    again = post_import(fresh, doc, merge=True).json()
    assert again["counts"]["pantry"] == 0 and again["already_there"]["pantry"] == 3
    # an item changed since (one pack used) is a different item, and two identical items in a file are both kept
    doc["pantry"][0]["packs"] = 1
    doc["pantry"].append(dict(doc["pantry"][2]))
    third = post_import(fresh, doc, merge=True).json()
    assert third["counts"]["pantry"] == 2 and third["already_there"]["pantry"] == 2
    assert len(fresh.get("/api/pantry").json()["items"]) == 6


def test_an_item_whose_food_cannot_be_matched_is_kept_without_it(client, fresh):
    fill(client)
    doc = export_doc(client)
    doc["custom_foods"] = []  # the oats' food is no longer in the file
    answer = post_import(fresh, doc).json()
    assert answer["counts"]["pantry"] == 3
    oats = next(i for i in fresh.get("/api/pantry").json()["items"] if i["name"] == "Oats")
    assert oats["food_id"] is None and oats["packs"] == 2
    assert answer["skipped"]["by_kind"] == {"pantry": 1}
    shown_skip = answer["skipped"]["shown"][0]
    assert shown_skip["label"] == "Oats: Rolled oats" and shown_skip["reason"].startswith("kept without its food")


def test_items_are_checked_like_the_pantry_screen(client, fresh):
    fill(client)
    doc = export_doc(client)
    for field, value, said in (("place", "shed", "pantry[0]: place"), ("packs", 1000, "pantry[0]: packs"), ("pack_g", 0, "pantry[0]: pack_g"),
                               ("open_g", -1, "pantry[0]: open_g"), ("name", "  ", "pantry[0]: name"), ("best_before", "2027-02-30", "pantry[0]: best_before"),
                               ("barcode", "12ab", "pantry[0]: barcode"), ("packs", True, "pantry[0].packs"), ("user_id", 2, "pantry[0].user_id")):
        bad = json.loads(json.dumps(doc))
        bad["pantry"][0][field] = value
        r = post_import(fresh, bad, dry_run=True)
        assert r.status_code == 400 and said in r.json()["detail"], (field, r.text)
    assert fresh.get("/api/pantry").json()["items"] == []
    # text is cleaned and grams kept to 0.1 g, as POST /api/pantry does
    doc["pantry"][0].update(name="  Porridge oats ", open_g=12.345, barcode=" 05000112637922 ")
    assert post_import(fresh, doc).status_code == 200
    oats = next(i for i in fresh.get("/api/pantry").json()["items"] if i["food_name"] == "Rolled oats")
    assert (oats["name"], oats["open_g"], oats["barcode"]) == ("Porridge oats", 12.3, "05000112637922")


def test_a_full_pantry_skips_the_rest(client, fresh, monkeypatch):
    from app import data_import

    fill(client)
    doc = export_doc(client)
    monkeypatch.setattr(data_import, "MAX_PANTRY_ITEMS", 2)
    answer = post_import(fresh, doc).json()
    assert answer["counts"]["pantry"] == 2 and answer["skipped"]["by_kind"] == {"pantry": 1}
    assert "full" in answer["skipped"]["shown"][0]["reason"]


def test_an_older_file_without_a_pantry_still_imports(client, fresh):
    fill(client)
    doc = export_doc(client)
    for key in ("pantry", "pantry_links"):
        doc.pop(key)
    answer = post_import(fresh, doc).json()
    assert answer["imported"] is True and answer["counts"]["pantry"] == 0 and answer["file"]["records"]["pantry"] == 0
