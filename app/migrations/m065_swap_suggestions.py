"""Step 65: a food swap as a suggestion (design notes 21 §2 and 29 §5; ``app/care_suggestions.py``).

``care_suggestions`` gains ``swap_json``: the planned food the suggestion would replace, ``{entry_id, food_id, name, servings,
serving_desc}`` as it was when it was sent. ``NULL`` for a meal suggestion, so every suggestion already there stays what it was.
Safe to run twice.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing

VERSION = 65
DESCRIPTION = "care_suggestions.swap_json: the planned food a suggested swap replaces"
SCHEMA = ""  # alters a table made by an earlier step
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    add_column_if_missing(conn, "care_suggestions", "swap_json", "TEXT")
