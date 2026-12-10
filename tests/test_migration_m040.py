"""Schema step 40 (``app/migrations/m040_meal_making.py``): ``meal_making``, a saved meal's photo and making order.

A database at step 39 with saved meals gains the empty table and keeps every meal and change; the step is safe to run twice; a
row goes with its saved meal and with the account."""
from __future__ import annotations

from app import db, migrations
from app.migrations import m040_meal_making as m040
from conftest import insert_users

NOW = "2026-12-09T10:00:00.000000Z"


def test_step_40_follows_step_39():
    step = migrations.steps()[39]
    assert step.version == 40 and step.name == "m040_meal_making" and step.atomic


def test_a_step_39_database_with_saved_meals_gains_the_table(tmp_path):
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:39]) == list(range(1, 40))
    insert_users(conn, [(1, "admin"), (2, "sam")])
    for meal_id, user in ((10, 1), (11, 2)):
        conn.execute("INSERT INTO meal_templates (id, name, note, items_json, created_at, updated_at, user_id) VALUES (?, 'Oats', NULL, '[]', ?, ?, ?)",
                     (meal_id, NOW, NOW, user))
    conn.commit()
    before = [tuple(r) for r in conn.execute("SELECT * FROM meal_templates ORDER BY id")]
    changes = conn.execute("SELECT COUNT(*) FROM sync_changes").fetchone()[0]

    assert db.migrate(conn) == list(range(40, db.SCHEMA_VERSION + 1))
    m040.migrate(conn)  # again: nothing changes
    assert [tuple(r) for r in conn.execute("SELECT * FROM meal_templates ORDER BY id")] == before
    assert conn.execute("SELECT COUNT(*) FROM sync_changes").fetchone()[0] == changes
    assert conn.execute("SELECT COUNT(*) FROM meal_making").fetchone()[0] == 0

    for meal_id, user in ((10, 1), (11, 2)):
        conn.execute("INSERT INTO meal_making (meal_id, user_id, make_order_json, updated_at) VALUES (?, ?, '[1]', ?)", (meal_id, user, NOW))
    conn.execute("DELETE FROM meal_templates WHERE id = 10")
    conn.execute("DELETE FROM users WHERE id = 2")
    conn.commit()
    assert conn.execute("SELECT COUNT(*) FROM meal_making").fetchone()[0] == 0
