"""The household's meal plan: what the house is cooking, day by day (design note 44 §2.1 and §4.3; schema step 44).

* ``GET /api/household/plan?start=&end=`` → ``{"plan": [...]}``, by date, meal and id. At most 62 days at once.
* ``POST /api/household/plan`` ``{"date", "meal", "meal_id" | "food_id", "servings", "note"}`` → the planned row (201).
* ``PUT /api/household/plan/{id}`` ``{"date", "meal", "servings", "note"}`` → moved or changed.
* ``DELETE /api/household/plan/{id}`` → 204.

Only people in a household have one: anyone else gets 404, and a row of another household is 404. Anyone in the household may
add, move or remove a row. A planned saved meal must be one of the person's own; a planned food must be one they may use, or one
their household already names. Nothing here is in anyone's log: each person logs their own share of what was cooked. Marking a
meal cooked, which takes its grams out of the pantry, comes with the Kitchen Wall routes (note 44 §4.2).
"""
from __future__ import annotations

import sqlite3
from datetime import date as date_cls
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import get_db, utcnow
from .household import NOT_IN_ONE, _available, food_or_404, household_of
from .models import Meal, validate_date

router = APIRouter(prefix="/api/household/plan", tags=["household"], dependencies=[Depends(current_user)])

MAX_DAYS = 62
MAX_ROWS = 2000  # per household
MAX_SERVINGS = 50.0
NOTE_MAX = 200
NOT_FOUND = "That planned meal was not found."


class PlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    date: str
    meal: Meal
    meal_id: int | None = Field(default=None, ge=1, le=2**63 - 1)
    food_id: int | None = Field(default=None, ge=1, le=2**63 - 1)
    servings: float = Field(default=1.0, gt=0, le=MAX_SERVINGS, allow_inf_nan=False)
    note: str = Field(default="", max_length=NOTE_MAX)

    @field_validator("date")
    @classmethod
    def _date(cls, value: str) -> str:
        return validate_date(value)

    @model_validator(mode="after")
    def _one_thing(self) -> "PlanIn":
        if (self.meal_id is None) == (self.food_id is None):
            raise ValueError("give either meal_id or food_id")
        return self


class PlanChange(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    date: str
    meal: Meal
    servings: float = Field(gt=0, le=MAX_SERVINGS, allow_inf_nan=False)
    note: str = Field(default="", max_length=NOTE_MAX)

    @field_validator("date")
    @classmethod
    def _date(cls, value: str) -> str:
        return validate_date(value)


class PlanRow(BaseModel):
    id: int
    date: str
    meal: str
    meal_id: int | None
    food_id: int | None
    name: str
    servings: float
    note: str
    added_by: str | None  # the name of the person who planned it
    cooked_at: str | None
    gone: bool  # the saved meal or food was deleted after it was planned
    created_at: str
    updated_at: str


class PlanList(BaseModel):
    plan: list[PlanRow]


def _household_or_404(conn: sqlite3.Connection, user_id: int) -> int:
    hid = household_of(conn, user_id)
    if hid is None:
        raise ApiProblem(404, NOT_IN_ONE)
    return hid


def _view(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"], "date": row["date"], "meal": row["meal"], "meal_id": row["meal_id"], "food_id": row["food_id"],
        "name": row["name"], "servings": row["servings"], "note": row["note"], "added_by": row["added_name"],
        "cooked_at": row["cooked_at"], "gone": row["meal_id"] is None and row["food_id"] is None,
        "created_at": row["created_at"], "updated_at": row["updated_at"],
    }


_SELECT = """SELECT p.*, COALESCE(NULLIF(u.display_name, ''), u.username) AS added_name
             FROM household_plan p LEFT JOIN users u ON u.id = p.added_by"""


def _row_or_404(conn: sqlite3.Connection, household_id: int, row_id: int) -> sqlite3.Row:
    try:
        row = conn.execute(f"{_SELECT} WHERE p.id = ? AND p.household_id = ?", (row_id, household_id)).fetchone()
    except OverflowError:
        row = None
    if row is None:
        raise ApiProblem(404, NOT_FOUND)
    return row


def rows_between(conn: sqlite3.Connection, household_id: int, start: str, end: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""{_SELECT} WHERE p.household_id = ? AND p.date BETWEEN ? AND ?
            ORDER BY p.date, CASE p.meal WHEN 'breakfast' THEN 0 WHEN 'lunch' THEN 1 WHEN 'dinner' THEN 2 ELSE 3 END, p.id""",
        (household_id, start, end)).fetchall()
    return [_view(r) for r in rows]


@router.get("", response_model=PlanList)
def list_plan(request: Request, user: CurrentUser, start: str = Query(), end: str = Query(),
              conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    try:
        first, last = validate_date(start), validate_date(end)
    except ValueError as exc:
        raise ApiProblem(400, str(exc)) from None
    days = (date_cls.fromisoformat(last) - date_cls.fromisoformat(first)).days
    if days < 0 or days >= MAX_DAYS:
        raise ApiProblem(400, f"Ask for 1 to {MAX_DAYS} days at a time, with the end on or after the start.")
    return {"plan": rows_between(conn, _household_or_404(conn, user.id), first, last)}


@router.post("", response_model=PlanRow, status_code=201)
def add_to_plan(body: PlanIn, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    hid = _household_or_404(conn, user.id)
    if body.meal_id is not None:
        found = conn.execute("SELECT id, name FROM meal_templates WHERE id = ? AND user_id = ?", (body.meal_id, user.id)).fetchone()
        if found is None:
            raise ApiProblem(404, "That saved meal was not found.")
        name = found["name"]
    else:
        name = food_or_404(conn, user.id, body.food_id)["name"]  # type: ignore[arg-type]
    if conn.execute("SELECT COUNT(*) FROM household_plan WHERE household_id = ?", (hid,)).fetchone()[0] >= MAX_ROWS:
        raise ApiProblem(409, f"The household's plan holds at most {MAX_ROWS} meals. Remove old ones first.", reason="plan_full")
    now = utcnow()
    row_id = conn.execute(
        """INSERT INTO household_plan (household_id, date, meal, meal_id, food_id, name, servings, note, added_by, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (hid, body.date, body.meal, body.meal_id, body.food_id, name, round(body.servings, 2), body.note, user.id, now, now)).lastrowid
    conn.commit()
    return _view(_row_or_404(conn, hid, int(row_id)))


@router.put("/{row_id}", response_model=PlanRow)
def change_plan(row_id: int, body: PlanChange, request: Request, user: CurrentUser,
                conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    hid = _household_or_404(conn, user.id)
    _row_or_404(conn, hid, row_id)
    conn.execute("UPDATE household_plan SET date = ?, meal = ?, servings = ?, note = ?, updated_at = ? WHERE id = ? AND household_id = ?",
                 (body.date, body.meal, round(body.servings, 2), body.note, utcnow(), row_id, hid))
    conn.commit()
    return _view(_row_or_404(conn, hid, row_id))


@router.delete("/{row_id}", status_code=204, response_class=Response)
def remove_from_plan(row_id: int, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _available(request)
    hid = _household_or_404(conn, user.id)
    _row_or_404(conn, hid, row_id)
    conn.execute("DELETE FROM household_plan WHERE id = ? AND household_id = ?", (row_id, hid))
    conn.commit()
    return Response(status_code=204)
