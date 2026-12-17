"""The pantry: what is on the shelf, and taking what a meal used out of it (design note 41; schema step 41, ``pantry_items``).

* ``GET /api/pantry`` → ``{"items": [...], "household"}``, by place (cupboard, fridge, freezer) and then name.
* ``POST /api/pantry`` → the new item (201). ``PUT /api/pantry/{id}`` replaces it. ``DELETE /api/pantry/{id}`` → 204.
* ``POST /api/pantry/use`` ``{"items": [{"food_id", "grams"}]}`` → what was taken, what was missing and what could not be counted.

Every route needs a signed-in person and is scoped to them, or to their household's pantry when they are in one (design note 44
§2.1; :func:`app.household.scope`): an item of anyone else is 404. An item may only name a food the person may use, or one their
household's pantry already names. The pantry holds no clinical numbers and changes no nutrition total.

:func:`take` is the one place stock is taken out. The demo and the iPhone app use its twin, ``KH.pantry.take`` in
``js/engine/pantry.js``, checked by ``tests/data/pantry_vectors.json``. Grams are kept in tenths, as whole numbers, so both
sides round the same way.
"""
from __future__ import annotations

import math
import sqlite3
from typing import Any, Iterable, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import foods, homes
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import get_db, table_exists, utcnow
from .homes import today_local
from .household import food_or_404, household_of, membership, scope
from .models import validate_date

router = APIRouter(prefix="/api/pantry", tags=["pantry"], dependencies=[Depends(current_user)])

PLACES = ("cupboard", "fridge", "freezer")
UNITS = ("g", "ml", "pcs")  # what pack_g, open_g and on_hand_g count (schema step 44, design note 44 §4.1)
MAX_ITEMS = 1000  # per person, or per household
MAX_GRAMS = 100_000.0
MAX_PACKS = 999
MAX_USE = 200
NAME_MAX = 120
NO_DATE = "9999-12-31"

Grams = Field(default=None, ge=0, le=MAX_GRAMS, allow_inf_nan=False)


class PantryItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=NAME_MAX)
    food_id: int | None = Field(default=None, ge=1, le=2**63 - 1)
    place: Literal["cupboard", "fridge", "freezer"] = "cupboard"
    unit: Literal["g", "ml", "pcs"] = "g"
    packs: int = Field(default=0, ge=0, le=MAX_PACKS)
    pack_g: float | None = Field(default=None, gt=0, le=MAX_GRAMS, allow_inf_nan=False)
    open_g: float | None = Grams
    tare_g: float | None = Grams
    best_before: str | None = None
    barcode: str | None = Field(default=None, pattern=r"^\d{8,14}$")
    home_id: int | None = Field(default=None, ge=1, le=2**63 - 1)  # a home of the household (note 47); default: kept, or the main home

    @field_validator("best_before")
    @classmethod
    def _date(cls, value: str | None) -> str | None:
        return None if value is None else validate_date(value)


class UseLine(BaseModel):
    model_config = ConfigDict(extra="forbid")
    food_id: int = Field(ge=1, le=2**63 - 1)
    grams: float = Field(gt=0, le=MAX_GRAMS, allow_inf_nan=False)


class UseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[UseLine] = Field(min_length=1, max_length=MAX_USE)
    date: str | None = None  # in a household, take from the home it is at on this date (default today; design note 47)

    @field_validator("date")
    @classmethod
    def _date(cls, value: str | None) -> str | None:
        return None if value is None else validate_date(value)


class PantryItem(BaseModel):
    id: int
    name: str
    food_id: int | None
    food_name: str | None
    place: str
    unit: str  # g, ml or pcs: what pack_g, open_g and on_hand_g count. Only g items are taken out by POST /api/pantry/use.
    packs: int
    pack_g: float | None
    open_g: float | None
    tare_g: float | None
    on_hand_g: float | None
    best_before: str | None
    barcode: str | None
    link_app: str | None
    link_id: str | None
    home_id: int | None = None  # the home the item is in (design note 47); null for a pantry that is in no household
    home: str | None = None
    created_at: str
    updated_at: str


class PantryList(BaseModel):
    items: list[PantryItem]
    household: str | None = None  # the household's name when the pantry is shared (design note 44 §2.1)


class UsedItem(BaseModel):
    id: int
    name: str
    food_id: int
    grams: float
    on_hand_g: float | None


class ItemRef(BaseModel):
    id: int
    name: str


class ShortFood(BaseModel):
    food_id: int
    grams: float


class GrocyResult(BaseModel):
    sent: int
    error: str | None
    message: str | None


class UseResult(BaseModel):
    used: list[UsedItem]
    missing: list[int]
    unknown: list[ItemRef]
    short: list[ShortFood]
    grocy: GrocyResult | None  # the grams taken out of Grocy too (design note 41 §5); null when nothing was for Grocy


# --------------------------------------------------------------------------- #
# Arithmetic (twin: js/engine/pantry.js)
# --------------------------------------------------------------------------- #


def tenths(grams: float | None) -> int | None:
    """Grams as whole tenths, rounded half up the same way in Python and JavaScript."""
    return None if grams is None else int(math.floor(float(grams) * 10 + 0.5))


def grams_of(value: int | None) -> float | None:
    return None if value is None else value / 10


def on_hand(packs: int, pack_g: float | None, open_g: float | None) -> float | None:
    """Grams on hand: unopened packs and the open pack. None when there are unopened packs of unknown size."""
    if packs and pack_g is None:
        return None
    total = packs * (tenths(pack_g) or 0) + (tenths(open_g) or 0)
    return grams_of(total)


def order_key(item: dict[str, Any]) -> tuple[int, str, int]:
    """Use an open pack first, then the soonest best-before date, then the oldest item."""
    is_open = item.get("open_g") is not None and float(item["open_g"]) > 0
    return (0 if is_open else 1, item.get("best_before") or NO_DATE, int(item["id"]))


def take(items: list[dict[str, Any]], grams: float) -> dict[str, Any]:
    """Take ``grams`` out of ``items`` (one food's items, each with id, packs, pack_g, open_g, best_before).

    Returns ``{"changes": [{"id", "taken", "packs", "open_g"}], "unknown": [ids], "short_g": grams}``; the items are not changed.
    Grams come out of the open pack; when it runs out, an unopened pack of known size is opened. Unopened packs of unknown size
    are left as they are and listed under ``unknown``.
    """
    left = tenths(grams) or 0
    changes: list[dict[str, Any]] = []
    unknown: list[int] = []
    for item in sorted(items, key=order_key):
        if left <= 0:
            break
        packs = int(item.get("packs") or 0)
        size = tenths(item.get("pack_g"))
        open_t = tenths(item.get("open_g"))
        took = 0
        while left > 0:
            if open_t is not None and open_t > 0:
                step = min(open_t, left)
                open_t -= step
                left -= step
                took += step
                if open_t <= 0:
                    open_t = None
                continue
            if packs > 0 and size:
                packs -= 1
                open_t = size
                continue
            if packs > 0:
                unknown.append(int(item["id"]))
            break
        if took:
            changes.append({"id": int(item["id"]), "taken": grams_of(took), "packs": packs, "open_g": grams_of(open_t)})
    return {"changes": changes, "unknown": unknown, "short_g": grams_of(max(left, 0))}


# --------------------------------------------------------------------------- #
# Rows
# --------------------------------------------------------------------------- #


def _ready(conn: sqlite3.Connection) -> bool:
    return table_exists(conn, "pantry_items")


def _food_names(conn: sqlite3.Connection, user_id: int, food_ids: Iterable[int], *, shared: bool = False) -> dict[int, str]:
    """The names of foods the person may use. ``shared``: the ids come from their household's rows, which a member who could
    use each food added, so every one of them may be read."""
    ids = sorted({int(i) for i in food_ids})
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    if shared:
        rows = conn.execute(f"SELECT f.id, f.name FROM foods f WHERE f.id IN ({marks})", ids).fetchall()
    else:
        rows = conn.execute(
            f"SELECT f.id, f.name FROM foods f WHERE f.id IN ({marks}) AND {foods.access_clause('f')}",
            (*ids, *foods.access_params(user_id)),
        ).fetchall()
    return {int(r["id"]): r["name"] for r in rows}


def _homes_of(conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> tuple[dict[int, str], int | None]:
    """The names of the household's homes and its main home, for the rows' views."""
    hid = next((int(r["household_id"]) for r in rows if r["household_id"] is not None), None)
    if hid is None:
        return {}, None
    return homes.names(conn, hid), homes.main_home(conn, hid)


def _view(row: sqlite3.Row, names: dict[int, str], home_names: tuple[dict[int, str], int | None] = ({}, None)) -> dict[str, Any]:
    food_id = row["food_id"]
    home_id = None
    if row["household_id"] is not None:
        home_id = row["home_id"] if "home_id" in row.keys() and row["home_id"] is not None else home_names[1]
    return {
        "home_id": home_id, "home": home_names[0].get(int(home_id)) if home_id is not None else None,
        "id": row["id"], "name": row["name"], "food_id": food_id,
        "food_name": names.get(int(food_id)) if food_id is not None else None,
        "place": row["place"], "unit": row["unit"], "packs": row["packs"], "pack_g": row["pack_g"], "open_g": row["open_g"], "tare_g": row["tare_g"],
        "on_hand_g": on_hand(row["packs"], row["pack_g"], row["open_g"]),
        "best_before": row["best_before"], "barcode": row["barcode"], "link_app": row["link_app"], "link_id": row["link_id"],
        "created_at": row["created_at"], "updated_at": row["updated_at"],
    }


def _rows(conn: sqlite3.Connection, user_id: int, home_id: int | None = None) -> list[sqlite3.Row]:
    """The person's or household's items; in a household and with ``home_id``, only that home's (404 for another household's)."""
    if not _ready(conn):
        return []
    where, params, hid = scope(conn, user_id)
    if home_id is not None:
        if hid is None:
            raise ApiProblem(404, homes.NOT_FOUND)
        homes.home_or_404(conn, hid, home_id)
        cond, more = homes.in_home(conn, hid, home_id)
        where, params = f"{where} AND {cond}", (*params, *more)
    return conn.execute(
        f"""SELECT * FROM pantry_items WHERE {where}
            ORDER BY CASE place WHEN 'cupboard' THEN 0 WHEN 'fridge' THEN 1 ELSE 2 END, name COLLATE NOCASE, id""",
        params,
    ).fetchall()


def _names_for(conn: sqlite3.Connection, user_id: int, rows: list[sqlite3.Row]) -> dict[int, str]:
    ids = [r["food_id"] for r in rows if r["food_id"] is not None]
    return _food_names(conn, user_id, ids, shared=any(r["household_id"] is not None for r in rows))


def items_of(conn: sqlite3.Connection, user_id: int, home_id: int | None = None) -> list[dict[str, Any]]:
    rows = _rows(conn, user_id, home_id)
    names = _names_for(conn, user_id, rows)
    places = _homes_of(conn, rows)
    return [_view(r, names, places) for r in rows]


def _row_or_404(conn: sqlite3.Connection, user_id: int, item_id: int) -> sqlite3.Row:
    row = None
    if _ready(conn):
        where, params, _ = scope(conn, user_id)
        try:
            row = conn.execute(f"SELECT * FROM pantry_items WHERE id = ? AND {where}", (item_id, *params)).fetchone()
        except OverflowError:  # an id beyond SQLite's 64-bit INTEGER: no such row
            row = None
    if row is None:
        raise ApiProblem(404, "That pantry item was not found.")
    return row


def _one(conn: sqlite3.Connection, user_id: int, item_id: int) -> dict[str, Any]:
    row = _row_or_404(conn, user_id, item_id)
    return _view(row, _names_for(conn, user_id, [row]), _homes_of(conn, [row]))


def stored_fields(body: PantryItemIn, food_id: int | None) -> dict[str, Any]:
    """The columns of a checked item, grams kept to 0.1 g. ``food_id`` is one the caller has checked the person may use."""
    return {
        "name": body.name, "food_id": food_id, "place": body.place, "unit": body.unit, "packs": body.packs,
        "pack_g": grams_of(tenths(body.pack_g)), "open_g": grams_of(tenths(body.open_g)), "tare_g": grams_of(tenths(body.tare_g)),
        "best_before": body.best_before, "barcode": body.barcode,
    }


def _fields(conn: sqlite3.Connection, user_id: int, body: PantryItemIn) -> dict[str, Any]:
    if body.food_id is not None:
        food_or_404(conn, user_id, body.food_id)  # the person's own, or one their household's pantry already names
    return stored_fields(body, body.food_id)


# The person's data export (app/account.py): the items as stored, oldest first, without user_id. ``food_name`` lets an import on
# another server check a built-in food; a food the person may no longer use is left out (food_id and food_name null).
EXPORT_FIELDS = ("id", "name", "food_id", "food_name", "place", "unit", "packs", "pack_g", "open_g", "tare_g", "best_before", "barcode",
                 "link_app", "link_id", "link_unit", "created_at", "updated_at")
CSV_COLUMNS = ("id", "name", "food_id", "food_name", "place", "unit", "packs", "pack_g", "open_g", "tare_g", "best_before", "barcode",
               "created_at", "updated_at")


def export_rows(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    if not _ready(conn):
        return []
    rows = conn.execute("SELECT * FROM pantry_items WHERE user_id = ? ORDER BY created_at, id", (int(user_id),)).fetchall()
    names = _food_names(conn, user_id, (r["food_id"] for r in rows if r["food_id"] is not None))
    out: list[dict[str, Any]] = []
    for r in rows:
        food_id = r["food_id"] if r["food_id"] is not None and int(r["food_id"]) in names else None
        row = {k: r[k] for k in EXPORT_FIELDS if k not in ("food_id", "food_name")}
        row["food_id"] = food_id
        row["food_name"] = names[int(food_id)] if food_id is not None else None
        out.append({k: row[k] for k in EXPORT_FIELDS})
    return out


def export_links(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """The person's Grocy and Tandoor addresses, for the export: never the key, its id or the last test's words."""
    if not table_exists(conn, "pantry_links"):
        return []
    return [{"app": r["app"], "base_url": r["base_url"]}
            for r in conn.execute("SELECT app, base_url FROM pantry_links WHERE user_id = ? ORDER BY app", (int(user_id),))]


def _home_for(conn: sqlite3.Connection, household_id: int | None, home_id: int | None) -> int | None:
    """The home a new or moved item goes in: ``home_id`` when it is one of the household's (else 404), else the main home.
    Always None for a pantry that is in no household."""
    if household_id is None:
        if home_id is not None:
            raise ApiProblem(404, homes.NOT_FOUND)
        return None
    if home_id is not None:
        return int(homes.home_or_404(conn, household_id, home_id)["id"])
    return homes.main_home(conn, household_id)


def add_item(conn: sqlite3.Connection, user_id: int, fields: dict[str, Any], link_app: str | None = None,
             link_id: str | None = None, home_id: int | None = None) -> int:
    """Insert one item into the person's pantry, their household's when they are in one, in ``home_id`` or the main home (the
    caller checked the fields and commits)."""
    where, params, household_id = scope(conn, user_id)
    home = _home_for(conn, household_id, home_id)
    count = conn.execute(f"SELECT COUNT(*) FROM pantry_items WHERE {where}", params).fetchone()[0]
    if count >= MAX_ITEMS:
        raise ApiProblem(409, f"The pantry holds at most {MAX_ITEMS} items. Remove some first.", reason="pantry_full")
    now = utcnow()
    cur = conn.execute(
        """INSERT INTO pantry_items (user_id, household_id, home_id, name, food_id, place, unit, packs, pack_g, open_g, tare_g,
                                     best_before, barcode, link_app, link_id, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (user_id, household_id, home, fields["name"], fields["food_id"], fields["place"], fields.get("unit", "g"), fields["packs"], fields["pack_g"], fields["open_g"],
         fields["tare_g"], fields["best_before"], fields["barcode"], link_app, link_id, now, now),
    )
    return int(cur.lastrowid)


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #


@router.get("", response_model=PantryList)
def list_items(user: CurrentUser, conn: sqlite3.Connection = Depends(get_db),
               home_id: int | None = Query(default=None, ge=1, le=2**63 - 1)) -> dict[str, Any]:
    house = membership(conn, user.id)
    out = {"items": items_of(conn, user.id, home_id), "household": house["name"] if house is not None else None}
    conn.commit()  # homes.main_home may have made "Home"
    return out


@router.post("", response_model=PantryItem, status_code=201)
def create_item(body: PantryItemIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    item_id = add_item(conn, user.id, _fields(conn, user.id, body), home_id=body.home_id)
    conn.commit()
    return _one(conn, user.id, item_id)


@router.put("/{item_id}", response_model=PantryItem)
def replace_item(item_id: int, body: PantryItemIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    row = _row_or_404(conn, user.id, item_id)
    fields = _fields(conn, user.id, body)
    if body.home_id is not None:  # moved to another home of the household
        home = _home_for(conn, row["household_id"], body.home_id)
        conn.execute("UPDATE pantry_items SET home_id = ? WHERE id = ?", (home, item_id))  # _row_or_404 checked the scope
    conn.execute(
        """UPDATE pantry_items SET name = ?, food_id = ?, place = ?, unit = ?, packs = ?, pack_g = ?, open_g = ?, tare_g = ?,
                  best_before = ?, barcode = ?, updated_at = ? WHERE id = ?""",  # _row_or_404 checked the scope
        (fields["name"], fields["food_id"], fields["place"], fields["unit"], fields["packs"], fields["pack_g"], fields["open_g"], fields["tare_g"],
         fields["best_before"], fields["barcode"], utcnow(), item_id),
    )
    conn.commit()
    return _one(conn, user.id, item_id)


@router.delete("/{item_id}", status_code=204, response_class=Response)
def delete_item(item_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _row_or_404(conn, user.id, item_id)
    conn.execute("DELETE FROM pantry_items WHERE id = ?", (item_id,))  # _row_or_404 checked the scope
    conn.commit()
    return Response(status_code=204)


def use_stock(conn: sqlite3.Connection, user_id: int, lines: list[tuple[int, float]], day: str | None = None) -> dict[str, Any]:
    """Take each ``(food_id, grams)`` out of the person's pantry, or their household's, in order (the caller commits). In a
    household only the home it is at on ``day`` (default today) is used: food at another home is never taken."""
    hid = household_of(conn, user_id)
    home_id = homes.home_on(conn, hid, day or today_local()) if hid is not None and _ready(conn) else None
    rows = [dict(r) for r in _rows(conn, user_id, home_id)]
    by_id = {r["id"]: r for r in rows}
    used: dict[int, dict[str, Any]] = {}
    missing: list[int] = []
    unknown: dict[int, dict[str, Any]] = {}
    short: list[dict[str, Any]] = []
    now = utcnow()
    for food_id, grams in lines:
        mine = [r for r in rows if r["food_id"] == food_id and r["unit"] == "g"]
        for other in (r for r in rows if r["food_id"] == food_id and r["unit"] != "g"):  # counted in ml or pieces: left as it is
            unknown.setdefault(other["id"], {"id": other["id"], "name": other["name"]})
        if not mine:
            if food_id not in missing and not any(r["food_id"] == food_id for r in rows):
                missing.append(food_id)
            continue
        result = take(mine, grams)
        for change in result["changes"]:
            row = by_id[change["id"]]
            row["packs"], row["open_g"] = change["packs"], change["open_g"]
            conn.execute("UPDATE pantry_items SET packs = ?, open_g = ?, updated_at = ? WHERE id = ?",
                         (row["packs"], row["open_g"], now, row["id"]))  # one of _rows: in the person's scope
            slot = used.setdefault(row["id"], {"id": row["id"], "name": row["name"], "food_id": food_id, "grams": 0.0})
            slot["grams"] = grams_of((tenths(slot["grams"]) or 0) + (tenths(change["taken"]) or 0))
        for item_id in result["unknown"]:
            unknown.setdefault(item_id, {"id": item_id, "name": by_id[item_id]["name"]})
        if result["short_g"]:
            short.append({"food_id": food_id, "grams": result["short_g"]})
    for slot in used.values():
        row = by_id[slot["id"]]
        slot["on_hand_g"] = on_hand(row["packs"], row["pack_g"], row["open_g"])
    return {"used": list(used.values()), "missing": missing, "unknown": list(unknown.values()), "short": short, "grocy": None}


@router.post("/use", response_model=UseResult)
def use(body: UseIn, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    from .pantry_links import consume_in_grocy  # pantry_links imports this module

    result = use_stock(conn, user.id, [(line.food_id, line.grams) for line in body.items], body.date)
    conn.commit()
    result["grocy"] = consume_in_grocy(request, conn, user.id, result["used"])
    return result
