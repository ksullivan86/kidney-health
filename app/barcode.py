"""``POST /api/foods/barcode``: a barcode becomes a food (note 03 R1, R4, R6, §9).

The phone decodes the barcode and sends only the digits. The lookup, in order:

1. **Normalise and classify** (:mod:`app.gtin`): a bad check digit, an in-store code for weighed food,
   a book, magazine or coupon answers 400 before anything else happens.
2. **The person's own data**: their own custom food with that barcode, then a shared USDA food they already scanned or
   imported. Answered as is (``refresh`` asks the providers again). A shared Open Food Facts food they have, or
   their own copy of one that was never edited, is checked with USDA first: when USDA has the product, its food takes the
   place of that one (:func:`replace_off_food`).
3. **Providers**, after the per-person limit (60 lookups an hour), USDA first (owner, 2026-12-25):

   * **USDA FoodData Central Branded**, when a USDA key is available to the person (``food.usda_branded_barcode``).
     Up to three searches (12, 13 and 14 digits), an exact ``gtinUpc`` match, then the record (note 03 R4). A product
     with nutrition facts there is the answer, and Open Food Facts is not asked. A failed call is made once more; after a second failure USDA is
     left alone for :data:`USDA_PAUSE_S`, so a scan does not wait for it each time.
   * **Open Food Facts**, the backup, when USDA has no answer or cannot be asked, and only when the admin turned it on
     (``food.off_enabled``, off by default) **and** the person agreed (``food.off_consent``). The instance-wide cache
     (``barcode_cache``) answers first; a found product is kept until a refresh (at most once per product per day), a
     miss for ``food.barcode_negative_ttl_hours``. A real request takes a token from the server-wide bucket
     (``food.off_rate_per_minute``); an empty bucket is a 429, never a silent queue. Its answers carry a ``warning``
     (:func:`app.off.warning`) that says so, and why USDA did not answer. It never stops the food from being logged.
   * The two are never mixed: a value USDA does not list stays unknown.

4. The result is stored as **one shared, read-only row** (an ``off`` row per barcode, or the ``usda``
   row of the record), linked to the person so it appears in their food search, and answered with
   its attribution.

**Privacy** (note 03 §9 B7, B8): a found product is always ``200`` whether it came from the cache or
not (no "someone else scanned this" signal); shared rows and cached products are given to a person
only when they could have fetched them themselves at that moment (provider on and usable for them)
or already have them; nobody else's custom food is ever matched. Which products a person scanned is
their ``user_food_links`` row; the cache holds only product data. What remains is a timing difference
between a cache hit and an upstream call, documented as accepted.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
import weakref
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, Literal, Mapping

import httpx2
from fastapi import APIRouter, Depends, Request

from . import brand
from . import credentials, foods, off
from .auth import clock
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .auth.ratelimit import register_limit
from .db import get_db, table_exists
from .foods import Provenance, UsdaError, UsdaMapped
from .gtin import GtinError, classify, normalize, off_code
from .models import BarcodeLookup, BarcodeResult
from .nutrients import NUTRIENT_KEYS, as_printed

log = logging.getLogger(f"{brand.LOGGER_NAME}.barcode")
router = APIRouter(prefix="/api/foods", tags=["barcode"], dependencies=[Depends(current_user)])

LABEL_RETRY = timedelta(minutes=10)  # when Open Food Facts did not give the numbers for one serving
REFRESH_AFTER = timedelta(hours=24)  # a found product is asked again at most once a day (note 03 R3)
PURGE_EVERY = timedelta(hours=24)  # negative cache rows past their TTL are purged daily (§9 B11)
LOOKUPS_PER_HOUR = 60  # per person (note 03 R3)
USDA_PAUSE_S = 30.0  # after two failed USDA calls in a row

register_limit(
    "barcode", LOOKUPS_PER_HOUR, 3600,
    "Too many barcode lookups this hour. Try again later, or enter the food from its label.",
)

CLASS_MESSAGES: dict[str, str] = {
    "restricted": "This is a store barcode for a weighed or in-store item (deli, meat, produce). It is only unique "
                  "inside one shop, so it is not looked up. Enter the food from its label instead.",
    "isbn": "This is a book's barcode (ISBN), not a food.",
    "issn": "This is a magazine's barcode (ISSN), not a food.",
    "coupon": "This is a coupon or receipt barcode, not a food.",
    "reserved": "This barcode uses a number range that is not given to products.",
}
NOT_FOUND = "No product with this barcode in {where}. Enter it from the label; the app keeps the barcode for next time."
SOURCE_NAMES = {"off": "Open Food Facts", "usda": "USDA FoodData Central"}
NO_NUTRITION = "Open Food Facts knows this product but has no nutrition facts for it. Enter them from the label."
NO_NUTRITION_USDA = "USDA knows this product but has no nutrition facts for it. Enter them from the label."
NO_SERVING_WEIGHT = ("Open Food Facts lists this product's values per serving but not how much a serving weighs, so they "
                     "cannot be used. Enter them from the label.")
UNREACHABLE = "The food databases could not be reached just now. Try again in a minute, or enter the food from its label."
USDA_NOT_FOUND = "USDA does not list this barcode. Add it from its label, once: the app keeps the barcode for next time."
USDA_UNREACHABLE = "USDA could not be reached just now, so this barcode was not looked up. Try again in a minute, or add it from its label."
LOOKUPS_OFF = ("Barcode lookups are switched off on this server. Enter the food from its label, or ask your admin to "
               "turn on Open Food Facts lookups in Settings.")


# --------------------------------------------------------------------------- #
# Hooks (tests replace them) and per-app state
# --------------------------------------------------------------------------- #


def off_transport() -> httpx2.BaseTransport | None:
    """The transport for Open Food Facts requests; ``None`` = the SSRF-checked network transport."""
    return None


def sleep(seconds: float) -> None:
    """Wait before the single retry after an Open Food Facts 503 (tests make it instant)."""
    time.sleep(seconds)


class Runtime:
    """Per-app state: the server-wide token bucket, per-barcode locks, the last purge, a pause after USDA failed."""

    def __init__(self, rate_per_minute: int) -> None:
        self.bucket = off.TokenBucket(rate_per_minute)
        self.last_purge: float = 0.0
        self.usda_paused_until: float = 0.0
        self.photos_paused_until: float = 0.0  # app/pantry_photos.py
        self._locks: weakref.WeakValueDictionary[str, threading.Lock] = weakref.WeakValueDictionary()
        self._guard = threading.Lock()

    def lock_for(self, gtin14: str) -> threading.Lock:
        """One lock per barcode: two people scanning the same new product share one upstream call."""
        with self._guard:
            lock = self._locks.get(gtin14)
            if lock is None:
                lock = threading.Lock()
                self._locks[gtin14] = lock
            return lock


_runtime_guard = threading.Lock()


def runtime(request: Request, rate_per_minute: int) -> Runtime:
    with _runtime_guard:
        state = getattr(request.app.state, "barcode", None)
        if state is None:
            state = request.app.state.barcode = Runtime(rate_per_minute)
    if state.bucket.rate != rate_per_minute:
        state.bucket.set_rate(rate_per_minute)
    return state


# --------------------------------------------------------------------------- #
# The cache
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class CacheRow:
    status: Literal["found", "not_found", "no_nutrition"]
    payload: dict[str, Any] | None
    fetched_at: str

    def age(self) -> timedelta:
        fetched = clock.parse(self.fetched_at)
        return clock.now() - fetched if fetched else timedelta.max


def cache_get(conn: sqlite3.Connection, gtin14: str, provider: str) -> CacheRow | None:
    row = conn.execute(
        "SELECT status, payload_json, fetched_at FROM barcode_cache WHERE gtin = ? AND provider = ?", (gtin14, provider)
    ).fetchone()
    if row is None:
        return None
    try:
        payload = json.loads(row["payload_json"]) if row["payload_json"] else None
    except json.JSONDecodeError:
        log.warning("barcode cache row for a %s product is unreadable; asking again", provider)
        return None
    return CacheRow(row["status"], payload if isinstance(payload, dict) else None, row["fetched_at"])


def cache_put(conn: sqlite3.Connection, gtin14: str, provider: str, status: str, payload: Mapping[str, Any] | None) -> str:
    fetched_at = clock.now_iso()
    conn.execute(
        """INSERT INTO barcode_cache (gtin, provider, status, payload_json, fetched_at) VALUES (?, ?, ?, ?, ?)
           ON CONFLICT (gtin, provider) DO UPDATE SET status = excluded.status, payload_json = excluded.payload_json,
             fetched_at = excluded.fetched_at""",
        (gtin14, provider, status, json.dumps(payload, ensure_ascii=False, separators=(",", ":")) if payload else None, fetched_at),
    )
    return fetched_at


def purge_negative(conn: sqlite3.Connection, ttl_hours: int) -> int:
    """Delete ``not_found`` / ``no_nutrition`` rows older than the TTL (note 03 §9 B11); returns the count."""
    cutoff = clock.iso(clock.now() - timedelta(hours=ttl_hours))
    cur = conn.execute("DELETE FROM barcode_cache WHERE status != 'found' AND fetched_at < ?", (cutoff,))
    return cur.rowcount or 0


def _maybe_purge(conn: sqlite3.Connection, rt: Runtime, ttl_hours: int) -> None:
    now = clock.seconds()
    if now - rt.last_purge < PURGE_EVERY.total_seconds():
        return
    rt.last_purge = now
    removed = purge_negative(conn, ttl_hours)
    conn.commit()
    if removed:
        log.info("barcode cache: removed %d expired 'not found' entries", removed)


# --------------------------------------------------------------------------- #
# Provider steps
# --------------------------------------------------------------------------- #

OffStatus = Literal["found", "no_nutrition", "not_found", "skipped", "disabled", "consent_required", "paced", "error"]
UsdaStatus = Literal["found", "no_nutrition", "not_found", "skipped", "disabled", "unavailable", "paced", "error"]


@dataclass
class OffOutcome:
    status: OffStatus
    mapped: off.Mapped | None = None
    fetched_at: str | None = None
    retry_after: int = 0


@dataclass
class UsdaOutcome:
    status: UsdaStatus
    fdc_id: int | None = None
    mapped: UsdaMapped | None = None
    fetched_at: str | None = None
    reason: str | None = None  # why USDA was unavailable (credential reasons) or the error detail
    retry_after: int = 0


def _off_status_of(mapped: off.Mapped) -> OffStatus:
    return "no_nutrition" if mapped.status == "no_nutrition" else "found"


def _label_owed(cached: CacheRow) -> bool:
    """A US or Canadian product kept from before the label's own numbers were asked for (:func:`app.off.wants_serving`)."""
    payload = cached.payload
    return (cached.status == "found" and payload is not None and not payload.get("label_asked") and off.wants_serving(payload)
            and cached.age() >= LABEL_RETRY)


def ask_again(conn: sqlite3.Connection, row: sqlite3.Row, gtin14: str) -> bool:
    """Should a scan of this saved Open Food Facts food ask there again? Yes when its numbers may be wrong or incomplete."""
    if row["source"] != "off":
        return False
    cached = cache_get(conn, gtin14, "off")
    if cached is None:
        return False
    doubted = any(code.startswith(DOUBTS) for code in foods.parse_list(row["quality_json"]))
    return _label_owed(cached) or (doubted and cached.age() >= REFRESH_AFTER)


def off_step(conn: sqlite3.Connection, ctx: "Ctx", gtin14: str) -> OffOutcome:
    if not ctx.off_enabled:
        return OffOutcome("disabled")
    if not ctx.off_consent:  # this person did not pick Open Food Facts: it is not asked, not even as the backup
        return OffOutcome("consent_required")
    cached = cache_get(conn, gtin14, "off")
    if cached is not None:
        # At most once a day per product, except that one saved before the label's own column was read is asked about now.
        may_refresh = ctx.refresh and (cached.age() >= REFRESH_AFTER or _label_owed(cached))
        if cached.status == "found" and cached.payload is not None and not may_refresh:
            mapped = off.map_product(cached.payload, gtin14)
            return OffOutcome(_off_status_of(mapped), mapped, cached.fetched_at)
        negative_fresh = cached.status != "found" and cached.age() < timedelta(hours=ctx.negative_ttl_hours)
        if negative_fresh and not may_refresh:
            if cached.status == "no_nutrition" and cached.payload:
                return OffOutcome("no_nutrition", off.map_product(cached.payload, gtin14), cached.fetched_at)
            return OffOutcome("not_found", fetched_at=cached.fetched_at)
    wait = ctx.runtime.bucket.take()
    if wait:
        return OffOutcome("paced", retry_after=wait)
    client = off.OffClient(
        ctx.off_base_url, ctx.app_version, ctx.off_contact, transport=off_transport(),
        allow_private=ctx.off_base_url.rstrip("/") != off.DEFAULT_BASE_URL, sleep=sleep,
    )
    try:
        result = client.fetch(off_code(gtin14))
    except off.OffError as exc:
        log.warning("Open Food Facts lookup failed: %s", exc.kind)
        if exc.kind == "rate_limited":
            ctx.runtime.bucket.pause(off.UPSTREAM_PAUSE_S)
            return OffOutcome("paced", retry_after=off.UPSTREAM_PAUSE_S)
        return OffOutcome("error")
    if result.status == "not_found":
        fetched_at = cache_put(conn, gtin14, "off", "not_found", None)
        return OffOutcome("not_found", fetched_at=fetched_at)
    product = off.trim_product(result.product or {})
    if off.wants_serving(product) and not ctx.runtime.bucket.take():
        nutrition = client.fetch_label(off_code(gtin14))
        if nutrition is not None:
            product = {**product, "nutrition": {**nutrition, "aggregated_set": None}, "label_asked": True}
    trimmed = off.trim_product(product)
    mapped = off.map_product(trimmed, gtin14)
    fetched_at = cache_put(conn, gtin14, "off", mapped.status, trimmed)
    return OffOutcome(_off_status_of(mapped), mapped, fetched_at)


MACROS = ("calories_kcal", "carbs_g", "protein_g", "fat_g")


def _usda_found(fdc_id: int, mapped: UsdaMapped, fetched_at: str | None) -> UsdaOutcome:
    """``found``, or ``no_nutrition`` for a record that lists no calories, carbohydrate, protein or fat."""
    usable = any(mapped.kwargs["nutrients"].get(key) is not None for key in MACROS)
    return UsdaOutcome("found" if usable else "no_nutrition", fdc_id, mapped, fetched_at)


def usda_unavailable_reason(conn: sqlite3.Connection, request: Request, user: Any) -> str | None:
    """Why this person has no USDA key to use, without counting a request (``None`` = a key is there)."""
    auth = request.app.state.auth
    store = auth.store
    keyring = auth.require_keyring()
    if store.get(conn, "providers.usda.user_keys_allowed"):
        own = credentials.secret_status(conn, keyring, "usda", owner_user_id=user.id)
        if own.get("set"):
            return "own_key_unreadable" if own.get("status") == "unreadable" else None
    shared = credentials.shared_status(conn, keyring, request.app.state.settings, "usda")
    if not shared.get("set") or shared.get("status") == "unreadable":
        return "not_configured"
    if not user.can_use_shared or not store.get(conn, "providers.usda.shared_enabled"):
        return "not_allowed"
    return None


def providers_available(conn: sqlite3.Connection, request: Request, user: Any) -> dict[str, bool]:
    """Which lookup sources this person can use right now, without counting a lookup: ``off`` (Open Food Facts: the admin switch
    ``food.off_enabled`` and the person's own ``food.off_consent``) and ``usda`` (``food.usda_branded_barcode`` and a USDA key
    usable by them, :func:`usda_unavailable_reason`). The switches :func:`lookup` reads; ``GET /api/meta`` reports the answer.
    A person's own foods and foods they already have are found without either."""
    store = request.app.state.settings_store
    return {
        "off": bool(store.get(conn, "food.off_enabled")) and bool(store.get(conn, "food.off_consent", user.id)),
        "usda": bool(store.get(conn, "food.usda_branded_barcode")) and usda_unavailable_reason(conn, request, user) is None,
    }


def _trim_usda_record(record: Mapping[str, Any]) -> dict[str, Any]:
    """The cached copy of a FoodData Central record: only what :func:`app.foods.map_usda_record` reads."""
    keep = ("description", "brandOwner", "brandName", "foodCategory", "brandedFoodCategory", "gtinUpc", "ingredients",
            "servingSize", "servingSizeUnit", "householdServingFullText", "labelNutrients", "foodPortions", "dataType", "packageWeight")
    out = {k: record[k] for k in keep if k in record}
    nutrients = []
    for item in record.get("foodNutrients") or []:
        if not isinstance(item, Mapping):
            continue
        nutrient = item.get("nutrient") if isinstance(item.get("nutrient"), Mapping) else {}
        numbers = {str(nutrient.get("number") or ""), str(nutrient.get("id") or ""), str(item.get("nutrientNumber") or ""),
                   str(item.get("nutrientId") or "")}
        if numbers & set(foods.USDA_NUTRIENT_NUMBERS):
            nutrients.append({"nutrient": {"number": nutrient.get("number"), "id": nutrient.get("id")},
                              "nutrientNumber": item.get("nutrientNumber"), "nutrientId": item.get("nutrientId"),
                              "amount": item.get("amount", item.get("value"))})
    out["foodNutrients"] = nutrients
    return out


def _cached_fdc_id(cached: CacheRow) -> int | None:
    """The FoodData Central id of a cached ``found`` record, or ``None`` when the row is unusable."""
    try:
        fdc_id = int((cached.payload or {}).get("fdc_id") or 0)
    except (TypeError, ValueError, OverflowError):
        return None
    return fdc_id if 0 < fdc_id < 2**63 and isinstance((cached.payload or {}).get("record"), dict) else None


def _cached_usda(cached: CacheRow, fdc_id: int) -> UsdaMapped | None:
    """The cached record mapped, or None when it cannot be read (a record cached before such records were refused)."""
    try:
        return foods.map_usda_answer((cached.payload or {}).get("record") or {}, fdc_id)
    except UsdaError:
        return None


def usda_step(conn: sqlite3.Connection, ctx: "Ctx", gtin14: str) -> UsdaOutcome:
    if not ctx.usda_branded:
        return UsdaOutcome("disabled")
    reason = usda_unavailable_reason(conn, ctx.request, ctx.user)
    if reason is not None:
        return UsdaOutcome("unavailable", reason=reason)
    cached = cache_get(conn, gtin14, "usda")
    if cached is not None:
        stale = ctx.refresh and cached.age() >= REFRESH_AFTER
        fdc_id = _cached_fdc_id(cached)
        mapped = _cached_usda(cached, fdc_id) if cached.status == "found" and fdc_id and not stale else None
        if mapped is not None:
            return _usda_found(fdc_id, mapped, cached.fetched_at)
        if cached.status == "not_found" and cached.age() < timedelta(hours=ctx.negative_ttl_hours) and not stale:
            return UsdaOutcome("not_found", fetched_at=cached.fetched_at)
    if clock.seconds() < ctx.runtime.usda_paused_until:
        return UsdaOutcome("error", reason="error")
    try:
        cred = foods.usda_credential(ctx.request, conn, ctx.user.id, ctx.user.can_use_shared)
    except ApiProblem as exc:
        if exc.status == 429:
            return UsdaOutcome("paced", reason="paused", retry_after=int(exc.headers.get("Retry-After", "60")))
        return UsdaOutcome("unavailable", reason=str(exc.extra.get("reason") or "not_configured"))
    def find() -> tuple[int, dict[str, Any]] | None:
        return foods.usda_find_by_gtin(gtin14, cred.api_key, guard=foods.guard_id(cred, ctx.user.id), own_key=cred.scope == "own")

    try:
        try:
            hit = find()
        except UsdaError as exc:
            if exc.status in (429, 503):
                raise
            hit = find()  # USDA is sometimes slow: one failed answer must not send the person to Open Food Facts
    except UsdaError as exc:
        log.warning("USDA branded lookup failed: HTTP %d", exc.status)
        if exc.status == 429:
            return UsdaOutcome("paced", reason="rate_limited", retry_after=3600)
        if exc.status == 503:
            return UsdaOutcome("unavailable", reason="rejected")
        ctx.runtime.usda_paused_until = clock.seconds() + USDA_PAUSE_S
        return UsdaOutcome("error", reason="error")
    if hit is None:
        fetched_at = cache_put(conn, gtin14, "usda", "not_found", None)
        return UsdaOutcome("not_found", fetched_at=fetched_at)
    fdc_id, record = hit
    try:
        trimmed = _trim_usda_record(record)
        mapped = foods.map_usda_answer(trimmed, fdc_id)
    except (UsdaError, *foods.WRONG_SHAPE):  # an answer of the wrong shape is a failed lookup, and is not kept
        log.warning("USDA branded record %d could not be read", fdc_id)
        return UsdaOutcome("error", reason="error")
    fetched_at = cache_put(conn, gtin14, "usda", "found", {"fdc_id": fdc_id, "record": trimmed})
    return _usda_found(fdc_id, mapped, fetched_at)


# --------------------------------------------------------------------------- #
# The food to store (pure)
# --------------------------------------------------------------------------- #


@dataclass
class Assembled:
    """The food to store: which shared row, its values and provenance, and the attributions."""

    source: Literal["off", "usda"]
    kwargs: dict[str, Any]
    provenance: Provenance
    fdc_id: int | None = None
    attributions: list[dict[str, str]] = field(default_factory=list)


def off_attribution(gtin14: str) -> dict[str, str]:
    return {"text": off.ATTRIBUTION_TEXT, "url": off.product_page(gtin14), "license": off.LICENSE}


def usda_attribution() -> dict[str, str]:
    return {"text": foods.USDA_ATTRIBUTION_TEXT, "url": foods.USDA_HOME_URL, "license": foods.USDA_LICENSE}


def assemble(gtin14: str, off_outcome: OffOutcome, usda_outcome: UsdaOutcome) -> Assembled | None:
    """The food to store: USDA's when it has the product, else Open Food Facts'. ``None`` when neither has a usable one."""
    um = usda_outcome.mapped if usda_outcome.status == "found" else None
    if um is not None:
        return Assembled(
            "usda", dict(um.kwargs),
            Provenance(gtin=gtin14, source_url=foods.USDA_HOME_URL, source_license=foods.USDA_LICENSE,
                       retrieved_at=usda_outcome.fetched_at, ingredients_text=um.ingredients_text,
                       additives=tuple(um.additives), quality=tuple(um.quality)),
            fdc_id=usda_outcome.fdc_id, attributions=[usda_attribution()],
        )
    om = off_outcome.mapped if off_outcome.status == "found" else None
    if om is None:
        return None
    return Assembled(
        "off", om.food_kwargs(),
        Provenance(gtin=gtin14, source_url=off.product_page(gtin14), source_license=off.LICENSE,
                   retrieved_at=off_outcome.fetched_at, ingredients_text=om.ingredients_text,
                   additives=tuple(om.additives), quality=tuple(om.quality)),
        attributions=[off_attribution(gtin14)],
    )


# --------------------------------------------------------------------------- #
# Storing
# --------------------------------------------------------------------------- #


def store(conn: sqlite3.Connection, assembled: Assembled) -> int:
    """Upsert the one shared row: the ``off`` row for the barcode, or the ``usda`` row of the record."""
    if assembled.source == "usda":
        if not assembled.fdc_id:
            raise ValueError("a USDA product needs its FoodData Central id")
        return foods.upsert_usda_food(conn, assembled.fdc_id, assembled.kwargs, assembled.provenance)
    gtin14 = assembled.provenance.gtin
    existing = conn.execute("SELECT id FROM foods WHERE source = 'off' AND gtin = ?", (gtin14,)).fetchone()
    if existing is None:
        try:
            return foods.insert_food(conn, source="off", provenance=assembled.provenance, **assembled.kwargs)
        except sqlite3.IntegrityError:  # another request stored it a moment ago
            existing = conn.execute("SELECT id FROM foods WHERE source = 'off' AND gtin = ?", (gtin14,)).fetchone()
            if existing is None:
                raise
    foods.update_food_row(conn, existing["id"], hidden=False, provenance=assembled.provenance, **assembled.kwargs)
    return int(existing["id"])


def mixed(row: Mapping[str, Any]) -> bool:
    """A USDA food with Open Food Facts' numbers in it. Versions before 0.34 saved these (:func:`separate_sources`)."""
    return row["source"] == "usda" and "ODbL-1.0" in (row["source_license"] or "")


def from_off(row: Mapping[str, Any]) -> bool:
    """Whether a saved food holds Open Food Facts' data the person never corrected. It is never the last word on a scan: USDA is
    asked again, and a person who did not pick Open Food Facts does not get it."""
    return row["source"] == "off" or mixed(row) or off_copy(row)


def off_copy(row: Mapping[str, Any]) -> bool:
    """A person's own food that is Open Food Facts' data as it came: it carries that licence and was never edited."""
    return row["source"] == "custom" and "ODbL-1.0" in (row["source_license"] or "") and row["created_at"] == row["updated_at"]


def replace_off_copy(conn: sqlite3.Connection, user_id: int, old_id: int, food_id: int) -> None:
    """As :func:`replace_off_food`, for one person's own copy (:func:`off_copy`)."""
    foods.link_food(conn, user_id, food_id)
    if table_exists(conn, "pantry_items"):
        conn.execute("UPDATE pantry_items SET food_id = ? WHERE food_id = ?", (food_id, old_id))
    conn.execute("UPDATE foods SET hidden = 1, updated_at = ? WHERE id = ? AND owner_user_id = ?", (clock.now_iso(), old_id, user_id))


def replace_off_food(conn: sqlite3.Connection, gtin14: str, food_id: int) -> None:
    """USDA's food ``food_id`` takes the place of the shared foods of the same barcode that hold Open Food Facts' data: everyone
    who had one gets this one, their pantry counts this one, and the old row leaves the lists. The old row stays readable by
    id, so past entries and saved meals keep the values they were logged with. No commit."""
    rows = conn.execute("""SELECT id FROM foods WHERE gtin = ? AND owner_user_id IS NULL AND hidden = 0 AND id != ?
                           AND (source = 'off' OR (source = 'usda' AND source_license LIKE '%ODbL-1.0%'))""", (gtin14, food_id)).fetchall()
    for old in rows:
        conn.execute("""INSERT OR IGNORE INTO user_food_links (user_id, food_id, created_at)
                        SELECT user_id, ?, ? FROM user_food_links WHERE food_id = ?""", (food_id, clock.now_iso(), old["id"]))
        if table_exists(conn, "pantry_items"):
            conn.execute("UPDATE pantry_items SET food_id = ? WHERE food_id = ?", (food_id, old["id"]))
        conn.execute("UPDATE foods SET hidden = 1, updated_at = ? WHERE id = ?", (clock.now_iso(), old["id"]))


# Quality codes and flags that only Open Food Facts' data gives a food.
OFF_QUALITY = ("crowd_sourced", "carbs_available", "sodium_from_salt", "prepared_values", "no_serving", "serving_weight_unknown")


def separate_sources(conn: sqlite3.Connection) -> int:
    """Put right the foods that versions before 0.34 saved with both sources' numbers in one food (owner, 2026-12-26), and use USDA's
    food where the server already holds USDA's answer for an Open Food Facts one. Without the network: from ``barcode_cache``, else
    by taking out the numbers marked as Open Food Facts'. Foods a person corrected and everything already logged stay as they are.
    Runs at each start; a second run finds nothing. Returns how many foods changed. Commits."""
    changed = 0
    rows = conn.execute("""SELECT * FROM foods WHERE hidden = 0 AND source_license LIKE '%ODbL-1.0%' AND gtin IS NOT NULL
                           ORDER BY source = 'custom', id""").fetchall()
    for row in rows:
        if not from_off(row):
            continue  # the person's own numbers
        cached = cache_get(conn, row["gtin"], "usda")
        fdc_id = _cached_fdc_id(cached) if cached is not None and cached.status == "found" else None
        mapped = _cached_usda(cached, fdc_id) if cached is not None and fdc_id else None
        usda = _usda_found(fdc_id, mapped, cached.fetched_at) if cached is not None and fdc_id and mapped is not None else UsdaOutcome("not_found")
        assembled = assemble(row["gtin"], OffOutcome("skipped"), usda)
        if assembled is not None:
            food_id = store(conn, assembled)
            replace_off_food(conn, row["gtin"], food_id)
            if row["source"] == "custom":
                replace_off_copy(conn, int(row["owner_user_id"]), int(row["id"]), food_id)
        elif mixed(row):
            _take_out_off(conn, row)
        else:
            continue
        changed += 1
    conn.commit()
    return changed


def recheck_printed(conn: sqlite3.Connection) -> int:
    """Give the packaged foods saved before :func:`app.nutrients.as_printed` existed the numbers their labels print: USDA's branded
    foods, and Open Food Facts' US ones. Foods a person corrected and entries already logged stay as they are. Runs at each start,
    after :func:`recheck_off`; a second run finds nothing. Returns how many foods changed. Commits."""
    changed = 0
    for row in conn.execute("SELECT * FROM foods WHERE source IN ('off', 'usda') AND gtin IS NOT NULL AND hidden = 0").fetchall():
        codes = foods.parse_list(row["quality_json"])
        if {"no_serving", "prepared_values", "carbs_available"}.intersection(codes):
            continue
        before = {key: row[key] for key in NUTRIENT_KEYS}
        after = as_printed(before)
        size = foods.container_ml(row["serving_g"], row["serving_desc"]) if row["source"] == "usda" and "ml_as_g" in codes else None
        if after == before and not size:
            continue
        if size and after["fluid_ml"] == row["serving_g"]:
            after["fluid_ml"] = size[0]
        conn.execute(f"UPDATE foods SET {', '.join(f'{key} = ?' for key in NUTRIENT_KEYS)}, serving_g = ?, serving_desc = ?, "
                     "updated_at = ? WHERE id = ?",
                     (*(after[key] for key in NUTRIENT_KEYS), *(size or (row["serving_g"], row["serving_desc"])), clock.now_iso(), row["id"]))
        changed += 1
    conn.commit()
    return changed


def recheck_brands(conn: sqlite3.Connection) -> int:
    """Give USDA's packaged foods saved before :func:`app.foods.brand_of` the brand on the package, from the answer kept in
    ``barcode_cache``. Runs at each start; a second run finds nothing. Returns how many foods changed. Commits."""
    changed = 0
    for row in conn.execute("SELECT id, fdc_id, gtin, brand FROM foods WHERE source = 'usda' AND gtin IS NOT NULL AND hidden = 0").fetchall():
        cached = cache_get(conn, row["gtin"], "usda")
        if cached is None or cached.status != "found" or _cached_fdc_id(cached) != row["fdc_id"]:
            continue
        name = foods.clean_label(foods.brand_of((cached.payload or {})["record"]), max_len=200)
        if name and name != row["brand"]:
            conn.execute("UPDATE foods SET brand = ?, updated_at = ? WHERE id = ?", (name, clock.now_iso(), row["id"]))
            changed += 1
    conn.commit()
    return changed


# Codes for numbers Open Food Facts seems to have wrong. A scan asks about such a food again, a day later at the earliest.
DOUBTS = ("whole_serving", "per_serving", "sodium_zero", "two_amounts")


def recheck_off(conn: sqlite3.Connection) -> int:
    """Look again at the Open Food Facts foods saved before :func:`app.off.doubtful` existed, and make the numbers that were
    probably typed wrong right, or unknown. Entries already logged keep theirs. Runs at each start; a second run finds nothing. A stored
    number is a whole mg, which is only exact enough for servings of 100 g and up; a smaller one is checked at its next scan.
    Returns how many foods changed. Commits."""
    changed = 0
    for row in conn.execute("SELECT * FROM foods WHERE source = 'off' AND hidden = 0 AND serving_g >= 100").fetchall():
        codes = foods.parse_list(row["quality_json"])
        if {"no_serving", "prepared_values"}.intersection(codes) or any(c.startswith(DOUBTS) for c in codes):
            continue
        nutrients = {key: row[key] for key in NUTRIENT_KEYS}
        doubts = off.doubtful(nutrients, row["serving_g"], row["ingredients_text"], "carbs_available" not in codes)
        if not doubts:
            continue
        doubts = off.settle(nutrients, doubts, row["serving_g"])
        codes += doubts + [code for code, key in (("potassium_unknown", "potassium_mg"), ("phosphorus_unknown", "phosphorus_mg"))
                           if nutrients[key] is None and code not in codes]
        conn.execute(f"UPDATE foods SET {', '.join(f'{key} = ?' for key in NUTRIENT_KEYS)}, quality_json = ?, updated_at = ? WHERE id = ?",
                     (*(nutrients[key] for key in NUTRIENT_KEYS), json.dumps(codes), clock.now_iso(), row["id"]))
        changed += 1
    conn.commit()
    return changed


def _take_out_off(conn: sqlite3.Connection, row: sqlite3.Row) -> None:
    """A mixed USDA food with no cached USDA answer: the numbers filled in from Open Food Facts become unknown."""
    try:
        codes = [str(q) for q in json.loads(row["quality_json"] or "[]")]
    except (TypeError, ValueError):
        codes = []
    filled = [q.partition(":")[2] for q in codes if q.startswith("filled_from_off:")]
    sets = [f"{key} = NULL" for key in NUTRIENT_KEYS if key in filled]
    keep = [q for q in codes if not q.startswith("filled_from_") and q not in OFF_QUALITY]
    keep += [code for code, key in (("potassium_unknown", "potassium_mg"), ("phosphorus_unknown", "phosphorus_mg"))
             if key in filled and code not in keep]
    conn.execute(f"UPDATE foods SET {''.join(s + ', ' for s in sets)}quality_json = ?, source_license = ?, source_url = ?, updated_at = ? WHERE id = ?",
                 (json.dumps(keep), foods.USDA_LICENSE, foods.USDA_HOME_URL, clock.now_iso(), row["id"]))


# --------------------------------------------------------------------------- #
# The route
# --------------------------------------------------------------------------- #


@dataclass
class Ctx:
    request: Request
    user: Any
    runtime: Runtime
    off_enabled: bool
    off_consent: bool
    off_base_url: str
    off_contact: str
    app_version: str
    usda_branded: bool
    negative_ttl_hours: int
    refresh: bool


def _result(conn: sqlite3.Connection, food_id: int, gtin14: str, source: str, attributions: list[dict[str, str]],
            usda: str | None = None, off_on: bool = False) -> dict[str, Any]:
    """``usda``: what USDA said (``checked["usda"]``), for the warning on an Open Food Facts answer. ``off_on``: the person picked
    Open Food Facts, so its pack size may be used."""
    stored = foods.fetch_food(conn, food_id)
    food = foods.row_to_food(stored)
    as_it_came = stored is not None and off_copy(stored)
    return {"food": food, "gtin": gtin14, "source": source, "attribution": attributions[0] if attributions else None,
            "attributions": attributions, "quality": food["quality"], "pack": _pack_of(conn, gtin14, off_on),
            "warning": off.warning(usda) if source == "off" or as_it_came else None}


def _pack_of(conn: sqlite3.Connection, gtin14: str, off_on: bool) -> dict[str, Any] | None:
    """The whole pack's printed size, from the cached answers: Open Food Facts ``quantity`` (only for a person who picked it), then
    FoodData Central ``packageWeight``."""
    off_row = cache_get(conn, gtin14, "off") if off_on else None
    size = off.pack_size((off_row.payload or {}).get("quantity")) if off_row is not None else None
    if size is None:
        usda_row = cache_get(conn, gtin14, "usda")
        record = (usda_row.payload or {}).get("record") if usda_row is not None else None
        size = off.pack_size(record.get("packageWeight")) if isinstance(record, dict) else None
    return size


def _attributions_of_row(row: sqlite3.Row) -> list[dict[str, str]]:
    license_ = row["source_license"] or ""
    out: list[dict[str, str]] = []
    if "CC0-1.0" in license_ and row["source"] == "usda":
        out.append(usda_attribution())
    if "ODbL-1.0" in license_ and row["gtin"]:
        out.append(off_attribution(row["gtin"]))
    if "CC0-1.0" in license_ and row["source"] != "usda":
        out.append(usda_attribution())
    return out


def _local(conn: sqlite3.Connection, user_id: int, gtin14: str) -> tuple[sqlite3.Row | None, str]:
    """The person's own custom food with this barcode, else a shared food they already have (note 03 §9 B8)."""
    own = conn.execute(
        """SELECT * FROM foods WHERE source = 'custom' AND owner_user_id = ? AND gtin = ? AND hidden = 0
           ORDER BY updated_at DESC, id DESC LIMIT 1""",
        (int(user_id), gtin14),
    ).fetchone()
    if own is not None:
        return own, "local"
    linked = conn.execute(
        """SELECT f.* FROM foods f JOIN user_food_links l ON l.food_id = f.id AND l.user_id = ?
           WHERE f.gtin = ? AND f.source IN ('off', 'usda') AND f.owner_user_id IS NULL AND f.hidden = 0
           ORDER BY f.source = 'usda' DESC, f.updated_at DESC, f.id DESC LIMIT 1""",
        (int(user_id), gtin14),
    ).fetchone()
    return (linked, linked["source"]) if linked is not None else (None, "")


def _usda_word(u: UsdaOutcome) -> str:
    return u.reason if u.status == "unavailable" and u.reason else u.status


def _checked(o: OffOutcome, u: UsdaOutcome) -> dict[str, str]:
    return {"off": o.status, "usda": _usda_word(u)}


def not_found_message(checked: dict[str, str]) -> str:
    """The 404 sentence, naming only the databases that were really asked ("not found" from each)."""
    if checked.get("usda") == "not_found" and checked.get("off") in ("consent_required", "disabled"):
        return USDA_NOT_FOUND
    asked = [SOURCE_NAMES[k] for k in ("usda", "off") if checked.get(k) == "not_found"]
    return NOT_FOUND.format(where=" or ".join(asked) or "the food databases")


@router.post(
    "/barcode",
    response_model=BarcodeResult,
    responses={
        400: {"description": "Not a product barcode: reason check_digit | format | restricted | isbn | issn | coupon | reserved"},
        404: {"description": "Not found (or found without nutrition facts: name is set)"},
        429: {"description": "Lookup limits (per person, or the server-wide Open Food Facts budget); see Retry-After"},
        502: {"description": "A food database could not be reached or answered wrongly"},
        503: {"description": "No lookup source is switched on or usable for this person"},
    },
)
def lookup(body: BarcodeLookup, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    try:
        gtin14 = normalize(body.code, body.format)
    except GtinError as exc:
        raise ApiProblem(400, str(exc), reason=exc.reason) from None
    kind = classify(gtin14)
    if kind != "retail":
        raise ApiProblem(400, CLASS_MESSAGES[kind], reason=kind, gtin=gtin14)

    row, source = _local(conn, user.id, gtin14)
    store_ = request.app.state.settings_store
    off_enabled = bool(store_.get(conn, "food.off_enabled"))
    off_consent = bool(store_.get(conn, "food.off_consent", user.id))
    off_on = off_enabled and off_consent
    copy = row is not None and off_copy(row)
    if row is not None and not from_off(row) and (source == "local" or not body.refresh):
        return _result(conn, row["id"], gtin14, source, _attributions_of_row(row), off_on=off_on)
    if row is not None and from_off(row) and not off_on:
        stands = None  # the person did not pick Open Food Facts: its food is not the answer, whatever USDA says
    else:
        stands = row
    refresh = body.refresh or (stands is not None and source != "local" and ask_again(conn, stands, gtin14))
    kept = stands is not None and (not refresh or source == "local")  # answered without asking Open Food Facts again

    try:
        request.app.state.auth.limits.take("barcode", user.id)
    except ApiProblem:
        if not kept:
            raise
        return _result(conn, stands["id"], gtin14, source, _attributions_of_row(stands), "paced", off_on)
    rt = runtime(request, int(store_.get(conn, "food.off_rate_per_minute")))
    ttl = int(store_.get(conn, "food.barcode_negative_ttl_hours"))
    _maybe_purge(conn, rt, ttl)
    ctx = Ctx(
        request=request, user=user, runtime=rt,
        off_enabled=off_enabled, off_consent=off_consent,
        off_base_url=request.app.state.settings.off_base_url,
        off_contact=str(store_.get(conn, "food.off_contact")),
        app_version=request.app.version,
        usda_branded=bool(store_.get(conn, "food.usda_branded_barcode")),
        negative_ttl_hours=ttl,
        refresh=refresh,
    )
    with rt.lock_for(gtin14):
        usda_outcome = usda_step(conn, ctx, gtin14)
        off_outcome = OffOutcome("skipped") if kept or usda_outcome.status == "found" else off_step(conn, ctx, gtin14)
        assembled = assemble(gtin14, off_outcome, usda_outcome)
        if assembled is not None:
            food_id = store(conn, assembled)
            foods.link_food(conn, user.id, food_id)
            if assembled.source == "usda":
                replace_off_food(conn, gtin14, food_id)
                if row is not None and copy:
                    replace_off_copy(conn, user.id, int(row["id"]), food_id)
            conn.commit()
            return _result(conn, food_id, gtin14, assembled.source, assembled.attributions, _usda_word(usda_outcome), off_on)
        conn.commit()  # the negative cache rows
    if stands is not None:  # nothing better was found: the food the person already has stands
        return _result(conn, stands["id"], gtin14, source, _attributions_of_row(stands), _usda_word(usda_outcome), off_on)

    checked = _checked(off_outcome, usda_outcome)
    statuses = (off_outcome.status, usda_outcome.status)
    if "paced" in statuses:
        wait = max(off_outcome.retry_after, usda_outcome.retry_after, 1)
        raise ApiProblem(429, f"Too many barcode lookups on this server just now. Try again in {wait} seconds.",
                         headers={"Retry-After": str(wait)}, retry_after=wait, gtin=gtin14, checked=checked)
    if "error" in statuses:
        raise ApiProblem(502, UNREACHABLE if off_on else USDA_UNREACHABLE, gtin=gtin14, checked=checked)
    asked = off_outcome.status in ("not_found", "no_nutrition") or usda_outcome.status in ("not_found", "no_nutrition")
    if not asked:
        usda_reason = usda_outcome.reason if usda_outcome.status == "unavailable" else None
        if off_outcome.status == "disabled" and usda_reason in (None, "not_configured"):
            raise ApiProblem(503, LOOKUPS_OFF, reason="lookups_off", gtin=gtin14, checked=checked)
        detail = foods.USDA_UNAVAILABLE.get(usda_reason or "", LOOKUPS_OFF)
        raise ApiProblem(503, detail, reason=usda_reason or "lookups_off", gtin=gtin14, checked=checked)
    name = off_outcome.mapped.name if off_outcome.status == "no_nutrition" and off_outcome.mapped else None
    if name is None and usda_outcome.status == "no_nutrition" and usda_outcome.mapped:
        raise ApiProblem(404, NO_NUTRITION_USDA, gtin=gtin14, name=usda_outcome.mapped.kwargs["name"], checked=checked,
                         contribute_url=off.CONTRIBUTE_URL + off_code(gtin14))
    no_weight = name is not None and "serving_weight_unknown" in off_outcome.mapped.quality  # type: ignore[union-attr]
    raise ApiProblem(
        404, (NO_SERVING_WEIGHT if no_weight else NO_NUTRITION) if name else not_found_message(checked), gtin=gtin14,
        name=name, checked=checked,
        contribute_url=off.CONTRIBUTE_URL + off_code(gtin14),
    )


# --------------------------------------------------------------------------- #
# Maintenance (python -m app.admin remap-barcodes / purge-barcode-cache)
# --------------------------------------------------------------------------- #


def remap_cached(conn: sqlite3.Connection) -> dict[str, int]:
    """Re-run the current mapping over every cached product and update the shared rows, without the
    network (note 03 R3). Returns ``{"products": n, "updated": m}``. Commits."""
    gtins = [r["gtin"] for r in conn.execute("SELECT DISTINCT gtin FROM barcode_cache WHERE status != 'not_found' ORDER BY gtin")]
    updated = 0
    for gtin14 in gtins:
        off_row = cache_get(conn, gtin14, "off")
        usda_row = cache_get(conn, gtin14, "usda")
        off_outcome = OffOutcome("not_found")
        if off_row is not None and off_row.payload is not None and off_row.status != "not_found":
            mapped = off.map_product(off_row.payload, gtin14)
            off_outcome = OffOutcome(_off_status_of(mapped), mapped, off_row.fetched_at)
        usda_outcome = UsdaOutcome("not_found")
        fdc_id = _cached_fdc_id(usda_row) if usda_row is not None and usda_row.status == "found" else None
        usda_mapped = _cached_usda(usda_row, fdc_id) if usda_row is not None and fdc_id else None
        if fdc_id and usda_mapped is not None:
            usda_outcome = _usda_found(fdc_id, usda_mapped, usda_row.fetched_at)  # type: ignore[union-attr]
        assembled = assemble(gtin14, off_outcome, usda_outcome)
        if assembled is None:
            continue
        exists = conn.execute(
            "SELECT 1 FROM foods WHERE owner_user_id IS NULL AND ((source = 'off' AND gtin = ?) OR (source = 'usda' AND fdc_id = ?))",
            (gtin14, assembled.fdc_id or -1),
        ).fetchone()
        if exists is None:
            continue  # nobody has this product as a food row; nothing to update
        food_id = store(conn, assembled)
        if assembled.source == "usda":
            replace_off_food(conn, gtin14, food_id)
        updated += 1
    conn.commit()
    return {"products": len(gtins), "updated": updated}
