"""Report a problem or suggest something, the roadmap, and Server administration → Test accounts and Feedback (design notes 26 §6
and 51; schema steps 28, 52 and 67).

* ``/api/feedback``: everyone who is signed in sends a problem (what they were trying to do, what happened, a usefulness choice,
  "this looked wrong or unsafe") or an idea (a title and details), and reads back their own with its status and the admin's
  note. The server adds only the screen name the app sends, the app version and the time. Nothing else is copied in: no
  numbers, no health data.
* **Screenshots.** The person can add up to ten saved pictures. The report goes first, then each picture in a request of its own
  (``POST /api/feedback/{id}/screenshots``), so ten fit any body limit and a failed one can be sent again. A report may still
  carry up to three itself, as older iPhone apps send them. A picture can show health data, so only they and the admins
  can open it (``GET /api/feedback/{id}/screenshots/{n}`` and the admin route), it is never on the roadmap and never sent to
  GitHub, and it is deleted when the item is done or declined, when the person removes it, or with their account.
* ``/api/feedback/roadmap``: accepted and done items by title, with no names; a person can +1 an accepted one that is not
  their own.
* ``/api/admin/feedback``: admins read and filter it, set its status (new, accepted, declined, done), write a note, edit the
  title and text, open a GitHub issue for it (``app/github_issues.py``), delete what is done, and export it as CSV.
* ``/api/admin/test-accounts``: the switches, any problem and the accounts' state; ``POST …/reset`` puts both accounts back to
  the start (``app/test_accounts.py``).

Limits: 2,000 characters a box, 50 a day for each account, 5,000 kept on the server. Ten screenshots an
item, 900 KB each, 200 MB on the server.
"""
from __future__ import annotations

import base64
import binascii
import csv
import io
import re
import sqlite3
from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import github_issues, test_accounts
from .audit import audit, register_action
from .auth.context import auth_context, request_ip
from .auth.deps import AdminUser, CurrentUser, RecentAdmin, current_user, require_admin
from .auth.errors import ApiProblem
from .auth.ratelimit import register_limit
from .db import get_db, utcnow
from .imagecheck import ImageRejected, check_jpeg
from .log import csv_safe
from .security import register_body_limit

MAX_TEXT = 2000
MAX_SCREEN = 60
MAX_PER_DAY = 50
MAX_KEPT = 5000
MAX_ROW_ID = 2**63 - 1
MAX_TITLE = 120
MAX_NOTE = 1000
MAX_SHOTS = 10  # for one item
MAX_SHOTS_WITH_REPORT = 3  # in the report's own request: three as base64 fit in MAX_IMAGE_BYTES
MAX_SHOT_BYTES = 900_000
MAX_SHOTS_KEPT_BYTES = 200_000_000  # all screenshots on the server together
Useful = Literal["yes", "somewhat", "no"]
Kind = Literal["bug", "idea"]
Status = Literal["new", "accepted", "declined", "done"]

for _action in ("feedback.changed", "feedback.issue_opened"):
    register_action(_action)

register_body_limit("/api/feedback", "max_image_bytes")  # a report with screenshots

register_limit("feedback", 20, 3600, "That is a lot of feedback in one hour. Try again later.")
register_limit("feedback_screenshot", 200, 3600, "That is a lot of screenshots in one hour. Try again later.")
register_limit("feedback_vote", 120, 3600, "That is a lot of +1s in one hour. Try again later.")

router = APIRouter(prefix="/api/feedback", tags=["feedback"], dependencies=[Depends(current_user)])
admin_router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])

FeedbackId = Annotated[int, Path(ge=1, le=MAX_ROW_ID)]
ScreenshotId = Annotated[int, Path(ge=1, le=MAX_ROW_ID)]
Jpeg = Annotated[str, Field(max_length=(MAX_SHOT_BYTES * 4) // 3 + 8)]


def clean_text(v: str) -> str:
    """Drop control characters except new lines and tabs."""
    return "".join(ch for ch in v if ch in "\n\t" or (ord(ch) >= 32 and ord(ch) != 127))


def clean_line(v: str) -> str:
    """One line: control characters and new lines become spaces."""
    return " ".join("".join(ch if ord(ch) >= 32 and ord(ch) != 127 else " " for ch in v).split())


class FeedbackCreate(BaseModel):
    """What a person typed. ``screen`` is the name of the screen the app was on (the app fills it in). A problem (``bug``) needs
    ``trying`` or ``happened``; an idea needs a ``title``. ``details`` is another name for ``happened`` (Kitchen Wall's)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    screen: str = Field(min_length=1, max_length=MAX_SCREEN, pattern=r"^[^\x00-\x1f\x7f<>]+$")
    kind: Kind = "bug"
    title: str = Field(default="", max_length=MAX_TITLE)
    trying: str = Field(default="", max_length=MAX_TEXT)
    happened: str = Field(default="", max_length=MAX_TEXT)
    details: str = Field(default="", max_length=MAX_TEXT)
    useful: Useful | None = None
    unsafe: bool = False
    screenshots: list[Jpeg] = Field(default_factory=list, max_length=MAX_SHOTS_WITH_REPORT, description="JPEG pictures as base64.")

    @field_validator("trying", "happened", "details")
    @classmethod
    def _no_controls(cls, v: str) -> str:
        return clean_text(v)

    @field_validator("title")
    @classmethod
    def _one_line(cls, v: str) -> str:
        return clean_line(v)


class ScreenshotIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    screenshot: Jpeg = Field(description="One JPEG picture as base64.")


class ScreenshotOut(BaseModel):
    jpeg: str = Field(description="The picture as base64.")


class FeedbackChange(BaseModel):
    """An admin's change. ``done`` is the older form of ``status`` (true = done, false = new). ``open_issue`` opens a GitHub
    issue with the item's title and text as they are after this change."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    done: bool | None = None
    status: Status | None = None
    admin_note: str | None = Field(default=None, max_length=MAX_NOTE)
    title: str | None = Field(default=None, max_length=MAX_TITLE)
    details: str | None = Field(default=None, max_length=MAX_TEXT)
    open_issue: bool = False

    @field_validator("admin_note", "details")
    @classmethod
    def _no_controls(cls, v: str | None) -> str | None:
        return None if v is None else clean_text(v)

    @field_validator("title")
    @classmethod
    def _one_line(cls, v: str | None) -> str | None:
        return None if v is None else clean_line(v)


_LINK = re.compile(r"(https?://[^\s?#<>]+)[?#][^\s<>]*", re.IGNORECASE)


def plain_links(text: str) -> str:
    """Links without what follows ``?`` or ``#``: a link copied from a newsletter carries codes that say who it was sent to."""
    return _LINK.sub(r"\1", text)


def issue_text(row: sqlite3.Row, screenshots: int = 0) -> tuple[str, str]:
    """``(title, text)``: exactly what a GitHub issue for this item would say. Nothing about the person, and links without their
    tracking codes. Of the screenshots it says only how many there are."""
    title = row["title"] or clean_line(row["happened"] or row["trying"])[:MAX_TITLE] or "Feedback"
    parts = []
    if row["kind"] == "bug":
        if row["trying"]:
            parts.append(f"Trying to: {row['trying']}")
        if row["happened"]:
            parts.append(f"What happened: {row['happened']}")
        if row["unsafe"]:
            parts.append("Marked: this looked wrong or unsafe.")
    elif row["happened"]:
        parts.append(row["happened"])
    parts.append(f"Screen: {row['screen']}")
    if screenshots:
        parts.append("1 screenshot is kept in the app." if screenshots == 1 else f"{screenshots} screenshots are kept in the app.")
    return plain_links(title), plain_links("\n\n".join(parts))


def _votes(conn: sqlite3.Connection, feedback_id: int) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM feedback_votes WHERE feedback_id = ?", (feedback_id,)).fetchone()[0])


def _screenshots(conn: sqlite3.Connection, feedback_id: int) -> list[dict[str, int]]:
    return [{"id": int(r["id"])} for r in
            conn.execute("SELECT id FROM feedback_screenshots WHERE feedback_id = ? ORDER BY id", (feedback_id,))]


def _checked(screenshots: list[str]) -> list[bytes]:
    """The pictures as the server keeps them: real JPEGs, rewritten without metadata (``app/imagecheck.py``)."""
    out = []
    for text in screenshots:
        try:
            out.append(check_jpeg(base64.b64decode(text, validate=True), max_bytes=MAX_SHOT_BYTES).data)
        except (binascii.Error, ValueError) as exc:
            if isinstance(exc, ImageRejected):
                raise ApiProblem(exc.status, str(exc), reason=exc.reason) from None
            raise ApiProblem(422, "The screenshot could not be read.", reason="not_base64") from None
    return out


def _room_for(conn: sqlite3.Connection, shots: list[bytes], message: str) -> None:
    kept = int(conn.execute("SELECT COALESCE(SUM(LENGTH(jpeg)), 0) FROM feedback_screenshots").fetchone()[0])
    if kept + sum(map(len, shots)) > MAX_SHOTS_KEPT_BYTES:
        raise ApiProblem(409, message, reason="server_full")


def _screenshot(conn: sqlite3.Connection, feedback_id: int, screenshot_id: int, user_id: int | None = None) -> dict[str, str]:
    """One picture; ``user_id`` limits it to what that person sent."""
    row = conn.execute("SELECT jpeg FROM feedback_screenshots WHERE id = ? AND feedback_id = ? AND (? IS NULL OR user_id = ?)",
                       (screenshot_id, feedback_id, user_id, user_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="screenshot not found")
    return {"jpeg": base64.b64encode(row["jpeg"]).decode("ascii")}


def _item(conn: sqlite3.Connection, row: sqlite3.Row, *, admin: bool = False) -> dict[str, Any]:
    out = {"id": int(row["id"]), "kind": row["kind"], "title": row["title"], "screen": row["screen"], "trying": row["trying"],
           "happened": row["happened"], "details": row["happened"], "useful": row["useful"], "unsafe": bool(row["unsafe"]),
           "app_version": row["app_version"], "created_at": row["created_at"], "updated_at": row["updated_at"],
           "status": row["status"], "done": row["status"] == "done", "admin_note": row["admin_note"], "issue_url": row["issue_url"],
           "votes": _votes(conn, int(row["id"])), "screenshots": _screenshots(conn, int(row["id"]))}
    if admin:
        out.update(username=row["username"], done_at=row["done_at"])
        if not row["issue_url"]:
            title, text = issue_text(row, len(out["screenshots"]))
            out["issue_preview"] = {"title": title, "text": text}
    return out


def _get(conn: sqlite3.Connection, feedback_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM feedback WHERE id = ?", (feedback_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="feedback not found")
    return row


def _issues(request: Request) -> github_issues.GithubIssues:
    return getattr(request.app.state, "github_issues", None) or github_issues.GithubIssues(None, None)


# --------------------------------------------------------------------------- #
# Everyone: /api/feedback
# --------------------------------------------------------------------------- #


@router.get("")
def my_feedback(user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """``{feedback, max_length, max_title, max_screenshots, max_screenshots_total}``: what you sent, newest first, with its status, the
    admin's note, its +1s and the ids of its screenshots. ``max_screenshots`` is how many a report itself may carry (older iPhone
    apps read it); ``max_screenshots_total`` is how many it may have, the rest sent one at a time."""
    rows = conn.execute("SELECT * FROM feedback WHERE user_id = ? ORDER BY id DESC LIMIT 200", (user.id,)).fetchall()
    return {"feedback": [_item(conn, r) for r in rows], "max_length": MAX_TEXT, "max_title": MAX_TITLE,
            "max_screenshots": MAX_SHOTS_WITH_REPORT, "max_screenshots_total": MAX_SHOTS}


@router.get("/roadmap")
def roadmap(user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """``{items}``: what the admin accepted (most +1s first) and what is done (newest first), by title only, with no names.
    Each: ``id, kind, title, status, votes, voted, mine``."""
    rows = conn.execute(
        "SELECT f.id, f.kind, f.title, f.status, f.user_id, f.updated_at, "
        "(SELECT COUNT(*) FROM feedback_votes v WHERE v.feedback_id = f.id) AS votes, "
        "EXISTS (SELECT 1 FROM feedback_votes v WHERE v.feedback_id = f.id AND v.user_id = ?) AS voted "
        "FROM feedback f WHERE f.status IN ('accepted', 'done') AND f.title IS NOT NULL "
        "ORDER BY f.status = 'done', CASE WHEN f.status = 'accepted' THEN votes END DESC, f.updated_at DESC, f.id DESC LIMIT 300",
        (user.id,)).fetchall()
    return {"items": [{"id": int(r["id"]), "kind": r["kind"], "title": r["title"], "status": r["status"], "votes": int(r["votes"]),
                       "voted": bool(r["voted"]), "mine": r["user_id"] == user.id} for r in rows]}


def _roadmap_item(conn: sqlite3.Connection, feedback_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM feedback WHERE id = ? AND status = 'accepted' AND title IS NOT NULL", (feedback_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Not on the roadmap")
    return row


@router.post("/{feedback_id}/vote")
def vote(feedback_id: FeedbackId, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """+1 an accepted roadmap item. Once each; not your own (``409``). ``404`` when it is not on the roadmap. ``{votes, voted}``."""
    row = _roadmap_item(conn, feedback_id)
    if row["user_id"] == user.id:
        raise ApiProblem(409, "This one is yours, so it already counts.")
    auth_context(request).limits.take("feedback_vote", f"user:{user.id}")
    conn.execute("INSERT OR IGNORE INTO feedback_votes (feedback_id, user_id, created_at) VALUES (?, ?, ?)",
                 (feedback_id, user.id, utcnow()))
    conn.commit()
    return {"votes": _votes(conn, feedback_id), "voted": True}


@router.delete("/{feedback_id}/vote")
def unvote(feedback_id: FeedbackId, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Take your +1 back. ``{votes, voted}``."""
    _roadmap_item(conn, feedback_id)
    conn.execute("DELETE FROM feedback_votes WHERE feedback_id = ? AND user_id = ?", (feedback_id, user.id))
    conn.commit()
    return {"votes": _votes(conn, feedback_id), "voted": False}


@router.post("/{feedback_id}/screenshots", status_code=201)
def add_screenshot(feedback_id: FeedbackId, body: ScreenshotIn, request: Request, user: CurrentUser,
                   conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Add one screenshot to something you sent. The item, with its screenshots. The same picture sent twice is kept once, so a
    failed one can be sent again. ``409`` when the item is done or not planned, already has ten, or the server is full; anyone
    else's item is ``404``."""
    row = conn.execute("SELECT * FROM feedback WHERE id = ? AND user_id = ?", (feedback_id, user.id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="feedback not found")
    auth_context(request).limits.take("feedback_screenshot", f"user:{user.id}")
    shot = _checked([body.screenshot])[0]
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")  # two at once cannot both be the tenth, and none lands on an item just marked done
    row = conn.execute("SELECT * FROM feedback WHERE id = ? AND user_id = ?", (feedback_id, user.id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="feedback not found")
    if row["status"] in ("done", "declined"):
        raise ApiProblem(409, "This one is closed, so it takes no more screenshots.", reason="closed")
    if conn.execute("SELECT 1 FROM feedback_screenshots WHERE feedback_id = ? AND jpeg = ?", (feedback_id, shot)).fetchone() is None:
        if len(_screenshots(conn, feedback_id)) >= MAX_SHOTS:
            raise ApiProblem(409, f"It already has {MAX_SHOTS} screenshots, the most for one report.", reason="full")
        _room_for(conn, [shot], "This server has no room for more screenshots. Your text was sent.")
        conn.execute("INSERT INTO feedback_screenshots (feedback_id, user_id, jpeg, created_at) VALUES (?, ?, ?, ?)",
                     (feedback_id, user.id, shot, utcnow()))
    conn.commit()
    return _item(conn, row)


@router.get("/{feedback_id}/screenshots/{screenshot_id}", response_model=ScreenshotOut)
def my_screenshot(feedback_id: FeedbackId, screenshot_id: ScreenshotId, user: CurrentUser,
                  conn: sqlite3.Connection = Depends(get_db)) -> dict[str, str]:
    """A screenshot you sent. Anyone else's is ``404``."""
    return _screenshot(conn, feedback_id, screenshot_id, user.id)


@router.delete("/{feedback_id}/screenshots/{screenshot_id}")
def remove_screenshot(feedback_id: FeedbackId, screenshot_id: ScreenshotId, user: CurrentUser,
                      conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Delete a screenshot you sent. The text stays. The item, or ``404`` when the screenshot is not yours."""
    gone = conn.execute("DELETE FROM feedback_screenshots WHERE id = ? AND feedback_id = ? AND user_id = ?",
                        (screenshot_id, feedback_id, user.id)).rowcount
    if not gone:
        raise HTTPException(status_code=404, detail="screenshot not found")
    conn.commit()
    return _item(conn, _get(conn, feedback_id))


@router.post("", status_code=201)
def send_feedback(body: FeedbackCreate, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Report a problem or suggest something about the screen you are on. Only what you typed is kept, with the screen name,
    the app version, the time and the screenshots you added. A problem needs ``trying`` or ``happened``; an idea needs a ``title``. 50 a day; ``409`` when
    the server already keeps 5,000."""
    happened = body.happened or body.details
    if body.kind == "idea" and not body.title:
        raise ApiProblem(400, "Give your idea a short title.", field="title")
    if body.kind == "bug" and not body.trying and not happened:
        raise ApiProblem(400, "Say what you were trying to do or what happened.", field="happened")
    auth_context(request).limits.take("feedback", f"user:{user.id}")
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    today = int(conn.execute("SELECT COUNT(*) FROM feedback WHERE user_id = ? AND created_at >= ?", (user.id, day)).fetchone()[0])
    if today >= MAX_PER_DAY:
        raise ApiProblem(409, f"You sent {MAX_PER_DAY} today, the most for one day. Thank you! Try again tomorrow.")
    if int(conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0]) >= MAX_KEPT:
        raise ApiProblem(409, "The feedback list on this server is full. Ask the person who runs it to export it and clear what is done.")
    shots = _checked(body.screenshots)
    if shots:
        _room_for(conn, shots, "This server has no room for more screenshots. Remove the screenshot and send the text.")
    version = str(getattr(request.app, "version", "") or "unknown")[:40]
    now = utcnow()
    cur = conn.execute("INSERT INTO feedback (user_id, username, screen, kind, title, trying, happened, useful, unsafe, app_version, "
                       "created_at, updated_at, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'new')",
                       (user.id, user.username, body.screen, body.kind, body.title or None, body.trying, happened,
                        body.useful if body.kind == "bug" else None, int(body.unsafe and body.kind == "bug"), version, now, now))
    feedback_id = int(cur.lastrowid or 0)
    conn.executemany("INSERT INTO feedback_screenshots (feedback_id, user_id, jpeg, created_at) VALUES (?, ?, ?, ?)",
                     [(feedback_id, user.id, shot, now) for shot in shots])
    conn.commit()
    return _item(conn, _get(conn, feedback_id))


# --------------------------------------------------------------------------- #
# Admins: /api/admin/feedback and /api/admin/test-accounts
# --------------------------------------------------------------------------- #

State = Literal["open", "done", "all"]


def _where(state: str, unsafe: bool, status: str | None = None, kind: str | None = None) -> tuple[str, list[Any]]:
    parts: list[str] = []
    params: list[Any] = []
    if status:
        parts.append("status = ?")
        params.append(status)
    elif state == "open":
        parts.append("status IN ('new', 'accepted')")
    elif state == "done":
        parts.append("status IN ('done', 'declined')")
    if kind:
        parts.append("kind = ?")
        params.append(kind)
    if unsafe:
        parts.append("unsafe = 1")
    return (" WHERE " + " AND ".join(parts)) if parts else "", params


@admin_router.get("/feedback")
def list_feedback(request: Request, admin: AdminUser, state: State = "open", unsafe: bool = False, status: Status | None = None,
                  kind: Kind | None = None, limit: int = Query(100, ge=1, le=500),
                  before: int | None = Query(None, ge=1, le=MAX_ROW_ID), conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """``{feedback, counts, github_issues}``: what people sent, newest first, filtered by ``state`` (``open`` = new or accepted,
    ``done`` = done or declined, ``all``), or by one ``status``, by ``kind`` and by ``unsafe`` (only "looked wrong or unsafe");
    ``before`` pages back. ``counts``: ``open``, ``done``, ``unsafe_open`` and each status. ``github_issues``: whether this
    server can open issues. Each item without one carries ``issue_preview``, the exact title and text an issue would have; an admin
    copies it when issues are off."""
    where, params = _where(state, unsafe, status, kind)
    if before is not None:
        where += (" AND " if where else " WHERE ") + "id < ?"
        params.append(before)
    rows = conn.execute(f"SELECT * FROM feedback{where} ORDER BY id DESC LIMIT ?", (*params, limit)).fetchall()
    c = conn.execute("SELECT SUM(status IN ('new', 'accepted')), SUM(status IN ('done', 'declined')), "
                     "SUM(status IN ('new', 'accepted') AND unsafe = 1), SUM(status = 'new'), SUM(status = 'accepted'), "
                     "SUM(status = 'declined'), SUM(status = 'done') FROM feedback").fetchone()
    on = _issues(request).enabled
    return {"feedback": [_item(conn, r, admin=True) for r in rows], "github_issues": on,
            "counts": {"open": int(c[0] or 0), "done": int(c[1] or 0), "unsafe_open": int(c[2] or 0), "new": int(c[3] or 0),
                       "accepted": int(c[4] or 0), "declined": int(c[5] or 0), "done_only": int(c[6] or 0)}}


@admin_router.get("/feedback/{feedback_id}/screenshots/{screenshot_id}", response_model=ScreenshotOut)
def admin_screenshot(feedback_id: FeedbackId, screenshot_id: ScreenshotId, admin: AdminUser,
                     conn: sqlite3.Connection = Depends(get_db)) -> dict[str, str]:
    """A screenshot someone sent with their feedback. It can show health data, and it is never sent anywhere else."""
    return _screenshot(conn, feedback_id, screenshot_id)


@admin_router.patch("/feedback/{feedback_id}")
def change_feedback(feedback_id: FeedbackId, body: FeedbackChange, request: Request, admin: RecentAdmin,
                    conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Change one item: ``status`` (or the older ``done``), ``admin_note`` (the person sees it), ``title`` and ``details``
    (the text, for a problem "what happened"). An item needs a title to be accepted, because everyone sees it on the roadmap
    (a done item with no title stays off it). ``open_issue`` then opens a GitHub issue with the title and text as they are after the change (``409`` when it
    already has one, ``503`` when GitHub issues are off or GitHub fails; the change is saved anyway). ``done`` and
    ``declined`` delete the item's screenshots. Audited without the text. Unknown is ``404``."""
    row = _get(conn, feedback_id)
    status = body.status or ({True: "done", False: "new"}[body.done] if body.done is not None else row["status"])
    title = row["title"] if body.title is None else (body.title or None)
    if row["kind"] == "idea" and not title:
        raise ApiProblem(400, "An idea needs a title.", field="title")
    if status == "accepted" and not title:
        raise ApiProblem(400, "Give it a short title first. Everyone sees the title on the roadmap.", field="title")
    happened = row["happened"] if body.details is None else body.details
    if row["kind"] == "bug" and not happened and not row["trying"]:
        raise ApiProblem(400, "Keep some text: say what happened.", field="details")
    note = row["admin_note"] if body.admin_note is None else (body.admin_note or None)
    done_at, done_by = row["done_at"], row["done_by"]
    if status == "done" and row["status"] != "done":
        done_at, done_by = utcnow(), admin.id
    elif status != "done":
        done_at, done_by = None, None
    issues = _issues(request)
    if body.open_issue:
        if row["issue_url"]:
            raise ApiProblem(409, "This one already has a GitHub issue.")
        if not issues.enabled:
            raise ApiProblem(503, github_issues.MESSAGES["off"])
    changed = [k for k, old, new in (("status", row["status"], status), ("title", row["title"], title),
                                     ("details", row["happened"], happened), ("admin_note", row["admin_note"], note)) if old != new]
    if changed:
        conn.execute("UPDATE feedback SET status = ?, title = ?, happened = ?, admin_note = ?, done_at = ?, done_by = ?, updated_at = ? "
                     "WHERE id = ?", (status, title, happened, note, done_at, done_by, utcnow(), feedback_id))
        if status in ("done", "declined"):
            conn.execute("DELETE FROM feedback_screenshots WHERE feedback_id = ?", (feedback_id,))
        audit(conn, admin.id, "feedback.changed", "feedback", feedback_id, ip=request_ip(request), fields=changed, status=status)
        conn.commit()
    row = _get(conn, feedback_id)
    if body.open_issue:
        t, text = issue_text(row, len(_screenshots(conn, feedback_id)))
        try:
            url = issues.open_issue(row["kind"], t, text, row["app_version"])
        except github_issues.IssueError as exc:
            raise ApiProblem(503, github_issues.MESSAGES.get(exc.code, github_issues.MESSAGES["bad_answer"])) from None
        conn.execute("UPDATE feedback SET issue_url = ?, updated_at = ? WHERE id = ?", (url, utcnow(), feedback_id))
        audit(conn, admin.id, "feedback.issue_opened", "feedback", feedback_id, ip=request_ip(request))
        conn.commit()
        row = _get(conn, feedback_id)
    return _item(conn, row, admin=True)


@admin_router.delete("/feedback/done")
def delete_done_feedback(admin: RecentAdmin, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Delete every item that is done or declined (export it first if you want to keep it). ``{deleted}``."""
    n = conn.execute("DELETE FROM feedback WHERE status IN ('done', 'declined')").rowcount
    conn.commit()
    return {"deleted": int(n or 0)}


CSV_COLUMNS = ("id", "created_at", "username", "kind", "status", "title", "screen", "trying", "happened", "useful", "unsafe", "app_version",
               "admin_note", "issue_url", "done_at")


@admin_router.get("/feedback.csv")
def export_feedback(admin: AdminUser, state: State = "all", unsafe: bool = False, status: Status | None = None, kind: Kind | None = None,
                    conn: sqlite3.Connection = Depends(get_db)) -> StreamingResponse:
    """Feedback as CSV (oldest first), with the same filters. Cells a spreadsheet would run as a formula are escaped."""
    where, params = _where(state, unsafe, status, kind)
    rows = conn.execute(f"SELECT * FROM feedback{where} ORDER BY id", params).fetchall()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_COLUMNS)
    for r in rows:
        writer.writerow([csv_safe(r[c] if c != "unsafe" else ("yes" if r["unsafe"] else "no")) for c in CSV_COLUMNS])
    data = buffer.getvalue()
    return StreamingResponse(iter([data]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="feedback.csv"'})


@admin_router.get("/test-accounts")
def test_accounts_status(request: Request, admin: AdminUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """``{enabled, ai, problem, accounts}``: the two switches, why the accounts could not be made (or null), and each test
    account's ``{id, username, status, last_login_at}``. Never the password or its file's contents."""
    ctx = auth_context(request)
    return test_accounts.status(conn, ctx.settings, ctx.store)


@admin_router.post("/test-accounts/reset")
def reset_test_accounts(request: Request, admin: RecentAdmin, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Delete everything both test accounts made and start them again: Sam's sample data, tester-helper on tester's Care team,
    the password from the file. Both are signed out. The feedback stays. ``409`` while test accounts are off or cannot be made."""
    ctx = auth_context(request)
    try:
        test_accounts.reset(conn, ctx.settings, ctx.store, actor_id=admin.id, ip=request_ip(request))
    except test_accounts.ResetRefused as exc:
        conn.rollback()
        raise ApiProblem(409, str(exc)) from None
    return test_accounts.status(conn, ctx.settings, ctx.store)
