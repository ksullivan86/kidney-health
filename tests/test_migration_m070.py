"""Schema step 70 (``app/migrations/m070_more_active_days.py``): ``more_active_days``."""
from __future__ import annotations

import sqlite3

import pytest

from app import db, migrations
from app.migrations import m070_more_active_days as m070
from conftest import insert_users

NOW = "2026-12-26T10:00:00.000000Z"


def test_step_70_adds_the_table_and_it_goes_with_the_account(tmp_path):
    step = migrations.steps()[69]
    assert step.version == 70 and step.name == "m070_more_active_days" and step.atomic
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:69]) == list(range(1, 70))
    insert_users(conn, [(1, "admin"), (2, "sam")])
    assert db.migrate(conn) == list(range(70, db.SCHEMA_VERSION + 1))
    m070.migrate(conn)  # again: nothing changes
    add = "INSERT INTO more_active_days (user_id, date, level, updated_at) VALUES (?, '2026-12-26', ?, ?)"
    conn.execute(add, (1, 1, NOW))
    conn.execute(add, (2, 2, NOW))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO more_active_days (user_id, date, level, updated_at) VALUES (1, '2026-12-27', 3, ?)", (NOW,))
    conn.execute("DELETE FROM users WHERE id = 2")
    conn.commit()
    assert [tuple(r) for r in conn.execute("SELECT user_id, level FROM more_active_days")] == [(1, 1)]
