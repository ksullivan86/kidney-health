"""The change feed for the iPhone app both ways: ``GET`` and ``POST /push/v1/changes`` and ``POST /push/v1/match`` (design note 39 §8,
plan step 5; ARCHITECTURE.md "The change feed"; guide ``docs/push.md``).

Every route takes a device token with ``app:sync`` (:data:`app.auth.api_tokens.AppSyncUser`): the generic ``401`` for every failure,
``push.enabled`` and ``push.app_sync`` both on, no cookie ever read, ``Origin`` refused when it is not this server's (``403``), every
query scoped by the token's owner. Answers have ``Cache-Control: no-store``; the log holds the token's id and counts, never a value.

**What syncs** (:data:`KINDS`): ``food`` (the person's own foods), ``entry``, ``meal`` (saved meals and recipes), ``lab``,
``symptom``, ``weight`` and ``reading``. A row's ``id`` here is its ``client_id`` (schema step 38), the same on every device.

``GET /push/v1/changes?after=<cursor>&limit=<1..500>`` (120 reads an hour for each token, ``push_changes``; the next pages of a read,
with the ``next`` it was just given, 1,000 an hour, ``push_changes_more``) answers::

    {"changes": [{"kind": "entry", "id": "<client_id>", "op": "put", "version": "<16 hex>", "row": {…}},
                 {"kind": "lab", "id": "<client_id>", "op": "delete", "version": null}],
     "foods": [{"ref": {…}, "food": {…}}],
     "next": "<cursor>", "more": false}

* Only the latest state of each row since the cursor, oldest change first. ``row`` has the shape of the export
  (``GET /api/me/export.zip``), with ``client_id``; an entry's and a saved meal item's ``food`` is a reference in the shape
  ``POST /push/v1/sync`` takes: ``{"client_id": …}`` (the person's own food), ``{"builtin": {"fdc_id", "name"}}``,
  ``{"usda": {"fdc_id", "name", "serving_g"}}`` or ``{"off": {"gtin", "name", "serving_g"}}``.
* ``foods`` holds every food (not built-in) that the entries and saved meals of this answer use, with the export's food record, so
  the phone can show them at once.
* The cursor is opaque: send ``next`` back as ``after``. Missing or ``"0"`` reads everything. A cursor older than the tombstones
  kept (180 days) is ``410 {"resync": true}``: read again from the start.

``POST /push/v1/changes`` (120 an hour for each token together with ``match``, ``push_changes_write``) takes
``{"changes": [{"kind", "id", "op": "edit" | "delete", "base": "<version>", "fields"?: {…}, "version"?: "<version>"}]}``: at most 200,
at most 256 KiB. ``base`` is the version the phone's change was made on; ``fields`` (edit only) is the body of that kind's ``PUT`` route
(an entry's ``LogUpdate``; a food's ``FoodCreate``; a saved meal's ``MealTemplateCreate``; ``SymptomCreate``, ``WeightCreate``,
``BloodPressureCreate``); ``version`` (optional) is the version of the phone's copy after its change. Each change runs through the same
function as its ``PUT`` or ``DELETE`` route, with ``If-Match: "<base>"``, and is answered on its own:

* ``{"status": "done", "version": …}`` (``version`` null after a delete);
* ``{"status": "conflict", "version": …, "row": {…}}``: the row changed since ``base``; nothing was written (note 02: never
  overwrite another device's change). For an edit whose ``version`` equals the row's version now, the same change was made on both
  sides: that is ``done``, and nothing is written. A delete of a row changed since ``base`` is always a conflict;
* ``{"status": "gone"}``: no such row for this person (deleted elsewhere, or never here);
* ``{"status": "refused", "detail": …}``: the change is not valid (the route's ``400`` or ``409``, or lab results, which are only added
  and deleted).

One answer never stops the others.

``POST /push/v1/match`` (the first two-way sync, §8.7) takes ``{"ids": {"<kind>": ["<the phone's client_id>", …]}}`` (at most 2,000
in all) and answers ``{"known": {"<kind>": {"<phone id>": "<this server's id>"}}, "unknown": {"<kind>": [ids]}}``: an ID this server
has for the person maps to itself; one the phone sent before (step 4's receipts, ``POST /push/v1/sync``) that matched a row already
here maps to that row's ID.
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
from collections import OrderedDict
from dataclasses import replace
from datetime import timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from . import body as body_module
from . import brand, foods as foods_module, labs as labs_module, log as log_module, meals as meals_module
from . import symptoms as symptoms_module
from .app_gateway import note_use
from .app_sync import SyncMealFields, meal_items
from .auth import api_tokens, clock, housekeeping
from .auth.accounts import begin_immediate
from .auth.context import auth_context
from .auth.errors import ApiProblem
from .auth.models import User
from .auth.ratelimit import register_limit
from .db import get_db, table_exists
from .models import (BloodPressureCreate, FoodCreate, LogUpdate, MealTemplateCreate, SymptomCreate, WeightCreate,
                     validate_client_id)
from .push import NO_STORE, _is_json_type, read_capped
from .row_versions import row_version
from .security import flatten_validation_errors

logger = logging.getLogger(f"{brand.LOGGER_NAME}.push")

router = APIRouter(prefix="/push/v1", tags=["push"])
CHANGES_PATH = "/changes"
MATCH_PATH = "/match"

FEED_LIMIT = "push_changes"
FEED_MORE_LIMIT = "push_changes_more"
WRITE_LIMIT = "push_changes_write"
register_limit(FEED_LIMIT, 120, 3600, "Too many requests from this app. Try again later.")
# The next pages of one read (the cursor this token was just given with ``more``): a first sync of years of data is dozens of pages,
# which would use up the 120. Each such page moves the cursor on and the read ends; a read that starts again counts as before.
register_limit(FEED_MORE_LIMIT, 1000, 3600, "Too many requests from this app. Try again later.")
register_limit(WRITE_LIMIT, 120, 3600, "Too many requests from this app. Try again later.")

MAX_PAGE = 500
MAX_CHANGES = 200
MAX_MATCH_IDS = 2000
MAX_BODY_BYTES = 256 * 1024
TOMBSTONE_DAYS = 180
RESYNC = "This iPhone has not synced for too long. Read everything again from the start."

# kind → (table, the column that names the person)
TABLES: dict[str, tuple[str, str]] = {
    "food": ("foods", "owner_user_id"), "entry": ("log_entries", "user_id"), "meal": ("meal_templates", "user_id"),
    "lab": ("lab_results", "user_id"), "symptom": ("symptoms", "user_id"), "weight": ("weights", "user_id"),
    "reading": ("blood_pressures", "user_id"),
}
RECEIPT_KINDS = ("food", "entry", "lab", "symptom", "weight", "reading")  # step 37's receipts (no saved meals)
_CURSOR_RE = re.compile(r"^(0|[1-9][0-9]{0,18})$")
_VERSION_RE = re.compile(r"^[0-9a-f]{16}$")


# --------------------------------------------------------------------------- #
# Rows as the export shows them
# --------------------------------------------------------------------------- #


def food_ref(food: sqlite3.Row, user_id: int) -> dict[str, Any] | None:
    """How the phone names a food: by its ``client_id`` (the person's own), or by the keys of a shared one."""
    source = food["source"]
    if source == "custom":
        return {"client_id": food["client_id"]} if food["owner_user_id"] == user_id else None
    if source == "builtin":
        return {"builtin": {"fdc_id": food["fdc_id"], "name": food["name"]}}
    if source == "usda":
        return {"usda": {"fdc_id": food["fdc_id"], "name": food["name"], "serving_g": float(food["serving_g"])}}
    if source == "off":
        return {"off": {"gtin": food["gtin"], "name": food["name"], "serving_g": float(food["serving_g"])}}
    return None


class Reader:
    """Rows of one person, in the export's shape, and the foods they use. :meth:`rows` reads many rows of a kind in one query (a
    page of the feed); :meth:`row` is the same for one row."""

    def __init__(self, conn: sqlite3.Connection, user_id: int) -> None:
        self.conn = conn
        self.uid = int(user_id)
        self.used: dict[int, sqlite3.Row] = {}  # food id → row, for the answer's ``foods``
        self.meal_items = meals_module.MealItems(conn)  # every food read once, also for entries
        self.warnings: dict = {}  # entries of the same food and amount share their warnings (log.entry_fields)

    def _use(self, food_id: int) -> dict[str, Any] | None:
        food_id = int(food_id)
        if food_id not in self.meal_items.foods:
            self.meal_items.load([food_id])
        food = self.meal_items.foods[food_id]
        if food is None:
            return None
        ref = food_ref(food, self.uid)
        if ref is not None and food["source"] != "builtin":
            self.used[int(food["id"])] = food
        return ref

    def _select(self, sql: str, ids: list[int]) -> dict[int, sqlite3.Row]:
        """``sql`` (ending in ``id IN ({marks})``, with the person as its first parameter) for ``ids``, by id."""
        out: dict[int, sqlite3.Row] = {}
        for at in range(0, len(ids), MAX_PAGE):
            chunk = ids[at:at + MAX_PAGE]
            for r in self.conn.execute(sql.format(marks=", ".join("?" * len(chunk))), (self.uid, *chunk)):
                out[int(r["id"])] = r
        return out

    def rows(self, kind: str, row_ids: list[int]) -> dict[int, dict[str, Any]]:
        """The person's rows of ``kind`` among ``row_ids``, by id (a row that is not there, or not theirs, is left out). The foods
        of entries and saved meal items are noted for :meth:`foods` in the order of ``row_ids``."""
        c = self.conn
        ids = list(dict.fromkeys(int(i) for i in row_ids))
        out: dict[int, dict[str, Any]] = {}
        if kind == "entry":
            found = self._select(log_module._ENTRY_SELECT + " WHERE e.user_id = ? AND e.id IN ({marks})", ids)
            self.meal_items.load(int(r["food_id"]) for r in found.values())
            for i in ids:
                r = found.get(i)
                if r is not None:
                    entry = log_module.entry_fields(r, self.warnings)
                    entry["food"] = self._use(r["food_id"])
                    out[i] = entry
            return out
        if kind == "food":
            found = self._select("SELECT * FROM foods WHERE owner_user_id = ? AND id IN ({marks})", ids)
            return {i: foods_module.row_to_food(found[i]) for i in ids if i in found}
        if kind == "meal":
            found = self._select("SELECT * FROM meal_templates WHERE user_id = ? AND id IN ({marks})", ids)
            self.meal_items.load_meals(found.values())
            for i in ids:
                r = found.get(i)
                if r is not None:
                    meal = meals_module.row_to_template(c, r, self.meal_items)
                    for item in meal["items"]:
                        item["food"] = self._use(item["food_id"])
                    out[i] = meal
            return out
        if kind == "lab":
            found = self._select(f"SELECT {labs_module.COLUMNS} FROM lab_results WHERE user_id = ? AND id IN ({{marks}})", ids)
            for i in ids:
                r = found.get(i)
                if r is None:
                    continue
                lab = {k: r[k] for k in labs_module.COLUMNS.split(", ")}
                try:
                    lab["unit"] = labs_module.units.analyte_def(r["analyte"]).canonical_unit
                except labs_module.units.UnitError:  # a row written by a later version, as the export keeps it
                    lab["unit"] = ""
                out[i] = {**{k: lab[k] for k in labs_module.CSV_COLUMNS}, "client_id": r["client_id"]}
            return out
        if kind == "symptom":
            found = self._select(f"SELECT {symptoms_module.COLUMNS} FROM symptoms WHERE user_id = ? AND id IN ({{marks}})", ids)
            return {i: {**{k: found[i][k] for k in symptoms_module.CSV_COLUMNS}, "client_id": found[i]["client_id"]}
                    for i in ids if i in found}
        if kind == "weight":
            found = self._select(f"SELECT {body_module.WEIGHT_COLUMNS}, client_id FROM weights WHERE user_id = ? AND id IN ({{marks}})", ids)
            return {i: body_module.export_weight(found[i]) for i in ids if i in found}
        if kind == "reading":
            found = self._select(f"SELECT {body_module.READING_COLUMNS}, client_id FROM blood_pressures WHERE user_id = ? "
                                 f"AND id IN ({{marks}})", ids)
            return {i: body_module.export_reading(found[i]) for i in ids if i in found}
        raise ValueError(kind)

    def row(self, kind: str, row_id: int) -> dict[str, Any] | None:
        return self.rows(kind, [row_id]).get(int(row_id))

    def by_client_id(self, kind: str, client_id: str) -> tuple[int, dict[str, Any]] | None:
        table, owner = TABLES[kind]
        r = self.conn.execute(f"SELECT id FROM {table} WHERE {owner} = ? AND client_id = ?", (self.uid, client_id)).fetchone()
        if r is None:
            return None
        row = self.row(kind, int(r[0]))
        return None if row is None else (int(r[0]), row)

    def foods(self) -> list[dict[str, Any]]:
        return [{"ref": food_ref(f, self.uid), "food": foods_module.row_to_food(f)} for _, f in sorted(self.used.items())]


# --------------------------------------------------------------------------- #
# GET /push/v1/changes
# --------------------------------------------------------------------------- #


class FeedWalks:
    """Per token, the cursor it was last given with ``more``: its next request with that cursor is the next page of the same read
    (:data:`FEED_MORE_LIMIT`). In memory, as the limits are (one process); a restart only makes the next page count as a new
    read."""

    MAX_TOKENS = 10_000

    def __init__(self) -> None:
        self._next: OrderedDict[int, str] = OrderedDict()
        self._lock = threading.Lock()

    def continues(self, token_id: int, after: str | None) -> bool:
        with self._lock:
            return after is not None and self._next.get(token_id) == after

    def forget(self, token_id: int) -> None:
        with self._lock:
            self._next.pop(token_id, None)

    def remember(self, token_id: int, cursor: str) -> None:
        with self._lock:
            self._next.pop(token_id, None)
            self._next[token_id] = cursor
            while len(self._next) > self.MAX_TOKENS:
                self._next.popitem(last=False)


def _walks(request: Request) -> FeedWalks:
    state = request.app.state
    walks = getattr(state, "feed_walks", None)
    if walks is None:
        with _WALKS_LOCK:
            walks = getattr(state, "feed_walks", None)
            if walks is None:
                walks = state.feed_walks = FeedWalks()
    return walks


_WALKS_LOCK = threading.Lock()


def parse_cursor(after: str | None) -> int:
    if after is None or after == "":
        return 0
    if not _CURSOR_RE.match(after):
        raise ApiProblem(400, "after must be the next value of an earlier answer, or 0.", field="after")
    return int(after)


def read_page(conn: sqlite3.Connection, user_id: int, after: int, limit: int) -> dict[str, Any]:
    """One page of the feed from ``after``, read in one snapshot."""
    if conn.in_transaction:
        conn.commit()
    conn.execute("BEGIN")  # one snapshot for the whole page
    try:
        purged = conn.execute("SELECT through_id FROM sync_purged WHERE user_id = ?", (int(user_id),)).fetchone()
        if after > 0 and purged is not None and after < int(purged[0]):
            raise ApiProblem(410, RESYNC, headers=dict(NO_STORE), resync=True)
        rows = conn.execute("SELECT id, kind, row_id, client_id, deleted FROM sync_changes WHERE user_id = ? AND id > ? ORDER BY id LIMIT ?",
                            (int(user_id), after, limit + 1)).fetchall()
        more = len(rows) > limit
        rows = rows[:limit]
        reader = Reader(conn, user_id)
        wanted: dict[str, list[int]] = {}
        for r in rows:
            if not r["deleted"]:
                wanted.setdefault(r["kind"], []).append(int(r["row_id"]))
        # Each kind in one read; a row's foods are noted for ``foods`` (sorted by id there, so the order read does not matter).
        read = {kind: reader.rows(kind, ids) for kind, ids in wanted.items()}
        changes: list[dict[str, Any]] = []
        for r in rows:
            kind = r["kind"]
            if r["deleted"]:
                changes.append({"kind": kind, "id": r["client_id"], "op": "delete", "version": None})
                continue
            row = read[kind].get(int(r["row_id"]))
            if row is None or not row.get("client_id"):  # cannot happen inside one snapshot; never send a row without its ID
                continue
            changes.append({"kind": kind, "id": row["client_id"], "op": "put", "version": row_version(kind, row), "row": row})
        top = int(rows[-1]["id"]) if rows else after
        return {"changes": changes, "foods": reader.foods(), "next": str(top), "more": more}
    finally:
        conn.rollback()


def _summary(changes: list[dict[str, Any]]) -> str:
    return f"{sum(c['op'] == 'put' for c in changes)} put, {sum(c['op'] == 'delete' for c in changes)} delete"


@router.get(CHANGES_PATH, summary="The changes since a cursor (token with app:sync)")
def read_changes(request: Request, user: api_tokens.AppSyncUser, after: str | None = None, limit: int = MAX_PAGE,
                 conn: sqlite3.Connection = Depends(get_db)) -> JSONResponse:
    """The person's changes since ``after``: the module docstring has the whole contract."""
    token = request.state.api_token
    walks = _walks(request)
    more = walks.continues(token.id, after)
    auth_context(request).limits.take(FEED_MORE_LIMIT if more else FEED_LIMIT, f"token:{token.id}")
    walks.forget(token.id)  # one use: the same cursor again counts as a new read
    cursor = parse_cursor(after)
    if not 1 <= limit <= MAX_PAGE:
        raise ApiProblem(400, f"limit must be from 1 to {MAX_PAGE}.", field="limit")
    page = read_page(conn, user.id, cursor, limit)
    if page["more"]:
        walks.remember(token.id, page["next"])
    note_use(conn, user, token)
    logger.info("changes: token %d read %s, more=%s", token.id, _summary(page["changes"]), page["more"])
    return JSONResponse(page, headers=NO_STORE)


# --------------------------------------------------------------------------- #
# POST /push/v1/changes
# --------------------------------------------------------------------------- #


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["food", "entry", "meal", "lab", "symptom", "weight", "reading"]
    id: str
    op: Literal["edit", "delete"]
    base: str
    fields: dict[str, Any] | None = None
    version: str | None = None

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        out = validate_client_id(v)
        assert out is not None
        return out

    @field_validator("base", "version")
    @classmethod
    def _version(cls, v: str | None) -> str | None:
        if v is not None and not _VERSION_RE.match(v):
            raise ValueError("must be a version: 16 lower-case hex digits")
        return v

    @model_validator(mode="after")
    def _fields(self) -> "Change":
        if self.op == "edit" and self.fields is None:
            raise ValueError("an edit needs fields")
        if self.op == "delete" and self.fields is not None:
            raise ValueError("a delete has no fields")
        return self


class ChangesBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    changes: list[Change] = Field(min_length=1, max_length=MAX_CHANGES)


EDIT_MODELS: dict[str, type[BaseModel]] = {
    "entry": LogUpdate, "food": FoodCreate, "meal": SyncMealFields, "symptom": SymptomCreate, "weight": WeightCreate,
    "reading": BloodPressureCreate,
}


def _read_json(raw: bytes, model: type[BaseModel]) -> Any:
    try:
        doc = json.loads(raw)
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise ApiProblem(400, "The body is not valid JSON.") from None
    try:
        return model.model_validate(doc)
    except ValidationError as exc:
        errors = exc.errors(include_url=False, include_input=False, include_context=False)
        detail, flat = flatten_validation_errors(errors[:1])
        raise ApiProblem(400, detail, field=".".join(str(p) for p in errors[0]["loc"]), errors=flat) from None


def _run(conn: sqlite3.Connection, user: User, change: Change, row_id: int) -> None:
    """The change through its route's own function, with ``If-Match: "<base>"`` (each commits its own work)."""
    if_match = f'"{change.base}"'
    kind = change.kind
    if change.op == "delete":
        delete = {"entry": log_module.delete_entry, "food": foods_module.delete_food, "meal": meals_module.delete_meal,
                  "lab": labs_module.delete_lab, "symptom": symptoms_module.delete_symptom, "weight": body_module.delete_weight,
                  "reading": body_module.delete_reading}[kind]
        delete(row_id, user=user, if_match=if_match, conn=conn)
        return
    if kind == "lab":
        raise HTTPException(status_code=400, detail="Lab results can only be added or deleted.")
    body = EDIT_MODELS[kind].model_validate(change.fields)
    if isinstance(body, SyncMealFields):
        body = _meal_body(conn, user, body)
    update = {"entry": log_module.update_entry, "food": foods_module.update_food, "meal": meals_module.update_meal,
              "symptom": symptoms_module.update_symptom, "weight": body_module.update_weight, "reading": body_module.update_reading}[kind]
    update(row_id, body, user=user, if_match=if_match, conn=conn)


def _meal_body(conn: sqlite3.Connection, user: User, sent: SyncMealFields) -> MealTemplateCreate:
    """A saved meal's ``fields`` (items name their foods as the phone does) as ``PUT /api/meals/{id}`` takes them. A field the phone
    left out keeps the stored value, as on the route. A food this server does not have is ``409``: the phone sends it first."""
    items = meal_items(conn, user.id, sent.items)
    if items is None:
        raise HTTPException(status_code=409, detail="A food in this saved meal is not on your server yet. It is sent with the next sync.")
    doc = {k: getattr(sent, k) for k in sent.model_fields_set if k != "items"}
    return MealTemplateCreate.model_validate({**doc, "items": items})


def apply_change(conn: sqlite3.Connection, user: User, change: Change) -> dict[str, Any]:
    reader = Reader(conn, user.id)
    found = reader.by_client_id(change.kind, change.id)
    if found is None:
        return {"status": "gone"}
    row_id, row = found
    now = row_version(change.kind, row)
    if change.op == "edit" and change.version == now:  # the same edit on both sides: no conflict, nothing to write (note 39 §8.6)
        return {"status": "done", "version": now}
    try:
        _run(conn, user, change, row_id)
    except ApiProblem as exc:
        _rollback(conn)
        if exc.status == 412:
            return _conflict(conn, user, change)
        return {"status": "refused", "detail": exc.detail}
    except HTTPException as exc:
        _rollback(conn)
        if exc.status_code == 404:
            return {"status": "gone"}
        return {"status": "refused", "detail": str(exc.detail)}
    except ValidationError as exc:
        _rollback(conn)
        detail, _flat = flatten_validation_errors(exc.errors(include_url=False, include_input=False, include_context=False)[:1])
        return {"status": "refused", "detail": f"fields.{detail}"}
    if change.op == "delete":
        return {"status": "done", "version": None}
    after = Reader(conn, user.id).by_client_id(change.kind, change.id)
    return {"status": "done", "version": None if after is None else row_version(change.kind, after[1])}


def _conflict(conn: sqlite3.Connection, user: User, change: Change) -> dict[str, Any]:
    found = Reader(conn, user.id).by_client_id(change.kind, change.id)
    if found is None:
        return {"status": "gone"}
    row = found[1]
    return {"status": "conflict", "version": row_version(change.kind, row), "row": row}


def _rollback(conn: sqlite3.Connection) -> None:
    if conn.in_transaction:
        conn.rollback()


def write_changes(conn: sqlite3.Connection, user: User, body: ChangesBody, request: Request) -> list[dict[str, Any]]:
    begin_immediate(conn)  # the token is checked again under the write lock before anything changes
    try:
        api_tokens.require_current_write(request, conn, api_tokens.APP_SYNC)
    finally:
        _rollback(conn)
    person = replace(user, role="user")
    out = []
    for change in body.changes:
        result = apply_change(conn, person, change)
        out.append({"kind": change.kind, "id": change.id, **result})
    return out


@router.post(CHANGES_PATH, summary="Send edits and deletes made on the iPhone (token with app:sync)")
async def post_changes(request: Request, user: api_tokens.AppSyncUser, conn: sqlite3.Connection = Depends(get_db)) -> JSONResponse:
    """Each change through its route's ``PUT`` or ``DELETE`` with ``If-Match``; the module docstring has the whole contract."""
    token = request.state.api_token
    auth_context(request).limits.take(WRITE_LIMIT, f"token:{token.id}")
    if not _is_json_type(request):
        raise ApiProblem(415, "Send the body as JSON with the header Content-Type: application/json.")
    raw = await read_capped(request, MAX_BODY_BYTES)
    body = _read_json(raw, ChangesBody)
    results = await run_in_threadpool(write_changes, conn, user, body, request)
    counts: dict[str, int] = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    logger.info("changes: token %d sent %d: %s", token.id, len(results), ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    return JSONResponse({"results": results}, headers=NO_STORE)


# --------------------------------------------------------------------------- #
# POST /push/v1/match
# --------------------------------------------------------------------------- #


class MatchBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: dict[Literal["food", "entry", "meal", "lab", "symptom", "weight", "reading"], list[str]]

    @field_validator("ids")
    @classmethod
    def _ids(cls, v: dict[str, list[str]]) -> dict[str, list[str]]:
        if sum(len(x) for x in v.values()) > MAX_MATCH_IDS:
            raise ValueError(f"send at most {MAX_MATCH_IDS} ids in all")
        out = {}
        for kind, ids in v.items():
            checked = []
            for i, value in enumerate(ids):
                try:
                    cid = validate_client_id(value)
                except ValueError as exc:
                    raise ValueError(f"{kind}.{i}: {exc}") from None
                checked.append(cid)
            out[kind] = checked
        return out


def match_ids(conn: sqlite3.Connection, user_id: int, ids: dict[str, list[str]]) -> dict[str, Any]:
    uid = int(user_id)
    known: dict[str, dict[str, str]] = {}
    unknown: dict[str, list[str]] = {}
    receipts = table_exists(conn, "app_sync_rows")
    for kind, wanted in ids.items():
        table, owner = TABLES[kind]
        k_known: dict[str, str] = {}
        k_unknown: list[str] = []
        for cid in dict.fromkeys(wanted):
            if conn.execute(f"SELECT 1 FROM {table} WHERE {owner} = ? AND client_id = ?", (uid, cid)).fetchone():
                k_known[cid] = cid
                continue
            server = None
            if receipts and kind in RECEIPT_KINDS:
                r = conn.execute(
                    f"""SELECT t.client_id FROM app_sync_rows s JOIN {table} t ON t.id = s.row_id AND t.{owner} = s.user_id
                        WHERE s.user_id = ? AND s.kind = ? AND s.client_id = ?""", (uid, kind, cid)).fetchone()
                server = None if r is None else r[0]
            if server:
                k_known[cid] = server
            else:
                k_unknown.append(cid)
        known[kind] = k_known
        unknown[kind] = k_unknown
    return {"known": known, "unknown": unknown}


@router.post(MATCH_PATH, summary="This server's ID for each of the phone's rows (token with app:sync)")
async def post_match(request: Request, user: api_tokens.AppSyncUser, conn: sqlite3.Connection = Depends(get_db)) -> JSONResponse:
    """``{"known": {kind: {phone id: server id}}, "unknown": {kind: [ids]}}``; the module docstring has the whole contract."""
    token = request.state.api_token
    auth_context(request).limits.take(WRITE_LIMIT, f"token:{token.id}")
    if not _is_json_type(request):
        raise ApiProblem(415, "Send the body as JSON with the header Content-Type: application/json.")
    raw = await read_capped(request, MAX_BODY_BYTES)
    body = _read_json(raw, MatchBody)
    answer = await run_in_threadpool(match_ids, conn, user.id, body.ids)
    logger.info("match: token %d asked %d, knew %d", token.id, sum(len(v) for v in body.ids.values()),
                sum(len(v) for v in answer["known"].values()))
    return JSONResponse(answer, headers=NO_STORE)


def changes_other() -> JSONResponse:
    return JSONResponse({"detail": "Method Not Allowed"}, status_code=405, headers={"Allow": "GET, POST", **NO_STORE})


def match_other() -> JSONResponse:
    return JSONResponse({"detail": "Method Not Allowed"}, status_code=405, headers={"Allow": "POST", **NO_STORE})


for _method in ("DELETE", "PUT", "PATCH"):  # one route each, so every OpenAPI operation id is unique
    router.add_api_route(CHANGES_PATH, changes_other, methods=[_method], operation_id=f"push_changes_{_method.lower()}_not_allowed",
                         summary="Not offered: GET and POST only (405)")
for _method in ("GET", "DELETE", "PUT", "PATCH"):
    router.add_api_route(MATCH_PATH, match_other, methods=[_method], operation_id=f"push_match_{_method.lower()}_not_allowed",
                         summary="Not offered: POST only (405)")


# --------------------------------------------------------------------------- #
# Tombstones: kept 180 days
# --------------------------------------------------------------------------- #


def purge_tombstones(conn: sqlite3.Connection) -> int:
    """Delete tombstones older than :data:`TOMBSTONE_DAYS`, remembering per person the highest id removed (a cursor below it is
    ``410``). Commits. Returns how many were removed."""
    if not table_exists(conn, "sync_changes"):
        return 0
    cutoff = clock.iso(clock.now() - timedelta(days=TOMBSTONE_DAYS))
    rows = conn.execute("SELECT user_id, MAX(id) FROM sync_changes WHERE deleted = 1 AND at < ? GROUP BY user_id", (cutoff,)).fetchall()
    removed = 0
    for user_id, top in rows:
        conn.execute("""INSERT INTO sync_purged (user_id, through_id) SELECT ?, ? WHERE EXISTS (SELECT 1 FROM users WHERE id = ?)
                        ON CONFLICT(user_id) DO UPDATE SET through_id = MAX(through_id, excluded.through_id)""",
                     (int(user_id), int(top), int(user_id)))
        removed += conn.execute("DELETE FROM sync_changes WHERE user_id = ? AND deleted = 1 AND id <= ? AND at < ?",
                                (int(user_id), int(top), cutoff)).rowcount or 0
    conn.commit()
    return removed


housekeeping.register_daily("sync_tombstones", lambda conn, ctx: purge_tombstones(conn))
