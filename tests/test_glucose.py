"""Blood sugar log (schema step 54, ``app/glucose.py``, design note 54): routes, bands, who sees the card, isolation,
export and import. Readings only: never a dose, never insulin, never advice."""
from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pytest

from app import glucose
from conftest import TestClient, make_settings, signed_in_client
from test_data_import import post_import

ROOT = Path(__file__).resolve().parents[1]


def day(n: int = 0) -> str:
    return (date.today() - timedelta(days=n)).isoformat()


def add(client: TestClient, mg: float, when: str | None = None, **extra) -> dict:
    r = client.post("/api/glucose", json={"date": when or day(0), "mg_dl": mg, "context": "fasting", **extra})
    assert r.status_code == 201, r.text
    return r.json()


def listing(client: TestClient) -> dict:
    r = client.get("/api/glucose", params={"start": day(30), "end": day(0)})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize("mg,band", [(20, "very_low"), (53.9, "very_low"), (54, "low"), (69.9, "low"), (70, "in_range"),
                                     (180, "in_range"), (180.1, "high"), (250, "high"), (250.1, "very_high"), (600, "very_high")])
def test_each_reading_gets_the_consensus_band(client, mg, band):
    made = add(client, mg)
    assert made["band"] == band and made["mg_dl"] == mg and made["mmol_l"] == glucose.round1(mg / 18.0)


def test_the_card_shows_only_for_diabetes_or_after_a_first_reading(client):
    client.put("/api/profile", json={"diabetes": "none"})
    assert listing(client) == {"readings": [], "show": False}
    add(client, 95, time="07:30", note="before the walk")
    got = listing(client)
    assert got["show"] is True and got["readings"][0]["band_label"] == "In range" and got["readings"][0]["time"] == "07:30"


def test_a_chosen_diabetes_type_shows_the_card(client):
    client.put("/api/profile", json={"diabetes": "type1"})
    assert listing(client)["show"] is True


@pytest.mark.parametrize("body,where", [({"mg_dl": 19}, "mg_dl"), ({"mg_dl": 601}, "mg_dl"), ({"context": "lunch"}, "context"),
                                        ({"date": (date.today() + timedelta(days=3)).isoformat()}, "date"), ({"insulin": 4}, "insulin"),
                                        ({"note": "bad\x00"}, "note")])
def test_bad_readings_are_refused(client, body, where):
    r = client.post("/api/glucose", json={"date": day(0), "mg_dl": 100, "context": "fasting", **body})
    assert r.status_code == 400 and where in r.text


def test_edit_and_delete(client):
    made = add(client, 140)
    r = client.put(f"/api/glucose/{made['id']}", json={"date": day(1), "mg_dl": 60, "context": "bedtime"})
    assert r.status_code == 200 and (r.json()["band"], r.json()["context"]) == ("low", "bedtime")
    assert client.delete(f"/api/glucose/{made['id']}").status_code == 204
    assert client.delete(f"/api/glucose/{made['id']}").status_code == 404
    assert client.put("/api/glucose/999999", json={"date": day(0), "mg_dl": 90, "context": "other"}).status_code == 404


def test_another_person_cannot_read_or_change_a_reading(two_clients):
    a, b = two_clients
    made = add(a, 77)
    assert listing(b)["readings"] == []
    assert b.put(f"/api/glucose/{made['id']}", json={"date": day(0), "mg_dl": 90, "context": "other"}).status_code == 404
    assert b.delete(f"/api/glucose/{made['id']}").status_code == 404
    assert [r["mg_dl"] for r in listing(a)["readings"]] == [77]


def test_the_export_holds_the_readings_and_the_import_brings_them_back(client, tmp_path, foods_json):
    add(client, 65, time="06:10", note="woke up")
    add(client, 210, when=day(1))
    zipped = client.get("/api/me/export.zip").content
    with zipfile.ZipFile(io.BytesIO(zipped)) as z:
        doc = json.loads(z.read("export.json"))
        csv_text = z.read("blood_sugar.csv").decode()
    assert [r["mg_dl"] for r in doc["glucose_readings"]] == [210, 65]
    assert csv_text.splitlines()[0] == ",".join(glucose.CSV_COLUMNS)
    with signed_in_client(make_settings(tmp_path / "fresh", foods_json)) as fresh:
        r = post_import(fresh, doc)
        assert r.status_code == 200, r.text
        assert r.json()["counts"]["glucose_readings"] == 2
        assert [(x["mg_dl"], x["band"]) for x in listing(fresh)["readings"]] == [(210, "high"), (65, "low")]


def _python_strings(path: Path) -> str:
    """Every string the module can show or send, without its docstrings and comments."""
    import ast
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr)}
    return "\n".join(n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs)


def _js_code(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)


@pytest.mark.safety
def test_the_app_never_names_a_dose_or_advice_about_a_reading():
    words = re.compile(r"\b(insulin|dose[sd]?|dosing|\d\s*units?|correction|bolus|basal|do not treat|don't treat|avoid treating)\b", re.I)
    shown = [_python_strings(ROOT / "app" / "glucose.py")]
    shown += [_js_code(ROOT / "app" / "static" / "js" / sub / "glucose.js") for sub in ("views", "engine", "mock")]
    for text in shown:
        assert not words.search(text), words.search(text)


@pytest.mark.safety
def test_no_ai_or_assistant_code_reads_the_readings():
    for folder in ("ai", "mcp", "guidance"):
        for path in (ROOT / "app" / folder).rglob("*.py"):
            assert "glucose_readings" not in path.read_text(encoding="utf-8"), path


def test_deleting_an_account_deletes_its_readings_and_only_its_own(two_clients):
    import sqlite3
    from conftest import USER_PASSWORD
    admin, sam = two_clients
    sam_id = sam.get("/api/me").json()["id"]
    add(admin, 90)
    add(sam, 55)
    add(sam, 260)
    conn = sqlite3.connect(admin.app.state.settings.db_path)
    assert conn.execute("SELECT COUNT(*) FROM glucose_readings WHERE user_id = ?", (sam_id,)).fetchone()[0] == 2
    assert sam.request("DELETE", "/api/me", json={"password": USER_PASSWORD, "confirm": "DELETE"}).status_code == 204
    assert conn.execute("SELECT COUNT(*) FROM glucose_readings WHERE user_id = ?", (sam_id,)).fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM glucose_readings").fetchone()[0] == 1
    conn.close()


def test_readings_are_never_written_to_the_logs(client, caplog):
    caplog.set_level("DEBUG")
    add(client, 123, note="secret-note-xyzzy")
    listing(client)
    assert "xyzzy" not in caplog.text
