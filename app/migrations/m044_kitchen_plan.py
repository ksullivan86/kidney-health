"""Step 44: pantry amounts in millilitres or pieces, and the household's meal plan (design note 44 §2.1 and §4).

* ``pantry_items.unit``: ``g`` (every item until now), ``ml`` or ``pcs``. It says what ``pack_g``, ``open_g`` and the shown amount
  on hand count. Only ``g`` items are taken out of stock by weight.
* ``household_plan``: what the household is cooking: a date, a meal, and either a saved meal (``meal_id``) or a food
  (``food_id``), with servings and a note. ``cooked_at`` is set once when it is cooked and its grams come out of the pantry. Each
  person logs their own share from it; nothing here is in anyone's log. ``added_by`` is the person who planned it.

The plan goes with the household (``ON DELETE CASCADE``). A deleted saved meal or food leaves the row without it (``SET NULL``),
so the wall can show that something was planned and is gone. ``added_by`` goes to NULL with the account.

Idempotent: ``IF NOT EXISTS``, and the column is added only when it is missing.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing, execute_script

VERSION = 44
DESCRIPTION = "pantry_items.unit (g, ml, pcs) and household_plan"

DDL = """
CREATE TABLE IF NOT EXISTS household_plan (
  id INTEGER PRIMARY KEY,
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  date TEXT NOT NULL,                           -- YYYY-MM-DD
  meal TEXT NOT NULL CHECK (meal IN ('breakfast', 'lunch', 'dinner', 'snack')),
  meal_id INTEGER REFERENCES meal_templates(id) ON DELETE SET NULL,
  food_id INTEGER REFERENCES foods(id) ON DELETE SET NULL,
  name TEXT NOT NULL,                           -- the saved meal's or food's name when it was planned
  servings REAL NOT NULL CHECK (servings > 0),
  note TEXT NOT NULL DEFAULT '',
  added_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
  cooked_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS household_plan_day ON household_plan(household_id, date, meal);
"""
SCHEMA = ""  # alters pantry_items and references households (steps 41 and 43), so everything runs below
ATOMIC = True
FOREIGN_KEY_CHECK = True


def migrate(conn: sqlite3.Connection) -> None:
    add_column_if_missing(conn, "pantry_items", "unit", "TEXT NOT NULL DEFAULT 'g' CHECK (unit IN ('g', 'ml', 'pcs'))")
    execute_script(conn, DDL)
