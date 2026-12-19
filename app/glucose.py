"""Blood sugar log (design note 54): a person records a reading; the app shows it with the range it falls in, nothing more.

Routes (every one needs a signed-in person and reads or writes only that person's rows; a reading that is not yours is a
404, like one that does not exist):

* ``GET /api/glucose?start=&end=`` (``YYYY-MM-DD``, both required, at most 366 days) → ``{readings: [...], show}``.
* ``POST /api/glucose`` ``{date, time?, mg_dl, context, note?}`` → 201, the stored reading.
* ``PUT /api/glucose/{id}`` the same body → 200. ``DELETE /api/glucose/{id}`` → 204.

**What the app says about a reading.** Only the range it falls in, in words and a colour (:data:`BAND_EDGES`). The edges are the
International Consensus on Time in Range (Battelino 2019, handbook source TIR19) and the hypoglycaemia levels of the ADA
Standards of Care 2026 section 6 (A26-6): very low below 54 mg/dL, low 54 to 69, in range 70 to 180, high 181 to 250, very
high above 250. Never a dose, never insulin, never advice, and never a word against treating a low (CLAUDE.md).

``show`` is true when the profile names a diabetes type or the person has saved a reading: everyone else never sees the card.

Readings are health data: never logged, never sent to an AI provider or the assistant, and they leave the server only in the
person's own export. Deleting the account deletes them (``ON DELETE CASCADE``).
"""
from __future__ import annotations

import math
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response

from .auth.accounts import begin_immediate
from .auth.deps import CurrentUser, current_user
from .db import get_db, utcnow
from .log import parse_range
from .models import MAX_GLUCOSE_PER_DAY, MAX_SQLITE_INT, GlucoseCreate, GlucoseList, GlucoseOut

router = APIRouter(prefix="/api/glucose", tags=["glucose"], dependencies=[Depends(current_user)])

MG_PER_MMOL = 18.0  # mmol/L = mg/dL ÷ 18.0 (glucose, 180.16 g/mol), shown with one decimal
# (key, words, upper edge in mg/dL). Sources: TIR19 table 1; A26-6 hypoglycaemia levels 1 and 2.
BAND_EDGES: tuple[tuple[str, str, float], ...] = (("very_low", "Very low", 54), ("low", "Low", 70), ("in_range", "In range", 180),
                                                ("high", "High", 250))
INCLUSIVE = (180, 250)  # 180 is still in range and 250 still high (TIR19: "70–180", ">250")
CONTEXTS: dict[str, str] = {"fasting": "Fasting", "before_meal": "Before a meal", "after_meal": "After a meal",
                            "bedtime": "Bedtime", "other": "Other"}
COLUMNS = "id, date, time, mg_dl, context, note, source, source_key, client_id, created_at"
CSV_COLUMNS: tuple[str, ...] = ("id", "date", "time", "mg_dl", "context", "note", "source", "created_at")
ORDER = "ORDER BY date, time IS NOT NULL, time, id"


def band(mg_dl: float) -> tuple[str, str]:
    """The band key and its words for a reading: below 54, below 70, up to 180, up to 250, above 250 (mg/dL)."""
    value = float(mg_dl)
    for key, words, upper in BAND_EDGES:
        if value < upper or (upper in INCLUSIVE and value <= upper):
            return key, words
    return "very_high", "Very high"


def round1(x: float) -> float:
    """One decimal, halves up, as the browser's ``Math.round(x * 10) / 10``."""
    return math.floor(float(x) * 10 + 0.5) / 10


def to_mmol(mg_dl: float) -> float:
    return round1(float(mg_dl) / MG_PER_MMOL)


def row_to_reading(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    key, words = band(row["mg_dl"])
    return {
        "id": row["id"], "date": row["date"], "time": row["time"], "mg_dl": round1(row["mg_dl"]),
        "mmol_l": to_mmol(row["mg_dl"]), "context": row["context"], "note": row["note"] or "", "source": row["source"],
        "band": key, "band_label": words, "created_at": row["created_at"],
    }


def export_rows(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """Every reading of ``user_id`` for the export, oldest first."""
    rows = conn.execute(f"SELECT {COLUMNS} FROM glucose_readings WHERE user_id = ? {ORDER}", (int(user_id),)).fetchall()
    return [{**{k: row[k] for k in CSV_COLUMNS}, "source_key": row["source_key"], "client_id": row["client_id"]} for row in rows]


def shows(conn: sqlite3.Connection, user_id: int) -> bool:
    """Whether the card shows: a diabetes type the person chose, or any reading saved."""
    from .profile import get_profile
    profile = get_profile(conn, user_id)
    if profile.get("diabetes_chosen") and profile.get("diabetes") not in (None, "", "none"):
        return True
    return conn.execute("SELECT 1 FROM glucose_readings WHERE user_id = ? LIMIT 1", (int(user_id),)).fetchone() is not None


def _check_day_not_full(conn: sqlite3.Connection, user_id: int, day: str, *, except_id: int | None = None) -> None:
    sql, params = "SELECT COUNT(*) FROM glucose_readings WHERE user_id = ? AND date = ?", [int(user_id), day]
    if except_id is not None:
        sql += " AND id <> ?"
        params.append(int(except_id))
    if int(conn.execute(sql, params).fetchone()[0]) >= MAX_GLUCOSE_PER_DAY:
        raise HTTPException(status_code=400, detail=f"too many readings for one day (max {MAX_GLUCOSE_PER_DAY})")


def _fetch(conn: sqlite3.Connection, user_id: int, reading_id: int) -> sqlite3.Row:
    row = None
    if 1 <= reading_id <= MAX_SQLITE_INT:
        row = conn.execute(f"SELECT {COLUMNS} FROM glucose_readings WHERE id = ? AND user_id = ?", (reading_id, user_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Reading not found")
    return row


@router.get("", response_model=GlucoseList)
def list_readings(user: CurrentUser, conn: sqlite3.Connection = Depends(get_db), start: str | None = None,
                  end: str | None = None) -> dict[str, Any]:
    start_s, end_s = parse_range(start, end)
    rows = conn.execute(f"SELECT {COLUMNS} FROM glucose_readings WHERE user_id = ? AND date >= ? AND date <= ? {ORDER}",
                        (user.id, start_s, end_s)).fetchall()
    return {"readings": [row_to_reading(r) for r in rows if r["context"] in CONTEXTS], "show": shows(conn, user.id)}


@router.post("", status_code=201, response_model=GlucoseOut)
def create_reading(body: GlucoseCreate, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    begin_immediate(conn)
    _check_day_not_full(conn, user.id, body.date)
    now = utcnow()
    cur = conn.execute(
        "INSERT INTO glucose_readings (user_id, date, time, mg_dl, context, note, source, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, 'manual', ?, ?)",
        (user.id, body.date, body.time, round1(body.mg_dl), body.context, body.note, now, now),
    )
    conn.commit()
    return row_to_reading(_fetch(conn, user.id, int(cur.lastrowid)))


@router.put("/{reading_id}", response_model=GlucoseOut)
def update_reading(reading_id: int, body: GlucoseCreate, user: CurrentUser,
                   conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    begin_immediate(conn)
    _fetch(conn, user.id, reading_id)
    _check_day_not_full(conn, user.id, body.date, except_id=reading_id)
    conn.execute(
        "UPDATE glucose_readings SET date = ?, time = ?, mg_dl = ?, context = ?, note = ?, updated_at = ? WHERE id = ? AND user_id = ?",
        (body.date, body.time, round1(body.mg_dl), body.context, body.note, utcnow(), reading_id, user.id),
    )
    conn.commit()
    return row_to_reading(_fetch(conn, user.id, reading_id))


@router.delete("/{reading_id}", status_code=204)
def delete_reading(reading_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _fetch(conn, user.id, reading_id)
    conn.execute("DELETE FROM glucose_readings WHERE id = ? AND user_id = ?", (reading_id, user.id))
    conn.commit()
    return Response(status_code=204)
