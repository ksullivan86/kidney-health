"""Photos of pantry items (design note 63; schema step 69).

An item shows the person's own photo of it, else the product's photo from Open Food Facts when its barcode has one. USDA has no photos.

* ``GET /api/pantry/photos?ids=a,b`` → ``{"photos": {id: base64 JPEG}}``, at most :data:`MAX_IDS`. An id is the start of the picture's
  SHA-256, so a page can keep a picture for as long as it is open. An id the person may not see is left out.
* ``GET /api/pantry/photos/foods`` → ``{"foods": [{"food_id", "name", "photo"}]}``: the foods other screens can show a photo for.
* ``POST /api/pantry/photos/find`` ``{"food_id"?}`` → ``{"found", "more", "wait"}``: fetches product photos nobody has asked for yet, a
  few at a time, for the pantry or for one food the person has. While ``more`` is true the app calls it again after ``wait`` seconds.
* ``PUT /api/pantry/{id}/photo`` ``{"jpeg": <base64>}`` and ``DELETE /api/pantry/{id}/photo`` → ``{"photo"}``, what the item shows now.
  Deleting the person's own photo brings the product's back; deleting that one hides it for this item.

Open Food Facts is asked, and its photos are shown, only for a person who turned on "Also use Open Food Facts" (owner, 2026-12-26: when it
is not picked it is never used). Each photo is fetched once for the server. A photo goes to no AI and is sent nowhere. Every item is
the person's or their household's (:func:`app.household.scope`); anyone else's is 404. The base64 is inside JSON so that the web app, the
demo and the iPhone app use the same routes.
"""
from __future__ import annotations

import base64
import binascii
import logging
import sqlite3
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Iterable

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from . import barcode, brand, foods, gtin, off
from .auth import clock
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .auth.ratelimit import register_limit
from .db import get_db, table_exists, utcnow
from .household import scope
from .imagecheck import CheckedImage, ImageRejected, check_jpeg

log = logging.getLogger(f"{brand.LOGGER_NAME}.pantry_photos")
router = APIRouter(prefix="/api/pantry", tags=["pantry"], dependencies=[Depends(current_user)])

MAX_PHOTO_BYTES = 120_000  # the page sends at most 400 px on the long side, about 25 KB
MAX_IDS = 16  # pictures in one answer
ID_CHARS = 16
FIND_AT_ONCE = 3  # products asked about in one request
ASK_AGAIN = timedelta(days=30)  # a product that had no photo
PAUSE_S = 600.0  # after Open Food Facts could not be reached
KEEP_FOR_SCANS = 3  # lookups a minute left for people who are scanning
WAIT_S = 30  # when only those are left

register_limit("pantry_photos", 120, 3600, "Too many photo lookups this hour. Try again later.")


class PhotoRef(BaseModel):
    id: str = Field(description="Names the picture for `GET /api/pantry/photos`. A new picture has a new id.")
    source: str = Field(description="`own` (the person's or their household's photo) or `off` (Open Food Facts).")
    url: str | None = Field(default=None, description="The product's page at Open Food Facts, for the credit.")


class PhotoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    jpeg: str = Field(max_length=(MAX_PHOTO_BYTES * 4) // 3 + 8)


class PhotoNow(BaseModel):
    photo: PhotoRef | None


class Photos(BaseModel):
    photos: dict[str, str]


class FoodPhoto(BaseModel):
    food_id: int
    name: str
    photo: str


class FoodPhotos(BaseModel):
    foods: list[FoodPhoto]


class FindIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    food_id: int | None = Field(default=None, ge=1, le=2**63 - 1)


class Found(BaseModel):
    found: int
    more: bool = Field(description="There are more to ask for: call again after `wait` seconds.")
    wait: int


# --------------------------------------------------------------------------- #
# Which photo an item or a food has
# --------------------------------------------------------------------------- #


def product_code(code: str | None) -> str | None:
    """The 14-digit form of a barcode that names a product, or None (an in-store code, a coupon, a mistyped number)."""
    try:
        code14 = gtin.normalize(code or "")
    except gtin.GtinError:
        return None
    return code14 if gtin.classify(code14) == "retail" else None


def _chunks(values: Iterable[Any], size: int = 500) -> Iterable[list[Any]]:
    items = list(values)
    for i in range(0, len(items), size):
        yield items[i:i + size]


def _select(conn: sqlite3.Connection, sql: str, values: Iterable[Any]) -> list[sqlite3.Row]:
    """``sql`` with ``{marks}`` for each run of ``values`` (SQLite limits how many a statement takes)."""
    return [row for part in _chunks(values) for row in conn.execute(sql.format(marks=",".join("?" * len(part))), part)]


@dataclass
class Shown:
    """The photos of some pantry rows: ``refs`` by item id, and the products nobody has asked about yet, in the rows' order."""

    refs: dict[int, dict[str, Any]]
    wanted: list[str]


def _products(conn: sqlite3.Connection, codes: Iterable[str]) -> dict[str, sqlite3.Row]:
    return {r["gtin"]: r for r in _select(conn, "SELECT gtin, status, photo_id, fetched_at FROM product_photos WHERE gtin IN ({marks})", set(codes))}


def _stale(row: sqlite3.Row | None) -> bool:
    """May this product be asked about? Not when it has a photo, or had none a short while ago."""
    if row is None:
        return True
    if row["status"] == "found":
        return False
    fetched = clock.parse(row["fetched_at"])
    return fetched is None or clock.now() - fetched >= ASK_AGAIN


def _product_ref(code14: str, photo_id: str) -> dict[str, Any]:
    return {"id": photo_id, "source": "off", "url": off.product_page(code14)}


def shown(conn: sqlite3.Connection, user_id: int, rows: list[sqlite3.Row]) -> Shown:
    """The photo of each of ``rows`` (``pantry_items`` rows the caller has checked the person may see)."""
    out = Shown({}, [])
    if not rows or not table_exists(conn, "pantry_photos"):
        return out
    own = {int(r["item_id"]): r["photo_id"] for r in
           _select(conn, "SELECT item_id, photo_id FROM pantry_photos WHERE item_id IN ({marks})", [int(r["id"]) for r in rows])}
    out.refs = {item_id: {"id": photo_id, "source": "own", "url": None} for item_id, photo_id in own.items() if photo_id}
    rest = [r for r in rows if int(r["id"]) not in own]  # a row with no photo: the person took the product's away
    if not rest or not foods.off_picked(conn, user_id):
        return out
    food_codes = {int(r["id"]): r["gtin"] for r in _select(
        conn, "SELECT id, gtin FROM foods WHERE gtin IS NOT NULL AND id IN ({marks})", {int(r["food_id"]) for r in rest if r["food_id"] is not None})}
    codes = {int(r["id"]): product_code(r["barcode"] or (food_codes.get(int(r["food_id"])) if r["food_id"] is not None else None)) for r in rest}
    known = _products(conn, [c for c in codes.values() if c])
    for item_id, code in codes.items():
        row = known.get(code) if code else None
        if row is not None and row["status"] == "found":
            out.refs[item_id] = _product_ref(code, row["photo_id"])
        elif code and _stale(row) and code not in out.wanted:
            out.wanted.append(code)
    return out


def _mine(conn: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    if not table_exists(conn, "pantry_items"):
        return []
    where, params, _ = scope(conn, user_id)
    return conn.execute(f"SELECT id, food_id, barcode FROM pantry_items WHERE {where} ORDER BY id", params).fetchall()


def _my_foods(conn: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    """The foods with a barcode that the person made, scanned or imported."""
    return conn.execute(
        """SELECT f.id, f.name, f.gtin FROM foods f WHERE f.gtin IS NOT NULL AND f.hidden = 0
             AND (f.owner_user_id = ? OR f.id IN (SELECT food_id FROM user_food_links WHERE user_id = ?))""",
        (int(user_id), int(user_id))).fetchall()


def food_photos(conn: sqlite3.Connection, user_id: int) -> dict[int, dict[str, Any]]:
    """``{food_id: {"name", "photo"}}``: a food in the pantry has its item's photo, an own one first; any other food the person has
    with a barcode has the product's."""
    out: dict[int, dict[str, Any]] = {}
    rows = _mine(conn, user_id)
    refs = shown(conn, user_id, rows).refs
    in_pantry = [r for r in rows if r["food_id"] is not None and int(r["id"]) in refs]
    names = {int(r["id"]): r["name"] for r in _select(conn, "SELECT id, name FROM foods WHERE id IN ({marks})", {int(r["food_id"]) for r in in_pantry})}
    for r in sorted(in_pantry, key=lambda r: refs[int(r["id"])]["source"] != "own"):
        food_id = int(r["food_id"])
        if food_id in names:
            out.setdefault(food_id, {"name": names[food_id], "photo": refs[int(r["id"])]["id"]})
    if foods.off_picked(conn, user_id):
        hidden = {int(r["food_id"]) for r in rows if r["food_id"] is not None and int(r["id"]) not in refs}
        mine = {int(r["id"]): (r["name"], product_code(r["gtin"])) for r in _my_foods(conn, user_id)}
        known = _products(conn, [code for _, code in mine.values() if code])
        for food_id, (name, code) in mine.items():
            row = known.get(code) if code else None
            if row is not None and row["status"] == "found" and food_id not in hidden:
                out.setdefault(food_id, {"name": name, "photo": row["photo_id"]})
    return out


# --------------------------------------------------------------------------- #
# Fetching a product's photo
# --------------------------------------------------------------------------- #


def _fetch(request: Request, conn: sqlite3.Connection, codes: list[str]) -> tuple[int, int | None]:
    """Ask Open Food Facts for up to :data:`FIND_AT_ONCE` of ``codes`` and keep the answers in one write. ``(found, seconds to wait
    before the next)``, None when Open Food Facts cannot be asked for now."""
    store = request.app.state.settings_store
    rt = barcode.runtime(request, int(store.get(conn, "food.off_rate_per_minute")))
    base = request.app.state.settings.off_base_url
    client = off.OffClient(base, request.app.version, str(store.get(conn, "food.off_contact")), transport=barcode.off_transport(),
                           allow_private=base.rstrip("/") != off.DEFAULT_BASE_URL, sleep=barcode.sleep)
    answers: list[tuple[str, CheckedImage | None]] = []
    wait: int | None = 0
    for code in codes[:FIND_AT_ONCE]:
        if clock.seconds() < rt.photos_paused_until:
            wait = None
            break
        if not rt.bucket.take_spare(KEEP_FOR_SCANS):
            wait = WAIT_S
            break
        with rt.lock_for(code):
            if not _stale(_products(conn, [code]).get(code)):
                continue  # someone else's request fetched it just now
            try:
                raw = client.fetch_photo(gtin.off_code(code), MAX_PHOTO_BYTES)
            except off.OffError as exc:
                log.info("a product photo could not be fetched: %s", exc.kind)
                if exc.kind == "rate_limited":
                    rt.bucket.pause(off.UPSTREAM_PAUSE_S)
                rt.photos_paused_until = clock.seconds() + PAUSE_S
                wait = None
                break
        photo = None
        if raw is not None:
            try:
                photo = check_jpeg(raw, max_bytes=MAX_PHOTO_BYTES)
            except ImageRejected as exc:
                log.info("a product photo was not used: %s", exc.reason)
        answers.append((code, photo))
    now = clock.now_iso()
    conn.executemany(
        """INSERT INTO product_photos (gtin, status, jpeg, photo_id, fetched_at) VALUES (?, ?, ?, ?, ?)
           ON CONFLICT (gtin) DO UPDATE SET status = excluded.status, jpeg = excluded.jpeg, photo_id = excluded.photo_id,
             fetched_at = excluded.fetched_at""",
        [(code, "found" if p else "none", p.data if p else None, p.sha256[:ID_CHARS] if p else None, now) for code, p in answers])
    conn.commit()
    return sum(1 for _, p in answers if p), wait


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #


@router.get("/photos", response_model=Photos)
def get_photos(user: CurrentUser, conn: sqlite3.Connection = Depends(get_db),
               ids: str = Query(min_length=1, max_length=(ID_CHARS + 1) * MAX_IDS, pattern=r"^[0-9a-f]+(,[0-9a-f]+)*$")) -> dict[str, Any]:
    asked = set(ids.split(",")[:MAX_IDS])
    rows = _mine(conn, user.id)
    may = {ref["id"] for ref in shown(conn, user.id, rows).refs.values()} | {f["photo"] for f in food_photos(conn, user.id).values()}
    out: dict[str, str] = {}
    for table in ("pantry_photos", "product_photos"):
        for row in _select(conn, f"SELECT photo_id, jpeg FROM {table} WHERE photo_id IN ({{marks}})", sorted((asked & may) - set(out))):
            out[row["photo_id"]] = base64.b64encode(row["jpeg"]).decode("ascii")
    return {"photos": out}


@router.get("/photos/foods", response_model=FoodPhotos)
def get_food_photos(user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    return {"foods": [{"food_id": food_id, **f} for food_id, f in sorted(food_photos(conn, user.id).items())]}


@router.post("/photos/find", response_model=Found)
def find_photos(body: FindIn, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    if not foods.off_picked(conn, user.id):
        return {"found": 0, "more": False, "wait": 0}
    if body.food_id is not None:
        code = next((product_code(r["gtin"]) for r in _my_foods(conn, user.id) if int(r["id"]) == body.food_id), None)
        wanted = [code] if code and _stale(_products(conn, [code]).get(code)) else []
    else:
        wanted = shown(conn, user.id, _mine(conn, user.id)).wanted
    if not wanted:
        return {"found": 0, "more": False, "wait": 0}
    request.app.state.auth.limits.take("pantry_photos", user.id)
    found, wait = _fetch(request, conn, wanted)
    return {"found": found, "more": wait is not None and (wait > 0 or len(wanted) > FIND_AT_ONCE), "wait": wait or 0}


def _item_or_404(conn: sqlite3.Connection, user_id: int, item_id: int) -> sqlite3.Row:
    row = None
    if table_exists(conn, "pantry_items"):
        where, params, _ = scope(conn, user_id)
        try:
            row = conn.execute(f"SELECT id, food_id, barcode FROM pantry_items WHERE id = ? AND {where}", (item_id, *params)).fetchone()
        except OverflowError:  # an id beyond SQLite's 64-bit INTEGER: no such row
            row = None
    if row is None:
        raise ApiProblem(404, "That pantry item was not found.")
    return row


def _keep(conn: sqlite3.Connection, item_id: int, photo: CheckedImage | None) -> None:
    conn.execute("INSERT OR REPLACE INTO pantry_photos (item_id, jpeg, photo_id, updated_at) VALUES (?, ?, ?, ?)",
                 (item_id, photo.data if photo else None, photo.sha256[:ID_CHARS] if photo else None, utcnow()))


@router.put("/{item_id}/photo", response_model=PhotoNow)
def put_photo(item_id: int, body: PhotoIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    row = _item_or_404(conn, user.id, item_id)
    try:
        photo = check_jpeg(base64.b64decode(body.jpeg, validate=True), max_bytes=MAX_PHOTO_BYTES)
    except ImageRejected as exc:
        raise ApiProblem(exc.status, str(exc), reason=exc.reason) from None
    except (binascii.Error, ValueError):
        raise ApiProblem(422, "The photo could not be read.", reason="not_base64") from None
    _keep(conn, item_id, photo)
    conn.commit()
    return {"photo": shown(conn, user.id, [row]).refs.get(item_id)}


@router.delete("/{item_id}/photo", response_model=PhotoNow)
def delete_photo(item_id: int, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    row = _item_or_404(conn, user.id, item_id)
    now = shown(conn, user.id, [row]).refs.get(item_id)
    if now is not None and now["source"] == "own":
        conn.execute("DELETE FROM pantry_photos WHERE item_id = ?", (item_id,))  # _item_or_404 checked the scope
    elif now is not None:
        _keep(conn, item_id, None)
    conn.commit()
    return {"photo": shown(conn, user.id, [row]).refs.get(item_id)}
