"""``PUT /api/log/{id}`` with ``food_id``: another food in an entry's place (Ask's "change this entry", and its Undo).

The server (``app/log.py`` update_entry) and the demo's twin (``js/mock/log.js``) answer the same."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "tests" / "js" / "demo_api.mjs"
DAY = "2026-12-18"
CHICKEN = {"name": "Test orange chicken", "serving_desc": "100 g", "serving_g": 100, "nutrients": {"calories_kcal": 200, "protein_g": 12}}
SAUCE = {"name": "Test orange sauce", "serving_desc": "100 g", "serving_g": 100, "nutrients": {"calories_kcal": 150, "protein_g": 1}}
BAR = {"name": "Test bar", "serving_desc": "1 bar", "serving_g": 40, "nutrients": {"calories_kcal": 180}}


def _setup() -> list[dict[str, Any]]:
    return [{"method": "POST", "path": "/api/foods", "body": CHICKEN}, {"method": "POST", "path": "/api/foods", "body": SAUCE},
            {"method": "POST", "path": "/api/log", "body": {"date": DAY, "meal": "dinner", "food_id": {"$ref": [0, "id"]}, "grams": 250}}]


def _demo(requests: list[dict[str, Any]]) -> list[dict[str, Any]]:
    assert shutil.which("node"), "Node.js 22 is needed to run the demo API (CLAUDE.md, Parity)"
    done = subprocess.run(["node", str(RUNNER)], input=json.dumps(requests), capture_output=True, text=True, timeout=180, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _seen(entry: dict[str, Any]) -> dict[str, Any]:
    return {"food_name": entry["food_name"], "grams": entry["grams"], "servings": entry["servings"],
            "kcal": entry["nutrients"]["calories_kcal"], "left_g": entry["left_g"]}


def test_another_food_keeps_the_weight_and_undo_puts_it_back(client) -> None:
    chicken = client.post("/api/foods", json=CHICKEN).json()
    sauce = client.post("/api/foods", json=SAUCE).json()
    e = client.post("/api/log", json={"date": DAY, "meal": "dinner", "food_id": chicken["id"], "grams": 250}).json()
    swapped = client.put(f"/api/log/{e['id']}", json={"food_id": sauce["id"]})
    assert swapped.status_code == 200, swapped.text
    got = swapped.json()
    assert got["food_id"] == sauce["id"] and _seen(got) == {"food_name": "Test orange sauce", "grams": 250, "servings": 2.5,
                                                            "kcal": 375, "left_g": None}
    back = client.put(f"/api/log/{e['id']}", json={"food_id": chicken["id"], "grams": 250}).json()
    assert back["food_id"] == chicken["id"] and back["nutrients"] == e["nutrients"]


def test_a_food_with_no_weight_keeps_the_servings(client) -> None:
    chicken = client.post("/api/foods", json=CHICKEN).json()
    bar = client.post("/api/foods", json={**BAR, "serving_desc": "1 bar"}).json()
    e = client.post("/api/log", json={"date": DAY, "meal": "snack", "food_id": chicken["id"], "servings": 2}).json()
    got = client.put(f"/api/log/{e['id']}", json={"food_id": bar["id"]}).json()
    assert got["servings"] == 2 and got["grams"] is None and got["nutrients"]["calories_kcal"] == 360


def test_the_demo_answers_the_same(client) -> None:
    chicken = client.post("/api/foods", json=CHICKEN).json()
    sauce = client.post("/api/foods", json=SAUCE).json()
    e = client.post("/api/log", json={"date": DAY, "meal": "dinner", "food_id": chicken["id"], "grams": 250}).json()
    real = [client.put(f"/api/log/{e['id']}", json={"food_id": sauce["id"]}),
            client.put(f"/api/log/{e['id']}", json={"food_id": 999999}),
            client.put(f"/api/log/{e['id']}", json={"food_id": chicken["id"], "grams": 100})]
    first = _demo(_setup())
    entry_id = first[2]["body"]["id"]
    demo = _demo(_setup() + [
        {"method": "PUT", "path": f"/api/log/{entry_id}", "body": {"food_id": {"$ref": [1, "id"]}}},
        {"method": "PUT", "path": f"/api/log/{entry_id}", "body": {"food_id": 999999}},
        {"method": "PUT", "path": f"/api/log/{entry_id}", "body": {"food_id": {"$ref": [0, "id"]}, "grams": 100}},
    ])[3:]
    assert [d["ok"] for d in demo] == [r.status_code == 200 for r in real] == [True, False, True]
    assert demo[1]["status"] == real[1].status_code == 404
    for d, r in ((demo[0], real[0]), (demo[2], real[2])):
        assert _seen(d["body"]) == _seen(r.json())
