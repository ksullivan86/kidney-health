"""Step 40: a saved meal's photo and the order it is made in (design note 40 §4, "Make it").

``meal_making`` holds, per saved meal, what the "Make it" menu needs beyond the meal itself:

* ``photo``: the person's own photo of the meal, a JPEG that :func:`app.imagecheck.check_jpeg` rewrote (no EXIF, GPS or other
  metadata), at most ``app.making.MAX_PHOTO_BYTES``. ``photo_sha`` is its SHA-256, so a page knows when it changed.
* ``make_order_json``: the food ids in the order the person makes the meal, or NULL for the app's own order.

It is a table of its own, not new columns on ``meal_templates``, so changing a photo or an order is not a change of the saved meal
(no row version, no sync change). It goes with the saved meal (``ON DELETE CASCADE``) and with the account.

Idempotent: ``IF NOT EXISTS``.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 40
DESCRIPTION = "meal_making: a saved meal's photo and the order it is made in"

DDL = """
CREATE TABLE IF NOT EXISTS meal_making (
  meal_id INTEGER PRIMARY KEY REFERENCES meal_templates(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  photo BLOB,
  photo_sha TEXT,
  make_order_json TEXT,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS meal_making_user ON meal_making(user_id);
"""
SCHEMA = ""  # references users and meal_templates (made by earlier steps), so everything runs below
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
