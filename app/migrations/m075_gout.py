"""Step 75: gout in the profile (design note 69).

``user_profiles.gout``: 1 when the person said they have gout, else 0. Idempotent.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing

VERSION = 75
DESCRIPTION = "user_profiles.gout: the person has gout"
SCHEMA = ""
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    add_column_if_missing(conn, "user_profiles", "gout", "INTEGER NOT NULL DEFAULT 0")
