"""Step 77 is Feed Me's: its pantry activity (``app/pantry_activity.py`` there). In Kidney Health it does nothing.

The two apps share one numbering, so that a later shared step has the same number in both (``docs/dev/two-apps.md``).
"""
from __future__ import annotations

import sqlite3

VERSION = 77
DESCRIPTION = "nothing here: step 77 is Feed Me's pantry activity"


def migrate(conn: sqlite3.Connection) -> None:
    """Nothing to do."""
