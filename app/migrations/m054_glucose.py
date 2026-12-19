"""Step 54: the blood sugar log (design note 54, owner 2026-12-19: "Log, chart and low/high colors").

``glucose_readings`` holds a person's readings in mg/dL. Readings only: no insulin, no medicines, no dose (CLAUDE.md).
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 54
DESCRIPTION = "glucose_readings: the blood sugar log"

SCHEMA = ""  # references users (created by step 3's migrate()), so everything runs below
ATOMIC = True
FOREIGN_KEY_CHECK = True

DDL = """
CREATE TABLE IF NOT EXISTS glucose_readings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date TEXT NOT NULL CHECK (length(date) = 10),                          -- YYYY-MM-DD, the person's day
  time TEXT CHECK (time IS NULL OR length(time) = 5),                    -- HH:MM on the person's clock, optional
  mg_dl REAL NOT NULL CHECK (mg_dl BETWEEN 20 AND 600),
  context TEXT NOT NULL CHECK (length(context) BETWEEN 1 AND 20),        -- fasting | before_meal | after_meal | bedtime | other
  note TEXT NOT NULL DEFAULT '' CHECK (length(note) <= 200),
  source TEXT NOT NULL DEFAULT 'manual',                                 -- manual | apple_health | import
  source_key TEXT,                                                       -- an import's de-duplication key
  client_id TEXT,                                                        -- the row's id on every device (note 39 §8.2)
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS glucose_user_date ON glucose_readings(user_id, date, id);
CREATE UNIQUE INDEX IF NOT EXISTS glucose_user_source_key ON glucose_readings(user_id, source_key) WHERE source_key IS NOT NULL;
"""


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
