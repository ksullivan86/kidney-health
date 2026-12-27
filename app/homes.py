"""Locations: the places a household cooks in, each with its own pantry (design notes 47 and 68; schema step 48).

A household is the people. A location is a place with its own name, such as Home, Lake or an address. On screen it is always
"location"; in the code and the API it is a ``home``, as it was first called.

* ``GET /api/household/homes`` → ``{"homes": [...]}``, in order. The first is the main location.
* ``POST /api/household/homes`` ``{"name"}`` → the new home, last in order (201).
* ``PUT /api/household/homes/{id}`` ``{"name", "position"}`` → renamed or moved.
* ``PUT /api/household/homes/{id}/place`` ``{"lat", "lon"}`` → where the home is, kept to about 100 m; ``DELETE`` forgets it. The
  iPhone app compares it with where the phone is, on the phone, to open the pantry of the location the person is at (design note 68).
  The Kitchen Wall is never told it.
* ``DELETE /api/household/homes/{id}`` → 204. Not the main home, and not a home that still has pantry items (409).

The server does not know where anyone is. A request that takes food out of a pantry names the ``home_id``; without one it is the
main location's (:func:`home_to_use`). Until 0.63 a household could set where it was on which days. Nobody had asked for that
(owner, 2026-12-27), so it is gone. Its table, ``household_days``, is still there and nothing reads it.

Only people in a household have homes: anyone else gets 404, and a home of another household is 404. A household always has at
least one home: :func:`main_home` makes "Home" when it has none.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import get_db, table_exists, utcnow
from .household import _available, member_of

router = APIRouter(prefix="/api/household", tags=["household"], dependencies=[Depends(current_user)])

NAME_MAX = 40
MAX_HOMES = 10
PLACE_DECIMALS = 3  # of a degree: about 100 m
MAIN_NAME = "Home"
NOT_FOUND = "That location was not found."
TAKEN = "The household already has a location with that name."
FULL = f"A household has at most {MAX_HOMES} locations."
MAIN = "The main location cannot be removed. Make another one the main location first."
IN_USE = "That location still has pantry items. Move them to another location first."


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


class PlaceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(ge=-180, le=180, allow_inf_nan=False)


# --------------------------------------------------------------------------- #
# Helpers other modules use
# --------------------------------------------------------------------------- #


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


def home_to_use(conn: sqlite3.Connection, household_id: int | None, home_id: int | None) -> int | None:
    """The home whose pantry a request means: ``home_id`` when it is one of the household's (else 404), else the main home.
    None for a pantry that is in no household, where naming a home is a 404 too."""
    if household_id is None:
        if home_id is not None:
            raise ApiProblem(404, NOT_FOUND)
        return None
    if home_id is not None:
        return int(home_or_404(conn, household_id, home_id)["id"])
    return main_home(conn, household_id)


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
    return {"homes": homes}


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
    if conn.execute("SELECT 1 FROM pantry_items WHERE household_id = ? AND home_id = ? LIMIT 1", (hid, home_id)).fetchone():
        raise ApiProblem(409, IN_USE, reason="home_in_use")
    conn.execute("DELETE FROM homes WHERE id = ? AND household_id = ?", (home_id, hid))
    _renumber(conn, hid, _ids(conn, hid))
    conn.commit()
    return Response(status_code=204)
