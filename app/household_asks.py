"""Inviting someone into a household by user name, and their answer (design note 68; schema step 74).

For anyone in a household:

* ``GET /api/household/people`` → ``{"listed", "people": [{"username", "name"}]}``: who on this server could be invited. ``listed`` is
  false, with nobody named, while the admin has the list off or anyone may register (:func:`listed`).
* ``POST /api/household/asks`` ``{"username"}`` → the invite (201). It lapses after :data:`ASK_DAYS` days. Asking the same person again
  starts it over.
* ``DELETE /api/household/asks/{id}`` → 204.

For the person who was asked:

* ``GET /api/household/asks/mine`` → ``{"asks": [{"id", "household", "from_name", "people", "expires_at"}], "current", "mine"}``. ``current``
  is the household they are in now, with how many people it has; ``mine`` counts the pantry items and batches they could bring.
* ``POST /api/household/asks/{id}/accept`` ``{"move_mine", "leave_current"}`` → the household (201). Someone who is in another household
  has to say that they leave it (``leave_current``), else 409.
* ``POST /api/household/asks/{id}/decline`` → 204.

Nothing changes for anyone until the person accepts. An invite is found only by the id of the person it was sent to, so anyone else's
is 404. It ends when the one who sent it leaves the household.

**Who may see whom.** The list has a name and a user name, and nothing about health or about who is in which household. It is for
people in a household only. With the list off, an invite to a name nobody has looks the same as any other, as for the Care team.

**Being told** (:func:`tell`): a notification on each browser where the person has notifications on, and an email to their confirmed address,
where the server can send them. Neither names anyone. At most one a day for each household. The invite waits in the app either way.
The iPhone app looks for invites itself (``ios/KidneyHealth/Phone/InviteCheck.swift``).

Every route answers 404 when the server has no accounts (``AUTH_MODE=none``).
"""
from __future__ import annotations

import logging
import sqlite3
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from . import brand, mail, reminders, webpush
from .audit import audit
from .auth import clock
from .auth.accounts import begin_immediate
from .auth.context import auth_context, request_ip
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .auth.models import normalize_username
from .auth.ratelimit import register_limit
from .db import connect, get_db
from .household import ALREADY, FULL, MAX_OPEN_INVITES, Ask, HouseholdState, Mine, _available, _count, add_member, is_full, member_of
from .household import membership, move_mine, release, state

log = logging.getLogger(f"{brand.LOGGER_NAME}.household")

router = APIRouter(prefix="/api/household", tags=["household"], dependencies=[Depends(current_user)])

LIST_SETTING = "household.people_list"
ASK_DAYS = 7
ALERT_LIMIT = "household_ask_alert"
register_limit("household_ask", 20, 3600, "Too many household invites. Try again in an hour.")
register_limit(ALERT_LIMIT, 1, 86400)  # a day, for one person and one household

GONE = "That invite is no longer waiting. Ask for a new one."
NOBODY = "Nobody on this server has that user name."
YOURSELF = "You are already in your household."
IN_IT = "They are already in your household."
ALERT_BODY = "You are invited to join a household. Open the app to answer."


class PersonOut(BaseModel):
    username: str
    name: str


class PeopleOut(BaseModel):
    listed: bool = Field(description="False while this server does not show who has an account: type the user name instead.")
    people: list[PersonOut]


class AskIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=255)


class Current(BaseModel):
    name: str
    people: int


class MyAsk(BaseModel):
    id: int
    household: str
    from_name: str
    people: int = Field(description="How many are in it now.")
    expires_at: str


class MyAsks(BaseModel):
    asks: list[MyAsk]
    current: Current | None
    mine: Mine


class AcceptIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    move_mine: StrictBool = False
    leave_current: StrictBool = False


def listed(conn: sqlite3.Connection, request: Request) -> bool:
    """People may see who has an account here: the admin's switch, and never while anyone who finds the page may register."""
    store = auth_context(request).store
    return bool(store.get(conn, LIST_SETTING)) and store.get(conn, "registration.mode") != "open"


# --------------------------------------------------------------------------- #
# For the household
# --------------------------------------------------------------------------- #


@router.get("/people", response_model=PeopleOut)
def list_people(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    hid = member_of(conn, user.id)
    if not listed(conn, request):
        return {"listed": False, "people": []}
    # A test account and a real one never share (as in the Care team), so neither sees the other.
    rows = conn.execute(
        """SELECT username, COALESCE(NULLIF(TRIM(display_name), ''), username) AS name FROM users
           WHERE status = 'active' AND is_test_account = ? AND id NOT IN (SELECT user_id FROM household_members WHERE household_id = ?)
           ORDER BY name COLLATE NOCASE, id LIMIT 500""", (int(bool(user.is_test_account)), hid)).fetchall()
    return {"listed": True, "people": [dict(r) for r in rows]}


@router.post("/asks", response_model=Ask, status_code=201)
def ask_someone(body: AskIn, request: Request, background: BackgroundTasks, user: CurrentUser,
                conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    ctx = auth_context(request)
    hid = member_of(conn, user.id)
    ctx.limits.take("household_ask", f"user:{user.id}")
    name = normalize_username(body.username)
    begin_immediate(conn)
    try:
        person = conn.execute("SELECT id FROM users WHERE username_norm = ? AND status = 'active' AND is_test_account = ?",
                              (name, int(bool(user.is_test_account)))).fetchone()
        if person is not None and int(person["id"]) == user.id:
            raise ApiProblem(409, YOURSELF)
        if person is not None and conn.execute("SELECT 1 FROM household_members WHERE household_id = ? AND user_id = ?",
                                               (hid, int(person["id"]))).fetchone():
            raise ApiProblem(409, IN_IT)
        if not name or (person is None and listed(conn, request)):
            raise ApiProblem(404, NOBODY)
        now = clock.now()
        conn.execute("DELETE FROM household_asks WHERE expires_at <= ? OR (household_id = ? AND username = ?)", (clock.iso(now), hid, name))
        if _count(conn, "household_asks", "household_id = ? AND declined_at IS NULL", (hid,)) >= MAX_OPEN_INVITES:
            raise ApiProblem(409, f"There are already {MAX_OPEN_INVITES} invites waiting. Cancel one first.", reason="invites_full")
    except ApiProblem:
        conn.rollback()
        raise
    ask_id = int(conn.execute(
        """INSERT INTO household_asks (household_id, created_by, invitee_user_id, username, created_at, expires_at)
           VALUES (?, ?, ?, ?, ?, ?)""", (hid, user.id, person["id"] if person is not None else None, name, clock.iso(now),
                                          clock.iso(now + timedelta(days=ASK_DAYS)))).lastrowid)
    audit(conn, user.id, "household.asked", "household", hid, ip=request_ip(request))  # never the name that was typed
    conn.commit()
    if person is not None and not user.is_test_account and not ctx.limits.window(ALERT_LIMIT).hit(f"{int(person['id'])}:{hid}"):
        background.add_task(tell, request.app, int(person["id"]))  # after the answer, so its time says nothing
    return {"id": ask_id, "username": name, "created_at": clock.iso(now), "expires_at": clock.iso(now + timedelta(days=ASK_DAYS)),
            "declined": False}


@router.delete("/asks/{ask_id}", status_code=204, response_class=Response)
def cancel_ask(ask_id: int, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _available(request)
    hid = member_of(conn, user.id)
    try:
        gone = conn.execute("DELETE FROM household_asks WHERE id = ? AND household_id = ?", (ask_id, hid)).rowcount
    except OverflowError:  # an id beyond SQLite's 64-bit INTEGER: no such row
        gone = 0
    if not gone:
        conn.rollback()
        raise ApiProblem(404, GONE)
    audit(conn, user.id, "household.ask_cancelled", "household", hid, ip=request_ip(request))
    conn.commit()
    return Response(status_code=204)


# --------------------------------------------------------------------------- #
# For the person who was asked
# --------------------------------------------------------------------------- #

_WAITING = """SELECT a.id, a.household_id, a.expires_at, h.name AS household, COALESCE(NULLIF(TRIM(u.display_name), ''), u.username) AS from_name,
                     (SELECT COUNT(*) FROM household_members m WHERE m.household_id = a.household_id) AS people
              FROM household_asks a JOIN households h ON h.id = a.household_id JOIN users u ON u.id = a.created_by
              WHERE a.invitee_user_id = ? AND a.declined_at IS NULL AND a.expires_at > ? AND u.status = 'active'"""


def _mine_or_404(conn: sqlite3.Connection, user_id: int, ask_id: int) -> sqlite3.Row:
    try:
        row = conn.execute(f"{_WAITING} AND a.id = ?", (user_id, clock.now_iso(), ask_id)).fetchone()
    except OverflowError:
        row = None
    if row is None:
        raise ApiProblem(404, GONE)
    return row


@router.get("/asks/mine", response_model=MyAsks)
def my_asks(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    asks = [{k: r[k] for k in ("id", "household", "from_name", "people", "expires_at")}
            for r in conn.execute(f"{_WAITING} ORDER BY a.created_at, a.id", (user.id, clock.now_iso()))]
    here = membership(conn, user.id)
    current = None if here is None else {
        "name": here["name"], "people": _count(conn, "household_members", "household_id = ?", (int(here["household_id"]),))}
    return {"asks": asks, "current": current, "mine": state(conn, user.id)["mine"]}


@router.post("/asks/{ask_id}/accept", response_model=HouseholdState, status_code=201)
def accept(ask_id: int, body: AcceptIn, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _available(request)
    begin_immediate(conn)
    try:
        ask = _mine_or_404(conn, user.id, ask_id)
        hid = int(ask["household_id"])
        here = membership(conn, user.id)
        if here is not None:
            if int(here["household_id"]) != hid and not body.leave_current:
                raise ApiProblem(409, ALREADY, reason="in_a_household")
            if int(here["household_id"]) != hid:
                release(conn, user.id)
                audit(conn, user.id, "household.left", "household", int(here["household_id"]), ip=request_ip(request))
                here = None
        if here is None:
            if is_full(conn, hid):
                raise ApiProblem(409, FULL, reason="household_full")
            add_member(conn, hid, user.id)
            if body.move_mine:
                move_mine(conn, user.id, hid)
            audit(conn, user.id, "household.joined", "household", hid, ip=request_ip(request), moved=body.move_mine)
        conn.execute("DELETE FROM household_asks WHERE household_id = ? AND invitee_user_id = ?", (hid, user.id))
    except ApiProblem:
        conn.rollback()
        raise
    conn.commit()
    return state(conn, user.id)


@router.post("/asks/{ask_id}/decline", status_code=204, response_class=Response)
def decline(ask_id: int, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _available(request)
    ask = _mine_or_404(conn, user.id, ask_id)
    conn.execute("UPDATE household_asks SET declined_at = ? WHERE id = ? AND invitee_user_id = ?", (clock.now_iso(), ask_id, user.id))
    audit(conn, user.id, "household.ask_declined", "household", int(ask["household_id"]), ip=request_ip(request))
    conn.commit()
    return Response(status_code=204)


# --------------------------------------------------------------------------- #
# Being told
# --------------------------------------------------------------------------- #


def tell(app: Any, user_id: int) -> None:
    """A notification and an email that there is an invite, where the server and the person have them. The words name nobody."""
    st = app.state
    conn = connect(st.settings.db_path)
    try:
        title = reminders.title_of(conn, st.settings_store)  # never the default name, which says "Kidney"
        base = (st.settings.public_url or "").rstrip("/")
        link = f"{base}/#today"
        if st.settings.reminders.enabled and st.webpush.vapid is not None:
            reminders.deliver(conn, st.webpush, user_id, reminders.devices_of(conn, user_id), webpush.message(title, ALERT_BODY, link))
        row = conn.execute("SELECT email FROM users WHERE id = ? AND status = 'active' AND email IS NOT NULL AND email_confirmed_at IS NOT NULL",
                           (user_id,)).fetchone()
        if st.mailer.enabled and row is not None:
            place = "your food log" if title == reminders.DEFAULT_TITLE else title
            st.mailer.send(mail.household_letter(row["email"], place, link if base else None))
    except mail.MailFailed:
        pass  # the mailer logged it; the invite waits in the app
    except Exception:
        log.exception("household invite: telling the person failed")
    finally:
        conn.close()
