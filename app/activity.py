"""Activity and recovery (Whoop) and higher targets on active days (design note 28; ARCHITECTURE "Activity and recovery").

**The extra** (note 28 §4.2), off unless the person turns it on: on a day with a Whoop figure, the calorie target is the base
target (the person's own, unchanged: NASEM 2023 EER inside KDOQI 2020's 25–35 kcal/kg, rules E-1 to E-4) plus

    extra = min(ceiling, round-half-up-to-10(max(0, burned − quiet) × share% ÷ 100))

where ``burned`` is Whoop's calories for that day so far and ``quiet`` the person's **usual quiet-day level**: the lower quartile
(nearest rank) of Whoop's calories on their finished Whoop days in the 28 days before, with at least 14 such days (fewer: no extra
yet). Comparing Whoop with Whoop cancels a tracker's constant error (O'Driscoll 2020; Germini 2022: tracker calories are often off
by a third). HRV, recovery, sleep and strain never change anything. The JS twin (``js/engine/activity.js``) must give the same
numbers (``tests/data/activity_vectors.json``).

**"I was more active today"** (note 28 §4.5): a person can say so themselves for a day, a little (+10 %) or a lot (+20 %). The larger
of that and Whoop's extra counts, never both. **The other targets** (:data:`SCALED`) then rise in the same proportion as calories.
Sodium, potassium, phosphorus, calcium, fluid and carbohydrate per meal never move, and with kidney disease protein does not either.

Routes (every one needs a signed-in person and reads only their own rows):

* ``GET /api/activity?start=&end=``: Whoop days and workouts in the range (default: the last 30 days) and the extra setting. Always
  ``200``, also with no data (Trends asks on every open).
* ``PUT /api/activity/extra``: the setting. The Activity list records turning it on or off.
* ``PUT /api/activity/more``: "I was more active" for one day: ``{date, level}``, level 0 takes it back.

The Care team read (``GET /api/shared/{id}/activity``, area ``activity``) lives in :mod:`app.sharing` and uses :func:`activity_view`.
"""
from __future__ import annotations

import math
import sqlite3
from datetime import date as _date, timedelta
from typing import Any, Iterable, Literal, Mapping

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from .audit import audit
from .auth.context import request_ip
from .auth.deps import CurrentUser
from .db import get_db, utcnow

router = APIRouter(prefix="/api/activity", tags=["activity"])

KJ_PER_KCAL = 4.184  # for the docs; the provider converts (app/devices/whoop.py)
QUIET_WINDOW_DAYS = 28
QUIET_MIN_DAYS = 14
QUIET_PERCENTILE = 25
SHARE_DEFAULT = 100
SHARE_MIN, SHARE_MAX = 10, 100
CEILING_MIN, CEILING_MAX = 50, 3000
DEFAULT_RANGE_DAYS = 30
MAX_RANGE_DAYS = 366
CALORIES = "calories_kcal"
# What the person says themselves: a little or a lot more active. NASEM 2023's activity levels start at 1.53 (low active), 1.68
# (active) and 1.85 (very active) times resting energy: one level up is about 10 % more energy, two about 20 % (note 28 §4.5).
MORE_PCT = {1: 10, 2: 20}
# The targets that rise with calories: the parts energy comes from, the limits set as a share of energy, and fiber (14 g per 1,000 kcal).
SCALED = ("carbs_g", "protein_g", "fat_g", "sat_fat_g", "sugar_g", "fiber_g")
PROTEIN = "protein_g"
# Protein rises by half at most, however long the day was. Our own cautious choice: trackers are often off by a third.
PROTEIN_MAX_RISE = (3, 2)
DAY_COLUMNS = ("date", "kcal", "strain", "recovery_pct", "resting_hr", "hrv_ms", "sleep_minutes", "sleep_performance_pct",
               "finished", "source")
WORKOUT_COLUMNS = ("date", "start_time", "end_time", "minutes", "sport", "kcal", "strain", "source")
# Only in the person's own export and Health history (design note 66), never in a Care team view.
DAY_DETAIL = ("avg_hr", "spo2_pct", "skin_temp_c", "respiratory_rate", "light_minutes", "deep_minutes", "rem_minutes", "awake_minutes",
              "sleep_need_minutes", "sleep_efficiency_pct", "sleep_consistency_pct")
WORKOUT_DETAIL = ("avg_hr", "max_hr", "distance_m", "zones")
BODY_COLUMNS = ("date", "time", "fat_pct", "muscle_kg", "water_kg", "bone_kg", "source")


# --------------------------------------------------------------------------- #
# The engine (pure; the JS twin is js/engine/activity.js)
# --------------------------------------------------------------------------- #


def _whole(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or value in (float("inf"), float("-inf")):
        return None
    return int(value) if float(value).is_integer() else None


def quiet_level(history: Iterable[Any]) -> int | None:
    """The lower quartile (nearest rank) of the finished days' calories, or None with fewer than :data:`QUIET_MIN_DAYS`."""
    values = sorted(v for v in (_whole(h) for h in history) if v is not None and v > 0)
    if len(values) < QUIET_MIN_DAYS:
        return None
    rank = (QUIET_PERCENTILE * len(values) + 99) // 100  # ceil(25 % of n), at least 1
    return values[max(rank, 1) - 1]


def extra_kcal(burned: int, quiet: int, share_pct: int, ceiling_kcal: int | None) -> int:
    """The calories added: what was burned above the quiet level, times the share, half up to 10 kcal, at most the ceiling."""
    above = max(0, int(burned) - int(quiet))
    extra = (above * int(share_pct) + 500) // 1000 * 10
    return min(extra, int(ceiling_kcal)) if ceiling_kcal is not None else extra


def base_kcal(target: Any) -> float | None:
    """The calorie target the extra adds to: a number, or the top of a range (the bottom when there is no top)."""
    if isinstance(target, Mapping):
        for side in ("max", "min"):
            value = target.get(side)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
                return value
        return None
    if isinstance(target, (int, float)) and not isinstance(target, bool) and target > 0:
        return target
    return None


def raised(target: Any, extra: int) -> Any:
    """``target`` with ``extra`` kcal added (both ends of a range move); unchanged when the extra is 0."""
    if not extra:
        return target
    if isinstance(target, Mapping):
        return {k: (v + extra if isinstance(v, (int, float)) and not isinstance(v, bool) else v) for k, v in target.items()}
    return target + extra


def calorie_extra(setting: Mapping[str, Any], base_target: Any, burned: Any, history: Iterable[Any]) -> dict[str, Any] | None:
    """What Today shows for one day: ``None`` when the extra is off, there is no calorie target or no Whoop figure for the day;
    otherwise the base, the extra (0 on a quiet day or while fewer than 14 finished days exist), the calories burned, the quiet
    level (None while waiting), the share, the ceiling and how many finished days there are."""
    if not setting.get("enabled"):
        return None
    base = base_kcal(base_target)
    kcal = _whole(burned)
    if base is None or kcal is None or kcal <= 0:
        return None
    days = [h for h in history if (_whole(h) or 0) > 0]
    quiet = quiet_level(days)
    share = int(setting.get("share_pct") or SHARE_DEFAULT)
    ceiling = setting.get("ceiling_kcal")
    extra = 0 if quiet is None else extra_kcal(kcal, quiet, share, ceiling)
    return {"base_kcal": base, "extra_kcal": extra, "burned_kcal": kcal, "quiet_kcal": quiet, "share_pct": share,
            "ceiling_kcal": ceiling, "history_days": len(days), "source": "whoop"}


def scaled(target: Any, num: float, den: float) -> Any:
    """``target`` times ``num / den``, half up to a whole number (both ends of a range)."""
    if isinstance(target, Mapping):
        return {k: scaled(v, num, den) for k, v in target.items()}
    if isinstance(target, (int, float)) and not isinstance(target, bool):
        return math.floor(target * num / den + 0.5)
    return target


def active_day(setting: Mapping[str, Any], targets: Mapping[str, Any], whoop: Mapping[str, Any] | None, level: int,
               kidney: bool) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """The day's targets, and what Today shows: ``None`` when the setting is off, else ``{level, source, percent, raised}``. ``whoop`` is
    :func:`calorie_extra`'s answer. ``source`` says what raised the day (``whoop``, ``you`` or None) and ``raised`` lists each target
    that moved with its usual and its new value."""
    out = dict(targets)
    if not setting.get("enabled"):
        return out, None
    pct = MORE_PCT.get(level, 0)
    from_whoop = whoop["extra_kcal"] if whoop else 0
    base = base_kcal(targets.get(CALORIES))
    if base is None:  # no calorie target: the person's own word still raises the others
        num, den, source = 100 + pct, 100, "you" if pct else None
    else:
        said = math.floor(base * pct / 1000 + 0.5) * 10
        if setting.get("ceiling_kcal") is not None:
            said = min(said, int(setting["ceiling_kcal"]))
        extra = max(from_whoop, said)
        num, den = base + extra, base
        source = None if not extra else "whoop" if from_whoop >= said else "you"
        out[CALORIES] = raised(targets.get(CALORIES), extra)
    if source is not None:
        for key in SCALED:
            if targets.get(key) is None or (key == PROTEIN and kidney):
                continue
            n, d = PROTEIN_MAX_RISE if key == PROTEIN and num * PROTEIN_MAX_RISE[1] > den * PROTEIN_MAX_RISE[0] else (num, den)
            out[key] = scaled(targets[key], n, d)
    changed = [{"nutrient": k, "base": targets[k], "target": out[k]} for k in (CALORIES, *SCALED) if out.get(k) != targets.get(k)]
    return out, {"level": level if level in MORE_PCT else 0, "source": source,
                 "percent": math.floor((num - den) * 100 / den + 0.5) if source else 0, "raised": changed}


# --------------------------------------------------------------------------- #
# Reading the person's rows
# --------------------------------------------------------------------------- #


def extra_setting(conn: sqlite3.Connection, user_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT enabled, share_pct, ceiling_kcal FROM activity_extra WHERE user_id = ?", (user_id,)).fetchone()
    if row is None:
        return {"enabled": False, "share_pct": SHARE_DEFAULT, "ceiling_kcal": None}
    return {"enabled": bool(row["enabled"]), "share_pct": int(row["share_pct"]), "ceiling_kcal": row["ceiling_kcal"]}


def _day_before(day: str, n: int) -> str:
    return (_date.fromisoformat(day) - timedelta(days=n)).isoformat()


def more_level(conn: sqlite3.Connection, user_id: int, day: str) -> int:
    row = conn.execute("SELECT level FROM more_active_days WHERE user_id = ? AND date = ?", (user_id, day)).fetchone()
    return int(row["level"]) if row else 0


def has_kidney_disease(profile: Mapping[str, Any]) -> bool:
    return (profile.get("ckd_stage") or "none") != "none" or (profile.get("dialysis") or "none") != "none" or bool(profile.get("transplant_date"))


def day_targets(conn: sqlite3.Connection, user_id: int, day: str, profile: Mapping[str, Any]
                ) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any] | None]:
    """The targets for ``day``, Whoop's part (:func:`calorie_extra`) and what Today shows (:func:`active_day`)."""
    targets = profile["targets"] or {}
    setting = extra_setting(conn, user_id)
    if not setting["enabled"]:
        return dict(targets), None, None
    whoop = _whoop_extra(conn, user_id, day, targets, setting)
    out, info = active_day(setting, targets, whoop, more_level(conn, user_id, day), has_kidney_disease(profile))
    return out, whoop, info


def targets_by_day(conn: sqlite3.Connection, user_id: int, start: str, end: str, profile: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """:func:`day_targets` for each day from ``start`` to ``end``, so Plan, Trends and the period summary hold a day against the same
    numbers as Today. Empty when no day can differ from the usual targets."""
    if not extra_setting(conn, user_id)["enabled"]:
        return {}
    first = _date.fromisoformat(start)
    days = [(first + timedelta(days=n)).isoformat() for n in range((_date.fromisoformat(end) - first).days + 1)]
    return {day: day_targets(conn, user_id, day, profile)[0] for day in days}


def _whoop_extra(conn: sqlite3.Connection, user_id: int, day: str, targets: Mapping[str, Any], setting: Mapping[str, Any]) -> dict[str, Any] | None:
    if base_kcal(targets.get(CALORIES)) is None:
        return None
    row = conn.execute("SELECT kcal FROM activity_days WHERE user_id = ? AND date = ? AND kcal IS NOT NULL "
                       "ORDER BY source LIMIT 1", (user_id, day)).fetchone()
    if row is None:
        return None
    history = [r[0] for r in conn.execute(
        "SELECT kcal FROM activity_days WHERE user_id = ? AND date >= ? AND date < ? AND finished = 1 AND kcal IS NOT NULL",
        (user_id, _day_before(day, QUIET_WINDOW_DAYS), day))]
    return calorie_extra(setting, targets.get(CALORIES), row["kcal"], history)


def more_days(conn: sqlite3.Connection, user_id: int, start: str, end: str) -> list[dict[str, Any]]:
    return [{"date": r["date"], "level": r["level"]} for r in conn.execute(
        "SELECT date, level FROM more_active_days WHERE user_id = ? AND date BETWEEN ? AND ? ORDER BY date", (user_id, start, end))]


def activity_view(conn: sqlite3.Connection, user_id: int, start: str, end: str, *, detail: bool = False) -> dict[str, Any]:
    day_columns = DAY_COLUMNS + (DAY_DETAIL if detail else ())
    workout_columns = WORKOUT_COLUMNS + (WORKOUT_DETAIL if detail else ())
    days = [{k: (bool(r[k]) if k == "finished" else r[k]) for k in day_columns} for r in conn.execute(
        f"SELECT {', '.join(day_columns)} FROM activity_days WHERE user_id = ? AND date BETWEEN ? AND ? ORDER BY date, source",
        (user_id, start, end))]
    workouts = [{k: r[k] for k in workout_columns} for r in conn.execute(
        f"SELECT {', '.join(workout_columns)} FROM activity_workouts WHERE user_id = ? AND date BETWEEN ? AND ? "
        "ORDER BY date, start_time, id", (user_id, start, end))]
    return {"start": start, "end": end, "days": days, "workouts": workouts}


def export_rows(conn: sqlite3.Connection, user_id: int) -> dict[str, Any]:
    """Everything for the person's own export (``export.json``)."""
    out = activity_view(conn, user_id, "0000-01-01", "9999-12-31", detail=True)
    del out["start"], out["end"]
    out["extra"] = extra_setting(conn, user_id)
    out["more"] = more_days(conn, user_id, "0000-01-01", "9999-12-31")
    out["body"] = [dict(r) for r in conn.execute(
        f"SELECT {', '.join(BODY_COLUMNS)} FROM body_composition WHERE user_id = ? ORDER BY date, time, id", (user_id,))]
    return out


def parse_range(start: str | None, end: str | None) -> tuple[str, str]:
    from .log import check_range, parse_date_param, today_local

    end_s = parse_date_param(end, "end") if end else today_local()
    start_s = parse_date_param(start, "start") if start else _day_before(end_s, DEFAULT_RANGE_DAYS - 1)
    check_range(_date.fromisoformat(start_s), _date.fromisoformat(end_s), MAX_RANGE_DAYS)
    return start_s, end_s


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #


class ActivityDayOut(BaseModel):
    date: str
    kcal: int | None
    strain: float | None
    recovery_pct: int | None
    resting_hr: int | None
    hrv_ms: float | None
    sleep_minutes: int | None
    sleep_performance_pct: int | None
    finished: bool
    source: str


class WorkoutOut(BaseModel):
    date: str
    start_time: str | None
    end_time: str | None
    minutes: int | None
    sport: str
    kcal: int | None
    strain: float | None
    source: str


class ExtraSetting(BaseModel):
    enabled: bool = False
    share_pct: int = Field(SHARE_DEFAULT, ge=SHARE_MIN, le=SHARE_MAX)
    ceiling_kcal: int | None = Field(None, ge=CEILING_MIN, le=CEILING_MAX)


class MoreActive(BaseModel):
    date: str
    level: Literal[0, 1, 2]


class ActivityOut(BaseModel):
    start: str
    end: str
    days: list[ActivityDayOut]
    workouts: list[WorkoutOut]
    extra: ExtraSetting | None = None  # the person's own setting; not in a Care team view
    more: list[MoreActive] = []  # days the person said they were more active; empty in a Care team view


@router.get("", response_model=ActivityOut)
def list_activity(user: CurrentUser, start: str | None = None, end: str | None = None,
                 conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    start_s, end_s = parse_range(start, end)
    return {**activity_view(conn, user.id, start_s, end_s), "extra": extra_setting(conn, user.id),
            "more": more_days(conn, user.id, start_s, end_s)}


@router.put("/extra", response_model=ExtraSetting)
def set_extra(body: ExtraSetting, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    before = extra_setting(conn, user.id)
    conn.execute("INSERT INTO activity_extra (user_id, enabled, share_pct, ceiling_kcal, updated_at) VALUES (?, ?, ?, ?, ?) "
                 "ON CONFLICT(user_id) DO UPDATE SET enabled = excluded.enabled, share_pct = excluded.share_pct, "
                 "ceiling_kcal = excluded.ceiling_kcal, updated_at = excluded.updated_at",
                 (user.id, int(body.enabled), body.share_pct, body.ceiling_kcal, utcnow()))
    after = extra_setting(conn, user.id)
    if after != before and (after["enabled"] or before["enabled"]):
        action = "activity.extra_on" if after["enabled"] else "activity.extra_off"
        audit(conn, user.id, action, "user", user.id, ip=request_ip(request), share_pct=after["share_pct"],
              ceiling_kcal=after["ceiling_kcal"])
    conn.commit()
    return after


@router.put("/more", response_model=MoreActive)
def set_more(body: MoreActive, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    from .log import parse_date_param

    day = parse_date_param(body.date, "date")
    if body.level:
        conn.execute("INSERT INTO more_active_days (user_id, date, level, updated_at) VALUES (?, ?, ?, ?) "
                     "ON CONFLICT(user_id, date) DO UPDATE SET level = excluded.level, updated_at = excluded.updated_at",
                     (user.id, day, body.level, utcnow()))
    else:
        conn.execute("DELETE FROM more_active_days WHERE user_id = ? AND date = ?", (user.id, day))
    conn.commit()
    return {"date": day, "level": body.level}
