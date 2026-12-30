"""Cook a batch: a pot of soup or stew that several bowls are logged from by weight (design note 43; schema step 42, ``batches``).

* ``GET /api/batches`` → ``{"batches": [...]}``, newest first.
* ``POST /api/batches`` ``{"name", "items": [{"food_id", "servings"}], "total_g", "meal_id"?}`` → the new batch (201).
* ``PUT /api/batches/{id}`` ``{"name", "total_g", "left_g"}`` → the batch, with a new name or weights.
* ``DELETE /api/batches/{id}`` → 204.
* ``POST /api/batches/{id}/serve`` ``{"grams", "date", "meal", "status"}`` → the entries logged and the batch with less left.

A bowl of ``grams`` is ``grams / total_g`` of every food in the pot, logged as one entry per food, like a saved meal. So the day's
totals, the kidney ratings and a food that treats a low all work as they do for any entry, and there are no new clinical numbers.

Every route needs a signed-in person and is scoped to them, or to their household when they are in one (design note 44 §2.1;
:func:`app.household.scope`): a batch of anyone else is 404. A new batch may only name foods the person may use. A bowl is logged in
the log of the person who ate it.

:func:`share` and :func:`left_after` are the arithmetic. The demo and the iPhone app use their twins, ``KH.batch`` in
``js/engine/batch.js``, checked by ``tests/data/batch_vectors.json``. Grams are worked in whole tenths, as the pantry does.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import phone_rows
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import get_db, table_exists, utcnow
from .foods import get_food_or_404
from .household import food_for, scope
from .log import fetch_entry, insert_entry, resolve_purpose, row_to_entry
from .meals import MealItems, parse_items, per_serving, worst_rating
from .models import MAX_SERVINGS, Entry, EntryStatus, Meal, MealItem, Number, Rating, validate_date
from .nutrients import add_totals, count_unknown, empty_totals, round_nutrients
from .pantry import grams_of, tenths
from .phone_rows import ClientId

router = APIRouter(prefix="/api/batches", tags=["batches"], dependencies=[Depends(current_user)])

MAX_BATCHES = 50  # per person, or per household
MAX_GRAMS = 50_000.0  # everything in one pot
MIN_GRAMS = 0.1
MAX_ITEMS = 200
NAME_MAX = 120
NOTE_MAX = 500  # a log entry's note


class BatchItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    food_id: int = Field(ge=1, le=2**63 - 1)
    servings: float = Field(gt=0, le=MAX_SERVINGS, allow_inf_nan=False)


class BatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=NAME_MAX)
    items: list[BatchItemIn] = Field(min_length=1, max_length=MAX_ITEMS)
    total_g: float = Field(ge=MIN_GRAMS, le=MAX_GRAMS, allow_inf_nan=False)
    meal_id: int | None = Field(default=None, ge=1, le=2**63 - 1)
    client_id: ClientId = None  # the iPhone app's name for it: taken once (app/phone_rows.py)


class BatchChange(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=NAME_MAX)
    total_g: float = Field(ge=MIN_GRAMS, le=MAX_GRAMS, allow_inf_nan=False)
    left_g: float = Field(ge=0, le=MAX_GRAMS, allow_inf_nan=False)


class ServeIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    grams: float = Field(ge=MIN_GRAMS, le=MAX_GRAMS, allow_inf_nan=False)
    date: str
    meal: Meal
    status: EntryStatus = "eaten"

    @field_validator("date")
    @classmethod
    def _date(cls, value: str) -> str:
        return validate_date(value)


class Batch(BaseModel):
    id: int
    name: str
    meal_id: int | None
    items: list[MealItem]
    total_g: float
    left_g: float
    totals: dict[str, Number | None]
    per_100g: dict[str, Number | None]
    unknown: dict[str, int]
    kidney_rating: Rating
    created_at: str
    updated_at: str


class BatchList(BaseModel):
    batches: list[Batch]


class ServeResult(BaseModel):
    entries: list[Entry]
    batch: Batch


# --------------------------------------------------------------------------- #
# Arithmetic (twin: js/engine/batch.js)
# --------------------------------------------------------------------------- #


def share(servings: float, grams: float, total_g: float) -> float:
    """The servings of one food in ``grams`` of a pot that weighs ``total_g`` and holds ``servings`` of it."""
    return float(servings) * (tenths(grams) or 0) / (tenths(total_g) or 1)


def left_after(left_g: float, grams: float) -> float:
    """Grams left once ``grams`` are served: never below 0."""
    return grams_of(max((tenths(left_g) or 0) - (tenths(grams) or 0), 0)) or 0.0


# --------------------------------------------------------------------------- #
# Rows
# --------------------------------------------------------------------------- #


def _ready(conn: sqlite3.Connection) -> bool:
    return table_exists(conn, "batches")


def _rows(conn: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    if not _ready(conn):
        return []
    where, params, _ = scope(conn, user_id)
    return conn.execute(f"SELECT * FROM batches WHERE {where} ORDER BY created_at DESC, id DESC", params).fetchall()


def _row_or_404(conn: sqlite3.Connection, user_id: int, batch_id: int) -> sqlite3.Row:
    try:
        row = None
        if _ready(conn):
            where, params, _ = scope(conn, user_id)
            row = conn.execute(f"SELECT * FROM batches WHERE id = ? AND {where}", (batch_id, *params)).fetchone()
    except OverflowError:  # an id beyond SQLite's 64-bit INTEGER: no such row
        row = None
    if row is None:
        raise ApiProblem(404, "That batch was not found.")
    return row


def _view(row: sqlite3.Row, items_of: MealItems, viewer: int) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    totals = empty_totals()
    unknown: dict[str, int] = {}
    counted = 0
    for raw in parse_items(row["items_json"]):
        item, scaled = items_of.build(raw)
        if scaled is not None:
            add_totals(totals, scaled)
            count_unknown(unknown, scaled)
            counted += 1
        items.append(item)
    total_t = tenths(row["total_g"]) or 1
    return {
        "id": row["id"], "name": row["name"], "items": items,
        "meal_id": row["meal_id"] if row["user_id"] == viewer else None,  # the saved meal is the maker's own
        "total_g": row["total_g"], "left_g": row["left_g"],
        "totals": round_nutrients(totals),
        "per_100g": per_serving(totals, unknown, counted, total_t / 1000),  # 100 g is 1000 tenths
        "unknown": unknown,
        "kidney_rating": worst_rating(i["kidney_rating"] for i in items),
        "created_at": row["created_at"], "updated_at": row["updated_at"],
    }


def _views(conn: sqlite3.Connection, rows: list[sqlite3.Row], viewer: int) -> list[dict[str, Any]]:
    items_of = MealItems(conn)
    items_of.load_meals(rows)
    return [_view(r, items_of, int(viewer)) for r in rows]


def _one(conn: sqlite3.Connection, user_id: int, batch_id: int) -> dict[str, Any]:
    return _views(conn, [_row_or_404(conn, user_id, batch_id)], user_id)[0]


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #


@router.get("", response_model=BatchList)
def list_batches(user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    return {"batches": _views(conn, _rows(conn, user.id), user.id)}


@router.post("", response_model=Batch, status_code=201)
def create_batch(body: BatchIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    phone_rows.refuse_known(conn, user.id, "batch", body.client_id)
    for item in body.items:
        get_food_or_404(conn, user.id, item.food_id)
    meal_id = None
    if body.meal_id is not None:  # only a saved meal of the person's own is kept as the link
        found = conn.execute("SELECT id FROM meal_templates WHERE id = ? AND user_id = ?", (body.meal_id, user.id)).fetchone()
        meal_id = int(found["id"]) if found else None
    where, params, household_id = scope(conn, user.id)
    count = conn.execute(f"SELECT COUNT(*) FROM batches WHERE {where}", params).fetchone()[0]
    if count >= MAX_BATCHES:
        raise ApiProblem(409, f"You can keep at most {MAX_BATCHES} batches. Remove one you have finished first.", reason="batches_full")
    now = utcnow()
    total = grams_of(tenths(body.total_g))
    items = [{"food_id": i.food_id, "servings": float(i.servings)} for i in body.items]
    cur = conn.execute(
        """INSERT INTO batches (user_id, household_id, name, meal_id, items_json, total_g, left_g, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (user.id, household_id, body.name, meal_id, json.dumps(items), total, total, now, now),
    )
    phone_rows.note(conn, user.id, "batch", body.client_id, int(cur.lastrowid))
    conn.commit()
    return _one(conn, user.id, int(cur.lastrowid))


@router.put("/{batch_id}", response_model=Batch)
def change_batch(batch_id: int, body: BatchChange, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _row_or_404(conn, user.id, batch_id)
    total = grams_of(tenths(body.total_g))
    left = grams_of(tenths(body.left_g))
    if left > total:
        raise ApiProblem(422, "There cannot be more left than the whole batch weighed.")
    conn.execute("UPDATE batches SET name = ?, total_g = ?, left_g = ?, updated_at = ? WHERE id = ?",
                 (body.name, total, left, utcnow(), batch_id))  # _row_or_404 checked the scope
    conn.commit()
    return _one(conn, user.id, batch_id)


@router.delete("/{batch_id}", status_code=204, response_class=Response)
def delete_batch(batch_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _row_or_404(conn, user.id, batch_id)
    conn.execute("DELETE FROM batches WHERE id = ?", (batch_id,))  # _row_or_404 checked the scope
    conn.commit()
    return Response(status_code=204)


@router.post("/{batch_id}/serve", response_model=ServeResult, status_code=201)
def serve(batch_id: int, body: ServeIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Log ``grams`` of the batch on ``date``/``meal``: one entry per food, each its share of the pot."""
    row = _row_or_404(conn, user.id, batch_id)
    if (tenths(body.grams) or 0) > (tenths(row["total_g"]) or 0):
        raise ApiProblem(422, f"That is more than the whole batch, which weighed {row['total_g']:g} g.")
    note = f"From {row['name']}"[:NOTE_MAX]
    items = parse_items(row["items_json"])
    foods = [food_for(conn, user.id, item["food_id"]) for item in items]  # the person's own, or named by their household
    if any(food is None for food in foods):  # checked before anything is logged
        raise ApiProblem(404, "A food in this batch no longer exists, so a bowl cannot be worked out. Remove the batch and log the bowl by hand.")
    created = [
        insert_entry(
            conn, user_id=user.id, date=body.date, meal=body.meal, food=food, servings=share(item["servings"], body.grams, row["total_g"]),
            grams=None, note=note, status=body.status,
            purpose=resolve_purpose(food, None),  # a food for treating a low stays marked as one, as with a saved meal
        )
        for item, food in zip(items, foods)
    ]
    conn.execute("UPDATE batches SET left_g = ?, updated_at = ? WHERE id = ?",
                 (left_after(row["left_g"], body.grams), utcnow(), batch_id))  # _row_or_404 checked the scope
    conn.commit()
    return {"entries": [row_to_entry(fetch_entry(conn, user.id, entry_id)) for entry_id in created], "batch": _one(conn, user.id, batch_id)}
