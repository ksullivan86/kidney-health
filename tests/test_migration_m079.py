"""Schema step 79 (``app/migrations/m079_food_checks.py``): ``food_checks``, empty at first, safe to run twice, gone with the account."""
from __future__ import annotations

import sqlite3

import pytest

from app import db, migrations
from app.migrations import m079_food_checks as m079
from conftest import insert_users


def test_a_step_78_database_gains_the_table_and_it_cascades(tmp_path):
    step = migrations.steps()[78]
    assert step.version == 79 and step.name == "m079_food_checks" and step.atomic
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:78]) == list(range(1, 79))
    insert_users(conn, [(1, "admin"), (2, "sam")])
    assert db.migrate(conn) == list(range(79, db.SCHEMA_VERSION + 1))
    m079.migrate(conn)  # again: nothing changes
    add = "INSERT INTO food_checks (user_id, gtin, mark, checked_at) VALUES (?, ?, '1.-', 'now')"
    for user in (1, 2):
        conn.execute(add, (user, "00643843717157"))
    for bad in ((1, "00643843717157"), (1, "123")):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(add, bad)
    conn.execute("DELETE FROM users WHERE id = 1")
    assert [r[0] for r in conn.execute("SELECT user_id FROM food_checks")] == [2]
