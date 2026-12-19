"""Step 53: what was left of a logged food (design note 52, owner 2026-12-19: "log the weight of the fat that was left so it
could be subtracted from the meal").

``log_entries`` gains four columns, all NULL for an entry with nothing left:

* ``weighed_g``: the grams first logged, kept so Undo is exact;
* ``left_g``: the grams left;
* ``left_food_id``: the food that was left, or NULL for the same food. No foreign key: a food deleted later leaves the number
  behind, and the entry keeps its values;
* ``left_food_name``: that food's name at the time.

The entry's ``grams``, ``servings`` and nutrient columns hold the result. Idempotent: each column is added only when missing.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing

VERSION = 53
DESCRIPTION = "log_entries.weighed_g, left_g, left_food_id, left_food_name: what was left of a logged food"

SCHEMA = ""  # alters log_entries, so it runs below
ATOMIC = True
FOREIGN_KEY_CHECK = False


def migrate(conn: sqlite3.Connection) -> None:
    add_column_if_missing(conn, "log_entries", "weighed_g", "REAL CHECK (weighed_g IS NULL OR weighed_g > 0)")
    add_column_if_missing(conn, "log_entries", "left_g", "REAL CHECK (left_g IS NULL OR left_g > 0)")
    add_column_if_missing(conn, "log_entries", "left_food_id", "INTEGER CHECK (left_food_id IS NULL OR left_food_id > 0)")
    add_column_if_missing(conn, "log_entries", "left_food_name", "TEXT")
