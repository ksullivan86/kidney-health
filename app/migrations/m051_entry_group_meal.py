"""Step 51: which saved meal a one-item meal came from (design note 49, owner 2026-12-18: "show a thumbnail if the saved meal
has a photo").

* ``log_entries.group_meal_id``: the id of the person's saved meal that the entry's group was logged from, or NULL. Set only
  with a group. No foreign key: a saved meal that is deleted later leaves the number behind, and the meal's photo route then
  answers 404, so the screen shows no picture.

Every entry made before this step has none. Idempotent: the column is added only when missing.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing

VERSION = 51
DESCRIPTION = "log_entries.group_meal_id: the saved meal a one-item meal came from"

SCHEMA = ""  # alters log_entries, so it runs below
ATOMIC = True
FOREIGN_KEY_CHECK = False


def migrate(conn: sqlite3.Connection) -> None:
    add_column_if_missing(conn, "log_entries", "group_meal_id", "INTEGER CHECK (group_meal_id IS NULL OR group_meal_id > 0)")
