#!/usr/bin/env python3
"""Generate tests/data/prices_vectors.json: parity vectors for the browser twin of food prices (design note 53 step 3).

    python3 tests/data/gen_prices_vectors.py           # rewrite the file
    python3 tests/data/gen_prices_vectors.py --check   # exit 1 when the committed file is stale

Produced by the server's own code, ``app/prices.py``, and replayed by ``node tests/js/run_vectors.mjs`` against
``app/static/js/engine/prices.js`` and the demo API ``app/static/js/mock/prices.js``:

* ``texts``: ``[value, limit, cleaned]``; ``cents``: ``[price, cents]``; ``amounts``: ``[amount, unit, [amount, unit]]``;
  ``days``: ``[value, today, day]``; ``per_unit``: ``[cents, amount, unit, answer]``; ``latest``: ``{rows, expect}``;
* ``tables``: the limits the twin must equal;
* ``script``: requests run in order on a fresh server (here) and a fresh demo (there), with the server's answers.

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
OUT = Path(__file__).resolve().parent / "prices_vectors.json"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from app import prices as P  # noqa: E402

TEXTS = [["Bananas", 120], ["  Whole   Foods\tMarket ", 60], ["", 60], ["   ", 60], ["a\u0007b", 60], ["x" * 70, 60],
         ["Café crème", 120], [None, 60], [5, 60]]
CENTS = [0, 0.01, 1, 3.49, 3.495, 2.675, 10.1, 99999.99, 100000, 100000.01, -1, True, "3", None]
AMOUNTS = [[500, "g"], [1, "kg"], [1.5, "lb"], [12, "oz"], [2, "l"], [330, "ml"], [6, "pcs"], [6, "PCS"], [0, "g"], [-1, "g"],
           [1, "cup"], [None, "g"], [500, None], [200, "kg"], [0.001, "g"]]
TODAY = "2026-12-19"
DAYS = ["2026-12-19", "2026-12-20", "2026-12-21", "2000-01-01", "1999-12-31", "2026-02-30", "2026-2-3", "", None, "2024-02-29"]
PER_UNIT = [[349, 500, "g"], [499, 6, "pcs"], [250, 1000, "ml"], [100, None, None], [1, 3, "g"]]
LATEST_ROWS = [
    {"id": 1, "food_id": 7, "bought_on": "2026-12-01"},
    {"id": 2, "food_id": 7, "bought_on": "2026-12-08"},
    {"id": 3, "food_id": 7, "bought_on": "2026-12-08"},
    {"id": 4, "food_id": 9, "bought_on": "2026-11-01"},
    {"id": 5, "food_id": None, "bought_on": "2026-12-19"},
    {"id": 6, "food_id": 9, "bought_on": "2026-10-01"},
]


def script() -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []

    def add(name: str, method: str, path: str, *body: Any) -> None:
        step = {"name": name, "method": method, "path": path}
        if body:
            step["body"] = body[0]
        steps.append(step)

    p = "/api/prices"
    add("nothing yet", "GET", p)
    add("one receipt", "POST", p, {"store": "  Whole  Foods ", "bought_on": "2026-12-01", "source": "receipt", "items": [
        {"name": "Organic bananas", "price": 1.99, "amount": 2.1, "unit": "lb"},
        {"name": " Oat  milk ", "price": 4.49, "amount": 1.89, "unit": "l"},
        {"name": "Eggs", "price": 5, "amount": 12, "unit": "pcs"},
        {"name": "Bag", "price": 0.1}]})
    add("typed in", "POST", p, {"bought_on": "2026-12-05", "items": [{"name": "Coffee", "price": 12.99, "amount": 12, "unit": "oz"}]})
    add("a day in the future", "POST", p, {"bought_on": "2999-01-01", "items": [{"name": "x", "price": 1}]})
    add("a bad day", "POST", p, {"bought_on": "2026-02-30", "items": [{"name": "x", "price": 1}]})
    add("no name", "POST", p, {"bought_on": "2026-12-05", "items": [{"name": "   ", "price": 1}]})
    add("an unknown food", "POST", p, {"bought_on": "2026-12-05", "items": [{"name": "x", "price": 1, "food_id": 999999}]})
    add("the list", "GET", p)
    add("the newest two", "GET", f"{p}?limit=2")
    add("latest has no foods", "GET", f"{p}/latest")
    add("remove one", "DELETE", f"{p}/2")
    add("remove it again", "DELETE", f"{p}/2")
    add("an unknown price", "DELETE", f"{p}/999")
    add("after removing", "GET", p)
    return steps


def run_script(client: Any, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    answers: list[dict[str, Any]] = []
    for step in steps:
        kwargs: dict[str, Any] = {"json": step["body"]} if "body" in step else {}
        r = client.request(step["method"], step["path"], **kwargs)
        if r.status_code >= 400:
            answers.append({"ok": False, "status": r.status_code, "detail": r.json()["detail"]})
        else:
            answers.append({"ok": True, "body": r.json() if r.content else None})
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
        "texts": [[v, n, P.clean_text(v, n)] for v, n in TEXTS],
        "cents": [[v, P.to_cents(v)] for v in CENTS],
        "amounts": [[a, u, list(P.to_amount(a, u))] for a, u in AMOUNTS],
        "days": [[d, TODAY, P.clean_day(d, TODAY)] for d in DAYS],
        "per_unit": [[c, a, u, P.per_unit(c, a, u)] for c, a, u in PER_UNIT],
        "latest": {"rows": LATEST_ROWS, "expect": {str(k): v["id"] for k, v in P.latest([dict(r) for r in LATEST_ROWS]).items()}},
        "tables": {"limits": {"name": P.NAME_MAX, "store": P.STORE_MAX, "items": P.MAX_ITEMS, "price": int(P.MAX_PRICE),
                              "amount": int(P.MAX_AMOUNT), "keep": P.KEEP}, "oldest": P.OLDEST},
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
            print(f"{OUT} is stale: run python3 tests/data/gen_prices_vectors.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
