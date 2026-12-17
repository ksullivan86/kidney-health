"""``/api/scale``: the household's kitchen scale, shared by everyone signed in to this server.

The scale belongs to the household, not to one person, so its live weight is the same for every account. That is the one
deliberate exception to "every query is scoped by ``user.id``": there is no query, nothing is stored, and the only thing
about a person it shows is the display name of whoever is weighing, so the others know to wait or take over.

* ``GET /api/scale``: ``{available: false}`` when the server has no scale (``KITCHEN_SCALE_URL`` is empty). A ``ws://``
  address is a Half Decent Scale; an ``http://`` address is a home-made ESPHome scale (``app/scale/esphome.py``). Otherwise the
  state, the latest grams, the last 2 seconds of readings (``recent``, ``[age_ms, grams]``, newest last), who holds the
  scale and whether it is you. Only ``?live=true`` (the open scale panel) connects to the scale, and keeps the connection
  open for 30 seconds more; without it the answer only says whether there is a scale.
* ``POST /api/scale/claim`` ``{"take_over": false}``: hold the scale. ``409`` ``{detail, error: "held", holder}`` when someone else
  holds it.
* ``POST /api/scale/release``: let go (only your own hold).
* ``POST /api/scale/tare``: set it to zero. ``409`` when someone else holds it, ``503`` while it is not connected.

A server can have several scales (``KITCHEN_SCALES``), such as one for plates and one for a pot of soup. Every route takes
``?scale=<id>`` (``"1"``, the ``KITCHEN_SCALE_URL`` one, when left out), every answer with a scale names it (``scale``) and
lists them all (``scales``, ``[{id, name}]``), and each scale is held and released on its own. An unknown id is ``404``.
"""
from __future__ import annotations

import threading
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict

from ..auth.deps import CurrentUser, current_user
from ..auth.errors import ApiProblem
from . import esphome
from .hds import HalfDecentScale
from .hub import CONNECT_TIMEOUT_S, Hub

router = APIRouter(prefix="/api/scale", tags=["scale"], dependencies=[Depends(current_user)])


class ClaimBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    take_over: bool = False


def scales_of(request: Request) -> list[tuple[str, str, str]]:
    """``(id, name, address)`` of every scale this server has, in order."""
    settings = request.app.state.settings
    pairs = settings.kitchen_scales or ((("Kitchen scale", settings.kitchen_scale_url),) if settings.kitchen_scale_url else ())
    return [(str(i + 1), name, url) for i, (name, url) in enumerate(pairs)]


_MAKING = threading.Lock()  # two first requests at once must not make two hubs (and two connections) for one scale


def hub_of(request: Request, scale: str | None = None) -> Hub | None:
    """The scale's hub, made on first use; None when the server has no scale. An unknown id is 404."""
    scales = scales_of(request)
    if not scales:
        return None
    found = next((s for s in scales if s[0] == (scale or "1")), None)
    if found is None:
        raise HTTPException(404, "That scale was not found.")
    sid, _name_, url = found
    with _MAKING:
        return _hub(request, sid, url)


def _hub(request: Request, sid: str, url: str) -> Hub:
    if sid == "1":  # the first stays where it always was, so a restart and the shutdown find it
        hub = getattr(request.app.state, "kitchen_scale", None)
    else:
        hub = getattr(request.app.state, "kitchen_scale_more", {}).get(sid)
    if hub is None:
        if esphome.is_esphome(url):  # a home-made scale or a Bluetooth bridge running ESPHome (http://)
            hub = Hub(url, esphome.EspHomeScale(), opener=lambda u: esphome.EventStream.open(u, timeout=CONNECT_TIMEOUT_S))
        else:  # the Half Decent Scale (ws://)
            hub = Hub(url, HalfDecentScale())
        if sid == "1":
            request.app.state.kitchen_scale = hub
        else:
            if not hasattr(request.app.state, "kitchen_scale_more"):
                request.app.state.kitchen_scale_more = {}
            request.app.state.kitchen_scale_more[sid] = hub
    return hub


def _view(request: Request, hub: Hub, user_id: int, scale: str | None) -> dict[str, Any]:
    view = hub.view(user_id)
    view["scale"] = scale or "1"
    view["scales"] = [{"id": sid, "name": name} for sid, name, _url in scales_of(request)]
    return view


def _name(user: Any) -> str:
    return (user.display_name or user.username or "Someone")[:60]


def _held(hub: Hub, user_id: int) -> ApiProblem:
    holder = hub.view(user_id)["holder"]
    name = holder["name"] if holder else "Someone"
    return ApiProblem(409, f"{name} is using the scale.", error="held", holder=holder)


ScaleId = Query(None, max_length=4, pattern=r"^[1-9]$", description="Which scale: an `id` from `scales`; `1` when left out.")


def _need(request: Request, scale: str | None) -> Hub:
    hub = hub_of(request, scale)
    if hub is None:
        raise HTTPException(404, "This server has no kitchen scale.")
    return hub


@router.get("")
def get_scale(request: Request, user: CurrentUser, live: bool = False, scale: str | None = ScaleId) -> dict[str, Any]:
    hub = hub_of(request, scale)
    if hub is None:
        return {"available": False}
    if live:
        hub.look()
    return _view(request, hub, user.id, scale)


@router.post("/claim")
def claim(request: Request, user: CurrentUser, body: ClaimBody | None = None, scale: str | None = ScaleId) -> dict[str, Any]:
    hub = _need(request, scale)
    hub.look()
    if not hub.claim(user.id, _name(user), take_over=bool(body and body.take_over)):
        raise _held(hub, user.id)
    return _view(request, hub, user.id, scale)


@router.post("/release")
def release(request: Request, user: CurrentUser, scale: str | None = ScaleId) -> dict[str, Any]:
    hub = _need(request, scale)
    hub.release(user.id)
    return _view(request, hub, user.id, scale)


@router.post("/tare")
def tare(request: Request, user: CurrentUser, scale: str | None = ScaleId) -> dict[str, Any]:
    hub = _need(request, scale)
    hub.look()
    result = hub.tare(user.id)
    if result == "held":
        raise _held(hub, user.id)
    if result != "ok":
        raise HTTPException(503, "The scale is not connected yet.")
    return _view(request, hub, user.id, scale)
