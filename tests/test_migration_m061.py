"""Schema step 61 (``app/migrations/m061_cooks.py``): ``cooks``.

A database at step 60 gains the empty table; the step is safe to run twice; a pot goes with the account, and a
pot stays, without its link, when its saved meal is deleted."""
from __future__ import annotations

from app import db, migrations
from app.migrations import m061_cooks as m061
from conftest import insert_users

NOW = "2026-12-24T10:00:00.000000Z"


def test_step_61_follows_step_60():
    step = migrations.steps()[60]
    assert step.version == 61 and step.name == "m061_cooks" and step.atomic


def test_a_step_60_database_gains_the_table_and_it_cascades(tmp_path):
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:60]) == list(range(1, 61))
    insert_users(conn, [(1, "admin"), (2, "sam")])
    assert db.migrate(conn) == list(range(61, db.SCHEMA_VERSION + 1))
    m061.migrate(conn)  # again: nothing changes

    conn.execute("""INSERT INTO meal_templates (id, user_id, name, items_json, created_at, updated_at)
                    VALUES (7, 2, 'Oats', '[]', ?, ?)""", (NOW, NOW))
    add = """INSERT INTO cooks (id, user_id, name, meal_id, items_json, created_at, updated_at) VALUES (?, ?, 'Oats', ?, '[]', ?, ?)"""
    conn.execute(add, (1, 1, None, NOW, NOW))
    conn.execute(add, (2, 2, 7, NOW, NOW))
    conn.execute("DELETE FROM meal_templates WHERE id = 7")
    assert conn.execute("SELECT meal_id, next_item FROM cooks WHERE id = 2").fetchone()[:] == (None, 1)
    conn.execute("DELETE FROM users WHERE id = 2")
    conn.commit()
    assert [tuple(r) for r in conn.execute("SELECT id FROM cooks")] == [(1,)]
