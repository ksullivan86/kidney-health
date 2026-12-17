"""Step 48: homes, a pantry in each, and where the household is each day (design note 47).

* ``homes``: the places a household cooks in, such as a house and a lake cabin. ``position`` orders them; the first is the main
  home. Names are unique in a household.
* ``pantry_items.home_id``: the home an item is in. Set for every item in a household; empty for a pantry that is in no
  household. When a home goes, its items lose the link (``SET NULL``) and count as the main home's.
* ``household_days``: the home the household is at on a date. A date with no row is at the main home. The meal plan takes each
  day's home from here, so moving a trip moves its meals with it.

Every household that exists gets one home called "Home", and its pantry items are put in it.

Idempotent: ``IF NOT EXISTS``, the column is added only when it is missing, and a household that has a home gets no second one.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing, execute_script, utcnow

VERSION = 48
DESCRIPTION = "homes, pantry_items.home_id and household_days"

DDL = """
CREATE TABLE IF NOT EXISTS homes (
  id INTEGER PRIMARY KEY,
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  position INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE (household_id, name)
);
CREATE INDEX IF NOT EXISTS homes_household ON homes(household_id, position, id);
CREATE TABLE IF NOT EXISTS household_days (
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  date TEXT NOT NULL,                           -- YYYY-MM-DD
  home_id INTEGER NOT NULL REFERENCES homes(id) ON DELETE CASCADE,
  PRIMARY KEY (household_id, date)
);
"""
SCHEMA = ""  # alters pantry_items and references households (steps 41 and 43), so everything runs below
ATOMIC = True
FOREIGN_KEY_CHECK = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
    add_column_if_missing(conn, "pantry_items", "home_id", "INTEGER REFERENCES homes(id) ON DELETE SET NULL")
    now = utcnow()
    for (hid,) in conn.execute("SELECT id FROM households WHERE id NOT IN (SELECT household_id FROM homes)").fetchall():
        home = conn.execute("INSERT INTO homes (household_id, name, position, created_at, updated_at) VALUES (?, 'Home', 0, ?, ?)",
                            (hid, now, now)).lastrowid
        conn.execute("UPDATE pantry_items SET home_id = ? WHERE household_id = ? AND home_id IS NULL", (home, hid))
