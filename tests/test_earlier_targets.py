"""Targets that were lost come back from the server's own database copies (app/earlier_targets.py)."""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from conftest import add_user

URL = "/api/profile/earlier-targets"
MINE = {"calories_kcal": 2000, "protein_g": {"min": 60, "max": 90}}


def _copy(client, name: str, folder: str = "backups-before-update", age: int = 0) -> Path:
    data = Path(client.app.state.settings.data_dir)
    (data / folder).mkdir(exist_ok=True)
    path = data / folder / name
    source, target = sqlite3.connect(client.app.state.settings.db_path), sqlite3.connect(path)
    source.backup(target)
    target.execute("PRAGMA journal_mode=DELETE")
    source.close()
    target.close()
    os.utime(path, (1_790_000_000 - age, 1_790_000_000 - age))
    return path


def _wipe(client) -> None:
    assert client.put("/api/profile", json={"targets": {k: None for k in client.get("/api/profile").json()["targets"]}}).status_code == 200


def test_lost_targets_are_offered_and_put_back(client):
    client.put("/api/profile", json={"targets": MINE, "weight_kg": 70})
    copy = _copy(client, "a.db", age=100)
    before = copy.read_bytes()
    assert client.get(URL).json() == {"targets": None, "saved_at": None}  # nothing is missing
    _wipe(client)
    client.put("/api/profile", json={"weight_kg": 72})
    _copy(client, "b.db", folder="backups")  # a newer copy, made after they were gone
    got = client.get(URL).json()
    assert got["targets"] == MINE and got["saved_at"]
    profile = client.post(URL).json()
    assert {k: v for k, v in profile["targets"].items() if v is not None} == MINE and profile["weight_kg"] == 72
    assert client.get(URL).json()["targets"] is None and client.post(URL).status_code == 409
    assert copy.read_bytes() == before


def test_only_the_same_account_is_read(https_client):
    https_client.put("/api/profile", json={"targets": MINE})
    copy = _copy(https_client, "a.db")
    _wipe(https_client)
    other = add_user(https_client)
    assert other.get(URL).json()["targets"] is None
    db = sqlite3.connect(copy)  # the same number, somebody else's name
    db.execute("UPDATE users SET username = 'x', username_norm = 'x'")
    db.commit()
    db.close()
    assert https_client.get(URL).json()["targets"] is None


def test_bad_copies_are_passed_over(client):
    client.put("/api/profile", json={"targets": MINE})
    good = _copy(client, "good.db", age=500)
    odd = _copy(client, "odd.db", age=50)
    db = sqlite3.connect(odd)
    db.execute("UPDATE user_profiles SET targets_json = ?", (json.dumps({"calories_kcal": -5}),))
    db.commit()
    db.close()
    (good.parent / "junk.db").write_text("not a database")
    _wipe(client)
    assert client.get(URL).json()["targets"] == MINE


def test_it_needs_a_sign_in(anon_client):
    assert anon_client.get(URL).status_code == 401 and anon_client.post(URL).status_code in (401, 403)
