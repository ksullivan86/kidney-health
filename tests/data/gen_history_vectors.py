#!/usr/bin/env python3
"""Generate tests/data/history_vectors.json: parity vectors for the browser twin of the health history (design note 64).

    python3 tests/data/gen_history_vectors.py           # rewrite the file
    python3 tests/data/gen_history_vectors.py --check   # exit 1 when the committed file is stale

Produced by the server's own code, ``app/history.py``, and replayed by ``node tests/js/run_vectors.mjs`` against the demo API
``app/static/js/mock/history.js``:

* ``activity``: rows that a Whoop account and a Withings scale would have left, put in before the script, and when each food was logged;
* ``script``: requests run in order on a fresh server (here) and a fresh demo (there), with the server's answers to the
  ``/api/history`` ones. ``{{food:N}}`` in a body is the id of the N-th food the script made.

Needs the app's dependencies (it starts the app against a temporary database).
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "history_vectors.json"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

D = [f"2025-03-{n:02d}" for n in range(1, 13)]
POST, GET = "POST", "GET"
DAY_COLUMNS = ("date", "kcal", "strain", "recovery_pct", "resting_hr", "hrv_ms", "sleep_minutes", "sleep_performance_pct", "finished",
               "avg_hr", "spo2_pct", "skin_temp_c", "respiratory_rate", "light_minutes", "deep_minutes", "rem_minutes", "awake_minutes",
               "sleep_need_minutes", "sleep_efficiency_pct", "sleep_consistency_pct")
NO_DETAIL = (None,) * 11
ACTIVITY = {
    "days": [
        dict(zip(DAY_COLUMNS, (D[1], 2450, 12.345, 66, 52, 48.256, 431, 88, 1, 71, 95.7, 33.8, 16.1, 220, 95, 116, 30, 470, 92, 74))),
        dict(zip(DAY_COLUMNS, (D[2], 2100, 7.1, None, None, None, None, None, 1, *NO_DETAIL))),  # not worn at night; no workout: 0 minutes
        dict(zip(DAY_COLUMNS, (D[4], 900, 3.2, 41, 58, 30.0, 300, 61, 0, 66, *NO_DETAIL[1:]))),  # not finished: no calories, strain or workout minutes
    ],
    "workouts": [
        {"date": D[1], "start_time": "07:00", "end_time": "07:35", "minutes": 35, "sport": "running", "kcal": 300, "strain": 9.0, "zones": "1,4,20,8,2,0"},
        {"date": D[1], "start_time": "18:00", "end_time": "18:20", "minutes": 20, "sport": "yoga", "kcal": 60, "strain": 2.0},
        {"date": D[6], "start_time": "08:00", "end_time": "08:45", "minutes": 45, "sport": "cycling", "kcal": 400, "strain": 10.0, "zones": "0,5,30,10,0,0"},
        {"date": D[7], "start_time": "18:00", "end_time": None, "minutes": None, "sport": "yoga", "kcal": None, "strain": None},
    ],
    "body": [
        {"date": D[0], "time": "07:00", "fat_pct": 24.3, "muscle_kg": 57.45, "water_kg": 42.1, "bone_kg": 3.01},
        {"date": D[0], "time": "21:00", "fat_pct": 24.9, "muscle_kg": 57.05, "water_kg": None, "bone_kg": None},
        {"date": D[8], "time": "07:00", "fat_pct": 23.8, "muscle_kg": 57.6, "water_kg": 42.4, "bone_kg": 3.02},
    ],
    # When each logged food was written down, in the order it was logged: the last one three days late, so it has no hour.
    "logged": [f"{D[0]}T19:31:07.123456Z", f"{D[0]}T23:59:59.000000Z", f"{D[2]}T02:10:00.000000Z", f"{D[2]}T12:00:00.000000Z", f"{D[7]}T18:00:00.000000Z"],
}


def script() -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []

    def add(name: str, method: str, path: str, *body: Any) -> None:
        steps.append({"name": name, "method": method, "path": path, **({"body": body[0]} if body else {})})

    def history(name: str, query: str) -> None:
        add(name, GET, f"/api/history{query}")

    full = {"calories_kcal": 200, "protein_g": 10.333, "carbs_g": 20, "fat_g": 5, "sat_fat_g": 1, "fiber_g": 2.5, "sugar_g": 3,
            "sodium_mg": 150, "potassium_mg": 210, "phosphorus_mg": 90, "calcium_mg": 40, "fluid_ml": 0}
    add("a food that lists everything", POST, "/api/foods", {"name": "Vector porridge", "serving_desc": "1 bowl", "serving_g": 100, "nutrients": full})
    add("a food without potassium", POST, "/api/foods",
        {"name": "Vector bar", "serving_desc": "1 bar", "serving_g": 50, "nutrients": {"calories_kcal": 180, "sodium_mg": 95}})
    for when, food, servings, status in ((D[0], 0, 1.5, "eaten"), (D[0], 1, 1, "eaten"), (D[1], 1, 2, "eaten"), (D[2], 0, 1, "planned"), (D[4], 0, 0.333, "eaten")):
        add("log a food", POST, "/api/log", {"date": when, "meal": "lunch", "food_id": f"{{{{food:{food}}}}}", "servings": servings, "status": status})
    for when, kg, context in ((D[0], 80.1, "morning"), (D[0], 80.4, "other"), (D[0], 81.7, "before_dialysis"), (D[0], 79.6, "after_dialysis"), (D[3], 79.95, "other")):
        add("log a weight", POST, "/api/body/weights", {"date": when, "kg": kg, "context": context})
    for when, top, low, pulse in ((D[0], 131, 82, 61), (D[0], 126, 79, None), (D[5], 118, 74, None)):
        add("log a blood pressure", POST, "/api/body/blood-pressure", {"date": when, "systolic": top, "diastolic": low, "pulse": pulse, "context": "other"})
    for when, mg in ((D[0], 95), (D[0], 212.34), (D[0], 61), (D[2], 110)):
        add("log a blood sugar", POST, "/api/glucose", {"date": when, "mg_dl": mg, "context": "other"})
    for when, symptom, level in ((D[0], "mood", 3), (D[0], "mood", 2), (D[0], "energy", 1), (D[1], "sleep", 2), (D[1], "nausea", 1), (D[1], "nausea", 3), (D[3], "cramps", 2)):
        add("write in the journal", POST, "/api/symptoms", {"date": when, "symptom": symptom, "severity": level})
    add("a note has no level", POST, "/api/symptoms", {"date": D[8], "symptom": "note", "severity": 1, "note": "Long walk"})
    for when, analyte, value, unit in ((D[2], "potassium", 4.8, "mmol/L"), (D[2], "potassium", 5.1, "mmol/L"), (D[9], "a1c", 6.4, "%")):
        add("save a lab result", POST, "/api/labs", {"analyte": analyte, "value": value, "unit": unit, "taken_on": when})
    history("every day", f"?start={D[0]}&end={D[11]}")
    history("from the first day", f"?end={D[11]}")
    history("one day", f"?start={D[1]}&end={D[1]}")
    history("days with nothing", f"?start={D[10]}&end={D[11]}")
    history("before the first day", "?start=2024-01-01&end=2024-01-31")
    history("ten years is allowed", "?start=2015-03-08&end=2025-03-14")
    history("longer is not", "?start=2015-03-07&end=2025-03-14")
    add("more active", "PUT", "/api/activity/more", {"date": D[9], "level": 1})
    add("more active on a day Whoop called quiet", "PUT", "/api/activity/more", {"date": D[2], "level": 2})
    history("active days", f"?start={D[0]}&end={D[11]}")
    history("years", f"/years?end={D[11]}")
    history("years before the first day", "/years?end=2024-01-31")
    history("years, a bad end", "/years?end=2025-13-01")
    history("habits", f"/habits?start={D[0]}&end={D[11]}&zone=America/Los_Angeles")
    history("habits on another clock", f"/habits?start={D[0]}&end={D[11]}&zone=Asia/Kolkata")
    history("habits with no zone", f"/habits?start={D[0]}&end={D[3]}")
    history("habits of days with nothing", f"/habits?start={D[10]}&end={D[11]}&zone=UTC")
    history("habits in no place", f"/habits?start={D[0]}&end={D[1]}&zone=Mars/Base")
    history("habits, end before start", f"/habits?start={D[5]}&end={D[1]}")
    history("end before start", f"?start={D[5]}&end={D[1]}")
    history("a bad start", "?start=yesterday")
    history("a bad end", "?end=2025-02-30")
    return steps


def with_foods(value: Any, foods: list[int]) -> Any:
    if isinstance(value, dict):
        return {k: with_foods(v, foods) for k, v in value.items()}
    if isinstance(value, str) and value.startswith("{{food:"):
        return foods[int(value[7:-2])]
    return value


def put_activity(conn: sqlite3.Connection, user_id: int) -> None:
    now = "2025-03-20T00:00:00Z"
    for i, d in enumerate(ACTIVITY["days"]):
        conn.execute(f"INSERT INTO activity_days (user_id, source, source_key, created_at, updated_at, {', '.join(DAY_COLUMNS)}) "
                     f"VALUES (?, 'whoop', ?, ?, ?, {', '.join('?' * len(DAY_COLUMNS))})",
                     (user_id, f"whoop:cycle:{i}", now, now, *(d[k] for k in DAY_COLUMNS)))
    for i, w in enumerate(ACTIVITY["workouts"]):
        conn.execute(f"INSERT INTO activity_workouts (user_id, source, source_key, created_at, updated_at, {', '.join(w)}) "
                     f"VALUES (?, 'whoop', ?, ?, ?, {', '.join('?' * len(w))})", (user_id, f"whoop:workout:{i}", now, now, *w.values()))
    for i, b in enumerate(ACTIVITY["body"]):
        conn.execute(f"INSERT INTO body_composition (user_id, source, source_key, created_at, {', '.join(b)}) "
                     f"VALUES (?, 'withings', ?, ?, {', '.join('?' * len(b))})", (user_id, f"withings:{i}:body", now, *b.values()))


def put_times(db_path: str) -> None:
    conn = sqlite3.connect(db_path)
    with conn:
        ids = [r[0] for r in conn.execute("SELECT id FROM log_entries ORDER BY id")]
        conn.executemany("UPDATE log_entries SET created_at = ? WHERE id = ?", zip(ACTIVITY["logged"], ids, strict=True))
    conn.close()


def build() -> dict[str, Any]:
    """The whole document (also what ``tests/test_history.py`` compares the committed file with)."""
    from starlette.testclient import TestClient as BareClient

    from app.main import create_app
    from conftest import ADMIN_PASSWORD, ADMIN_USERNAME, CSRF_HEADERS, FIXTURE_FOODS, make_settings

    steps = script()
    with tempfile.TemporaryDirectory() as tmp:
        foods_file = Path(tmp) / "foods.json"
        foods_file.write_text(json.dumps(FIXTURE_FOODS), encoding="utf-8")
        settings = make_settings(Path(tmp), foods_file)
        with BareClient(create_app(settings), base_url="http://localhost", headers=dict(CSRF_HEADERS)) as client:
            resp = client.post("/api/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD})
            assert resp.status_code == 200, resp.text
            conn = sqlite3.connect(settings.db_path)
            with conn:
                put_activity(conn, conn.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()[0])
            conn.close()
            foods: list[int] = []
            for step in steps:
                if step["path"].startswith("/api/history/habits"):
                    put_times(settings.db_path)
                r = client.request(step["method"], step["path"], **({"json": with_foods(step["body"], foods)} if "body" in step else {}))
                if step["path"] == "/api/foods":
                    foods.append(r.json()["id"])
                if step["path"].startswith("/api/history"):
                    step["answer"] = {"ok": True, "body": r.json()} if r.status_code == 200 else {"ok": False, "status": r.status_code, "detail": r.json()["detail"]}
                else:
                    assert r.status_code in (200, 201), (step, r.text)
    return json.loads(json.dumps({"activity": ACTIVITY, "foods": foods, "script": steps}))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when the committed file is stale")
    args = parser.parse_args()
    doc = build()
    if args.check:
        if not OUT.exists() or json.loads(OUT.read_text(encoding="utf-8")) != doc:
            print(f"{OUT} is stale: run python3 tests/data/gen_history_vectors.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
