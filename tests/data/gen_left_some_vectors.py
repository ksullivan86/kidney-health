#!/usr/bin/env python3
"""Generate tests/data/left_some_vectors.json: parity vectors for the browser twin of "Left some" (design note 52).

    python3 tests/data/gen_left_some_vectors.py           # rewrite the file
    python3 tests/data/gen_left_some_vectors.py --check   # exit 1 when the committed file is stale

Produced by the server's own code (``app/left.py`` and the ``/api/log/{id}/left`` routes of ``app/log.py``) and replayed by
``node tests/js/run_vectors.mjs`` against the demo API (``app/static/js/mock/log.js``):

* ``cases``: one call of ``left.after_leftover`` and its answer, or ``"error": true`` when it refuses;
* ``script``: requests run in order on a fresh server (here) and a fresh demo (there). ``{{version:N}}`` in a header is the
  version of step N's answer; ``{{food:N}}`` in a body is the ``food_id`` of step N's answer. Entries are shown without
  ``food_id``, ``left_food_id`` and the timestamps, which differ between the two sides.

Needs the app's dependencies (it starts the app against a temporary database).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "left_some_vectors.json"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from app import left as left_maths  # noqa: E402
from app.nutrients import NUTRIENT_KEYS  # noqa: E402

D = "2026-12-19"
SHOWN = ("id", "date", "meal", "food_name", "servings", "grams", "note", "status", "purpose", "version", "nutrients",
         "weighed_g", "left_g", "left_food_name")
FOOD = re.compile(r"^\{\{food:(\d+)\}\}$")


def _versions() -> Any:
    spec = importlib.util.spec_from_file_location("gen_entry_version_vectors", Path(__file__).resolve().parent / "gen_entry_version_vectors.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def nutrients(**given: Any) -> dict[str, Any]:
    return {key: given.get(key) for key in NUTRIENT_KEYS}


STEAK = nutrients(calories_kcal=250, protein_g=26, fat_g=16, potassium_mg=330, phosphorus_mg=210, sodium_mg=60)
FAT = nutrients(calories_kcal=680, protein_g=8, fat_g=72, sodium_mg=25)


def cases() -> list[dict[str, Any]]:
    rows: list[tuple[str, list[Any]]] = [
        ("the same food, a third left", [STEAK, 100, 300, 100, None, None]),
        ("the same food, a crumb left", [STEAK, 85, 212.5, 0.1, None, None]),
        ("another food: trimmed fat", [STEAK, 100, 300, 40, FAT, 100]),
        ("another food with a different serving weight", [STEAK, 100, 250, 30, FAT, 28]),
        ("another food takes off more than there is: zero, not below", [STEAK, 100, 100, 99, FAT, 100]),
        ("a value the leftover food does not list is not taken off", [STEAK, 100, 200, 50, nutrients(fat_g=70), 100]),
        ("a value the food does not list stays unknown", [nutrients(calories_kcal=100), 100, 200, 50, FAT, 100]),
        ("everything left is refused", [STEAK, 100, 300, 300, None, None]),
        ("more left than weighed is refused", [STEAK, 100, 300, 301, None, None]),
        ("nothing left is refused", [STEAK, 100, 300, 0, None, None]),
        ("a leftover food without a serving weight is refused", [STEAK, 100, 300, 40, FAT, 0]),
    ]
    out = []
    for name, args in rows:
        try:
            out.append({"name": name, "args": args, "answer": left_maths.after_leftover(*args)})
        except ValueError:
            out.append({"name": name, "args": args, "error": True})
    return out


def script() -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []

    def add(name: str, method: str, path: str, body: Any = None, if_match: str | None = None) -> None:
        step: dict[str, Any] = {"name": name, "method": method, "path": path}
        if body is not None:
            step["body"] = body
        if if_match is not None:
            step["if_match"] = if_match
        steps.append(step)

    def quick(name: str, food: str, serving_g: Any, values: dict[str, Any], **extra: Any) -> None:
        add(name, "POST", "/api/log/quick", {"date": D, "meal": "dinner", "name": food, "serving_desc": "100 g", "serving_g": serving_g,
                                              "nutrients": values, "servings": 1, **extra})

    steak = {k: v for k, v in STEAK.items() if v is not None}
    fat = {k: v for k, v in FAT.items() if v is not None}
    e = "/api/log"
    quick("log a steak", "New York steak", 100, steak)                                                    # 0 -> entry 1
    quick("log the fat as a food", "Beef fat, trimmed", 100, fat, meal="snack")                          # 1 -> entry 2
    add("weigh the steak: 300 g", "PUT", f"{e}/1", {"grams": 300})                                        # 2
    add("left 100 g of the same food", "POST", f"{e}/1/left", {"grams": 100}, '"{{version:2}}"')          # 3
    add("with the old version (412)", "POST", f"{e}/1/left", {"grams": 50}, '"{{version:2}}"')            # 4
    add("again: it replaces the first leftover", "POST", f"{e}/1/left", {"grams": 60})                    # 5
    add("the leftover is fat: its values come off", "POST", f"{e}/1/left", {"grams": 40, "food_id": "{{food:1}}"})  # 6
    add("a note keeps the leftover", "PUT", f"{e}/1", {"note": "left the fat"})                            # 7
    add("the day shows it", "GET", f"{e}?date={D}")                                                       # 8
    add("everything left (422)", "POST", f"{e}/1/left", {"grams": 300})                                    # 9
    add("more than weighed (422)", "POST", f"{e}/1/left", {"grams": 500})                                  # 10
    add("no grams (400)", "POST", f"{e}/1/left", {})                                                      # 11
    add("grams of zero (400)", "POST", f"{e}/1/left", {"grams": 0})                                        # 12
    add("grams as text (400)", "POST", f"{e}/1/left", {"grams": "some"})                                   # 13
    add("a food that is not there (404)", "POST", f"{e}/1/left", {"grams": 10, "food_id": 987654})          # 14
    add("an entry that is not there (404)", "POST", f"{e}/99/left", {"grams": 10})                          # 15
    add("undo: as first weighed", "DELETE", f"{e}/1/left")                                                # 16
    add("undo again changes nothing", "DELETE", f"{e}/1/left")                                            # 17
    add("undo of an entry that is not there (404)", "DELETE", f"{e}/99/left")                              # 18
    add("left some again", "POST", f"{e}/1/left", {"grams": 75.5})                                         # 19
    add("a new weight clears the leftover", "PUT", f"{e}/1", {"grams": 280})                               # 20
    add("an entry logged by servings: 1 serving is 100 g", "POST", f"{e}/2/left", {"grams": 25})            # 21
    add("new servings clear the leftover", "PUT", f"{e}/2", {"servings": 2})                               # 22
    quick("a food with no usable weight", "Soup, home made", 100, {"calories_kcal": 90}, flags=["weight_unknown"])  # 23 -> entry 3
    add("a leftover of it is refused (400)", "POST", f"{e}/3/left", {"grams": 10})                         # 24
    add("the day at the end", "GET", f"{e}?date={D}")                                                     # 25
    return steps


def shown(value: Any) -> Any:
    if isinstance(value, dict) and "version" in value and "nutrients" in value:
        return {k: value[k] for k in SHOWN if k in value}
    return value


def run_script(client: Any, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    resolve = _versions().resolve
    answers: list[dict[str, Any]] = []
    full: list[dict[str, Any]] = []
    for step in steps:
        kwargs: dict[str, Any] = {}
        if "body" in step:
            body = dict(step["body"])
            for key, value in body.items():
                match = FOOD.match(value) if isinstance(value, str) else None
                if match:
                    body[key] = full[int(match.group(1))]["body"]["food_id"]
            kwargs["json"] = body
        if "if_match" in step:
            kwargs["headers"] = {"If-Match": resolve(step["if_match"], full)}
        r = client.request(step["method"], step["path"], **kwargs)
        raw = r.json() if r.content else None
        full.append({"body": raw})
        if r.status_code >= 400:
            answer: dict[str, Any] = {"ok": False, "status": r.status_code, "detail": raw["detail"]}
            if "current" in raw:
                answer["current"] = shown(raw["current"])
        elif isinstance(raw, dict) and "entries" in raw:
            answer = {"ok": True, "body": {"date": raw["date"], "entries": [shown(x) for x in raw["entries"]]}}
        else:
            answer = {"ok": True, "body": shown(raw)}
        answers.append(answer)
    return answers


def build() -> dict[str, Any]:
    from starlette.testclient import TestClient as BareClient

    from app import log as food_log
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
        "texts": {"needs_weight": food_log.LEFT_NEEDS_WEIGHT, "too_much": food_log.LEFT_TOO_MUCH},
        "cases": cases(),
        "script": [{**step, "answer": answer} for step, answer in zip(steps, answers)],
    }
    return json.loads(json.dumps(doc))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when the committed file is stale")
    args = parser.parse_args()
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if args.check:
        if not OUT.exists() or json.loads(OUT.read_text(encoding="utf-8")) != json.loads(text):
            print(f"{OUT} is stale: run python3 tests/data/gen_left_some_vectors.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
