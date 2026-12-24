"""Step 63: a fourth kind of reminder, ``meal_prep`` (design note 35; ``app/reminders.py``).

SQLite cannot change a ``CHECK``, so ``reminders`` is rebuilt with the kind added to its list, as step 16 did for ``ai_consents``.
Every row keeps its id. Nothing refers to the table. Safe to run twice.
"""
from __future__ import annotations

import re
import sqlite3

from ..db import execute_script

VERSION = 63
DESCRIPTION = "reminders.kind gains 'meal_prep'"
SCHEMA = ""  # rebuilds a table made by an earlier step
ATOMIC = True
FOREIGN_KEY_CHECK = True

_KINDS = re.compile(r"(CHECK\s*\(\s*kind\s+IN\s*\()([^)]*)(\)\s*\))", re.IGNORECASE)
_NAME = re.compile(r'^(\s*CREATE\s+TABLE\s+)"?reminders"?', re.IGNORECASE)


def migrate(conn: sqlite3.Connection) -> None:
    stored = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'reminders'").fetchone()["sql"]
    if "'meal_prep'" in stored:
        return
    if not _KINDS.search(stored) or not _NAME.match(stored):
        raise RuntimeError("reminders has an unexpected definition; schema step 63 cannot add the kind 'meal_prep'")
    widened = _KINDS.sub(lambda m: f"{m.group(1)}{m.group(2).rstrip()}, 'meal_prep'{m.group(3)}", stored, count=1)
    columns = ", ".join(f'"{r["name"]}"' for r in conn.execute("PRAGMA table_info(reminders)").fetchall())
    execute_script(conn, "DROP TABLE IF EXISTS reminders_new;")
    conn.execute(_NAME.sub(lambda m: f"{m.group(1)}reminders_new", widened, count=1))
    conn.execute(f"INSERT INTO reminders_new ({columns}) SELECT {columns} FROM reminders")
    conn.execute("DROP TABLE reminders")
    conn.execute("ALTER TABLE reminders_new RENAME TO reminders")
    execute_script(conn, "CREATE INDEX IF NOT EXISTS reminders_user ON reminders(user_id);")
