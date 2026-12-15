"""Schema step 42 (``app/migrations/m042_batches.py``): ``batches``.

A database at step 41 gains the empty table; the step is safe to run twice; a batch goes with the account and stays, without its
link, when its saved meal is deleted."""
from __future__ import annotations

import sqlite3

import pytest

from app import db, migrations
from app.migrations import m042_batches as m042
from conftest import insert_users

NOW = "2026-12-13T10:00:00.000000Z"


def test_step_42_follows_step_41():
    step = migrations.steps()[41]
    assert step.version == 42 and step.name == "m042_batches" and step.atomic


def test_a_step_41_database_gains_the_table_and_it_cascades(tmp_path):
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:41]) == list(range(1, 42))
    insert_users(conn, [(1, "admin"), (2, "sam")])
    assert db.migrate(conn) == list(range(42, db.SCHEMA_VERSION + 1))
    m042.migrate(conn)  # again: nothing changes
    assert conn.execute("SELECT COUNT(*) FROM batches").fetchone()[0] == 0

    conn.execute("""INSERT INTO meal_templates (id, user_id, name, items_json, created_at, updated_at)
                    VALUES (7, 2, 'Soup', '[]', ?, ?)""", (NOW, NOW))
    for user in (1, 2):
        conn.execute("""INSERT INTO batches (user_id, name, meal_id, items_json, total_g, left_g, created_at, updated_at)
                        VALUES (?, 'Soup', ?, '[]', 2000, 2000, ?, ?)""", (user, 7 if user == 2 else None, NOW, NOW))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("""INSERT INTO batches (user_id, name, items_json, total_g, left_g, created_at, updated_at)
                        VALUES (1, 'Empty', '[]', 0, 0, ?, ?)""", (NOW, NOW))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("""INSERT INTO batches (user_id, name, items_json, total_g, left_g, created_at, updated_at)
                        VALUES (1, 'Below', '[]', 10, -1, ?, ?)""", (NOW, NOW))
    conn.execute("DELETE FROM meal_templates WHERE id = 7")
    assert conn.execute("SELECT meal_id FROM batches WHERE user_id = 2").fetchone()[0] is None
    conn.execute("DELETE FROM users WHERE id = 2")
    conn.commit()
    assert conn.execute("SELECT COUNT(*) FROM batches").fetchone()[0] == 1
