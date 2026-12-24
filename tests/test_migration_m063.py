"""Schema step 63 (``app/migrations/m063_prep_reminder.py``): the reminder kind ``meal_prep``; the reminders already there stay."""
from __future__ import annotations

import sqlite3

import pytest

from app import db, migrations
from app.migrations import m063_prep_reminder as m063
from conftest import insert_users

NOW = "2026-12-24T10:00:00.000000Z"


def test_reminders_stay_and_the_new_kind_is_allowed(tmp_path):
    assert migrations.steps()[62].version == 63 and migrations.steps()[62].atomic
    conn = db.connect(tmp_path / "kidney.db")
    db.migrate(conn, migrations.steps()[:62])
    insert_users(conn, [(1, "admin"), (2, "sam")])
    add = "INSERT INTO reminders (id, user_id, kind, meal, time_local, days, created_at) VALUES (?, ?, ?, ?, '12:00', ?, ?)"
    conn.execute(add, (7, 2, "log_meal", "lunch", 31, NOW))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(add, (8, 2, "meal_prep", None, 64, NOW))
    conn.commit()
    assert db.migrate(conn) == list(range(63, db.SCHEMA_VERSION + 1))
    m063.migrate(conn)  # again: nothing changes
    conn.execute(add, (8, 2, "meal_prep", None, 64, NOW))
    assert [tuple(r) for r in conn.execute("SELECT id, kind, meal, days, enabled FROM reminders ORDER BY id")] == \
        [(7, "log_meal", "lunch", 31, 1), (8, "meal_prep", None, 64, 1)]
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(add, (9, 2, "insulin", None, 64, NOW))
    conn.execute("DELETE FROM users WHERE id = 2")
    assert conn.execute("SELECT COUNT(*) FROM reminders").fetchone()[0] == 0
