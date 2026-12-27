"""Step 74: a household belongs to everyone in it, invites by user name, and where each home is (design note 68).

* ``household_members.role`` is ``owner`` for everyone from here on. Nobody ranks above anyone else, and the app reads the column no
  more. It stays because SQLite cannot drop a column with a ``CHECK`` without copying the table. Who showed their recipes on the menu
  without choosing (an owner) keeps doing so, and nobody else starts to: ``menu`` is filled in first.
* ``household_asks``: someone in a household invited a person by user name. ``invitee_user_id`` is NULL when no account here has that
  name. A "no" keeps the row until it lapses, so the household sees it; a yes deletes it.
* ``homes.lat`` and ``homes.lon``: where a home is, to about 100 m, once someone in the household said so. NULL until then. A
  person's own position is never kept.
* ``kitchen_tokens.asked_name``: which household ``KITCHEN_WALL_HOUSEHOLD`` named when the server's own token was tied to it, so the wall
  keeps working when someone renames the household or another household is made.

Idempotent: ``IF NOT EXISTS``, columns only when missing, and the updates change nothing the second time.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing, execute_script

VERSION = 74
DESCRIPTION = "households belong to everyone in them: household_asks, homes.lat and lon, kitchen_tokens.asked_name"

DDL = """
CREATE TABLE IF NOT EXISTS household_asks (
  id INTEGER PRIMARY KEY,
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  invitee_user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
  username TEXT NOT NULL,                       -- as normalized, for the household's list
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  declined_at TEXT,
  UNIQUE (household_id, username)
);
CREATE INDEX IF NOT EXISTS household_asks_invitee ON household_asks(invitee_user_id);
"""
SCHEMA = ""  # changes tables of earlier steps
ATOMIC = True
FOREIGN_KEY_CHECK = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
    add_column_if_missing(conn, "homes", "lat", "REAL CHECK (lat BETWEEN -90 AND 90)")
    add_column_if_missing(conn, "homes", "lon", "REAL CHECK (lon BETWEEN -180 AND 180)")
    add_column_if_missing(conn, "kitchen_tokens", "asked_name", "TEXT")
    conn.execute("UPDATE household_members SET menu = (role = 'owner') WHERE menu IS NULL")
    conn.execute("UPDATE household_members SET role = 'owner' WHERE role != 'owner'")
