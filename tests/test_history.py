"""Health history (``app/history.py``, design note 64): one number a day for everything recorded. What the browser works out from it
is checked by ``tests/js/history_engine.test.mjs``, and the demo's twin by ``tests/data/history_vectors.json``."""
from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

from conftest import DAY, log_food

ROOT = Path(__file__).resolve().parents[1]


def day(n: int = 0) -> str:
    return (date.today() - timedelta(days=n)).isoformat()


def history(client, **params) -> dict:
    r = client.get("/api/history", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_nothing_recorded_gives_no_numbers_and_never_a_zero(client):
    got = history(client)
    assert got == {"start": day(29), "end": day(0), "first": None, "series": {}}


def test_the_vectors_are_current():
    out = subprocess.run([sys.executable, "tests/data/gen_history_vectors.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-500:]


def test_the_days_of_the_vectors_read_as_a_person_would_expect():
    """Checked by hand, so a mistake in both the server and its twin shows."""
    doc = json.loads((ROOT / "tests/data/history_vectors.json").read_text(encoding="utf-8"))
    got = {s["name"]: s["answer"] for s in doc["script"] if "answer" in s}["every day"]["body"]["series"]
    assert got["calories_kcal"] == [[0, 480], [1, 360], [4, 66.6]]  # 1.5 x 200 + 180; planned food does not count
    assert got["potassium_mg"][0] == [0, 315, 1]  # one of the two foods does not list it
    assert [p[0] for p in got["potassium_mg"]] == [0, 4]  # day 1 is unknown, not 0
    assert got["weight_kg"] == [[0, 80.25], [3, 79.95]] and got["weight_before_kg"] == [[0, 81.7]] and got["weight_after_kg"] == [[0, 79.6]]
    assert got["systolic"] == [[0, 128.5], [5, 118]] and got["pulse"] == [[0, 61]]
    assert (got["glucose_min"][0], got["glucose_max"][0]) == ([0, 61], [0, 212.3])
    assert got["burned_kcal"] == [[1, 2450], [2, 2100]]  # the day still running waits
    assert got["recovery_pct"] == [[1, 66], [4, 41]]
    assert got["workout_minutes"] == [[1, 55], [2, 0], [6, 45]]
    assert got["mood"] == [[0, 2.5]] and got["symptom_nausea"] == [[1, 3]]
    assert "symptom_note" not in got and got["lab_potassium"] == [[2, 4.95]]


def test_another_person_never_sees_a_number_of_mine(two_clients):
    a, b = two_clients
    log_food(a, "apple")
    a.post("/api/body/weights", json={"date": day(1), "kg": 80, "context": "other"})
    assert set(history(a, start=DAY)["series"]) > {"weight_kg", "calories_kcal"}
    mine = history(b, start=DAY)
    assert mine["series"] == {} and mine["first"] is None


def test_it_needs_a_signed_in_person(anon_client):
    assert anon_client.get("/api/history").status_code == 401


@pytest.mark.parametrize("params", [{"start": "x"}, {"end": "2026-02-30"}, {"start": day(0), "end": day(5)}, {"start": "2001-01-01", "end": day(0)}])
def test_bad_ranges_are_refused(client, params):
    assert client.get("/api/history", params=params).status_code == 400


def test_reading_it_writes_nothing(client, settings):
    client.post("/api/body/weights", json={"date": day(0), "kg": 80, "context": "other"})
    conn = sqlite3.connect(settings.db_path)
    before = conn.execute("PRAGMA data_version").fetchone()
    history(client)
    history(client)
    assert conn.execute("PRAGMA data_version").fetchone() == before
    conn.close()


def test_no_ai_and_no_assistant_reads_it():
    for path in (ROOT / "app").rglob("*.py"):
        if path.name in ("history.py", "main.py", "app_gateway.py"):
            continue
        text = path.read_text(encoding="utf-8")
        assert "from .history" not in text and "import history" not in text and "/api/history" not in text, path


def test_the_arithmetic_of_the_page():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    out = subprocess.run([node, "--test", "tests/js/history_engine.test.mjs"], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout[-3000:]
