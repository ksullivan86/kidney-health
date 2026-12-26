"""Step 71: the peptide log (design note 65; ``app/peptides.py``).

``peptide_logs``: one row each time a person took a peptide, as they typed it. ``peptide_schedules``: how often they said they take it,
one row per name. Both go with the account (``ON DELETE CASCADE``). ``name_key`` is the name in lower case. Idempotent.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 71
DESCRIPTION = "peptide_logs and peptide_schedules: the peptide log"

DDL = """
CREATE TABLE IF NOT EXISTS peptide_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date TEXT NOT NULL,
  time TEXT,                                   -- HH:MM, the person's clock
  name TEXT NOT NULL,
  name_key TEXT NOT NULL,
  amount REAL NOT NULL CHECK (amount > 0),     -- as typed; the app never works one out
  unit TEXT NOT NULL,
  site TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '',
  client_id TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS peptide_logs_user_date ON peptide_logs(user_id, date);
CREATE UNIQUE INDEX IF NOT EXISTS peptide_logs_user_client ON peptide_logs(user_id, client_id) WHERE client_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS peptide_schedules (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name_key TEXT NOT NULL,
  every_days INTEGER NOT NULL CHECK (every_days BETWEEN 1 AND 365),
  updated_at TEXT NOT NULL,
  PRIMARY KEY (user_id, name_key)
);
"""
SCHEMA = ""  # references tables made by earlier steps, so everything runs below
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
