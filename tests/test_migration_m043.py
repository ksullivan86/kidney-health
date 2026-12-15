"""Schema step 43 (``app/migrations/m043_households.py``): households, their members and codes, and ``household_id`` on the
pantry and batches.

A database at step 42 gains the tables and the columns with its rows untouched; the step is safe to run twice; a person is in one
household at most; members and codes go with the household and the account; deleting a household leaves the rows in no household."""
from __future__ import annotations

import sqlite3

import pytest

from app import db, migrations
from app.migrations import m043_households as m043
from conftest import insert_users

NOW = "2026-12-14T10:00:00.000000Z"


def test_step_43_follows_step_42():
    step = migrations.steps()[42]
    assert step.version == 43 and step.name == "m043_households" and step.atomic


def test_a_step_42_database_gains_the_tables_and_they_cascade(tmp_path):
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:42]) == list(range(1, 43))
    insert_users(conn, [(1, "admin"), (2, "sam"), (3, "kim")])
    conn.execute("""INSERT INTO pantry_items (user_id, name, place, created_at, updated_at) VALUES (2, 'Oats', 'cupboard', ?, ?)""",
                 (NOW, NOW))
    conn.execute("""INSERT INTO batches (user_id, name, items_json, total_g, left_g, created_at, updated_at)
                    VALUES (2, 'Soup', '[]', 2000, 2000, ?, ?)""", (NOW, NOW))
    conn.commit()
    assert db.migrate(conn) == list(range(43, db.SCHEMA_VERSION + 1))
    m043.migrate(conn)  # again: nothing changes
    assert conn.execute("SELECT household_id FROM pantry_items").fetchone()[0] is None
    assert conn.execute("SELECT household_id FROM batches").fetchone()[0] is None

    conn.execute("INSERT INTO households (id, name, created_at, updated_at) VALUES (5, 'Home', ?, ?)", (NOW, NOW))
    conn.execute("INSERT INTO households (id, name, created_at, updated_at) VALUES (6, 'Away', ?, ?)", (NOW, NOW))
    for user, role in ((1, "owner"), (2, "member"), (3, "member")):
        conn.execute("INSERT INTO household_members (household_id, user_id, role, joined_at) VALUES (5, ?, ?, ?)", (user, role, NOW))
    with pytest.raises(sqlite3.IntegrityError):  # one household each
        conn.execute("INSERT INTO household_members (household_id, user_id, role, joined_at) VALUES (6, 2, 'member', ?)", (NOW,))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE household_members SET role = 'boss' WHERE user_id = 2")
    conn.execute("""INSERT INTO household_invites (household_id, created_by, code_hash, created_at, expires_at)
                    VALUES (5, 1, x'00', ?, ?)""", (NOW, NOW))
    conn.execute("UPDATE pantry_items SET household_id = 5")
    conn.execute("UPDATE batches SET household_id = 5")

    conn.execute("DELETE FROM users WHERE id = 3")
    assert conn.execute("SELECT COUNT(*) FROM household_members").fetchone()[0] == 2
    conn.execute("DELETE FROM users WHERE id = 1")
    assert conn.execute("SELECT COUNT(*) FROM household_invites").fetchone()[0] == 0
    conn.execute("DELETE FROM households WHERE id = 5")
    conn.commit()
    assert conn.execute("SELECT COUNT(*) FROM household_members").fetchone()[0] == 0
    assert conn.execute("SELECT household_id FROM pantry_items").fetchone()[0] is None
    assert conn.execute("SELECT household_id FROM batches").fetchone()[0] is None
    assert conn.execute("SELECT COUNT(*) FROM pantry_items WHERE user_id = 2").fetchone()[0] == 1
