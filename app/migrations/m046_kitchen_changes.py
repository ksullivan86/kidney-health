"""Step 46: what changed in a household's pantry and meal plan, for its Kitchen Wall (design note 44 §4 point 4).

* ``kitchen_changes``: one row per pantry item or planned meal of a household, for its latest change. The ``AUTOINCREMENT`` id is
  the wall's cursor: it asks for everything after the last id it saw. ``kind`` is ``pantry`` or ``plan``. ``deleted`` marks a row
  that is gone from the household: deleted, or a pantry item that left with a person who left the household.
* ``kitchen_purged``: per household, the highest id of the old tombstones removed (kept 180 days). A cursor below it must read
  again from the start.
* Triggers keep ``kitchen_changes`` up to date, as step 38's do for the iPhone app's feed. A pantry item that is in no household
  (a person's own pantry) is not in it.

Every pantry item and planned meal there is now is written once, so a read from the start returns all of them. The rows go with
the household (``ON DELETE CASCADE``).

Idempotent: ``IF NOT EXISTS``, and the seed skips rows already there.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 46
DESCRIPTION = "kitchen_changes: what changed in a household's pantry and meal plan"

NOW_SQL = "strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"


def _record(kind: str, ref: str, deleted: int) -> str:
    return (f"DELETE FROM kitchen_changes WHERE kind = '{kind}' AND row_id = {ref}.id AND household_id = {ref}.household_id;\n"
            f"  INSERT INTO kitchen_changes (household_id, kind, row_id, deleted, at) "
            f"VALUES ({ref}.household_id, '{kind}', {ref}.id, {deleted}, {NOW_SQL});")


DDL = f"""
CREATE TABLE IF NOT EXISTS kitchen_changes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK (kind IN ('pantry', 'plan')),
  row_id INTEGER NOT NULL,
  deleted INTEGER NOT NULL DEFAULT 0 CHECK (deleted IN (0, 1)),
  at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS kitchen_changes_feed ON kitchen_changes(household_id, id);
CREATE INDEX IF NOT EXISTS kitchen_changes_row ON kitchen_changes(kind, row_id);
CREATE INDEX IF NOT EXISTS kitchen_changes_tombstones ON kitchen_changes(at) WHERE deleted = 1;
CREATE TABLE IF NOT EXISTS kitchen_purged (
  household_id INTEGER PRIMARY KEY REFERENCES households(id) ON DELETE CASCADE,
  through_id INTEGER NOT NULL
);

CREATE TRIGGER IF NOT EXISTS kitchen_pantry_inserted AFTER INSERT ON pantry_items WHEN NEW.household_id IS NOT NULL BEGIN
  {_record('pantry', 'NEW', 0)}
END;
CREATE TRIGGER IF NOT EXISTS kitchen_pantry_updated AFTER UPDATE ON pantry_items WHEN NEW.household_id IS NOT NULL BEGIN
  {_record('pantry', 'NEW', 0)}
END;
CREATE TRIGGER IF NOT EXISTS kitchen_pantry_left AFTER UPDATE ON pantry_items
  WHEN OLD.household_id IS NOT NULL AND (NEW.household_id IS NULL OR NEW.household_id != OLD.household_id)
  AND EXISTS (SELECT 1 FROM households WHERE id = OLD.household_id) BEGIN
  {_record('pantry', 'OLD', 1)}
END;
CREATE TRIGGER IF NOT EXISTS kitchen_pantry_deleted AFTER DELETE ON pantry_items
  WHEN OLD.household_id IS NOT NULL AND EXISTS (SELECT 1 FROM households WHERE id = OLD.household_id) BEGIN
  {_record('pantry', 'OLD', 1)}
END;

CREATE TRIGGER IF NOT EXISTS kitchen_plan_inserted AFTER INSERT ON household_plan BEGIN
  {_record('plan', 'NEW', 0)}
END;
CREATE TRIGGER IF NOT EXISTS kitchen_plan_updated AFTER UPDATE ON household_plan BEGIN
  {_record('plan', 'NEW', 0)}
END;
CREATE TRIGGER IF NOT EXISTS kitchen_plan_deleted AFTER DELETE ON household_plan
  WHEN EXISTS (SELECT 1 FROM households WHERE id = OLD.household_id) BEGIN
  {_record('plan', 'OLD', 1)}
END;
"""
SCHEMA = ""  # references households, pantry_items and household_plan (steps 41, 43, 44), so everything runs below
ATOMIC = True
FOREIGN_KEY_CHECK = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
    for kind, table in (("pantry", "pantry_items"), ("plan", "household_plan")):
        conn.execute(
            f"""INSERT INTO kitchen_changes (household_id, kind, row_id, deleted, at)
                SELECT t.household_id, ?, t.id, 0, {NOW_SQL} FROM {table} t
                WHERE t.household_id IS NOT NULL
                  AND NOT EXISTS (SELECT 1 FROM kitchen_changes c WHERE c.kind = ? AND c.row_id = t.id)
                ORDER BY t.id""",
            (kind, kind))
