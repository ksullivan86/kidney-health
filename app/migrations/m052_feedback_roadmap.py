"""Step 52: Send feedback for everyone, with ideas, a status and a roadmap (design note 51).

``feedback`` (step 28) gains:

* ``kind``: ``bug`` (what testers sent so far) or ``idea``;
* ``title``: a short title, at most 120 characters (an idea has one; older rows have none);
* ``status``: ``new``, ``accepted``, ``declined`` or ``done``. Older rows marked done become ``done``, the rest ``new``;
* ``admin_note`` (at most 1000 characters), ``issue_url`` (the GitHub issue opened for it) and ``updated_at``.

``feedback_votes``: one +1 per person per item, deleted with the item or the person.

Idempotent: columns are added only when missing, the table and index with ``IF NOT EXISTS``, and the back-fill only touches
rows that have no status yet.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing, execute_script

VERSION = 52
DESCRIPTION = "feedback for everyone: kind, title, status, admin_note, issue_url and feedback_votes"

SCHEMA = ""  # alters feedback, so everything runs below
ATOMIC = True
FOREIGN_KEY_CHECK = True

VOTES = """
CREATE TABLE IF NOT EXISTS feedback_votes (
  feedback_id INTEGER NOT NULL REFERENCES feedback(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL,
  PRIMARY KEY (feedback_id, user_id)
);
CREATE INDEX IF NOT EXISTS feedback_votes_user ON feedback_votes(user_id);
"""


def migrate(conn: sqlite3.Connection) -> None:
    add_column_if_missing(conn, "feedback", "kind", "TEXT NOT NULL DEFAULT 'bug' CHECK (kind IN ('bug', 'idea'))")
    add_column_if_missing(conn, "feedback", "title", "TEXT CHECK (title IS NULL OR length(title) BETWEEN 1 AND 120)")
    add_column_if_missing(conn, "feedback", "status",
                          "TEXT CHECK (status IS NULL OR status IN ('new', 'accepted', 'declined', 'done'))")
    add_column_if_missing(conn, "feedback", "admin_note", "TEXT CHECK (admin_note IS NULL OR length(admin_note) <= 1000)")
    add_column_if_missing(conn, "feedback", "issue_url", "TEXT CHECK (issue_url IS NULL OR length(issue_url) <= 300)")
    add_column_if_missing(conn, "feedback", "updated_at", "TEXT")
    conn.execute("UPDATE feedback SET status = CASE WHEN done_at IS NULL THEN 'new' ELSE 'done' END WHERE status IS NULL")
    conn.execute("UPDATE feedback SET updated_at = COALESCE(done_at, created_at) WHERE updated_at IS NULL")
    execute_script(conn, VOTES)
