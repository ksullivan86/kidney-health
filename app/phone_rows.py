"""Rows that came from the iPhone app, each taken once (design note 58; schema step 78, ``phone_rows``).

A pantry item, a batch, a prep, a pot, a shopping list or an item on one that the app kept from before it was paired is sent here once. With iCloud
sync two devices of one person hold the same row under one ``client_id``, and both send it when both are paired. A request whose
answer was lost is sent again too. So the routes that add such a row take an optional ``client_id``: the first makes the row, and
every later one is ``409`` with ``reason: "already_here"`` and the row's ``id``. The app then drops its copy, as after a ``201``.

The mark outlives its row: something deleted here does not come back from the second device. It holds ids only.
"""
from __future__ import annotations

import sqlite3
from typing import Annotated, Literal

from pydantic import AfterValidator

from .auth.errors import ApiProblem
from .db import utcnow
from .models import validate_client_id

ClientId = Annotated[str | None, AfterValidator(validate_client_id)]
Kind = Literal["pantry", "batch", "prep", "cook", "list", "item"]


def refuse_known(conn: sqlite3.Connection, user_id: int, kind: Kind, client_id: str | None) -> None:
    """``409`` when this person's app sent this row before. Call it before the row is made."""
    if client_id is None:
        return
    row = conn.execute("SELECT row_id FROM phone_rows WHERE user_id = ? AND kind = ? AND client_id = ?", (user_id, kind, client_id)).fetchone()
    if row is not None:
        raise ApiProblem(409, "This is on your server already.", reason="already_here", id=int(row["row_id"]))


def note(conn: sqlite3.Connection, user_id: int, kind: Kind, client_id: str | None, row_id: int) -> None:
    """Remember the row, in the transaction that made it. Two devices at the same moment: the second is undone and refused."""
    if client_id is None:
        return
    try:
        conn.execute("INSERT INTO phone_rows (user_id, kind, client_id, row_id, created_at) VALUES (?, ?, ?, ?, ?)", (user_id, kind, client_id, row_id, utcnow()))
    except sqlite3.IntegrityError:
        conn.rollback()
        refuse_known(conn, user_id, kind, client_id)
        raise
