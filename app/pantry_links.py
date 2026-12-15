"""``/api/pantry/links``: the pantry's links to the person's own Grocy and Tandoor (design note 41 §5; schema step 41, ``pantry_links``).

They share the admin's switch and home-address list with the shopping list link (``lists.sync_enabled``,
``LIST_SYNC_ALLOWED_HOSTS``; design note 30). While the switch is off, ``GET`` answers ``enabled: false`` and every other route is
``404``. Every route needs a signed-in person and reaches only that person's own rows.

* ``GET``: the apps and the person's links: address, whether a key is set, the last test and sync. Never the key.
* ``PUT /{app}``: the address and the key (write-only). The key may be left out only while the address stays the same, so a stored
  key is never sent to an address it was not typed for. Test accounts get ``403``.
* ``DELETE /{app}``: forget the address and the key.
* ``POST /{app}/test``: check the address and key.
* ``POST /grocy/import``: bring Grocy's stock into the pantry. An item brought in before is updated: its amounts and date follow
  Grocy, while the name, food, place and container weight the person set stay. A brought-in item no longer in Grocy's stock is
  set to none left.
* ``POST /tandoor/on-hand``: mark each Tandoor food named like a pantry item as on hand or not.

Taking stock out (``POST /api/pantry/use``) also takes the grams out of Grocy for items brought in from it whose Grocy unit is
grams or kilograms (:func:`consume_in_grocy`).

The key is sealed with the app's keyring (purpose ``pantry-link``, owner the person's id), registered with the log redaction
whenever it is read, and never logged or returned.
"""
from __future__ import annotations

import sqlite3
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from . import egress
from .audit import audit
from .auth.context import auth_context, request_ip
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .auth.ratelimit import register_limit
from .crypto import InvalidToken, Keyring
from .db import get_db, utcnow
from .household import scope
from .list_sync.api import ERROR_TEXT as LIST_ERROR_TEXT
from .list_sync.api import allowlist_of, enabled, net_of
from .list_sync.apps import DEADLINE_S, ListAppError, check_base_url
from .pantry import MAX_ITEMS, add_item, grams_of, tenths
from .pantry_apps import CLIENTS, PANTRY_APPS, GrocyStock, Tandoor
from .security import register_secret

router = APIRouter(prefix="/api/pantry/links", tags=["pantry"], dependencies=[Depends(current_user)])

PURPOSE = "pantry-link"
MAX_KEY_CHARS = 4096
MAX_NAMES = 150  # Tandoor foods looked up in one go
RUNS_PER_HOUR = 30
register_limit("pantry_link", RUNS_PER_HOUR, 3600, "You have used your pantry links many times this hour. Try again later.")

TEST_ACCOUNT_REFUSAL = "Test accounts cannot link the pantry to another app. Sign in with your own account to set it up."
KEY_AGAIN = "Enter the key again: it is needed for a new address."
ERROR_TEXT = {k: v.replace("The list app", "The app").replace("the list app", "the app") for k, v in LIST_ERROR_TEXT.items()}

AppId = Literal["grocy", "tandoor"]


class AppOut(BaseModel):
    id: str
    name: str
    key_name: str
    key_help: str


class LinkOut(BaseModel):
    app: str
    base_url: str
    key_set: bool
    last_test_at: str | None
    last_test_error: str | None
    last_sync_at: str | None


class LinksOut(BaseModel):
    enabled: bool
    can_use: bool
    private_hosts: bool
    apps: list[AppOut]
    links: list[LinkOut]


class LinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    base_url: str = Field(min_length=1, max_length=500)
    key: str | None = Field(default=None, min_length=1, max_length=MAX_KEY_CHARS)


class TestOut(BaseModel):
    ok: bool
    error: str | None
    message: str | None
    link: LinkOut


class ImportOut(BaseModel):
    added: int
    updated: int
    emptied: int
    skipped: int
    error: str | None
    message: str | None
    link: LinkOut


class OnHandOut(BaseModel):
    matched: int
    changed: int
    not_found: list[str]
    error: str | None
    message: str | None
    link: LinkOut


# --------------------------------------------------------------------------- #
# Store
# --------------------------------------------------------------------------- #


def row_of(conn: sqlite3.Connection, user_id: int, app: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM pantry_links WHERE user_id = ? AND app = ?", (int(user_id), app)).fetchone()


def view(row: sqlite3.Row) -> dict[str, Any]:
    return {"app": row["app"], "base_url": row["base_url"], "key_set": row["key_enc"] is not None, "last_test_at": row["last_test_at"],
            "last_test_error": row["last_test_error"], "last_sync_at": row["last_sync_at"]}


def load_key(keyring: Keyring, row: sqlite3.Row) -> str | None:
    if row["key_enc"] is None:
        return None
    try:
        fields = keyring.unseal(row["key_enc"], purpose=PURPOSE, owner=int(row["user_id"]))
    except InvalidToken:
        return None
    key = fields.get("key")
    register_secret(key)
    return key or None


def _require_on(request: Request, conn: sqlite3.Connection) -> None:
    if not enabled(request, conn):
        raise HTTPException(status_code=404, detail="Not Found")


def _require_row(conn: sqlite3.Connection, user_id: int, app: str) -> sqlite3.Row:
    row = row_of(conn, user_id, app)
    if row is None:
        raise HTTPException(status_code=404, detail="Not Found")
    return row


def _client(request: Request, row: sqlite3.Row) -> Any:
    key = load_key(auth_context(request).require_keyring(), row)
    if key is None:
        return None
    return CLIENTS[row["app"]](net_of(request), row["base_url"], key)


def _run(request: Request, user_id: int, row: sqlite3.Row, work: Any, *, limited: bool = True) -> tuple[Any, str | None]:
    """Run ``work(client)`` within the deadline. Answers (result, error code)."""
    if limited:
        auth_context(request).limits.take("pantry_link", user_id)
    client = _client(request, row)
    if client is None:
        return None, "no_key"
    try:
        return egress.run_with_deadline("pantry", lambda: work(client), DEADLINE_S), None
    except ListAppError as exc:
        return None, exc.code
    except egress.DeadlineExceeded:
        return None, "timeout"


def _stamp(conn: sqlite3.Connection, user_id: int, app: str, *, test_error: str | None = None, tested: bool = False,
           synced: bool = False) -> dict[str, Any]:
    now = utcnow()
    if tested:
        conn.execute("UPDATE pantry_links SET last_test_at = ?, last_test_error = ? WHERE user_id = ? AND app = ?", (now, test_error, user_id, app))
    if synced:
        conn.execute("UPDATE pantry_links SET last_sync_at = ? WHERE user_id = ? AND app = ?", (now, user_id, app))
    row = row_of(conn, user_id, app)
    return view(row) if row is not None else {"app": app, "base_url": "", "key_set": False, "last_test_at": None,
                                              "last_test_error": None, "last_sync_at": None}


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #


@router.get("", response_model=LinksOut)
def get_links(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    if not enabled(request, conn):
        return {"enabled": False, "can_use": False, "private_hosts": False, "apps": [], "links": []}
    rows = conn.execute("SELECT * FROM pantry_links WHERE user_id = ? ORDER BY app", (user.id,)).fetchall()
    return {"enabled": True, "can_use": not user.is_test_account, "private_hosts": not allowlist_of(request).empty,
            "apps": [{"id": k, **v} for k, v in PANTRY_APPS.items()], "links": [view(r) for r in rows if r["app"] in PANTRY_APPS]}


@router.put("/{app}", response_model=LinkOut)
def put_link(app: AppId, body: LinkIn, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _require_on(request, conn)
    if user.is_test_account:
        raise ApiProblem(403, TEST_ACCOUNT_REFUSAL)
    base_url, problem = check_base_url(body.base_url, allowlist_of(request))
    if base_url is None:
        raise ApiProblem(400, (problem or "That address cannot be used.").replace("your list app", "the app"))
    row = row_of(conn, user.id, app)
    same_place = row is not None and row["base_url"] == base_url
    if body.key is None and not (same_place and row is not None and row["key_enc"] is not None):
        raise ApiProblem(400, KEY_AGAIN)
    if body.key is not None:
        sealed, key_id = auth_context(request).require_keyring().seal(purpose=PURPOSE, owner=int(user.id), fields={"key": body.key})
    else:
        sealed, key_id = row["key_enc"], row["key_id"]  # type: ignore[index]
    now = utcnow()
    if row is None:
        conn.execute("INSERT INTO pantry_links (user_id, app, base_url, key_enc, key_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (user.id, app, base_url, sealed, key_id, now, now))
    else:
        keep = same_place and body.key is None
        conn.execute("""UPDATE pantry_links SET base_url = ?, key_enc = ?, key_id = ?, last_test_at = ?, last_test_error = ?, updated_at = ?
                        WHERE user_id = ? AND app = ?""",
                     (base_url, sealed, key_id, row["last_test_at"] if keep else None, row["last_test_error"] if keep else None, now,
                      user.id, app))
    if row is None or not same_place or body.key is not None:
        audit(conn, user.id, "pantry_link.set_up", "pantry_link", app, ip=request_ip(request), app=app)
    conn.commit()
    return view(row_of(conn, user.id, app))  # type: ignore[arg-type]


@router.delete("/{app}", status_code=204, response_class=Response)
def delete_link(app: AppId, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _require_on(request, conn)
    _require_row(conn, user.id, app)
    conn.execute("DELETE FROM pantry_links WHERE user_id = ? AND app = ?", (user.id, app))
    audit(conn, user.id, "pantry_link.removed", "pantry_link", app, ip=request_ip(request), app=app)
    conn.commit()
    return Response(status_code=204)


@router.post("/{app}/test", response_model=TestOut)
def test_link(app: AppId, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _require_on(request, conn)
    row = _require_row(conn, user.id, app)
    if conn.in_transaction:
        conn.commit()
    _, code = _run(request, user.id, row, lambda client: client.test())
    link = _stamp(conn, user.id, app, test_error=code, tested=True)
    conn.commit()
    return {"ok": code is None, "error": code, "message": ERROR_TEXT.get(code) if code else None, "link": link}


@router.post("/grocy/import", response_model=ImportOut)
def import_grocy(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _require_on(request, conn)
    row = _require_row(conn, user.id, "grocy")
    if conn.in_transaction:
        conn.commit()
    lines, code = _run(request, user.id, row, lambda client: client.stock())
    added = updated = emptied = skipped = 0
    if code is None:
        now = utcnow()
        seen: set[str] = set()
        # The rows this person brought in from their own Grocy, in their pantry or their household's (design note 44 §2.1).
        where, params, _ = scope(conn, user.id)
        own = f"{where} AND user_id = ? AND link_app = 'grocy'"
        own_params = (*params, user.id)
        for line in lines:
            seen.add(line.product_id)
            mine = conn.execute(f"SELECT id FROM pantry_items WHERE {own} AND link_id = ?", (*own_params, line.product_id)).fetchall()
            if mine:
                # By weight: all of Grocy's grams, no packs. In pieces: the unopened ones, and the person's own open grams while
                # Grocy says one is open.
                conn.execute(f"""UPDATE pantry_items SET packs = ?,
                                  open_g = CASE WHEN ? IS NOT NULL THEN ? WHEN ? THEN open_g ELSE NULL END,
                                  pack_g = CASE WHEN ? IS NULL THEN pack_g ELSE NULL END,
                                  best_before = ?, link_unit = ?, updated_at = ? WHERE {own} AND link_id = ?""",
                             (line.packs, line.open_g, line.open_g, int(line.opened), line.unit, line.best_before, line.unit, now,
                              *own_params, line.product_id))
                updated += len(mine)
                continue
            count = conn.execute(f"SELECT COUNT(*) FROM pantry_items WHERE {where}", params).fetchone()[0]
            if count >= MAX_ITEMS:
                skipped += 1
                continue
            fields = {"name": line.name, "food_id": None, "place": line.place, "packs": line.packs, "pack_g": None,
                      "open_g": line.open_g, "tare_g": None, "best_before": line.best_before, "barcode": line.barcode}
            item_id = add_item(conn, user.id, fields, link_app="grocy", link_id=line.product_id)
            conn.execute("UPDATE pantry_items SET link_unit = ? WHERE id = ?", (line.unit, item_id))
            added += 1
        for gone in conn.execute(f"SELECT id, link_id FROM pantry_items WHERE {own}", own_params).fetchall():
            if gone["link_id"] not in seen:
                cur = conn.execute("""UPDATE pantry_items SET packs = 0, open_g = NULL, updated_at = ?
                                      WHERE id = ? AND (packs != 0 OR open_g IS NOT NULL)""", (now, gone["id"]))
                emptied += cur.rowcount
    link = _stamp(conn, user.id, "grocy", synced=code is None)
    conn.commit()
    return {"added": added, "updated": updated, "emptied": emptied, "skipped": skipped, "error": code,
            "message": ERROR_TEXT.get(code) if code else None, "link": link}


@router.post("/tandoor/on-hand", response_model=OnHandOut)
def tandoor_on_hand(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    _require_on(request, conn)
    row = _require_row(conn, user.id, "tandoor")
    wanted: dict[str, tuple[str, bool]] = {}  # casefolded name → (name as written, on hand)
    where, params, _ = scope(conn, user.id)
    for item in conn.execute(f"SELECT name, packs, pack_g, open_g FROM pantry_items WHERE {where} ORDER BY id", params):
        has = bool(item["packs"]) or (item["open_g"] is not None and item["open_g"] > 0)
        key = item["name"].strip().casefold()
        name, before = wanted.get(key, (item["name"].strip(), False))
        wanted[key] = (name, before or has)
    if conn.in_transaction:
        conn.commit()
    names = list(wanted.values())[:MAX_NAMES]
    progress = {"matched": 0, "changed": 0, "not_found": []}

    def work(client: Tandoor) -> None:
        for name, has in names:
            food = client.find_food(name)
            if food is None:
                progress["not_found"].append(name)
                continue
            progress["matched"] += 1
            if bool(food.get("food_onhand")) != has:
                client.set_on_hand(int(food["id"]), has)
                progress["changed"] += 1

    _, code = _run(request, user.id, row, work)
    link = _stamp(conn, user.id, "tandoor", synced=code is None)
    conn.commit()
    return {**progress, "error": code, "message": ERROR_TEXT.get(code) if code else None, "link": link}


# --------------------------------------------------------------------------- #
# Taking stock out of Grocy (called by POST /api/pantry/use)
# --------------------------------------------------------------------------- #


def consume_in_grocy(request: Request, conn: sqlite3.Connection, user_id: int, used: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Take the grams used out of Grocy for items brought in from it in grams or kilograms. None when there is nothing to send."""
    if not used or not enabled(request, conn):
        return None
    row = row_of(conn, user_id, "grocy")
    if row is None:
        return None
    ids = [int(u["id"]) for u in used]
    marks = ",".join("?" * len(ids))
    linked = {r["id"]: r for r in conn.execute(
        f"""SELECT id, link_id, link_unit FROM pantry_items WHERE user_id = ? AND link_app = 'grocy' AND link_unit IN ('g', 'kg')
            AND id IN ({marks})""", (user_id, *ids))}
    sends = [(linked[u["id"]]["link_id"], grams_of(tenths(u["grams"])) / (1000 if linked[u["id"]]["link_unit"] == "kg" else 1))
             for u in used if u["id"] in linked]
    if not sends:
        return None
    if conn.in_transaction:
        conn.commit()
    done = {"sent": 0}

    def work(client: GrocyStock) -> None:
        for product_id, amount in sends:
            client.consume(product_id, amount)
            done["sent"] += 1

    _, code = _run(request, user_id, row, work, limited=False)  # never refuses: the pantry here has already changed
    return {"sent": done["sent"], "error": code, "message": ERROR_TEXT.get(code) if code else None}
