"""A household's Kitchen Wall: its tokens and the routes it calls (design note 44 §3 and §4; schema step 45).

**Tokens** (session routes, Settings → Household):

* ``GET /api/household/kitchen-tokens`` → ``{"enabled", "tokens": [...]}`` for anyone in the household.
* ``POST /api/household/kitchen-tokens`` ``{"name", "can_change"}`` → ``{"token", "item"}`` (201). The token is shown once:
  only its SHA-256 is kept. At most :data:`MAX_TOKENS` a household.
* ``DELETE /api/household/kitchen-tokens/{id}`` → 204. The row is deleted, so the token stops working at once.

**A token set by the server** (schema step 47): the operator may put a token they made in ``KITCHEN_WALL_TOKEN_FILE``, with
``KITCHEN_WALL_HOUSEHOLD`` (the household's name; may be left out when there is only one) and ``KITCHEN_WALL_CAN_CHANGE``.
:func:`sync_server_token` keeps one row with ``from_server = 1`` for it, at each start and again when that token is presented and
has no row yet (the household was made after the start). It shows in the list as "Set by the server". Nobody can remove it there
(409), and it does not count toward :data:`MAX_TOKENS`. Removing the setting or giving another token removes the old row at the
next start. Once tied to a household it stays with it for as long as the settings stay the same, even when the household is renamed
(``asked_name``, schema step 74). This way one value in a secret store sets up both apps, with no step in Settings.

**The wall's routes** (``Authorization: Bearer khk_…``, no cookie, under ``/push/v1/kitchen/``):

* ``GET about`` → the household's name, whether the token may change things, and the units.
* ``GET pantry``, ``POST pantry``, ``PUT pantry/{id}``, ``DELETE pantry/{id}``, ``POST pantry/use``: as ``/api/pantry``.
* ``GET menu``, ``GET menu/{id}/photo``: the dishes people of the household show, by what the pantry holds (:mod:`app.menu`).
* ``GET plan?start&end``, ``POST plan``, ``PUT plan/{id}``, ``DELETE plan/{id}``, ``POST plan/cooked``: as ``/api/household/plan``.
* ``GET changes?after&limit``: what changed in the pantry and the plan since the cursor ``after`` (schema step 46). Answers
  ``{"changes": [{"kind": "pantry" | "plan", "id", "op": "put", "row": {…}} | {"kind", "id", "op": "delete"}], "next", "more"}``,
  only the latest state of each row, oldest change first. ``row`` has the shape of ``GET pantry``'s items or ``GET plan``'s rows.
  Missing or ``0`` reads everything. A cursor older than the tombstones kept (:data:`TOMBSTONE_DAYS` days) is ``410``
  ``{"resync": true}``: read again from the start.

Anyone in the household may make or remove a token. A token made in the app ends when its maker leaves (:func:`app.household.release`);
one set by the server has no maker and stays. Each request runs as one person in the household, with the role ``user``: the maker, else
whoever has been in it longest and can use the app now. The wall may name only what the household shares: a food of the built-in list or
one the household's rows name, and a saved meal on its menu or in its plan (:func:`_shared_food`, :func:`_shared_meal`). Every route
reads and writes only the household's pantry and plan. The wall never sees anyone's log, profile, labs or notes, and it writes to no one's log.

**Checks**, in order: a bearer header; the instance switch ``kitchen.enabled`` (off by default); the address is not blocked; the
token's shape; a known token of a household that still has someone who can use the app, whose maker is still in it. Every failure is the same 401 with
``WWW-Authenticate: Bearer``, and a refused token counts toward the address's sign-in limit, as the other tokens do. Then the
token's own limit, :data:`RATE` requests an hour. A token without ``can_change`` gets 403 on every write. The security middleware
refuses any ``Origin`` header on these paths (``app/security.py``). Each write adds one ``kitchen.changed`` row to the activity of
the person it ran as, with what kind of change, never the values. ``last_used_at`` is written at most every 5 minutes.

Every route answers 404 when the server has no accounts (``AUTH_MODE=none``), as the household routes do.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from . import brand, homes, household_plan, making, menu, pantry
from .api_version import API_VERSION
from .audit import audit
from .auth import clock, housekeeping
from .auth.api_tokens import CHALLENGE, _bearer, _owner
from .auth.context import auth_context, request_ip
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem, too_many
from .auth.models import User
from .auth.ratelimit import register_limit
from .db import get_db, table_exists
from .household import _available, household_of, member_of, membership, shared_food_ids

SWITCH = "kitchen.enabled"
PREFIX = brand.KITCHEN_TOKEN_PREFIX
TOKEN_RE = re.compile(rf"^{re.escape(PREFIX)}[A-Za-z0-9_-]{{43}}$")
DISPLAY_LENGTH = 12
MAX_TOKENS = 5
NAME_MAX = 60
TOUCH_INTERVAL = timedelta(minutes=5)
RATE = 600
RATE_LIMIT = "kitchen_wall"
register_limit(RATE_LIMIT, RATE, 3600, "Too many requests from this Kitchen Wall. Try again later.")
register_limit("kitchen_token_create", 20, 3600, "Too many new Kitchen Wall tokens. Try again later.")

DENIED = "A valid Kitchen Wall token is required (Settings → Household)."
SWITCHED_OFF = "Kitchen Wall is turned off on this server. Ask your admin to turn it on."
READ_ONLY = "This Kitchen Wall token can only read. Make one that can change things in Settings → Household."
NOT_FOUND = "That Kitchen Wall token was not found."
FULL = f"A household can have at most {MAX_TOKENS} Kitchen Wall tokens. Remove one first."
FROM_SERVER = "This Kitchen Wall token is set by the server. Ask your admin to change or remove KITCHEN_WALL_TOKEN_FILE."
SERVER_NAME = "Set by the server"
NO_STORE = {"Cache-Control": "no-store"}


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token() -> str:
    return PREFIX + secrets.token_urlsafe(32)


def enabled(conn: sqlite3.Connection, request: Request) -> bool:
    return bool(auth_context(request).store.get(conn, SWITCH))


# --------------------------------------------------------------------------- #
# A token set by the server (schema step 47)
# --------------------------------------------------------------------------- #


def _server_household(conn: sqlite3.Connection, name: str | None) -> tuple[int | None, str | None]:
    """The household the server's token is for, or None and why not."""
    if name:
        rows = conn.execute("SELECT id FROM households WHERE trim(name) = ? COLLATE NOCASE", (name.strip(),)).fetchall()
        if len(rows) == 1:
            return int(rows[0]["id"]), None
        if not rows:
            return None, f"no household is named {name!r} (KITCHEN_WALL_HOUSEHOLD). The token does not work until one is."
        return None, f"more than one household is named {name!r} (KITCHEN_WALL_HOUSEHOLD). Rename one of them."
    rows = conn.execute("SELECT id FROM households ORDER BY id LIMIT 2").fetchall()
    if len(rows) == 1:
        return int(rows[0]["id"]), None
    if not rows:
        return None, "there is no household yet. Make one in Settings → Household; the token works from then on."
    return None, "there is more than one household. Set KITCHEN_WALL_HOUSEHOLD to the one the Kitchen Wall is for."


def drop_left_behind(conn: sqlite3.Connection) -> int:
    """Remove tokens whose maker is no longer in the household. Leaving removes them since 0.71.0. Commits."""
    if not table_exists(conn, "kitchen_tokens"):
        return 0
    gone = conn.execute("""DELETE FROM kitchen_tokens WHERE from_server = 0 AND NOT EXISTS (
                               SELECT 1 FROM household_members m
                               WHERE m.household_id = kitchen_tokens.household_id AND m.user_id = kitchen_tokens.created_by)""").rowcount
    if gone:
        conn.commit()
    return gone


def sync_server_token(conn: sqlite3.Connection, settings: Any) -> str | None:
    """Bring the ``from_server`` row in line with ``settings.kitchen_wall``. Returns a problem to log, or None."""
    if settings.auth_mode == "none" or not table_exists(conn, "kitchen_tokens"):
        return None
    env = settings.kitchen_wall
    if env.token is None:
        if conn.execute("DELETE FROM kitchen_tokens WHERE from_server = 1").rowcount:
            conn.commit()
        return None
    digest = hash_token(env.token)
    conn.execute("DELETE FROM kitchen_tokens WHERE from_server = 1 AND token_hash != ?", (digest,))
    asked = (env.household or "").strip()
    kept = conn.execute("SELECT household_id FROM kitchen_tokens WHERE token_hash = ? AND asked_name = ?", (digest, asked)).fetchone()
    # Tied to a household for this same setting before: it stays there when that household is renamed or another one is made.
    hid, problem = (int(kept["household_id"]), None) if kept is not None else _server_household(conn, env.household)
    if hid is None:
        conn.execute("DELETE FROM kitchen_tokens WHERE token_hash = ?", (digest,))
        conn.commit()
        return problem
    row = conn.execute("SELECT id, household_id, can_change, from_server, asked_name FROM kitchen_tokens WHERE token_hash = ?",
                       (digest,)).fetchone()
    if row is None:
        conn.execute("""INSERT INTO kitchen_tokens (household_id, created_by, name, prefix, token_hash, can_change, created_at,
                                                    from_server, asked_name)
                        VALUES (?, NULL, ?, ?, ?, ?, ?, 1, ?)""",
                     (hid, SERVER_NAME, env.token[:DISPLAY_LENGTH], digest, int(env.can_change), clock.now_iso(), asked))
    elif (int(row["household_id"]), bool(row["can_change"]), int(row["from_server"]), row["asked_name"]) != (hid, env.can_change, 1, asked):
        conn.execute("UPDATE kitchen_tokens SET household_id = ?, can_change = ?, from_server = 1, name = ?, asked_name = ? WHERE id = ?",
                     (hid, int(env.can_change), SERVER_NAME, asked, int(row["id"])))
    conn.commit()
    return None


def _is_server_token(settings: Any, presented: str) -> bool:
    token = settings.kitchen_wall.token
    return bool(token) and hmac.compare_digest(token.encode("utf-8"), presented.encode("utf-8"))


# --------------------------------------------------------------------------- #
# Who a wall request runs as
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Wall:
    """A checked wall request: the token, its household, and the person it runs as."""

    token_id: int
    household_id: int
    name: str
    can_change: bool
    user: User


def _acting_user(conn: sqlite3.Connection, request: Request, row: sqlite3.Row) -> User | None:
    hid = int(row["household_id"])
    if not row["from_server"] and (row["created_by"] is None or household_of(conn, int(row["created_by"])) != hid):
        return None  # its maker has left
    members = conn.execute("""SELECT user_id FROM household_members WHERE household_id = ?
                              ORDER BY user_id = ? DESC, joined_at, user_id""",
                           (hid, row["created_by"] if row["created_by"] is not None else -1)).fetchall()
    ctx = auth_context(request)
    for member in members:
        user = _owner(ctx=ctx, conn=conn, user_id=int(member["user_id"]))
        if user is not None:
            return replace(user, role="user")
    return None


def _denied(presented: bool) -> ApiProblem:
    challenge = f'{CHALLENGE}, error="invalid_token"' if presented else CHALLENGE
    return ApiProblem(401, DENIED, headers={"WWW-Authenticate": challenge})


def wall(request: Request, conn: sqlite3.Connection = Depends(get_db)) -> Wall:
    """The checks of the module docstring. Raises the generic 401, or 429 for a blocked address or a busy token."""
    ctx = auth_context(request)
    presented = _bearer(request)
    if presented is None or ctx.settings.auth_mode == "none" or not enabled(conn, request) \
            or not table_exists(conn, "kitchen_tokens"):
        raise _denied(presented is not None)
    ip = request_ip(request)
    row = None
    waiting = False  # the server's own token, before its household exists
    if TOKEN_RE.fullmatch(presented):
        row = conn.execute("SELECT * FROM kitchen_tokens WHERE token_hash = ?", (hash_token(presented),)).fetchone()
        if row is None and _is_server_token(ctx.settings, presented):  # the household was made after the start
            sync_server_token(conn, ctx.settings)
            row = conn.execute("SELECT * FROM kitchen_tokens WHERE token_hash = ?", (hash_token(presented),)).fetchone()
            waiting = row is None
    user = _acting_user(conn, request, row) if row is not None else None
    if row is None or user is None:
        wait = ctx.throttle.ip_wait(ip)  # asked only now: a token that works is not refused for someone else's failures
        if wait:
            raise too_many(wait)
        if not waiting:  # a right token is no guess, and counting it would block sign-in for everyone at the address
            ctx.throttle.ip_failure(ip)
        raise _denied(True)
    ctx.limits.take(RATE_LIMIT, f"kitchen:{int(row['id'])}")
    now = clock.now()
    last = clock.parse(row["last_used_at"])
    if last is None or now - last >= TOUCH_INTERVAL:
        conn.execute("UPDATE kitchen_tokens SET last_used_at = ? WHERE id = ?", (clock.iso(now), int(row["id"])))
        conn.commit()
    return Wall(int(row["id"]), int(row["household_id"]), row["name"], bool(row["can_change"]), user)


def writer(caller: Annotated[Wall, Depends(wall)]) -> Wall:
    if not caller.can_change:
        raise ApiProblem(403, READ_ONLY)
    return caller


WallCaller = Annotated[Wall, Depends(wall)]
WallWriter = Annotated[Wall, Depends(writer)]


def _changed(conn: sqlite3.Connection, caller: Wall, request: Request, what: str) -> None:
    audit(conn, caller.user.id, "kitchen.changed", "kitchen_token", caller.token_id, ip=request_ip(request), via=caller.name,
          what=what)
    conn.commit()


# --------------------------------------------------------------------------- #
# Tokens: Settings → Household
# --------------------------------------------------------------------------- #

tokens_router = APIRouter(prefix="/api/household/kitchen-tokens", tags=["household"], dependencies=[Depends(current_user)])


class TokenIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=NAME_MAX)
    can_change: StrictBool = False


class TokenItem(BaseModel):
    id: int
    name: str
    prefix: str = Field(description="The first 12 characters, to tell tokens apart. Never the whole token.")
    can_change: bool
    made_by: str | None
    from_server: bool = Field(description="Set by the server's operator (KITCHEN_WALL_TOKEN_FILE). It cannot be removed here.")
    created_at: str
    last_used_at: str | None


class TokenList(BaseModel):
    enabled: bool = Field(description="The admin has turned Kitchen Wall on (`kitchen.enabled`).")
    tokens: list[TokenItem]
    menu: bool = Field(description="The person's own recipes are on the menu a wall shows (`PUT /api/household/menu`).")


class NewToken(BaseModel):
    token: str = Field(description="Shown once. Only its SHA-256 is kept.")
    item: TokenItem


_SELECT = """SELECT k.id, k.name, k.prefix, k.can_change, k.from_server, k.created_at, k.last_used_at,
                    COALESCE(NULLIF(u.display_name, ''), u.username) AS made_by
             FROM kitchen_tokens k LEFT JOIN users u ON u.id = k.created_by"""


def _items(conn: sqlite3.Connection, household_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(f"{_SELECT} WHERE k.household_id = ? ORDER BY k.id", (household_id,)).fetchall()
    return [{**dict(r), "can_change": bool(r["can_change"]), "from_server": bool(r["from_server"])} for r in rows]


@tokens_router.get("", response_model=TokenList)
def list_tokens(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    hid = household_of(conn, user.id)
    if hid is None:
        raise ApiProblem(404, "You are not in a household.")
    return {"enabled": enabled(conn, request), "tokens": _items(conn, hid), "menu": menu.shows(conn, user.id)}


@tokens_router.post("", response_model=NewToken, status_code=201)
def create_token(body: TokenIn, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    hid = member_of(conn, user.id)
    if not enabled(conn, request):
        raise ApiProblem(403, SWITCHED_OFF)
    auth_context(request).limits.take("kitchen_token_create", f"user:{user.id}")
    if conn.execute("SELECT COUNT(*) FROM kitchen_tokens WHERE household_id = ? AND from_server = 0",
                    (hid,)).fetchone()[0] >= MAX_TOKENS:
        raise ApiProblem(409, FULL, reason="kitchen_tokens_full")
    token = new_token()
    token_id = int(conn.execute(
        """INSERT INTO kitchen_tokens (household_id, created_by, name, prefix, token_hash, can_change, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (hid, user.id, body.name, token[:DISPLAY_LENGTH], hash_token(token), int(body.can_change), clock.now_iso())).lastrowid)
    audit(conn, user.id, "kitchen_token.created", "kitchen_token", token_id, ip=request_ip(request), via=body.name,
          can_change=body.can_change)
    conn.commit()
    item = next(i for i in _items(conn, hid) if i["id"] == token_id)
    return {"token": token, "item": item}


@tokens_router.delete("/{token_id}", status_code=204, response_class=Response)
def remove_token(token_id: int, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _available(request)
    hid = member_of(conn, user.id)
    try:
        found = conn.execute("SELECT from_server FROM kitchen_tokens WHERE id = ? AND household_id = ?", (token_id, hid)).fetchone()
    except OverflowError:
        found = None
    if found is not None and found["from_server"]:
        raise ApiProblem(409, FROM_SERVER, reason="kitchen_token_from_server")
    try:
        cur = conn.execute("DELETE FROM kitchen_tokens WHERE id = ? AND household_id = ? AND from_server = 0", (token_id, hid))
    except OverflowError:
        cur = None
    if cur is None or not cur.rowcount:
        raise ApiProblem(404, NOT_FOUND)
    audit(conn, user.id, "kitchen_token.removed", "kitchen_token", token_id, ip=request_ip(request))
    conn.commit()
    return Response(status_code=204)


# --------------------------------------------------------------------------- #
# The wall's routes
# --------------------------------------------------------------------------- #

router = APIRouter(prefix="/push/v1/kitchen", tags=["kitchen"])


class About(BaseModel):
    household: str
    can_change: bool
    locations: bool = Field(description="`GET menu` and `POST plan/cooked` take `home_id`, the location whose pantry is meant.")
    units: list[str] = Field(description="What a pantry item may be counted in. Only `g` items come out of stock by weight.")
    api_version: int


@router.get("/about", response_model=About, summary="The household this Kitchen Wall token is for")
def about(request: Request, caller: WallCaller, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    house = membership(conn, caller.user.id)
    return {"household": house["name"] if house is not None else "", "can_change": caller.can_change, "locations": True,
            "units": list(pantry.UNITS), "api_version": API_VERSION}


@router.get("/pantry", response_model=pantry.PantryList, summary="The household's pantry")
def wall_pantry(request: Request, caller: WallCaller, conn: sqlite3.Connection = Depends(get_db),
                home_id: int | None = Query(default=None, ge=1, le=2**63 - 1, description="Only this location's items")) -> dict[str, Any]:
    _available(request)
    return pantry.list_items(user=caller.user, conn=conn, home_id=home_id)


def _shared_food(conn: sqlite3.Connection, caller: Wall, food_id: int | None) -> None:
    """404 unless the food is in the built-in list or one the household's rows already name."""
    if food_id is None or food_id in shared_food_ids(conn, caller.household_id):
        return
    if conn.execute("SELECT 1 FROM foods WHERE id = ? AND source = 'builtin'", (food_id,)).fetchone() is None:
        raise ApiProblem(404, "That food was not found.")


def _shared_meal(conn: sqlite3.Connection, caller: Wall, meal_id: int | None) -> None:
    """404 unless the saved meal is on the household's menu or already in its plan."""
    if meal_id is None or menu.meal_on_menu(conn, caller.household_id, meal_id) is not None:
        return
    try:
        planned = conn.execute("SELECT 1 FROM household_plan WHERE household_id = ? AND meal_id = ?", (caller.household_id, meal_id)).fetchone()
    except OverflowError:
        planned = None
    if planned is None:
        raise ApiProblem(404, "That saved meal was not found.")


@router.post("/pantry", response_model=pantry.PantryItem, status_code=201, summary="Add to the household's pantry")
def wall_pantry_add(body: pantry.PantryItemIn, request: Request, caller: WallWriter,
                    conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    _shared_food(conn, caller, body.food_id)
    item = pantry.create_item(body=body, user=caller.user, conn=conn)
    _changed(conn, caller, request, "pantry_added")
    return item


@router.put("/pantry/{item_id}", response_model=pantry.PantryItem, summary="Change a pantry item")
def wall_pantry_change(item_id: int, body: pantry.PantryItemIn, request: Request, caller: WallWriter,
                       conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    _shared_food(conn, caller, body.food_id)
    item = pantry.replace_item(item_id=item_id, body=body, user=caller.user, conn=conn)
    _changed(conn, caller, request, "pantry_changed")
    return item


@router.delete("/pantry/{item_id}", status_code=204, response_class=Response, summary="Remove a pantry item")
def wall_pantry_remove(item_id: int, request: Request, caller: WallWriter, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _available(request)
    response = pantry.delete_item(item_id=item_id, user=caller.user, conn=conn)
    _changed(conn, caller, request, "pantry_removed")
    return response


@router.post("/pantry/use", response_model=pantry.UseResult, summary="Take grams out of the household's pantry")
def wall_pantry_use(body: pantry.UseIn, request: Request, caller: WallWriter,
                    conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """As ``POST /api/pantry/use``, but never in a person's own Grocy: that link and its key are theirs."""
    _available(request)
    result = pantry.use_stock(conn, caller.user.id, [(line.food_id, line.grams) for line in body.items], body.home_id)
    _changed(conn, caller, request, "pantry_used")
    return result


class WallHomeList(BaseModel):
    homes: list[homes.Home]
    today: None = Field(default=None, description="Always null. It said where the household was by its schedule, which is gone.")


class NoDays(BaseModel):
    days: list[None] = Field(description="Always empty.")


@router.get("/homes", response_model=WallHomeList, summary="The household's locations")
def wall_homes(request: Request, caller: WallCaller, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    return {**homes.list_homes(request=request, user=caller.user, conn=conn), "today": None}


@router.get("/days", response_model=NoDays, summary="Always empty: households have no schedule any more", deprecated=True)
def wall_days(request: Request, caller: WallCaller) -> dict[str, Any]:
    """Kitchen Walls from before 0.64 still ask, and their meal plan would not open on a 404."""
    _available(request)
    return {"days": []}


@router.get("/menu", response_model=menu.Menu, summary="The dishes to pick from, by what the pantry holds")
def wall_menu(request: Request, response: Response, caller: WallCaller, conn: sqlite3.Connection = Depends(get_db),
              home_id: int | None = Query(default=None, ge=1, le=2**63 - 1, description="The location whose pantry to look in")) -> dict[str, Any]:
    """The saved meals and recipes of the people who show theirs: names, ingredients, steps and links. Never nutrition or notes."""
    _available(request)
    response.headers.update(NO_STORE)
    out = menu.menu_of(conn, caller.user.id, caller.household_id, home_id)
    conn.commit()  # homes.main_home may have made "Home"
    return out


@router.get("/menu/{meal_id}/photo", response_model=making.PhotoOut, summary="The photo of a dish on the menu")
def wall_menu_photo(meal_id: int, request: Request, response: Response, caller: WallCaller, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    response.headers.update(NO_STORE)
    row = menu.meal_on_menu(conn, caller.household_id, meal_id)
    if row is None:
        raise ApiProblem(404, "That dish is not on the menu.")
    return making.photo_of(conn, int(row["user_id"]), int(row["id"]))


@router.get("/plan", response_model=household_plan.PlanList, summary="The household's meal plan for some days")
def wall_plan(request: Request, caller: WallCaller, start: str = Query(), end: str = Query(),
              conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    return household_plan.list_plan(request=request, user=caller.user, start=start, end=end, conn=conn)


@router.post("/plan", response_model=household_plan.PlanRow, status_code=201, summary="Plan a food, a saved meal or a dish on the menu for a day")
def wall_plan_add(body: household_plan.PlanIn, request: Request, caller: WallWriter,
                  conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    _shared_meal(conn, caller, body.meal_id)
    _shared_food(conn, caller, body.food_id)
    row = household_plan.add_to_plan(body=body, request=request, user=caller.user, conn=conn)
    _changed(conn, caller, request, "plan_added")
    return row


@router.put("/plan/{row_id}", response_model=household_plan.PlanRow, summary="Move or change a planned meal")
def wall_plan_change(row_id: int, body: household_plan.PlanChange, request: Request, caller: WallWriter,
                     conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    row = household_plan.change_plan(row_id=row_id, body=body, request=request, user=caller.user, conn=conn)
    _changed(conn, caller, request, "plan_changed")
    return row


@router.delete("/plan/{row_id}", status_code=204, response_class=Response, summary="Remove a planned meal")
def wall_plan_remove(row_id: int, request: Request, caller: WallWriter, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    response = household_plan.remove_from_plan(row_id=row_id, request=request, user=caller.user, conn=conn)
    _changed(conn, caller, request, "plan_removed")
    return response


@router.post("/plan/cooked", response_model=household_plan.CookResult, summary="Mark a planned meal cooked")
def wall_plan_cooked(body: household_plan.CookIn, request: Request, caller: WallWriter,
                     conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Marks the meal's planned rows cooked and takes their grams out of the pantry, once. Never in a person's own Grocy."""
    _available(request)
    result = household_plan.cook(conn, caller.user.id, caller.household_id, body.date, body.meal, body.home_id)
    _changed(conn, caller, request, "plan_cooked")
    return result


# --------------------------------------------------------------------------- #
# What changed (schema step 46)
# --------------------------------------------------------------------------- #

MAX_PAGE = 200
TOMBSTONE_DAYS = 180
_CURSOR_RE = re.compile(r"^(0|[1-9][0-9]{0,18})$")
RESYNC = "This Kitchen Wall has not asked for too long. Read everything again from the start."


class Change(BaseModel):
    kind: str = Field(description="`pantry` or `plan`.")
    id: int
    op: str = Field(description="`put`: the row as it is now. `delete`: it is gone from the household.")
    row: dict[str, Any] | None = Field(default=None, description="For `put`: a pantry item as `GET pantry` shows it, or a planned meal as `GET plan` shows it.")


class ChangeList(BaseModel):
    changes: list[Change]
    next: str = Field(description="Send it back as `after` to read what changed since.")
    more: bool = Field(description="True when there is more to read now: ask again with `next`.")


def changes_page(conn: sqlite3.Connection, household_id: int, after: int, limit: int) -> dict[str, Any]:
    """One page of the household's changes after ``after``, read in one snapshot."""
    if conn.in_transaction:
        conn.commit()
    conn.execute("BEGIN")
    try:
        purged = conn.execute("SELECT through_id FROM kitchen_purged WHERE household_id = ?", (household_id,)).fetchone()
        if after > 0 and purged is not None and after < int(purged[0]):
            raise ApiProblem(410, RESYNC, headers=dict(NO_STORE), resync=True)
        rows = conn.execute("""SELECT id, kind, row_id, deleted FROM kitchen_changes WHERE household_id = ? AND id > ?
                               ORDER BY id LIMIT ?""", (household_id, after, limit + 1)).fetchall()
        more = len(rows) > limit
        rows = rows[:limit]
        wanted: dict[str, list[int]] = {"pantry": [], "plan": []}
        for r in rows:
            if not r["deleted"]:
                wanted[r["kind"]].append(int(r["row_id"]))
        found: dict[str, dict[int, dict[str, Any]]] = {"pantry": {}, "plan": {}}
        for kind, ids in wanted.items():
            for at in range(0, len(ids), MAX_PAGE):
                chunk = ids[at:at + MAX_PAGE]
                marks = ",".join("?" * len(chunk))
                if kind == "pantry":
                    got = conn.execute(f"SELECT * FROM pantry_items WHERE household_id = ? AND id IN ({marks})",
                                       (household_id, *chunk)).fetchall()
                    names = pantry._food_names(conn, 0, [g["food_id"] for g in got if g["food_id"] is not None], shared=True)
                    places = pantry._homes_of(conn, got)
                    found[kind].update({int(g["id"]): pantry._view(g, names, places) for g in got})
                else:
                    got = conn.execute(f"{household_plan._SELECT} WHERE p.household_id = ? AND p.id IN ({marks})",
                                       (household_id, *chunk)).fetchall()
                    found[kind].update({int(g["id"]): household_plan._view(g) for g in got})
        changes: list[dict[str, Any]] = []
        for r in rows:
            kind, row_id = r["kind"], int(r["row_id"])
            row = None if r["deleted"] else found[kind].get(row_id)
            if row is None:  # gone, or no longer the household's
                changes.append({"kind": kind, "id": row_id, "op": "delete"})
            else:
                changes.append({"kind": kind, "id": row_id, "op": "put", "row": row})
        top = int(rows[-1]["id"]) if rows else after
        return {"changes": changes, "next": str(top), "more": more}
    finally:
        conn.rollback()


@router.get("/changes", response_model=ChangeList, response_model_exclude_none=True,
            summary="What changed in the household's pantry and meal plan")
def wall_changes(request: Request, response: Response, caller: WallCaller, after: str | None = Query(default=None, max_length=19),
                 limit: int = Query(default=MAX_PAGE, ge=1, le=MAX_PAGE),
                 conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Ask every minute or so with the last ``next``. Each ask counts toward the token's hourly limit."""
    _available(request)
    if after is not None and after != "" and not _CURSOR_RE.match(after):
        raise ApiProblem(400, "after must be the next value of an earlier answer, or 0.", field="after")
    response.headers.update(NO_STORE)
    if not table_exists(conn, "kitchen_changes"):
        return {"changes": [], "next": "0", "more": False}
    return changes_page(conn, caller.household_id, int(after) if after else 0, limit)


def purge_tombstones(conn: sqlite3.Connection) -> int:
    """Delete tombstones older than :data:`TOMBSTONE_DAYS`, remembering per household the highest id removed (a cursor below it
    is ``410``). Commits. Returns how many were removed."""
    if not table_exists(conn, "kitchen_changes"):
        return 0
    cutoff = clock.iso(clock.now() - timedelta(days=TOMBSTONE_DAYS))
    rows = conn.execute("SELECT household_id, MAX(id) FROM kitchen_changes WHERE deleted = 1 AND at < ? GROUP BY household_id",
                        (cutoff,)).fetchall()
    removed = 0
    for hid, top in rows:
        conn.execute("""INSERT INTO kitchen_purged (household_id, through_id) VALUES (?, ?)
                        ON CONFLICT(household_id) DO UPDATE SET through_id = MAX(through_id, excluded.through_id)""",
                     (int(hid), int(top)))
        removed += conn.execute("DELETE FROM kitchen_changes WHERE household_id = ? AND deleted = 1 AND id <= ? AND at < ?",
                                (int(hid), int(top), cutoff)).rowcount or 0
    conn.commit()
    return removed


housekeeping.register_daily("kitchen_tombstones", lambda conn, ctx: purge_tombstones(conn))
