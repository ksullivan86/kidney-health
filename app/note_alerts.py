"""``/api/me/notes/alerts``: "you have a new note" by email or notification (design note 37 §11, phases 2b and 2c; schema step 64).

Each person asks for it in Settings → Care team; nobody starts with it. It covers new notes for the person, and new replies to
notes they wrote for someone else. The words are always the same: that there is a new note, and a link to the app. They never hold
a person's name, the note's text, what it is about, or anything about health.

* **Email** needs ``EMAIL_ENABLED`` and the address the person confirmed (design note 34).
* **Notification** needs ``REMINDERS_ENABLED`` and a device with notifications on (design note 35).

:func:`loop` looks every five minutes. That gives a writer a moment to take a note back, and someone who has the app open reads the
note before anything is sent. At most one email and one round of notifications go out a day (:data:`EVERY`). A note that comes in
between is told the next day if it is still unread. When a send fails it is tried again after an hour. The loop only reads the
database unless there is something to send.
"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
from datetime import timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StrictBool

from . import brand, mail, reminders, sharing, webpush
from .audit import audit
from .auth import clock
from .auth.context import auth_context, request_ip
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import connect, get_db

log = logging.getLogger(f"{brand.LOGGER_NAME}.note_alerts")

router = APIRouter(prefix="/api/me/notes/alerts", tags=["me"], dependencies=[Depends(current_user)])

TICK_S = 300
EVERY = timedelta(hours=24)  # at most one a day, for each way
RETRY = timedelta(hours=1)
BODY = "You have a new note."
NO_ADDRESS = "Add and confirm your email in Settings → Account first."
EMAIL_OFF = "Email is off on this server."
PUSH_OFF = "Notifications are off on this server."

Way = Literal["email", "push"]


class EmailAlert(BaseModel):
    on: bool
    available: bool
    reason: Literal["off", "no_address"] | None  # why it is not available: the server has no email, or no confirmed address


class PushAlert(BaseModel):
    on: bool
    available: bool
    devices: int  # devices with notifications on


class NoteAlerts(BaseModel):
    enabled: bool  # false while notes are off, and for test accounts
    email: EmailAlert
    push: PushAlert


class NoteAlertsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: StrictBool | None = None
    push: StrictBool | None = None


def _view(request: Request, conn: sqlite3.Connection, user: Any) -> dict[str, Any]:
    row = conn.execute("SELECT email, push FROM note_alerts WHERE user_id = ?", (user.id,)).fetchone()
    address = conn.execute("SELECT 1 FROM users WHERE id = ? AND email IS NOT NULL AND email_confirmed_at IS NOT NULL",
                           (user.id,)).fetchone() is not None
    reason = "off" if not request.app.state.mailer.enabled else None if address else "no_address"
    return {"enabled": sharing.notes_enabled(conn, request) and not user.is_test_account,
            "email": {"on": bool(row and row["email"]), "available": reason is None, "reason": reason},
            "push": {"on": bool(row and row["push"]), "available": reminders.server_on(request),
                     "devices": len(reminders.devices_of(conn, user.id))}}


@router.get("", response_model=NoteAlerts)
def my_note_alerts(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """How you are told about new notes, and what this server can do. Never the address."""
    return _view(request, conn, user)


@router.put("", response_model=NoteAlerts)
def set_note_alerts(body: NoteAlertsPatch, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Turn either way on or off; only what is sent changes. Turning one on needs it to be available (``409`` with what is
    missing). Turning it off always works. Notes that came before are not told. Audit ``note_alerts.changed``."""
    view = _view(request, conn, user)
    if not view["enabled"]:
        raise HTTPException(status_code=404, detail="Not Found")
    if body.email and not view["email"]["available"]:
        raise ApiProblem(409, NO_ADDRESS if view["email"]["reason"] == "no_address" else EMAIL_OFF)
    if body.push and not view["push"]["available"]:
        raise ApiProblem(409, PUSH_OFF)
    if body.push and not view["push"]["devices"]:
        raise ApiProblem(409, reminders.NO_DEVICES)
    wanted = {"email": body.email, "push": body.push}
    changed: dict[Way, bool] = {way: on for way, on in wanted.items() if on is not None and on != view[way]["on"]}  # type: ignore[misc]
    if changed:
        conn.execute("INSERT OR IGNORE INTO note_alerts (user_id) VALUES (?)", (user.id,))
        now = clock.now_iso()
        for way, on in changed.items():  # *_next_at stays, so off and on again is not a second one today
            conn.execute(f"UPDATE note_alerts SET {way} = ?, {way}_seen_at = ? WHERE user_id = ?", (int(on), now, user.id))
        audit(conn, user.id, "note_alerts.changed", "user", user.id, ip=request_ip(request), **changed)
        conn.commit()
    return _view(request, conn, user)


# --------------------------------------------------------------------------- #
# Sending
# --------------------------------------------------------------------------- #

# What each way needs of the person: a confirmed address, or a device.
_CAN: dict[Way, str] = {
    "email": "u.email IS NOT NULL AND u.email_confirmed_at IS NOT NULL",
    "push": "EXISTS (SELECT 1 FROM push_subscriptions p WHERE p.user_id = u.id)",
}


def _due(conn: sqlite3.Connection, way: Way, now: str) -> list[sqlite3.Row]:
    """The people to tell now: ``for_me`` when a note for them is new and unread, else it is a reply to a note they wrote, which
    they can still read."""
    new = f"x.read_at IS NULL AND x.created_at >= COALESCE(a.{way}_seen_at, '') AND x.created_at < :now"
    for_me = f"EXISTS (SELECT 1 FROM care_notes x WHERE x.owner_user_id = a.user_id AND x.reply_to IS NULL AND {new})"
    reply = f"""EXISTS (SELECT 1 FROM care_notes n JOIN care_notes x ON x.reply_to = n.id
        JOIN shares s ON s.owner_user_id = n.owner_user_id AND s.grantee_user_id = n.author_user_id
        JOIN users o ON o.id = n.owner_user_id
        WHERE n.author_user_id = a.user_id AND n.reply_to IS NULL AND {new} AND o.status = 'active' AND s.may_note = 1
        AND s.accepted_at IS NOT NULL AND s.ended_at IS NULL AND (s.ends_at IS NULL OR s.ends_at > :now))"""
    return conn.execute(
        f"SELECT * FROM (SELECT a.user_id, a.{way}_seen_at AS seen_at, u.email AS address, {for_me} AS for_me, {reply} AS reply "
        f"FROM note_alerts a JOIN users u ON u.id = a.user_id WHERE a.{way} = 1 AND u.status = 'active' "
        f"AND COALESCE(u.is_test_account, 0) = 0 AND {_CAN[way]} AND (a.{way}_next_at IS NULL OR a.{way}_next_at <= :now)) "
        "WHERE for_me OR reply ORDER BY user_id", {"now": now}).fetchall()


def run_due(conn: sqlite3.Connection, push: webpush.Sender, mailer: mail.Mailer, store: Any, settings: Any) -> int:
    """Tell everyone who is due. Returns how many emails and rounds of notifications went out."""
    ways: list[Way] = []
    if mailer.enabled:
        ways.append("email")
    if settings.reminders.enabled and push.vapid is not None:
        ways.append("push")
    if not ways or not sharing.notes_on(conn, settings, store):
        return 0
    title = reminders.title_of(conn, store)  # never the default name, which says "Kidney"
    place = "your food log" if title == reminders.DEFAULT_TITLE else title
    base = (settings.public_url or "").rstrip("/")
    sent = 0
    for way in ways:
        moment = clock.now()
        now = clock.iso(moment)
        for row in _due(conn, way, now):
            uid = int(row["user_id"])
            # Claim it first: at most one a day, even after a crash while sending.
            conn.execute(f"UPDATE note_alerts SET {way}_next_at = ?, {way}_seen_at = ? WHERE user_id = ?",
                         (clock.iso(moment + EVERY), now, uid))
            conn.commit()
            link = f"{base}/#{'notes' if row['for_me'] else 'today'}"  # a reply to a note you wrote shows on Today
            if way == "email":
                try:
                    mailer.send(mail.note_letter(row["address"], place, link if base else None))
                    ok = True
                except mail.MailFailed:
                    ok = False
            else:
                ok = reminders.deliver(conn, push, uid, reminders.devices_of(conn, uid), webpush.message(title, BODY, link)).sent > 0
            if ok:
                sent += 1
                continue
            conn.execute(f"UPDATE note_alerts SET {way}_next_at = ?, {way}_seen_at = ? WHERE user_id = ?",
                         (clock.iso(moment + RETRY), row["seen_at"], uid))
            conn.commit()
    return sent


def _tick(app: Any) -> None:
    state = app.state
    conn = connect(state.settings.db_path)
    try:
        run_due(conn, state.webpush, state.mailer, state.settings_store, state.settings)
    finally:
        conn.close()


async def loop(app: Any) -> None:
    """Every five minutes, in a worker thread. Started only when the server has email or notifications."""
    from starlette.concurrency import run_in_threadpool

    while True:
        await asyncio.sleep(TICK_S)
        try:
            await run_in_threadpool(_tick, app)
        except Exception:
            log.exception("note alerts: the loop failed")
