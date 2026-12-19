"""Step 55: stored shopping lists (design note 53 §2 and §10, step 2).

``shopping_lists`` holds a person's lists. A list with a ``household_id`` is a **Household** list that everyone in that
household sees and changes; one without is **Just me**. ``shopping_items`` holds the rows of a list, with who added them.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 55
DESCRIPTION = "shopping_lists and shopping_items: stored shopping lists, Household or Just me"

SCHEMA = ""  # references users and households (created by earlier migrate() steps), so everything runs below
ATOMIC = True
FOREIGN_KEY_CHECK = True

DDL = """
CREATE TABLE IF NOT EXISTS shopping_lists (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,          -- who made it (a Household list passes on when they leave)
  household_id INTEGER REFERENCES households(id) ON DELETE SET NULL,       -- set: Household; NULL: Just me
  name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 40),
  position INTEGER NOT NULL DEFAULT 0,
  client_id TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS shopping_lists_user ON shopping_lists(user_id, household_id);
CREATE INDEX IF NOT EXISTS shopping_lists_household ON shopping_lists(household_id) WHERE household_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS shopping_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  list_id INTEGER NOT NULL REFERENCES shopping_lists(id) ON DELETE CASCADE,
  name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
  amount TEXT NOT NULL DEFAULT '' CHECK (length(amount) <= 40),           -- free text: "2", "500 g", "1 bag"
  note TEXT NOT NULL DEFAULT '' CHECK (length(note) <= 120),
  food_id INTEGER REFERENCES foods(id) ON DELETE SET NULL,
  aisle TEXT NOT NULL DEFAULT 'other' CHECK (length(aisle) BETWEEN 1 AND 20),
  added_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
  ticked INTEGER NOT NULL DEFAULT 0 CHECK (ticked IN (0, 1)),
  ticked_at TEXT,
  client_id TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS shopping_items_list ON shopping_items(list_id, ticked, id);
"""


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
