"""Health history (design note 64): one number a day for everything the person has recorded, for the Health history page.

``GET /api/history?start=&end=`` (``YYYY-MM-DD``; ``end`` defaults to today, ``start`` to the first day with any data; at most
:data:`MAX_HISTORY_DAYS` days) →

    {"start", "end", "first", "series": {key: [[n, value], ...]}}

``n`` counts days from ``start``. A food value has a third number when some of that day's foods do not list the nutrient: how many.
A day with nothing recorded is left out: a gap is never a zero. The keys, and what one day's number means:

* the 12 nutrients: the total of what was eaten. Left out when none of the day's foods lists the nutrient;
* ``weight_kg``, ``weight_before_kg``, ``weight_after_kg``: the average of the day's weights, with weights before and after dialysis
  kept apart because fluid makes them differ;
* ``systolic``, ``diastolic``, ``pulse``, ``glucose_avg``: the average of the day's readings; ``glucose_min``, ``glucose_max``;
* ``burned_kcal``, ``strain``, ``recovery_pct``, ``hrv_ms``, ``resting_hr``, ``sleep_minutes``, ``sleep_performance_pct``: Whoop's day.
  Calories burned and strain wait until the day is finished. ``workout_minutes`` is 0 on a finished Whoop day without a workout;
* ``mood``, ``energy``, ``sleep_level``: the average of the Journal's three levels (3 is best);
* ``symptom_<key>``: the most severe entry of the day, 1 to 3;
* ``lab_<analyte>``: the average of the day's results, in the unit the app uses.

The page works out every average, trend and comparison itself (``js/engine/history.js``), so the server only adds up days. Nothing is
stored, and nothing here goes to an AI provider or the assistant. Every query is scoped by the signed-in person. The demo's twin is
``js/mock/history.js`` (``tests/data/history_vectors.json``).
"""
from __future__ import annotations

import math
import sqlite3
from datetime import date as _date, timedelta
from typing import Any, Iterable

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .auth.deps import CurrentUser, current_user
from .db import get_db
from .log import check_range, parse_date_param, today_local
from .nutrients import NUTRIENT_KEYS
from .units import ANALYTE_KEYS

router = APIRouter(prefix="/api/history", tags=["history"], dependencies=[Depends(current_user)])

MAX_HISTORY_DAYS = 3660  # ten years
DEFAULT_DAYS = 30  # with no data at all
WEIGHT_KEYS = {"before_dialysis": "weight_before_kg", "after_dialysis": "weight_after_kg"}
WHOOP_DAY = (("recovery_pct", "recovery_pct"), ("hrv_ms", "hrv_ms"), ("resting_hr", "resting_hr"), ("sleep_minutes", "sleep_minutes"),
             ("sleep_performance_pct", "sleep_performance_pct"))
WHOOP_FINISHED = (("kcal", "burned_kcal"), ("strain", "strain"))
JOURNAL = {"mood": "mood", "energy": "energy", "sleep": "sleep_level"}
SYMPTOMS = ("swelling", "itching", "tiredness", "cramps", "nausea", "breathlessness", "poor_appetite", "other")
# (table, its date column): where the first day is looked for
TABLES = (("log_entries", "date"), ("weights", "date"), ("blood_pressures", "date"), ("activity_days", "date"), ("glucose_readings", "date"),
          ("symptoms", "date"), ("lab_results", "taken_on"))


class History(BaseModel):
    start: str
    end: str
    first: str | None  # the first day with any data, up to `end`; None: nothing recorded
    series: dict[str, list[list[float]]]


def round2(value: float) -> float:
    """Two decimals, halves up, as the browser's ``Math.floor(x * 100 + 0.5) / 100``."""
    return math.floor(float(value) * 100 + 0.5) / 100


def first_day(conn: sqlite3.Connection, user_id: int, end: str) -> str | None:
    days = []
    for table, column in TABLES:
        eaten = " AND status = 'eaten'" if table == "log_entries" else ""
        days.append(conn.execute(f"SELECT MIN({column}) FROM {table} WHERE user_id = ? AND {column} <= ?{eaten}", (user_id, end)).fetchone()[0])
    return min((d for d in days if d), default=None)


def series(conn: sqlite3.Connection, user_id: int, start: str, end: str) -> dict[str, list[list[float]]]:
    origin = _date.fromisoformat(start).toordinal()
    out: dict[str, list[list[float]]] = {}
    span = (user_id, start, end)

    def put(key: str, day: str, value: Any, missing: int = 0) -> None:
        if value is None:
            return
        point: list[float] = [_date.fromisoformat(day).toordinal() - origin, round2(value)]
        if missing:
            point.append(missing)
        out.setdefault(key, []).append(point)

    def rows(sql: str) -> Iterable[sqlite3.Row]:
        return conn.execute(sql, span).fetchall()

    sums = ", ".join(f"SUM({k}) AS {k}, SUM({k} IS NULL) AS {k}_missing" for k in NUTRIENT_KEYS)
    for r in rows(f"SELECT date, {sums} FROM log_entries WHERE user_id = ? AND date BETWEEN ? AND ? AND status = 'eaten' GROUP BY date"):
        for k in NUTRIENT_KEYS:
            put(k, r["date"], r[k], int(r[f"{k}_missing"] or 0))
    for r in rows("SELECT date, CASE WHEN context IN ('before_dialysis', 'after_dialysis') THEN context ELSE '' END AS kind, AVG(kg) AS kg "
                  "FROM weights WHERE user_id = ? AND date BETWEEN ? AND ? GROUP BY date, kind"):
        put(WEIGHT_KEYS.get(r["kind"], "weight_kg"), r["date"], r["kg"])
    for r in rows("SELECT date, AVG(systolic) AS systolic, AVG(diastolic) AS diastolic, AVG(pulse) AS pulse FROM blood_pressures "
                  "WHERE user_id = ? AND date BETWEEN ? AND ? GROUP BY date"):
        for k in ("systolic", "diastolic", "pulse"):
            put(k, r["date"], r[k])
    for r in rows("SELECT date, AVG(mg_dl) AS glucose_avg, MIN(mg_dl) AS glucose_min, MAX(mg_dl) AS glucose_max FROM glucose_readings "
                  "WHERE user_id = ? AND date BETWEEN ? AND ? GROUP BY date"):
        for k in ("glucose_avg", "glucose_min", "glucose_max"):
            put(k, r["date"], r[k])
    trained = {r["date"]: r["minutes"] for r in rows("SELECT date, SUM(minutes) AS minutes FROM activity_workouts "
                                                     "WHERE user_id = ? AND date BETWEEN ? AND ? GROUP BY date")}
    seen: set[str] = set()
    for r in rows("SELECT date, kcal, strain, recovery_pct, resting_hr, hrv_ms, sleep_minutes, sleep_performance_pct, finished "
                  "FROM activity_days WHERE user_id = ? AND date BETWEEN ? AND ? ORDER BY date, source"):
        if r["date"] in seen:
            continue
        seen.add(r["date"])
        for column, key in WHOOP_DAY + (WHOOP_FINISHED if r["finished"] else ()):
            put(key, r["date"], r[column])
        if r["finished"]:
            trained.setdefault(r["date"], 0)
    for day in sorted(trained):
        put("workout_minutes", day, trained[day])
    for r in rows("SELECT date, symptom, AVG(severity) AS level, MAX(severity) AS worst FROM symptoms "
                  "WHERE user_id = ? AND date BETWEEN ? AND ? GROUP BY date, symptom"):
        if r["symptom"] in JOURNAL:
            put(JOURNAL[r["symptom"]], r["date"], r["level"])
        elif r["symptom"] in SYMPTOMS:
            put(f"symptom_{r['symptom']}", r["date"], r["worst"])
    for r in rows("SELECT taken_on, analyte, AVG(value) AS value FROM lab_results WHERE user_id = ? AND taken_on BETWEEN ? AND ? "
                  "GROUP BY taken_on, analyte"):
        if r["analyte"] in ANALYTE_KEYS:
            put(f"lab_{r['analyte']}", r["taken_on"], r["value"])
    return {k: sorted(v) for k, v in sorted(out.items())}


@router.get("", response_model=History)
def get_history(user: CurrentUser, start: str | None = None, end: str | None = None,
                conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    end_s = parse_date_param(end, "end") if end else today_local()
    end_d = _date.fromisoformat(end_s)
    first = first_day(conn, user.id, end_s)
    if start:
        start_s = parse_date_param(start, "start")
        check_range(_date.fromisoformat(start_s), end_d, MAX_HISTORY_DAYS)
    else:
        oldest = (end_d - timedelta(days=MAX_HISTORY_DAYS - 1)).isoformat()
        start_s = max(first, oldest) if first else (end_d - timedelta(days=DEFAULT_DAYS - 1)).isoformat()
    return {"start": start_s, "end": end_s, "first": first, "series": series(conn, user.id, start_s, end_s)}
