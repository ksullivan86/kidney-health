"""Step 67: screenshots sent with feedback (design note 51; ``app/feedback.py``).

``feedback_screenshots``: up to three pictures for one item, as JPEG with no metadata. A picture can show health data, so it goes
when its item goes and when the person who sent it deletes their account, even if the item stays on the roadmap. The app also
deletes it when the item is marked done or declined.

Safe to run twice.
"""
from __future__ import annotations

import sqlite3

VERSION = 67
DESCRIPTION = "feedback_screenshots: pictures sent with a problem or an idea"
SCHEMA = ""  # runs below
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS feedback_screenshots (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               feedback_id INTEGER NOT NULL REFERENCES feedback(id) ON DELETE CASCADE,
               user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
               jpeg BLOB NOT NULL,
               created_at TEXT NOT NULL
           )"""
    )
    conn.execute("CREATE INDEX IF NOT EXISTS feedback_screenshots_item ON feedback_screenshots(feedback_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS feedback_screenshots_user ON feedback_screenshots(user_id)")
