"""Step 39: an index on ``log_entries(user_id, food_id, created_at)``.

Food search lists the foods a person logged most recently first (``app/foods.py`` ``search_foods``): it takes the latest
``created_at`` of each food in the person's log. With only ``(user_id, date)`` that read went through the whole log and sorted
it (18 ms a search on a five-year log); with this index it reads the index alone. Nothing else changes: no table, no value.

Idempotent: ``IF NOT EXISTS``. On a large log the first start takes a moment to build it.
"""
from __future__ import annotations

import sqlite3

VERSION = 39
DESCRIPTION = "an index on log_entries(user_id, food_id, created_at) for food search"

SCHEMA = ""  # user_id was added to log_entries by step 3's migrate(), so the index is made below
ATOMIC = True

INDEX = "CREATE INDEX IF NOT EXISTS log_user_food_created ON log_entries(user_id, food_id, created_at)"


def migrate(conn: sqlite3.Connection) -> None:
    conn.execute(INDEX)
