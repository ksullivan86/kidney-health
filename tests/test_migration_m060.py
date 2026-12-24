"""Schema step 60 (``app/migrations/m060_preps.py``): ``preps`` and ``prep_uses``.

A database at step 59 gains the empty tables; the step is safe to run twice; a prep and its containers go with the account, and a
prep stays, without its link, when its saved meal is deleted."""
from __future__ import annotations

import sqlite3

import pytest

from app import db, migrations
from app.migrations import m060_preps as m060
from conftest import insert_users

NOW = "2026-12-24T10:00:00.000000Z"


def test_step_60_follows_step_59():
    step = migrations.steps()[59]
    assert step.version == 60 and step.name == "m060_preps" and step.atomic


def test_a_step_59_database_gains_the_tables_and_they_cascade(tmp_path):
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:59]) == list(range(1, 60))
    insert_users(conn, [(1, "admin"), (2, "sam")])
    assert db.migrate(conn) == list(range(60, db.SCHEMA_VERSION + 1))
    m060.migrate(conn)  # again: nothing changes

    conn.execute("""INSERT INTO meal_templates (id, user_id, name, items_json, created_at, updated_at)
                    VALUES (7, 2, 'Oats', '[]', ?, ?)""", (NOW, NOW))
    add = """INSERT INTO preps (id, user_id, name, meal_id, items_json, containers, meal, place, created_at, updated_at)
             VALUES (?, ?, 'Oats', ?, '[]', ?, 'breakfast', ?, ?, ?)"""
    conn.execute(add, (1, 1, None, 5, "fridge", NOW, NOW))
    conn.execute(add, (2, 2, 7, 5, "freezer", NOW, NOW))
    for bad in ((3, 1, None, 0, "fridge"), (3, 1, None, 61, "fridge"), (3, 1, None, 5, "shelf")):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(add, (*bad, NOW, NOW))
    for prep, user in ((1, 1), (1, 2), (2, 2)):
        conn.execute("""INSERT INTO prep_uses (prep_id, user_id, date, meal, entries_json, created_at)
                        VALUES (?, ?, '2026-12-24', 'breakfast', '[]', ?)""", (prep, user, NOW))
    conn.execute("DELETE FROM meal_templates WHERE id = 7")
    assert conn.execute("SELECT meal_id FROM preps WHERE id = 2").fetchone()[0] is None
    conn.execute("DELETE FROM users WHERE id = 2")
    conn.commit()
    assert [tuple(r) for r in conn.execute("SELECT id FROM preps")] == [(1,)]
    assert [tuple(r) for r in conn.execute("SELECT prep_id, user_id FROM prep_uses")] == [(1, 1)]
