"""Whether foods get red and yellow marks for carbohydrate (owner, 2026-12-24).

The marks use diabetes carb rules, so in the general edition (Feed Me) only a person with diabetes sees them; for anyone else
carbohydrate stays a number and an optional goal. Kidney Health shows them to everyone, as before.

Foods, entries and meals are turned into JSON deep inside many modules, so the answer is kept for the length of one request:
:class:`Middleware` opens a holder, the sign-in fills it in with :func:`use_person`, and
:func:`app.rules_kidney.food_warnings` asks :func:`shown`. A Care team page is about its owner, so it is filled in again with
the owner. Outside a request (exports from the command line, tests, a request that never names a person) the marks are shown.
"""
from __future__ import annotations

import sqlite3
from contextvars import ContextVar
from typing import TYPE_CHECKING

from . import brand

if TYPE_CHECKING:  # the handbook check reads the food rules without the web packages installed
    from starlette.types import ASGIApp, Receive, Scope, Send

# A one-item list made per request: a thread of the same request works on a copy of the context but on this same list.
_holder: ContextVar[list[bool] | None] = ContextVar("carb_marks", default=None)


def shown() -> bool:
    holder = _holder.get()
    return True if holder is None else holder[0]


def use_person(conn: sqlite3.Connection, user_id: int) -> None:
    """From here on this request is about ``user_id``."""
    holder = _holder.get()
    if holder is None or brand.EDITION != "general":
        return
    row = conn.execute("SELECT diabetes, diabetes_set_at FROM user_profiles WHERE user_id = ?", (user_id,)).fetchone()
    # Not said yet reads as no diabetes, as in app/profile.py row_to_profile.
    holder[0] = row is not None and row["diabetes_set_at"] is not None and row["diabetes"] not in (None, "", "none")


class Middleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        token = _holder.set([True])
        try:
            await self.app(scope, receive, send)
        finally:
            _holder.reset(token)
