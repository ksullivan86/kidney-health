"""Speed-ups that must not change an answer: the saved meals list reads its foods once, the log CSV is sent in pieces of many
rows, display rounding remembers what it rounded, and an export or a feed page shares the warnings of equal entries."""
from __future__ import annotations

import json
from decimal import ROUND_HALF_UP, Decimal

from app import log as log_module
from app import meals as meals_module
from app.nutrient_core import _half_up, round_value
from app.nutrients import NUTRIENT_KEYS
from conftest import DAY, find_food, log_food
from test_api_tokens import db


# --------------------------------------------------------------------------- rounding


def _reference(value: float, places: int) -> float:
    try:
        return float(Decimal(repr(float(value))).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))
    except Exception:
        return float(value)


def test_rounding_is_the_same_on_every_call_and_zero_keeps_its_sign():
    values = [26.95, 0.05, 0.15, 2.5, -2.5, -0.04, 0.04, 1e-320, 123456.789, 7, True, float("inf"), float("nan")]
    for _ in range(3):  # the second and third rounds come from the cache
        for v in values:
            for places in (0, 1, 2, 3):
                assert repr(_half_up(v, places)) == repr(_reference(v, places)), (v, places)
    assert repr(_half_up(-0.0, 1)) == "-0.0" and repr(_half_up(0.0, 1)) == "0.0" and repr(_half_up(-0.0, 0)) == "-0.0"
    assert repr(round_value("carbs_g", -0.0)) == "-0.0" and repr(round_value("carbs_g", 0.0)) == "0.0"
    assert repr(round_value("carbs_g", -0.04)) == "-0.0" and round_value("potassium_mg", -0.0) == 0
    assert round_value("sodium_mg", 140.5) == 141 and round_value("sodium_mg", 140.5) == 141
    assert round_value("fat_g", float("nan")) is None and round_value("fat_g", None) is None


# --------------------------------------------------------------------------- saved meals


def test_the_saved_meals_list_reads_its_foods_once_with_the_same_answer(client):
    pudding = client.post("/api/foods", json={"name": "Pudding", "serving_desc": "1 bowl", "serving_g": 150,
                                              "nutrients": {"potassium_mg": 180, "phosphorus_mg": 160, "carbs_g": 31}}).json()
    banana, cheese = find_food(client, "banana"), find_food(client, "cheese")
    for name, items in (("A", [(pudding, 1), (banana, 0.5), (pudding, 1)]), ("B", [(banana, 0.5), (cheese, 2), (pudding, 1.25)]),
                        ("C", [(cheese, 2)])):
        body = {"name": name, "items": [{"food_id": f["id"], "servings": q} for f, q in items]}
        assert client.post("/api/meals", json=body).status_code == 201
    conn = db(client)
    try:
        uid = conn.execute("SELECT user_id FROM meal_templates LIMIT 1").fetchone()[0]
        items = [{"food_id": 999999, "servings": 1}, {"food_id": 2**70, "servings": 1}, {"food_id": banana["id"], "servings": 3}]
        conn.execute("INSERT INTO meal_templates (user_id, name, items_json, created_at, updated_at) VALUES (?, 'D', ?, ?, ?)",
                     (uid, json.dumps(items), "2026-10-05T10:00:00Z", "2026-10-05T10:00:00Z"))
        conn.commit()
        rows = conn.execute("SELECT * FROM meal_templates WHERE user_id = ? ORDER BY name COLLATE NOCASE, id", (uid,)).fetchall()
        one_by_one = [meals_module.row_to_template(conn, r) for r in rows]
        reads: list[str] = []
        conn.set_trace_callback(lambda sql: reads.append(sql) if "FROM foods" in sql else None)
        together = meals_module.templates_of(conn, rows)
        conn.set_trace_callback(None)
    finally:
        conn.close()
    assert json.dumps(together) == json.dumps(one_by_one)
    assert len(reads) == 1  # one query for every meal's foods
    d = together[-1]["items"]
    assert [i["hidden"] for i in d] == [True, True, False] and d[0]["food_name"] == "Deleted food" and d[1]["food_id"] == 2**70
    answer = client.get("/api/meals").json()["meals"]
    assert [m["name"] for m in answer] == ["A", "B", "C", "D"]
    assert answer[0]["items"][0] == answer[0]["items"][2] and answer[0]["items"][0] is not answer[0]["items"][2]


# --------------------------------------------------------------------------- the log CSV


def test_the_log_csv_is_the_same_whatever_the_size_of_its_pieces(client, monkeypatch):
    empty = client.get("/api/log/export.csv").content
    assert empty.decode().splitlines() == [",".join(log_module.CSV_COLUMNS)]
    for i, query in enumerate(("banana", "cheese", "apple", "chicken", "egg")):
        log_food(client, query, servings=1 + i / 3, note="=1+1" if i == 2 else None)
    whole = client.get("/api/log/export.csv").content
    assert len(whole.decode().splitlines()) == 6 and "'=1+1" in whole.decode()
    for rows in (1, 2, 5, 6):
        monkeypatch.setattr(log_module, "CSV_CHUNK_ROWS", rows)
        assert client.get("/api/log/export.csv").content == whole
        assert client.get("/api/log/export.csv", params={"start": DAY, "end": DAY}).content == whole


# --------------------------------------------------------------------------- shared warnings of equal entries


def _row(**values):
    row = {"id": 1, "date": DAY, "meal": "lunch", "food_id": 7, "food_name": "Soup", "servings": 1.0, "grams": None, "note": None,
           "status": "eaten", "purpose": None, "client_id": None, "created_at": "x", "updated_at": "x",
           "food_flags_json": '["phosphate_additive"]', "food_kidney_notes": None}
    row.update({k: None for k in NUTRIENT_KEYS})
    row.update(values)
    return row


def test_entries_of_the_same_values_share_their_warnings_with_the_same_answer():
    rows = [_row(potassium_mg=250.0, carbs_g=40.0), _row(potassium_mg=250, carbs_g=40.0), _row(phosphorus_mg=-0.0),
            _row(phosphorus_mg=0.0), _row(phosphorus_mg=-0.0, food_flags_json="[]"), _row(sodium_mg=float("nan"))]
    cache: dict = {}
    for row in rows + rows:
        assert json.dumps(log_module.entry_fields(row, cache)) == json.dumps(log_module.entry_fields(row))
    assert len(cache) == 3  # 250 and 250.0 are one key; -0.0 is never a key
