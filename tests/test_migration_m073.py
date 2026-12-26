"""Schema step 73 (``app/migrations/m073_peptide_reminders.py``): an optional reminder per peptide, off for everyone who has a schedule."""
from __future__ import annotations

from app import db, migrations
from app.migrations import m073_peptide_reminders as m073
from conftest import insert_users


def test_step_73_keeps_schedules_and_turns_nothing_on(tmp_path):
    step = migrations.steps()[72]
    assert step.version == 73 and step.name == "m073_peptide_reminders" and step.atomic
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:72]) == list(range(1, 73))
    insert_users(conn, [(1, "admin")])
    conn.execute("INSERT INTO peptide_schedules (user_id, name_key, every_days, updated_at) VALUES (1, 'bpc-157', 3, '2026-12-26T10:00:00Z')")
    conn.commit()
    assert db.migrate(conn) == list(range(73, db.SCHEMA_VERSION + 1))
    m073.migrate(conn)  # again: nothing changes
    row = conn.execute("SELECT every_days, remind_at, remind_zone, remind_sent_on FROM peptide_schedules").fetchone()
    assert tuple(row) == (3, None, "", None)
