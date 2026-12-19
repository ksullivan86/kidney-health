"""Step 58: what was bought stays known (design note 55, step 3).

``shopping_items`` gains ``cleared_at``. "Clear ticked" and "Put ticked in the pantry" used to delete the ticked rows; now they
set ``cleared_at`` and the rows leave the list but stay, so **Buy again** can offer what the person buys most and the add box
can suggest it. Only the newest :data:`app.shopping_lists.KEEP_CLEARED` cleared rows of a list are kept. The rows go with their
list (``ON DELETE CASCADE``), as before.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing, execute_script, table_exists

VERSION = 58
DESCRIPTION = "shopping items: cleared rows are kept for Buy again"

SCHEMA = ""  # changes a table of step 55, so everything runs below
ATOMIC = True
FOREIGN_KEY_CHECK = False


def migrate(conn: sqlite3.Connection) -> None:
    if not table_exists(conn, "shopping_items"):
        return
    add_column_if_missing(conn, "shopping_items", "cleared_at", "TEXT")
    execute_script(conn, "CREATE INDEX IF NOT EXISTS shopping_items_open ON shopping_items(list_id, cleared_at);")
