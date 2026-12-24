"""Step 60: meal prep, containers made ahead and eaten one at a time (design note 56).

``preps``: one meal split over ``containers``.

* ``items_json``: ``[{"food_id", "servings", "later"}]``, what one container holds. ``later`` foods are added on the day.
* ``made_at``: when the containers were filled, or NULL while it is still to prep. ``prep_on``: the day it is meant for.
* ``gone``: containers thrown out or given away.
* ``household_id``: the household it is shared with, as a batch is. ``meal_id``: the saved meal it came from, only a link.

``prep_uses``: one container on one person's day. ``entries_json`` lists the ``client_id`` of each log entry made for it. Whether
it is planned or eaten is read from those entries, so marking, changing or deleting them on Today is all it takes.

The rows go with the account (``ON DELETE CASCADE``). Idempotent: ``IF NOT EXISTS``.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 60
DESCRIPTION = "preps and prep_uses: containers made ahead and eaten one at a time"

DDL = """
CREATE TABLE IF NOT EXISTS preps (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  household_id INTEGER REFERENCES households(id) ON DELETE SET NULL,
  name TEXT NOT NULL,
  meal_id INTEGER REFERENCES meal_templates(id) ON DELETE SET NULL,
  items_json TEXT NOT NULL,
  containers INTEGER NOT NULL CHECK (containers BETWEEN 1 AND 60),
  gone INTEGER NOT NULL DEFAULT 0 CHECK (gone >= 0),
  meal TEXT NOT NULL,
  place TEXT NOT NULL CHECK (place IN ('fridge', 'freezer', 'cupboard')),
  prep_on TEXT,
  best_before TEXT,
  made_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS preps_user ON preps(user_id);
CREATE INDEX IF NOT EXISTS preps_household ON preps(household_id) WHERE household_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS prep_uses (
  id INTEGER PRIMARY KEY,
  prep_id INTEGER NOT NULL REFERENCES preps(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date TEXT NOT NULL,
  meal TEXT NOT NULL,
  entries_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS prep_uses_prep ON prep_uses(prep_id);
"""
SCHEMA = ""  # references tables made by earlier steps, so everything runs below
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
