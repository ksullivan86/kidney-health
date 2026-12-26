"""Homes: the places a household cooks in, each with its own pantry, and where the household is each day (design note 47;
schema step 48).

* ``GET /api/household/homes`` → ``{"homes": [...], "today": home_id}``, in order. The first is the main home.
* ``POST /api/household/homes`` ``{"name"}`` → the new home, last in order (201).
* ``PUT /api/household/homes/{id}`` ``{"name", "position"}`` → renamed or moved.
* ``PUT /api/household/homes/{id}/place`` ``{"lat", "lon"}`` → where the home is, kept to about 100 m; ``DELETE`` forgets it. The
  iPhone app compares it with where the phone is, on the phone, to open the pantry of the home the person is in (design note 68). The
  Kitchen Wall is never told it.
* ``DELETE /api/household/homes/{id}`` → 204. Not the main home, and not a home that still has pantry items or future days
  (409).
* ``GET /api/household/days?start=&end=`` → ``{"days": [{"date", "home_id"}]}``: every date in the range, at most 62.
* ``PUT /api/household/days`` ``{"start", "end", "home_id"}`` → the same list for that range, now at that home. Any member may
  set where the household is.

Only people in a household have homes: anyone else gets 404, and a home of another household is 404. A household always has at
least one home: :func:`main_home` makes "Home" when it has none.
"""
from __future__ import annotations

import sqlite3
from datetime import date as date_cls
from datetime import datetime
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import get_db, table_exists, utcnow
from .household import _available, member_of
from .models import validate_date

router = APIRouter(prefix="/api/household", tags=["household"], dependencies=[Depends(current_user)])

NAME_MAX = 40
MAX_HOMES = 10
MAX_DAYS = 62
PLACE_DECIMALS = 3  # of a degree: about 100 m
MAIN_NAME = "Home"
NOT_FOUND = "That home was not found."
TAKEN = "The household already has a home with that name."
FULL = f"A household has at most {MAX_HOMES} homes."
MAIN = "The main home cannot be removed. Move another home to the top first."
IN_USE = "That home still has pantry items or planned days. Move them to another home first."


class HomeIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=NAME_MAX)


class HomeChange(HomeIn):
    position: int | None = Field(default=None, ge=0, le=MAX_HOMES)


class Home(BaseModel):
    id: int
    name: str
    main: bool
    pantry: int  # items in this home's pantry


class PlacedHome(Home):
    lat: float | None = Field(description="Where it is, to about 100 m. Null until someone in the household says.")
    lon: float | None


class PlacedHomeList(BaseModel):
    homes: list[PlacedHome]
    today: int


class PlaceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(ge=-180, le=180, allow_inf_nan=False)


class HomeList(BaseModel):
    homes: list[Home]
    today: int  # the home the household is at today


class DaysIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: str
    end: str
    home_id: int = Field(ge=1, le=2**63 - 1)

    @field_validator("start", "end")
    @classmethod
    def _date(cls, value: str) -> str:
        return validate_date(value)


class Day(BaseModel):
    date: str
    home_id: int


class DayList(BaseModel):
    days: list[Day]


# --------------------------------------------------------------------------- #
# Helpers other modules use
# --------------------------------------------------------------------------- #


def today_local() -> str:
    """Today on the server's clock, as ``app.log.today_local`` (not imported: log is large)."""
    return datetime.now().date().isoformat()


def _ready(conn: sqlite3.Connection) -> bool:
    return table_exists(conn, "homes")


def main_home(conn: sqlite3.Connection, household_id: int) -> int | None:
    """The id of the household's first home, made as "Home" when it has none (the caller commits). None before step 48."""
    if not _ready(conn):
        return None
    first = "SELECT id FROM homes WHERE household_id = ? ORDER BY position, id LIMIT 1"
    row = conn.execute(first, (household_id,)).fetchone()
    if row is None:  # another request may make it at the same moment (a page asks for homes and days at once): then use that one
        now = utcnow()
        conn.execute("""INSERT INTO homes (household_id, name, position, created_at, updated_at) VALUES (?, ?, 0, ?, ?)
                        ON CONFLICT DO NOTHING""", (household_id, MAIN_NAME, now, now))
        row = conn.execute(first, (household_id,)).fetchone()
    return int(row[0])


def home_on(conn: sqlite3.Connection, household_id: int, day: str) -> int | None:
    """The home the household is at on ``day``: its row in ``household_days``, else the main home."""
    if not _ready(conn):
        return None
    row = conn.execute("SELECT home_id FROM household_days WHERE household_id = ? AND date = ?", (household_id, day)).fetchone()
    return int(row[0]) if row is not None else main_home(conn, household_id)


def home_or_404(conn: sqlite3.Connection, household_id: int, home_id: int) -> sqlite3.Row:
    row = None
    if _ready(conn):
        try:
            row = conn.execute("SELECT * FROM homes WHERE id = ? AND household_id = ?", (home_id, household_id)).fetchone()
        except OverflowError:
            row = None
    if row is None:
        raise ApiProblem(404, NOT_FOUND)
    return row


def names(conn: sqlite3.Connection, household_id: int) -> dict[int, str]:
    if not _ready(conn):
        return {}
    return {int(r[0]): r[1] for r in conn.execute("SELECT id, name FROM homes WHERE household_id = ?", (household_id,))}


def in_home(conn: sqlite3.Connection, household_id: int, home_id: int, alias: str = "") -> tuple[str, tuple[int, ...]]:
    """The SQL condition for pantry items of the household that are in ``home_id``. An item with no home is in the main home."""
    col = f"{alias}." if alias else ""
    if home_id == main_home(conn, household_id):
        return f"({col}home_id = ? OR {col}home_id IS NULL)", (home_id,)
    return f"{col}home_id = ?", (home_id,)


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #


def _list(conn: sqlite3.Connection, hid: int) -> dict[str, Any]:
    first = main_home(conn, hid)
    rows = conn.execute(
        """SELECT h.id, h.name, h.lat, h.lon,
                  (SELECT COUNT(*) FROM pantry_items p WHERE p.household_id = h.household_id
                     AND (p.home_id = h.id OR (p.home_id IS NULL AND h.id = ?))) AS pantry
           FROM homes h WHERE h.household_id = ? ORDER BY h.position, h.id""", (first, hid)).fetchall()
    homes = [{"id": int(r["id"]), "name": r["name"], "main": int(r["id"]) == first, "pantry": int(r["pantry"]),
              "lat": r["lat"], "lon": r["lon"]} for r in rows]
    return {"homes": homes, "today": home_on(conn, hid, today_local())}


def _renumber(conn: sqlite3.Connection, hid: int, order: list[int]) -> None:
    now = utcnow()
    conn.executemany("UPDATE homes SET position = ?, updated_at = ? WHERE id = ? AND household_id = ?",
                     [(i, now, home_id, hid) for i, home_id in enumerate(order)])


def _ids(conn: sqlite3.Connection, hid: int) -> list[int]:
    return [int(r[0]) for r in conn.execute("SELECT id FROM homes WHERE household_id = ? ORDER BY position, id", (hid,))]


@router.get("/homes", response_model=PlacedHomeList)
def list_homes(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    hid = member_of(conn, user.id)
    out = _list(conn, hid)
    conn.commit()  # main_home may have made "Home"
    return out


@router.post("/homes", response_model=Home, status_code=201)
def add_home(body: HomeIn, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    hid = member_of(conn, user.id)
    main_home(conn, hid)
    order = _ids(conn, hid)
    if len(order) >= MAX_HOMES:
        raise ApiProblem(409, FULL, reason="homes_full")
    if conn.execute("SELECT 1 FROM homes WHERE household_id = ? AND name = ?", (hid, body.name)).fetchone():
        raise ApiProblem(409, TAKEN, reason="home_name_taken")
    now = utcnow()
    home_id = int(conn.execute("INSERT INTO homes (household_id, name, position, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                               (hid, body.name, len(order), now, now)).lastrowid)
    conn.commit()
    return next(h for h in _list(conn, hid)["homes"] if h["id"] == home_id)


@router.put("/homes/{home_id}", response_model=Home)
def change_home(home_id: int, body: HomeChange, request: Request, user: CurrentUser,
                conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    hid = member_of(conn, user.id)
    home_or_404(conn, hid, home_id)
    if conn.execute("SELECT 1 FROM homes WHERE household_id = ? AND name = ? AND id != ?", (hid, body.name, home_id)).fetchone():
        raise ApiProblem(409, TAKEN, reason="home_name_taken")
    old_main = main_home(conn, hid)
    conn.execute("UPDATE homes SET name = ?, updated_at = ? WHERE id = ? AND household_id = ?", (body.name, utcnow(), home_id, hid))
    if body.position is not None:
        order = [i for i in _ids(conn, hid) if i != home_id]
        order.insert(min(body.position, len(order)), home_id)
        # Items with no home belong to the main home; pin them there before the main home changes.
        conn.execute("UPDATE pantry_items SET home_id = ? WHERE household_id = ? AND home_id IS NULL", (old_main, hid))
        _renumber(conn, hid, order)
    conn.commit()
    return next(h for h in _list(conn, hid)["homes"] if h["id"] == home_id)


def _place(conn: sqlite3.Connection, hid: int, home_id: int, lat: float | None, lon: float | None) -> dict[str, Any]:
    home_or_404(conn, hid, home_id)
    conn.execute("UPDATE homes SET lat = ?, lon = ?, updated_at = ? WHERE id = ? AND household_id = ?", (lat, lon, utcnow(), home_id, hid))
    conn.commit()
    return _list(conn, hid)


@router.put("/homes/{home_id}/place", response_model=PlacedHomeList)
def set_place(home_id: int, body: PlaceIn, request: Request, user: CurrentUser,
              conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    return _place(conn, member_of(conn, user.id), home_id, round(body.lat, PLACE_DECIMALS), round(body.lon, PLACE_DECIMALS))


@router.delete("/homes/{home_id}/place", response_model=PlacedHomeList)
def forget_place(home_id: int, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    return _place(conn, member_of(conn, user.id), home_id, None, None)


@router.delete("/homes/{home_id}", status_code=204, response_class=Response)
def remove_home(home_id: int, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _available(request)
    hid = member_of(conn, user.id)
    home_or_404(conn, hid, home_id)
    if home_id == main_home(conn, hid):
        raise ApiProblem(409, MAIN, reason="home_is_main")
    busy = conn.execute("SELECT 1 FROM pantry_items WHERE household_id = ? AND home_id = ? LIMIT 1", (hid, home_id)).fetchone() \
        or conn.execute("SELECT 1 FROM household_days WHERE household_id = ? AND home_id = ? AND date >= ? LIMIT 1",
                        (hid, home_id, today_local())).fetchone()
    if busy:
        raise ApiProblem(409, IN_USE, reason="home_in_use")
    conn.execute("DELETE FROM homes WHERE id = ? AND household_id = ?", (home_id, hid))  # past days go with it (CASCADE)
    _renumber(conn, hid, _ids(conn, hid))
    conn.commit()
    return Response(status_code=204)


def _range(start: str, end: str) -> list[str]:
    a, b = date_cls.fromisoformat(start), date_cls.fromisoformat(end)
    if b < a or (b - a).days >= MAX_DAYS:
        raise ApiProblem(400, f"Ask for 1 to {MAX_DAYS} days at a time, with the end on or after the start.")
    return [(a + timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]


def days_between(conn: sqlite3.Connection, hid: int, start: str, end: str) -> list[dict[str, Any]]:
    dates = _range(start, end)
    first = main_home(conn, hid)
    set_ = {r[0]: int(r[1]) for r in conn.execute(
        "SELECT date, home_id FROM household_days WHERE household_id = ? AND date >= ? AND date <= ?", (hid, start, end))}
    return [{"date": d, "home_id": set_.get(d, first)} for d in dates]


@router.get("/days", response_model=DayList)
def list_days(request: Request, user: CurrentUser, start: str = Query(), end: str = Query(),
              conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    try:
        start, end = validate_date(start), validate_date(end)
    except ValueError as exc:
        raise ApiProblem(400, str(exc)) from None
    hid = member_of(conn, user.id)
    out = {"days": days_between(conn, hid, start, end)}
    conn.commit()
    return out


@router.put("/days", response_model=DayList)
def set_days(body: DaysIn, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    hid = member_of(conn, user.id)
    home_or_404(conn, hid, body.home_id)
    dates = _range(body.start, body.end)
    conn.executemany("INSERT INTO household_days (household_id, date, home_id) VALUES (?, ?, ?) "
                     "ON CONFLICT (household_id, date) DO UPDATE SET home_id = excluded.home_id",
                     [(hid, d, body.home_id) for d in dates])
    conn.commit()
    return {"days": days_between(conn, hid, body.start, body.end)}
