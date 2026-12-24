"""Notes from the Care team and the person's replies (design note 37 phases 1 and 2a; ARCHITECTURE.md "Notes from the Care team";
schema steps 36 and 64).

Someone on a person's Care team whose share has ``may_note`` on (the **Clinician** preset, or any mix with that switch) writes a
short note for the person. The person reads it in their own app, can delete it, and sees every note written, edited or withdrawn
in their activity. A note is plain text, never an order: it changes no data. Only the person and the author ever see it.

* ``/api/shared/{share_id}/notes``: the author's routes. Each goes through :func:`app.sharing.care_noter`, the one check: notes on
  for the server, the share is the signed-in person's, active, both accounts active and ``may_note`` on now. A note is then looked
  up ``WHERE id = ? AND owner_user_id = <the share's owner> AND author_user_id = <the signed-in person>``; anything else is the
  same ``404``. The author may edit or withdraw a note only while it is unread.
* ``/api/me/notes``: the person's list (``200`` with ``enabled: false`` while notes are off, so Today never sees a failed
  request), marking a note read (``If-Match``: the version shown) and deleting one.
* ``/api/me/notes/{note_id}/replies``: the person answers a note they have read, while its author can still read the answer
  (:data:`_REACHES`). A reply is a row of the same table with ``reply_to`` set, whose author is its owner. It has a note's checks
  and limits. Only the note's author sees it, under the note, and marks it read. Every query for notes says ``reply_to IS NULL``.

"You have a new note" by email or notification is :mod:`app.note_alerts`.

The text check refuses a note about lows (``hypo.mentions_low``) and a short list of dosing words; nothing else (design note 37
§7 and §12 decision 6). Writes run under ``BEGIN IMMEDIATE`` so a read and an edit at the same moment cannot both win, and the
daily count cannot be passed by sending many at once. Nothing in ``app/ai``, ``app/mcp`` or ``app/guidance`` reads this table.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import date as _date
from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import sharing
from .ai import guard
from .audit import audit
from .auth import clock
from .auth.accounts import begin_immediate
from .auth.context import request_ip
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .auth.models import User
from .db import get_db
from .guidance import hypo
from .models import MAX_SQLITE_INT, validate_date

MAX_BODY = 1000  # characters (design note 37 §12 decision 12)
MAX_PER_DAY = 10  # notes one author writes for one person in 24 hours
MAX_KEPT = 500  # notes kept for one person
MAX_PAGE = 50  # notes in one page of the person's list
MAX_DAYS_BACK = 365  # a note may be about a day up to a year back

# Dosing words a note may not use (design note 37 §7). Narrower than the AI text check (messages.BANNED_PATTERN): a dietitian
# needs "lab results", "supplements" and the like.
DOSING_PATTERN = re.compile(r"\b(insulin|bolus|basal|units?|doses?|dosing|corrections?|ratios?|pumps?)\b", re.IGNORECASE)

NOTE_REFUSED = "Notes cannot be about lows, insulin or doses. Talk to {} directly about those."
EMPTY = "Write the note first."
TOO_LONG = f"A note can be at most {MAX_BODY:,} characters."
TOO_MANY_TODAY = f"You have written {MAX_PER_DAY} notes for {{}} in the last 24 hours, the most allowed. Try again tomorrow."
TOO_MANY_KEPT = f"{{}} has {MAX_KEPT} notes. Ask them to delete old ones."
ALREADY_READ = "{} has read this note. Write a new one instead."
AREA_NOT_SHARED = "{} does not share that with you. Choose something they share, or nothing."
BAD_DAY = "Choose a day in the last year, not in the future."
NO_NOTE = "That note is not here any more."
CHANGED = "This note was changed since you opened it."
SEND_VERSION = "Send the note's version in If-Match."
REPLY_REFUSED = "Replies cannot be about lows, insulin or doses. Talk to {} directly about those."
REPLY_LOW = REPLY_REFUSED + " If you are low now, treat it first."
REPLY_EMPTY = "Write the reply first."
REPLY_TOO_LONG = f"A reply can be at most {MAX_BODY:,} characters."
REPLIES_TODAY = f"You have sent {MAX_PER_DAY} replies to {{}} in the last 24 hours, the most allowed. Try again tomorrow."
REPLIES_KEPT = f"You have {MAX_KEPT} notes and replies. Delete old ones first."
REPLY_READ = "{} has read this reply. Write a new one instead."
READ_FIRST = "Read the note first."
NOT_REACHED = "{} can no longer read your replies here. Talk to them directly."

shared_router = APIRouter(prefix="/api/shared", tags=["shared"], dependencies=[Depends(current_user)])
me_router = APIRouter(prefix="/api/me/notes", tags=["me"], dependencies=[Depends(current_user)])

NoteId = Annotated[int, Path(ge=1, le=MAX_SQLITE_INT)]
Area = Literal["food", "labs", "body", "symptoms", "activity"]
IfMatch = Annotated[str | None, Header(description='The note\'s `version`, quoted: "<version>". When it is not the note\'s '
                                                  "version now the answer is 412 and nothing changes.")]
ANSWERS: dict[int | str, dict[str, Any]] = {
    412: {"description": "If-Match is not the note's version now: it was changed since it was shown. Body: {detail, current}."},
    428: {"description": "If-Match is missing."},
}


# --------------------------------------------------------------------------- #
# Bodies and answers
# --------------------------------------------------------------------------- #


class NoteCreate(BaseModel):
    """``POST /api/shared/{id}/notes``: the text, and what it is about (an area the person shares, a day), both optional."""

    model_config = ConfigDict(extra="forbid")
    body: str = Field(max_length=MAX_BODY * 4)  # checked after trimming (:func:`clean_body`)
    area: Area | None = None
    date: str | None = None

    @field_validator("date")
    @classmethod
    def _date(cls, v: str | None) -> str | None:
        return None if v is None else validate_date(v)


class NoteUpdate(BaseModel):
    """``PUT /api/shared/{id}/notes/{note_id}``: only what is sent changes. ``area`` or ``date`` ``null`` clears it."""

    model_config = ConfigDict(extra="forbid")
    body: str | None = Field(default=None, max_length=MAX_BODY * 4)
    area: Area | None = None
    date: str | None = None

    @field_validator("date")
    @classmethod
    def _date(cls, v: str | None) -> str | None:
        return None if v is None else validate_date(v)


class ReplyBody(BaseModel):
    """``POST`` and ``PUT /api/me/notes/{id}/replies``: the text only."""

    model_config = ConfigDict(extra="forbid")
    body: str = Field(max_length=MAX_BODY * 4)


class Reply(BaseModel):
    id: int
    body: str
    version: int
    created_at: str
    edited_at: str | None
    read_at: str | None  # when the note's author read it


class NoteFrom(BaseModel):
    name: str
    removed: bool  # the author's account was deleted; the person keeps the note


class NoteForMe(BaseModel):
    id: int
    from_: NoteFrom = Field(alias="from")
    area: Area | None
    date: str | None
    body: str
    version: int
    created_at: str
    edited_at: str | None
    read_at: str | None
    can_reply: bool  # the author can still read an answer here
    replies: list[Reply]

    model_config = ConfigDict(populate_by_name=True)


class NewReplies(BaseModel):
    share_id: int
    name: str
    count: int


class NotesForMe(BaseModel):
    enabled: bool
    unread: int
    notes: list[NoteForMe]
    new_replies: list[NewReplies]  # unread answers to notes you wrote, for each person


class SentNote(BaseModel):
    id: int
    area: Area | None
    date: str | None
    body: str
    version: int
    created_at: str
    edited_at: str | None
    read_at: str | None
    replies: list[Reply]  # the person's answers, oldest first


class SentNotes(BaseModel):
    notes: list[SentNote]


# --------------------------------------------------------------------------- #
# Helpers (pure ones are replayed by the demo, tests/data/care_vectors.json)
# --------------------------------------------------------------------------- #


def clean_body(text: str | None) -> str:
    """The note as stored: line endings made ``\\n`` and the ends trimmed."""
    return (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()


def note_problem(text: str | None, person: str) -> str | None:
    """Why a note cannot be sent, in one sentence, or None: empty, too long, about lows (the "Treating a low" prefilter) or
    with a dosing word (:data:`DOSING_PATTERN` on the folded text)."""
    body = clean_body(text)
    if not body:
        return EMPTY
    if len(body) > MAX_BODY:
        return TOO_LONG
    if hypo.mentions_low(body) or DOSING_PATTERN.search(guard.fold(body)):
        return NOTE_REFUSED.format(person)
    return None


def reply_problem(text: str | None, author: str) -> str | None:
    """Why a reply to ``author`` cannot be sent, or None: the checks of :func:`note_problem`, in words for the person."""
    body = clean_body(text)
    if not body:
        return REPLY_EMPTY
    if len(body) > MAX_BODY:
        return REPLY_TOO_LONG
    if hypo.mentions_low(body):
        return REPLY_LOW.format(author)
    return REPLY_REFUSED.format(author) if DOSING_PATTERN.search(guard.fold(body)) else None


def day_problem(day: str | None, today: str) -> str | None:
    """A note's day must be a real date at most a year back and not in the future. ``today`` is the server's UTC date; a day
    one later is allowed, since the author may be in a time zone ahead of UTC."""
    if day is None:
        return None
    first = (_date.fromisoformat(today) - timedelta(days=MAX_DAYS_BACK)).isoformat()
    last = (_date.fromisoformat(today) + timedelta(days=1)).isoformat()
    return None if first <= day <= last else BAD_DAY


def _tag(version: int) -> str:
    return f'"{int(version)}"'


def _matches(header: str | None, version: int) -> bool:
    if header is None:
        return False
    for tag in header.split(","):
        tag = tag.strip()
        if tag == "*":
            return True
        if not tag.startswith(("W/", "w/")) and tag.strip('"') == str(int(version)):
            return True
    return False


def reply_item(row: sqlite3.Row) -> dict[str, Any]:
    return {k: row[k] for k in ("id", "body", "version", "created_at", "edited_at", "read_at")}


# The note ``n``'s author can read an answer: a share from its owner to them, active now, with notes on.
_REACHES = """EXISTS (SELECT 1 FROM shares s JOIN users a ON a.id = s.grantee_user_id
  WHERE s.owner_user_id = n.owner_user_id AND s.grantee_user_id = n.author_user_id AND s.may_note = 1 AND s.accepted_at IS NOT NULL
  AND s.ended_at IS NULL AND (s.ends_at IS NULL OR s.ends_at > :now) AND a.status = 'active')"""
_NOTES = f"SELECT n.*, {_REACHES} AS can_reply FROM care_notes n WHERE n.reply_to IS NULL"


def _replies(conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> dict[int, list[dict[str, Any]]]:
    """The replies to these notes, oldest first."""
    out: dict[int, list[dict[str, Any]]] = {int(r["id"]): [] for r in rows}
    ids = list(out)
    for at in range(0, len(ids), 500):  # under SQLite's oldest limit of 999 variables
        part = ids[at:at + 500]
        marks = ", ".join("?" for _ in part)
        for r in conn.execute(f"SELECT * FROM care_notes WHERE reply_to IN ({marks}) ORDER BY id", part):
            out[int(r["reply_to"])].append(reply_item(r))
    return out


def for_me_items(conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    replies = _replies(conn, rows)
    return [{"id": int(r["id"]), "from": {"name": r["author_name"], "removed": r["author_user_id"] is None}, "area": r["area"],
             "date": r["about_date"], "body": r["body"], "version": int(r["version"]), "created_at": r["created_at"],
             "edited_at": r["edited_at"], "read_at": r["read_at"], "can_reply": bool(r["can_reply"]), "replies": replies[int(r["id"])]}
            for r in rows]


def sent_items(conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    replies = _replies(conn, rows)
    return [{"id": int(r["id"]), "area": r["area"], "date": r["about_date"], "body": r["body"], "version": int(r["version"]),
             "created_at": r["created_at"], "edited_at": r["edited_at"], "read_at": r["read_at"], "replies": replies[int(r["id"])]}
            for r in rows]


def sent_item(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    return sent_items(conn, [row])[0]


def _new_replies(conn: sqlite3.Connection, user_id: int, now: str) -> list[dict[str, Any]]:
    """Unread answers to the notes this person wrote, for each share they can still read them through."""
    rows = conn.execute(
        "SELECT s.id AS share_id, COALESCE(NULLIF(TRIM(o.display_name), ''), o.username) AS name, COUNT(*) AS count "
        "FROM care_notes n JOIN care_notes r ON r.reply_to = n.id AND r.read_at IS NULL "
        "JOIN shares s ON s.owner_user_id = n.owner_user_id AND s.grantee_user_id = n.author_user_id AND s.may_note = 1 "
        "AND s.accepted_at IS NOT NULL AND s.ended_at IS NULL AND (s.ends_at IS NULL OR s.ends_at > ?) "
        "JOIN users o ON o.id = n.owner_user_id AND o.status = 'active' "
        "WHERE n.author_user_id = ? AND n.reply_to IS NULL GROUP BY s.id ORDER BY s.id", (now, int(user_id))).fetchall()
    return [dict(r) for r in rows]


def _author_name(user: User) -> str:
    return (user.display_name or "").strip() or user.username


def _available(request: Request, conn: sqlite3.Connection) -> None:
    if not sharing.notes_enabled(conn, request):
        raise HTTPException(status_code=404, detail="Not Found")
    sharing.expire(conn)


def _authors_note(conn: sqlite3.Connection, care: sharing.CareShare, note_id: int) -> sqlite3.Row:
    """The note ``note_id`` the signed-in person wrote for this share's owner, through any share; else the one ``404``."""
    row = conn.execute("SELECT * FROM care_notes WHERE id = ? AND owner_user_id = ? AND author_user_id = ? "
                       "AND reply_to IS NULL", (note_id, care.owner.id, care.helper.id)).fetchone()
    if row is None:
        raise ApiProblem(404, sharing.NOT_SHARED)
    return row


def _write(fn: Any) -> Any:
    """Run ``fn()`` inside ``BEGIN IMMEDIATE``, committed on success and rolled back on any error."""

    def run(conn: sqlite3.Connection, *args: Any) -> Any:
        begin_immediate(conn)
        try:
            out = fn(conn, *args)
            conn.commit()
            return out
        except BaseException:
            conn.rollback()
            raise

    return run


# --------------------------------------------------------------------------- #
# The author: /api/shared/{share_id}/notes
# --------------------------------------------------------------------------- #


@shared_router.post("/{share_id}/notes", response_model=SentNote, status_code=201)
def write_note(share_id: sharing.ShareId, body: NoteCreate, care: sharing.Noter,
               conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Write a note for the person (``may_note`` on, checked now). ``area`` must be one the person shares with you now, or none;
    ``date`` a day in the last year. The text check refuses lows and dosing words (``400``). At most 10 notes in 24 hours for
    one person (``429``) and 500 kept for them (``409``). Audit ``care_note.written`` in the person's activity, never the text."""
    text = clean_body(body.body)
    problem = note_problem(text, care.owner_name)
    if problem:
        raise ApiProblem(400, problem)
    if body.area is not None and body.area not in sharing.share_areas(conn, care.share_id):
        raise ApiProblem(400, AREA_NOT_SHARED.format(care.owner_name))
    moment = clock.now()
    now = clock.iso(moment)
    bad_day = day_problem(body.date, now[:10])
    if bad_day:
        raise ApiProblem(400, bad_day)

    def insert(conn: sqlite3.Connection) -> int:
        # Counted from the activity rows, so a withdrawn note still counts toward the day.
        recent = conn.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'care_note.written' AND actor_user_id = ? "
                              "AND target_type = 'user' AND target_id = ? AND json_extract(details_json, '$.at') > ?",
                              (care.helper.id, str(care.owner.id), clock.iso(moment - timedelta(days=1)))).fetchone()[0]
        if recent >= MAX_PER_DAY:
            raise ApiProblem(429, TOO_MANY_TODAY.format(care.owner_name))
        kept = conn.execute("SELECT COUNT(*) FROM care_notes WHERE owner_user_id = ?", (care.owner.id,)).fetchone()[0]
        if kept >= MAX_KEPT:
            raise ApiProblem(409, TOO_MANY_KEPT.format(care.owner_name))
        cur = conn.execute("INSERT INTO care_notes (owner_user_id, author_user_id, share_id, author_name, area, about_date, body, "
                           "created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                           (care.owner.id, care.helper.id, care.share_id, _author_name(care.helper), body.area, body.date, text, now))
        note_id = int(cur.lastrowid or 0)
        audit(conn, care.helper.id, "care_note.written", "user", care.owner.id, share=care.share_id, note=note_id,
              area=body.area, date=body.date, at=now)
        return note_id

    note_id = _write(insert)(conn)
    return sent_item(conn, conn.execute("SELECT * FROM care_notes WHERE id = ?", (note_id,)).fetchone())


@shared_router.get("/{share_id}/notes", response_model=SentNotes)
def written_notes(share_id: sharing.ShareId, care: sharing.Noter, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """The notes you wrote for this person, through any share, newest first, with ``read_at`` and their ``replies``. A note the person deleted is gone
    from here too."""
    rows = conn.execute("SELECT * FROM care_notes WHERE owner_user_id = ? AND author_user_id = ? AND reply_to IS NULL "
                        "ORDER BY created_at DESC, id DESC LIMIT ?", (care.owner.id, care.helper.id, MAX_KEPT)).fetchall()
    return {"notes": sent_items(conn, rows)}


@shared_router.put("/{share_id}/notes/{note_id}", response_model=SentNote, responses=ANSWERS)
def edit_note(share_id: sharing.ShareId, note_id: NoteId, body: NoteUpdate, care: sharing.Noter, if_match: IfMatch = None,
              conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Change a note you wrote while the person has not read it (``409`` once read: write a new one). ``If-Match`` is the
    version you were shown (``428`` without it, ``412`` when it changed). Only what is sent changes; the checks are those of
    writing. Audit ``care_note.edited``."""
    sent = body.model_dump(exclude_unset=True)
    text = clean_body(sent["body"]) if "body" in sent else None
    if "body" in sent:
        problem = note_problem(text, care.owner_name)
        if problem:
            raise ApiProblem(400, problem)
    if sent.get("area") is not None and sent["area"] not in sharing.share_areas(conn, care.share_id):
        raise ApiProblem(400, AREA_NOT_SHARED.format(care.owner_name))
    now = clock.now_iso()
    bad_day = day_problem(sent.get("date"), now[:10])
    if bad_day:
        raise ApiProblem(400, bad_day)
    if if_match is None:
        raise ApiProblem(428, SEND_VERSION)

    def change(conn: sqlite3.Connection) -> None:
        row = _authors_note(conn, care, note_id)
        if row["read_at"] is not None:
            raise ApiProblem(409, ALREADY_READ.format(care.owner_name))
        if not _matches(if_match, int(row["version"])):
            raise ApiProblem(412, CHANGED, current=sent_item(conn, row))
        new = {"body": text if text is not None else row["body"], "area": sent["area"] if "area" in sent else row["area"],
               "about_date": sent["date"] if "date" in sent else row["about_date"]}
        if new == {"body": row["body"], "area": row["area"], "about_date": row["about_date"]}:
            return
        conn.execute("UPDATE care_notes SET body = ?, area = ?, about_date = ?, version = version + 1, edited_at = ? "
                     "WHERE id = ? AND read_at IS NULL", (new["body"], new["area"], new["about_date"], now, note_id))
        audit(conn, care.helper.id, "care_note.edited", "user", care.owner.id, share=care.share_id, note=note_id)

    _write(change)(conn)
    return sent_item(conn, conn.execute("SELECT * FROM care_notes WHERE id = ?", (note_id,)).fetchone())


@shared_router.delete("/{share_id}/notes/{note_id}", status_code=204, response_class=Response, responses={412: ANSWERS[412]})
def withdraw_note(share_id: sharing.ShareId, note_id: NoteId, care: sharing.Noter, if_match: IfMatch = None,
                  conn: sqlite3.Connection = Depends(get_db)) -> Response:
    """Withdraw a note you wrote while the person has not read it (``409`` once read). With ``If-Match``, ``412`` when it
    changed. The note is deleted; the activity row ``care_note.withdrawn`` stays, without the text."""

    def remove(conn: sqlite3.Connection) -> None:
        row = _authors_note(conn, care, note_id)
        if row["read_at"] is not None:
            raise ApiProblem(409, ALREADY_READ.format(care.owner_name))
        if if_match is not None and not _matches(if_match, int(row["version"])):
            raise ApiProblem(412, CHANGED, current=sent_item(conn, row))
        conn.execute("DELETE FROM care_notes WHERE id = ? AND read_at IS NULL", (note_id,))
        audit(conn, care.helper.id, "care_note.withdrawn", "user", care.owner.id, share=care.share_id, note=note_id)

    _write(remove)(conn)
    return Response(status_code=204)


@shared_router.post("/{share_id}/notes/{note_id}/replies/{reply_id}/read", status_code=204, response_class=Response, responses=ANSWERS)
def read_reply(share_id: sharing.ShareId, note_id: NoteId, reply_id: NoteId, care: sharing.Noter, if_match: IfMatch = None,
               conn: sqlite3.Connection = Depends(get_db)) -> Response:
    """Mark the person's reply to a note you wrote read, with the version you were shown (``412`` when they changed it since).
    Already read is ``204``."""
    if if_match is None:
        raise ApiProblem(428, SEND_VERSION)

    def mark(conn: sqlite3.Connection) -> None:
        _authors_note(conn, care, note_id)
        row = conn.execute("SELECT * FROM care_notes WHERE id = ? AND reply_to = ?", (reply_id, note_id)).fetchone()
        if row is None:
            raise ApiProblem(404, sharing.NOT_SHARED)
        if row["read_at"] is not None:
            return
        if not _matches(if_match, int(row["version"])):
            raise ApiProblem(412, CHANGED, current=reply_item(row))
        conn.execute("UPDATE care_notes SET read_at = ? WHERE id = ? AND read_at IS NULL", (clock.now_iso(), reply_id))

    _write(mark)(conn)
    return Response(status_code=204)


# --------------------------------------------------------------------------- #
# The person: /api/me/notes
# --------------------------------------------------------------------------- #


@me_router.get("", response_model=NotesForMe, response_model_by_alias=True)
def my_notes(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db),
             before: int | None = Query(None, ge=1, le=MAX_SQLITE_INT),
             limit: int = Query(MAX_PAGE, ge=1, le=MAX_PAGE)) -> dict[str, Any]:
    """Notes from your Care team, newest first, at most 50 a page (``before``: the last ``id`` of the page you have). ``unread``
    counts all your unread notes. ``new_replies`` counts the unread answers to notes you wrote for others. While notes are off:
    ``enabled: false``, no notes."""
    if not sharing.notes_enabled(conn, request):
        return {"enabled": False, "unread": 0, "notes": [], "new_replies": []}
    sharing.expire(conn)
    now = clock.now_iso()
    rows = conn.execute(_NOTES + " AND n.owner_user_id = :me AND (:before IS NULL OR n.id < :before) ORDER BY n.id DESC LIMIT :limit",
                        {"now": now, "me": user.id, "before": before, "limit": limit}).fetchall()
    unread = conn.execute("SELECT COUNT(*) FROM care_notes WHERE owner_user_id = ? AND read_at IS NULL AND reply_to IS NULL",
                          (user.id,)).fetchone()[0]
    return {"enabled": True, "unread": int(unread), "notes": for_me_items(conn, rows), "new_replies": _new_replies(conn, user.id, now)}


def _my_note(conn: sqlite3.Connection, user: User, note_id: int) -> sqlite3.Row:
    row = conn.execute(_NOTES + " AND n.id = :id AND n.owner_user_id = :me",
                       {"now": clock.now_iso(), "id": note_id, "me": user.id}).fetchone()
    if row is None:
        raise ApiProblem(404, NO_NOTE)
    return row


@me_router.post("/{note_id}/read", status_code=204, response_class=Response, responses=ANSWERS)
def read_note(note_id: NoteId, request: Request, user: CurrentUser, if_match: IfMatch = None,
              conn: sqlite3.Connection = Depends(get_db)) -> Response:
    """Mark a note read. ``If-Match`` is the version you were shown: when the author changed it since, ``412`` with the note as
    it is now, so ``read_at`` always belongs to the text you saw. Already read is ``204``. Not yours is ``404``. No activity
    row: ``read_at`` is enough."""
    _available(request, conn)
    if if_match is None:
        raise ApiProblem(428, SEND_VERSION)

    def mark(conn: sqlite3.Connection) -> None:
        row = _my_note(conn, user, note_id)
        if row["read_at"] is not None:
            return
        if not _matches(if_match, int(row["version"])):
            raise ApiProblem(412, CHANGED, current=for_me_items(conn, [row])[0])
        conn.execute("UPDATE care_notes SET read_at = ? WHERE id = ? AND read_at IS NULL", (clock.now_iso(), note_id))

    _write(mark)(conn)
    return Response(status_code=204)


@me_router.delete("/{note_id}", status_code=204, response_class=Response)
def delete_note(note_id: NoteId, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    """Delete a note, read or not, and your replies to it. It is gone for both of you. Audit ``care_note.deleted`` (your own, without the text). Not
    yours is ``404``."""
    _available(request, conn)

    def remove(conn: sqlite3.Connection) -> None:
        row = _my_note(conn, user, note_id)
        conn.execute("DELETE FROM care_notes WHERE id = ?", (note_id,))
        audit(conn, user.id, "care_note.deleted", "care_note", note_id, ip=request_ip(request), area=row["area"],
              read=row["read_at"] is not None)

    _write(remove)(conn)
    return Response(status_code=204)


def _my_reply(conn: sqlite3.Connection, user: User, note_id: int, reply_id: int) -> tuple[sqlite3.Row, sqlite3.Row]:
    """(the note, your reply to it), else ``404``."""
    note = _my_note(conn, user, note_id)
    row = conn.execute("SELECT * FROM care_notes WHERE id = ? AND reply_to = ? AND owner_user_id = ?",
                       (reply_id, note_id, user.id)).fetchone()
    if row is None:
        raise ApiProblem(404, NO_NOTE)
    return note, row


def _check_reply(note: sqlite3.Row, text: str) -> None:
    if not note["can_reply"]:
        raise ApiProblem(409, NOT_REACHED.format(note["author_name"]))
    problem = reply_problem(text, note["author_name"])
    if problem:
        raise ApiProblem(400, problem)


@me_router.post("/{note_id}/replies", response_model=Reply, status_code=201)
def write_reply(note_id: NoteId, body: ReplyBody, request: Request, user: CurrentUser,
                conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Answer a note you have read. Only the person who wrote the note sees it. ``409`` when you have not read the note, or when its
    writer can no longer read answers here. The text check is that of a note (``400``). At most 10 replies to one person in
    24 hours (``429``); notes and replies count together toward the 500 kept (``409``). Audit ``care_note.replied`` in the
    writer's activity, never the text."""
    _available(request, conn)
    text = clean_body(body.body)

    def insert(conn: sqlite3.Connection) -> int:
        note = _my_note(conn, user, note_id)
        _check_reply(note, text)
        if note["read_at"] is None:
            raise ApiProblem(409, READ_FIRST)
        moment = clock.now()
        now = clock.iso(moment)
        author = int(note["author_user_id"])
        # Counted from the activity rows, so a deleted reply still counts toward the day.
        recent = conn.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'care_note.replied' AND actor_user_id = ? "
                              "AND target_type = 'user' AND target_id = ? AND json_extract(details_json, '$.at') > ?",
                              (user.id, str(author), clock.iso(moment - timedelta(days=1)))).fetchone()[0]
        if recent >= MAX_PER_DAY:
            raise ApiProblem(429, REPLIES_TODAY.format(note["author_name"]))
        kept = conn.execute("SELECT COUNT(*) FROM care_notes WHERE owner_user_id = ?", (user.id,)).fetchone()[0]
        if kept >= MAX_KEPT:
            raise ApiProblem(409, REPLIES_KEPT)
        cur = conn.execute("INSERT INTO care_notes (owner_user_id, author_user_id, share_id, author_name, body, created_at, reply_to) "
                           "VALUES (?, ?, ?, ?, ?, ?, ?)", (user.id, user.id, note["share_id"], _author_name(user), text, now, note_id))
        reply_id = int(cur.lastrowid or 0)
        audit(conn, user.id, "care_note.replied", "user", author, note=note_id, reply=reply_id, at=now)
        return reply_id

    reply_id = _write(insert)(conn)
    return reply_item(conn.execute("SELECT * FROM care_notes WHERE id = ?", (reply_id,)).fetchone())


@me_router.put("/{note_id}/replies/{reply_id}", response_model=Reply, responses=ANSWERS)
def edit_reply(note_id: NoteId, reply_id: NoteId, body: ReplyBody, request: Request, user: CurrentUser, if_match: IfMatch = None,
               conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Change a reply while it is unread (``409`` once read: write a new one). ``If-Match`` is the version you were shown."""
    _available(request, conn)
    text = clean_body(body.body)
    if if_match is None:
        raise ApiProblem(428, SEND_VERSION)

    def change(conn: sqlite3.Connection) -> None:
        note, row = _my_reply(conn, user, note_id, reply_id)
        if row["read_at"] is not None:
            raise ApiProblem(409, REPLY_READ.format(note["author_name"]))
        if not _matches(if_match, int(row["version"])):
            raise ApiProblem(412, CHANGED, current=reply_item(row))
        _check_reply(note, text)
        if text != row["body"]:
            conn.execute("UPDATE care_notes SET body = ?, version = version + 1, edited_at = ? WHERE id = ? AND read_at IS NULL",
                         (text, clock.now_iso(), reply_id))

    _write(change)(conn)
    return reply_item(conn.execute("SELECT * FROM care_notes WHERE id = ?", (reply_id,)).fetchone())


@me_router.delete("/{note_id}/replies/{reply_id}", status_code=204, response_class=Response)
def delete_reply(note_id: NoteId, reply_id: NoteId, request: Request, user: CurrentUser,
                 conn: sqlite3.Connection = Depends(get_db)) -> Response:
    """Delete a reply, read or not. It is gone for both of you. Audit ``care_note.reply_deleted`` (your own, without the text)."""
    _available(request, conn)

    def remove(conn: sqlite3.Connection) -> None:
        _, row = _my_reply(conn, user, note_id, reply_id)
        conn.execute("DELETE FROM care_notes WHERE id = ?", (reply_id,))
        audit(conn, user.id, "care_note.reply_deleted", "care_note", reply_id, ip=request_ip(request), read=row["read_at"] is not None)

    _write(remove)(conn)
    return Response(status_code=204)


def export_rows(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """The person's notes for ``export.json`` (``care_notes``): ``date, area, from, body, created_at, edited_at, read_at``
    and the person's ``replies``. The author's own export holds none of them (they are about someone else), and the import reads nothing from it."""
    rows = conn.execute("SELECT * FROM care_notes WHERE owner_user_id = ? AND reply_to IS NULL ORDER BY id", (int(user_id),)).fetchall()
    replies = _replies(conn, rows)
    return [{"date": r["about_date"], "area": r["area"], "from": r["author_name"], "body": r["body"], "created_at": r["created_at"],
             "edited_at": r["edited_at"], "read_at": r["read_at"],
             "replies": [{k: x[k] for k in ("body", "created_at", "edited_at", "read_at")} for x in replies[int(r["id"])]]} for r in rows]
