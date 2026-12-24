"""Step 62: who puts their recipes on the household's menu, which a Kitchen Wall shows (design note 44 §7; ``app/menu.py``).

``household_members.menu``: 1 shows the person's saved meals there, 0 does not. ``NULL``, the start, means the person has not
chosen: an owner's are shown, because an owner connects the wall, and anyone else's are not. Idempotent.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing

VERSION = 62
DESCRIPTION = "household_members.menu: whose recipes a Kitchen Wall's menu shows"
SCHEMA = ""  # changes a table made by an earlier step
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    add_column_if_missing(conn, "household_members", "menu", "INTEGER CHECK (menu IN (0, 1))")
