"""Step 47: a Kitchen Wall token set by the server (design note 44 §3).

* ``kitchen_tokens.from_server``: 1 for the token the server's operator gives in ``KITCHEN_WALL_TOKEN_FILE``. The server keeps
  that row in step with its settings at each start: it adds it, moves it to the named household, changes ``can_change``, and
  deletes it when the setting is gone or holds another token. An owner cannot remove it in Settings, and it does not count toward
  the household's limit of tokens. Every token made in Settings has 0.

Idempotent: the column is added only when it is missing.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing

VERSION = 47
DESCRIPTION = "kitchen_tokens.from_server: a Kitchen Wall token set by the server"

SCHEMA = ""  # alters kitchen_tokens (step 45), so it runs below
ATOMIC = True
FOREIGN_KEY_CHECK = False


def migrate(conn: sqlite3.Connection) -> None:
    add_column_if_missing(conn, "kitchen_tokens", "from_server", "INTEGER NOT NULL DEFAULT 0 CHECK (from_server IN (0, 1))")
