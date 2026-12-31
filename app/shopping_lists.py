"""Stored shopping lists (design note 53 §2 and §10, step 2; schema step 55).

A person has several lists. A **Household** list (``household_id`` set) is seen and changed by everyone in their household; a
**Just me** list only by them. A list's title is its name only (Home, Lake, Costco run); the tag says who sees it.

* ``GET /api/shopping-lists`` → ``{"lists", "household"}``. The first call makes the starting lists: one per home for a
  household (named after the home), else **My list**.
* ``POST /api/shopping-lists`` ``{"name", "shared"}`` (201), ``PATCH`` and ``DELETE /api/shopping-lists/{id}``.
* ``GET /api/shopping-lists/{id}`` → the list and its items: unticked by aisle then name, ticked last.
* ``POST /api/shopping-lists/{id}/items`` (201): the same name twice in a list is merged into the row already there.
* ``PATCH`` and ``DELETE /api/shopping-lists/{id}/items/{item_id}``; ``POST .../clear-ticked`` ``{"to_pantry"}``;
  ``POST .../from-plan`` ``{"start", "end"}`` adds what the plan needs less what the pantry has.
* ``GET /api/shopping-lists/suggest?q=`` → names the person added before.
* ``GET /api/shopping-lists/{id}/again`` → **Buy again**: what was bought most on the lists the person sees, less what is on
  this list now (schema step 58 keeps cleared rows for it; design note 55 step 3).

Every route needs a signed-in person. A list of anyone else, or of another household, is 404. The pure rules (:func:`aisle_for`,
:func:`merge_amount`, :func:`sort_items`, :func:`clean_name`, :func:`buy_again`) have a twin in ``js/engine/shopping.js``, checked by
``tests/data/shopping_vectors.json``. Lists hold no clinical numbers.
"""
from __future__ import annotations

import math
import re
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from . import homes, pantry, phone_rows
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import get_db, table_exists, utcnow
from .household import food_or_404, household_of
from .log import parse_range
from .phone_rows import ClientId

router = APIRouter(prefix="/api/shopping-lists", tags=["shopping lists"], dependencies=[Depends(current_user)])

MAX_LISTS = 50  # a person's own lists, and a household's lists, each
MAX_ITEMS = 500  # per list, on the list now
KEEP_CLEARED = 400  # cleared rows kept per list for Buy again (schema step 58); older ones are deleted
AGAIN_MAX = 12
NAME_MAX = 40
ITEM_MAX = 80
AMOUNT_MAX = 40
NOTE_MAX = 120
NOT_FOUND = "That shopping list was not found."
ITEM_NOT_FOUND = "That item was not found on this list."

# Store aisles in walking order. The first keyword found in a name picks the aisle; a person's own choice for a name wins
# next time (learned from the lists they can see).
AISLES = ("produce", "bakery", "meat", "dairy", "frozen", "pantry", "drinks", "household", "other")
AISLE_WORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("frozen", ("frozen", "ice cream")),
    ("pantry", ("peanut butter", "almond butter", "nut butter", "cream of ", "coconut milk", "baking ")),
    ("produce", ("apple", "banana", "berry", "berries", "lettuce", "spinach", "kale", "onion", "garlic", "potato", "tomato",
                 "carrot", "pepper", "cucumber", "zucchini", "broccoli", "cauliflower", "celery", "lemon", "lime", "orange",
                 "grape", "melon", "avocado", "mushroom", "herb", "cilantro", "parsley", "basil", "ginger", "salad", "fruit",
                 "vegetable", "cabbage", "pear", "peach", "plum", "squash", "green bean", "pea ", "peas")),
    ("bakery", ("bread", "bagel", "bun", "roll", "tortilla", "pita", "muffin", "croissant", "baguette")),
    ("meat", ("chicken", "beef", "pork", "steak", "turkey", "lamb", "sausage", "bacon", "ham", "fish", "salmon", "tuna",
              "shrimp", "mince", "ground ")),
    ("dairy", ("milk", "cheese", "yogurt", "yoghurt", "butter", "cream", "egg", "kefir")),
    ("drinks", ("water", "juice", "soda", "coffee", "tea", "wine", "beer", "sparkling")),
    ("household", ("paper", "towel", "soap", "detergent", "foil", "wrap", "bag", "sponge", "tissue", "toilet")),
    ("pantry", ("rice", "pasta", "flour", "sugar", "oil", "vinegar", "salt", "spice", "bean", "lentil", "oat", "cereal", "sauce",
                "can ", "canned", "stock", "broth", "nut", "honey", "jam", "peanut", "noodle", "cracker", "chip")),
)
_SPACES = re.compile(r"\s+")


# --------------------------------------------------------------------------- #
# Rules (twin: js/engine/shopping.js)
# --------------------------------------------------------------------------- #


def clean_name(name: str) -> str:
    """The name as stored: spaces trimmed and squeezed."""
    return _SPACES.sub(" ", str(name)).strip()


def name_key(name: str) -> str:
    """What makes two rows "the same item": case and spaces do not count."""
    return clean_name(name).lower()


def aisle_for(name: str) -> str:
    """The aisle a name probably belongs in, from :data:`AISLE_WORDS`; ``other`` when nothing matches."""
    text = f" {name_key(name)} "
    for aisle, words in AISLE_WORDS:
        if any(word in text for word in words):
            return aisle
    return "other"


def merge_amount(old: str, new: str) -> str:
    """Two amounts of one item: kept as written, joined with " + " (no unit sums); cut to the column's length."""
    old, new = clean_name(old), clean_name(new)
    if not old:
        return new[:AMOUNT_MAX]
    if not new:
        return old[:AMOUNT_MAX]
    return f"{old} + {new}"[:AMOUNT_MAX]


def sort_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Unticked rows by aisle (walking order), then name, then id; ticked rows after them, the most recently ticked first."""
    def aisle_rank(item: dict[str, Any]) -> int:
        aisle = item.get("aisle") or "other"
        return AISLES.index(aisle) if aisle in AISLES else len(AISLES)

    open_rows = sorted((i for i in items if not i["ticked"]), key=lambda i: (aisle_rank(i), name_key(i["name"]), i["id"]))
    done = sorted((i for i in items if i["ticked"]), key=lambda i: (i.get("ticked_at") or "", i["id"]), reverse=True)
    return open_rows + done


def suggestions(rows: list[dict[str, Any]], query: str, limit: int = 8) -> list[str]:
    """Names for the add box: rows whose name contains ``query`` (case and spaces do not count), one per name as last written,
    those that start with it first, then the most used, then the most recent."""
    key = name_key(query)
    groups: dict[str, dict[str, Any]] = {}
    for row in sorted(rows, key=lambda r: r["id"]):
        k = name_key(row["name"])
        if key not in k:
            continue
        g = groups.setdefault(k, {"name": row["name"], "n": 0, "last": ""})
        g["n"] += 1
        if row["updated_at"] >= g["last"]:
            g["name"], g["last"] = row["name"], row["updated_at"]
    ordered = sorted(groups.items(), key=lambda kv: (not kv[0].startswith(key), -kv[1]["n"], _desc(kv[1]["last"])))
    return [g["name"] for _, g in ordered[:limit]]


def buy_again(rows: list[dict[str, Any]], on_list: set[str], limit: int = AGAIN_MAX) -> list[dict[str, Any]]:
    """Buy again: rows that were bought (ticked, or cleared after a shop), one per name as last written, most bought first,
    then the most recent. Names in ``on_list`` (name keys of the rows on the list now) are left out."""
    groups: dict[str, dict[str, Any]] = {}
    for row in sorted(rows, key=lambda r: r["id"]):
        if not (row.get("ticked") or row.get("cleared_at")):
            continue
        k = name_key(row["name"])
        if not k or k in on_list:
            continue
        when = row.get("cleared_at") or row.get("ticked_at") or row["updated_at"]
        g = groups.setdefault(k, {"name": row["name"], "food_id": None, "times": 0, "last": ""})
        g["times"] += 1
        if when >= g["last"]:
            g["name"], g["last"] = row["name"], when
        if row.get("food_id") is not None:
            g["food_id"] = row["food_id"]
    ordered = sorted(groups.values(), key=lambda g: (-g["times"], _desc(g["last"]), name_key(g["name"])))
    return [{"name": g["name"], "food_id": g["food_id"], "times": g["times"]} for g in ordered[:limit]]


def _desc(text: str) -> tuple[int, ...]:
    return tuple(-ord(c) for c in text) + (0,)


# --------------------------------------------------------------------------- #
# Models
# --------------------------------------------------------------------------- #


class ListIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=NAME_MAX)
    shared: StrictBool = False
    client_id: ClientId = None  # the iPhone app's name for it: taken once (app/phone_rows.py)


class ListChange(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX)
    shared: StrictBool | None = None


class ItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=ITEM_MAX)
    amount: str = Field(default="", max_length=AMOUNT_MAX)
    note: str = Field(default="", max_length=NOTE_MAX)
    food_id: int | None = Field(default=None, ge=1, le=2**63 - 1)
    client_id: ClientId = None  # the iPhone app's name for it: taken once (app/phone_rows.py)


class ItemChange(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=1, max_length=ITEM_MAX)
    amount: str | None = Field(default=None, max_length=AMOUNT_MAX)
    note: str | None = Field(default=None, max_length=NOTE_MAX)
    aisle: str | None = Field(default=None, pattern="^(" + "|".join(AISLES) + ")$")
    ticked: StrictBool | None = None


class ClearIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    to_pantry: StrictBool = False
    home_id: int | None = Field(default=None, ge=1, le=2**63 - 1)  # the home whose pantry they go in (default: the main one)


class FromPlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: str
    end: str


class ShoppingListView(BaseModel):
    id: int
    name: str
    shared: bool
    mine: bool
    open: int
    ticked: int
    updated_at: str


class ShoppingLists(BaseModel):
    lists: list[ShoppingListView]
    household: str | None


class ShoppingItemView(BaseModel):
    id: int
    name: str
    amount: str
    note: str
    food_id: int | None
    aisle: str
    ticked: bool
    ticked_at: str | None
    added_by: str | None
    added_by_you: bool
    created_at: str
    updated_at: str


class ShoppingListDetail(BaseModel):
    list: ShoppingListView
    items: list[ShoppingItemView]


class AddResult(BaseModel):
    item: ShoppingItemView
    merged: bool


class ClearResult(BaseModel):
    removed: int
    to_pantry: int


class FromPlanResult(BaseModel):
    added: int
    merged: int
    skipped: int


class Suggestions(BaseModel):
    names: list[str]


class AgainItem(BaseModel):
    name: str
    food_id: int | None
    times: int


class Again(BaseModel):
    items: list[AgainItem]


# --------------------------------------------------------------------------- #
# Reading and scoping
# --------------------------------------------------------------------------- #


def _ready(conn: sqlite3.Connection) -> bool:
    return table_exists(conn, "shopping_lists")


def _visible(user_id: int, hid: int | None, alias: str = "l") -> tuple[str, tuple[int, ...]]:
    """The lists a person sees: their own Just me lists, and their household's lists."""
    if hid is None:
        return f"({alias}.user_id = ? AND {alias}.household_id IS NULL)", (int(user_id),)
    return (f"(({alias}.user_id = ? AND {alias}.household_id IS NULL) OR {alias}.household_id = ?)", (int(user_id), hid))


def _view(row: sqlite3.Row, user_id: int) -> dict[str, Any]:
    return {"id": int(row["id"]), "name": row["name"], "shared": row["household_id"] is not None,
            "mine": int(row["user_id"]) == int(user_id), "open": int(row["open_n"] or 0), "ticked": int(row["ticked_n"] or 0),
            "updated_at": row["updated_at"]}


_LIST_SQL = """SELECT l.*, (SELECT COUNT(*) FROM shopping_items i WHERE i.list_id = l.id AND i.ticked = 0 AND i.cleared_at IS NULL) AS open_n,
                      (SELECT COUNT(*) FROM shopping_items i WHERE i.list_id = l.id AND i.ticked = 1 AND i.cleared_at IS NULL) AS ticked_n
               FROM shopping_lists l"""


def _list_or_404(conn: sqlite3.Connection, user_id: int, list_id: int) -> sqlite3.Row:
    where, params = _visible(user_id, household_of(conn, user_id))
    try:
        row = conn.execute(f"{_LIST_SQL} WHERE l.id = ? AND {where}", (int(list_id), *params)).fetchone()
    except OverflowError:
        row = None
    if row is None:
        raise ApiProblem(404, NOT_FOUND)
    return row


def _starting_lists(conn: sqlite3.Connection, user_id: int, hid: int | None) -> None:
    """The first lists (owner, 2026-12-19): a household gets one per home, named after the home; a person on their own gets
    **My list**. Runs once: only when the person sees no list at all."""
    now = utcnow()
    if hid is not None:
        homes.main_home(conn, hid)  # makes "Home" for a household that has none yet
        names = list(homes.names(conn, hid).values()) or ["Home"]
        for pos, name in enumerate(names[:MAX_LISTS]):
            conn.execute("""INSERT INTO shopping_lists (user_id, household_id, name, position, created_at, updated_at)
                            VALUES (?, ?, ?, ?, ?, ?)""", (user_id, hid, clean_name(name)[:NAME_MAX] or "Home", pos, now, now))
    else:
        conn.execute("""INSERT INTO shopping_lists (user_id, household_id, name, position, created_at, updated_at)
                        VALUES (?, NULL, 'My list', 0, ?, ?)""", (user_id, now, now))


def lists_of(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    hid = household_of(conn, user_id)
    where, params = _visible(user_id, hid)
    rows = conn.execute(f"{_LIST_SQL} WHERE {where} ORDER BY l.household_id IS NULL, l.position, l.id", params).fetchall()
    if not rows:
        _starting_lists(conn, user_id, hid)
        conn.commit()
        rows = conn.execute(f"{_LIST_SQL} WHERE {where} ORDER BY l.household_id IS NULL, l.position, l.id", params).fetchall()
    return [_view(r, user_id) for r in rows]


def _items(conn: sqlite3.Connection, user_id: int, list_id: int) -> list[dict[str, Any]]:
    rows = conn.execute("""SELECT i.*, u.display_name, u.username FROM shopping_items i LEFT JOIN users u ON u.id = i.added_by
                           WHERE i.list_id = ? AND i.cleared_at IS NULL""", (int(list_id),)).fetchall()
    items = [_item_view(r, user_id) for r in rows]
    return sort_items(items)


def _item_view(row: sqlite3.Row, user_id: int) -> dict[str, Any]:
    who = (row["display_name"] or row["username"]) if row["added_by"] is not None else None
    return {"id": int(row["id"]), "name": row["name"], "amount": row["amount"], "note": row["note"], "food_id": row["food_id"],
            "aisle": row["aisle"], "ticked": bool(row["ticked"]), "ticked_at": row["ticked_at"], "added_by": who,
            "added_by_you": row["added_by"] is not None and int(row["added_by"]) == int(user_id),
            "created_at": row["created_at"], "updated_at": row["updated_at"]}


def _item_or_404(conn: sqlite3.Connection, list_id: int, item_id: int) -> sqlite3.Row:
    try:
        row = conn.execute("SELECT * FROM shopping_items WHERE id = ? AND list_id = ? AND cleared_at IS NULL",
                           (int(item_id), int(list_id))).fetchone()
    except OverflowError:
        row = None
    if row is None:
        raise ApiProblem(404, ITEM_NOT_FOUND)
    return row


def _one_item(conn: sqlite3.Connection, user_id: int, item_id: int) -> dict[str, Any]:
    row = conn.execute("""SELECT i.*, u.display_name, u.username FROM shopping_items i LEFT JOIN users u ON u.id = i.added_by
                          WHERE i.id = ?""", (int(item_id),)).fetchone()
    return _item_view(row, user_id)


def _touch(conn: sqlite3.Connection, list_id: int) -> None:
    conn.execute("UPDATE shopping_lists SET updated_at = ? WHERE id = ?", (utcnow(), int(list_id)))


def _learned_aisle(conn: sqlite3.Connection, user_id: int, name: str) -> str:
    """The aisle the person last gave this name on a list they can see, else :func:`aisle_for`."""
    where, params = _visible(user_id, household_of(conn, user_id))
    row = conn.execute(f"""SELECT i.aisle FROM shopping_items i JOIN shopping_lists l ON l.id = i.list_id
                           WHERE {where} AND i.name = ? COLLATE NOCASE ORDER BY i.updated_at DESC, i.id DESC LIMIT 1""",
                       (*params, clean_name(name))).fetchone()
    return row["aisle"] if row is not None and row["aisle"] in AISLES else aisle_for(name)


def add_item(conn: sqlite3.Connection, user_id: int, list_id: int, name: str, amount: str = "", note: str = "",
             food_id: int | None = None) -> tuple[int, bool]:
    """Add one row, or merge it into the unticked row of the same name (the caller checked the list and the food, and commits).
    Returns ``(item_id, merged)``."""
    name = clean_name(name)[:ITEM_MAX]
    if not name:
        raise ApiProblem(422, "Give the item a name.")
    now = utcnow()
    same = conn.execute("SELECT * FROM shopping_items WHERE list_id = ? AND ticked = 0 AND cleared_at IS NULL AND name = ? COLLATE NOCASE",
                        (int(list_id), name)).fetchone()
    if same is not None:
        conn.execute("UPDATE shopping_items SET amount = ?, note = ?, food_id = COALESCE(food_id, ?), updated_at = ? WHERE id = ?",
                     (merge_amount(same["amount"], amount), same["note"] or clean_name(note)[:NOTE_MAX], food_id, now, same["id"]))
        _touch(conn, list_id)
        return int(same["id"]), True
    count = conn.execute("SELECT COUNT(*) FROM shopping_items WHERE list_id = ? AND cleared_at IS NULL", (int(list_id),)).fetchone()[0]
    if count >= MAX_ITEMS:
        raise ApiProblem(409, f"A list holds at most {MAX_ITEMS} items. Clear the checked ones first.", reason="list_full")
    cur = conn.execute(
        """INSERT INTO shopping_items (list_id, name, amount, note, food_id, aisle, added_by, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (int(list_id), name, clean_name(amount)[:AMOUNT_MAX], clean_name(note)[:NOTE_MAX], food_id,
         _learned_aisle(conn, user_id, name), int(user_id), now, now))
    _touch(conn, list_id)
    return int(cur.lastrowid), False


def _count_lists(conn: sqlite3.Connection, user_id: int, hid: int | None) -> int:
    if hid is None:
        return conn.execute("SELECT COUNT(*) FROM shopping_lists WHERE user_id = ? AND household_id IS NULL", (user_id,)).fetchone()[0]
    return conn.execute("SELECT COUNT(*) FROM shopping_lists WHERE household_id = ?", (hid,)).fetchone()[0]


def create_list(conn: sqlite3.Connection, user_id: int, name: str, shared: bool) -> int:
    """A new list at the end (the caller commits). A Household list needs a household."""
    hid = household_of(conn, user_id)
    if shared and hid is None:
        raise ApiProblem(409, "Join or start a household first to share a list.", reason="no_household")
    owner_hid = hid if shared else None
    if _count_lists(conn, user_id, owner_hid) >= MAX_LISTS:
        raise ApiProblem(409, f"You can have at most {MAX_LISTS} lists. Delete one first.", reason="too_many_lists")
    where, params = ("household_id = ?", (hid,)) if shared else ("user_id = ? AND household_id IS NULL", (user_id,))
    pos = conn.execute(f"SELECT COALESCE(MAX(position), -1) + 1 FROM shopping_lists WHERE {where}", params).fetchone()[0]
    now = utcnow()
    cur = conn.execute("""INSERT INTO shopping_lists (user_id, household_id, name, position, created_at, updated_at)
                          VALUES (?, ?, ?, ?, ?, ?)""", (user_id, owner_hid, clean_name(name)[:NAME_MAX], pos, now, now))
    return int(cur.lastrowid)


# The person's data export (app/account.py): their own lists (Just me, and Household lists they made) with the items.
EXPORT_FIELDS = ("id", "name", "shared", "created_at", "updated_at", "items")
ITEM_EXPORT_FIELDS = ("name", "amount", "note", "aisle", "ticked", "created_at", "updated_at")


def export_rows(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    if not _ready(conn):
        return []
    out = []
    for row in conn.execute("SELECT * FROM shopping_lists WHERE user_id = ? ORDER BY id", (int(user_id),)).fetchall():
        items = [{"name": i["name"], "amount": i["amount"], "note": i["note"], "aisle": i["aisle"], "ticked": bool(i["ticked"]),
                  "created_at": i["created_at"], "updated_at": i["updated_at"]}
                 for i in conn.execute("SELECT * FROM shopping_items WHERE list_id = ? AND cleared_at IS NULL ORDER BY id", (row["id"],))]
        out.append({"id": int(row["id"]), "name": row["name"], "shared": row["household_id"] is not None,
                    "created_at": row["created_at"], "updated_at": row["updated_at"], "items": items})
    return out


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #


@router.get("", response_model=ShoppingLists)
def get_lists(user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    from .household import membership

    house = membership(conn, user.id)
    return {"lists": lists_of(conn, user.id), "household": house["name"] if house is not None else None}


@router.get("/suggest", response_model=Suggestions)
def suggest(user: CurrentUser, q: str = Query(default="", max_length=ITEM_MAX),
            conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Up to 8 names the person or their household added before that start with (or contain) ``q``, most used first."""
    where, params = _visible(user.id, household_of(conn, user.id))
    key = name_key(q)
    rows = conn.execute(f"""SELECT i.id, i.name, i.updated_at FROM shopping_items i JOIN shopping_lists l ON l.id = i.list_id
                            WHERE {where} ORDER BY i.id""", params).fetchall()
    return {"names": suggestions([{"id": r["id"], "name": r["name"], "updated_at": r["updated_at"]} for r in rows], key)}


@router.post("", response_model=ShoppingListView, status_code=201)
def new_list(body: ListIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    phone_rows.refuse_known(conn, user.id, "list", body.client_id)
    list_id = create_list(conn, user.id, body.name, body.shared)
    phone_rows.note(conn, user.id, "list", body.client_id, list_id)
    conn.commit()
    return _view(_list_or_404(conn, user.id, list_id), user.id)


@router.get("/{list_id}", response_model=ShoppingListDetail)
def get_list(list_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    row = _list_or_404(conn, user.id, list_id)
    return {"list": _view(row, user.id), "items": _items(conn, user.id, list_id)}


@router.get("/{list_id}/again", response_model=Again)
def again(list_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Buy again: what was bought most on the lists the person sees, less what is on this list now."""
    _list_or_404(conn, user.id, list_id)
    where, params = _visible(user.id, household_of(conn, user.id))
    rows = conn.execute(f"""SELECT i.id, i.name, i.food_id, i.ticked, i.ticked_at, i.cleared_at, i.updated_at FROM shopping_items i
                            JOIN shopping_lists l ON l.id = i.list_id WHERE {where} ORDER BY i.id""", params).fetchall()
    on_list = {name_key(r["name"]) for r in conn.execute(
        "SELECT name FROM shopping_items WHERE list_id = ? AND ticked = 0 AND cleared_at IS NULL", (int(list_id),))}
    items = buy_again([dict(r) for r in rows], on_list)
    for item in items:  # a food another person of the household made may not be theirs to see: send the name only
        if item["food_id"] is not None:
            try:
                food_or_404(conn, user.id, int(item["food_id"]))
            except ApiProblem:
                item["food_id"] = None
    return {"items": items}


@router.patch("/{list_id}", response_model=ShoppingListView)
def change_list(list_id: int, body: ListChange, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    row = _list_or_404(conn, user.id, list_id)
    if body.name is not None:
        conn.execute("UPDATE shopping_lists SET name = ? WHERE id = ?", (clean_name(body.name)[:NAME_MAX], list_id))
    if body.shared is not None and body.shared != (row["household_id"] is not None):
        if body.shared:
            hid = household_of(conn, user.id)
            if hid is None:
                raise ApiProblem(409, "Join or start a household first to share a list.", reason="no_household")
            if int(row["user_id"]) != int(user.id):
                raise ApiProblem(404, NOT_FOUND)
            if _count_lists(conn, user.id, hid) >= MAX_LISTS:
                raise ApiProblem(409, f"The household has {MAX_LISTS} lists already. Delete one first.", reason="too_many_lists")
            conn.execute("UPDATE shopping_lists SET household_id = ? WHERE id = ?", (hid, list_id))
        else:
            if int(row["user_id"]) != int(user.id):
                raise ApiProblem(403, "Only the person who made this list can make it Just me.", reason="not_list_maker")
            conn.execute("UPDATE shopping_lists SET household_id = NULL WHERE id = ?", (list_id,))
    _touch(conn, list_id)
    conn.commit()
    return _view(_list_or_404(conn, user.id, list_id), user.id)


@router.delete("/{list_id}", status_code=204, response_class=Response)
def delete_list(list_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _list_or_404(conn, user.id, list_id)
    conn.execute("DELETE FROM shopping_lists WHERE id = ?", (int(list_id),))
    conn.commit()
    return Response(status_code=204)


@router.post("/{list_id}/items", response_model=AddResult, status_code=201)
def new_item(list_id: int, body: ItemIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _list_or_404(conn, user.id, list_id)
    if body.food_id is not None:
        food_or_404(conn, user.id, body.food_id)
    phone_rows.refuse_known(conn, user.id, "item", body.client_id)
    item_id, merged = add_item(conn, user.id, list_id, body.name, body.amount, body.note, body.food_id)
    phone_rows.note(conn, user.id, "item", body.client_id, item_id)
    conn.commit()
    return {"item": _one_item(conn, user.id, item_id), "merged": merged}


@router.patch("/{list_id}/items/{item_id}", response_model=ShoppingItemView)
def change_item(list_id: int, item_id: int, body: ItemChange, user: CurrentUser,
                conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _list_or_404(conn, user.id, list_id)
    row = _item_or_404(conn, list_id, item_id)
    now = utcnow()
    fields: dict[str, Any] = {}
    if body.name is not None:
        fields["name"] = clean_name(body.name)[:ITEM_MAX]
    if body.amount is not None:
        fields["amount"] = clean_name(body.amount)[:AMOUNT_MAX]
    if body.note is not None:
        fields["note"] = clean_name(body.note)[:NOTE_MAX]
    if body.aisle is not None:
        fields["aisle"] = body.aisle
    if body.ticked is not None and body.ticked != bool(row["ticked"]):
        fields["ticked"] = 1 if body.ticked else 0
        fields["ticked_at"] = now if body.ticked else None
    if fields:
        fields["updated_at"] = now
        sets = ", ".join(f"{k} = ?" for k in fields)
        conn.execute(f"UPDATE shopping_items SET {sets} WHERE id = ?", (*fields.values(), int(item_id)))
        _touch(conn, list_id)
        conn.commit()
    return _one_item(conn, user.id, item_id)


@router.delete("/{list_id}/items/{item_id}", status_code=204, response_class=Response)
def delete_item(list_id: int, item_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _list_or_404(conn, user.id, list_id)
    _item_or_404(conn, list_id, item_id)
    conn.execute("DELETE FROM shopping_items WHERE id = ?", (int(item_id),))
    _touch(conn, list_id)
    conn.commit()
    return Response(status_code=204)


@router.post("/{list_id}/clear-ticked", response_model=ClearResult)
def clear_ticked(list_id: int, body: ClearIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Remove the ticked rows. With ``to_pantry`` each one is first added to the pantry as one pack (the person or their
    household's, in ``home_id`` or the main home)."""
    _list_or_404(conn, user.id, list_id)
    rows = conn.execute("SELECT * FROM shopping_items WHERE list_id = ? AND ticked = 1 AND cleared_at IS NULL ORDER BY id",
                        (int(list_id),)).fetchall()
    moved = 0
    if body.to_pantry and rows and table_exists(conn, "pantry_items"):
        for row in rows:
            food_id = row["food_id"]
            if food_id is not None:
                try:
                    food_or_404(conn, user.id, int(food_id))
                except ApiProblem:
                    food_id = None
            pantry.add_item(conn, user.id, {"name": row["name"][:pantry.NAME_MAX], "food_id": food_id, "place": "cupboard",
                                            "unit": "pcs", "packs": 1, "pack_g": None, "open_g": None, "tare_g": None,
                                            "best_before": None, "barcode": None}, home_id=body.home_id)
            moved += 1
    # The rows leave the list but stay for Buy again (schema step 58); only the newest KEEP_CLEARED are kept.
    conn.execute("UPDATE shopping_items SET cleared_at = ? WHERE list_id = ? AND ticked = 1 AND cleared_at IS NULL", (utcnow(), int(list_id)))
    conn.execute("""DELETE FROM shopping_items WHERE list_id = ? AND cleared_at IS NOT NULL AND id NOT IN
                    (SELECT id FROM shopping_items WHERE list_id = ? AND cleared_at IS NOT NULL ORDER BY cleared_at DESC, id DESC LIMIT ?)""",
                 (int(list_id), int(list_id), KEEP_CLEARED))
    _touch(conn, list_id)
    conn.commit()
    return {"removed": len(rows), "to_pantry": moved}


def _pantry_grams(conn: sqlite3.Connection, user_id: int) -> dict[int, float]:
    """Grams on hand per food in the person's (or household's) pantry; items counted in pieces or with no pack size count 0."""
    out: dict[int, float] = {}
    for item in pantry.items_of(conn, user_id):
        if item.get("food_id") is None or item.get("unit", "g") != "g":
            continue
        grams = pantry.on_hand(int(item.get("packs") or 0), item.get("pack_g"), item.get("open_g")) or 0.0
        out[int(item["food_id"])] = out.get(int(item["food_id"]), 0.0) + float(grams)
    return out


@router.post("/{list_id}/from-plan", response_model=FromPlanResult)
def from_plan(list_id: int, body: FromPlanIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Add what the person's plan needs from ``start`` to ``end``, less what the pantry already has (by grams)."""
    from .meals import shopping_items

    _list_or_404(conn, user.id, list_id)
    start_s, end_s = parse_range(body.start, body.end)
    have = _pantry_grams(conn, user.id)
    added = merged = skipped = 0
    for need in shopping_items(conn, user.id, start_s, end_s):
        grams = float(need["grams"]) - have.get(int(need["food_id"]), 0.0)
        if grams <= 0:
            skipped += 1
            continue
        _, was_merged = add_item(conn, user.id, list_id, need["food_name"], f"{math.floor(grams + 0.5):d} g", "", int(need["food_id"]))
        merged += was_merged
        added += not was_merged
    conn.commit()
    return {"added": added, "merged": merged, "skipped": skipped}
