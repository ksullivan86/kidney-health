"""``POST /api/vision/label`` and ``POST /api/vision/plate``: the two photo features (note 03 R8, R9 and
§9 B1, B10; note 04 R3 read-label / identify-food and §9 A4). One set of routes, no duplicates under
``/api/ai``; backed by :func:`app.ai.features.prepare_read_label` and :func:`app.ai.features.prepare_plate`.

The third photo route, ``POST /api/ai/read-lab-report`` (``lab_router``), reads a photo of a lab report and runs by the same
rules (raw JPEG body, the same checks, the same order of refusals, nothing stored), with three differences that come from
what a report shows: it can show a name, a date of birth and record numbers that cannot be removed from an image, so it
runs **only on the local AI** (the shared provider holding the role ``local``, pinned to the private network; a person's own
provider and the cloud are never used, whatever is set); it has its own consent purpose ``labs``; and the AI activity row
keeps no content (the photo's SHA-256 only). It returns *proposed* rows and writes nothing.

``POST /api/ai/read-lab-report-text`` (design note 36) is the same for the text of one page of a lab report PDF, read in the browser: a
JSON body (at most 20,000 characters), the same ``labs`` route, consent and local-only rule, no vision model needed, and a check that
each value the model returns is written in the text. The activity row keeps a fingerprint of the text, never the text.

* Registered with the AI routes and like them **404 while ``ai.enabled`` is off**; a signed-in person
  only. ``503`` (with ``reason``) when no vision model is set (``vision_not_configured``), plate photos
  are off (``plate_disabled``, the default), or the provider is a Hermes agent and
  ``ai.vision_allow_agent`` is off (``agent_not_allowed``); a Hermes provider is also tool-checked
  before **every** photo (§9 A1, B10).
* The body is the raw JPEG (``Content-Type: image/jpeg``; no multipart, so nothing is spooled to
  ``/tmp``): ``Content-Length`` over ``MAX_IMAGE_BYTES`` → 413 before reading, and the streamed bytes
  are counted too (``app/security.py`` gives ``/api/vision`` that limit instead of ``MAX_BODY_BYTES``).
  :func:`app.imagecheck.check_jpeg` then refuses anything but a plain JPEG (415/422) and removes
  metadata; only the rewritten bytes are sent, base64 in a ``data:`` URL. Photos are never written to
  disk, stored or logged (the AI activity log keeps their SHA-256, size and dimensions).
* **Nothing is read before the cheap refusals.** The order is: switches and vision model (503) →
  content type and declared size (415/413) → the person's consent for **photos** to that provider
  (409) → the person's AI slot and a server slot (429 ``busy_person``/``busy_server``) → only then
  the body, into one buffer, within ``PHOTO_READ_TIMEOUT_S`` (408). So the photos held in memory at
  any moment are bounded by ``ai.max_concurrency``, not by the number of open connections (a 512 MiB
  container must survive one person sending 64 photos at once). The slot is held through the call;
  the Hermes tool check runs inside it (:func:`app.ai.routes.run_call`).
* Photos count against ``ai.shared_daily_limit``; ``?dry_run=true`` shows the request without the
  photo's bytes (no consent needed to look, but it takes the slot like a real call).
* Upstream failures answer **502** ``{"detail", "reason"}`` (there is no rule result to fall back to).
  The label answer is a Quick-add **draft** (never saved); the plate answer is a checklist of matches
  from the person's own food search with a fixed warning banner.
"""
from __future__ import annotations

import asyncio
import sqlite3
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from starlette.concurrency import run_in_threadpool

from .ai import features as F
from .ai import lab_report as LR
from .ai import routing as R
from .ai.routes import _keyring, _resolve, ai_slot, ai_state, check_consent, dry_run_of, require_ai_enabled, run_call, unavailable
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .auth.models import User
from .db import get_db
from .imagecheck import CheckedImage, ImageRejected, check_jpeg
from .security import register_body_limit

router = APIRouter(prefix="/api/vision", tags=["vision"], dependencies=[Depends(current_user), Depends(require_ai_enabled)])
register_body_limit("/api/vision", "max_image_bytes")
lab_router = APIRouter(prefix="/api/ai", tags=["vision"], dependencies=[Depends(current_user), Depends(require_ai_enabled)])
register_body_limit("/api/ai/read-lab-report", "max_image_bytes")

JPEG_TYPES = frozenset({"image/jpeg"})
PHOTO_READ_TIMEOUT_S = 60.0  # a 4 MiB photo at ~70 KB/s; a slower upload must not hold an AI slot for longer


def _too_large(limit: int) -> ApiProblem:
    return ApiProblem(413, f"The photo is larger than {limit // 1024} KiB.", reason="too_large")


def photo_headers(request: Request) -> tuple[int, int | None]:
    """Check the upload's headers without reading it: 415 unless ``image/jpeg``, 413 when the declared
    ``Content-Length`` is over ``MAX_IMAGE_BYTES``. Returns ``(limit, declared length or None)``."""
    limit = int(request.app.state.settings.max_image_bytes)
    ctype = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if ctype not in JPEG_TYPES:
        raise ApiProblem(415, "Send the photo as a JPEG (Content-Type: image/jpeg).", reason="not_jpeg")
    declared = request.headers.get("content-length")
    length = int(declared) if declared is not None and declared.isdigit() else None
    if length is not None and length > limit:
        raise _too_large(limit)
    return limit, length


async def read_photo(request: Request) -> CheckedImage:
    """The checked, rewritten JPEG from the raw request body (408 / 413 / 415 / 422 otherwise).

    The body goes into one buffer (sized from ``Content-Length`` when it is declared), is checked in
    place and dropped as soon as the rewritten copy exists; no list of chunks, no joined copy."""
    limit, length = photo_headers(request)
    buf = bytearray(length) if length is not None else bytearray()
    used = 0
    try:
        async with asyncio.timeout(PHOTO_READ_TIMEOUT_S):
            async for chunk in request.stream():
                end = used + len(chunk)
                if end > limit:
                    raise _too_large(limit)
                if end <= len(buf):
                    buf[used:end] = chunk
                else:  # more than declared (no Content-Length, or a chunked body)
                    del buf[used:]
                    buf += chunk
                used = end
    except TimeoutError:
        raise ApiProblem(408, f"The photo took longer than {int(PHOTO_READ_TIMEOUT_S)} seconds to arrive. Try again on a "
                         "faster connection.", reason="upload_timeout") from None
    if used < len(buf):
        del buf[used:]
    try:
        return check_jpeg(buf, max_bytes=limit)
    except ImageRejected as exc:
        raise ApiProblem(exc.status, str(exc), reason=exc.reason) from None
    finally:
        del buf


# "Try another AI" (owner, 2026-12-19): ``?ai=local`` or ``?ai=cloud`` reads this one photo with that AI of the server, so the
# person can compare answers and keep the one they like. Only while they may choose their AI (design note 32); never a fallback.
TryAi = Annotated[Literal["local", "cloud"] | None, Query()]


def _vision_config(request: Request, conn: sqlite3.Connection, user: User, *, plate: bool, try_role: str | None = None):  # noqa: ANN202 - (ProviderConfig, ProviderConfig | None)
    """The provider that reads the photo and, for the route ``local_then_cloud``, the cloud provider it falls back to (or None).

    The cloud provider is a fallback only if it could read the photo on its own as well: it has a vision model and photos may go
    to it (an agent provider only with ``ai.vision_allow_agent``); otherwise there is no fallback for photos, not a failing one."""
    state = ai_state(request)
    if plate and not state.store.get(conn, "ai.vision_plate_enabled"):
        raise ApiProblem(503, "Plate photos are switched off on this server.", reason="plate_disabled")
    resolved = _resolve(request, conn, user, "photos", try_role=try_role)
    if not resolved.ok:
        raise unavailable(resolved.reason or "not_configured")
    cfg = resolved.cfg
    assert cfg is not None
    if not cfg.vision_model:
        raise ApiProblem(503, "Photo features need a vision model; your admin has not set one.", reason="vision_not_configured")
    allow_agent = bool(state.store.get(conn, "ai.vision_allow_agent"))
    if not cfg.preset_def.photos_by_default and not allow_agent:
        raise ApiProblem(503, "Photos are not sent to an agent provider on this server (AI_VISION_ALLOW_AGENT).", reason="agent_not_allowed")
    fallback = resolved.fallback.cfg if resolved.fallback is not None else None
    if fallback is not None and not (fallback.vision_model and (fallback.preset_def.photos_by_default or allow_agent)):
        fallback = None
    return cfg, fallback


def _upstream_error(result: dict[str, Any]) -> None:
    if result.get("status") == "error":
        detail = str(result.get("message") or "The AI request failed.")
        fallback = result.get("cloud_fallback")  # local_then_cloud: say that the cloud AI was (or was not) asked, whatever came of it
        if isinstance(fallback, dict) and fallback.get("message"):
            detail = f"{detail} {fallback['message']}"
        raise ApiProblem(502, detail, reason=result.get("reason"), audit_id=result.get("audit_id"),
                         **({"cloud_fallback": fallback} if isinstance(fallback, dict) else {}))


async def _before_reading(request: Request, conn: sqlite3.Connection, user: User, *, plate: bool, dry_run: bool,  # noqa: ANN202
                          try_role: str | None = None):
    """Every refusal that needs no photo bytes: switches and vision model, headers, photo consent. Returns the provider and the
    cloud fallback provider (None unless the route is ``local_then_cloud``)."""
    cfg, fallback = await run_in_threadpool(_vision_config, request, conn, user, plate=plate, try_role=try_role)
    photo_headers(request)
    if not dry_run:
        await run_in_threadpool(check_consent, conn, user, cfg, "photos", fallback)
    return cfg, fallback


@router.post("/label")
async def read_label(request: Request, user: CurrentUser, background: BackgroundTasks, dry_run: bool = Query(False),
                     side: Literal["back", "front"] = Query("back"), ai: TryAi = None,
                     conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Read a nutrition label: printed values only, a Quick-add draft the person checks (never saved).

    ``?side=front`` reads the front of the pack instead (design note 45): the name, the brand and the pack size, for the person
    to check. Same switches, consent, limits and order of refusals; nothing saved."""
    cfg, fallback = await _before_reading(request, conn, user, plate=False, dry_run=dry_run, try_role=ai)
    prepare = F.prepare_read_front if side == "front" else F.prepare_read_label
    async with ai_slot(request, conn, user.id):
        image = await read_photo(request)
        prep = prepare(cfg, image)
        if fallback is not None:  # local_then_cloud: the same photo, prepared for the cloud AI, sent only if the local answer fails the checks
            prep.cloud = prepare(fallback, image)
        if dry_run:
            return await dry_run_of(conn, user, request, prep)
        result = await run_call(request, conn, user, prep, background, slot_held=True)
    _upstream_error(result)
    return result


@router.post("/plate")
async def plate(request: Request, user: CurrentUser, background: BackgroundTasks, dry_run: bool = Query(False), ai: TryAi = None,
                note: Annotated[str | None, Query(max_length=300)] = None,
                conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """What is on this plate: names and a rough weight, matched to the person's own foods (off by default). ``note`` is what
    the person adds about the meal ("brown rice, I ate half"); it goes to the model as data."""
    cfg, fallback = await _before_reading(request, conn, user, plate=True, dry_run=dry_run, try_role=ai)
    async with ai_slot(request, conn, user.id):
        image = await read_photo(request)
        search = F.search_function(conn, user.id)
        prep = F.prepare_plate(cfg, image, search=search, note=note)
        if fallback is not None:
            prep.cloud = F.prepare_plate(fallback, image, search=search, note=note)
        if dry_run:
            return await dry_run_of(conn, user, request, prep)
        result = await run_call(request, conn, user, prep, background, slot_held=True)
    _upstream_error(result)
    return result


@router.post("/menu")
async def menu_photo(request: Request, user: CurrentUser, background: BackgroundTasks, dry_run: bool = Query(False),
                     ai: TryAi = None, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """The dishes copied from a photo or a screenshot of a menu: ``{status, dishes: [{dish, text}]}``. The person picks the
    one they ate and its ``text`` goes into the meal photo's note. Nothing is saved. Same switch, consent, route and limits as a
    plate photo."""
    cfg, fallback = await _before_reading(request, conn, user, plate=True, dry_run=dry_run, try_role=ai)
    async with ai_slot(request, conn, user.id):
        image = await read_photo(request)
        prep = F.prepare_menu_photo(cfg, image)
        if fallback is not None:
            prep.cloud = F.prepare_menu_photo(fallback, image)
        if dry_run:
            return await dry_run_of(conn, user, request, prep)
        result = await run_call(request, conn, user, prep, background, slot_held=True)
    _upstream_error(result)
    result.setdefault("dishes", [])
    return result


@router.post("/recipe")
async def recipe_photo(request: Request, user: CurrentUser, background: BackgroundTasks, dry_run: bool = Query(False),
                       ai: TryAi = None, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """A recipe copied from a photo of a cookbook page or a card: ``{status, recipe: {name, servings_made, lines, steps, ...}}``.
    Nothing is saved; the page reads the lines like pasted ingredients and the person checks each one. Same switch, consent,
    route and limits as a label photo."""
    cfg, fallback = await _before_reading(request, conn, user, plate=False, dry_run=dry_run, try_role=ai)
    async with ai_slot(request, conn, user.id):
        image = await read_photo(request)
        prep = F.prepare_recipe_photo(cfg, image)
        if fallback is not None:
            prep.cloud = F.prepare_recipe_photo(fallback, image)
        if dry_run:
            return await dry_run_of(conn, user, request, prep)
        result = await run_call(request, conn, user, prep, background, slot_held=True)
    _upstream_error(result)
    result.setdefault("recipe", None)
    return result


# --------------------------------------------------------------------------- #
# A photo of the pantry (design note 41 §8; local AI only)
# --------------------------------------------------------------------------- #


def _pantry_config(request: Request, conn: sqlite3.Connection, user: User):  # noqa: ANN202 - ProviderConfig
    """The local AI for a photo of the pantry, or the reason there is none (503). It follows the photos switch, but only the local
    AI ever reads it: a shelf can show a prescription label with a name on it."""
    state = ai_state(request)
    resolved = R.resolve_local_photo(conn, state.store, _keyring(request), state.settings, state.policy, user_id=user.id,
                                     can_use_shared=user.can_use_shared)
    if not resolved.ok:
        raise unavailable(resolved.reason or "not_configured")
    cfg = resolved.cfg
    assert cfg is not None
    if resolved.role != "local" or not cfg.local_only:  # routing guarantees this; the photo is never sent anywhere else
        raise unavailable("local_not_private")
    if not cfg.vision_model:
        raise ApiProblem(503, "Reading a photo needs a vision model; your admin has not set one for the local AI.", reason="vision_not_configured")
    if not cfg.preset_def.photos_by_default and not state.store.get(conn, "ai.vision_allow_agent"):
        raise ApiProblem(503, "Photos are not sent to an agent provider on this server (AI_VISION_ALLOW_AGENT).", reason="agent_not_allowed")
    return cfg


@router.post("/pantry")
async def pantry_photo(request: Request, user: CurrentUser, background: BackgroundTasks, dry_run: bool = Query(False),
                       conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """What is on this shelf: ``{status, items, dropped, notice, provider, ...}``, each item with up to three of the person's own
    foods that match. Nothing is saved. Local AI only, with the person's consent for photos to it; no fallback of any kind."""
    cfg = await run_in_threadpool(_pantry_config, request, conn, user)
    photo_headers(request)
    if not dry_run:
        await run_in_threadpool(check_consent, conn, user, cfg, "photos")
    async with ai_slot(request, conn, user.id):
        image = await read_photo(request)
        prep = F.prepare_pantry_photo(cfg, image, search=F.search_function(conn, user.id))
        if dry_run:
            return prep.dry_run(request.app.version)
        result = await run_call(request, conn, user, prep, background, slot_held=True)
    _upstream_error(result)
    result.setdefault("items", [])
    return result


# --------------------------------------------------------------------------- #
# A receipt (design note 53 step 4; local AI only)
# --------------------------------------------------------------------------- #

MAX_RECEIPT_TEXT = 20_000  # one receipt, order email or invoice page, as pasted or read from a PDF


class ReceiptTextBody(BaseModel):
    """The text of a receipt: pasted from an order email, or one page of an invoice PDF as the browser rebuilt it."""

    model_config = ConfigDict(extra="forbid")
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_RECEIPT_TEXT)]


@router.post("/receipt")
async def receipt_photo(request: Request, user: CurrentUser, background: BackgroundTasks, dry_run: bool = Query(False),
                        conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """The food lines of a receipt photo: ``{status, store, date, lines, dropped, notice, provider, ...}``, each line with up to
    three of the person's own foods that match. Nothing is saved. The same AI, switch and consent as a photo of the pantry: the
    local AI only, never a fallback, because a receipt can show a card number or a name."""
    cfg = await run_in_threadpool(_pantry_config, request, conn, user)
    photo_headers(request)
    if not dry_run:
        await run_in_threadpool(check_consent, conn, user, cfg, "photos")
    async with ai_slot(request, conn, user.id):
        image = await read_photo(request)
        prep = F.prepare_receipt_photo(cfg, image, search=F.search_function(conn, user.id))
        if dry_run:
            return prep.dry_run(request.app.version)
        result = await run_call(request, conn, user, prep, background, slot_held=True)
    _upstream_error(result)
    result.setdefault("lines", [])
    return result


def _receipt_text_config(request: Request, conn: sqlite3.Connection, user: User):  # noqa: ANN202 - ProviderConfig
    """The local AI for the text of a receipt, or the reason there is none (503). The photo's route and consent, without a vision
    model."""
    state = ai_state(request)
    resolved = R.resolve_local_photo(conn, state.store, _keyring(request), state.settings, state.policy, user_id=user.id,
                                     can_use_shared=user.can_use_shared)
    if not resolved.ok:
        raise unavailable(resolved.reason or "not_configured")
    cfg = resolved.cfg
    assert cfg is not None
    if resolved.role != "local" or not cfg.local_only:
        raise unavailable("local_not_private")
    return cfg


@lab_router.post("/read-receipt-text")
async def read_receipt_text(body: ReceiptTextBody, request: Request, user: CurrentUser, background: BackgroundTasks,
                            dry_run: bool = Query(False), conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """The food lines of a receipt's text (a pasted order email, or one page of an invoice PDF), as for a photo. A line whose
    price is not written in the text is dropped. Text that does not fit the local AI's prompt is 413 ``too_long_for_ai``."""
    cfg = await run_in_threadpool(_receipt_text_config, request, conn, user)
    if not dry_run:
        await run_in_threadpool(check_consent, conn, user, cfg, "photos")
    try:
        prep = F.prepare_receipt_text(cfg, body.text, search=F.search_function(conn, user.id))
    except F.ContextTooSmall:
        raise ApiProblem(413, "This text is longer than the local AI can take at once. Paste one part at a time.",
                         reason="too_long_for_ai") from None
    if dry_run:
        return prep.dry_run(request.app.version)
    result = await run_call(request, conn, user, prep, background)
    _upstream_error(result)
    result.setdefault("lines", [])
    return result


# --------------------------------------------------------------------------- #
# A photo of a lab report (local AI only)
# --------------------------------------------------------------------------- #


def _lab_config(request: Request, conn: sqlite3.Connection, user: User):  # noqa: ANN202 - ProviderConfig
    """The local AI for a lab report photo, or the reason there is none (503). Never a person's own provider or a cloud one."""
    resolved = _resolve(request, conn, user, "labs")
    if not resolved.ok:
        raise unavailable(resolved.reason or "not_configured")
    cfg = resolved.cfg
    assert cfg is not None
    if resolved.role != "local" or not cfg.local_only:  # routing guarantees this; a lab report is never sent anywhere else
        raise unavailable("local_not_private")
    if not cfg.vision_model:
        raise ApiProblem(503, "Reading a photo needs a vision model; your admin has not set one for the local AI.", reason="vision_not_configured")
    state = ai_state(request)
    if not cfg.preset_def.photos_by_default and not state.store.get(conn, "ai.vision_allow_agent"):
        raise ApiProblem(503, "Photos are not sent to an agent provider on this server (AI_VISION_ALLOW_AGENT).", reason="agent_not_allowed")
    return cfg


@lab_router.post("/read-lab-report")
async def read_lab_report(request: Request, user: CurrentUser, background: BackgroundTasks, dry_run: bool = Query(False),
                          conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Read the printed results of a lab report photo: ``{rows, dropped, provider, ...}`` of proposed rows (never saved).

    Order, as for the label route: switches and the local AI (503) → headers (415/413) → consent for ``labs`` (409) → the
    person's and a server AI slot (429) → only then the body (408), checked and rewritten like every photo."""
    cfg = await run_in_threadpool(_lab_config, request, conn, user)
    photo_headers(request)
    if not dry_run:
        await run_in_threadpool(check_consent, conn, user, cfg, "labs")
    async with ai_slot(request, conn, user.id):
        prep = F.prepare_read_lab_report(cfg, await read_photo(request))
        if dry_run:
            return prep.dry_run(request.app.version)
        result = await run_call(request, conn, user, prep, background, slot_held=True)
    _upstream_error(result)
    result.setdefault("rows", [])
    result.setdefault("dropped", {key: 0 for key in LR.DROPPED_KEYS})
    return result


# --------------------------------------------------------------------------- #
# The text of a lab report PDF page (design note 36; local AI only)
# --------------------------------------------------------------------------- #

MAX_PDF_PAGES = 50  # the browser opens a PDF of at most 50 pages (js/engine/pdf_pages.js LIMITS.MAX_PAGES)


class LabTextBody(BaseModel):
    """One page's text, as the browser rebuilt it from the PDF's own text (lines separated by line breaks)."""

    model_config = ConfigDict(extra="forbid")
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=LR.MAX_TEXT_CHARS)]
    page: Annotated[int, Field(ge=1, le=MAX_PDF_PAGES)] | None = None


def _lab_text_config(request: Request, conn: sqlite3.Connection, user: User):  # noqa: ANN202 - ProviderConfig
    """The local AI for the text of a lab report, or the reason there is none (503). The same route, rules and consent as a lab
    report photo (feature ``labs``), but no vision model is needed."""
    resolved = _resolve(request, conn, user, "labs")
    if not resolved.ok:
        raise unavailable(resolved.reason or "not_configured")
    cfg = resolved.cfg
    assert cfg is not None
    if resolved.role != "local" or not cfg.local_only:  # routing guarantees this; a lab report is never sent anywhere else
        raise unavailable("local_not_private")
    return cfg


@lab_router.post("/read-lab-report-text")
async def read_lab_report_text(body: LabTextBody, request: Request, user: CurrentUser, background: BackgroundTasks,
                               dry_run: bool = Query(False), conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Read the results in the text of one page of a lab report PDF: ``{rows, dropped, provider, ...}`` of proposed rows, as for a
    photo (never saved). A row whose value is not written in ``text`` is dropped (``dropped.not_in_text``).

    Order: switches and the local AI (503) → consent for ``labs`` (409) → the person's and a server AI slot (429) → the call.
    A text that does not fit the local AI's prompt budget is 413 ``too_long_for_ai`` (read that page as a picture instead)."""
    cfg = await run_in_threadpool(_lab_text_config, request, conn, user)
    if not dry_run:
        await run_in_threadpool(check_consent, conn, user, cfg, "labs")
    try:
        prep = F.prepare_read_lab_report_text(cfg, body.text, page=body.page)
    except F.ContextTooSmall:
        raise ApiProblem(413, "This page has more text than the local AI can take at once. Read it as a picture instead.",
                         reason="too_long_for_ai") from None
    if dry_run:
        return prep.dry_run(request.app.version)
    result = await run_call(request, conn, user, prep, background)
    _upstream_error(result)
    result.setdefault("rows", [])
    result.setdefault("dropped", {**{key: 0 for key in LR.DROPPED_KEYS}, "not_in_text": 0})
    result["page"] = body.page
    return result
