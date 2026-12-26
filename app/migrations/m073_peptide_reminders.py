"""Step 73: an optional reminder per peptide (design note 65; ``app/peptides.py``, ``app/reminders.py``).

``peptide_schedules`` gains the time of the reminder (null: none, the default), its time zone, and the day it last went out.
Safe to run twice.
"""
from __future__ import annotations

import sqlite3

VERSION = 73
DESCRIPTION = "peptide_schedules: an optional reminder"
SCHEMA = ""  # adds columns to a table made by an earlier step
ATOMIC = True

COLUMNS = (("remind_at", "TEXT"), ("remind_zone", "TEXT NOT NULL DEFAULT ''"), ("remind_sent_on", "TEXT"))


def migrate(conn: sqlite3.Connection) -> None:
    have = {r["name"] for r in conn.execute("PRAGMA table_info(peptide_schedules)").fetchall()}
    for name, kind in COLUMNS:
        if name not in have:
            conn.execute(f"ALTER TABLE peptide_schedules ADD COLUMN {name} {kind}")
