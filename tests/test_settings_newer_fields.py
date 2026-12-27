"""A setting saved by a newer version (app/settings_store.py): only the fields this version does not know are left out."""
from __future__ import annotations

import json

import pytest

from app import db
from app.settings_store import SettingsStore
from conftest import insert_users


def stored(tmp_path, value: object) -> dict:
    conn = db.connect(tmp_path / "kidney.db")
    db.migrate(conn)
    insert_users(conn, [(1, "sam")])
    conn.execute("INSERT INTO user_settings (user_id, key, value_json, updated_at) VALUES (1, 'guidance', ?, 'x')", (json.dumps(value),))
    conn.commit()
    return dict(SettingsStore().get(conn, "guidance", 1))


@pytest.mark.safety
def test_going_back_a_version_keeps_what_the_person_must_not_get(tmp_path):
    got = stored(tmp_path, {"no_grapefruit": True, "exclude_categories": ["Dairy & Alternatives"], "hypo_dose_g": 20, "from_the_future": "x", "later": [1]})
    assert got["no_grapefruit"] is True and got["exclude_categories"] == ["Dairy & Alternatives"] and got["hypo_dose_g"] == 20
    assert "from_the_future" not in got and "later" not in got


def test_a_wrong_value_still_falls_back_to_the_standard_settings(tmp_path):
    got = stored(tmp_path, {"no_grapefruit": True, "hypo_dose_g": 500, "from_the_future": "x"})
    assert got["no_grapefruit"] is False and got["hypo_dose_g"] == 15
