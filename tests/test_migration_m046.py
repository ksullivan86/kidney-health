"""Schema step 46 (``app/migrations/m046_kitchen_changes.py``): ``kitchen_changes`` and its triggers.

A database at step 45 gains the feed, seeded with the household's pantry items and planned meals; a person's own pantry item is
not in it; a change replaces the row's earlier change; a deletion and an item that leaves the household are tombstones; the rows go
with the household; the step is safe to run twice."""
from __future__ import annotations

from app import db, migrations
from app.migrations import m046_kitchen_changes as m046
from conftest import insert_users

NOW = "2026-12-15T10:00:00.000000Z"


def test_step_46_follows_step_45():
    step = migrations.steps()[45]
    assert step.version == 46 and step.name == "m046_kitchen_changes" and step.atomic


def feed(conn):
    return [tuple(r) for r in conn.execute("SELECT household_id, kind, row_id, deleted FROM kitchen_changes ORDER BY id")]


def test_a_step_45_database_gains_the_feed(tmp_path):
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:45]) == list(range(1, 46))
    insert_users(conn, [(1, "admin"), (2, "sam")])
    conn.execute("INSERT INTO households (id, name, created_at, updated_at) VALUES (5, 'Home', ?, ?)", (NOW, NOW))
    add = """INSERT INTO pantry_items (id, user_id, household_id, name, place, packs, created_at, updated_at)
             VALUES (?, ?, ?, ?, 'cupboard', 1, ?, ?)"""
    conn.execute(add, (1, 1, 5, "Rice", NOW, NOW))
    conn.execute(add, (2, 2, None, "Sam's own tea", NOW, NOW))
    conn.execute("""INSERT INTO household_plan (id, household_id, date, meal, name, servings, created_at, updated_at)
                    VALUES (7, 5, '2026-12-15', 'dinner', 'Soup', 2, ?, ?)""", (NOW, NOW))
    conn.commit()
    assert db.migrate(conn, migrations.steps()[:46]) == [46]  # step 48 puts each item in a home, which is a change too
    m046.migrate(conn)  # again: nothing changes
    assert feed(conn) == [(5, "pantry", 1, 0), (5, "plan", 7, 0)]
    conn.execute("UPDATE pantry_items SET packs = 2 WHERE id = 1")
    conn.execute("UPDATE pantry_items SET packs = 2 WHERE id = 2")  # a person's own: not in the feed
    assert feed(conn) == [(5, "plan", 7, 0), (5, "pantry", 1, 0)]
    conn.execute("UPDATE pantry_items SET household_id = NULL WHERE id = 1")  # leaves the household
    conn.execute("DELETE FROM household_plan WHERE id = 7")
    assert feed(conn) == [(5, "pantry", 1, 1), (5, "plan", 7, 1)]
    conn.execute("DELETE FROM households WHERE id = 5")
    assert feed(conn) == []
