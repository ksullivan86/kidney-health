"""Step 61: cook together, one pot that several people of a household fill at the same time (design note 57).

``cooks``: a pot being cooked now. ``items_json``: ``[{"id", "food_id", "servings", "by"}]``. ``by`` is the id of the person who put
it in, or ``null`` for an ingredient of the recipe that nobody has added yet. ``next_item`` numbers the items, so an id is never used
twice. Finishing turns the row into a batch (step 42) and removes it.

``household_id`` and ``meal_id`` work as for a batch. The rows go with the account (``ON DELETE CASCADE``). Idempotent.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 61
DESCRIPTION = "cooks: a pot several people of a household fill together"

DDL = """
CREATE TABLE IF NOT EXISTS cooks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  household_id INTEGER REFERENCES households(id) ON DELETE SET NULL,
  name TEXT NOT NULL,
  meal_id INTEGER REFERENCES meal_templates(id) ON DELETE SET NULL,
  items_json TEXT NOT NULL,
  next_item INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS cooks_user ON cooks(user_id);
CREATE INDEX IF NOT EXISTS cooks_household ON cooks(household_id) WHERE household_id IS NOT NULL;
"""
SCHEMA = ""  # references tables made by earlier steps, so everything runs below
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
