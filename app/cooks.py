"""Cook together: one pot that several people of a household fill from their own devices (design note 57; schema step 61, ``cooks``).

* ``GET /api/cooks`` → ``{"cooks": [...], "shared"}``, newest first. ``shared``: the person is in a household, so others see them too.
* ``POST /api/cooks`` ``{"name", "meal_id"?, "items"?}`` → the new pot (201). With a saved meal, its foods are listed as
  still to add. ``items`` (``[{"food_id", "servings"}]``) lists them by name instead, for the iPhone app, whose saved meals have other ids.
* ``GET /api/cooks/{id}`` → one pot. A screen that is open asks again every few seconds.
* ``POST /api/cooks/{id}/items`` ``{"food_id", "servings"}`` → a food put in that was not on the list (201).
* ``PUT /api/cooks/{id}/items/{item}`` ``{"servings", "adding"?}``. ``adding``: put in a food that is still to add; 409 when someone
  else has. Otherwise it corrects an amount, and the name of who added it stays.
* ``DELETE /api/cooks/{id}/items/{item}`` → the pot without it.
* ``POST /api/cooks/{id}/finish`` ``{"total_g"}`` → the pot becomes a batch (201; ``app/batches.py``), with what was put in.
* ``DELETE /api/cooks/{id}`` → 204.

Nothing is logged here. Bowls are logged from the batch, each person in their own log.

Every route needs a signed-in person and is scoped to them, or to their household (:func:`app.household.scope`): any other pot is
404. Each change reads and writes under one write lock, so two people adding at once both count. The name of who added a food is
shown to the household only, and not after that person has left it. The browser's twin is ``js/mock/cooks.js``, checked by
``tests/data/cook_vectors.json``.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from . import phone_rows
from .auth.accounts import begin_immediate
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .batches import MAX_BATCHES, MAX_GRAMS, MIN_GRAMS, Batch
from .batches import _one as batch_view
from .db import get_db, table_exists, utcnow
from .foods import get_food_or_404
from .household import food_for, scope
from .meals import MealItems, parse_items
from .models import MAX_SERVINGS, MealItem
from .pantry import grams_of, tenths
from .phone_rows import ClientId

router = APIRouter(prefix="/api/cooks", tags=["cooks"], dependencies=[Depends(current_user)])

MAX_COOKS = 10  # per person, or per household
MAX_ITEMS = 100
NAME_MAX = 120


class CookItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    food_id: int = Field(ge=1, le=2**63 - 1)
    servings: float = Field(gt=0, le=MAX_SERVINGS, allow_inf_nan=False)


class CookIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=NAME_MAX)
    meal_id: int | None = Field(default=None, ge=1, le=2**63 - 1)
    items: list[CookItemIn] | None = Field(default=None, max_length=MAX_ITEMS)
    client_id: ClientId = None  # the iPhone app's name for it: taken once (app/phone_rows.py)


class CookItemChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    servings: float = Field(gt=0, le=MAX_SERVINGS, allow_inf_nan=False)
    adding: bool = False


class FinishIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_g: float = Field(ge=MIN_GRAMS, le=MAX_GRAMS, allow_inf_nan=False)


class CookItem(MealItem):
    id: int
    added: bool
    by: str | None  # who put it in: "You", a name, or null when nobody has or they have left the household


class Cook(BaseModel):
    id: int
    name: str
    meal_id: int | None
    items: list[CookItem]
    created_at: str
    updated_at: str


class CookList(BaseModel):
    cooks: list[Cook]
    shared: bool


# --------------------------------------------------------------------------- #
# Rows
# --------------------------------------------------------------------------- #


def _row_or_404(conn: sqlite3.Connection, user_id: int, cook_id: int) -> sqlite3.Row:
    try:
        where, params, _ = scope(conn, user_id)
        row = conn.execute(f"SELECT * FROM cooks WHERE id = ? AND {where}", (cook_id, *params)).fetchone()
    except OverflowError:  # an id beyond SQLite's 64-bit INTEGER: no such row
        row = None
    if row is None:
        raise ApiProblem(404, "That pot was not found. Someone may have finished it.")
    return row


def _names(conn: sqlite3.Connection, viewer: int) -> dict[int, str]:
    """The people whose names the viewer may see: their household's members, and themselves as "You"."""
    names = {int(r["user_id"]): r["display_name"] or r["username"] for r in conn.execute(
        """SELECT m.user_id, u.username, u.display_name FROM household_members me
           JOIN household_members m ON m.household_id = me.household_id JOIN users u ON u.id = m.user_id
           WHERE me.user_id = ?""", (viewer,))}
    return {**names, viewer: "You"}


def _view(row: sqlite3.Row, items_of: MealItems, names: dict[int, str], viewer: int) -> dict[str, Any]:
    items = [{**items_of.build(raw)[0], "id": raw["id"], "added": raw["by"] is not None, "by": names.get(raw["by"])}
             for raw in json.loads(row["items_json"])]
    return {"id": row["id"], "name": row["name"], "items": items,
            "meal_id": row["meal_id"] if row["user_id"] == viewer else None,  # the saved meal is the maker's own
            "created_at": row["created_at"], "updated_at": row["updated_at"]}


def _one(conn: sqlite3.Connection, user_id: int, cook_id: int) -> dict[str, Any]:
    return _view(_row_or_404(conn, user_id, cook_id), MealItems(conn), _names(conn, user_id), user_id)


def _save(conn: sqlite3.Connection, user_id: int, row: sqlite3.Row, items: list[dict[str, Any]], *, next_item: int | None = None) -> dict[str, Any]:
    conn.execute("UPDATE cooks SET items_json = ?, next_item = ?, updated_at = ? WHERE id = ?",  # _row_or_404 checked the scope
                 (json.dumps(items), next_item or row["next_item"], utcnow(), row["id"]))
    conn.commit()
    return _one(conn, user_id, row["id"])


def _item_or_404(items: list[dict[str, Any]], item_id: int) -> dict[str, Any]:
    found = next((i for i in items if i["id"] == item_id), None)
    if found is None:
        raise ApiProblem(404, "That is no longer on the list.")
    return found


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #


@router.get("", response_model=CookList)
def list_cooks(user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    where, params, household_id = scope(conn, user.id)
    rows = (conn.execute(f"SELECT * FROM cooks WHERE {where} ORDER BY created_at DESC, id DESC", params).fetchall()
            if table_exists(conn, "cooks") else [])
    items_of, names = MealItems(conn), _names(conn, user.id)
    items_of.load_meals(rows)
    return {"cooks": [_view(r, items_of, names, user.id) for r in rows], "shared": household_id is not None}


@router.post("", response_model=Cook, status_code=201)
def create_cook(body: CookIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    phone_rows.refuse_known(conn, user.id, "cook", body.client_id)
    listed: list[dict[str, Any]] = []
    if body.meal_id is not None:
        meal = conn.execute("SELECT items_json FROM meal_templates WHERE id = ? AND user_id = ?", (body.meal_id, user.id)).fetchone()
        if meal is None:
            raise ApiProblem(404, "That recipe was not found.")
        listed = parse_items(meal["items_json"])[:MAX_ITEMS]
    if body.items is not None:
        listed = [i.model_dump() for i in body.items]
        for i in listed:
            get_food_or_404(conn, user.id, i["food_id"])
    items = [{"id": n, "food_id": i["food_id"], "servings": i["servings"], "by": None} for n, i in enumerate(listed, start=1)]
    begin_immediate(conn)
    where, params, household_id = scope(conn, user.id)
    if conn.execute(f"SELECT COUNT(*) FROM cooks WHERE {where}", params).fetchone()[0] >= MAX_COOKS:
        raise ApiProblem(409, f"You can cook at most {MAX_COOKS} pots at once. Finish or remove one first.", reason="cooks_full")
    now = utcnow()
    cur = conn.execute("""INSERT INTO cooks (user_id, household_id, name, meal_id, items_json, next_item, created_at, updated_at)
                          VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                       (user.id, household_id, body.name, body.meal_id, json.dumps(items), len(items) + 1, now, now))
    phone_rows.note(conn, user.id, "cook", body.client_id, int(cur.lastrowid))
    conn.commit()
    return _one(conn, user.id, int(cur.lastrowid))


@router.get("/{cook_id}", response_model=Cook)
def get_cook(cook_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    return _one(conn, user.id, cook_id)


@router.delete("/{cook_id}", status_code=204, response_class=Response)
def delete_cook(cook_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _row_or_404(conn, user.id, cook_id)
    conn.execute("DELETE FROM cooks WHERE id = ?", (cook_id,))  # _row_or_404 checked the scope
    conn.commit()
    return Response(status_code=204)


@router.post("/{cook_id}/items", response_model=Cook, status_code=201)
def add_item(cook_id: int, body: CookItemIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    begin_immediate(conn)
    row = _row_or_404(conn, user.id, cook_id)
    get_food_or_404(conn, user.id, body.food_id)
    items = json.loads(row["items_json"])
    if len(items) >= MAX_ITEMS:
        raise ApiProblem(409, f"A pot can hold at most {MAX_ITEMS} ingredients.", reason="cook_full")
    items.append({"id": row["next_item"], "food_id": body.food_id, "servings": float(body.servings), "by": user.id})
    return _save(conn, user.id, row, items, next_item=row["next_item"] + 1)


@router.put("/{cook_id}/items/{item_id}", response_model=Cook)
def change_item(cook_id: int, item_id: int, body: CookItemChange, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    begin_immediate(conn)
    row = _row_or_404(conn, user.id, cook_id)
    items = json.loads(row["items_json"])
    item = _item_or_404(items, item_id)
    if body.adding and item["by"] is not None:
        who = _names(conn, user.id).get(item["by"], "Someone")
        raise ApiProblem(409, f"{who} already added this.", reason="already_added")
    item["servings"] = float(body.servings)
    if body.adding:
        item["by"] = user.id
    return _save(conn, user.id, row, items)


@router.delete("/{cook_id}/items/{item_id}", response_model=Cook)
def remove_item(cook_id: int, item_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    begin_immediate(conn)
    row = _row_or_404(conn, user.id, cook_id)
    items = json.loads(row["items_json"])
    items.remove(_item_or_404(items, item_id))
    return _save(conn, user.id, row, items)


@router.post("/{cook_id}/finish", response_model=Batch, status_code=201)
def finish_cook(cook_id: int, body: FinishIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """The pot as a batch: what was put in, each food once. What nobody added is left out."""
    begin_immediate(conn)
    row = _row_or_404(conn, user.id, cook_id)
    amounts: dict[int, float] = {}
    for item in json.loads(row["items_json"]):
        if item["by"] is not None:
            amounts[item["food_id"]] = amounts.get(item["food_id"], 0.0) + item["servings"]
    if not amounts:
        raise ApiProblem(422, "Nothing is in the pot yet.")
    if any(food_for(conn, user.id, food_id) is None for food_id in amounts):
        raise ApiProblem(404, "A food in this pot no longer exists. Take it out first.")
    where, params, _ = scope(conn, user.id)
    if conn.execute(f"SELECT COUNT(*) FROM batches WHERE {where}", params).fetchone()[0] >= MAX_BATCHES:
        raise ApiProblem(409, f"You can keep at most {MAX_BATCHES} batches. Remove one you have finished first.", reason="batches_full")
    now, total = utcnow(), grams_of(tenths(body.total_g))
    cur = conn.execute(
        """INSERT INTO batches (user_id, household_id, name, meal_id, items_json, total_g, left_g, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (row["user_id"], row["household_id"], row["name"], row["meal_id"],
         json.dumps([{"food_id": f, "servings": s} for f, s in amounts.items()]), total, total, now, now))
    conn.execute("DELETE FROM cooks WHERE id = ?", (cook_id,))  # _row_or_404 checked the scope
    conn.commit()
    return batch_view(conn, user.id, int(cur.lastrowid))
