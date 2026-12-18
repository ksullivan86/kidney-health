"""Step 49: assistant tokens set by the server (owner, 2026-12-18).

* ``api_tokens.from_server``: 1 for a token the server's operator gives in ``ASSISTANT_TOKENS_DIR``, one file per person. The
  server keeps those rows in step with the folder at each start (:func:`app.auth.api_tokens.sync_server_tokens`): it adds them,
  changes what they may do, and deletes a row whose file is gone. A person cannot revoke one in Settings, and it does not count
  toward their limit of tokens. Every token made in Settings has 0.

Idempotent: the column is added only when it is missing.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing

VERSION = 49
DESCRIPTION = "api_tokens.from_server: assistant tokens set by the server"

SCHEMA = ""  # alters api_tokens (step 10), so it runs below
ATOMIC = True
FOREIGN_KEY_CHECK = False


def migrate(conn: sqlite3.Connection) -> None:
    add_column_if_missing(conn, "api_tokens", "from_server", "INTEGER NOT NULL DEFAULT 0 CHECK (from_server IN (0, 1))")
