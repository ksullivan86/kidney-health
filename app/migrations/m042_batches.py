"""Step 42: a cooked batch, such as a pot of soup, that bowls are logged from by weight (design note 43, "Cook a batch").

``batches`` holds, per person, what went into one pot and how much of it is left:

* ``items_json``: ``[{"food_id", "servings"}]``, every food that went in, as a saved meal keeps its items.
* ``total_g``: the weight of everything in the pot, water included. A bowl of ``g`` grams is ``g / total_g`` of every item.
* ``left_g``: what has not been served yet. It never goes below 0.
* ``meal_id``: the saved meal it was made from, kept only as a link; the batch stays when the saved meal is deleted.

The rows go with the account (``ON DELETE CASCADE``). Grams are kept to 0.1 g.

Idempotent: ``IF NOT EXISTS``.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 42
DESCRIPTION = "batches: a cooked pot that bowls are logged from by weight"

DDL = """
CREATE TABLE IF NOT EXISTS batches (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  meal_id INTEGER REFERENCES meal_templates(id) ON DELETE SET NULL,
  items_json TEXT NOT NULL,
  total_g REAL NOT NULL CHECK (total_g > 0),
  left_g REAL NOT NULL CHECK (left_g >= 0),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS batches_user ON batches(user_id);
"""
SCHEMA = ""  # references users and meal_templates (made by earlier steps), so everything runs below
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
