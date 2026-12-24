#!/usr/bin/env python3
"""Generate tests/data/recipe_vectors.json: parity vectors for the browser twin of the recipe book (design note 53 step 8).

    python3 tests/data/gen_recipe_vectors.py           # rewrite the file
    python3 tests/data/gen_recipe_vectors.py --check   # exit 1 when the committed file is stale

Produced by the server's own code, ``app/recipes.py``, and replayed by ``node tests/js/run_vectors.mjs`` against
``app/static/js/engine/recipes.js`` and the demo API ``app/static/js/mock/recipes.js``:

* ``timers``: ``[step, timers]``; ``tags``: ``[tags, cleaned]``; ``numbers``: ``[text, number]``;
* ``scaled``: ``[grams, servings_made, servings, result]``; ``status``: ``[need_g, have_g, present, status, to_buy_g]``;
* ``recipes``: ``[servings_made, steps, is_recipe]``; ``limits``: the limits the twin must equal;
* ``lines``: ``[value, limit, cleaned]``; ``notes``: ``[value, cleaned]``; ``line_lists``: ``[lines, count, cleaned]`` (step 57);
* ``script``: requests run in order on a fresh server (here) and a fresh demo (there). ``{{k}}`` in a path is the ``id`` that
  step ``k`` answered on that side, ``{{k.list}}`` the first list's id. Ids are written as ``<id>``, times as ``<ts>``, the
  cooked day as ``<day>`` and who added a row as ``<who>``. A step with ``"check": false`` only sets things up.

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
OUT = Path(__file__).resolve().parent / "recipe_vectors.json"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from app import recipes as R  # noqa: E402

STEPS = ["Bake 20 to 25 minutes.", "Simmer for 1 hour 30 minutes, then rest 10 min", "Cook 1 1/2 hours", "Boil ½ hour",
         "Boil 1½ hours", "Rest a minute", "Stir 3-4 mins", "Microwave 90 seconds", "Cook 5 m", "Preheat the oven to 350 F",
         "Heat for half an hour", "1 hour and 15 minutes", "Step 1 mix", "Fry 2 MINUTES each side, then 30 secs more",
         "Chill 0 minutes", "Leave 3/0 hours", "Bake 2–3 hours", "Prove 1 hr 20 min", "Cook 10 min, 10 min, 10 min, 10 min, 10 min, 10 min, 10 min",
         "Wait 100 hours", "", "Steep two minutes and a half", "ten seconds then thirty seconds",
         "Bake " + "9" * 40 + " minutes", "Bake " + "9" * 40 + "/1 minutes, then 5 min"]
TAGS = [["Dinner", " soup  pot ", "dinner", "", "x" * 30], ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M"],
        ["Vegan\tquick", "VEGAN quick"], []]
NUMBERS = ["1", "1.5", "1 1/2", "1/2", "½", "1½", "a", "half an", "Twenty", "3/0", "x"]
SCALED = [[400.0, 4.0, 2.0], [100.0, None, 3.0], [None, 4.0, 2.0], [33.3, 3.0, 1.0], [12.345, 1.0, 1.0], [0.05, 2.0, 1.0]]
STATUS = [[200.0, 400.0, True], [200.0, 199.97, True], [200.0, 60.0, True], [200.0, None, True], [200.0, None, False],
          [None, None, True], [None, 50.0, False], [100.4, 0.0, False]]
RECIPES = [[None, None], [1.0, None], [4.0, None], [1.0, ["Mix."]], [None, []], [0.5, None]]
LINES = [["  a\tb\x00 c ", 40], [5, 40], ["x" * 50, 40], ["For   the sauce\n", 40], ["\u00a0nbsp\u2003em\ufeffbom ", 80], ["", 40],
         ["é" * 45, 40]]
NOTES = ["a\r\nb\n\n\n\nc", "  Use the cast iron pan.\r\n\r\n\r\n\r\nKids like   extra lemon.\x07 ", None, "\n\n", "x" * 2100,
         "tab\there\n  indent"]
LINE_LISTS = [[[{"section": "S"}, "junk"], 3], [[{"section": " A ", "note": "n"}, {"section": 5}], 1], [[], 2], ["no", 1]]

POST, PATCH, GET = "POST", "PATCH", "GET"


def script() -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []

    def add(name: str, method: str, path: str, body: Any = None, check: bool = True) -> None:
        step: dict[str, Any] = {"name": name, "method": method, "path": path}
        if body is not None:
            step["body"] = body
        if not check:
            step["check"] = False
        steps.append(step)

    def food(name: str, grams: float) -> dict[str, Any]:
        return {"name": name, "category": "other", "serving_desc": f"1 serving ({grams:g} g)", "serving_g": grams,
                "nutrients": {"calories_kcal": 100}}

    add("beans", POST, "/api/foods", food("Black beans", 100), check=False)  # 0
    add("rice", POST, "/api/foods", food("Rice", 50), check=False)  # 1
    add("onion", POST, "/api/foods", food("Onion", 110), check=False)  # 2
    add("chili", POST, "/api/meals", {"name": "Chili", "servings_made": 4, "items": [
        {"food_id": "{{0}}", "servings": 4}, {"food_id": "{{1}}", "servings": 2}, {"food_id": "{{2}}", "servings": 1}],
        "steps": ["Brown the onion 5 minutes.", "Simmer 20 to 25 minutes.", "Rest."]}, check=False)  # 3
    add("plain meal", POST, "/api/meals", {"name": "Snack", "items": [{"food_id": "{{1}}", "servings": 1}]}, check=False)  # 4
    add("soup", POST, "/api/meals", {"name": "bean soup", "servings_made": 1, "items": [{"food_id": "{{0}}", "servings": 1}],
                                     "steps": ["Boil 1 hour 10 minutes."]}, check=False)  # 5
    add("the book", GET, "/api/recipes")  # 6
    add("details", PATCH, "/api/recipes/{{3}}", {"prep_min": 10, "cook_min": 35, "tags": [" Dinner ", "dinner", "Soup  pot"], "rating": 4,
                                                 "favourite": True})  # 7
    add("clear the rating", PATCH, "/api/recipes/{{3}}", {"rating": 0})
    add("by tag", GET, "/api/recipes?tag=Dinner")
    add("favourites", GET, "/api/recipes?favourite=true")
    add("search by food", GET, "/api/recipes?q=RICE chi")
    add("search, none", GET, "/api/recipes?q=pasta")
    add("beans in the pantry", POST, "/api/pantry", {"name": "Beans", "food_id": "{{0}}", "packs": 1, "pack_g": 400}, check=False)
    add("some rice", POST, "/api/pantry", {"name": "Rice", "food_id": "{{1}}", "packs": 1, "pack_g": 60}, check=False)
    add("with the pantry", GET, "/api/recipes")
    add("can make, none", GET, "/api/recipes?can_make=true")
    add("half the chili", GET, "/api/recipes/{{3}}?servings=2")
    add("the soup", GET, "/api/recipes/{{5}}")
    add("cooked without the pantry", POST, "/api/recipes/{{3}}/cooked", {"servings": 4})
    add("cooked with the pantry", POST, "/api/recipes/{{3}}/cooked", {"servings": 2, "use_pantry": True})
    add("the lists", GET, "/api/shopping-lists", check=False)  # 21
    add("missing to the list", POST, "/api/recipes/{{3}}/to-list", {"list_id": "{{21.list}}", "servings": 4})
    add("the list after", GET, "/api/shopping-lists/{{21.list}}")
    add("again: merged", POST, "/api/recipes/{{3}}/to-list", {"list_id": "{{21.list}}", "servings": 1})
    add("the chili after", GET, "/api/recipes/{{3}}")
    add("can make the soup now?", GET, "/api/recipes?can_make=true")
    # schema step 57 (design note 55): notes, want to try, a section and a note per food, collections
    add("notes and lines", PATCH, "/api/recipes/{{3}}", {"notes": " Use the big pot.\r\n\r\n\r\nKids like it mild. ", "want_to_try": True,
                                                         "lines": [{"section": " Chili ", "note": "drained"}, {"section": "Chili", "note": "long\tgrain"}]})
    add("the chili with lines", GET, "/api/recipes/{{3}}")
    add("want to try", GET, "/api/recipes?want_to_try=true")
    add("a collection", POST, "/api/recipes/collections", {"name": "  Weeknight  "})  # 30
    add("another", POST, "/api/recipes/collections", {"name": "Lake house"})  # 31
    add("same name", POST, "/api/recipes/collections", {"name": "weeknight"})
    add("no name", POST, "/api/recipes/collections", {"name": "   "})
    add("in both", PATCH, "/api/recipes/{{3}}", {"collections": ["{{30}}", "{{31}}", "{{30}}"]})
    add("the collections", GET, "/api/recipes/collections")
    add("one collection", GET, "/api/recipes?collection={{31}}")
    add("rename", PATCH, "/api/recipes/collections/{{30}}", {"name": "Quick dinners", "position": 5})
    add("delete one", "DELETE", "/api/recipes/collections/{{31}}")
    add("a gone collection", PATCH, "/api/recipes/collections/{{31}}", {"name": "Back"})
    add("not mine to add", PATCH, "/api/recipes/{{3}}", {"collections": [999999]})
    add("the book at the end", GET, "/api/recipes")
    return steps


ID_KEYS = ("id", "food_id", "meal_id", "list_id")
PLACE = re.compile(r"\{\{(\d+)(\.list)?\}\}")


def as_markers(value: Any, key: str = "") -> Any:
    if isinstance(value, list):
        return [as_markers(v, key if key in ("missing", "collections") else "") for v in value]
    if isinstance(value, dict):
        return {k: as_markers(v, k) for k, v in value.items()}
    if (key in ID_KEYS or key in ("missing", "collections")) and isinstance(value, int) and not isinstance(value, bool):
        return "<id>"
    if key in ("created_at", "updated_at", "ticked_at") and isinstance(value, str):
        return "<ts>"
    if key in ("cooked_on", "last_cooked") and isinstance(value, str):
        return "<day>"
    if key == "added_by" and isinstance(value, str):
        return "<who>"
    return value


def fill(value: Any, answers: list[Any]) -> Any:
    def one(m: re.Match[str]) -> str:
        body = answers[int(m.group(1))]
        return str(body["lists"][0]["id"] if m.group(2) else body["id"])

    if isinstance(value, str):
        whole = PLACE.fullmatch(value)
        if whole:
            return int(one(whole))
        return PLACE.sub(one, value)
    if isinstance(value, list):
        return [fill(v, answers) for v in value]
    if isinstance(value, dict):
        return {k: fill(v, answers) for k, v in value.items()}
    return value


def run_script(client: Any, steps: list[dict[str, Any]]) -> list[dict[str, Any] | None]:
    bodies: list[Any] = []
    answers: list[dict[str, Any] | None] = []
    for step in steps:
        kwargs: dict[str, Any] = {"json": fill(step["body"], bodies)} if "body" in step else {}
        r = client.request(step["method"], fill(step["path"], bodies), **kwargs)
        body = r.json() if r.content else None
        bodies.append(body)
        if step.get("check") is False:
            assert r.status_code < 400, (step, r.text)
            answers.append(None)
        elif r.status_code >= 400:
            answers.append({"ok": False, "status": r.status_code, "detail": body["detail"]})
        else:
            answers.append({"ok": True, "body": as_markers(body)})
    return answers


def build() -> dict[str, Any]:
    from starlette.testclient import TestClient as BareClient

    from app.main import create_app
    from conftest import ADMIN_PASSWORD, ADMIN_USERNAME, CSRF_HEADERS, FIXTURE_FOODS, make_settings

    steps = script()
    with tempfile.TemporaryDirectory() as tmp:
        foods = Path(tmp) / "foods.json"
        foods.write_text(json.dumps(FIXTURE_FOODS), encoding="utf-8")
        with BareClient(create_app(make_settings(Path(tmp), foods)), base_url="http://localhost", headers=dict(CSRF_HEADERS)) as client:
            resp = client.post("/api/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD})
            assert resp.status_code == 200, resp.text
            answers = run_script(client, steps)
    doc = {
        "timers": [[s, R.timers_in(s)] for s in STEPS],
        "tags": [[t, R.clean_tags(t)] for t in TAGS],
        "numbers": [[n, R.number_of(n)] for n in NUMBERS],
        "scaled": [[g, m, s, R.scaled(g, m, s)] for g, m, s in SCALED],
        "status": [[n, h, p, R.pantry_status(n, h, p), R.to_buy(n, h)] for n, h, p in STATUS],
        "recipes": [[m, s, R.is_recipe(m, s)] for m, s in RECIPES],
        "limits": {"tags": R.MAX_TAGS, "tag": R.TAG_MAX, "timers": R.MAX_TIMERS, "timerS": R.MAX_TIMER_S, "servings": R.MAX_SERVINGS,
                   "history": R.HISTORY},
        "lines": [[v, n, R.clean_line(v, n)] for v, n in LINES],
        "notes": [[v, R.clean_notes(v)] for v in NOTES],
        "line_lists": [[v, n, R.clean_lines(v if isinstance(v, list) else [], n)] for v, n in LINE_LISTS],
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
            print(f"{OUT} is stale: run python3 tests/data/gen_recipe_vectors.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
