"""Step 50: log entries made together as one item (design note 49).

* ``log_entries.group_id``: a UUID shared by the entries of one shake, burger or other saved meal logged in one go, or NULL.
* ``log_entries.group_name``: the name the group shows, 1 to 80 characters, or NULL. Both are set or both are NULL (checked in
  code; SQLite cannot add a table CHECK to an existing table).
* An index on ``(user_id, group_id)`` for acting on a whole group.

Every entry made before this step has neither. Idempotent: columns are added only when missing.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing

VERSION = 50
DESCRIPTION = "log_entries.group_id and group_name: one item made of several foods"

SCHEMA = ""  # alters log_entries, so it runs below
ATOMIC = True
FOREIGN_KEY_CHECK = False


def migrate(conn: sqlite3.Connection) -> None:
    add_column_if_missing(conn, "log_entries", "group_id", "TEXT CHECK (group_id IS NULL OR length(group_id) = 36)")
    add_column_if_missing(conn, "log_entries", "group_name",
                          "TEXT CHECK (group_name IS NULL OR length(group_name) BETWEEN 1 AND 80)")
    conn.execute("CREATE INDEX IF NOT EXISTS log_user_group ON log_entries(user_id, group_id) WHERE group_id IS NOT NULL")
