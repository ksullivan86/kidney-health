#!/usr/bin/env python3
"""Generate tests/data/shopping_vectors.json: parity vectors for the browser twin of stored shopping lists (design note 53 step 2).

    python3 tests/data/gen_shopping_vectors.py           # rewrite the file
    python3 tests/data/gen_shopping_vectors.py --check   # exit 1 when the committed file is stale

Produced by the server's own code, ``app/shopping_lists.py``, and replayed by ``node tests/js/run_vectors.mjs`` against
``app/static/js/engine/shopping.js`` and the demo API ``app/static/js/mock/shopping_lists.js``:

* ``aisles``: ``[name, aisle]``; ``merges``: ``[old, new, joined]``; ``sorts``: ``{items, order}`` (ids in order);
* ``tables``: the aisle order, the aisle words and the limits the twin must equal;
* ``script``: requests run in order on a fresh server (here) and a fresh demo (there), with the server's answers. Times are
  written as ``<ts>`` and who added a row as ``<who>``.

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
OUT = Path(__file__).resolve().parent / "shopping_vectors.json"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from app import shopping_lists as S  # noqa: E402

POST, PATCH, GET, DELETE = "POST", "PATCH", "GET", "DELETE"
NAMES = ["Bananas", "  Sourdough   bread ", "Chicken thighs", "Oat milk", "Frozen berries", "Canned tomatoes", "Olive oil",
         "Sparkling water", "Dish soap", "Birthday candles", "GROUND BEEF", "Ice cream", "", "Tea", "Steak", "Pita", "eggs"]
MERGES = [["", ""], ["", "2"], ["1", ""], ["1", "2"], [" 1  bag ", " 2 "], ["x" * 30, "y" * 30], ["500 g", "1 kg"]]
SORT_ITEMS = [
    {"id": 1, "name": "milk", "aisle": "dairy", "ticked": False, "ticked_at": None},
    {"id": 2, "name": "Apples", "aisle": "produce", "ticked": False, "ticked_at": None},
    {"id": 3, "name": "apples", "aisle": "produce", "ticked": False, "ticked_at": None},
    {"id": 4, "name": "Bread", "aisle": "bakery", "ticked": True, "ticked_at": "2026-12-19T10:00:00Z"},
    {"id": 5, "name": "Soap", "aisle": "household", "ticked": True, "ticked_at": "2026-12-19T11:00:00Z"},
    {"id": 6, "name": "Thing", "aisle": "nowhere", "ticked": False, "ticked_at": None},
    {"id": 7, "name": "Candles", "aisle": "other", "ticked": False, "ticked_at": None},
    {"id": 8, "name": "Ice", "aisle": "frozen", "ticked": True, "ticked_at": "2026-12-19T11:00:00Z"},
]


AGAIN_ROWS = [
    {"id": 1, "name": "Milk", "food_id": None, "ticked": True, "ticked_at": "2026-12-01T10:00:00Z", "cleared_at": "2026-12-01T11:00:00Z", "updated_at": "2026-12-01T10:00:00Z"},
    {"id": 2, "name": "milk ", "food_id": 7, "ticked": True, "ticked_at": "2026-12-08T10:00:00Z", "cleared_at": "2026-12-08T11:00:00Z", "updated_at": "2026-12-08T10:00:00Z"},
    {"id": 3, "name": "Bread", "food_id": None, "ticked": False, "ticked_at": None, "cleared_at": None, "updated_at": "2026-12-09T10:00:00Z"},
    {"id": 4, "name": "Eggs", "food_id": None, "ticked": True, "ticked_at": "2026-12-09T10:00:00Z", "cleared_at": None, "updated_at": "2026-12-09T10:00:00Z"},
    {"id": 5, "name": "Coffee", "food_id": None, "ticked": False, "ticked_at": None, "cleared_at": "2026-12-09T10:00:00Z", "updated_at": "2026-12-09T09:00:00Z"},
    {"id": 6, "name": "apples", "food_id": None, "ticked": True, "ticked_at": "2026-12-09T10:00:00Z", "cleared_at": None, "updated_at": "2026-12-09T10:00:00Z"},
    {"id": 7, "name": "   ", "food_id": None, "ticked": True, "ticked_at": "2026-12-09T10:00:00Z", "cleared_at": None, "updated_at": "2026-12-09T10:00:00Z"},
]
AGAIN_CASES = [[], ["milk"], ["eggs", "coffee", "apples"]]


def script() -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []

    def add(name: str, method: str, path: str, *body: Any) -> None:
        step = {"name": name, "method": method, "path": path}
        if body:
            step["body"] = body[0]
        steps.append(step)

    c = "/api/shopping-lists"
    add("the first call makes My list", GET, c)
    add("again: no second list", GET, c)
    add("a new list", POST, c, {"name": "  Costco   run "})
    add("sharing needs a household", POST, c, {"name": "Lake", "shared": True})
    add("an item", POST, f"{c}/1/items", {"name": "Milk", "amount": "1"})
    add("the same item merges", POST, f"{c}/1/items", {"name": " milk ", "amount": "2 l"})
    add("another", POST, f"{c}/1/items", {"name": "Apples", "note": "green"})
    add("and another", POST, f"{c}/1/items", {"name": "Frozen peas"})
    add("a thing in no aisle", POST, f"{c}/1/items", {"name": "Birthday candles"})
    add("tick the apples", PATCH, f"{c}/1/items/2", {"ticked": True})
    add("move the milk to other", PATCH, f"{c}/1/items/1", {"aisle": "other"})
    add("milk on the other list learns the aisle", POST, f"{c}/2/items", {"name": "MILK"})
    add("the list in order", GET, f"{c}/1")
    add("the lists with counts", GET, c)
    add("suggestions", GET, f"{c}/suggest?q=mi")
    add("rename", PATCH, f"{c}/2", {"name": "Costco"})
    add("an unknown list", GET, f"{c}/99")
    add("an unknown item", PATCH, f"{c}/1/items/99", {"ticked": True})
    add("an item on the other list is not on this one", DELETE, f"{c}/1/items/5")
    add("clear ticked", POST, f"{c}/1/clear-ticked", {})
    add("after clearing", GET, f"{c}/1")
    add("buy again offers the cleared apples", GET, f"{c}/1/again")
    add("apples again", POST, f"{c}/1/items", {"name": "apples"})
    add("buy again leaves out what is on the list", GET, f"{c}/1/again")
    add("a cleared row is not on the list any more", PATCH, f"{c}/1/items/2", {"ticked": False})
    add("buy again on an unknown list", GET, f"{c}/99/again")
    add("remove an item", DELETE, f"{c}/1/items/3")
    add("remove it again", DELETE, f"{c}/1/items/3")
    add("delete a list", DELETE, f"{c}/2")
    add("it is gone", GET, f"{c}/2")
    add("the lists at the end", GET, c)
    phone = "0f8fad5b-d9cb-469f-a165-70867728950e"
    add("a row of the iPhone app", POST, c, {"name": "From a phone", "client_id": phone.upper()})
    add("the same row again is refused", POST, c, {"name": "From a phone", "client_id": phone})
    add("a client_id that is none", POST, c, {"name": "From a phone", "client_id": "x"})
    add("an item of the iPhone app", POST, f"{c}/1/items", {"name": "Tea", "client_id": phone})
    add("and it again", POST, f"{c}/1/items", {"name": "Tea", "client_id": phone})
    return steps


def as_markers(value: Any, key: str = "") -> Any:
    if isinstance(value, list):
        return [as_markers(v) for v in value]
    if isinstance(value, dict):
        return {k: as_markers(v, k) for k, v in value.items()}
    if key in ("created_at", "updated_at", "ticked_at", "cleared_at") and isinstance(value, str):
        return "<ts>"
    if key == "added_by" and isinstance(value, str):
        return "<who>"
    return value


def run_script(client: Any, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    answers: list[dict[str, Any]] = []
    for step in steps:
        kwargs: dict[str, Any] = {"json": step["body"]} if "body" in step else {}
        r = client.request(step["method"], step["path"], **kwargs)
        if r.status_code >= 400:
            answers.append({"ok": False, "status": r.status_code, "detail": r.json()["detail"]})
        else:
            answers.append({"ok": True, "body": r.json() if r.content else None})
    return [as_markers(a) for a in answers]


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
        "aisles": [[n, S.aisle_for(n)] for n in NAMES],
        "names": [[n, S.clean_name(n), S.name_key(n)] for n in NAMES],
        "merges": [[a, b, S.merge_amount(a, b)] for a, b in MERGES],
        "sorts": [{"items": SORT_ITEMS, "order": [i["id"] for i in S.sort_items([dict(x) for x in SORT_ITEMS])]}],
        "again": [{"rows": AGAIN_ROWS, "on_list": on, "limit": lim, "expect": S.buy_again([dict(r) for r in AGAIN_ROWS], set(on), lim)}
                  for on in AGAIN_CASES for lim in (12, 1)],
        "tables": {"aisles": list(S.AISLES), "aisle_words": [[a, list(w)] for a, w in S.AISLE_WORDS],
                   "limits": {"lists": S.MAX_LISTS, "items": S.MAX_ITEMS, "name": S.NAME_MAX, "item": S.ITEM_MAX,
                              "amount": S.AMOUNT_MAX, "note": S.NOTE_MAX, "cleared": S.KEEP_CLEARED}, "again_max": S.AGAIN_MAX},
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
            print(f"{OUT} is stale: run python3 tests/data/gen_shopping_vectors.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
