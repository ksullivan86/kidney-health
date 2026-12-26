"""A household: people on the same server who share one pantry and its batches (design note 44 §2.1; schema step 43).

* ``GET /api/household`` → ``{"household": null | {...}, "mine": {"pantry", "batches"}}``. ``mine`` counts the person's own
  pantry items and batches that are not in a household, so a screen can offer to move them in.
* ``POST /api/household`` ``{"name", "move_mine"}`` → a new household with the person as its owner (201).
* ``PUT /api/household`` ``{"name"}`` → renamed (owner).
* ``POST /api/household/invites`` → ``{"id", "code", "expires_at"}`` (owner, 201). The code works once, for 48 hours. Only its
  SHA-256 is kept, so it is shown once.
* ``DELETE /api/household/invites/{id}`` → 204 (owner).
* ``POST /api/household/join`` ``{"code", "move_mine"}`` → the household (201). A wrong, used or old code is the same 404.
* ``POST /api/household/leave`` → 204. The last owner cannot leave while others are still in it.
* ``PUT /api/household/members/{user_id}`` ``{"role"}`` and ``DELETE /api/household/members/{user_id}`` (owner).

**What is shared**: the pantry and the batches. Each person's log, profile, labs, targets, notes and own foods are not. A person in
a household sees the household's pantry and batches, and their own rows that are not in it stay put until they leave.

**The one check**: :func:`scope` gives the SQL condition for the rows a person may see, the household's or their own. Every query
on ``pantry_items`` and ``batches`` uses it, so a row of another household, or of another person, is 404.

**Foods**: a shared row names a food that the member who added it may use. Others may read that food through the row
(:func:`food_for`): its name and nutrients show, and they can log it from a batch. It does not join their own food list.

**Leaving** (:func:`release`, also called before an account is deleted): the person's shared rows pass to someone who stays, so the
pantry stays whole. A custom food of theirs that a shared row names is copied to that person first, hidden from their food list.
Links to the leaver's Grocy are cleared from the rows, because the Grocy is theirs. The last person out takes the rows back as
their own.

Every route answers 404 when the server has no accounts (``AUTH_MODE=none``): there is one person then.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
from datetime import timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from .audit import audit
from .auth import clock
from .auth.accounts import begin_immediate
from .auth.context import auth_context, request_ip
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .auth.ratelimit import register_limit
from .db import get_db, table_exists, utcnow

router = APIRouter(prefix="/api/household", tags=["household"], dependencies=[Depends(current_user)])

NAME_MAX = 60
MAX_MEMBERS = 12
MAX_OPEN_INVITES = 10
INVITE_HOURS = 48
# A code is 12 letters and digits from an alphabet without look-alikes (no 0/O, 1/I/L), shown as ABCD-EFGH-JKMN: about 60 bits.
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
CODE_LEN = 12
_CODE = re.compile(r"[^0-9A-Z]")

register_limit("household_join", 10, 3600, "Too many tries with household codes. Try again in an hour.")
register_limit("household_invite", 20, 3600, "Too many household codes. Try again in an hour.")

NOT_IN_ONE = "You are not in a household."
OWNERS_ONLY = "Only an owner of the household can do that."
ALREADY = "You are already in a household. Leave it first."
BAD_CODE = "That code does not work. It may be used or too old. Ask for a new one."
LAST_OWNER = "You are the last owner. Make someone else an owner first, or remove the others."
FULL = f"A household holds at most {MAX_MEMBERS} people."


# --------------------------------------------------------------------------- #
# Who is in which household, and the one check
# --------------------------------------------------------------------------- #


def _ready(conn: sqlite3.Connection) -> bool:
    return table_exists(conn, "household_members")


def membership(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row | None:
    """``(household_id, role, name)`` of the person's household, or None."""
    if not _ready(conn):
        return None
    return conn.execute(
        """SELECT m.household_id, m.role, h.name FROM household_members m JOIN households h ON h.id = m.household_id
           WHERE m.user_id = ?""", (int(user_id),)).fetchone()


def household_of(conn: sqlite3.Connection, user_id: int) -> int | None:
    row = membership(conn, user_id)
    return int(row["household_id"]) if row is not None else None


_COOKED = ("batches", "preps", "cooks")  # tables whose rows name foods in items_json (steps 42, 60 and 61)


def scope(conn: sqlite3.Connection, user_id: int, alias: str = "") -> tuple[str, tuple[int, ...], int | None]:
    """``(condition, params, household_id)``: the rows of ``pantry_items``, ``batches``, ``preps`` or ``cooks`` the person may see and change.

    In a household, the household's rows. Otherwise the person's own rows that are in no household."""
    col = f"{alias}." if alias else ""
    hid = household_of(conn, user_id)
    if hid is not None:
        return f"{col}household_id = ?", (hid,), hid
    return f"{col}user_id = ? AND {col}household_id IS NULL", (int(user_id),), None


def shared_food_ids(conn: sqlite3.Connection, household_id: int) -> set[int]:
    """Every food a row of the household's pantry, batches, preps, pots or meal plan names."""
    ids = {int(r[0]) for r in conn.execute(
        "SELECT DISTINCT food_id FROM pantry_items WHERE household_id = ? AND food_id IS NOT NULL", (household_id,))}
    if table_exists(conn, "household_plan"):
        ids.update(int(r[0]) for r in conn.execute(
            "SELECT DISTINCT food_id FROM household_plan WHERE household_id = ? AND food_id IS NOT NULL", (household_id,)))
        for (raw,) in conn.execute("""SELECT items_json FROM meal_templates WHERE id IN (
                                          SELECT meal_id FROM household_plan WHERE household_id = ? AND meal_id IS NOT NULL)""", (household_id,)):
            ids.update(_item_food_ids(raw))  # a planned meal: each person logs their own share of its foods
    for table in _COOKED:
        if table_exists(conn, table):
            for (raw,) in conn.execute(f"SELECT items_json FROM {table} WHERE household_id = ?", (household_id,)):
                ids.update(_item_food_ids(raw))
    return ids


def _item_food_ids(raw: str) -> set[int]:
    try:
        items = json.loads(raw)
    except (ValueError, RecursionError):
        return set()
    return {int(i["food_id"]) for i in items if isinstance(i, dict) and isinstance(i.get("food_id"), int)} if isinstance(items, list) else set()


def food_for(conn: sqlite3.Connection, user_id: int, food_id: int) -> sqlite3.Row | None:
    """The food if the person may use it: their own access, or a row of their household names it. Else None."""
    from .foods import fetch_food, fetch_user_food  # foods is large; imported here to keep this module light

    row = fetch_user_food(conn, user_id, food_id)
    if row is not None:
        return row
    hid = household_of(conn, user_id)
    if hid is not None and int(food_id) in shared_food_ids(conn, hid):
        return fetch_food(conn, food_id)
    return None


def food_or_404(conn: sqlite3.Connection, user_id: int, food_id: int) -> sqlite3.Row:
    row = food_for(conn, user_id, food_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"food {food_id} not found")
    return row


# --------------------------------------------------------------------------- #
# Leaving: the rows pass to someone who stays
# --------------------------------------------------------------------------- #


def _copy_food(conn: sqlite3.Connection, food_id: int, to_user: int) -> int:
    """A copy of a custom food for ``to_user``, hidden from their food list (it stays readable by id)."""
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(foods)") if r["name"] not in ("id", "client_id")]
    now = utcnow()
    values = {c: None for c in cols}
    row = conn.execute("SELECT * FROM foods WHERE id = ?", (food_id,)).fetchone()
    for c in cols:
        values[c] = row[c]
    values.update(owner_user_id=to_user, hidden=1, created_at=now, updated_at=now)
    cur = conn.execute(f"INSERT INTO foods ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", [values[c] for c in cols])
    return int(cur.lastrowid)


def _hand_over(conn: sqlite3.Connection, household_id: int, from_user: int, to_user: int) -> None:
    """Give ``from_user``'s rows in the household to ``to_user``, with copies of the custom foods they name."""
    mine = {int(r[0]) for r in conn.execute(
        "SELECT id FROM foods WHERE owner_user_id = ? AND source = 'custom'", (from_user,))}
    copies: dict[int, int] = {}
    for food_id in sorted(shared_food_ids(conn, household_id) & mine):
        copies[food_id] = _copy_food(conn, food_id, to_user)
    for old, new in copies.items():
        conn.execute("UPDATE pantry_items SET food_id = ? WHERE household_id = ? AND food_id = ?", (new, household_id, old))
        if table_exists(conn, "household_plan"):
            conn.execute("UPDATE household_plan SET food_id = ? WHERE household_id = ? AND food_id = ?", (new, household_id, old))
    if table_exists(conn, "household_plan"):  # a saved meal stays its maker's own: the planned row keeps its name, not the link
        conn.execute("""UPDATE household_plan SET meal_id = NULL WHERE household_id = ?
                        AND meal_id IN (SELECT id FROM meal_templates WHERE user_id = ?)""", (household_id, from_user))
    for table in _COOKED:
        if not table_exists(conn, table):
            continue
        for row in conn.execute(f"SELECT id, items_json FROM {table} WHERE household_id = ?", (household_id,)).fetchall():
            try:
                items = json.loads(row["items_json"])
            except (ValueError, RecursionError):
                continue
            changed = False
            for item in items if isinstance(items, list) else []:
                if isinstance(item, dict) and item.get("food_id") in copies:
                    item["food_id"] = copies[item["food_id"]]
                    changed = True
            if changed:
                conn.execute(f"UPDATE {table} SET items_json = ? WHERE id = ?", (json.dumps(items, separators=(",", ":")), row["id"]))
        conn.execute(f"UPDATE {table} SET user_id = ?, meal_id = NULL WHERE household_id = ? AND user_id = ?",
                     (to_user, household_id, from_user))
    conn.execute("""UPDATE pantry_items SET user_id = ?, link_app = NULL, link_id = NULL, link_unit = NULL
                    WHERE household_id = ? AND user_id = ?""", (to_user, household_id, from_user))
    if table_exists(conn, "shopping_lists"):  # Household lists stay with the household (design note 53 §2)
        conn.execute("UPDATE shopping_lists SET user_id = ? WHERE household_id = ? AND user_id = ?", (to_user, household_id, from_user))


def release(conn: sqlite3.Connection, user_id: int, *, to_user: int | None = None) -> None:
    """Take the person out of their household (the caller commits). Their shared rows pass to ``to_user``, else to an owner
    who stays, else to the person who joined first (who then becomes an owner). The last person out keeps the rows as their own."""
    row = membership(conn, user_id)
    if row is None:
        return
    hid, uid = int(row["household_id"]), int(user_id)
    from .meal_offers import forget  # it imports this module

    forget(conn, uid)
    others = conn.execute("""SELECT user_id, role FROM household_members WHERE household_id = ? AND user_id != ?
                             ORDER BY role = 'owner' DESC, joined_at, user_id""", (hid, uid)).fetchall()
    if not others:
        conn.execute("UPDATE pantry_items SET household_id = NULL, home_id = NULL WHERE household_id = ?"
                     if table_exists(conn, "homes") else "UPDATE pantry_items SET household_id = NULL WHERE household_id = ?", (hid,))
        for table in _COOKED:
            if table_exists(conn, table):
                conn.execute(f"UPDATE {table} SET household_id = NULL WHERE household_id = ?", (hid,))
        if table_exists(conn, "shopping_lists"):  # the last person out keeps the lists as Just me
            conn.execute("UPDATE shopping_lists SET household_id = NULL, user_id = ? WHERE household_id = ?", (uid, hid))
        conn.execute("DELETE FROM households WHERE id = ?", (hid,))
        return
    heir = int(to_user) if to_user is not None else int(others[0]["user_id"])
    _hand_over(conn, hid, uid, heir)
    conn.execute("DELETE FROM household_members WHERE household_id = ? AND user_id = ?", (hid, uid))
    conn.execute("DELETE FROM household_invites WHERE household_id = ? AND created_by = ?", (hid, uid))
    if not conn.execute("SELECT 1 FROM household_members WHERE household_id = ? AND role = 'owner'", (hid,)).fetchone():
        conn.execute("UPDATE household_members SET role = 'owner' WHERE household_id = ? AND user_id = ?", (hid, heir))


# --------------------------------------------------------------------------- #
# Models and views
# --------------------------------------------------------------------------- #


class NameIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=NAME_MAX)


class CreateIn(NameIn):
    move_mine: StrictBool = False


class JoinIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=40)
    move_mine: StrictBool = False


class RoleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["owner", "member"]


class Member(BaseModel):
    user_id: int
    name: str
    role: str
    joined_at: str
    you: bool


class Invite(BaseModel):
    id: int
    created_at: str
    expires_at: str


class Household(BaseModel):
    id: int
    name: str
    role: str
    members: list[Member]
    invites: list[Invite]
    pantry: int
    batches: int


class Mine(BaseModel):
    pantry: int
    batches: int


class HouseholdState(BaseModel):
    household: Household | None
    mine: Mine


class NewInvite(BaseModel):
    id: int
    code: str
    expires_at: str


def _available(request: Request) -> None:
    if auth_context(request).settings.auth_mode == "none":
        raise HTTPException(status_code=404, detail="Not Found")


def _count(conn: sqlite3.Connection, table: str, where: str, params: tuple[Any, ...]) -> int:
    if not table_exists(conn, table):
        return 0
    return int(conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}", params).fetchone()[0])


def state(conn: sqlite3.Connection, user_id: int) -> dict[str, Any]:
    uid = int(user_id)
    mine = {"pantry": _count(conn, "pantry_items", "user_id = ? AND household_id IS NULL", (uid,)),
            "batches": _count(conn, "batches", "user_id = ? AND household_id IS NULL", (uid,))}
    row = membership(conn, uid)
    if row is None:
        return {"household": None, "mine": mine}
    hid = int(row["household_id"])
    members = [{"user_id": int(m["user_id"]), "name": m["display_name"] or m["username"], "role": m["role"],
                "joined_at": m["joined_at"], "you": int(m["user_id"]) == uid}
               for m in conn.execute("""SELECT m.user_id, m.role, m.joined_at, u.username, u.display_name
                                        FROM household_members m JOIN users u ON u.id = m.user_id
                                        WHERE m.household_id = ? ORDER BY m.joined_at, m.user_id""", (hid,))]
    invites = []
    if row["role"] == "owner":
        invites = [{"id": int(i["id"]), "created_at": i["created_at"], "expires_at": i["expires_at"]}
                   for i in conn.execute("""SELECT id, created_at, expires_at FROM household_invites
                                            WHERE household_id = ? AND expires_at > ? ORDER BY created_at, id""",
                                         (hid, clock.now_iso()))]
    return {"household": {"id": hid, "name": row["name"], "role": row["role"], "members": members, "invites": invites,
                          "pantry": _count(conn, "pantry_items", "household_id = ?", (hid,)),
                          "batches": _count(conn, "batches", "household_id = ?", (hid,))},
            "mine": mine}


def _owner(conn: sqlite3.Connection, user_id: int) -> int:
    row = membership(conn, user_id)
    if row is None:
        raise ApiProblem(404, NOT_IN_ONE)
    if row["role"] != "owner":
        raise ApiProblem(403, OWNERS_ONLY)
    return int(row["household_id"])


def _move_mine(conn: sqlite3.Connection, user_id: int, household_id: int) -> None:
    """Move the person's own pantry items, batches, preps and pots into the household, if they fit."""
    from .batches import MAX_BATCHES
    from .cooks import MAX_COOKS
    from .preps import MAX_PREPS
    from .pantry import MAX_ITEMS

    for table, most, label in (("pantry_items", MAX_ITEMS, "pantry items"), ("batches", MAX_BATCHES, "batches"),
                               ("preps", MAX_PREPS, "preps"), ("cooks", MAX_COOKS, "pots")):
        if not table_exists(conn, table):
            continue
        have = _count(conn, table, "household_id = ?", (household_id,))
        moving = _count(conn, table, "user_id = ? AND household_id IS NULL", (user_id,))
        if have + moving > most:
            raise ApiProblem(409, f"Together that is more than {most} {label}. Remove some first, or join without moving yours.",
                             reason="household_full")
        conn.execute(f"UPDATE {table} SET household_id = ? WHERE user_id = ? AND household_id IS NULL", (household_id, user_id))


def _code_hash(raw: str) -> bytes:
    return hashlib.sha256(_CODE.sub("", raw.upper()).encode("ascii")).digest()


def _new_code() -> str:
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LEN))
    return "-".join(raw[i:i + 4] for i in range(0, CODE_LEN, 4))


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #


@router.get("", response_model=HouseholdState)
def get_household(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    return state(conn, user.id)


@router.post("", response_model=HouseholdState, status_code=201)
def create_household(body: CreateIn, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    begin_immediate(conn)
    if membership(conn, user.id) is not None:
        conn.rollback()
        raise ApiProblem(409, ALREADY)
    now = utcnow()
    hid = int(conn.execute("INSERT INTO households (name, created_at, updated_at) VALUES (?, ?, ?)", (body.name, now, now)).lastrowid)
    conn.execute("INSERT INTO household_members (household_id, user_id, role, joined_at) VALUES (?, ?, 'owner', ?)", (hid, user.id, now))
    if body.move_mine:
        _move_mine(conn, user.id, hid)
    audit(conn, user.id, "household.created", "household", hid, ip=request_ip(request), moved=body.move_mine)
    conn.commit()
    return state(conn, user.id)


@router.put("", response_model=HouseholdState)
def rename_household(body: NameIn, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    hid = _owner(conn, user.id)
    conn.execute("UPDATE households SET name = ?, updated_at = ? WHERE id = ?", (body.name, utcnow(), hid))
    conn.commit()
    return state(conn, user.id)


@router.post("/invites", response_model=NewInvite, status_code=201)
def create_invite(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    hid = _owner(conn, user.id)
    ctx = auth_context(request)
    ctx.limits.take("household_invite", f"user:{user.id}")
    now = clock.now()
    conn.execute("DELETE FROM household_invites WHERE household_id = ? AND expires_at <= ?", (hid, clock.iso(now)))
    if _count(conn, "household_invites", "household_id = ?", (hid,)) >= MAX_OPEN_INVITES:
        raise ApiProblem(409, f"There are already {MAX_OPEN_INVITES} codes waiting. Cancel one first.", reason="invites_full")
    code = _new_code()
    expires = clock.iso(now + timedelta(hours=INVITE_HOURS))
    invite_id = int(conn.execute(
        "INSERT INTO household_invites (household_id, created_by, code_hash, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
        (hid, user.id, _code_hash(code), clock.iso(now), expires)).lastrowid)
    audit(conn, user.id, "household.invite_created", "household", hid, ip=request_ip(request))
    conn.commit()
    return {"id": invite_id, "code": code, "expires_at": expires}


@router.delete("/invites/{invite_id}", status_code=204, response_class=Response)
def cancel_invite(invite_id: int, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _available(request)
    hid = _owner(conn, user.id)
    cur = conn.execute("DELETE FROM household_invites WHERE id = ? AND household_id = ?", (invite_id, hid))
    if not cur.rowcount:
        conn.rollback()
        raise ApiProblem(404, "That code was not found.")
    audit(conn, user.id, "household.invite_cancelled", "household", hid, ip=request_ip(request))
    conn.commit()
    return Response(status_code=204)


@router.post("/join", response_model=HouseholdState, status_code=201)
def join_household(body: JoinIn, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    ctx = auth_context(request)
    ctx.limits.take("household_join", f"user:{user.id}")
    ctx.limits.take("household_join", f"ip:{request_ip(request)}")
    begin_immediate(conn)
    if membership(conn, user.id) is not None:
        conn.rollback()
        raise ApiProblem(409, ALREADY)
    digest = _code_hash(body.code)
    row = conn.execute(
        """SELECT i.id, i.household_id, i.code_hash, u.is_test_account AS maker_test FROM household_invites i
           JOIN users u ON u.id = i.created_by WHERE i.code_hash = ? AND i.expires_at > ?""", (digest, clock.now_iso())).fetchone()
    # A test account and a real one never share (as in the Care team): the same answer as a wrong code.
    if row is None or not hmac.compare_digest(bytes(row["code_hash"]), digest) or bool(row["maker_test"]) != bool(user.is_test_account):
        conn.rollback()
        raise ApiProblem(404, BAD_CODE)
    hid = int(row["household_id"])
    if _count(conn, "household_members", "household_id = ?", (hid,)) >= MAX_MEMBERS:
        conn.rollback()
        raise ApiProblem(409, FULL, reason="household_full")
    conn.execute("DELETE FROM household_invites WHERE id = ?", (row["id"],))
    conn.execute("INSERT INTO household_members (household_id, user_id, role, joined_at) VALUES (?, ?, 'member', ?)",
                 (hid, user.id, utcnow()))
    if body.move_mine:
        try:
            _move_mine(conn, user.id, hid)
        except ApiProblem:
            conn.rollback()
            raise
    audit(conn, user.id, "household.joined", "household", hid, ip=request_ip(request), moved=body.move_mine)
    conn.commit()
    return state(conn, user.id)


@router.post("/leave", status_code=204, response_class=Response)
def leave_household(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _available(request)
    begin_immediate(conn)
    row = membership(conn, user.id)
    if row is None:
        conn.rollback()
        raise ApiProblem(404, NOT_IN_ONE)
    hid = int(row["household_id"])
    if row["role"] == "owner":
        owners = _count(conn, "household_members", "household_id = ? AND role = 'owner'", (hid,))
        others = _count(conn, "household_members", "household_id = ? AND user_id != ?", (hid, user.id))
        if owners == 1 and others:
            conn.rollback()
            raise ApiProblem(409, LAST_OWNER, reason="last_owner")
    release(conn, user.id)
    audit(conn, user.id, "household.left", "household", hid, ip=request_ip(request))
    conn.commit()
    return Response(status_code=204)


def _member_or_404(conn: sqlite3.Connection, household_id: int, user_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT user_id, role FROM household_members WHERE household_id = ? AND user_id = ?",
                       (household_id, user_id)).fetchone()
    if row is None:
        raise ApiProblem(404, "That person is not in your household.")
    return row


@router.put("/members/{member_id}", response_model=HouseholdState)
def set_role(member_id: int, body: RoleIn, request: Request, user: CurrentUser,
             conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    begin_immediate(conn)
    try:
        hid = _owner(conn, user.id)
        member = _member_or_404(conn, hid, member_id)
    except ApiProblem:
        conn.rollback()
        raise
    if member["role"] == "owner" and body.role == "member" and \
            _count(conn, "household_members", "household_id = ? AND role = 'owner'", (hid,)) == 1:
        conn.rollback()
        raise ApiProblem(409, "A household needs at least one owner.", reason="last_owner")
    conn.execute("UPDATE household_members SET role = ? WHERE household_id = ? AND user_id = ?", (body.role, hid, member_id))
    audit(conn, user.id, "household.role_changed", "household", hid, ip=request_ip(request), role=body.role)
    conn.commit()
    return state(conn, user.id)


@router.delete("/members/{member_id}", status_code=204, response_class=Response)
def remove_member(member_id: int, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _available(request)
    begin_immediate(conn)
    try:
        hid = _owner(conn, user.id)
        if member_id == user.id:
            raise ApiProblem(409, "To take yourself out, use Leave.")
        _member_or_404(conn, hid, member_id)
    except ApiProblem:
        conn.rollback()
        raise
    release(conn, member_id, to_user=user.id)
    audit(conn, user.id, "household.member_removed", "household", hid, ip=request_ip(request))
    conn.commit()
    return Response(status_code=204)
