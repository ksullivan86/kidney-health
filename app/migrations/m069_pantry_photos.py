"""Step 69: photos of pantry items (design note 63; ``app/pantry_photos.py``).

``pantry_photos``: the photo a person took of one item, as a small JPEG with no metadata. A row with no ``jpeg`` says they do not want
the product's photo for it either. It goes with the item (``ON DELETE CASCADE``).

``product_photos``: the front of a package from Open Food Facts, by barcode, fetched once for the whole server. ``status`` ``none``
says there was no photo to use on that day. It holds nothing about a person.

Idempotent.
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 69
DESCRIPTION = "pantry_photos and product_photos: photos of pantry items"

DDL = """
CREATE TABLE IF NOT EXISTS pantry_photos (
  item_id INTEGER PRIMARY KEY REFERENCES pantry_items(id) ON DELETE CASCADE,
  jpeg BLOB,
  photo_id TEXT,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS product_photos (
  gtin TEXT PRIMARY KEY,
  status TEXT NOT NULL CHECK (status IN ('found', 'none')),
  jpeg BLOB,
  photo_id TEXT,
  fetched_at TEXT NOT NULL
);
"""
SCHEMA = ""  # references a table made by an earlier step, so everything runs below
ATOMIC = True


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
