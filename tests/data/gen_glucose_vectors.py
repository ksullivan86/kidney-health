#!/usr/bin/env python3
"""Generate tests/data/glucose_vectors.json: parity vectors for the browser twin of the blood sugar log (design note 54).

    python3 tests/data/gen_glucose_vectors.py           # rewrite the file
    python3 tests/data/gen_glucose_vectors.py --check   # exit 1 when the committed file is stale

Produced by the server's own code, ``app/glucose.py`` and the ``GlucoseCreate`` model of ``app/models.py``, and replayed by
``node tests/js/run_vectors.mjs`` against ``app/static/js/engine/glucose.js`` and the demo API ``app/static/js/mock/glucose.js``:

* ``bands``: ``[mg_dl, band, words, mmol_l]`` for values on and around every edge;
* ``contexts``, ``limits``: the tables the twin must equal;
* ``script``: requests run in order on a fresh server (here) and a fresh demo (there), with the server's answers. ``{{today:N}}``
  is the date N days from today; ``created_at`` is written as ``<ts>``.

Needs the app's dependencies (it starts the app against a temporary database).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "glucose_vectors.json"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from app import glucose as G  # noqa: E402
from app.models import MAX_BODY_NOTE, MAX_GLUCOSE_MG_DL, MAX_GLUCOSE_PER_DAY, MIN_GLUCOSE_MG_DL  # noqa: E402

D1, D2, D3 = "2025-03-03", "2025-03-04", "2025-03-05"
TODAY = re.compile(r"\{\{today:(-?\d+)\}\}")
MARKER_RANGE = range(-45, 6)
POST, PUT, GET, DELETE = "POST", "PUT", "GET", "DELETE"
EDGE_VALUES = [20, 53, 53.9, 53.95, 54, 54.04, 69.9, 69.95, 70, 100, 179.9, 180, 180.04, 180.05, 180.1, 181, 249.9, 250, 250.05,
               250.1, 251, 400, 599.9, 600]


def r(when: str, mg: Any = 100, context: Any = "fasting", **extra: Any) -> dict[str, Any]:
    return {"date": when, "mg_dl": mg, "context": context, **extra}


def script() -> list[dict[str, Any]]:
    """The requests, in order: ``{name, method, path, body?}``."""
    steps: list[dict[str, Any]] = []

    def add(name: str, method: str, path: str, *body: Any) -> None:
        step = {"name": name, "method": method, "path": path}
        if body:
            step["body"] = body[0]
        steps.append(step)

    c = "/api/glucose"
    add("nothing yet: the card does not show", GET, f"{c}?start={D1}&end={D3}")
    add("a fasting reading in range", POST, c, r(D1, 95))
    add("a low before a meal with a time", POST, c, r(D1, 62, "before_meal", time="07:30"))
    add("a very low at bedtime", POST, c, r(D1, 48, "bedtime", time="22:10", note="  shaky  "))
    add("a high after a meal", POST, c, r(D2, 212.34, "after_meal", time="13:05"))
    add("a very high, other", POST, c, r(D2, 320, "other", note=None))
    add("an edge: 180 is in range", POST, c, r(D2, 180))
    add("an edge: 250 is high", POST, c, r(D2, 250))
    add("a value as text", POST, c, r(D3, "110"))
    add("a blank time is no time", POST, c, r(D3, 130, time="  "))
    add("the list, in order", GET, f"{c}?start={D1}&end={D3}")
    add("one day", GET, f"{c}?start={D2}&end={D2}")
    add("update to a low", PUT, f"{c}/1", r(D1, 66, "fasting", time="06:45"))
    add("update a reading that is not there", PUT, f"{c}/99", r(D1))
    add("update with an id that is not a number", PUT, f"{c}/abc", r(D1))
    add("update with an id that is not a number and a bad body", PUT, f"{c}/abc", r(D1, 9))
    add("delete", DELETE, f"{c}/2")
    add("delete again", DELETE, f"{c}/2")
    add("delete with an id that is not a number", DELETE, f"{c}/abc")
    add("list after the changes", GET, f"{c}?start={D1}&end={D3}")
    bad: list[tuple[str, Any]] = [
        ("below 20", r(D1, 19.9)),
        ("above 600", r(D1, 600.1)),
        ("not a number", r(D1, "high")),
        ("null", r(D1, None)),
        ("infinity as text", r(D1, "inf")),
        ("an unknown context", r(D1, 100, "lunch")),
        ("no context", {"date": D1, "mg_dl": 100}),
        ("a bad time", r(D1, 100, time="7:30")),
        ("a note that is too long", r(D1, 100, note="n" * (MAX_BODY_NOTE + 1))),
        ("a note with a control character", r(D1, 100, note="bad\u0000")),
        ("an insulin field", {**r(D1), "insulin": 4}),
        ("a date in the future", r("2999-01-01")),
        ("several problems at once", {"mg_dl": 9, "context": "x", "date": "bad", "note": 5, "extra": 1}),
        ("nothing", {}),
        ("a list", [r(D1)]),
    ]
    for name, payload in bad:
        add(f"refused: {name}", POST, c, payload)
    add("list needs a start", GET, c)
    add("list: end before start", GET, f"{c}?start={D3}&end={D1}")
    add("today", POST, c, r("{{today:0}}", 101))
    add("tomorrow is allowed (the clock may be ahead)", POST, c, r("{{today:1}}", 102))
    add("the day after tomorrow is not", POST, c, r("{{today:2}}", 103))
    add("the list around today", GET, f"{c}?start={{{{today:-1}}}}&end={{{{today:1}}}}")
    return steps


def with_dates(value: Any, today: date) -> Any:
    """Replace ``{{today:N}}`` in strings by the date."""
    if isinstance(value, str):
        return TODAY.sub(lambda m: (today + timedelta(days=int(m.group(1)))).isoformat(), value)
    if isinstance(value, list):
        return [with_dates(v, today) for v in value]
    if isinstance(value, dict):
        return {k: with_dates(v, today) for k, v in value.items()}
    return value


def as_markers(value: Any, today: date) -> Any:
    """The reverse for an answer: a date within the marker range becomes ``{{today:N}}``; ``created_at`` becomes ``<ts>``."""
    by_date = {(today + timedelta(days=n)).isoformat(): f"{{{{today:{n}}}}}" for n in MARKER_RANGE}
    if isinstance(value, str):
        return by_date.get(value, value)
    if isinstance(value, list):
        return [as_markers(v, today) for v in value]
    if isinstance(value, dict):
        return {k: ("<ts>" if k == "created_at" and isinstance(v, str) else as_markers(v, today)) for k, v in value.items()}
    return value


def run_script(client: Any, steps: list[dict[str, Any]], today: date) -> list[dict[str, Any]]:
    answers: list[dict[str, Any]] = []
    for step in steps:
        kwargs: dict[str, Any] = {}
        if "body" in step:
            kwargs["json"] = with_dates(step["body"], today)
        r = client.request(step["method"], with_dates(step["path"], today), **kwargs)
        if r.status_code >= 400:
            answers.append({"ok": False, "status": r.status_code, "detail": r.json()["detail"]})
        else:
            answers.append({"ok": True, "body": r.json() if r.content else None})
    return [as_markers(a, today) for a in answers]


def build() -> dict[str, Any]:
    """The whole document (also what ``tests/test_glucose_vectors.py`` compares the committed file with)."""
    from starlette.testclient import TestClient as BareClient

    from app.main import create_app
    from conftest import ADMIN_PASSWORD, ADMIN_USERNAME, CSRF_HEADERS, FIXTURE_FOODS, make_settings

    today = date.today()
    steps = script()
    with tempfile.TemporaryDirectory() as tmp:
        foods = Path(tmp) / "foods.json"
        foods.write_text(json.dumps(FIXTURE_FOODS), encoding="utf-8")
        with BareClient(create_app(make_settings(Path(tmp), foods)), base_url="http://localhost", headers=dict(CSRF_HEADERS)) as client:
            resp = client.post("/api/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD})
            assert resp.status_code == 200, resp.text
            answers = run_script(client, steps, today)
    doc = {
        "bands": [[v, *G.band(v), G.to_mmol(v)] for v in EDGE_VALUES],
        "contexts": [[k, v] for k, v in G.CONTEXTS.items()],
        "limits": {"min_mg_dl": MIN_GLUCOSE_MG_DL, "max_mg_dl": MAX_GLUCOSE_MG_DL, "max_note": MAX_BODY_NOTE,
                   "max_per_day": MAX_GLUCOSE_PER_DAY},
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
            print(f"{OUT} is stale: run python3 tests/data/gen_glucose_vectors.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
