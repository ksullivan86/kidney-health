"""Schema step 76 belongs to Feed Me's weight goal. Here it changes nothing and only keeps the numbers of the two apps the same."""
from __future__ import annotations

import sqlite3

from app.migrations import m076_feed_me_weight_goal as step


def test_the_step_does_nothing():
    conn = sqlite3.connect(":memory:")
    step.migrate(conn)
    assert step.VERSION == 76 and conn.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0
    conn.close()
