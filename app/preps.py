"""Meal prep: containers made ahead and eaten one at a time (design note 56; schema step 60, ``preps`` and ``prep_uses``).

* ``GET /api/preps`` → ``{"preps": [...]}``, newest first.
* ``POST /api/preps`` ``{"name", "items": [{"food_id", "servings", "later"?}], "containers", "meal"?, "place"?, "prep_on"?,
  "best_before"?, "made"?, "meal_id"?}`` → the new prep (201). ``items`` is what one container holds; a ``later`` food is added
  on the day it is eaten.
* ``PUT /api/preps/{id}`` takes the same fields and ``gone``, the containers thrown out. ``meal_id`` stays as it was.
* ``DELETE /api/preps/{id}`` → 204. What was logged or planned from it stays.
* ``POST /api/preps/{id}/plan`` ``{"dates", "meal"}`` → one container on each date, as planned entries.
* ``POST /api/preps/{id}/eat`` ``{"date", "meal", "amounts"?}`` → one container logged as eaten. ``amounts`` is what was really in
  it, one number for each item. A container of this prep already planned by the person for that day and meal is the one eaten.

A container on someone's day is a row of ``prep_uses`` naming its log entries. Whether it is planned or eaten is read from those
entries, so what a person does on Today counts without a second step, and deleting the entries puts the container back.

Every route needs a signed-in person and is scoped to them, or to their household (:func:`app.household.scope`): anyone else's prep
is 404. A household sees how many containers are planned and eaten, never whose they are. The log written to is always the
person's own. The browser's twin is ``js/mock/preps.js``, checked by ``tests/data/prep_vectors.json``.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import phone_rows
from .auth.accounts import begin_immediate
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import get_db, table_exists, utcnow
from .foods import get_food_or_404
from .household import food_for, scope
from .log import fetch_entry, fetch_entry_by_client_id, insert_entry, resolve_purpose, row_to_entry
from .meals import MealItems, worst_rating
from .models import MAX_SERVINGS, Entry, Meal, MealItem, Number, Rating, validate_date
from .nutrients import add_totals, count_unknown, empty_totals, round_nutrients
from .phone_rows import ClientId

router = APIRouter(prefix="/api/preps", tags=["preps"], dependencies=[Depends(current_user)])

MAX_PREPS = 50  # per person, or per household
MAX_CONTAINERS = 60
MAX_ITEMS = 100
MAX_DATES = 31
NAME_MAX = 120
GROUP_NAME_MAX = 80  # log_entries.group_name
FOOD_GONE = "A food in this prep no longer exists. Change the prep first."


class PrepItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    food_id: int = Field(ge=1, le=2**63 - 1)
    servings: float = Field(gt=0, le=MAX_SERVINGS, allow_inf_nan=False)
    later: bool = False


class _PrepFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=NAME_MAX)
    items: list[PrepItemIn] = Field(min_length=1, max_length=MAX_ITEMS)
    containers: int = Field(ge=1, le=MAX_CONTAINERS)
    meal: Meal = "breakfast"
    place: Literal["fridge", "freezer", "cupboard"] = "fridge"
    prep_on: str | None = None
    best_before: str | None = None
    made: bool = False

    @field_validator("prep_on", "best_before")
    @classmethod
    def _date(cls, value: str | None) -> str | None:
        return None if value is None else validate_date(value)


class PrepIn(_PrepFields):
    meal_id: int | None = Field(default=None, ge=1, le=2**63 - 1)
    client_id: ClientId = None  # the iPhone app's name for it: taken once (app/phone_rows.py)


class PrepChange(_PrepFields):
    gone: int = Field(default=0, ge=0, le=MAX_CONTAINERS)


class PlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dates: list[str] = Field(min_length=1, max_length=MAX_DATES)
    meal: Meal

    @field_validator("dates")
    @classmethod
    def _dates(cls, value: list[str]) -> list[str]:
        return sorted({validate_date(d) for d in value})


class EatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: str
    meal: Meal
    amounts: list[float | None] | None = Field(default=None, max_length=MAX_ITEMS)

    @field_validator("date")
    @classmethod
    def _date(cls, value: str) -> str:
        return validate_date(value)

    @field_validator("amounts")
    @classmethod
    def _amounts(cls, value: list[float | None] | None) -> list[float | None] | None:
        if value is not None and any(a is not None and not 0 <= a <= MAX_SERVINGS for a in value):
            raise ValueError(f"each amount must be from 0 to {MAX_SERVINGS:g} servings")
        return value


class PrepItem(MealItem):
    later: bool


class PrepDay(BaseModel):
    date: str
    meal: Meal
    status: Literal["planned", "eaten"]


class Prep(BaseModel):
    id: int
    name: str
    meal_id: int | None
    items: list[PrepItem]
    containers: int
    gone: int
    eaten: int
    planned: int
    left: int
    meal: Meal
    place: str
    prep_on: str | None
    best_before: str | None
    made_at: str | None
    totals: dict[str, Number | None]
    unknown: dict[str, int]
    kidney_rating: Rating
    days: list[PrepDay]
    created_at: str
    updated_at: str


class PrepList(BaseModel):
    preps: list[Prep]


class PrepResult(BaseModel):
    entries: list[Entry]
    prep: Prep


# --------------------------------------------------------------------------- #
# Rows
# --------------------------------------------------------------------------- #


def _rows(conn: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    if not table_exists(conn, "preps"):
        return []
    where, params, _ = scope(conn, user_id)
    return conn.execute(f"SELECT * FROM preps WHERE {where} ORDER BY created_at DESC, id DESC", params).fetchall()


def _row_or_404(conn: sqlite3.Connection, user_id: int, prep_id: int) -> sqlite3.Row:
    try:
        where, params, _ = scope(conn, user_id)
        row = conn.execute(f"SELECT * FROM preps WHERE id = ? AND {where}", (prep_id, *params)).fetchone()
    except OverflowError:  # an id beyond SQLite's 64-bit INTEGER: no such row
        row = None
    if row is None:
        raise ApiProblem(404, "That prep was not found.")
    return row


def _uses(conn: sqlite3.Connection, prep_id: int) -> list[dict[str, Any]]:
    """The containers on someone's day that still have a log entry, oldest day first. Eaten once any of its foods is eaten."""
    out = []
    for use in conn.execute("SELECT * FROM prep_uses WHERE prep_id = ? ORDER BY date, id", (prep_id,)).fetchall():
        entries = [e for e in (fetch_entry_by_client_id(conn, use["user_id"], c) for c in json.loads(use["entries_json"])) if e is not None]
        if entries:
            first = entries[0]  # the person may have moved it to another day or meal on Today
            out.append({"id": use["id"], "user_id": use["user_id"], "date": first["date"], "meal": first["meal"], "entries": entries,
                        "status": "eaten" if any(e["status"] == "eaten" for e in entries) else "planned"})
    return sorted(out, key=lambda u: (u["date"], u["id"]))


def _left(row: sqlite3.Row, uses: list[dict[str, Any]]) -> int:
    return max(row["containers"] - row["gone"] - sum(1 for u in uses if u["status"] == "eaten"), 0)


def _view(conn: sqlite3.Connection, row: sqlite3.Row, items_of: MealItems, viewer: int) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    totals = empty_totals()
    unknown: dict[str, int] = {}
    for raw in json.loads(row["items_json"]):
        item, scaled = items_of.build(raw)
        if scaled is not None:
            add_totals(totals, scaled)
            count_unknown(unknown, scaled)
        items.append({**item, "later": raw["later"]})
    uses = _uses(conn, row["id"])
    return {
        "id": row["id"], "name": row["name"], "items": items,
        "meal_id": row["meal_id"] if row["user_id"] == viewer else None,  # the saved meal is the maker's own
        "containers": row["containers"], "gone": row["gone"],
        "eaten": sum(1 for u in uses if u["status"] == "eaten"), "planned": sum(1 for u in uses if u["status"] == "planned"),
        "left": _left(row, uses),
        "meal": row["meal"], "place": row["place"], "prep_on": row["prep_on"], "best_before": row["best_before"], "made_at": row["made_at"],
        "totals": round_nutrients(totals), "unknown": unknown, "kidney_rating": worst_rating(i["kidney_rating"] for i in items),
        "days": [{"date": u["date"], "meal": u["meal"], "status": u["status"]} for u in uses if u["user_id"] == viewer],
        "created_at": row["created_at"], "updated_at": row["updated_at"],
    }


def _one(conn: sqlite3.Connection, user_id: int, prep_id: int) -> dict[str, Any]:
    return _view(conn, _row_or_404(conn, user_id, prep_id), MealItems(conn), int(user_id))


def _items_json(items: list[PrepItemIn]) -> str:
    return json.dumps([{"food_id": i.food_id, "servings": float(i.servings), "later": i.later} for i in items])


def log_together(conn: sqlite3.Connection, user_id: int, name: str, used: list[tuple[sqlite3.Row, float]], *, date: str, meal: str,
                 status: str, group_meal_id: int | None = None) -> tuple[list[int], list[str]]:
    """Log foods as one item called ``name``. The entries' ids and client ids. The caller commits."""
    group = str(uuid.uuid4()) if len(used) > 1 else None
    ids, client_ids = [], []
    for food, servings in used:
        client_ids.append(str(uuid.uuid4()))
        ids.append(insert_entry(
            conn, user_id=user_id, date=date, meal=meal, food=food, servings=servings, grams=None,
            note=None if group else f"From {name}", status=status, client_id=client_ids[-1],
            purpose=resolve_purpose(food, None),  # a food for treating a low stays marked as one, as with a saved meal
            group_id=group, group_name=name[:GROUP_NAME_MAX].strip() if group else None,
            group_meal_id=group_meal_id if group else None,
        ))
    return ids, client_ids


def _log_container(conn: sqlite3.Connection, user_id: int, row: sqlite3.Row, *, date: str, meal: str, status: str,
                   amounts: list[float | None] | None = None) -> list[int]:
    """One container in the person's log, as one item named after the prep, and its ``prep_uses`` row. The caller commits."""
    items = json.loads(row["items_json"])
    if amounts is None:
        amounts = [float(i["servings"]) for i in items]
    if len(amounts) != len(items):
        raise ApiProblem(422, f"amounts must have one value for each of the {len(items)} items")
    used = [(item, float(a)) for item, a in zip(items, amounts) if a]
    if not used:
        raise ApiProblem(422, "amounts leave out every item")
    foods = [food_for(conn, user_id, item["food_id"]) for item, _ in used]  # the person's own, or named by their household
    if any(food is None for food in foods):  # checked before anything is logged
        raise ApiProblem(404, FOOD_GONE)
    ids, client_ids = log_together(conn, user_id, row["name"], [(food, a) for (_, a), food in zip(used, foods)], date=date, meal=meal, status=status,
                                   group_meal_id=row["meal_id"] if row["user_id"] == user_id else None)
    conn.execute("INSERT INTO prep_uses (prep_id, user_id, date, meal, entries_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                 (row["id"], user_id, date, meal, json.dumps(client_ids), utcnow()))
    return ids


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #


@router.get("", response_model=PrepList)
def list_preps(user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    rows = _rows(conn, user.id)
    items_of = MealItems(conn)
    items_of.load_meals(rows)
    return {"preps": [_view(conn, r, items_of, user.id) for r in rows]}


@router.post("", response_model=Prep, status_code=201)
def create_prep(body: PrepIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    phone_rows.refuse_known(conn, user.id, "prep", body.client_id)
    for item in body.items:
        get_food_or_404(conn, user.id, item.food_id)
    meal_id = None
    if body.meal_id is not None:  # only a saved meal of the person's own is kept as the link
        found = conn.execute("SELECT id FROM meal_templates WHERE id = ? AND user_id = ?", (body.meal_id, user.id)).fetchone()
        meal_id = int(found["id"]) if found else None
    where, params, household_id = scope(conn, user.id)
    if conn.execute(f"SELECT COUNT(*) FROM preps WHERE {where}", params).fetchone()[0] >= MAX_PREPS:
        raise ApiProblem(409, f"You can keep at most {MAX_PREPS} preps. Remove one you have finished first.", reason="preps_full")
    now = utcnow()
    cur = conn.execute(
        """INSERT INTO preps (user_id, household_id, name, meal_id, items_json, containers, meal, place, prep_on, best_before,
                              made_at, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (user.id, household_id, body.name, meal_id, _items_json(body.items), body.containers, body.meal, body.place, body.prep_on,
         body.best_before, now if body.made else None, now, now),
    )
    phone_rows.note(conn, user.id, "prep", body.client_id, int(cur.lastrowid))
    conn.commit()
    return _one(conn, user.id, int(cur.lastrowid))


@router.put("/{prep_id}", response_model=Prep)
def change_prep(prep_id: int, body: PrepChange, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    row = _row_or_404(conn, user.id, prep_id)
    for item in body.items:
        if food_for(conn, user.id, item.food_id) is None:
            raise ApiProblem(404, f"food {item.food_id} not found")
    now = utcnow()
    conn.execute(
        """UPDATE preps SET name = ?, items_json = ?, containers = ?, gone = ?, meal = ?, place = ?, prep_on = ?, best_before = ?,
                            made_at = ?, updated_at = ? WHERE id = ?""",  # _row_or_404 checked the scope
        (body.name, _items_json(body.items), body.containers, body.gone, body.meal, body.place, body.prep_on, body.best_before,
         (row["made_at"] or now) if body.made else None, now, prep_id))
    conn.commit()
    return _one(conn, user.id, prep_id)


@router.delete("/{prep_id}", status_code=204, response_class=Response)
def delete_prep(prep_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _row_or_404(conn, user.id, prep_id)
    conn.execute("DELETE FROM preps WHERE id = ?", (prep_id,))  # _row_or_404 checked the scope
    conn.commit()
    return Response(status_code=204)


def _result(conn: sqlite3.Connection, user_id: int, prep_id: int, ids: list[int]) -> dict[str, Any]:
    return {"entries": [row_to_entry(fetch_entry(conn, user_id, i)) for i in ids], "prep": _one(conn, user_id, prep_id)}


@router.post("/{prep_id}/plan", response_model=PrepResult, status_code=201)
def plan_prep(prep_id: int, body: PlanIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    begin_immediate(conn)  # two people of a household planning at once cannot take the same container
    row = _row_or_404(conn, user.id, prep_id)
    uses = _uses(conn, prep_id)
    free = max(_left(row, uses) - sum(1 for u in uses if u["status"] == "planned"), 0)
    if len(body.dates) > free:
        raise ApiProblem(409, f"{free or 'None'} of the containers {'is' if free == 1 else 'are'} free to plan.", reason="prep_full")
    ids = [i for day in body.dates for i in _log_container(conn, user.id, row, date=day, meal=body.meal, status="planned")]
    conn.commit()
    return _result(conn, user.id, prep_id, ids)


@router.post("/{prep_id}/eat", response_model=PrepResult, status_code=201)
def eat_prep(prep_id: int, body: EatIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    begin_immediate(conn)
    row = _row_or_404(conn, user.id, prep_id)
    if row["made_at"] is None:
        raise ApiProblem(409, "This is not prepped yet.", reason="prep_not_made")
    uses = _uses(conn, prep_id)
    if _left(row, uses) == 0:
        raise ApiProblem(409, "There are no containers left.", reason="prep_empty")
    planned = next((u for u in uses if u["user_id"] == user.id and u["status"] == "planned" and u["date"] == body.date
                    and u["meal"] == body.meal), None)
    if planned is not None and body.amounts is None:
        ids = [e["id"] for e in planned["entries"]]
        conn.executemany("UPDATE log_entries SET status = 'eaten', updated_at = ? WHERE id = ? AND user_id = ?",
                         [(utcnow(), i, user.id) for i in ids])
    else:
        ids = _log_container(conn, user.id, row, date=body.date, meal=body.meal, status="eaten", amounts=body.amounts)
        if planned is not None:  # what was really in it takes the place of the plan
            conn.executemany("DELETE FROM log_entries WHERE id = ? AND user_id = ?", [(e["id"], user.id) for e in planned["entries"]])
            conn.execute("DELETE FROM prep_uses WHERE id = ?", (planned["id"],))
    conn.commit()
    return _result(conn, user.id, prep_id, ids)
