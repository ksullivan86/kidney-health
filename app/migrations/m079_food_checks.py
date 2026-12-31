"""Step 79: ``food_checks``, the Open Food Facts foods a person checked against the label (``app/food_checks.py``).

One row for each person and barcode. ``mark`` holds the numbers that were checked, so new numbers for the same product are not vouched
for by an old check. NULL: the person took the check back. Empty at first.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 79
DESCRIPTION = "food_checks: Open Food Facts foods a person checked against the label"
DDL = """
CREATE TABLE IF NOT EXISTS food_checks (
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    gtin       TEXT NOT NULL CHECK (length(gtin) = 14),
    mark       TEXT,
    checked_at TEXT NOT NULL,
    PRIMARY KEY (user_id, gtin)
) WITHOUT ROWID;
"""
SCHEMA = ""  # references the users table, so everything runs below
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
