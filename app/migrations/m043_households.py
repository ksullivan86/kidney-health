"""Step 43: a household that shares one pantry and its batches (design note 44 §2.1).

* ``households``: a name and when it was made.
* ``household_members``: who is in it, as ``owner`` or ``member``. A person is in at most one household (``user_id`` is unique).
* ``household_invites``: a one-time code an owner makes for someone with an account on the same server. Only the SHA-256 of the
  code is kept. It ends at ``expires_at`` or when it is used.
* ``pantry_items.household_id`` and ``batches.household_id``: set when the row is in a household's pantry. Rows with no household
  belong to the person in ``user_id``, as before. ``user_id`` stays the person who added the row.

Members and invites go with the household and with the account (``ON DELETE CASCADE``). Deleting a household sets the shared rows'
``household_id`` to NULL. The code that deletes an account or takes a person out of a household hands their shared rows to
someone who stays first (``app/household.py``), so the cascade on ``user_id`` does not empty the household's pantry.

Idempotent: ``IF NOT EXISTS``, and a column is added only when it is missing.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing, execute_script

VERSION = 43
DESCRIPTION = "households: a shared pantry and batches (households, household_members, household_invites)"

DDL = """
CREATE TABLE IF NOT EXISTS households (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS household_members (
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
  role TEXT NOT NULL CHECK (role IN ('owner', 'member')),
  joined_at TEXT NOT NULL,
  PRIMARY KEY (household_id, user_id)
);
CREATE TABLE IF NOT EXISTS household_invites (
  id INTEGER PRIMARY KEY,
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  code_hash BLOB NOT NULL UNIQUE,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS household_invites_household ON household_invites(household_id);
"""
INDEXES = """
CREATE INDEX IF NOT EXISTS pantry_items_household ON pantry_items(household_id, food_id);
CREATE INDEX IF NOT EXISTS batches_household ON batches(household_id);
"""
SCHEMA = ""  # references users and alters pantry_items and batches (steps 41 and 42), so everything runs below
ATOMIC = True
FOREIGN_KEY_CHECK = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
    for table in ("pantry_items", "batches"):
        add_column_if_missing(conn, table, "household_id", "INTEGER REFERENCES households(id) ON DELETE SET NULL")
    execute_script(conn, INDEXES)
