"""A person's daily targets from before they were lost (owner, 2026-12-26: "where are my Daily targets").

* ``GET /api/profile/earlier-targets`` → ``{"targets", "saved_at"}``: while the person has no target at all, the newest copy of the
  database under ``DATA_DIR`` (:data:`FOLDERS`) in which the same account had some. Both are null otherwise.
* ``POST /api/profile/earlier-targets`` puts those back and answers the profile. 409 when there is nothing to put back.

The copies are the ones the server's backups leave beside the database. They are opened read only. Only the signed-in person's own row
is read, and only when the copy's account has the same number and the same user name.
"""
from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ValidationError

from . import brand
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import get_db
from .models import Profile, ProfileUpdate
from .profile import apply_profile_changes, get_profile, parse_targets

log = logging.getLogger(f"{brand.LOGGER_NAME}.earlier_targets")
router = APIRouter(prefix="/api/profile", tags=["profile"], dependencies=[Depends(current_user)])

FOLDERS = ("backups", "backups-before-update")
MAX_COPIES = 30


class EarlierTargets(BaseModel):
    targets: dict[str, Any] | None = None
    saved_at: str | None = None


def _set(targets: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in targets.items() if v is not None}


def _copies(data_dir: Path) -> list[Path]:
    """The newest copies first."""
    found: list[tuple[float, Path]] = []
    for folder in FOLDERS:
        try:
            found += [(f.stat().st_mtime, f) for f in (data_dir / folder).glob("*.db") if f.is_file() and not f.is_symlink()]
        except OSError:
            continue
    return [f for _, f in sorted(found, key=lambda x: x[0], reverse=True)[:MAX_COPIES]]


def _in_copy(path: Path, user_id: int, username_norm: str) -> tuple[dict[str, Any], str | None] | None:
    try:
        copy = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
        try:
            row = copy.execute(
                "SELECT p.targets_json, p.updated_at FROM user_profiles p JOIN users u ON u.id = p.user_id WHERE u.id = ? AND u.username_norm = ?",
                (user_id, username_norm)).fetchone()
        finally:
            copy.close()
    except sqlite3.Error as exc:
        log.info("a database copy could not be read for earlier targets: %s", type(exc).__name__)
        return None
    if row is None:
        return None
    try:
        checked = ProfileUpdate(targets=_set(parse_targets(row[0]))).model_dump(exclude_unset=True)["targets"]
    except ValidationError:
        return None
    return (checked, row[1]) if checked else None


def find(request: Request, conn: sqlite3.Connection, user_id: int) -> tuple[dict[str, Any], str | None] | None:
    if _set(get_profile(conn, user_id)["targets"]):
        return None
    me = conn.execute("SELECT username_norm FROM users WHERE id = ?", (user_id,)).fetchone()
    if me is None:
        return None
    for path in _copies(request.app.state.settings.data_dir):
        got = _in_copy(path, user_id, me["username_norm"])
        if got is not None:
            return got
    return None


@router.get("/earlier-targets", response_model=EarlierTargets)
def read_earlier(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    got = find(request, conn, user.id)
    return {"targets": got[0], "saved_at": got[1]} if got else {}


@router.post("/earlier-targets", response_model=Profile)
def put_back(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    got = find(request, conn, user.id)
    if got is None:
        raise ApiProblem(409, "There are no earlier targets to put back.")
    apply_profile_changes(conn, user.id, {"targets": got[0]}, get_profile(conn, user.id))
    conn.commit()
    return get_profile(conn, user.id)
