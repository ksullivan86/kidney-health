#!/usr/bin/env python3
"""Generate tests/data/prep_vectors.json: parity vectors for the browser twin of Meal prep (design note 56).

    python3 tests/data/gen_prep_vectors.py           # rewrite the file
    python3 tests/data/gen_prep_vectors.py --check   # exit 1 when the committed file is stale

Produced by the server's own routes, ``app/preps.py``, and replayed by ``node tests/js/run_vectors.mjs`` against the demo API
``app/static/js/mock/preps.js``. ``script`` is one list of requests, run in order against a fresh server (here) and a fresh demo
(there), with the answers the server gave. The markers are the pantry's (``tests/data/gen_pantry_vectors.py``), as in
``gen_batch_vectors.py``; ``client_id`` and ``group_id`` are ``<id>``, because each side makes its own, and ``made_at`` is ``<ts>``.

Needs the app's dependencies (it starts the app against a temporary database).
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "prep_vectors.json"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import gen_pantry_vectors as shared  # noqa: E402

POST, PUT, GET, DELETE = "POST", "PUT", "GET", "DELETE"
C = "/api/preps"
DAY, NEXT = "2026-12-13", "2026-12-14"


def script() -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []

    def add(name: str, method: str, path: str, *body: Any, **extra: Any) -> None:
        step: dict[str, Any] = {"name": name, "method": method, "path": path, **extra}
        if body:
            step["body"] = body[0]
        steps.append(step)

    def make_food(k: int, name: str, grams: float, nutrients: dict[str, float]) -> None:
        add(f"make food {k}", POST, "/api/foods", {"name": name, "category": "other", "serving_desc": f"1 serving ({grams:g} g)",
                                                  "serving_g": grams, "nutrients": nutrients}, food=k)

    make_food(1, "Oats (prep vectors)", 40, {"calories_kcal": 150, "protein_g": 5, "potassium_mg": 140})
    make_food(2, "Powder (prep vectors)", 30, {"calories_kcal": 120, "protein_g": 24})
    make_food(3, "Milk (prep vectors)", 240, {"calories_kcal": 30, "protein_g": 1, "sodium_mg": 170})
    f1, f2, f3 = "{{food:1}}", "{{food:2}}", "{{food:3}}"
    oats = [{"food_id": f1, "servings": 1.25}, {"food_id": f2, "servings": 1, "later": False}, {"food_id": f3, "servings": 0.5, "later": True}]
    one = [{"food_id": f1, "servings": 1}]
    add("no preps", GET, C)
    add("three jars, not made yet", POST, C, {"name": "  Overnight oats ", "items": oats, "containers": 3, "prep_on": DAY, "meal_id": 999})
    add("not prepped yet", POST, f"{C}/1/eat", {"date": DAY, "meal": "breakfast"})
    add("one a day for two days", POST, f"{C}/1/plan", {"dates": [NEXT, DAY, DAY], "meal": "breakfast"})
    add("one more than is free", POST, f"{C}/1/plan", {"dates": ["2026-12-15", "2026-12-16"], "meal": "breakfast"})
    add("made", PUT, f"{C}/1", {"name": "Overnight oats", "items": oats, "containers": 3, "made": True, "best_before": "2026-12-18", "gone": 0})
    add("eat the planned one", POST, f"{C}/1/eat", {"date": DAY, "meal": "breakfast"})
    add("the day holds it once", GET, f"/api/log?date={DAY}")
    add("eat the next one, with more milk", POST, f"{C}/1/eat", {"date": NEXT, "meal": "breakfast", "amounts": [1.25, None, 0.75]})
    add("the next day holds what was in it", GET, f"/api/log?date={NEXT}")
    add("eat the last one unplanned", POST, f"{C}/1/eat", {"date": NEXT, "meal": "snack"})
    add("none left", POST, f"{C}/1/eat", {"date": NEXT, "meal": "dinner"})
    add("none free", POST, f"{C}/1/plan", {"dates": [DAY], "meal": "dinner"})
    add("more jars, one thrown out", PUT, f"{C}/1", {"name": "Oats", "items": oats, "containers": 6, "gone": 1, "made": True, "place": "freezer", "meal": "snack"})
    add("a prep of one food", POST, C, {"name": "Rice", "items": one, "containers": 2, "made": True, "place": "cupboard", "meal": "dinner"})
    add("its entry says where it came from", POST, f"{C}/2/eat", {"date": DAY, "meal": "dinner"})
    add("too few amounts", POST, f"{C}/1/eat", {"date": DAY, "meal": "lunch", "amounts": [1]})
    add("every amount left out", POST, f"{C}/1/eat", {"date": DAY, "meal": "lunch", "amounts": [0, None, 0]})
    add("the list, newest first", GET, C)
    add("change a prep that is not there", PUT, f"{C}/99", {"name": "x", "items": one, "containers": 1})
    add("plan a prep that is not there", POST, f"{C}/99/plan", {"dates": [DAY], "meal": "dinner"})
    add("eat from a prep that is not there", POST, f"{C}/99/eat", {"date": DAY, "meal": "dinner"})
    add("a food that is not there", POST, C, {"name": "x", "items": [{"food_id": 999999, "servings": 1}], "containers": 1})
    good = {"name": "x", "items": one, "containers": 1}
    bad: list[tuple[str, Any]] = [
        ("no name", {"items": one, "containers": 1}), ("a name too long", {**good, "name": "x" * 121}), ("no items", {"name": "x", "containers": 1}),
        ("an empty list", {**good, "items": []}), ("0 servings", {**good, "items": [{"food_id": f1, "servings": 0}]}),
        ("later is not yes or no", {**good, "items": [{"food_id": f1, "servings": 1, "later": "maybe"}]}),
        ("an item with an extra field", {**good, "items": [{"food_id": f1, "servings": 1, "x": 1}]}),
        ("no containers", {"name": "x", "items": one}), ("0 containers", {**good, "containers": 0}), ("61 containers", {**good, "containers": 61}),
        ("half a container", {**good, "containers": 1.5}), ("an unknown meal", {**good, "meal": "tea"}), ("an unknown place", {**good, "place": "shelf"}),
        ("a date not on the calendar", {**good, "prep_on": "2026-02-30"}), ("made is not yes or no", {**good, "made": "maybe"}),
        ("gone is for a change", {**good, "gone": 1}), ("nothing", {}),
    ]
    for name, body in bad:
        add(f"POST: {name}", POST, C, body)
    add("PUT: a meal id", PUT, f"{C}/1", {**good, "meal_id": 1})
    add("PUT: gone below 0", PUT, f"{C}/1", {**good, "gone": -1})
    for name, body in [("no dates", {"meal": "lunch"}), ("an empty list", {"dates": [], "meal": "lunch"}), ("a bad date", {"dates": ["soon"], "meal": "lunch"}),
                       ("too many dates", {"dates": [DAY] * 32, "meal": "lunch"}), ("no meal", {"dates": [DAY]}), ("an extra field", {"dates": [DAY], "meal": "lunch", "x": 1})]:
        add(f"plan: {name}", POST, f"{C}/1/plan", body)
    for name, body in [("no date", {"meal": "lunch"}), ("an unknown meal", {"date": DAY, "meal": "tea"}), ("amounts not a list", {"date": DAY, "meal": "lunch", "amounts": 1}),
                       ("an amount below 0", {"date": DAY, "meal": "lunch", "amounts": [-1, 1, 1]}), ("an extra field", {"date": DAY, "meal": "lunch", "x": 1})]:
        add(f"eat: {name}", POST, f"{C}/1/eat", body)
    phone = "0f8fad5b-d9cb-469f-a165-70867728950e"
    add("a row of the iPhone app", POST, C, {"name": "From a phone", "items": one, "containers": 1, "client_id": phone.upper()})
    add("the same row again is refused", POST, C, {"name": "From a phone", "items": one, "containers": 1, "client_id": phone})
    add("a client_id that is none", POST, C, {"name": "From a phone", "items": one, "containers": 1, "client_id": "x"})
    add("remove it", DELETE, f"{C}/3")
    add("remove the rice", DELETE, f"{C}/2")
    add("remove it again", DELETE, f"{C}/2")
    add("what was logged from it stays", GET, f"/api/log?date={DAY}")
    add("the list at the end", GET, C)
    return steps


_MASK = {"client_id": "<id>", "group_id": "<id>", "made_at": "<ts>"}


def masked(value: Any) -> Any:
    """Ids each side makes its own way, and when a prep was made."""
    if isinstance(value, list):
        return [masked(v) for v in value]
    if isinstance(value, dict):
        return {k: (_MASK[k] if k in _MASK and isinstance(v, str) else masked(v)) for k, v in value.items()}
    return value


def build() -> dict[str, Any]:
    """The whole document (also what ``tests/test_prep_vectors.py`` compares the committed file with)."""
    from starlette.testclient import TestClient as BareClient

    from app.main import create_app
    from conftest import ADMIN_PASSWORD, ADMIN_USERNAME, CSRF_HEADERS, FIXTURE_FOODS, make_settings

    steps = script()
    with tempfile.TemporaryDirectory() as tmp:
        foods = Path(tmp) / "foods.json"
        foods.write_text(json.dumps(FIXTURE_FOODS), encoding="utf-8")
        with BareClient(create_app(make_settings(Path(tmp), foods)), base_url="http://localhost", headers=dict(CSRF_HEADERS)) as client:
            r = client.post("/api/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD})
            assert r.status_code == 200, r.text
            answers = masked(shared.run_script(client, steps))
    doc = {
        "script": [{**step, "answer": answer} for step, answer in zip(steps, answers)],
    }
    return json.loads(json.dumps(doc))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when the committed file is stale")
    args = parser.parse_args()
    text = json.dumps(build(), indent=1, ensure_ascii=False, sort_keys=False) + "\n"
    if args.check:
        if not OUT.exists() or json.loads(OUT.read_text(encoding="utf-8")) != json.loads(text):
            print(f"{OUT} is stale: run python3 tests/data/gen_prep_vectors.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
