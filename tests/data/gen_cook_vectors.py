#!/usr/bin/env python3
"""Generate tests/data/cook_vectors.json: parity vectors for the browser twin of Cook together (design note 57).

    python3 tests/data/gen_cook_vectors.py           # rewrite the file
    python3 tests/data/gen_cook_vectors.py --check   # exit 1 when the committed file is stale

Produced by the server's own routes, ``app/cooks.py``, and replayed by ``node tests/js/run_vectors.mjs`` against the demo API
``app/static/js/mock/cooks.js``. ``script`` is one list of requests, run in order against a fresh server (here) and a fresh demo
(there), with the answers the server gave. The markers are the pantry's (``tests/data/gen_pantry_vectors.py``), as in
``gen_batch_vectors.py``.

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
OUT = Path(__file__).resolve().parent / "cook_vectors.json"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import gen_pantry_vectors as shared  # noqa: E402

POST, PUT, GET, DELETE = "POST", "PUT", "GET", "DELETE"
C = "/api/cooks"


def script() -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []

    def add(name: str, method: str, path: str, *body: Any, **extra: Any) -> None:
        step: dict[str, Any] = {"name": name, "method": method, "path": path, **extra}
        if body:
            step["body"] = body[0]
        steps.append(step)

    def make_food(k: int, name: str, nutrients: dict[str, float]) -> None:
        add(f"make food {k}", POST, "/api/foods", {"name": name, "category": "other", "serving_desc": "100 g", "serving_g": 100, "nutrients": nutrients}, food=k)

    make_food(1, "Onion (pot vectors)", {"calories_kcal": 40, "potassium_mg": 146})
    make_food(2, "Beef (pot vectors)", {"calories_kcal": 250, "protein_g": 26})
    make_food(3, "Broth (pot vectors)", {"calories_kcal": 5, "sodium_mg": 300})
    f1, f2, f3 = "{{food:1}}", "{{food:2}}", "{{food:3}}"
    add("no pots", GET, C)
    add("an empty pot", POST, C, {"name": "  Stew "})
    add("a recipe that is not there", POST, C, {"name": "Stew", "meal_id": 999999})
    add("a recipe", POST, "/api/meals", {"name": "Broth and onion", "items": [{"food_id": f3, "servings": 2}, {"food_id": f1, "servings": 1.5}]})
    add("a pot of it, nothing in yet", POST, C, {"name": "Soup", "meal_id": 1})
    add("the onion is in", PUT, f"{C}/2/items/2", {"servings": 1.6, "adding": True})
    add("onion goes in", POST, f"{C}/1/items", {"food_id": f1, "servings": 2})
    add("beef goes in", POST, f"{C}/1/items", {"food_id": f2, "servings": 4.5})
    add("more onion", POST, f"{C}/1/items", {"food_id": f1, "servings": 0.5})
    add("broth goes in", POST, f"{C}/1/items", {"food_id": f3, "servings": 6})
    add("the beef weighed less", PUT, f"{C}/1/items/2", {"servings": 4.2})
    add("the beef is in already", PUT, f"{C}/1/items/2", {"servings": 4, "adding": True})
    add("the broth comes off", DELETE, f"{C}/1/items/4")
    add("it is gone", DELETE, f"{C}/1/items/4")
    add("broth again, with a new id", POST, f"{C}/1/items", {"food_id": f3, "servings": 5})
    add("one pot", GET, f"{C}/1")
    add("all pots", GET, C)
    add("a food that is not there", POST, f"{C}/1/items", {"food_id": 999999, "servings": 1})
    add("a pot that is not there", GET, f"{C}/99")
    add("an item that is not there", PUT, f"{C}/1/items/99", {"servings": 1})
    add("a pot with its own list", POST, C, {"name": "Salad", "items": [{"food_id": f1, "servings": 0.5}, {"food_id": f2, "servings": 1}]})
    add("a list with a food that is not there", POST, C, {"name": "Salad", "items": [{"food_id": 999999, "servings": 1}]})
    add("remove the salad", DELETE, f"{C}/3")
    for name, body in [("a bad list", {"name": "x", "items": [{"food_id": f1}]}), ("no name", {}), ("a name too long", {"name": "x" * 121}), ("a bad recipe id", {"name": "x", "meal_id": 0}), ("an extra field", {"name": "x", "x": 1})]:
        add(f"POST: {name}", POST, C, body)
    for name, body in [("no food", {"servings": 1}), ("0 servings", {"food_id": f1, "servings": 0}), ("too many servings", {"food_id": f1, "servings": 1001}),
                       ("an extra field", {"food_id": f1, "servings": 1, "by": 1})]:
        add(f"item: {name}", POST, f"{C}/1/items", body)
    for name, body in [("no servings", {"adding": True}), ("adding is not yes or no", {"servings": 1, "adding": "maybe"}), ("an extra field", {"servings": 1, "food_id": f1})]:
        add(f"change: {name}", PUT, f"{C}/1/items/1", body)
    for name, body in [("no weight", {}), ("0 g", {"total_g": 0}), ("too heavy", {"total_g": 50001}), ("an extra field", {"total_g": 1, "name": "x"})]:
        add(f"finish: {name}", POST, f"{C}/1/finish", body)
    add("a second pot, still empty", POST, C, {"name": "Rice"})
    add("nothing in it", POST, f"{C}/4/finish", {"total_g": 100})
    add("remove it", DELETE, f"{C}/4")
    add("it stays removed", DELETE, f"{C}/4")
    add("finish the soup, without the broth nobody added", POST, f"{C}/2/finish", {"total_g": 400})
    add("finish the stew", POST, f"{C}/1/finish", {"total_g": 1234.56})
    add("the pot is gone", GET, C)
    add("it is a batch", GET, "/api/batches")
    phone = "0f8fad5b-d9cb-469f-a165-70867728950e"
    add("a row of the iPhone app", POST, C, {"name": "From a phone", "client_id": phone.upper()})
    add("the same row again is refused", POST, C, {"name": "From a phone", "client_id": phone})
    add("a client_id that is none", POST, C, {"name": "From a phone", "client_id": "x"})
    add("remove it", DELETE, f"{C}/5")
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
    """The whole document (also what ``tests/test_cook_vectors.py`` compares the committed file with)."""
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
            print(f"{OUT} is stale: run python3 tests/data/gen_cook_vectors.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
