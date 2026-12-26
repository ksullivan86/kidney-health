"""Health history (design notes 64 and 66): one number a day for everything the person has recorded, for the Health history page.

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
  Calories burned, strain and ``avg_hr`` wait until the day is finished. ``workout_minutes`` is 0 on a finished Whoop day without a
  workout. ``light_minutes``, ``deep_minutes``, ``rem_minutes``, ``awake_minutes``, ``sleep_need_minutes``, ``sleep_efficiency_pct``,
  ``sleep_consistency_pct``, ``respiratory_rate``, ``spo2_pct`` and ``skin_temp_c`` are Whoop's night;
* ``active_day``: 1 on a day with a workout, a strain of 10 or more (where Whoop's "moderate" begins) or "I was more active today";
  0 on any other finished Whoop day;
* ``body_fat_pct``, ``muscle_kg``, ``water_kg``, ``bone_kg``: the average of what the person's Withings scale measured that day;
* ``mood``, ``energy``, ``sleep_level``: the average of the Journal's three levels (3 is best);
* ``symptom_<key>``: the most severe entry of the day, 1 to 3;
* ``lab_<analyte>``: the average of the day's results, in the unit the app uses.

``GET /api/history/years`` answers the same measures by month, over everything recorded (at most :data:`MAX_HISTORY_DAYS` days):

    {"first", "end", "start": "YYYY-MM", "months", "series": {key: [[month, average, days], ...]}}

``GET /api/history/habits?start=&end=&zone=`` answers what one number a day cannot: the foods eaten most, calories by meal and by the hour
they were logged, and workouts by sport with the minutes in each heart rate zone.

The page works out every average, trend and comparison itself (``js/engine/history.js``), so the server only adds up days. Nothing is
stored, and nothing here goes to an AI provider or the assistant. Every query is scoped by the signed-in person. The demo's twin is
``js/mock/history.js`` (``tests/data/history_vectors.json``).
"""
from __future__ import annotations

import math
import sqlite3
from datetime import date as _date, datetime, timedelta, timezone
from typing import Any, Iterable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import get_db
from .log import check_range, parse_date_param, today_local
from .nutrient_core import MEALS
from .nutrients import NUTRIENT_KEYS
from .units import ANALYTE_KEYS

router = APIRouter(prefix="/api/history", tags=["history"], dependencies=[Depends(current_user)])

MAX_HISTORY_DAYS = 3660  # ten years
DEFAULT_DAYS = 30  # with no data at all
WEIGHT_KEYS = {"before_dialysis": "weight_before_kg", "after_dialysis": "weight_after_kg"}
WHOOP_DAY = (("recovery_pct", "recovery_pct"), ("hrv_ms", "hrv_ms"), ("resting_hr", "resting_hr"), ("sleep_minutes", "sleep_minutes"),
             ("sleep_performance_pct", "sleep_performance_pct"),
             *((k, k) for k in ("light_minutes", "deep_minutes", "rem_minutes", "awake_minutes", "sleep_need_minutes", "sleep_efficiency_pct",
                                "sleep_consistency_pct", "respiratory_rate", "spo2_pct", "skin_temp_c")))
WHOOP_FINISHED = (("kcal", "burned_kcal"), ("strain", "strain"), ("avg_hr", "avg_hr"))
BODY = (("fat_pct", "body_fat_pct"), ("muscle_kg", "muscle_kg"), ("water_kg", "water_kg"), ("bone_kg", "bone_kg"))
ACTIVE_STRAIN = 10  # WHOOP's own words for strain: light 0 to 9, moderate 10 to 13, high 14 to 17, all out 18 to 21 (note 66)
MOST_EATEN = 30
JOURNAL = {"mood": "mood", "energy": "energy", "sleep": "sleep_level"}
SYMPTOMS = ("swelling", "itching", "tiredness", "cramps", "nausea", "breathlessness", "poor_appetite", "other")
# (table, its date column): where the first day is looked for
TABLES = (("log_entries", "date"), ("weights", "date"), ("blood_pressures", "date"), ("activity_days", "date"), ("glucose_readings", "date"),
          ("symptoms", "date"), ("lab_results", "taken_on"), ("activity_workouts", "date"), ("body_composition", "date"))


class History(BaseModel):
    start: str
    end: str
    first: str | None  # the first day with any data, up to `end`; None: nothing recorded
    series: dict[str, list[list[float]]]


class Years(BaseModel):
    first: str | None
    end: str
    start: str  # the first month, YYYY-MM
    months: int
    series: dict[str, list[list[float]]]


class EatenFood(BaseModel):
    food_id: int
    name: str
    times: int
    days: int
    kcal: float | None  # None: none of the times lists calories


class MealCalories(BaseModel):
    meal: str
    kcal: float
    days: int


class Sport(BaseModel):
    sport: str
    times: int
    minutes: int
    kcal: int
    strain: float | None  # the average


class Habits(BaseModel):
    start: str
    end: str
    food_days: int
    kcal: float
    foods: list[EatenFood]  # the most often eaten and those with the most calories, most often first
    meals: list[MealCalories]
    hours: list[list[float]]  # [hour 0 to 23, calories], by when the food was logged; only food logged on the day it was eaten
    sports: list[Sport]
    zone_minutes: list[int] | None  # heart rate zones 0 to 5, over all workouts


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
    for r in rows("SELECT date, AVG(fat_pct) AS fat_pct, AVG(muscle_kg) AS muscle_kg, AVG(water_kg) AS water_kg, AVG(bone_kg) AS bone_kg "
                  "FROM body_composition WHERE user_id = ? AND date BETWEEN ? AND ? GROUP BY date"):
        for column, key in BODY:
            put(key, r["date"], r[column])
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
    active = dict.fromkeys(trained, 1)
    active.update((r["date"], 1) for r in rows("SELECT date FROM more_active_days WHERE user_id = ? AND date BETWEEN ? AND ?"))
    seen: set[str] = set()
    columns = ", ".join(column for column, _ in WHOOP_DAY + WHOOP_FINISHED)
    for r in rows(f"SELECT date, finished, {columns} "
                  "FROM activity_days WHERE user_id = ? AND date BETWEEN ? AND ? ORDER BY date, source"):
        if r["date"] in seen:
            continue
        seen.add(r["date"])
        for column, key in WHOOP_DAY + (WHOOP_FINISHED if r["finished"] else ()):
            put(key, r["date"], r[column])
        if r["finished"]:
            trained.setdefault(r["date"], 0)
            if (r["strain"] or 0) >= ACTIVE_STRAIN:
                active[r["date"]] = 1
            active.setdefault(r["date"], 0)
    for day in sorted(active):
        put("active_day", day, active[day])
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


def by_month(days: dict[str, list[list[float]]], start: str) -> dict[str, list[list[float]]]:
    """``series`` (days from ``start``) as ``[month from start's month, average, days]``, months with nothing left out."""
    origin = _date.fromisoformat(start)
    base = origin.toordinal()
    months: dict[int, int] = {}  # day number: month number
    out: dict[str, list[list[float]]] = {}
    for key, points in days.items():
        sums: dict[int, list[float]] = {}
        for n, value, *_ in points:
            m = months.get(int(n))
            if m is None:
                day = _date.fromordinal(base + int(n))
                m = months[int(n)] = (day.year - origin.year) * 12 + day.month - origin.month
            s = sums.setdefault(m, [0.0, 0])
            s[0] += value
            s[1] += 1
        out[key] = [[m, round2(total / n), n] for m, (total, n) in sorted(sums.items())]
    return out


@router.get("/years", response_model=Years)
def get_years(user: CurrentUser, end: str | None = None, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    end_s = parse_date_param(end, "end") if end else today_local()
    end_d = _date.fromisoformat(end_s)
    first = first_day(conn, user.id, end_s)
    start_s = max(first or end_s, (end_d - timedelta(days=MAX_HISTORY_DAYS - 1)).isoformat())
    start_d = _date.fromisoformat(start_s)
    return {"first": first, "end": end_s, "start": start_s[:7], "months": (end_d.year - start_d.year) * 12 + end_d.month - start_d.month + 1,
            "series": by_month(series(conn, user.id, start_s, end_s), start_s)}


def _hours(conn: sqlite3.Connection, span: tuple[int, str, str], zone: ZoneInfo) -> list[list[float]]:
    """Calories by the hour the food was logged, for food logged on the day it was eaten. The log keeps a meal, not a time."""
    hours: dict[int, float] = {}
    # Ten minutes is fine enough for every time zone, and keeps the list short.
    for r in conn.execute("SELECT date, substr(created_at, 1, 15) AS at, SUM(calories_kcal) AS kcal FROM log_entries WHERE user_id = ? "
                          "AND date BETWEEN ? AND ? AND status = 'eaten' AND calories_kcal > 0 GROUP BY date, at", span):
        try:
            local = datetime.fromisoformat(r["at"] + "0").replace(tzinfo=timezone.utc).astimezone(zone)
        except ValueError:
            continue
        if local.date().isoformat() == r["date"]:
            hours[local.hour] = hours.get(local.hour, 0) + r["kcal"]
    return [[h, round2(k)] for h, k in sorted(hours.items())]


def _sports(conn: sqlite3.Connection, span: tuple[int, str, str]) -> tuple[list[dict[str, Any]], list[int] | None]:
    sports: dict[str, dict[str, Any]] = {}
    zones: list[int] | None = None
    for r in conn.execute("SELECT sport, minutes, kcal, strain, zones FROM activity_workouts WHERE user_id = ? AND date BETWEEN ? AND ?", span):
        s = sports.setdefault(r["sport"], {"sport": r["sport"], "times": 0, "minutes": 0, "kcal": 0, "_strain": []})
        s["times"] += 1
        s["minutes"] += r["minutes"] or 0
        s["kcal"] += r["kcal"] or 0
        if r["strain"] is not None:
            s["_strain"].append(r["strain"])
        if r["zones"]:
            zones = [a + int(b) for a, b in zip(zones or [0] * 6, r["zones"].split(","), strict=True)]
    for s in sports.values():
        values = s.pop("_strain")
        s["strain"] = round2(sum(values) / len(values)) if values else None
    return sorted(sports.values(), key=lambda s: (-s["times"], s["sport"])), zones


@router.get("/habits", response_model=Habits)
def get_habits(user: CurrentUser, start: str, end: str, zone: str = "UTC", conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    start_s, end_s = parse_date_param(start, "start"), parse_date_param(end, "end")
    check_range(_date.fromisoformat(start_s), _date.fromisoformat(end_s), MAX_HISTORY_DAYS)
    try:
        if not 0 < len(zone) <= 64:
            raise ValueError
        tz = ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise ApiProblem(400, "zone must be a time zone name, such as America/Los_Angeles", field="zone") from None
    span = (user.id, start_s, end_s)
    where = "FROM log_entries WHERE user_id = ? AND date BETWEEN ? AND ? AND status = 'eaten'"
    # With MAX(id), SQLite takes the other columns from that row: the name the food had last.
    foods = [{"food_id": r["food_id"], "name": r["food_name"], "times": r["times"], "days": r["days"], "kcal": None if r["kcal"] is None else round2(r["kcal"])}
             for r in conn.execute(f"SELECT food_id, food_name, MAX(id), COUNT(*) AS times, COUNT(DISTINCT date) AS days, SUM(calories_kcal) AS kcal {where} GROUP BY food_id", span)]
    often = sorted(foods, key=lambda f: (-f["times"], -(f["kcal"] or 0), f["food_id"]))
    most = {f["food_id"] for f in often[:MOST_EATEN]} | {f["food_id"] for f in sorted(foods, key=lambda f: (-(f["kcal"] or 0), f["food_id"]))[:MOST_EATEN]}
    meals = {r["meal"]: r for r in conn.execute(f"SELECT meal, SUM(calories_kcal) AS kcal, COUNT(DISTINCT date) AS days {where} GROUP BY meal", span)}
    sports, zones = _sports(conn, span)
    return {"start": start_s, "end": end_s, "food_days": conn.execute(f"SELECT COUNT(DISTINCT date) {where}", span).fetchone()[0],
            "kcal": round2(sum(f["kcal"] or 0 for f in foods)), "foods": [f for f in often if f["food_id"] in most],
            "meals": [{"meal": m, "kcal": round2(meals[m]["kcal"] or 0), "days": meals[m]["days"]} for m in MEALS if m in meals],
            "hours": _hours(conn, span, tz), "sports": sports, "zone_minutes": zones}
