"""Step 72: years of data from Whoop and Withings (design note 66).

* ``activity_days`` and ``activity_workouts`` gain what Whoop already sends with the permissions people gave: sleep stages, sleep need,
  breathing, blood oxygen, skin temperature, average heart rate, and a workout's heart rate, distance and minutes in each heart rate zone.
* ``body_composition``: what a Withings scale measures besides weight. It goes with the account.
* ``device_connections.history_before`` and ``history_done``: how far back the older data has been fetched (a Unix time), and whether all
  of it is here. A connection made before this step starts at the beginning, so older data comes in for it too.

Every new column is empty until the next fetch. Idempotent.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing, execute_script

VERSION = 72
DESCRIPTION = "more from Whoop and Withings (sleep stages, heart rate zones, body_composition) and how far back it was fetched"

DAY_COLUMNS = (("avg_hr", "INTEGER"), ("spo2_pct", "REAL"), ("skin_temp_c", "REAL"), ("respiratory_rate", "REAL"),
               ("light_minutes", "INTEGER"), ("deep_minutes", "INTEGER"), ("rem_minutes", "INTEGER"), ("awake_minutes", "INTEGER"),
               ("sleep_need_minutes", "INTEGER"), ("sleep_efficiency_pct", "INTEGER"), ("sleep_consistency_pct", "INTEGER"))
WORKOUT_COLUMNS = (("avg_hr", "INTEGER"), ("max_hr", "INTEGER"), ("distance_m", "INTEGER"),
                   ("zones", "TEXT"))  # minutes in heart rate zones 0 to 5: "2,10,14,8,3,0"

DDL = """
CREATE TABLE IF NOT EXISTS body_composition (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date TEXT NOT NULL,
  time TEXT NOT NULL,                          -- HH:MM, the person's clock
  fat_pct REAL,
  muscle_kg REAL,
  water_kg REAL,
  bone_kg REAL,
  source TEXT NOT NULL,                        -- withings
  source_key TEXT NOT NULL,                    -- withings:<grpid>:body
  created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS body_composition_user_key ON body_composition(user_id, source_key);
CREATE INDEX IF NOT EXISTS body_composition_user_date ON body_composition(user_id, date);
"""
SCHEMA = ""  # references tables made by earlier steps, so everything runs below
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
    for name, kind in DAY_COLUMNS:
        add_column_if_missing(conn, "activity_days", name, kind)
    for name, kind in WORKOUT_COLUMNS:
        add_column_if_missing(conn, "activity_workouts", name, kind)
    add_column_if_missing(conn, "device_connections", "history_before", "INTEGER")
    add_column_if_missing(conn, "device_connections", "history_done", "INTEGER NOT NULL DEFAULT 0")
