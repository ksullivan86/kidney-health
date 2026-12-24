"""Step 64: replies to notes, and "you have a new note" alerts (design note 37 §11, phases 2a to 2c).

* ``care_notes`` gains ``reply_to``: the note a reply answers. A reply is a row of the same table, written by the person the note
  was for, so its author is its owner. The table's ``CHECK`` said an author is never the owner, and SQLite cannot change a
  ``CHECK``, so the table is rebuilt. Every note keeps its id. Deleting a note deletes its replies.
* A new table, ``note_alerts``: one row for each person who asked to be told about new notes, by email, by notification or both.
  ``*_next_at`` is the earliest time of the next one (at most one a day), ``*_seen_at`` the time up to which notes were already
  looked at. Everyone starts with no row, so nobody is told anything until they ask.

Safe to run twice.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 64
DESCRIPTION = "replies to notes (care_notes.reply_to), note_alerts"

SCHEMA = ""  # rebuilds a table made by an earlier step
ATOMIC = True
FOREIGN_KEY_CHECK = True

NEW_NOTES = """
CREATE TABLE care_notes_new (
  id INTEGER PRIMARY KEY,
  owner_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,   -- the person the note is for
  author_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,          -- NULL once the author's account is deleted
  share_id INTEGER REFERENCES shares(id) ON DELETE SET NULL,               -- the share it was written through
  author_name TEXT NOT NULL,                                               -- display name, else user name, when written
  area TEXT CHECK (area IS NULL OR area IN ('food', 'labs', 'body', 'symptoms', 'activity')),
  about_date TEXT,                                                         -- YYYY-MM-DD or NULL
  body TEXT NOT NULL CHECK (length(body) BETWEEN 1 AND 1000),
  version INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  edited_at TEXT,
  read_at TEXT,                                                            -- a note: read by the person; a reply: by the note's author
  reply_to INTEGER REFERENCES care_notes(id) ON DELETE CASCADE,            -- the note this row answers; NULL for a note
  CHECK (author_user_id IS NULL OR (author_user_id = owner_user_id) = (reply_to IS NOT NULL)),
  CHECK (edited_at IS NULL OR read_at IS NULL OR edited_at <= read_at)
);
"""
COLUMNS = ("id, owner_user_id, author_user_id, share_id, author_name, area, about_date, body, version, created_at, edited_at, read_at")
INDEXES = """
CREATE INDEX IF NOT EXISTS care_notes_owner ON care_notes(owner_user_id, created_at);
CREATE INDEX IF NOT EXISTS care_notes_share ON care_notes(share_id, created_at);
CREATE INDEX IF NOT EXISTS care_notes_author ON care_notes(author_user_id, owner_user_id, created_at);
CREATE INDEX IF NOT EXISTS care_notes_reply ON care_notes(reply_to) WHERE reply_to IS NOT NULL;
"""
ALERTS = """
CREATE TABLE IF NOT EXISTS note_alerts (
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  email INTEGER NOT NULL DEFAULT 0 CHECK (email IN (0, 1)),
  email_next_at TEXT,                          -- UTC: no email before this
  email_seen_at TEXT,                          -- UTC: notes written before this were already looked at
  push INTEGER NOT NULL DEFAULT 0 CHECK (push IN (0, 1)),
  push_next_at TEXT,
  push_seen_at TEXT
);
"""


def migrate(conn: sqlite3.Connection) -> None:
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(care_notes)").fetchall()}
    if "reply_to" not in columns:
        execute_script(conn, "DROP TABLE IF EXISTS care_notes_new;")
        execute_script(conn, NEW_NOTES)
        conn.execute(f"INSERT INTO care_notes_new ({COLUMNS}) SELECT {COLUMNS} FROM care_notes")
        conn.execute("DROP TABLE care_notes")
        conn.execute("ALTER TABLE care_notes_new RENAME TO care_notes")
    execute_script(conn, INDEXES)
    execute_script(conn, ALERTS)
