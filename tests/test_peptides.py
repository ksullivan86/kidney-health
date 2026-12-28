"""Peptide log (schema step 71, ``app/peptides.py``, design note 65): routes, isolation, export and import.
A record of what the person typed: never an amount to take, never insulin, never an AI."""
from __future__ import annotations

import io
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pytest

from app import peptides
from conftest import USER_PASSWORD, TestClient, make_settings, signed_in_client
from test_data_import import post_import
from test_glucose import _js_code, _python_strings

ROOT = Path(__file__).resolve().parents[1]


def day(n: int = 0) -> str:
    return (date.today() - timedelta(days=n)).isoformat()


def add(client: TestClient, name: str = "Tirzepatide", amount: float = 2.5, when: str | None = None, **extra) -> dict:
    r = client.post("/api/peptides", json={"name": name, "amount": amount, "unit": "mg", "date": when or day(), **extra})
    assert r.status_code == 201, r.text
    return r.json()


def listing(client: TestClient) -> dict:
    r = client.get("/api/peptides", params={"start": day(60), "end": day()})
    assert r.status_code == 200, r.text
    return r.json()


def test_vectors_are_current():
    out = subprocess.run([sys.executable, "tests/data/gen_peptide_vectors.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-2000:]


def test_nothing_shows_until_a_first_log(client):
    assert listing(client) == {"logs": [], "peptides": [], "show": False}
    add(client, "BPC-157", 250, unit="mcg", time="07:30", site="thigh_left", note="morning")
    got = listing(client)
    assert got["show"] is True and got["logs"][0]["site_label"] == "Left thigh" and got["logs"][0]["amount"] == 250


def test_the_next_date_is_only_the_persons_own_number_of_days(client):
    add(client, when=day(9))
    add(client, when=day(2), amount=5)
    assert listing(client)["peptides"][0]["next"] is None
    r = client.put("/api/peptides/schedule", json={"name": "tirzepatide", "every_days": 7})
    assert r.status_code == 200
    p = r.json()["peptides"][0]
    assert (p["every_days"], p["next"], p["count"], p["first"], p["last_amount"]) == (7, day(-5), 2, day(9), 5)
    assert client.put("/api/peptides/schedule", json={"name": "Tirzepatide", "every_days": None}).json()["peptides"][0]["next"] is None


def test_too_many_in_a_day_and_too_many_names(client, monkeypatch):
    monkeypatch.setattr(peptides, "MAX_PEPTIDES_PER_DAY", 2)
    monkeypatch.setattr(peptides, "MAX_PEPTIDE_NAMES", 2)
    add(client, "A")
    add(client, "B")
    assert client.post("/api/peptides", json={"name": "A", "amount": 1, "unit": "mg", "date": day()}).status_code == 400
    assert client.post("/api/peptides", json={"name": "C", "amount": 1, "unit": "mg", "date": day(1)}).status_code == 400
    add(client, "a", when=day(1))


def test_another_person_cannot_read_or_change_a_log(two_clients):
    a, b = two_clients
    made = add(a)
    body = {"name": "Tirzepatide", "amount": 9, "unit": "mg", "date": day()}
    assert listing(b) == {"logs": [], "peptides": [], "show": False}
    assert b.put(f"/api/peptides/{made['id']}", json=body).status_code == 404
    assert b.delete(f"/api/peptides/{made['id']}").status_code == 404
    assert b.put("/api/peptides/schedule", json={"name": "Tirzepatide", "every_days": 7}).status_code == 404
    client_id = "0f0e0d0c-0b0a-4908-8706-050403020100"
    mine = add(a, when=day(1), client_id=client_id)
    assert add(b, when=day(1), client_id=client_id)["id"] != mine["id"]  # the same id from two people is two logs
    assert [r["amount"] for r in listing(a)["logs"]] == [2.5, 2.5]


def test_deleting_an_account_deletes_its_logs_and_only_its_own(two_clients):
    admin, sam = two_clients
    sam_id = sam.get("/api/me").json()["id"]
    for who in (admin, sam):
        add(who)
        assert who.put("/api/peptides/schedule", json={"name": "Tirzepatide", "every_days": 7}).status_code == 200
    assert sam.request("DELETE", "/api/me", json={"password": USER_PASSWORD, "confirm": "DELETE"}).status_code == 204
    conn = sqlite3.connect(admin.app.state.settings.db_path)
    for table in ("peptide_logs", "peptide_schedules"):
        rows = [r[0] for r in conn.execute(f"SELECT user_id FROM {table}")]
        assert len(rows) == 1 and sam_id not in rows, table
    conn.close()


def test_the_export_holds_the_logs_and_the_import_brings_them_back(client, tmp_path, foods_json):
    add(client, when=day(8), time="06:10", site="abdomen_left", note="=first")
    add(client, "BPC-157", 0.25, when=day(1))
    client.put("/api/peptides/schedule", json={"name": "Tirzepatide", "every_days": 7})
    with zipfile.ZipFile(io.BytesIO(client.get("/api/me/export.zip").content)) as z:
        doc = json.loads(z.read("export.json"))
        csv_text = z.read("peptides.csv").decode()
    assert [(r["name"], r["amount"]) for r in doc["peptide_logs"]] == [("Tirzepatide", 2.5), ("BPC-157", 0.25)]
    assert doc["peptide_schedules"] == [{"name": "Tirzepatide", "every_days": 7, "remind_at": None}]
    assert csv_text.splitlines()[0] == ",".join(peptides.CSV_COLUMNS) and "'=first" in csv_text  # no formula for a spreadsheet to run
    with signed_in_client(make_settings(tmp_path / "fresh", foods_json)) as fresh:
        r = post_import(fresh, doc)
        assert r.status_code == 200, r.text
        assert r.json()["counts"]["peptide_logs"] == 2

        def bare(got: dict) -> list:
            return [{k: v for k, v in row.items() if k not in ("id", "created_at")} for row in got["logs"]]
        assert bare(listing(fresh)) == bare(listing(client)) and listing(fresh)["peptides"] == listing(client)["peptides"]
        again = post_import(fresh, doc, merge="1")
        assert again.status_code == 200 and again.json()["counts"]["peptide_logs"] == 0, again.text
        assert len(listing(fresh)["logs"]) == 2


@pytest.mark.safety
def test_an_import_cannot_bring_insulin_in(client):
    add(client)
    doc = json.loads(zipfile.ZipFile(io.BytesIO(client.get("/api/me/export.zip").content)).read("export.json"))
    doc["peptide_logs"][0]["name"] = "Humalog"
    r = post_import(client, doc, merge="1")
    assert r.status_code == 400 or "Humalog" not in {row["name"] for row in listing(client)["logs"]}
    assert [row["name"] for row in listing(client)["logs"]] == ["Tirzepatide"]


@pytest.mark.safety
@pytest.mark.parametrize("name", ["insulin", "Insulin lispro", "HUMALOG", "NovoLog mix", "lantus", "Tresiba", "Toujeo Max", "Fiasp", "Soliqua 100/33", "insulin degludec"])
def test_insulin_is_refused_by_name_and_by_brand(client, name):
    r = client.post("/api/peptides", json={"name": name, "amount": 4, "unit": "units", "date": day()})
    assert r.status_code == 400 and "not for insulin" in r.text
    assert listing(client)["logs"] == []


@pytest.mark.safety
def test_the_app_never_names_a_dose_or_how_to_mix_one():
    """docs/dev/two-apps.md: the peptide log records; it does not advise."""
    words = re.compile(r"\b(dos(e|es|ed|ing|age)|dilut\w*|reconstitut\w*|bacteriostatic|vials?|titrat\w*|half-life|recommend\w*|should take|safe|effective)\b", re.I)
    shown = {"peptides.py": _python_strings(ROOT / "app" / "peptides.py")}
    for sub in ("views", "engine", "mock"):
        shown[sub] = _js_code(ROOT / "app" / "static" / "js" / sub / "peptides.js")
    index = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
    for start, end in (('id="add-peptides"', "</section>"), ('id="peptides-today"', "</section>"), ('id="view-peptides"', "</section>"), ('<dialog id="sheet-peptide"', "</dialog>")):
        i = index.index(start)
        shown[start] = index[i:index.index(end, i)]
    for where, text in shown.items():
        assert not words.search(text), (where, words.search(text))


@pytest.mark.safety
def test_no_ai_assistant_care_team_or_icloud_code_reads_the_logs():
    files = [p for folder in ("ai", "mcp", "guidance") for p in (ROOT / "app" / folder).rglob("*.py")]
    files += [p for p in (ROOT / "app").glob("*.py") if re.search(r"shar|care|notif|remind|coach", p.name)]
    files += [p for p in (ROOT / "app" / "static" / "js").rglob("*.js") if re.search(r"icloud|ask|/ai|care", str(p.relative_to(ROOT)))]
    files += [p for p in (ROOT / "ios").rglob("*.swift") if "loud" in p.name]
    assert len(files) > 30
    for path in files:
        assert not re.search(r"peptide_(logs|schedules)|_peptide|api\.peptide|/api/peptides", path.read_text(encoding="utf-8")), path


def test_logs_are_never_written_to_the_apps_own_log(client, caplog):
    caplog.set_level("DEBUG")
    add(client, "Secretide-xyzzy", note="note-xyzzy")
    listing(client)
    assert "xyzzy" not in caplog.text


def test_the_sums_behind_the_charts():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    out = subprocess.run([node, "--test", "tests/js/peptides_engine.test.mjs"], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout[-4000:] + out.stderr[-2000:]
