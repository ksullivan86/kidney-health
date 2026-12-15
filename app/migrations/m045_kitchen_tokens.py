"""Step 45: tokens for a household's Kitchen Wall (design note 44 §3).

* ``kitchen_tokens``: a token an owner of the household made for its Kitchen Wall. Only the SHA-256 of the token is kept, as hex,
  with its first 12 characters for display. ``can_change`` says whether the wall may change the pantry and the plan, or only
  read them. ``created_by`` is the owner who made it (NULL once their account is gone). Turning one off deletes its row.
  ``last_used_at`` is written at most once every 5 minutes.

The tokens go with the household (``ON DELETE CASCADE``). A token belongs to the household, not to the person who made it, so it
keeps working when that person leaves.

Idempotent: ``IF NOT EXISTS``.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 45
DESCRIPTION = "kitchen_tokens: a household's Kitchen Wall tokens"

DDL = """
CREATE TABLE IF NOT EXISTS kitchen_tokens (
  id INTEGER PRIMARY KEY,
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
  name TEXT NOT NULL,
  prefix TEXT NOT NULL,
  token_hash TEXT NOT NULL UNIQUE,
  can_change INTEGER NOT NULL DEFAULT 0 CHECK (can_change IN (0, 1)),
  created_at TEXT NOT NULL,
  last_used_at TEXT
);
CREATE INDEX IF NOT EXISTS kitchen_tokens_household ON kitchen_tokens(household_id);
"""
SCHEMA = ""  # references households (step 43), so it runs below
ATOMIC = True
FOREIGN_KEY_CHECK = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
