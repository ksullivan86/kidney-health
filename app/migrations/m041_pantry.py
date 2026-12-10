"""Step 41: the pantry (design note 41).

* ``pantry_items``: one row per thing on a shelf: its name, the food it is (or NULL), where it is kept, unopened packs and their
  size, grams left in the open pack, the empty container's weight, a best-before date and a barcode. ``link_app`` and ``link_id``
  name the Grocy product an item was brought in from, and ``link_unit`` is ``g`` or ``kg`` when Grocy counts it by weight. The food goes to NULL when it is deleted; the item stays.
* ``pantry_links``: the person's Grocy and Tandoor, one row per app: the address and the key sealed with the app's keyring (purpose
  ``pantry-link``, owner the person's id), and the last test and sync.

Both hang off ``users`` with ``ON DELETE CASCADE``. Idempotent: ``IF NOT EXISTS``.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 41
DESCRIPTION = "the pantry: pantry_items and pantry_links"

DDL = """
CREATE TABLE IF NOT EXISTS pantry_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  food_id INTEGER REFERENCES foods(id) ON DELETE SET NULL,
  place TEXT NOT NULL,                         -- cupboard | fridge | freezer
  packs INTEGER NOT NULL DEFAULT 0,            -- unopened packs
  pack_g REAL,                                 -- grams in one full pack
  open_g REAL,                                 -- grams left in the open pack; NULL when none is open
  tare_g REAL,                                 -- the empty container's weight
  best_before TEXT,                            -- YYYY-MM-DD
  barcode TEXT,
  link_app TEXT,                               -- grocy, when the item came from there
  link_id TEXT,                                -- the product's id in that app
  link_unit TEXT,                              -- g or kg when that app counts it by weight
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS pantry_items_user ON pantry_items(user_id, food_id);
CREATE TABLE IF NOT EXISTS pantry_links (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  app TEXT NOT NULL,                           -- grocy | tandoor
  base_url TEXT NOT NULL,
  key_enc BLOB,
  key_id TEXT,
  last_test_at TEXT,
  last_test_error TEXT,
  last_sync_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (user_id, app)
);
"""
SCHEMA = ""  # references users and foods (made by earlier steps), so everything runs below
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
