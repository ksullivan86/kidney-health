"""Schema step 48 (``app/migrations/m048_homes.py``): homes, ``pantry_items.home_id`` and ``household_days``.

A database at step 47 gets one home called "Home" for each household, with the household's items in it; a pantry in no household
has no home. The step is safe to run twice."""
from __future__ import annotations

from app import db, migrations
from app.migrations import m048_homes as m048
from conftest import insert_users

NOW = "2026-12-17T10:00:00.000000Z"


def test_step_48_follows_step_47():
    step = migrations.steps()[47]
    assert step.version == 48 and step.name == "m048_homes" and step.atomic


def test_a_step_47_database_gets_a_home_for_each_household(tmp_path):
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:47]) == list(range(1, 48))
    insert_users(conn, [(1, "admin"), (2, "sam")])
    conn.execute("INSERT INTO households (id, name, created_at, updated_at) VALUES (5, 'The Smiths', ?, ?)", (NOW, NOW))
    for user, household, name in ((1, 5, "Rice"), (2, None, "Tea")):
        conn.execute("""INSERT INTO pantry_items (user_id, household_id, name, place, created_at, updated_at)
                        VALUES (?, ?, ?, 'cupboard', ?, ?)""", (user, household, name, NOW, NOW))
    conn.commit()
    assert db.migrate(conn) == list(range(48, db.SCHEMA_VERSION + 1))
    m048.migrate(conn)  # again: nothing changes
    assert [tuple(r) for r in conn.execute("SELECT household_id, name, position FROM homes")] == [(5, "Home", 0)]
    home = conn.execute("SELECT id FROM homes").fetchone()[0]
    assert dict(conn.execute("SELECT name, home_id FROM pantry_items").fetchall()) == {"Rice": home, "Tea": None}
