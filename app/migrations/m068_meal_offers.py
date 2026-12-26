"""Step 68: someone else is eating this too, a logged meal offered to people in the household (design note 61).

``meal_offers``: one meal, from one person to one other. ``items_json`` holds each food's name, amount and numbers as the sender
logged them, never a note. It is cut down to the sender's entry ids once the other person has answered. ``state``: ``waiting``,
``added`` or ``declined``. The rows go with either account and with the household (``ON DELETE CASCADE``). Idempotent.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 68
DESCRIPTION = "meal_offers: a logged meal offered to people in the household"

DDL = """
CREATE TABLE IF NOT EXISTS meal_offers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  from_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  to_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date TEXT NOT NULL,
  meal TEXT NOT NULL,
  items_json TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'waiting' CHECK (state IN ('waiting', 'added', 'declined')),
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS meal_offers_to ON meal_offers(to_user_id, state);
CREATE INDEX IF NOT EXISTS meal_offers_from ON meal_offers(from_user_id);
"""
SCHEMA = ""  # references tables made by earlier steps, so everything runs below
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
