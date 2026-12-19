"""Step 56: the recipe book (design note 53 §10, step 8).

A recipe is still a saved meal that makes more than one serving (step 21: ``servings_made``, ``steps_json``, ``source_url``;
step 40: its photo). This step adds what a recipe book needs beyond that, in tables of their own so that changing them is not a
change of the saved meal (no row version, no sync change):

* ``recipe_details``: prep and cook minutes, tags, a rating from 1 to 5 and a favourite mark, one row per saved meal;
* ``recipe_cooks``: each time the person cooked it, with the day and the servings made, for "Cooked it" and "last made".

Both go with the saved meal (``ON DELETE CASCADE``) and with the account.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 56
DESCRIPTION = "recipe_details and recipe_cooks: times, tags, rating, favourite and a cooked history for recipes"

SCHEMA = ""  # references users and meal_templates (made by earlier steps), so everything runs below
ATOMIC = True
FOREIGN_KEY_CHECK = True

DDL = """
CREATE TABLE IF NOT EXISTS recipe_details (
  meal_id INTEGER PRIMARY KEY REFERENCES meal_templates(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  prep_min INTEGER CHECK (prep_min IS NULL OR prep_min BETWEEN 0 AND 1440),
  cook_min INTEGER CHECK (cook_min IS NULL OR cook_min BETWEEN 0 AND 4320),
  tags_json TEXT NOT NULL DEFAULT '[]' CHECK (length(tags_json) <= 600),  -- a JSON list of short tags: "dinner", "soup"
  rating INTEGER CHECK (rating IS NULL OR rating BETWEEN 1 AND 5),
  favourite INTEGER NOT NULL DEFAULT 0 CHECK (favourite IN (0, 1)),
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS recipe_details_user ON recipe_details(user_id);

CREATE TABLE IF NOT EXISTS recipe_cooks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  meal_id INTEGER NOT NULL REFERENCES meal_templates(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  cooked_on TEXT NOT NULL CHECK (length(cooked_on) = 10),                -- the person's local day, YYYY-MM-DD
  servings REAL NOT NULL CHECK (servings > 0 AND servings <= 100),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS recipe_cooks_meal ON recipe_cooks(user_id, meal_id, cooked_on);
"""


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
