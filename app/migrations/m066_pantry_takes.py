"""Step 66: what a logged food took out of the pantry, and when an item was last weighed (design note 41; ``app/pantry.py``).

* ``pantry_takes``: for a log entry, named by its ``client_id``, how much came out of which pantry item: ``changes_json`` is
  ``[{"id", "grams"}]``. Changing the entry's amount or deleting it puts the stock right. Only the person's own rows are read.
* ``pantry_items.weighed_at``: when someone last weighed the item, or NULL.

Safe to run twice.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing

VERSION = 66
DESCRIPTION = "pantry_takes and pantry_items.weighed_at: a logged food's grams out of the pantry"
SCHEMA = ""  # also alters pantry_items, so it runs below
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS pantry_takes (
               user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
               client_id TEXT NOT NULL,
               changes_json TEXT NOT NULL,
               created_at TEXT NOT NULL,
               PRIMARY KEY (user_id, client_id)
           )"""
    )
    add_column_if_missing(conn, "pantry_items", "weighed_at", "TEXT")
