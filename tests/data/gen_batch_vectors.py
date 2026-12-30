#!/usr/bin/env python3
"""Generate tests/data/batch_vectors.json: parity vectors for the browser twin of Cook a batch (design note 43).

    python3 tests/data/gen_batch_vectors.py           # rewrite the file
    python3 tests/data/gen_batch_vectors.py --check   # exit 1 when the committed file is stale

Produced by the server's own code, ``app/batches.py``, and replayed by ``node tests/js/run_vectors.mjs`` against
``app/static/js/engine/batch.js`` and the demo API ``app/static/js/mock/batches.js``:

* ``share_cases`` and ``left_cases``: :func:`app.batches.share` and :func:`app.batches.left_after`;
* ``script``: one list of requests, run in order against a fresh server (here) and a fresh demo (there), with the answers the
  server gave, every refusal and its exact text. The markers are the pantry's (``tests/data/gen_pantry_vectors.py``): a step with
  ``"food": k`` makes the k-th food, ``"{{food:k}}"`` is its id, and times are ``<ts>``. A log entry's ``client_id`` is ``<id>``
  (each side makes its own).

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
OUT = Path(__file__).resolve().parent / "batch_vectors.json"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import batches as B  # noqa: E402
import gen_pantry_vectors as shared  # noqa: E402

POST, PUT, GET, DELETE = "POST", "PUT", "GET", "DELETE"
C = "/api/batches"
DAY = "2026-12-13"


def share_cases() -> list[dict[str, Any]]:
    cases = [(5, 400, 2000), (4, 400, 2000), (3, 0.05, 0.1), (2, 333.33, 1000), (0.333, 250.25, 1875.5), (1, 0.1, 50000), (1000, 50000, 50000),
             (1.5, 123.45, 4567.8), (0.001, 0.14, 0.15), (7, 99.95, 100)]
    return [{"servings": s, "grams": g, "total_g": t, "share": B.share(s, g, t)} for s, g, t in cases]


def left_cases() -> list[dict[str, Any]]:
    cases = [(100, 30.04), (10, 25), (2000, 400), (0.1, 0.05), (0, 5), (1875.5, 250.25), (50000, 50000), (12.3, 12.25)]
    return [{"left_g": left, "grams": g, "left": B.left_after(left, g)} for left, g in cases]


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

    make_food(1, "Chicken (batch vectors)", 100, {"calories_kcal": 200, "protein_g": 30, "potassium_mg": 250, "sodium_mg": 70})
    make_food(2, "Carrot (batch vectors)", 50, {"calories_kcal": 20, "protein_g": 0.5})
    make_food(3, "Stock (batch vectors)", 240, {"calories_kcal": 12, "protein_g": 1.3, "sodium_mg": 860, "potassium_mg": 45})
    f1, f2, f3 = "{{food:1}}", "{{food:2}}", "{{food:3}}"
    soup = [{"food_id": f1, "servings": 5}, {"food_id": f2, "servings": 4}, {"food_id": f3, "servings": 3.5}]
    add("no batches", GET, C)
    add("a pot of soup", POST, C, {"name": "  Chicken soup  ", "items": soup, "total_g": 2540.04})
    add("a second pot, numbers as text", POST, C, {"name": "Stew", "items": [{"food_id": f1, "servings": "2.5"}], "total_g": "900", "meal_id": 999})
    add("the list, newest first", GET, C)
    add("a bowl for dinner", POST, f"{C}/1/serve", {"grams": 400, "date": DAY, "meal": "dinner"})
    add("a planned bowl, an odd weight", POST, f"{C}/1/serve", {"grams": 333.33, "date": DAY, "meal": "lunch", "status": "planned"})
    add("the day holds both bowls", GET, f"/api/log?date={DAY}")
    add("it cooked down", PUT, f"{C}/1", {"name": "Chicken soup (cooked)", "total_g": 2100, "left_g": 1500.06})
    add("a bowl after that", POST, f"{C}/1/serve", {"grams": 1499.96, "date": DAY, "meal": "snack"})
    add("more than is left empties it", POST, f"{C}/1/serve", {"grams": 300, "date": DAY, "meal": "snack"})
    add("more than the whole pot", POST, f"{C}/1/serve", {"grams": 2100.1, "date": DAY, "meal": "snack"})
    add("more left than the whole pot", PUT, f"{C}/1", {"name": "x", "total_g": 100, "left_g": 100.1})
    add("change a batch that is not there", PUT, f"{C}/99", {"name": "x", "total_g": 1, "left_g": 0})
    add("a bad body on a batch that is not there", PUT, f"{C}/99", {"name": ""})
    add("a bowl from a batch that is not there", POST, f"{C}/99/serve", {"grams": 100, "date": DAY, "meal": "dinner"})
    add("a food that is not there", POST, C, {"name": "Soup", "items": [{"food_id": 999999, "servings": 1}], "total_g": 100})
    one = [{"food_id": f1, "servings": 1}]
    bad: list[tuple[str, Any]] = [
        ("no name", {"items": one, "total_g": 100}), ("an empty name", {"name": "   ", "items": one, "total_g": 100}),
        ("a name too long", {"name": "x" * 121, "items": one, "total_g": 100}), ("no items", {"name": "x", "total_g": 100}),
        ("an empty list", {"name": "x", "items": [], "total_g": 100}), ("items not a list", {"name": "x", "items": 5, "total_g": 100}),
        ("0 servings", {"name": "x", "items": [{"food_id": f1, "servings": 0}], "total_g": 100}),
        ("too many servings", {"name": "x", "items": [{"food_id": f1, "servings": 1001}], "total_g": 100}),
        ("an item with an extra field", {"name": "x", "items": [{"food_id": f1, "servings": 1, "x": 1}], "total_g": 100}),
        ("no weight", {"name": "x", "items": one}), ("a weight of 0", {"name": "x", "items": one, "total_g": 0}),
        ("a weight under a tenth", {"name": "x", "items": one, "total_g": 0.04}), ("too heavy", {"name": "x", "items": one, "total_g": 50001}),
        ("a weight not a number", {"name": "x", "items": one, "total_g": "lots"}), ("a null weight", {"name": "x", "items": one, "total_g": None}),
        ("a meal id of 0", {"name": "x", "items": one, "total_g": 100, "meal_id": 0}),
        ("an unknown field", {"name": "x", "items": one, "total_g": 100, "user_id": 2}), ("nothing", {}), ("a list", [{"name": "x"}]),
    ]
    for name, body in bad:
        add(f"POST: {name}", POST, C, body)
    add("POST with no body", POST, C)
    for name, body in [
        ("no grams", {"date": DAY, "meal": "dinner"}), ("0 grams", {"grams": 0, "date": DAY, "meal": "dinner"}),
        ("too many grams", {"grams": 50001, "date": DAY, "meal": "dinner"}), ("no date", {"grams": 100, "meal": "dinner"}),
        ("a date not on the calendar", {"grams": 100, "date": "2026-02-30", "meal": "dinner"}),
        ("an unknown meal", {"grams": 100, "date": DAY, "meal": "tea"}), ("no meal", {"grams": 100, "date": DAY}),
        ("an unknown status", {"grams": 100, "date": DAY, "meal": "dinner", "status": "maybe"}),
        ("an extra field", {"grams": 100, "date": DAY, "meal": "dinner", "x": 1}),
    ]:
        add(f"serve: {name}", POST, f"{C}/2/serve", body)
    for name, body in [("no left", {"name": "x", "total_g": 100}), ("left below 0", {"name": "x", "total_g": 100, "left_g": -1}),
                       ("an extra field", {"name": "x", "total_g": 100, "left_g": 1, "items": []})]:
        add(f"PUT: {name}", PUT, f"{C}/2", body)
    add("nothing was changed by the refusals", GET, C)
    phone = "0f8fad5b-d9cb-469f-a165-70867728950e"
    add("a row of the iPhone app", POST, C, {"name": "From a phone", "items": [{"food_id": f1, "servings": 1}], "total_g": 100, "client_id": phone.upper()})
    add("the same row again is refused", POST, C, {"name": "From a phone", "items": [{"food_id": f1, "servings": 1}], "total_g": 100, "client_id": phone})
    add("a client_id that is none", POST, C, {"name": "From a phone", "items": [{"food_id": f1, "servings": 1}], "total_g": 100, "client_id": "x"})
    add("remove it", DELETE, f"{C}/3")
    add("remove the stew", DELETE, f"{C}/2")
    add("remove it again", DELETE, f"{C}/2")
    add("the list at the end", GET, C)
    return steps


def masked(value: Any) -> Any:
    """Ids each side makes its own way: a log entry's ``client_id``."""
    if isinstance(value, list):
        return [masked(v) for v in value]
    if isinstance(value, dict):
        return {k: ("<id>" if k == "client_id" and isinstance(v, str) else masked(v)) for k, v in value.items()}
    return value


def build() -> dict[str, Any]:
    """The whole document (also what ``tests/test_batch_vectors.py`` compares the committed file with)."""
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
        "limits": {"max_batches": B.MAX_BATCHES, "max_grams": B.MAX_GRAMS, "min_grams": B.MIN_GRAMS, "max_items": B.MAX_ITEMS,
                   "name_max": B.NAME_MAX},
        "share_cases": share_cases(),
        "left_cases": left_cases(),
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
            print(f"{OUT} is stale: run python3 tests/data/gen_batch_vectors.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
