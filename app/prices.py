"""What food costs (design note 53 §3, step 3; schema step 59).

Each row of ``food_prices`` is one price a person paid: from a receipt they checked, or typed in.

* ``GET /api/prices?food_id=&limit=``: the person's prices, newest day first.
* ``GET /api/prices/latest``: the last price of each food, for the Pantry (``{"foods": {"<food_id>": {...}}}``).
* ``POST /api/prices`` ``{store, bought_on, source, items: [{name, price, food_id?, amount?, unit?}]}``: saves up to
  :data:`MAX_ITEMS` prices from one shop. ``price`` is in the money's main unit (dollars), as printed.
* ``DELETE /api/prices/{id}``: removes one.

Everything needs ``current_user``. A price is the person's own: another person's row is 404, and a food they cannot see is 404 on
save and comes back as ``food_id: null`` on read. The pure rules have a JavaScript twin, ``js/engine/prices.js``, checked
against ``tests/data/prices_vectors.json``.
"""
from __future__ import annotations

import math
import sqlite3
from datetime import date, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import get_db, utcnow
from .household import food_for, food_or_404
from .log import today_local

router = APIRouter(prefix="/api/prices", tags=["prices"], dependencies=[Depends(current_user)])

NAME_MAX = 120
STORE_MAX = 60
MAX_ITEMS = 100  # one receipt
MAX_PRICE = 100_000.0  # dollars: a whole receipt line, never more
MAX_AMOUNT = 100_000.0
UNITS = ("g", "ml", "pcs")
OLDEST = "2000-01-01"
KEEP = 5000  # the newest rows a person keeps; older ones go

# ---------------------------------------------------------------------------
# Pure rules (twin: js/engine/prices.js; vectors: tests/data/prices_vectors.json)
# ---------------------------------------------------------------------------


def _no_controls(text: str) -> str:
    return "".join(ch for ch in text if not (ord(ch) < 32 or 127 <= ord(ch) <= 159))


def clean_text(value: Any, limit: int) -> str | None:
    """Spaces squeezed, control characters removed, cut to ``limit``; None when nothing is left."""
    if not isinstance(value, str):
        return None
    text = " ".join(_no_controls(value).split())[:limit].strip()
    return text or None


def to_cents(price: Any) -> int | None:
    """A price as printed (dollars, a number) in whole cents, or None when it is not a price this app keeps."""
    if isinstance(price, bool) or not isinstance(price, (int, float)):
        return None
    value = float(price)
    if not math.isfinite(value) or value < 0 or value > MAX_PRICE:
        return None
    return int(math.floor(value * 100 + 0.5))


def to_amount(amount: Any, unit: Any) -> tuple[float | None, str | None]:
    """An amount and its unit, both or neither. Pounds, ounces and kilograms become grams; litres become millilitres."""
    if amount is None or unit is None or isinstance(amount, bool) or not isinstance(amount, (int, float)):
        return None, None
    value = float(amount)
    factor = {"g": 1.0, "kg": 1000.0, "lb": 453.59237, "oz": 28.349523125, "ml": 1.0, "l": 1000.0, "pcs": 1.0}.get(str(unit).lower())
    if factor is None or not math.isfinite(value) or value <= 0:
        return None, None
    base = {"kg": "g", "lb": "g", "oz": "g", "l": "ml"}.get(str(unit).lower(), str(unit).lower())
    value = round(value * factor, 2)
    if value <= 0 or value > MAX_AMOUNT:
        return None, None
    return value, base


def clean_day(value: Any, today: str) -> str | None:
    """A day as YYYY-MM-DD between :data:`OLDEST` and tomorrow (a receipt read late at night), or None."""
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        day = date.fromisoformat(value)
    except ValueError:
        return None
    if value < OLDEST or day > date.fromisoformat(today) + timedelta(days=1):
        return None
    return value


def per_unit(price_cents: int, amount: float | None, unit: str | None) -> dict[str, Any] | None:
    """The price of 100 g, 100 ml or one piece, in cents, rounded to a whole cent; None without an amount."""
    if amount is None or unit is None or amount <= 0:
        return None
    per = 1.0 if unit == "pcs" else 100.0
    return {"cents": int(math.floor(price_cents * per / amount + 0.5)), "per": "1" if unit == "pcs" else "100", "unit": unit}


def latest(rows: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """The last price of each food: the newest ``bought_on``, then the newest row. Rows without a food are left out."""
    out: dict[int, dict[str, Any]] = {}
    for row in rows:
        food = row.get("food_id")
        if food is None:
            continue
        have = out.get(food)
        if have is None or (row["bought_on"], row["id"]) > (have["bought_on"], have["id"]):
            out[food] = row
    return out


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


class PriceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=NAME_MAX * 2)
    price: float = Field(ge=0, le=MAX_PRICE)
    food_id: int | None = Field(default=None, ge=1, le=2**63 - 1)
    amount: float | None = Field(default=None, gt=0, le=MAX_AMOUNT * 1000)
    unit: Literal["g", "kg", "lb", "oz", "ml", "l", "pcs"] | None = None


class PricesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    store: str | None = Field(default=None, max_length=STORE_MAX * 2)
    bought_on: str | None = Field(default=None, max_length=10)
    source: Literal["receipt", "manual"] = "manual"
    items: list[PriceIn] = Field(min_length=1, max_length=MAX_ITEMS)


def _row(conn: sqlite3.Connection, user_id: int, row: sqlite3.Row) -> dict[str, Any]:
    food_id = row["food_id"]
    if food_id is not None and food_for(conn, user_id, food_id) is None:
        food_id = None  # a food the person can no longer see: the price keeps its name only
    return {"id": row["id"], "food_id": food_id, "name": row["name"], "price_cents": row["price_cents"], "amount": row["amount"],
            "unit": row["unit"], "store": row["store"], "bought_on": row["bought_on"], "source": row["source"],
            "per_unit": per_unit(row["price_cents"], row["amount"], row["unit"])}


@router.get("")
def list_prices(user: CurrentUser, food_id: int | None = Query(default=None, ge=1, le=2**63 - 1),
                limit: int = Query(default=100, ge=1, le=500), conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    if food_id is None:
        rows = conn.execute("SELECT * FROM food_prices WHERE user_id = ? ORDER BY bought_on DESC, id DESC LIMIT ?",
                            (user.id, limit)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM food_prices WHERE user_id = ? AND food_id = ? ORDER BY bought_on DESC, id DESC LIMIT ?",
                            (user.id, food_id, limit)).fetchall()
    return {"prices": [_row(conn, user.id, r) for r in rows]}


@router.get("/latest")
def latest_prices(user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT p.* FROM food_prices p JOIN (SELECT food_id, MAX(bought_on || printf('%020d', id)) AS k FROM food_prices "
        "WHERE user_id = ? AND food_id IS NOT NULL GROUP BY food_id) last "
        "ON p.food_id = last.food_id AND p.bought_on || printf('%020d', p.id) = last.k WHERE p.user_id = ?",
        (user.id, user.id)).fetchall()
    out = {}
    for r in rows:
        item = _row(conn, user.id, r)
        if item["food_id"] is not None:
            out[str(item["food_id"])] = item
    return {"foods": out}


@router.post("", status_code=201)
def add_prices(body: PricesIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    today = today_local()
    day = today if body.bought_on is None else clean_day(body.bought_on, today)
    if day is None:
        raise ApiProblem(422, "The day must be a date from 2000 to today, written YYYY-MM-DD.", reason="bad_day")
    store = clean_text(body.store, STORE_MAX) if body.store is not None else None
    rows = []
    for item in body.items:
        name = clean_text(item.name, NAME_MAX)
        if name is None:
            raise ApiProblem(422, "Each price needs a name.", reason="no_name")
        cents = to_cents(item.price)
        if cents is None:
            raise ApiProblem(422, "A price must be from 0 to 100,000.", reason="bad_price")
        if item.food_id is not None:
            food_or_404(conn, user.id, item.food_id)
        amount, unit = to_amount(item.amount, item.unit)
        rows.append((user.id, item.food_id, name, cents, amount, unit, store, day, body.source, utcnow()))
    with conn:
        ids = [conn.execute("INSERT INTO food_prices (user_id, food_id, name, price_cents, amount, unit, store, bought_on, source, "
                            "created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", r).lastrowid for r in rows]
        conn.execute("DELETE FROM food_prices WHERE user_id = ? AND id NOT IN (SELECT id FROM food_prices WHERE user_id = ? "
                     "ORDER BY bought_on DESC, id DESC LIMIT ?)", (user.id, user.id, KEEP))
    saved = conn.execute(f"SELECT * FROM food_prices WHERE id IN ({','.join('?' * len(ids))}) ORDER BY id", ids).fetchall()
    return {"prices": [_row(conn, user.id, r) for r in saved]}


@router.delete("/{price_id}", status_code=204)
def delete_price(price_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> None:
    with conn:
        gone = conn.execute("DELETE FROM food_prices WHERE id = ? AND user_id = ?", (price_id, user.id)).rowcount
    if not gone:
        raise ApiProblem(404, "This price was not found.", reason="not_found")


def export_rows(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """The person's prices for the account export, oldest day first. The import skips them."""
    rows = conn.execute("SELECT * FROM food_prices WHERE user_id = ? ORDER BY bought_on, id", (user_id,)).fetchall()
    return [{"food_id": r["food_id"], "name": r["name"], "price_cents": r["price_cents"], "amount": r["amount"], "unit": r["unit"],
             "store": r["store"], "bought_on": r["bought_on"], "source": r["source"]} for r in rows]
