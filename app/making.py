"""Make it: a saved meal's photo and the order it is made in (design note 40; schema step 40, ``meal_making``).

* ``GET /api/meals/{id}/photo`` → ``{"jpeg": <base64>, "sha": ...}``; 404 when the meal has no photo.
* ``PUT /api/meals/{id}/photo`` ``{"jpeg": <base64>}`` → the saved meal. The photo is checked and rewritten by
  :func:`app.imagecheck.check_jpeg` (JPEG only, no metadata kept) and may be at most :data:`MAX_PHOTO_BYTES`.
* ``DELETE /api/meals/{id}/photo`` → 204.
* ``PUT /api/meals/{id}/make-order`` ``{"food_ids": [...] | null}`` → the saved meal. Each id must be a food of the meal; null goes
  back to the app's own order.

The photo travels as base64 inside JSON so the same route works through the demo, the iPhone app and the server. Everything is
scoped to the person: someone else's saved meal is 404. The saved meal shows ``photo`` (the first 16 characters of the photo's
SHA-256, or null) and ``make_order`` (the stored ids, or null).
"""
from __future__ import annotations

import base64
import binascii
import json
import sqlite3
from typing import Any, Iterable

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import get_db, table_exists, utcnow
from .imagecheck import ImageRejected, check_jpeg
from .models import MealTemplate

router = APIRouter(prefix="/api/meals", tags=["meals"], dependencies=[Depends(current_user)])

MAX_PHOTO_BYTES = 400_000  # the page sends at most 1024 px on the long side, which is far less
MAX_ORDER = 200  # more ids than any saved meal has items


class PhotoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    jpeg: str = Field(max_length=(MAX_PHOTO_BYTES * 4) // 3 + 8)


class PhotoOut(BaseModel):
    jpeg: str
    sha: str


class MakeOrderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    food_ids: list[int] | None = Field(default=None, max_length=MAX_ORDER)


def _ready(conn: sqlite3.Connection) -> bool:
    return table_exists(conn, "meal_making")


def making_of(conn: sqlite3.Connection, user_id: int, meal_ids: Iterable[int]) -> dict[int, dict[str, Any]]:
    """``{meal_id: {"photo": short sha | None, "make_order": [ids] | None}}`` for the meals that have a row."""
    ids = [int(i) for i in meal_ids]
    if not ids or not _ready(conn):
        return {}
    out: dict[int, dict[str, Any]] = {}
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        marks = ", ".join("?" * len(chunk))
        for row in conn.execute(f"SELECT meal_id, photo_sha, make_order_json FROM meal_making WHERE user_id = ? AND meal_id IN ({marks})",
                                (int(user_id), *chunk)):
            out[int(row["meal_id"])] = {"photo": row["photo_sha"][:16] if row["photo_sha"] else None,
                                        "make_order": parse_order(row["make_order_json"])}
    return out


def parse_order(text: str | None) -> list[int] | None:
    try:
        value = json.loads(text) if text else None
    except json.JSONDecodeError:
        return None
    if not isinstance(value, list):
        return None
    ids = [v for v in value if isinstance(v, int) and not isinstance(v, bool)]
    return ids or None


def _meal_or_404(conn: sqlite3.Connection, user_id: int, meal_id: int) -> sqlite3.Row:
    from .meals import get_template_or_404
    return get_template_or_404(conn, user_id, meal_id)


def _view(conn: sqlite3.Connection, user_id: int, meal_id: int) -> dict[str, Any]:
    from .meals import fetch_template, row_to_template
    return row_to_template(conn, fetch_template(conn, user_id, meal_id))


def _upsert(conn: sqlite3.Connection, user_id: int, meal_id: int, **fields: Any) -> None:
    row = conn.execute("SELECT 1 FROM meal_making WHERE meal_id = ? AND user_id = ?", (meal_id, user_id)).fetchone()
    now = utcnow()
    if row is None:
        conn.execute("INSERT INTO meal_making (meal_id, user_id, photo, photo_sha, make_order_json, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                     (meal_id, user_id, fields.get("photo"), fields.get("photo_sha"), fields.get("make_order_json"), now))
    else:
        sets = ", ".join(f"{k} = ?" for k in fields)
        conn.execute(f"UPDATE meal_making SET {sets}, updated_at = ? WHERE meal_id = ? AND user_id = ?",
                     (*fields.values(), now, meal_id, user_id))
    # A row with neither a photo nor an order is not kept.
    conn.execute("DELETE FROM meal_making WHERE meal_id = ? AND user_id = ? AND photo IS NULL AND make_order_json IS NULL",
                 (meal_id, user_id))


@router.get("/{meal_id}/photo", response_model=PhotoOut)
def get_photo(meal_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _meal_or_404(conn, user.id, meal_id)
    return photo_of(conn, user.id, meal_id)


def photo_of(conn: sqlite3.Connection, user_id: int, meal_id: int) -> dict[str, Any]:
    """The photo of ``user_id``'s saved meal. The caller has checked who may see it."""
    row = conn.execute("SELECT photo, photo_sha FROM meal_making WHERE meal_id = ? AND user_id = ? AND photo IS NOT NULL",
                       (meal_id, user_id)).fetchone()
    if row is None:
        raise ApiProblem(404, "This saved meal has no photo.")
    return {"jpeg": base64.b64encode(row["photo"]).decode("ascii"), "sha": row["photo_sha"][:16]}


@router.put("/{meal_id}/photo", response_model=MealTemplate)
def put_photo(meal_id: int, body: PhotoIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _meal_or_404(conn, user.id, meal_id)
    try:
        raw = base64.b64decode(body.jpeg, validate=True)
    except (binascii.Error, ValueError):
        raise ApiProblem(422, "The photo could not be read.", reason="not_base64") from None
    try:
        checked = check_jpeg(raw, max_bytes=MAX_PHOTO_BYTES)
    except ImageRejected as exc:
        raise ApiProblem(exc.status, str(exc), reason=exc.reason) from None
    _upsert(conn, user.id, meal_id, photo=checked.data, photo_sha=checked.sha256)
    conn.commit()
    return _view(conn, user.id, meal_id)


@router.delete("/{meal_id}/photo", status_code=204, response_class=Response)
def delete_photo(meal_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _meal_or_404(conn, user.id, meal_id)
    _upsert(conn, user.id, meal_id, photo=None, photo_sha=None)
    conn.commit()
    return Response(status_code=204)


@router.put("/{meal_id}/make-order", response_model=MealTemplate)
def put_make_order(meal_id: int, body: MakeOrderIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    from .meals import parse_items
    row = _meal_or_404(conn, user.id, meal_id)
    order = None
    if body.food_ids:
        in_meal = {item["food_id"] for item in parse_items(row["items_json"])}
        stray = [i for i in body.food_ids if i not in in_meal]
        if stray:
            raise ApiProblem(422, "Every food in the order must be in the saved meal.", reason="not_in_meal")
        order = json.dumps(list(dict.fromkeys(body.food_ids)))
    _upsert(conn, user.id, meal_id, make_order_json=order)
    conn.commit()
    return _view(conn, user.id, meal_id)
