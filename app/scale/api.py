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
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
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


def hub_of(request: Request) -> Hub | None:
    url = request.app.state.settings.kitchen_scale_url
    if not url:
        return None
    hub = getattr(request.app.state, "kitchen_scale", None)
    if hub is None:
        if esphome.is_esphome(url):  # a home-made scale running ESPHome (http://)
            hub = Hub(url, esphome.EspHomeScale(), opener=lambda u: esphome.EventStream.open(u, timeout=CONNECT_TIMEOUT_S))
        else:  # the Half Decent Scale (ws://)
            hub = Hub(url, HalfDecentScale())
        request.app.state.kitchen_scale = hub
    return hub


def _name(user: Any) -> str:
    return (user.display_name or user.username or "Someone")[:60]


def _held(hub: Hub, user_id: int) -> ApiProblem:
    holder = hub.view(user_id)["holder"]
    name = holder["name"] if holder else "Someone"
    return ApiProblem(409, f"{name} is using the scale.", error="held", holder=holder)


def _need(request: Request) -> Hub:
    hub = hub_of(request)
    if hub is None:
        raise HTTPException(404, "This server has no kitchen scale.")
    return hub


@router.get("")
def get_scale(request: Request, user: CurrentUser, live: bool = False) -> dict[str, Any]:
    hub = hub_of(request)
    if hub is None:
        return {"available": False}
    if live:
        hub.look()
    return hub.view(user.id)


@router.post("/claim")
def claim(request: Request, user: CurrentUser, body: ClaimBody | None = None) -> dict[str, Any]:
    hub = _need(request)
    hub.look()
    if not hub.claim(user.id, _name(user), take_over=bool(body and body.take_over)):
        raise _held(hub, user.id)
    return hub.view(user.id)


@router.post("/release")
def release(request: Request, user: CurrentUser) -> dict[str, Any]:
    hub = _need(request)
    hub.release(user.id)
    return hub.view(user.id)


@router.post("/tare")
def tare(request: Request, user: CurrentUser) -> dict[str, Any]:
    hub = _need(request)
    hub.look()
    result = hub.tare(user.id)
    if result == "held":
        raise _held(hub, user.id)
    if result != "ok":
        raise HTTPException(503, "The scale is not connected yet.")
    return hub.view(user.id)
