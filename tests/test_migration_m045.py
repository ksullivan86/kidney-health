"""Schema step 45 (``app/migrations/m045_kitchen_tokens.py``): ``kitchen_tokens``.

A database at step 44 gains the table; the step is safe to run twice; a token goes with its household and outlives the account of
the owner who made it."""
from __future__ import annotations

import sqlite3

import pytest

from app import db, migrations
from app.migrations import m045_kitchen_tokens as m045
from conftest import insert_users

NOW = "2026-12-14T10:00:00.000000Z"


def test_step_45_follows_step_44():
    step = migrations.steps()[44]
    assert step.version == 45 and step.name == "m045_kitchen_tokens" and step.atomic


def test_a_step_44_database_gains_the_tokens(tmp_path):
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:44]) == list(range(1, 45))
    insert_users(conn, [(1, "admin"), (2, "sam")])
    conn.commit()
    assert db.migrate(conn) == list(range(45, db.SCHEMA_VERSION + 1))
    m045.migrate(conn)  # again: nothing changes
    conn.execute("INSERT INTO households (id, name, created_at, updated_at) VALUES (5, 'Home', ?, ?)", (NOW, NOW))
    insert = """INSERT INTO kitchen_tokens (household_id, created_by, name, prefix, token_hash, can_change, created_at)
                VALUES (5, 2, 'Wall', 'khk_abcdefgh', ?, ?, ?)"""
    conn.execute(insert, ("a" * 64, 1, NOW))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(insert, ("a" * 64, 0, NOW))  # the same hash twice
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(insert, ("b" * 64, 2, NOW))  # can_change is 0 or 1
    conn.execute("DELETE FROM users WHERE id = 2")
    assert conn.execute("SELECT created_by FROM kitchen_tokens").fetchone()[0] is None
    conn.execute("DELETE FROM households WHERE id = 5")
    assert conn.execute("SELECT COUNT(*) FROM kitchen_tokens").fetchone()[0] == 0
