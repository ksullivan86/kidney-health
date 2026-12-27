"""Step 76 is Feed Me's: its weight goal (``app/weight_goal.py`` there). In Kidney Health it does nothing.

The two apps share one numbering, so that a later shared step has the same number in both (``docs/dev/two-apps.md``).
"""
from __future__ import annotations

import sqlite3

VERSION = 76
DESCRIPTION = "nothing here: step 76 is Feed Me's weight goal"


def migrate(conn: sqlite3.Connection) -> None:
    """Nothing to do."""
