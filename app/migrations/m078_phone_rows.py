"""Step 78: ``phone_rows``, which rows of the iPhone app are here already (design note 58; ``app/phone_rows.py``).

One small row for each pantry item, batch, prep, pot, shopping list or item the app sent when it was paired. Empty at first, and only an id is kept.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 78
DESCRIPTION = "phone_rows: a row the iPhone app sends is taken once"
DDL = """
CREATE TABLE IF NOT EXISTS phone_rows (
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind       TEXT NOT NULL CHECK (kind IN ('pantry', 'batch', 'prep', 'cook', 'list', 'item')),
    client_id  TEXT NOT NULL,
    row_id     INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, kind, client_id)
) WITHOUT ROWID;
"""
SCHEMA = ""  # references the users table, so everything runs below
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
