"""Open Food Facts foods the person checked against the label (schema step 79, ``food_checks``).

Volunteers fill in Open Food Facts, so its foods carry a red "double check" tag until the person says the numbers match the label.

* ``GET /api/foods/checks``: ``checks``, what the person checked, and ``double_check``, the ids of the foods they can see that still
  need it. Screens that know only a food's id (the pantry, a recipe) use the second list.
* ``PUT /api/foods/checks/{gtin}`` with ``{"mark", "at"?}``: the person checked these numbers. ``mark: null`` takes it back.

A check belongs to one person and one barcode, and it names the numbers it was made on (:func:`mark_of`). When the product's numbers
change, the mark no longer fits and the food needs a new check. A number that is not listed is part of the mark too: a check never turns
"not listed" into 0. ``at`` lets the iPhone app send a check it made earlier; the newest one wins, so two devices agree in any order.

A food the person corrected is their own food and needs no check. A food kept for treating a low never asks for one: nothing may stand in
the way of treating a low. The browser's twin is ``js/engine/food_checks.js``.
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from datetime import UTC
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from . import foods, gtin as gtins
from .auth.deps import CurrentUser
from .auth.errors import ApiProblem
from .barcode import from_off
from .db import get_db, table_exists, utcnow
from .household import household_of, shared_food_ids
from .nutrients import NUTRIENT_KEYS

router = APIRouter(prefix="/api/foods/checks", tags=["foods"])
MAX_CHECKS = 5000  # per person
MARK_PATTERN = r"^(-|[0-9]{1,10})(\.(-|[0-9]{1,10})){1,40}$"


class FoodCheck(BaseModel):
    gtin: str
    mark: str | None = Field(description="The numbers that were checked; null when the person took the check back.")
    checked_at: str


class FoodChecks(BaseModel):
    checks: list[FoodCheck]
    double_check: list[int] = Field(description="Foods from Open Food Facts that this person can see and has not checked.")


class FoodCheckBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mark: Annotated[str, StringConstraints(max_length=300, pattern=MARK_PATTERN)] | None
    at: AwareDatetime | None = None


def mark_of(food: Mapping[str, Any]) -> str:
    """The serving weight and every nutrient as the API shows them, in thousandths; ``-`` for a number that is not listed."""
    values = [food["serving_g"], *(food["nutrients"].get(key) for key in NUTRIENT_KEYS)]
    return ".".join("-" if v is None else str(round(float(v) * 1000)) for v in values)


def export_rows(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """The person's checks, by barcode; [] on an older schema."""
    if not table_exists(conn, "food_checks"):
        return []
    rows = conn.execute("SELECT gtin, mark, checked_at FROM food_checks WHERE user_id = ? ORDER BY gtin", (int(user_id),)).fetchall()
    return [dict(r) for r in rows]


def _view(conn: sqlite3.Connection, user_id: int) -> dict[str, Any]:
    checks = export_rows(conn, user_id)
    marks = {c["gtin"]: c["mark"] for c in checks}
    hid = household_of(conn, user_id)
    shared = sorted(shared_food_ids(conn, hid)) if hid is not None else []  # a food another member scanned can be in the shared kitchen
    rows = conn.execute(
        f"""SELECT f.* FROM foods f WHERE (f.source = 'off' OR f.source_license LIKE '%ODbL-1.0%')
            AND ({foods.access_clause('f')} OR f.id IN (SELECT value FROM json_each(?))) ORDER BY f.id""",
        (*foods.access_params(user_id), json.dumps(shared)),
    ).fetchall()
    return {"checks": checks,
            "double_check": [int(r["id"]) for r in rows if from_off(r) and "hypo_treatment" not in foods.parse_flags(r["flags_json"])
                             and marks.get(r["gtin"]) != mark_of(foods.row_to_food(r))]}


@router.get("", response_model=FoodChecks)
def list_checks(user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    return _view(conn, user.id)


@router.put("/{gtin}", response_model=FoodChecks)
def put_check(gtin: str, body: FoodCheckBody, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    try:
        code = gtins.normalize(gtin)
    except gtins.GtinError as exc:
        raise ApiProblem(400, str(exc)) from None
    now = utcnow()
    at = min(body.at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), now) if body.at else now  # a clock that runs ahead does not win for ever
    if conn.execute("SELECT COUNT(*) FROM food_checks WHERE user_id = ? AND gtin != ?", (user.id, code)).fetchone()[0] >= MAX_CHECKS:
        raise ApiProblem(409, f"You can keep {MAX_CHECKS} checked foods.")
    conn.execute(
        """INSERT INTO food_checks (user_id, gtin, mark, checked_at) VALUES (?, ?, ?, ?)
           ON CONFLICT (user_id, gtin) DO UPDATE SET mark = excluded.mark, checked_at = excluded.checked_at
           WHERE excluded.checked_at >= food_checks.checked_at""",
        (user.id, code, body.mark, at),
    )
    conn.commit()
    return _view(conn, user.id)
