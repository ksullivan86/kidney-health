"""Schema step 39 (``app/migrations/m039_log_food_index.py``): an index on ``log_entries(user_id, food_id, created_at)``.

A database at step 38 with a log gains the index and keeps every row and change; the step is safe to run twice; food search's
"last logged" read uses the index alone; a new database has it too."""
from __future__ import annotations

import sqlite3

from app import db, migrations
from app.migrations import m039_log_food_index as m039
from conftest import insert_users

NOW = "2026-12-07T10:00:00.000000Z"
LAST_LOGGED = "SELECT food_id, MAX(created_at) AS last_logged FROM log_entries WHERE user_id = ? GROUP BY food_id"


def _index_columns(conn: sqlite3.Connection) -> list[str]:
    return [r["name"] for r in conn.execute("PRAGMA index_info(log_user_food_created)")]


def test_step_39_follows_step_38():
    step = migrations.steps()[38]
    assert step.version == 39 and step.name == "m039_log_food_index" and step.atomic


def test_a_step_38_database_with_a_log_gains_the_index(tmp_path):
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:38]) == list(range(1, 39))
    insert_users(conn, [(1, "admin"), (2, "sam")])
    conn.execute("INSERT INTO foods (id, name, source, serving_desc, serving_g, created_at, updated_at, owner_user_id) "
                 "VALUES (100, 'Pudding', 'custom', '1 bowl', 150, ?, ?, 2)", (NOW, NOW))
    add = ("INSERT INTO log_entries (date, meal, food_id, food_name, servings, created_at, updated_at, user_id) "
           "VALUES (?, 'lunch', 100, 'Pudding', 1, ?, ?, ?)")
    for day in range(1, 29):
        stamp = f"2026-11-{day:02d}T12:00:00.000000Z"
        conn.execute(add, (f"2026-11-{day:02d}", stamp, stamp, 2))
    conn.execute(add, ("2026-11-03", NOW, NOW, 1))
    conn.commit()
    cur = conn.execute("SELECT * FROM log_entries ORDER BY id")
    old_columns = ", ".join(d[0] for d in cur.description)
    before = cur.fetchall()
    changes = conn.execute("SELECT COUNT(*) FROM sync_changes").fetchone()[0]
    assert _index_columns(conn) == []

    assert db.migrate(conn) == list(range(39, db.SCHEMA_VERSION + 1))
    m039.migrate(conn)  # again: nothing changes
    assert _index_columns(conn) == ["user_id", "food_id", "created_at"]
    # Later steps add columns, so compare the columns the rows had before.
    after = conn.execute(f"SELECT {old_columns} FROM log_entries ORDER BY id")
    assert [tuple(r) for r in after] == [tuple(r) for r in before]
    assert conn.execute("SELECT COUNT(*) FROM sync_changes").fetchone()[0] == changes
    plan = " ".join(r[3] for r in conn.execute("EXPLAIN QUERY PLAN " + LAST_LOGGED, (2,)))
    assert "COVERING INDEX log_user_food_created" in plan
    assert [tuple(r) for r in conn.execute(LAST_LOGGED, (2,))] == [(100, "2026-11-28T12:00:00.000000Z")]
    conn.close()


def test_a_new_database_has_the_index():
    conn = db.connect(":memory:")
    db.migrate(conn)
    assert _index_columns(conn) == ["user_id", "food_id", "created_at"]
    conn.close()
