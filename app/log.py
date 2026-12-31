"""Food log: entries (eaten or planned) with nutrient snapshots, day / range / period
summaries, mark-eaten, copy-day, CSV export, quick add and (v0.3) batch add.

Every query is scoped by the signed-in person's ``user_id`` (note 07 §4.10); an entry id that
belongs to someone else answers 404, exactly like one that does not exist.

v0.3 (note 06 §4.11, note 02 R5):

* ``purpose``: ``"hypo"`` marks an entry that treated a low. It still counts toward every total
  (the person really ate it), but guidance leaves it out of the meal's carbohydrate and never
  suggests a smaller treatment. A request may send ``"hypo"`` or ``"none"``; left out, an entry of a
  ``hypo_treatment`` food defaults to ``"hypo"`` (the entry sheet's pre-ticked "Used to treat a low").
* ``client_id``: the offline outbox's UUID. ``POST /api/log``, ``/quick`` and ``/batch`` answer a
  repeat with the entry already created (200 instead of 201), so a replay never logs twice.

Offline edits and deletes (ROADMAP, note 02 R5 "Queueable offline actions"):

* ``version``: every entry carries a short hash of its stored content (:func:`entry_version`). Nothing is stored, so
  there is no schema step; the same content always has the same version, on every device.
* ``PUT /api/log/{id}`` and ``DELETE /api/log/{id}`` take an optional ``If-Match: "<version>"``. When it does not
  match the entry as stored now, the answer is 412 with ``{"detail", "current": <the entry>}`` and nothing changes, so
  an edit made offline on an out-of-date copy never overwrites what another device saved. Without the header both
  routes behave exactly as before. Not yours (or not there) is 404 first, with or without a valid version.
"""
from __future__ import annotations

import csv
import io
import math
import sqlite3
import uuid
from collections.abc import Mapping
from datetime import date as _date, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import StreamingResponse

from . import activity, brand, pantry
from . import left as left_maths
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import get_db, utcnow
from .foods import (
    WEIGHT_UNKNOWN_DETAIL,
    Provenance,
    fetch_food,
    fetch_user_food,
    insert_food,
    parse_flags,
    raw_nutrients,
    scan_custom_food,
    weight_known,
)
from .models import (
    ClearPlanned,
    ClearPlannedResult,
    CopyDay,
    CopyDayResult,
    DaySummary,
    Entry,
    LeftSome,
    LogBatch,
    LogBatchResult,
    LogCreate,
    LogUpdate,
    MarkEaten,
    MarkEatenResult,
    PeriodSummary,
    QuickAdd,
    RangeSummary,
    validate_date,
)
from .nutrients import (
    MEALS,
    NUTRIENT_KEYS,
    add_totals,
    build_alerts,
    build_projected_alerts,
    carb_tolerance,
    count_unknown,
    daily_status,
    empty_totals,
    food_warnings,
    kidney_rating,
    mark_unknown,
    meal_carb_alerts,
    merge_unknown,
    projected_meal_carb_alerts,
    round_nutrients,
    round_value,
    scale_nutrients,
)
from .periods import (WEEKLY_DAYS, interdialytic_block, interdialytic_interval, pattern_alerts, previous_period,
                      summarize_period, summary_notes, to_date)
from .profile import get_profile, settings_store

router = APIRouter(prefix="/api/log", tags=["log"], dependencies=[Depends(current_user)])

MAX_RANGE_DAYS = 366
DEFAULT_SUMMARY_DAYS = 7
ENTRY_STATUSES: tuple[str, ...] = ("eaten", "planned")

_MEAL_ORDER_SQL = "CASE e.meal WHEN 'breakfast' THEN 0 WHEN 'lunch' THEN 1 WHEN 'dinner' THEN 2 ELSE 3 END"
_STATUS_ORDER_SQL = "CASE e.status WHEN 'eaten' THEN 0 ELSE 1 END"
_NUTRIENT_COLS = ", ".join(NUTRIENT_KEYS)
_NUTRIENT_PLACEHOLDERS = ", ".join("?" for _ in NUTRIENT_KEYS)
_ENTRY_SELECT = """
    SELECT e.*, f.flags_json AS food_flags_json, f.kidney_notes AS food_kidney_notes,
           f.source AS food_source, f.source_license AS food_source_license,
           COALESCE(NULLIF(TRIM(ab.display_name), ''), ab.username) AS added_by_name
    FROM log_entries e
    JOIN foods f ON f.id = e.food_id
    LEFT JOIN users ab ON ab.id = e.added_by_user_id
"""
# Contract order: meal, then status (eaten before planned), then created_at.
_ENTRY_ORDER = f" ORDER BY e.date, {_MEAL_ORDER_SQL}, {_STATUS_ORDER_SQL}, e.created_at, e.id"

CSV_COLUMNS: tuple[str, ...] = (
    "id", "date", "meal", "status", "food_id", "food_name", "servings", "grams", "note",
    *NUTRIENT_KEYS,
    "created_at", "updated_at",
    "purpose",  # v0.3: "hypo" for a low treatment, else empty
    # v0.3 barcodes (note 03 R6): where the food's data came from, and its licence. "ODbL-1.0" is the
    # Open Database License notice for Open Food Facts data leaving the app (a Produced Work, ODbL §4.3).
    "source", "source_license",
)
HYPO_PURPOSE = "hypo"
HYPO_FLAG = "hypo_treatment"


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def parse_date_param(value: str | None, name: str) -> str:
    if value is None or value == "":
        raise HTTPException(status_code=400, detail=f"{name} is required (YYYY-MM-DD)")
    try:
        return validate_date(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"{name}: {exc}") from exc


def check_range(start_d: _date, end_d: _date, max_days: int = MAX_RANGE_DAYS) -> None:
    if end_d < start_d:
        raise HTTPException(status_code=400, detail="end must not be before start")
    if (end_d - start_d).days >= max_days:
        raise HTTPException(status_code=400, detail=f"range too large (max {max_days} days)")


def parse_range(start: str | None, end: str | None) -> tuple[str, str]:
    """Validate a required ``start``/``end`` query pair (ordered, at most ``MAX_RANGE_DAYS``)."""
    start_s = parse_date_param(start, "start")
    end_s = parse_date_param(end, "end")
    check_range(_date.fromisoformat(start_s), _date.fromisoformat(end_s))
    return start_s, end_s


def today_local() -> str:
    return datetime.now().date().isoformat()


# --------------------------------------------------------------------------- #
# Entry versions (offline edits: never overwrite silently)
# --------------------------------------------------------------------------- #

_FNV_OFFSET = 0xCBF29CE484222325
_FNV_PRIME = 0x100000001B3
_FNV_MASK = 0xFFFFFFFFFFFFFFFF
# What a person sees and edits of an entry, in this order. ``id`` is the address, ``food_id`` never changes for an entry
# (and differs between servers), and ``created_at`` / ``updated_at`` /
# ``client_id`` are bookkeeping: the same content has the same version, so an edit that another device undoes does not
# make a conflict. The nutrient values follow in registry order.
VERSION_FIELDS: tuple[str, ...] = ("date", "meal", "food_name", "servings", "grams", "note", "status", "purpose")


def _version_piece(value: Any) -> str:
    """One value of the canonical text: ``~`` for none, ``n<number>;`` for a number (a whole number without a
    point), ``s<UTF-8 bytes>:<text>`` for text. The browser twin (``js/mock/log.js``) builds the same text."""
    if value is None:
        return "~"
    if isinstance(value, str):
        return f"s{len(value.encode('utf-8'))}:{value}"
    number = float(value)
    return f"n{int(number) if number.is_integer() else repr(number)};"


def entry_version(entry: Mapping[str, Any]) -> str:
    """The version of an entry as the API shows it (16 hex digits): FNV-1a (64 bit) over the canonical text of
    :data:`VERSION_FIELDS` and the 12 nutrient values. It is a change token, not a secret: it tells a client whether
    the entry it edited is still the entry on the server (``If-Match``)."""
    nutrients = entry["nutrients"]
    text = "".join(_version_piece(entry[name]) for name in VERSION_FIELDS)
    text += "".join(_version_piece(nutrients.get(key)) for key in NUTRIENT_KEYS)
    digest = _FNV_OFFSET
    for byte in text.encode("utf-8"):
        digest = ((digest ^ byte) * _FNV_PRIME) & _FNV_MASK
    return f"{digest:016x}"


def version_matches(header: str | None, version: str) -> bool:
    """Whether an ``If-Match`` header allows a change to an entry at ``version`` (RFC 9110 section 13.1.1, strong
    comparison). No header allows it; ``*`` matches any entry that exists; a list matches when one tag does; a weak
    ``W/"..."`` tag never matches; an unquoted value is read as a tag too, so a client that forgets the quotes still works."""
    if header is None:
        return True
    for tag in header.split(","):
        tag = tag.strip()
        if tag == "*":
            return True
        if tag.startswith(("W/", "w/")):
            continue
        if tag.strip('"') == version:
            return True
    return False


def version_conflict(entry: Mapping[str, Any]) -> ApiProblem:
    """412: the entry changed since the client read it. ``current`` is the entry as stored now."""
    return ApiProblem(412, "This entry was changed on another device", current=entry)


def row_to_entry(row: sqlite3.Row) -> dict[str, Any]:
    entry = entry_fields(row)
    entry["version"] = entry_version(entry)
    # Schema step 27 (design note 25): the Care helper who added it, by name. Not part of the version or the export.
    entry["added_by"] = _column(row, "added_by_name")
    return entry


WarningsCache = dict[tuple[Any, ...], tuple[list[dict[str, Any]], str]]


def _entry_warnings(row: sqlite3.Row, nutrients: Mapping[str, Any], cache: WarningsCache | None) -> tuple[list[dict[str, Any]], str]:
    """``(warnings, kidney rating)`` of an entry; with ``cache``, entries of the same values and food flags share one answer
    (read-only: an export or a feed page). A value of -0.0 is never a key, as 0.0 equals it."""
    key = None
    if cache is not None:
        values = tuple(nutrients.values())
        if not (0 in values and any(isinstance(v, float) and v == 0 and math.copysign(1.0, v) < 0 for v in values)):
            key = (values, row["food_flags_json"], row["food_kidney_notes"])
            done = cache.get(key)
            if done is not None:
                return done
    warnings = food_warnings(nutrients, parse_flags(row["food_flags_json"]), row["food_kidney_notes"], scope="in this entry")
    done = (warnings, kidney_rating(warnings))
    if key is not None:
        cache[key] = done  # type: ignore[index]
    return done


def entry_fields(row: sqlite3.Row, warnings_cache: WarningsCache | None = None) -> dict[str, Any]:
    """An entry as the export shows it. ``warnings_cache`` (a dict kept for one read) shares the warnings of equal entries."""
    nutrients = raw_nutrients(row)
    warnings, rating = _entry_warnings(row, nutrients, warnings_cache)
    grams = row["grams"]
    return {
        "id": row["id"],
        "date": row["date"],
        "meal": row["meal"],
        "food_id": row["food_id"],
        "food_name": row["food_name"],
        "servings": round(float(row["servings"]), 3),
        "grams": None if grams is None else round(float(grams), 1),
        "note": row["note"],
        "status": row["status"],
        "nutrients": round_nutrients(nutrients),
        "warnings": warnings,
        "kidney_rating": rating,
        "purpose": _column(row, "purpose"),
        "client_id": _column(row, "client_id"),
        "group_id": _column(row, "group_id"),
        "group_name": _column(row, "group_name"),
        "group_meal_id": _column(row, "group_meal_id"),
        "weighed_g": _grams(_column(row, "weighed_g")),
        "left_g": _grams(_column(row, "left_g")),
        "left_food_id": _column(row, "left_food_id"),
        "left_food_name": _column(row, "left_food_name"),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _grams(value: Any) -> float | None:
    return None if value is None else round(float(value), 1)


def _column(row: sqlite3.Row, name: str) -> Any:
    """``row[name]``, or ``None`` on a database without the column (before schema step 5)."""
    return row[name] if name in row.keys() else None


def resolve_purpose(food: sqlite3.Row, requested: str | None) -> str | None:
    """The stored purpose of a new entry: ``"hypo"``/``"none"`` as asked; left out, ``"hypo"`` for a
    ``hypo_treatment`` food (note 06 §4.11), else ``None``."""
    if requested == HYPO_PURPOSE:
        return HYPO_PURPOSE
    if requested == "none":
        return None
    return HYPO_PURPOSE if HYPO_FLAG in parse_flags(food["flags_json"]) else None


def fetch_entry_by_client_id(conn: sqlite3.Connection, user_id: int, client_id: str | None) -> sqlite3.Row | None:
    """The person's entry created with ``client_id`` (the offline outbox's id), if any."""
    if not client_id:
        return None
    return conn.execute(_ENTRY_SELECT + " WHERE e.user_id = ? AND e.client_id = ?", (int(user_id), client_id)).fetchone()


def fetch_entry(conn: sqlite3.Connection, user_id: int, entry_id: int) -> sqlite3.Row | None:
    try:
        return conn.execute(_ENTRY_SELECT + " WHERE e.id = ? AND e.user_id = ?", (entry_id, int(user_id))).fetchone()
    except OverflowError:  # id beyond SQLite's 64-bit INTEGER: no such row
        return None


def get_entry_or_404(conn: sqlite3.Connection, user_id: int, entry_id: int) -> sqlite3.Row:
    row = fetch_entry(conn, user_id, entry_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"log entry {entry_id} not found")
    return row


def fetch_entries(
    conn: sqlite3.Connection,
    user_id: int,
    start: str | None = None,
    end: str | None = None,
    *,
    status: str | None = None,
    meal: str | None = None,
) -> list[sqlite3.Row]:
    where: list[str] = ["e.user_id = ?"]
    params: list[Any] = [int(user_id)]
    if start:
        where.append("e.date >= ?")
        params.append(start)
    if end:
        where.append("e.date <= ?")
        params.append(end)
    if status:
        where.append("e.status = ?")
        params.append(status)
    if meal:
        where.append("e.meal = ?")
        params.append(meal)
    sql = _ENTRY_SELECT + " WHERE " + " AND ".join(where) + _ENTRY_ORDER
    return conn.execute(sql, params).fetchall()


def eaten_day_totals(conn: sqlite3.Connection, user_id: int, start: str, end: str) -> dict[str, dict[str, float]]:
    """``{date: totals}`` of ``user_id``'s *eaten* entries per day; days without eaten entries are absent."""
    sums = ", ".join(f"SUM({key}) AS {key}" for key in NUTRIENT_KEYS)
    rows = conn.execute(
        f"""SELECT date, {sums} FROM log_entries
            WHERE user_id = ? AND status = 'eaten' AND date >= ? AND date <= ? GROUP BY date""",
        (int(user_id), start, end),
    ).fetchall()
    return {row["date"]: {key: float(row[key] or 0.0) for key in NUTRIENT_KEYS} for row in rows}


def eaten_day_unknown(conn: sqlite3.Connection, user_id: int, start: str, end: str) -> dict[str, dict[str, int]]:
    """``{date: {key: n}}``: how many of ``user_id``'s *eaten* entries that day have no value for
    ``key`` (only days and keys with a count). :func:`eaten_day_totals` cannot tell those apart from 0."""
    counts = ", ".join(f"SUM({key} IS NULL) AS {key}" for key in NUTRIENT_KEYS)
    rows = conn.execute(
        f"""SELECT date, {counts} FROM log_entries
            WHERE user_id = ? AND status = 'eaten' AND date >= ? AND date <= ? GROUP BY date""",
        (int(user_id), start, end),
    ).fetchall()
    out: dict[str, dict[str, int]] = {}
    for row in rows:
        day = {key: int(row[key]) for key in NUTRIENT_KEYS if row[key]}
        if day:
            out[row["date"]] = day
    return out


def resolve_servings(food: sqlite3.Row, servings: float | None, grams: float | None) -> tuple[float, float | None]:
    """``grams`` wins when given (servings = grams / serving_g); default 1 serving.

    400 when ``grams`` is given for a food whose serving weight does not describe its values
    (:func:`app.foods.weight_known`: Open Food Facts prepared-only values)."""
    if grams is not None:
        if not weight_known(food):
            raise HTTPException(status_code=400, detail=WEIGHT_UNKNOWN_DETAIL)
        return float(grams) / float(food["serving_g"]), float(grams)
    return (float(servings) if servings is not None else 1.0), None


def insert_entry(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    date: str,
    meal: str,
    food: sqlite3.Row,
    servings: float,
    grams: float | None,
    note: str | None,
    status: str = "eaten",
    purpose: str | None = None,
    client_id: str | None = None,
    created_at: str | None = None,
    updated_at: str | None = None,
    added_by: int | None = None,
    group_id: str | None = None,
    group_name: str | None = None,
    group_meal_id: int | None = None,
) -> int:
    """Insert one entry with its nutrient snapshot; the caller commits. A ``client_id`` the person
    already used raises ``sqlite3.IntegrityError`` (index ``log_client_id``). ``created_at`` and ``updated_at``
    are for an import of the person's own export (``app/data_import.py``); left out they are now. ``added_by`` is the
    Care helper who planned it for the person (``app/sharing.py``, design note 25)."""
    if status not in ENTRY_STATUSES:
        raise ValueError(f"status must be one of {', '.join(ENTRY_STATUSES)}")
    if purpose not in (None, HYPO_PURPOSE):
        raise ValueError("purpose must be 'hypo' or None")
    if (group_id is None) != (group_name is None):
        raise ValueError("group_id and group_name go together")
    if group_id is None:
        group_meal_id = None  # the saved meal belongs to a group, never to a single entry
    snapshot = scale_nutrients(raw_nutrients(food), servings)
    now = utcnow()
    created = created_at or now
    cur = conn.execute(
        f"""INSERT INTO log_entries (user_id, date, meal, food_id, food_name, servings, grams, note, status,
                {_NUTRIENT_COLS}, purpose, client_id, created_at, updated_at, added_by_user_id, group_id, group_name,
                group_meal_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, {_NUTRIENT_PLACEHOLDERS}, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (int(user_id), date, meal, food["id"], food["name"], servings, grams, note, status,
         *[snapshot[k] for k in NUTRIENT_KEYS], purpose, client_id, created, updated_at or created, added_by, group_id,
         group_name, group_meal_id),
    )
    return int(cur.lastrowid)


def _is_hypo(row: Any) -> bool:
    """The entry treated a low (``purpose = "hypo"``); rows without the column (before schema step 5) did not."""
    try:
        return row["purpose"] == HYPO_PURPOSE
    except (IndexError, KeyError):
        return False


def carb_tolerance_for(conn: sqlite3.Connection, request: Request, user_id: int) -> float:
    """The person's carbohydrate tolerance (``guidance.carb_tolerance_g``, 5–20 g, default 10): how far above a
    meal's goal still counts as on target. Today's per-meal alert and meal guidance use the same number."""
    prefs = settings_store(request).get(conn, "guidance", user_id)
    value = prefs.get("carb_tolerance_g") if isinstance(prefs, dict) else getattr(prefs, "carb_tolerance_g", None)
    return carb_tolerance(value)


def has_meal_carb_goals(profile: dict[str, Any]) -> bool:
    """Whether meals have carbohydrate goals: with diabetes, or before a diabetes type is chosen (the app then uses
    type 1); not for a kidney-only profile (``diabetes`` "none", v0.3.1)."""
    return profile.get("diabetes", "type1") != "none"


LOW_KEYS = ("carbs_g", "sugar_g")  # what a low is treated with


def day_figures(rows: list[sqlite3.Row], profile: dict[str, Any], carb_tolerance_g: Any = 0) -> dict[str, Any]:
    """Totals, status and alerts for one day's rows: eaten, planned and projected (eaten + planned).

    ``totals`` / ``status`` / ``alerts`` are computed on eaten entries only (unchanged from
    v0.1). ``projected_alerts`` is empty when nothing is planned, so the UI never shows
    "If you eat what's planned…" for a day that has no plan.

    A total skips entries whose value is unknown (``NULL``), so every total comes with how many
    entries it misses: ``unknown`` / ``planned_unknown`` / ``projected_unknown`` and
    ``meal_unknown`` / ``planned_meal_unknown`` (``{key: entries}``, only keys with a count), and
    every status item has ``"unknown": n`` (its level is judged on what is known; with ``n > 0`` the
    true total may be higher). A total of 0 with an unknown count means "not listed", never "none".

    v0.3.1: a meal's carbohydrate alert fires only more than ``carb_tolerance_g`` above its goal and leaves out
    entries that treated a low (they still count in every total). So does the day's carbohydrate and sugar alert; every other
    nutrient of theirs is judged as usual. An "about" target is judged with the profile's
    ``about_tolerance_pct``. ``carb_tolerance_g`` is returned so the UI draws the meal lines the same way. Without
    diabetes (``diabetes`` "none", a kidney-only profile) a meal has no carbohydrate goal, so there is no per-meal
    carbohydrate alert at all; the day's carbohydrate is judged like any nutrient.
    """
    eaten = empty_totals()
    planned = empty_totals()
    meals = {meal: empty_totals() for meal in MEALS}
    planned_meals = {meal: empty_totals() for meal in MEALS}
    hypo_meals: dict[str, float] = {}
    projected_hypo_meals: dict[str, float] = {}
    low_eaten, low_projected = dict.fromkeys(LOW_KEYS, 0.0), dict.fromkeys(LOW_KEYS, 0.0)
    unknown: dict[str, int] = {}
    planned_unknown: dict[str, int] = {}
    meal_unknown: dict[str, dict[str, int]] = {meal: {} for meal in MEALS}
    planned_meal_unknown: dict[str, dict[str, int]] = {meal: {} for meal in MEALS}
    counts = {"eaten": 0, "planned": 0}
    for row in rows:
        raw = raw_nutrients(row)
        if _is_hypo(row):
            carbs = float(raw.get("carbs_g") or 0.0)
            projected_hypo_meals[row["meal"]] = projected_hypo_meals.get(row["meal"], 0.0) + carbs
            for key in LOW_KEYS:
                low_projected[key] += float(raw.get(key) or 0.0)
                low_eaten[key] += float(raw.get(key) or 0.0) if row["status"] != "planned" else 0.0
            if row["status"] != "planned":
                hypo_meals[row["meal"]] = hypo_meals.get(row["meal"], 0.0) + carbs
        if row["status"] == "planned":
            add_totals(planned, raw)
            add_totals(planned_meals.setdefault(row["meal"], empty_totals()), raw)
            count_unknown(planned_unknown, raw)
            count_unknown(planned_meal_unknown.setdefault(row["meal"], {}), raw)
            counts["planned"] += 1
        else:
            add_totals(eaten, raw)
            add_totals(meals.setdefault(row["meal"], empty_totals()), raw)
            count_unknown(unknown, raw)
            count_unknown(meal_unknown.setdefault(row["meal"], {}), raw)
            counts["eaten"] += 1
    projected = add_totals(dict(eaten), planned)
    projected_unknown = merge_unknown(unknown, planned_unknown)

    targets = profile["targets"]
    warn_fraction = profile["warn_fraction"]
    about = profile.get("about_tolerance_pct", 0)
    tolerance = carb_tolerance(carb_tolerance_g)
    meal_carbs = has_meal_carb_goals(profile)
    status = mark_unknown(daily_status(eaten, targets, warn_fraction, about), unknown)
    projected_status = mark_unknown(daily_status(projected, targets, warn_fraction, about), projected_unknown)

    def judged(values: Mapping[str, float], shown: dict[str, Any], low: dict[str, float]) -> dict[str, Any]:
        """``shown``, with the carbohydrate and sugars judged without what treated a low when that changes their level: treating a low is
        never warned against. The totals on the page still count it."""
        if not any(low.values()):
            return shown
        rest = daily_status({**values, **{k: values[k] - low[k] for k in LOW_KEYS}}, targets, warn_fraction, about)
        return {k: rest[k] if k in LOW_KEYS and k in rest and rest[k]["level"] != v["level"] else v for k, v in shown.items()}

    alerts = build_alerts(judged(eaten, status, low_eaten))
    if meal_carbs:
        alerts += meal_carb_alerts(meals, targets.get("carbs_per_meal_g"), targets.get("carbs_per_snack_g"),
                                   tolerance_g=tolerance, hypo_carbs=hypo_meals)
    projected_alerts: list[dict[str, Any]] = []
    if counts["planned"]:
        projected_meals = {meal: add_totals(dict(meals[meal]), planned_meals.get(meal, {})) for meal in meals}
        projected_alerts = build_projected_alerts(judged(projected, projected_status, low_projected))
        if meal_carbs:
            projected_alerts += projected_meal_carb_alerts(
                projected_meals, targets.get("carbs_per_meal_g"), targets.get("carbs_per_snack_g"),
                tolerance_g=tolerance, hypo_carbs=projected_hypo_meals,
            )
    return {
        "totals": round_nutrients(eaten),
        "planned_totals": round_nutrients(planned),
        "projected_totals": round_nutrients(projected),
        "status": status,
        "projected_status": projected_status,
        "meals": {meal: round_nutrients(values) for meal, values in meals.items()},
        "planned_meals": {meal: round_nutrients(values) for meal, values in planned_meals.items()},
        "alerts": alerts,
        "projected_alerts": projected_alerts,
        "counts": counts,
        "unknown": unknown,
        "planned_unknown": planned_unknown,
        "projected_unknown": projected_unknown,
        "meal_unknown": meal_unknown,
        "planned_meal_unknown": planned_meal_unknown,
        "carb_tolerance_g": tolerance,
    }


def pattern_inputs(rows: list[Any], today: str) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, float]],
                                                          dict[str, list[tuple[str, dict[str, Any]]]]]:
    """What ``periods.pattern_alerts`` reads, per date (v0.3.1): the totals each day stands for (what was eaten
    on days before ``today``, eaten plus planned from ``today`` on; only days with such entries), the planned
    totals, and the planned entries as ``(food name, nutrients)`` without low treatments. Sums run in row order."""
    values: dict[str, dict[str, float]] = {}
    planned: dict[str, dict[str, float]] = {}
    sources: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for row in rows:
        day = row["date"]
        raw = raw_nutrients(row)
        is_planned = row["status"] == "planned"
        if is_planned:
            add_totals(planned.setdefault(day, empty_totals()), raw)
            if not _is_hypo(row):
                sources.setdefault(day, []).append((row["food_name"], raw))
        if not is_planned or day >= today:
            add_totals(values.setdefault(day, empty_totals()), raw)
    return values, planned, sources


def day_pattern_alerts(day: str, inputs: tuple[Any, Any, Any], profile: dict[str, Any], today: str) -> list[dict[str, Any]]:
    """``periods.pattern_alerts`` for ``day``: only from today on, and only for a day with something planned."""
    values, planned, sources = inputs
    if day < today or day not in planned:
        return []
    return pattern_alerts(day, values, planned[day], sources.get(day, []), profile["targets"], dialysis=profile["dialysis"],
                          dialysis_days=profile["dialysis_days"], about_tolerance_pct=profile.get("about_tolerance_pct", 0))


def pattern_window_start(day: str) -> str:
    """The first date ``pattern_alerts`` may read for ``day`` (the weekly window; the interdialytic interval and
    the last 3 days fit inside it)."""
    return (_date.fromisoformat(day) - timedelta(days=WEEKLY_DAYS - 1)).isoformat()


def summarize_day(date: str, rows: list[sqlite3.Row], profile: dict[str, Any], carb_tolerance_g: Any = 0) -> dict[str, Any]:
    figures = day_figures(rows, profile, carb_tolerance_g)
    return {
        "date": date,
        "entries": [row_to_entry(r) for r in rows],
        "targets": profile["targets"],
        **figures,
    }


def day_summary(conn: sqlite3.Connection, request: Request, user_id: int, day: str, *, activity_extra: bool = True) -> dict[str, Any]:
    """The ``GET /api/log?date=`` answer for ``user_id`` on ``day``: Today's numbers. The assistant's ``get_today``
    (``app/mcp``) answers from this same function, so the two can never disagree. With the active-day extra on and a Whoop
    figure for ``day``, or the person's own "more active" (design note 28), targets are raised and ``active_day`` says by how much;
    ``activity_extra=False`` (a Care team view without the activity area) keeps the base target."""
    profile = get_profile(conn, user_id)
    extra = active = None
    if activity_extra:
        targets, extra, active = activity.day_targets(conn, user_id, day, profile)
        profile = {**profile, "targets": targets}
    today = today_local()
    # From today on, read the week before as well: v0.3.1's "running high" warnings join it with the plan.
    window = fetch_entries(conn, user_id, pattern_window_start(day) if day >= today else day, day)
    rows = [r for r in window if r["date"] == day]
    summary = summarize_day(day, rows, profile, carb_tolerance_for(conn, request, user_id))
    summary["pattern_alerts"] = day_pattern_alerts(day, pattern_inputs(window, today), profile, today)
    summary["calorie_extra"] = extra
    summary["active_day"] = active
    return summary


# --------------------------------------------------------------------------- #
# Routes (static paths before ``/{entry_id}``)
# --------------------------------------------------------------------------- #


@router.get("", response_model=DaySummary)
def get_day(user: CurrentUser, request: Request, date: str | None = None,
            conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    day = parse_date_param(date, "date") if date else today_local()
    return day_summary(conn, request, user.id, day)


@router.get("/range", response_model=RangeSummary)
def get_range(user: CurrentUser, start: str | None = None, end: str | None = None,
              conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    return range_view(conn, user.id, start, end)


def range_view(conn: sqlite3.Connection, user_id: int, start: str | None, end: str | None, *, activity_extra: bool = True) -> dict[str, Any]:
    """The ``GET /api/log/range`` answer. Each day is held against that day's own targets, as Today is. ``activity_extra`` as in
    :func:`day_summary`."""
    start_s, end_s = parse_range(start, end)
    start_d, end_d = _date.fromisoformat(start_s), _date.fromisoformat(end_s)

    profile = get_profile(conn, user_id)
    own = activity.targets_by_day(conn, user_id, start_s, end_s, profile) if activity_extra else {}
    today = today_local()
    window = fetch_entries(conn, user_id, pattern_window_start(start_s) if end_s >= today else start_s, end_s)
    inputs = pattern_inputs(window, today)
    by_date: dict[str, list[sqlite3.Row]] = {}
    for row in window:
        by_date.setdefault(row["date"], []).append(row)

    days = []
    current = start_d
    while current <= end_d:
        key = current.isoformat()
        day_profile = {**profile, "targets": own.get(key, profile["targets"])}
        figures = day_figures(by_date.get(key, []), day_profile)
        days.append(
            {
                "date": key,
                "totals": figures["totals"],
                "planned_totals": figures["planned_totals"],
                "projected_totals": figures["projected_totals"],
                "status": figures["status"],
                "projected_status": figures["projected_status"],
                "counts": figures["counts"],
                "unknown": figures["unknown"],
                "planned_unknown": figures["planned_unknown"],
                "projected_unknown": figures["projected_unknown"],
                "pattern_alerts": day_pattern_alerts(key, inputs, day_profile, today),
            }
        )
        current += timedelta(days=1)
    return {"days": days, "targets": profile["targets"]}


@router.get("/summary", response_model=PeriodSummary)
def get_summary(user: CurrentUser, start: str | None = None, end: str | None = None,
                conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Period summary of *eaten* entries: averages per logged day vs targets, days over,
    the same-length previous period and, for hemodialysis, the current interdialytic interval.

    Default: the 7 days ending today. Giving only one bound fills the other for a 7-day period.
    """
    return period_view(conn, user.id, start, end)


def period_view(conn: sqlite3.Connection, user_id: int, start: str | None, end: str | None, *, activity_extra: bool = True) -> dict[str, Any]:
    """The ``GET /api/log/summary`` answer. Averages compare with the usual targets; a day counts as over, or as reached, against that
    day's own targets. ``activity_extra`` as in :func:`day_summary`."""
    span = timedelta(days=DEFAULT_SUMMARY_DAYS - 1)
    if start is None and end is None:
        end_d = _date.fromisoformat(today_local())
        start_d = end_d - span
    elif end is None:
        start_d = _date.fromisoformat(parse_date_param(start, "start"))
        end_d = start_d + span
    elif start is None:
        end_d = _date.fromisoformat(parse_date_param(end, "end"))
        start_d = end_d - span
    else:
        start_d = _date.fromisoformat(parse_date_param(start, "start"))
        end_d = _date.fromisoformat(parse_date_param(end, "end"))
    check_range(start_d, end_d)

    profile = get_profile(conn, user_id)
    targets = profile["targets"]
    warn_fraction = profile["warn_fraction"]

    interval = None
    if profile["dialysis"] == "hemodialysis":
        interval = interdialytic_interval(end_d, profile["dialysis_days"])

    fetch_from, _ = previous_period(start_d, end_d)
    if interval is not None:
        fetch_from = min(fetch_from, to_date(interval["since"]))
    day_totals = eaten_day_totals(conn, user_id, fetch_from.isoformat(), end_d.isoformat())
    day_unknown = eaten_day_unknown(conn, user_id, fetch_from.isoformat(), end_d.isoformat())

    summary = summarize_period(start_d, end_d, day_totals, targets, warn_fraction, day_unknown=day_unknown,
                               about_tolerance_pct=profile.get("about_tolerance_pct", 0),
                               targets_on=activity.targets_by_day(conn, user_id, start_d.isoformat(), end_d.isoformat(), profile) if activity_extra else None)
    summary["interdialytic"] = None if interval is None else interdialytic_block(interval, day_totals, targets, warn_fraction,
                                                                                  day_unknown=day_unknown)
    summary["notes"] = summary_notes(profile["dialysis"], profile["dialysis_days"], interval)
    return summary


# A cell starting with one of these runs as a formula in Excel, LibreOffice and Google Sheets
# (CSV injection, OWASP); such text cells get a leading apostrophe.
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n", "\uff1d", "\uff0b", "\uff0d", "\uff20")


def csv_safe(value: Any) -> Any:
    """A CSV cell value: ``None`` → empty; text that a spreadsheet would run as a formula is escaped."""
    if value is None:
        return ""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def csv_row(row: sqlite3.Row) -> list[Any]:
    """One entry as the values of :data:`CSV_COLUMNS` (not yet escaped)."""
    values: list[Any] = [
        row["id"], row["date"], row["meal"], row["status"], row["food_id"], row["food_name"],
        round(float(row["servings"]), 3),
        None if row["grams"] is None else round(float(row["grams"]), 1),
        row["note"],
    ]
    values += [round_value(key, row[key]) for key in NUTRIENT_KEYS]
    values += [row["created_at"], row["updated_at"], _column(row, "purpose")]
    values += [_column(row, "food_source"), _column(row, "food_source_license")]
    return values


CSV_CHUNK_ROWS = 500


@router.get("/export.csv")
def export_csv(user: CurrentUser, start: str | None = None, end: str | None = None,
               conn: sqlite3.Connection = Depends(get_db)) -> StreamingResponse:
    start_s = parse_date_param(start, "start") if start else None
    end_s = parse_date_param(end, "end") if end else None
    if start_s and end_s and end_s < start_s:
        raise HTTPException(status_code=400, detail="end must not be before start")
    rows = fetch_entries(conn, user.id, start_s, end_s)  # materialised before the connection closes

    def generate():
        # Many rows per piece: each piece is one hop to a worker thread, so one row each made a long log slow (same bytes).
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(CSV_COLUMNS)
        for at in range(0, len(rows), CSV_CHUNK_ROWS):
            writer.writerows([csv_safe(v) for v in csv_row(row)] for row in rows[at:at + CSV_CHUNK_ROWS])
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate(0)
        if buffer.tell():
            yield buffer.getvalue()  # the header of an empty export

    filename = f"{brand.LOG_CSV_PREFIX}{start_s or 'all'}_{end_s or 'all'}.csv"
    return StreamingResponse(
        generate(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/quick", response_model=Entry, status_code=201, responses={200: {"model": Entry, "description": "Repeat of a client_id: the entry already created"}})
def quick_add(body: QuickAdd, user: CurrentUser, response: Response, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Create a custom food from manually entered nutrients, then log it. A repeated ``client_id``
    answers 200 with the entry already created and creates no second food."""
    existing = fetch_entry_by_client_id(conn, user.id, body.client_id)
    if existing is not None:
        response.status_code = 200
        return row_to_entry(existing)
    flags, notes, ingredients, found = scan_custom_food(body.name, body.flags, None, body.ingredients_text)
    food_id = insert_food(
        conn,
        source="custom",
        owner_user_id=user.id,
        name=body.name,
        serving_desc=body.serving_desc,
        serving_g=body.serving_g,
        nutrients=body.nutrients,
        flags=flags,
        kidney_notes=notes,
        provenance=Provenance(gtin=body.gtin, ingredients_text=ingredients, additives=tuple(found)),
    )
    food = fetch_food(conn, food_id)
    try:
        entry_id = insert_entry(
            conn, user_id=user.id, date=body.date, meal=body.meal, food=food, servings=body.servings, grams=None,
            note=body.note, status=body.status, purpose=resolve_purpose(food, body.purpose), client_id=body.client_id,
        )
    except sqlite3.IntegrityError:
        return _replayed(conn, user.id, body.client_id, response)  # a concurrent request with the same id won
    conn.commit()
    return row_to_entry(fetch_entry(conn, user.id, entry_id))


@router.post("/mark-eaten", response_model=MarkEatenResult)
def mark_eaten(body: MarkEaten, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Set every planned entry of the day (or of one meal) to ``eaten``."""
    sql = "UPDATE log_entries SET status = 'eaten', updated_at = ? WHERE user_id = ? AND date = ? AND status = 'planned'"
    params: list[Any] = [utcnow(), user.id, body.date]
    if body.meal:
        sql += " AND meal = ?"
        params.append(body.meal)
    cur = conn.execute(sql, params)
    conn.commit()
    return {"updated": int(cur.rowcount)}


@router.post("/clear-planned", response_model=ClearPlannedResult)
def clear_planned(body: ClearPlanned, request: Request, user: CurrentUser,
                  conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Take the planned food off ``start``…``end`` (design note 23 §5: "Clear planned days", and the Undo after "Add to plan"
    with ``ids``). Eaten food is never touched and a planned low treatment stays. An id that is not one of the person's
    entries is 404 and nothing is deleted; one of theirs that is eaten, a low treatment or on another day is left alone. At most
    the server's ``PLAN_DAYS_MAX`` days (400 above it)."""
    limit = int(settings_store(request).get(conn, "guidance.plan_days_max"))
    if (_date.fromisoformat(body.end) - _date.fromisoformat(body.start)).days >= limit:
        raise HTTPException(status_code=400, detail=f"at most {limit} days at a time")
    where = "user_id = ? AND date >= ? AND date <= ? AND status = 'planned' AND (purpose IS NULL OR purpose != 'hypo')"
    params: list[Any] = [user.id, body.start, body.end]
    if body.ids is None:
        cur = conn.execute(f"DELETE FROM log_entries WHERE {where}", params)
        conn.commit()
        return {"deleted": int(cur.rowcount)}
    ids = sorted(set(body.ids))
    chunks = [ids[i:i + 500] for i in range(0, len(ids), 500)]  # under SQLite's oldest limit of 999 variables
    mine: set[int] = set()
    for chunk in chunks:
        marks = ",".join("?" * len(chunk))
        mine.update(int(r["id"]) for r in conn.execute(
            f"SELECT id FROM log_entries WHERE user_id = ? AND id IN ({marks})", [user.id, *chunk]))
    missing = [i for i in ids if i not in mine]
    if missing:
        raise HTTPException(status_code=404, detail=f"log entry {missing[0]} not found")
    deleted = 0
    try:
        for chunk in chunks:
            marks = ",".join("?" * len(chunk))
            deleted += conn.execute(f"DELETE FROM log_entries WHERE {where} AND id IN ({marks})", [*params, *chunk]).rowcount
    except Exception:
        conn.rollback()
        raise
    conn.commit()
    return {"deleted": int(deleted)}


@router.post("/copy-day", response_model=CopyDayResult, status_code=201)
def copy_day(body: CopyDay, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Copy a day's entries onto another date (snapshot recomputed from the current foods).

    Entries entered by weight keep their grams (servings follow the food's current
    serving size); all others keep their servings. Notes are copied.
    """
    status_filter = None if body.include == "all" else body.include
    rows = fetch_entries(conn, user.id, body.from_date, body.from_date, status=status_filter)
    if body.meals:
        rows = [r for r in rows if r["meal"] in body.meals]
    if not rows:
        what = "entries" if body.include == "all" else f"{body.include} entries"
        raise HTTPException(status_code=400, detail=f"no {what} on {body.from_date} to copy")

    created: list[int] = []
    new_groups: dict[str, str] = {}  # a copied group gets its own id (design note 49)
    for row in rows:
        food = fetch_food(conn, row["food_id"])
        if food is None:  # cannot happen with foreign keys on
            continue
        old_group = _column(row, "group_id")
        group_id = new_groups.setdefault(old_group, str(uuid.uuid4())) if old_group else None
        if row["grams"] is not None and weight_known(food):
            servings, grams = resolve_servings(food, None, row["grams"])
        else:  # by servings (also an old by-weight entry of a food whose weight is no longer usable)
            servings, grams = float(row["servings"]), None
        created.append(
            insert_entry(
                conn, user_id=user.id, date=body.to_date, meal=row["meal"], food=food, servings=servings, grams=grams,
                note=row["note"], status=body.status, purpose=_column(row, "purpose"),
                group_id=group_id, group_name=_column(row, "group_name") if group_id else None,
                group_meal_id=_column(row, "group_meal_id") if group_id else None,
            )
        )
    conn.commit()
    entries = [row_to_entry(fetch_entry(conn, user.id, entry_id)) for entry_id in created]
    return {"created": len(entries), "entries": entries}


def _replayed(conn: sqlite3.Connection, user_id: int, client_id: str | None, response: Response) -> dict[str, Any]:
    """After an ``IntegrityError`` on insert: the entry a concurrent request created with the same
    ``client_id`` (200), or the error again when that is not what happened."""
    conn.rollback()
    existing = fetch_entry_by_client_id(conn, user_id, client_id)
    if existing is None:
        raise HTTPException(status_code=409, detail="the entry could not be saved; try again")
    response.status_code = 200
    return row_to_entry(existing)


def insert_logged(conn: sqlite3.Connection, user_id: int, body: LogCreate, where: str = "", added_by: int | None = None) -> int:
    """Validate visibility (404) and insert one ``POST /api/log`` item; the caller commits. Also what the
    assistant's ``log_food`` (``app/mcp``) saves through, so an entry made there is an entry made here."""
    food = fetch_user_food(conn, user_id, body.food_id)
    if food is None:
        raise HTTPException(status_code=404, detail=f"{where}food {body.food_id} not found")
    servings, grams = resolve_servings(food, body.servings, body.grams)
    return insert_entry(
        conn, user_id=user_id, date=body.date, meal=body.meal, food=food, servings=servings, grams=grams,
        note=body.note, status=body.status, purpose=resolve_purpose(food, body.purpose), client_id=body.client_id,
        added_by=added_by, group_id=body.group_id, group_name=body.group_name,
    )


@router.post("/batch", response_model=LogBatchResult, status_code=201,
             responses={200: {"model": LogBatchResult, "description": "Every item was a repeat of its client_id"}})
def create_batch(body: LogBatch, user: CurrentUser, response: Response,
                 conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Add 1–40 entries in one transaction ("Use this plan", the offline outbox; note 06 §4.10).

    Each item is validated exactly as ``POST /api/log`` (body rules, then the food must be visible).
    All or nothing: the first failing item (``entries[i]: …``) rolls the whole batch back. Items whose
    ``client_id`` the person already used are not added again; their result is ``existing``. 201 when
    at least one entry was created, 200 when every item already existed.
    """
    for attempt in range(2):
        results: list[tuple[int, str]] = []
        try:
            for index, item in enumerate(body.entries):
                existing = fetch_entry_by_client_id(conn, user.id, item.client_id)
                if existing is not None:
                    results.append((int(existing["id"]), "existing"))
                    continue
                results.append((insert_logged(conn, user.id, item, where=f"entries[{index}]: "), "created"))
        except sqlite3.IntegrityError:
            conn.rollback()  # a concurrent request used one of the client_ids: the retry sees it as existing
            if attempt:
                raise HTTPException(status_code=409, detail="the entries could not be saved; try again") from None
            continue
        except Exception:
            conn.rollback()
            raise
        conn.commit()
        break
    if not any(state == "created" for _, state in results):
        response.status_code = 200
    entries = [row_to_entry(fetch_entry(conn, user.id, entry_id)) for entry_id, _ in results]
    return {
        "entries": entries,
        "results": [{"index": i, "id": entry_id, "result": state} for i, (entry_id, state) in enumerate(results)],
    }


@router.post("", response_model=Entry, status_code=201,
             responses={200: {"model": Entry, "description": "Repeat of a client_id: the entry already created"}})
def create_entry(body: LogCreate, user: CurrentUser, response: Response,
                 conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    existing = fetch_entry_by_client_id(conn, user.id, body.client_id)
    if existing is not None:
        response.status_code = 200
        return row_to_entry(existing)
    try:
        entry_id = insert_logged(conn, user.id, body)
    except sqlite3.IntegrityError:
        return _replayed(conn, user.id, body.client_id, response)
    conn.commit()
    return row_to_entry(fetch_entry(conn, user.id, entry_id))


IfMatch = Annotated[str | None, Header(description='The entry\'s `version`, quoted: "<version>". When it is not the '
                                                  "entry's version now the answer is 412 and nothing changes.")]
PRECONDITION_FAILED: dict[int | str, dict[str, Any]] = {
    412: {"description": "If-Match is not the entry's version now: the entry was changed since the client read it. "
                         "The body is {detail, current: Entry}; nothing was changed."},
}


def require_current_version(row: sqlite3.Row, if_match: str | None) -> None:
    """412 with the entry as stored now when ``if_match`` is given and is not its version (called after the 404 check,
    so another person's entry is a 404 whatever the header says)."""
    if if_match is None:
        return
    entry = row_to_entry(row)
    if not version_matches(if_match, entry["version"]):
        raise version_conflict(entry)


def lost_race(conn: sqlite3.Connection, user_id: int, entry_id: int) -> Exception:
    """A change guarded by ``If-Match`` found the entry changed between the check and the write (another request got
    in first): 412 with what is stored now, or 404 when it is gone."""
    conn.rollback()
    fresh = fetch_entry(conn, user_id, entry_id)
    if fresh is None:
        return HTTPException(status_code=404, detail=f"log entry {entry_id} not found")
    return version_conflict(row_to_entry(fresh))


@router.put("/{entry_id}", response_model=Entry, responses=PRECONDITION_FAILED)
def update_entry(entry_id: int, body: LogUpdate, user: CurrentUser, if_match: IfMatch = None,
                 conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    row = get_entry_or_404(conn, user.id, entry_id)
    require_current_version(row, if_match)
    food = fetch_food(conn, row["food_id"])
    if food is None:  # cannot happen with foreign keys on, but keep the error explicit
        raise HTTPException(status_code=404, detail="the entry's food no longer exists")
    data = body.model_dump(exclude_unset=True)
    new_food = data.get("food_id") is not None and int(data["food_id"]) != int(row["food_id"])
    if new_food:  # another food in its place: one the person may use, or not found
        food = fetch_user_food(conn, user.id, int(data["food_id"]))
        if food is None:
            raise HTTPException(status_code=404, detail=f"food {data['food_id']} not found")

    date = data.get("date") or row["date"]
    meal = data.get("meal") or row["meal"]
    status = data.get("status") or row["status"]
    note = data["note"] if "note" in data else row["note"]
    purpose = _column(row, "purpose")
    if data.get("purpose") is not None:
        purpose = HYPO_PURPOSE if data["purpose"] == HYPO_PURPOSE else None

    servings = float(row["servings"])
    grams = row["grams"]
    # Left some (design note 52): a new amount means the person weighed again, so the leftover is cleared. With the amount
    # untouched the leftover stays and the stored values are kept as they are.
    amount_changed = new_food or data.get("grams") is not None or data.get("servings") is not None or "grams" in data
    keep_left = _column(row, "left_g") is not None and not amount_changed
    if new_food and data.get("grams") is None and data.get("servings") is None:
        # Keep the amount eaten: the weight when the new food has one, else the servings. A leftover goes with the old food.
        if grams is not None and weight_known(food):
            servings, grams = resolve_servings(food, None, float(grams))
        else:
            grams = None
    elif data.get("grams") is not None:
        servings, grams = resolve_servings(food, None, data["grams"])
    elif data.get("servings") is not None:
        servings, grams = float(data["servings"]), None
    elif "grams" in data:  # explicit null clears the weight, servings unchanged
        grams = None
    elif keep_left:
        pass
    elif grams is not None and weight_known(food):
        # Weight-based entry, amount untouched: the servings follow the food's *current* serving
        # size (as copy-day does), so grams and servings agree after a food is re-portioned.
        servings, grams = resolve_servings(food, None, grams)
    elif grams is not None:  # the food's weight is no longer usable: keep the servings, drop the grams
        grams = None

    snapshot = raw_nutrients(row) if keep_left else scale_nutrients(raw_nutrients(food), servings)
    sets = ["date = ?", "meal = ?", "status = ?", "food_id = ?", "food_name = ?", "servings = ?", "grams = ?", "note = ?",
            "purpose = ?"]
    params: list[Any] = [date, meal, status, food["id"], food["name"], servings, grams, note, purpose]
    for key in NUTRIENT_KEYS:
        sets.append(f"{key} = ?")
        params.append(snapshot[key])
    if amount_changed:
        sets.append("weighed_g = NULL, left_g = NULL, left_food_id = NULL, left_food_name = NULL")
    sets.append("updated_at = ?")
    params += [utcnow(), entry_id, user.id]
    where = "WHERE id = ? AND user_id = ?"
    if if_match is not None:  # the write only lands on the row that was checked
        where += " AND updated_at = ?"
        params.append(row["updated_at"])
    cur = conn.execute(f"UPDATE log_entries SET {', '.join(sets)} {where}", params)
    if cur.rowcount == 0 and if_match is not None:
        raise lost_race(conn, user.id, entry_id)
    if amount_changed:  # what it took out of the pantry follows (a leftover does not: it never went back in the box)
        weight = grams if grams is not None else servings * float(food["serving_g"]) if weight_known(food) else None
        pantry.follow_entry(conn, user.id, _column(row, "client_id"), int(food["id"]), weight)
    conn.commit()
    return row_to_entry(fetch_entry(conn, user.id, entry_id))


def _write_amount(conn: sqlite3.Connection, user_id: int, row: sqlite3.Row, if_match: str | None, *, servings: float,
                  grams: float | None, snapshot: Mapping[str, float | None], left: tuple[Any, Any, Any, Any]) -> dict[str, Any]:
    """Store an entry's new amount, values and leftover columns (``left``: weighed_g, left_g, left_food_id, left_food_name)."""
    sets = ["servings = ?", "grams = ?", "weighed_g = ?", "left_g = ?", "left_food_id = ?", "left_food_name = ?"]
    params: list[Any] = [servings, grams, *left]
    for key in NUTRIENT_KEYS:
        sets.append(f"{key} = ?")
        params.append(snapshot[key])
    sets.append("updated_at = ?")
    params += [utcnow(), row["id"], user_id]
    where = "WHERE id = ? AND user_id = ?"
    if if_match is not None:
        where += " AND updated_at = ?"
        params.append(row["updated_at"])
    cur = conn.execute(f"UPDATE log_entries SET {', '.join(sets)} {where}", params)
    if cur.rowcount == 0 and if_match is not None:
        raise lost_race(conn, user_id, int(row["id"]))
    conn.commit()
    return row_to_entry(fetch_entry(conn, user_id, int(row["id"])))


LEFT_NEEDS_WEIGHT = "This food has no usable weight, so a leftover cannot be taken off. Change the servings instead."
LEFT_TOO_MUCH = "The leftover must weigh less than what was logged."


@router.post("/{entry_id}/left", response_model=Entry, responses=PRECONDITION_FAILED,
             summary="Left some: take what was not eaten off a logged food")
def left_some(entry_id: int, body: LeftSome, user: CurrentUser, if_match: IfMatch = None,
              conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Design note 52. ``grams`` is what was left; ``food_id`` is the food it is when it is not the same food (trimmed fat,
    skin): that food's own values are taken off, never below zero. Sending it again replaces the earlier leftover: the
    weight it is taken from is always what was first weighed."""
    row = get_entry_or_404(conn, user.id, entry_id)
    require_current_version(row, if_match)
    food = fetch_food(conn, row["food_id"])
    if food is None:
        raise HTTPException(status_code=404, detail="the entry's food no longer exists")
    if not weight_known(food):
        raise HTTPException(status_code=400, detail=LEFT_NEEDS_WEIGHT)
    serving_g = float(food["serving_g"])
    weighed = _column(row, "weighed_g")
    if weighed is None:
        weighed = float(row["grams"]) if row["grams"] is not None else float(row["servings"]) * serving_g
    weighed = float(weighed)
    left_food = None
    if body.food_id is not None and int(body.food_id) != int(row["food_id"]):
        left_food = fetch_user_food(conn, user.id, int(body.food_id))
        if left_food is None:  # not there, or not theirs to see
            raise HTTPException(status_code=404, detail="food not found")
        if not weight_known(left_food):
            raise HTTPException(status_code=400, detail=LEFT_NEEDS_WEIGHT)
    try:
        snapshot = left_maths.after_leftover(
            raw_nutrients(food), serving_g, weighed, float(body.grams),
            None if left_food is None else raw_nutrients(left_food),
            None if left_food is None else float(left_food["serving_g"]))
    except ValueError:
        raise HTTPException(status_code=422, detail=LEFT_TOO_MUCH) from None
    eaten = weighed - float(body.grams)
    return _write_amount(conn, user.id, row, if_match, servings=eaten / serving_g, grams=eaten, snapshot=snapshot,
                         left=(weighed, float(body.grams), None if left_food is None else int(left_food["id"]),
                               None if left_food is None else left_food["name"]))


@router.delete("/{entry_id}/left", response_model=Entry, responses=PRECONDITION_FAILED,
               summary="Undo Left some: the entry as first weighed")
def undo_left(entry_id: int, user: CurrentUser, if_match: IfMatch = None,
              conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    row = get_entry_or_404(conn, user.id, entry_id)
    require_current_version(row, if_match)
    weighed = _column(row, "weighed_g")
    if weighed is None:  # nothing was left: the entry as it is
        return row_to_entry(row)
    food = fetch_food(conn, row["food_id"])
    if food is None or not weight_known(food):
        raise HTTPException(status_code=400, detail=LEFT_NEEDS_WEIGHT)
    servings, grams = resolve_servings(food, None, float(weighed))
    return _write_amount(conn, user.id, row, if_match, servings=servings, grams=grams,
                         snapshot=scale_nutrients(raw_nutrients(food), servings), left=(None, None, None, None))


@router.delete("/{entry_id}", status_code=204, response_class=Response, responses=PRECONDITION_FAILED)
def delete_entry(entry_id: int, user: CurrentUser, if_match: IfMatch = None,
                 conn: sqlite3.Connection = Depends(get_db)) -> Response:
    row = get_entry_or_404(conn, user.id, entry_id)
    require_current_version(row, if_match)
    where = "WHERE id = ? AND user_id = ?"
    params: list[Any] = [entry_id, user.id]
    if if_match is not None:
        where += " AND updated_at = ?"
        params.append(row["updated_at"])
    cur = conn.execute(f"DELETE FROM log_entries {where}", params)
    if cur.rowcount == 0 and if_match is not None:
        raise lost_race(conn, user.id, entry_id)
    pantry.follow_entry(conn, user.id, _column(row, "client_id"))
    conn.commit()
    return Response(status_code=204)
