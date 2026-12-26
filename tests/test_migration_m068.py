"""Schema step 68 (``app/migrations/m068_meal_offers.py``): ``meal_offers``.

A database at step 67 gains the empty table; the step is safe to run twice; an offer goes with either account and with the
household."""
from __future__ import annotations

from app import db, migrations
from app.migrations import m068_meal_offers as m068
from conftest import insert_users

NOW = "2026-12-26T10:00:00.000000Z"


def test_step_68_follows_step_67():
    step = migrations.steps()[67]
    assert step.version == 68 and step.name == "m068_meal_offers" and step.atomic


def test_a_step_67_database_gains_the_table_and_it_cascades(tmp_path):
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:67]) == list(range(1, 68))
    insert_users(conn, [(1, "admin"), (2, "sam"), (3, "kim")])
    assert db.migrate(conn) == list(range(68, db.SCHEMA_VERSION + 1))
    m068.migrate(conn)  # again: nothing changes
    for hid in (1, 2):
        conn.execute("INSERT INTO households (id, name, created_at, updated_at) VALUES (?, 'Home', ?, ?)", (hid, NOW, NOW))
    add = """INSERT INTO meal_offers (id, household_id, from_user_id, to_user_id, date, meal, items_json, created_at, expires_at)
             VALUES (?, ?, ?, ?, '2026-12-26', 'lunch', '[]', ?, ?)"""
    for row in ((1, 1, 1, 2), (2, 1, 2, 1), (3, 1, 1, 3), (4, 2, 1, 3)):
        conn.execute(add, (*row, NOW, NOW))
    conn.execute("DELETE FROM users WHERE id = 2")
    conn.execute("DELETE FROM households WHERE id = 2")
    conn.commit()
    assert [tuple(r) for r in conn.execute("SELECT id, state FROM meal_offers")] == [(3, "waiting")]
