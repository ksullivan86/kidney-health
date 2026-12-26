"""Schema step 71 (``app/migrations/m071_peptides.py``): ``peptide_logs`` and ``peptide_schedules``."""
from __future__ import annotations

import sqlite3

import pytest

from app import db, migrations
from app.migrations import m071_peptides as m071
from conftest import insert_users

NOW = "2026-12-26T10:00:00.000000Z"


def test_step_71_adds_the_tables_and_they_go_with_the_account(tmp_path):
    step = migrations.steps()[70]
    assert step.version == 71 and step.name == "m071_peptides" and step.atomic
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:70]) == list(range(1, 71))
    insert_users(conn, [(1, "admin"), (2, "sam")])
    assert db.migrate(conn) == list(range(71, db.SCHEMA_VERSION + 1))
    m071.migrate(conn)  # again: nothing changes
    add = "INSERT INTO peptide_logs (user_id, date, name, name_key, amount, unit, client_id, created_at, updated_at) VALUES (?, '2026-12-26', 'A', 'a', ?, 'mg', ?, ?, ?)"
    every = "INSERT INTO peptide_schedules (user_id, name_key, every_days, updated_at) VALUES (?, 'a', ?, ?)"
    for user in (1, 2):
        conn.execute(add, (user, 1.5, "x", NOW, NOW))
        conn.execute(every, (user, 7, NOW))
    for sql, values in ((add, (1, 0, None, NOW, NOW)), (add, (1, 1, "x", NOW, NOW)), (every, (1, 3, NOW))):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(sql, values)
    conn.execute("DELETE FROM users WHERE id = 2")
    conn.commit()
    for table in ("peptide_logs", "peptide_schedules"):
        assert [tuple(r) for r in conn.execute(f"SELECT user_id FROM {table}")] == [(1,)]
