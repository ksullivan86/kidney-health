"""Step 52: Send feedback for everyone, with ideas, a status and a roadmap (design note 51).

``feedback`` (step 28) gains:

* ``kind``: ``bug`` (what testers sent so far) or ``idea``;
* ``title``: a short title, at most 120 characters (an idea has one; older rows have none);
* ``status``: ``new``, ``accepted``, ``declined`` or ``done``. Older rows marked done become ``done``, the rest ``new``;
* ``admin_note`` (at most 1000 characters), ``issue_url`` (the GitHub issue opened for it) and ``updated_at``.

``feedback_votes``: one +1 per person per item, deleted with the item or the person.

When a person (not a test account) deletes their account, their new and declined items go with it; accepted and done items stay
on the roadmap under "deleted account".

Idempotent: columns are added only when missing, the table and index with ``IF NOT EXISTS``, and the back-fill only touches
rows still marked new that have a done time.
"""
from __future__ import annotations

import sqlite3

from ..db import add_column_if_missing, execute_script

VERSION = 52
DESCRIPTION = "feedback for everyone: kind, title, status, admin_note, issue_url, feedback_votes, owner-deleted trigger"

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
CREATE INDEX IF NOT EXISTS feedback_status ON feedback(status);

-- A person who deletes their account takes with them what is not on the roadmap; what is stays, without their name.
-- Test accounts are deleted and made again by a reset, and their feedback stays as it was (design note 26).
CREATE TRIGGER IF NOT EXISTS feedback_owner_deleted AFTER DELETE ON users WHEN OLD.is_test_account = 0
BEGIN
  DELETE FROM feedback WHERE user_id IS NULL AND username = OLD.username AND status IN ('new', 'declined');
  UPDATE feedback SET username = 'deleted account' WHERE user_id IS NULL AND username = OLD.username;
END;
"""


def migrate(conn: sqlite3.Connection) -> None:
    add_column_if_missing(conn, "feedback", "kind", "TEXT NOT NULL DEFAULT 'bug' CHECK (kind IN ('bug', 'idea'))")
    add_column_if_missing(conn, "feedback", "title", "TEXT CHECK (title IS NULL OR length(title) BETWEEN 1 AND 120)")
    add_column_if_missing(conn, "feedback", "status",
                          "TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'accepted', 'declined', 'done'))")
    add_column_if_missing(conn, "feedback", "admin_note", "TEXT CHECK (admin_note IS NULL OR length(admin_note) <= 1000)")
    add_column_if_missing(conn, "feedback", "issue_url", "TEXT CHECK (issue_url IS NULL OR length(issue_url) <= 300)")
    add_column_if_missing(conn, "feedback", "updated_at", "TEXT")
    # Older rows got 'new' when the column was added; the ones marked done become done. Only 'new' rows are touched, so a
    # second run changes nothing an admin set since.
    conn.execute("UPDATE feedback SET status = 'done' WHERE done_at IS NOT NULL AND status = 'new'")
    conn.execute("UPDATE feedback SET updated_at = COALESCE(done_at, created_at) WHERE updated_at IS NULL")
    execute_script(conn, VOTES)
