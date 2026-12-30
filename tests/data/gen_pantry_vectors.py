#!/usr/bin/env python3
"""Generate tests/data/pantry_vectors.json: parity vectors for the browser twin of the pantry (design note 41).

    python3 tests/data/gen_pantry_vectors.py           # rewrite the file
    python3 tests/data/gen_pantry_vectors.py --check   # exit 1 when the committed file is stale

Produced by the server's own code, ``app/pantry.py``, and replayed by ``node tests/js/run_vectors.mjs`` against
``app/static/js/engine/pantry.js`` and the demo API ``app/static/js/mock/pantry.js``:

* ``on_hand_cases`` and ``take_cases``: :func:`app.pantry.on_hand` and :func:`app.pantry.take`;
* ``script``: one list of requests, run in order against a fresh server (here) and a fresh demo (there), with the answers the
  server gave, every refusal and its exact text. A step with ``"food": k`` makes the k-th food (only whether it worked is compared);
  ``"{{food:k}}"`` in a body or path is that food's id, and a food id in an answer is written back as the marker, because the
  server and the demo number foods differently. ``created_at`` and ``updated_at`` are ``<ts>``.

Needs the app's dependencies (it starts the app against a temporary database).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "pantry_vectors.json"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from app import pantry as P  # noqa: E402

FOOD = re.compile(r"\{\{food:(\d+)\}\}")
POST, PUT, GET, DELETE = "POST", "PUT", "GET", "DELETE"
C = "/api/pantry"
# A grey 16 × 16 JPEG.
JPEG = (
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDACgcHiMeGSgjISMtKygwPGRBPDc3PHtYXUlkkYCZlo+AjIqgtObDoKrarYqMyP/L2u71////m8H////6/+b9//j/"
    "wAALCAAQABABAREA/8QAFQABAQAAAAAAAAAAAAAAAAAAAAL/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oACAEBAAA/AJAf/9k="
)


def on_hand_cases() -> list[dict[str, Any]]:
    cases = [(0, None, None), (0, None, 12.34), (2, None, 5), (2, 500, None), (3, 33.33, 0.05), (1, 0.15, 0.25), (999, 100000, 100000),
             (0, 250, 0), (1, 1e-9, None), (4, 12.25, 7.75)]
    return [{"packs": p, "pack_g": s, "open_g": o, "on_hand_g": P.on_hand(p, s, o)} for p, s, o in cases]


def take_cases() -> list[dict[str, Any]]:
    def it(i: int, packs: int = 0, pack_g: float | None = None, open_g: float | None = None, best: str | None = None) -> dict[str, Any]:
        return {"id": i, "packs": packs, "pack_g": pack_g, "open_g": open_g, "best_before": best}

    sets: list[tuple[str, list[dict[str, Any]], float]] = [
        ("nothing to take from", [], 40),
        ("from the open pack", [it(1, 0, None, 100)], 40),
        ("the open pack runs out exactly", [it(1, 0, None, 40)], 40),
        ("opens a pack of known size", [it(1, 2, 500, 10)], 40),
        ("opens several packs", [it(1, 3, 33.3, 0.1)], 66.7),
        ("an unopened pack of unknown size", [it(1, 2, None, None)], 40),
        ("unknown size after the open pack runs out", [it(1, 2, None, 15)], 40),
        ("short when everything runs out", [it(1, 1, 20, 5)], 40),
        ("an open pack first, then the soonest date", [it(1, 1, 500, None, "2027-06-01"), it(2, 1, 500, None, "2027-01-01"),
                                                       it(3, 0, None, 30, "2027-12-01")], 40),
        ("no date comes last", [it(1, 1, 100), it(2, 1, 100, None, "2030-01-01")], 150),
        ("the oldest item when dates are equal", [it(5, 1, 100, None, "2027-01-01"), it(2, 1, 100, None, "2027-01-01")], 50),
        ("an empty open pack counts as not open", [it(1, 0, None, 0), it(2, 0, None, 10)], 5),
        ("an empty open pack with a pack behind it", [it(1, 1, 50, 0)], 20),
        ("half a tenth rounds up", [it(1, 0, None, 10.05)], 10.05),
        ("small amounts", [it(1, 0, None, 0.3)], 0.04),
        ("big amounts", [it(1, 999, 100000, 100000)], 100000),
    ]
    return [{"name": name, "items": items, "grams": grams, "result": P.take(items, grams)} for name, items, grams in sets]


def script() -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []

    def add(name: str, method: str, path: str, *body: Any, **extra: Any) -> None:
        step: dict[str, Any] = {"name": name, "method": method, "path": path, **extra}
        if body:
            step["body"] = body[0]
        steps.append(step)

    def make_food(k: int, name: str, grams: float) -> None:
        add(f"make food {k}", POST, "/api/foods", {"name": name, "category": "other", "serving_desc": f"1 serving ({grams:g} g)",
                                                  "serving_g": grams, "nutrients": {"calories_kcal": 100}}, food=k)

    make_food(1, "Rolled oats (pantry vectors)", 40)
    make_food(2, "Milk (pantry vectors)", 250)
    make_food(3, "Honey (pantry vectors)", 21)
    f1, f2, f3 = "{{food:1}}", "{{food:2}}", "{{food:3}}"
    add("an empty pantry", GET, C)
    add("oats with a food, packs and an open bag", POST, C, {"name": "  Oats  ", "food_id": f1, "packs": 2, "pack_g": 500,
                                                             "open_g": 320.04, "tare_g": 35, "best_before": "2027-03-01",
                                                             "barcode": " 05000112637922 "})
    add("milk in the fridge, size unknown", POST, C, {"name": "Milk", "food_id": f2, "place": "fridge", "packs": 1})
    add("frozen berries, nothing else", POST, C, {"name": "berries", "place": "freezer"})
    add("another bag of oats, sooner date", POST, C, {"name": "Oats (old)", "food_id": f1, "packs": 1, "pack_g": 500,
                                                      "best_before": "2027-01-01"})
    add("numbers as text", POST, C, {"name": "Honey", "food_id": f3, "packs": "1", "pack_g": "340.55", "open_g": None})
    add("the list, by place and name", GET, C)
    add("change the milk", PUT, f"{C}/2", {"name": "Milk", "food_id": f2, "place": "fridge", "packs": 0, "open_g": 900})
    add("change an item that is not there", PUT, f"{C}/99", {"name": "x"})
    add("a bad body on an item that is not there", PUT, f"{C}/99", {"name": ""})
    add("use oats, milk, honey and a food with no item", POST, f"{C}/use",
        {"items": [{"food_id": f1, "grams": 340}, {"food_id": f2, "grams": 1000}, {"food_id": f3, "grams": 400.04},
                   {"food_id": 999999, "grams": 5}, {"food_id": f1, "grams": 0.25}]})
    add("the list after using", GET, C)
    add("a pack of unknown size is not counted", POST, C, {"name": "Milk (new)", "food_id": f2, "place": "fridge", "packs": 1})
    add("use milk from a pack of unknown size", POST, f"{C}/use", {"items": [{"food_id": f2, "grams": 50}]})
    # Amounts in millilitres or pieces (schema step 44): kept as typed, never taken out by weight.
    add("milk counted in millilitres", POST, C, {"name": "Milk (carton)", "food_id": f2, "place": "fridge", "unit": "ml", "packs": 2,
                                                 "pack_g": 1000, "open_g": 450.04})
    add("eggs counted in pieces", POST, C, {"name": "Eggs", "unit": "pcs", "packs": 1, "pack_g": 12, "open_g": 5})
    add("use milk: the millilitres are left as they are", POST, f"{C}/use", {"items": [{"food_id": f2, "grams": 100}]})
    add("a unit that is not known", POST, C, {"name": "x", "unit": "cups"})
    # What a log entry took (schema step 66): once, from one item when named, and right again when the entry changes or goes.
    e1, e2 = "0f8fad5b-d9cb-469f-a165-70867728950e", "7c9e6679-7425-40de-944b-e07fc1f90ae7"
    add("honey to weigh", POST, C, {"name": "Honey jar", "food_id": f3, "packs": 1, "pack_g": 340, "open_g": 100, "tare_g": 210})
    add("a second jar", POST, C, {"name": "Honey jar 2", "food_id": f3, "packs": 0, "pack_g": 340, "open_g": 50})
    add("log honey", POST, "/api/log", {"date": "2026-12-20", "meal": "snack", "food_id": f3, "grams": 30, "client_id": e1}, hide=True, entry=1)
    for name in ("take it out for that entry", "sent again it is taken once"):
        add(name, POST, f"{C}/use", {"items": [{"food_id": f3, "grams": 30, "item_id": "{{item:Honey jar 2}}"}], "entry": f" {e1.upper()} "})
    add("the jars", GET, C)
    add("the entry is more now", PUT, "/api/log/{{entry:1}}", {"grams": 45}, hide=True)
    add("so more is out", GET, C)
    add("only the note changes", PUT, "/api/log/{{entry:1}}", {"note": "tea"}, hide=True)
    add("the entry is another food", PUT, "/api/log/{{entry:1}}", {"food_id": f1, "grams": 10}, hide=True)
    add("the honey is back", GET, C)
    add("log honey again", POST, "/api/log", {"date": "2026-12-20", "meal": "snack", "food_id": f3, "grams": 400, "client_id": e2}, hide=True, entry=2)
    add("more than one open jar", POST, f"{C}/use", {"items": [{"food_id": f3, "grams": 400}], "entry": e2})
    add("delete that entry", DELETE, "/api/log/{{entry:2}}", hide=True)
    add("all of it is back", GET, C)
    add("weighed", PUT, f"{C}/{{{{item:Honey jar}}}}", {"name": "Honey jar", "food_id": f3, "packs": 1, "pack_g": 340, "open_g": 90, "tare_g": 210, "weighed": True})
    # Photos (design note 63): with the item, whatever else changes; an id is each side's own.
    add("no photos yet", GET, f"{C}/photos/foods")
    add("a photo of the milk", PUT, f"{C}/2/photo", {"jpeg": JPEG})
    add("the milk keeps it when it changes", PUT, f"{C}/2", {"name": "Milk", "food_id": f2, "place": "fridge", "packs": 1})
    add("the food has it on other screens", GET, f"{C}/photos/foods")
    add("a photo of an item that is not there", PUT, f"{C}/99/photo", {"jpeg": JPEG})
    add("no photo sent", PUT, f"{C}/99/photo", {})
    add("not base64", PUT, f"{C}/2/photo", {"jpeg": "%%%"})
    add("not a JPEG", PUT, f"{C}/2/photo", {"jpeg": "iVBORw0KGgoAAAANSUhEUg=="})
    add("something else with it", PUT, f"{C}/2/photo", {"jpeg": JPEG, "x": 1})
    add("an id that is not one", GET, f"{C}/photos?ids=x")
    add("an id nobody has", GET, f"{C}/photos?ids=00")
    add("product photos, with Open Food Facts not picked", POST, f"{C}/photos/find", {})
    add("take the photo away", DELETE, f"{C}/2/photo")
    add("the food has none now", GET, f"{C}/photos/foods")
    add("delete the berries", DELETE, f"{C}/3")
    add("delete them again", DELETE, f"{C}/3")
    add("a food that is not there", POST, C, {"name": "Oats", "food_id": 999999})
    bad: list[tuple[str, Any]] = [
        ("no name", {"place": "fridge"}), ("an empty name", {"name": "   "}), ("a name too long", {"name": "x" * 121}),
        ("a name that is a number", {"name": 5}), ("an unknown place", {"name": "x", "place": "shed"}),
        ("packs below 0", {"name": "x", "packs": -1}), ("too many packs", {"name": "x", "packs": 1000}),
        ("half a pack", {"name": "x", "packs": 1.5}), ("null packs", {"name": "x", "packs": None}),
        ("a pack of 0 g", {"name": "x", "pack_g": 0}), ("open grams below 0", {"name": "x", "open_g": -0.1}),
        ("too many open grams", {"name": "x", "open_g": 100001}), ("open grams not a number", {"name": "x", "open_g": "lots"}),
        ("a container below 0", {"name": "x", "tare_g": -1}), ("weighed as text", {"name": "x", "weighed": "yes"}), ("a date not on the calendar", {"name": "x", "best_before": "2027-02-30"}),
        ("a date in the wrong form", {"name": "x", "best_before": "1/3/2027"}), ("a barcode with letters", {"name": "x", "barcode": "12ab5678"}),
        ("a barcode too short", {"name": "x", "barcode": "1234567"}), ("a barcode that is a number", {"name": "x", "barcode": 12345678}),
        ("a food id of 0", {"name": "x", "food_id": 0}), ("an unknown field", {"name": "x", "user_id": 2}),
        ("nothing", {}), ("a list", [{"name": "x"}]),
    ]
    for name, body in bad:
        add(f"POST: {name}", POST, C, body)
    add("POST with no body", POST, C)
    for name, body in [
        ("no items", {"items": []}), ("no grams", {"items": [{"food_id": f1}]}), ("0 grams", {"items": [{"food_id": f1, "grams": 0}]}),
        ("too many grams", {"items": [{"food_id": f1, "grams": 100001}]}), ("an extra field", {"items": [{"food_id": f1, "grams": 1, "x": 1}]}),
        ("items not a list", {"items": 5}), ("an item not an object", {"items": [5]}), ("no items field", {}),
        ("an extra top field", {"items": [{"food_id": f1, "grams": 1}], "x": 1}),
        ("a location, in no household", {"items": [{"food_id": f1, "grams": 1}], "home_id": 1}),
        ("a location that is not a number", {"items": [{"food_id": f1, "grams": 1}], "home_id": "lake"}),
        ("a day, which it took once", {"items": [{"food_id": f1, "grams": 1}], "date": "2026-12-27"}),
    ]:
        add(f"use: {name}", POST, f"{C}/use", body)
    add("nothing was stored by the refusals", GET, C)
    add("links, while the admin has not allowed them", GET, f"{C}/links")
    add("a link cannot be set up then", PUT, f"{C}/links/grocy", {"base_url": "https://grocy.example.com", "key": "k" * 20})
    add("nor brought in", POST, f"{C}/links/grocy/import")
    add("recipe apps (note 42), while the admin has not allowed them", GET, "/api/recipe-apps")
    add("no recipes are listed then", GET, "/api/recipe-apps/mealie/recipes?q=oats")
    add("nor read", GET, "/api/recipe-apps/tandoor/recipes/12")
    phone = "0f8fad5b-d9cb-469f-a165-70867728950e"
    add("a row of the iPhone app", POST, C, {"name": "From a phone", "packs": 1, "client_id": phone.upper()})
    add("the same row again is refused", POST, C, {"name": "From a phone", "packs": 1, "client_id": phone})
    add("a client_id that is none", POST, C, {"name": "From a phone", "packs": 1, "client_id": "x"})
    return steps


def with_foods(value: Any, foods: dict[int, int]) -> Any:
    if isinstance(value, str):
        m = FOOD.fullmatch(value)
        if m:
            return foods[int(m.group(1))]
        return FOOD.sub(lambda x: str(foods[int(x.group(1))]), value)
    if isinstance(value, list):
        return [with_foods(v, foods) for v in value]
    if isinstance(value, dict):
        return {k: with_foods(v, foods) for k, v in value.items()}
    return value


NAMED = re.compile(r"\{\{((?:item|entry):[^}]+)\}\}")


def with_names(value: Any, names: dict[str, int]) -> Any:
    """``"{{item:<name>}}"`` is the id of the last item of that name, ``"{{entry:n}}"`` that of a log entry the script made."""
    if isinstance(value, str):
        whole = NAMED.fullmatch(value)
        return names[whole.group(1)] if whole else NAMED.sub(lambda m: str(names[m.group(1)]), value)
    if isinstance(value, list):
        return [with_names(v, names) for v in value]
    return {k: with_names(v, names) for k, v in value.items()} if isinstance(value, dict) else value


def as_markers(value: Any, foods: dict[int, int], key: str = "") -> Any:
    back = {v: f"{{{{food:{k}}}}}" for k, v in foods.items()}
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and key in ("food_id", "missing"):
        return back.get(value, value)
    if isinstance(value, list):
        return [as_markers(v, foods, key) for v in value]
    if isinstance(value, dict):
        if key == "photo" or (key == "foods" and "photo" in value):
            value = {**value, "id" if key == "photo" else "photo": "<photo>"}
        return {k: ("<ts>" if k in ("created_at", "updated_at", "weighed_at") and isinstance(v, str) else as_markers(v, foods, k)) for k, v in value.items()}
    return value


def run_script(client: Any, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    answers: list[dict[str, Any]] = []
    foods: dict[int, int] = {}
    names: dict[str, int] = {}
    for step in steps:
        kwargs: dict[str, Any] = {}
        if "body" in step:
            kwargs["json"] = with_names(with_foods(step["body"], foods), names)
        r = client.request(step["method"], with_names(with_foods(step["path"], foods), names), **kwargs)
        if "food" in step:
            assert r.status_code == 201, r.text
            foods[step["food"]] = r.json()["id"]
            answers.append({"ok": True})
        elif r.status_code >= 400:
            answers.append({"ok": False, "status": r.status_code, "detail": r.json()["detail"]})
        else:
            body = r.json() if r.content else None
            if "entry" in step:
                names[f"entry:{step['entry']}"] = body["id"]
            if isinstance(body, dict) and "tare_g" in body:
                names[f"item:{body['name']}"] = body["id"]
            answers.append({"ok": True} if step.get("hide") else {"ok": True, "body": as_markers(r.json() if r.content else None, foods)})
    return answers


def build() -> dict[str, Any]:
    """The whole document (also what ``tests/test_pantry_vectors.py`` compares the committed file with)."""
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
            answers = run_script(client, steps)
    doc = {
        "limits": {"max_items": P.MAX_ITEMS, "max_grams": P.MAX_GRAMS, "max_packs": P.MAX_PACKS, "max_use": P.MAX_USE,
                   "name_max": P.NAME_MAX, "places": list(P.PLACES)},
        "on_hand_cases": on_hand_cases(),
        "take_cases": take_cases(),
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
            print(f"{OUT} is stale: run python3 tests/data/gen_pantry_vectors.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
