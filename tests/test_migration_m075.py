"""Schema step 75 (``app/migrations/m075_gout.py``): everyone starts without gout, and nothing else in the profile changes."""
from __future__ import annotations

from app import db, migrations
from app.migrations import m075_gout as m075
from conftest import insert_users


def test_step_75_adds_gout_as_no(tmp_path):
    step = migrations.steps()[74]
    assert step.version == 75 and step.name == "m075_gout" and step.atomic
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:74]) == list(range(1, 75))
    insert_users(conn, [(1, "admin")])
    conn.execute("INSERT OR REPLACE INTO user_profiles (user_id, ckd_stage, diabetes, updated_at) VALUES (1, '4', 'type1', 'x')")
    conn.commit()
    assert db.migrate(conn) == list(range(75, db.SCHEMA_VERSION + 1))
    m075.migrate(conn)  # again: nothing changes
    assert tuple(conn.execute("SELECT ckd_stage, diabetes, gout FROM user_profiles WHERE user_id = 1").fetchone()) == ("4", "type1", 0)
