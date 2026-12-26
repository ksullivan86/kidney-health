"""Schema step 72 (``app/migrations/m072_years.py``): more from Whoop and Withings, and how far back it was fetched."""
from __future__ import annotations

from app import db, migrations
from app.migrations import m072_years as m072
from conftest import insert_users

NOW = "2026-12-26T10:00:00.000000Z"


def test_step_72_keeps_what_is_there_and_the_new_table_goes_with_the_account(tmp_path):
    step = migrations.steps()[71]
    assert step.version == 72 and step.name == "m072_years" and step.atomic
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:71]) == list(range(1, 72))
    insert_users(conn, [(1, "admin"), (2, "sam")])
    conn.execute("INSERT INTO activity_days (user_id, date, source, source_key, kcal, finished, created_at, updated_at) "
                 "VALUES (1, '2026-12-01', 'whoop', 'whoop:cycle:1', 2100, 1, ?, ?)", (NOW, NOW))
    conn.execute("INSERT INTO device_connections (user_id, provider, status, created_at, updated_at) VALUES (1, 'whoop', 'active', ?, ?)", (NOW, NOW))
    conn.commit()
    assert db.migrate(conn) == list(range(72, db.SCHEMA_VERSION + 1))
    m072.migrate(conn)  # again: nothing changes
    assert tuple(conn.execute("SELECT kcal, deep_minutes, spo2_pct FROM activity_days").fetchone()) == (2100, None, None)
    # Someone who connected before this step gets their older data too.
    assert tuple(conn.execute("SELECT history_before, history_done FROM device_connections").fetchone()) == (None, 0)
    for user in (1, 2):
        conn.execute("INSERT INTO body_composition (user_id, date, time, fat_pct, source, source_key, created_at) "
                     "VALUES (?, '2026-12-01', '07:00', 24.3, 'withings', 'withings:1:body', ?)", (user, NOW))
    conn.execute("DELETE FROM users WHERE id = 2")
    conn.commit()
    assert [tuple(r) for r in conn.execute("SELECT user_id FROM body_composition")] == [(1,)]
