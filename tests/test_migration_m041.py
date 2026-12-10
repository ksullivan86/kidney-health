"""Schema step 41 (``app/migrations/m041_pantry.py``): ``pantry_items`` and ``pantry_links``.

A database at step 40 with foods gains the empty tables and keeps every food; the step is safe to run twice; both tables go with the
account, and an item stays when its food is deleted."""
from __future__ import annotations

from app import db, migrations
from app.migrations import m041_pantry as m041
from conftest import insert_users

NOW = "2026-12-10T10:00:00.000000Z"


def test_step_41_follows_step_40():
    step = migrations.steps()[40]
    assert step.version == 41 and step.name == "m041_pantry" and step.atomic


def test_a_step_40_database_gains_the_tables_and_they_cascade(tmp_path):
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:40]) == list(range(1, 41))
    insert_users(conn, [(1, "admin"), (2, "sam")])
    foods_before = conn.execute("SELECT COUNT(*) FROM foods").fetchone()[0]
    assert db.migrate(conn) == list(range(41, db.SCHEMA_VERSION + 1))
    m041.migrate(conn)  # again: nothing changes
    assert conn.execute("SELECT COUNT(*) FROM foods").fetchone()[0] == foods_before
    assert conn.execute("SELECT COUNT(*) FROM pantry_items").fetchone()[0] == 0

    conn.execute("""INSERT INTO foods (id, name, source, serving_desc, serving_g, owner_user_id, created_at, updated_at)
                    VALUES (500, 'Oats', 'custom', '1 cup (80 g)', 80, 2, ?, ?)""", (NOW, NOW))
    for user in (1, 2):
        conn.execute("""INSERT INTO pantry_items (user_id, name, food_id, place, created_at, updated_at)
                        VALUES (?, 'Oats', ?, 'cupboard', ?, ?)""", (user, 500 if user == 2 else None, NOW, NOW))
        conn.execute("INSERT INTO pantry_links (user_id, app, base_url, created_at, updated_at) VALUES (?, 'grocy', 'https://g', ?, ?)",
                     (user, NOW, NOW))
    conn.execute("DELETE FROM foods WHERE id = 500")
    assert conn.execute("SELECT food_id FROM pantry_items WHERE user_id = 2").fetchone()[0] is None
    conn.execute("DELETE FROM users WHERE id = 2")
    conn.commit()
    assert conn.execute("SELECT COUNT(*) FROM pantry_items").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM pantry_links").fetchone()[0] == 1
