"""Step 70: the days a person said they were more active (design note 28 §4.5).

``more_active_days``: one row per person and day, ``level`` 1 (a little more) or 2 (a lot more). It goes with the account
(``ON DELETE CASCADE``). Idempotent.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 70
DESCRIPTION = "more_active_days: days a person said they were more active"

DDL = """
CREATE TABLE IF NOT EXISTS more_active_days (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date TEXT NOT NULL,
  level INTEGER NOT NULL CHECK (level IN (1, 2)),
  updated_at TEXT NOT NULL,
  PRIMARY KEY (user_id, date)
);
"""
SCHEMA = ""  # references tables made by earlier steps, so everything runs below
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
