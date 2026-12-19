"""Step 59: what food costs (design note 53 §3, step 3).

``food_prices`` keeps each price a person paid: the food it is for (when they linked one), the name as bought, the price in
cents, the amount it was for, the store and the day. Rows come from a receipt the person checked (``source = 'receipt'``) or are
typed in (``'manual'``). The Pantry shows the last price of each food. The rows are the person's own and go with the account;
a food that is deleted leaves the price with its name only (``ON DELETE SET NULL``).
"""
from __future__ import annotations

import sqlite3

from ..db import execute_script

VERSION = 59
DESCRIPTION = "food_prices: what a person paid for a food, from a receipt or typed in"

SCHEMA = ""  # references users and foods (made by earlier steps), so everything runs below
ATOMIC = True
FOREIGN_KEY_CHECK = True

DDL = """
CREATE TABLE IF NOT EXISTS food_prices (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  food_id INTEGER REFERENCES foods(id) ON DELETE SET NULL,
  name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
  price_cents INTEGER NOT NULL CHECK (price_cents BETWEEN 0 AND 10000000),
  amount REAL CHECK (amount IS NULL OR (amount > 0 AND amount <= 100000)),
  unit TEXT CHECK (unit IS NULL OR unit IN ('g', 'ml', 'pcs')),
  store TEXT CHECK (store IS NULL OR length(store) BETWEEN 1 AND 60),
  bought_on TEXT NOT NULL CHECK (length(bought_on) = 10),               -- YYYY-MM-DD
  source TEXT NOT NULL CHECK (source IN ('receipt', 'manual')),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS food_prices_food ON food_prices(user_id, food_id, bought_on);
CREATE INDEX IF NOT EXISTS food_prices_day ON food_prices(user_id, bought_on);
"""


def migrate(conn: sqlite3.Connection) -> None:
    execute_script(conn, DDL)
