"""Schema step 78 (``app/migrations/m078_phone_rows.py``): ``phone_rows``, empty at first, safe to run twice, gone with the account."""
from __future__ import annotations

import sqlite3

import pytest

from app import db, migrations
from app.migrations import m078_phone_rows as m078
from conftest import insert_users


def test_a_step_77_database_gains_the_table_and_it_cascades(tmp_path):
    step = migrations.steps()[77]
    assert step.version == 78 and step.name == "m078_phone_rows" and step.atomic
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:77]) == list(range(1, 78))
    insert_users(conn, [(1, "admin"), (2, "sam")])
    assert db.migrate(conn) == list(range(78, db.SCHEMA_VERSION + 1))
    m078.migrate(conn)  # again: nothing changes
    add = "INSERT INTO phone_rows (user_id, kind, client_id, row_id, created_at) VALUES (?, ?, 'a', 1, 'now')"
    for user in (1, 2):
        conn.execute(add, (user, "pantry"))
    conn.execute(add, (1, "item"))  # the same id for another kind of row
    for bad in ((1, "pantry"), (1, "lab")):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(add, bad)
    conn.execute("DELETE FROM users WHERE id = 1")
    assert [tuple(r) for r in conn.execute("SELECT user_id, kind FROM phone_rows")] == [(2, "pantry")]
