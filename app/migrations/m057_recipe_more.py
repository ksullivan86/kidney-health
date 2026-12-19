"""Step 57: more for the recipe book (design note 55, step 2).

* ``recipe_details`` gains ``notes`` (the person's own kitchen notes, up to 2000 characters), ``want_to_try`` (0 or 1) and
  ``lines_json``: one entry per food of the saved meal, in its order, ``{"section": ..., "note": ...}``, so "3 cloves, crushed"
  and "For the sauce" keep their words while the saved meal keeps the food and the amount.
* ``recipe_collections``: the person's own groups of recipes ("Weeknight", "Lake house"), with an order.
* ``recipe_collection_meals``: which recipes are in which collection.

All of it is the person's own and goes with the saved meal or the account (``ON DELETE CASCADE``).
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing, execute_script, table_exists

VERSION = 57
DESCRIPTION = "recipe notes, want to try, ingredient sections and notes, and recipe collections"

SCHEMA = ""  # changes a table of step 56 and references earlier ones, so everything runs below
ATOMIC = True
FOREIGN_KEY_CHECK = True

DDL = """
CREATE TABLE IF NOT EXISTS recipe_collections (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 40),
  position INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS recipe_collections_user ON recipe_collections(user_id, position);

CREATE TABLE IF NOT EXISTS recipe_collection_meals (
  collection_id INTEGER NOT NULL REFERENCES recipe_collections(id) ON DELETE CASCADE,
  meal_id INTEGER NOT NULL REFERENCES meal_templates(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  PRIMARY KEY (collection_id, meal_id)
);
CREATE INDEX IF NOT EXISTS recipe_collection_meals_meal ON recipe_collection_meals(user_id, meal_id);
"""

COLUMNS = (
    ("notes", "TEXT NOT NULL DEFAULT '' CHECK (length(notes) <= 2000)"),
    ("want_to_try", "INTEGER NOT NULL DEFAULT 0 CHECK (want_to_try IN (0, 1))"),
    ("lines_json", "TEXT NOT NULL DEFAULT '[]' CHECK (length(lines_json) <= 40000)"),
)


def migrate(conn: sqlite3.Connection) -> None:
    if table_exists(conn, "recipe_details"):
        for name, decl in COLUMNS:
            add_column_if_missing(conn, "recipe_details", name, decl)
    execute_script(conn, DDL)
