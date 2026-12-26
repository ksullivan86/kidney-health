"""Send one packaged food's label to Open Food Facts (design note 62; owner, 2026-12-26).

Off unless the operator set ``OFF_ACCOUNT_USER`` and ``OFF_ACCOUNT_PASSWORD[_FILE]`` and Open Food Facts is on (``food.off_enabled``).
Nothing is sent by itself. For one food the person asks for a preview, which reads the product as Open Food Facts has it now and
shows it next to the label's facts. They tick what to send, say that they read it from the package, and press Send. The server
reads the product again and refuses (409) if it is no longer what they saw.

* ``GET /api/foods/off/send``: whether this person can, and the account's public name.
* ``POST /api/foods/off/preview``: the food's barcode and label facts in, each line with what is there now and what would be sent.
* ``POST /api/foods/off/send``: the same body, the ticked fields, the preview's ``seen`` and ``from_label: true``.

The food's values come in the body, because the iPhone app's foods have their own ids. Nothing is stored here but an audit entry.

What leaves the server: the barcode, the ticked label facts, the account's name and password, one fixed comment and a general app
name. Never the person's name, an id for them, their notes, log or address. Open Food Facts asks apps for a random id per person;
it is public in a product's history, so this app does not send one (the note says why).

Only empty names, brands and ingredient lists are filled in: text that is there is never replaced.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
from typing import Any, Literal, Mapping

import httpx2
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import barcode, brand, egress, off, test_accounts
from .audit import audit, register_action
from .auth.context import request_ip
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .auth.ratelimit import register_limit
from .config import OffAccountEnv
from .db import get_db
from .gtin import GtinError, classify, normalize, off_code

log = logging.getLogger(f"{brand.LOGGER_NAME}.off_send")

APP_NAME = "Food log"  # public in the product's history, so it says nothing about health
COMMENT = "Label facts read from the package"
WRITE_PATH = "/cgi/product_jqm2.pl"
MAX_RESPONSE_BYTES = 256 * 1024
TIMEOUT_S = 20.0
DEADLINE_S = 30.0
AI_BRAND = "AI estimate"  # js/engine/aijudge.js ESTIMATE_BRAND: numbers nobody read from a package
SAME = 0.01  # a difference below 1 % is the same number

# Our key, Open Food Facts' name, the unit on the label, the words on the screen. Only what a US label prints: phosphorus is left out.
LINES: tuple[tuple[str, str, str, str], ...] = (
    ("calories_kcal", "energy-kcal", "kcal", "Calories"),
    ("fat_g", "fat", "g", "Total fat"),
    ("sat_fat_g", "saturated-fat", "g", "Saturated fat"),
    ("sodium_mg", "sodium", "mg", "Sodium"),
    ("carbs_g", "carbohydrates-total", "g", "Total carbohydrate"),
    ("fiber_g", "fiber", "g", "Dietary fiber"),
    ("sugar_g", "sugars", "g", "Total sugars"),
    ("protein_g", "proteins", "g", "Protein"),
    ("calcium_mg", "calcium", "mg", "Calcium"),
    ("potassium_mg", "potassium", "mg", "Potassium"),
)
TEXTS = ("name", "brand", "ingredients")
FIELDS = TEXTS + tuple(key for key, *_ in LINES)
AMOUNT_RE = re.compile(r"\d\s*(?:g|ml)\b", re.I)

register_action("food.off_sent")
register_limit("off_preview", 40, 3600, "That is a lot of foods to compare in one hour. Try again later.")
register_limit("off_send", 15, 3600, "That is a lot of foods sent in one hour. Try again later.")

router = APIRouter(prefix="/api/foods/off", tags=["barcode"], dependencies=[Depends(current_user)])

OFF_MESSAGE = "Sending foods to Open Food Facts is not set up on this server."
MESSAGES = {
    "auth": "Open Food Facts refused this server's account. Nothing was sent. The admin needs to check it.",
    "busy": "Open Food Facts is busy. Nothing was sent. Try again in a few minutes.",
    "unreachable": "Open Food Facts could not be reached. Nothing was sent. Try again later.",
    "rejected": "Open Food Facts did not accept this change.",
    "unknown": "Open Food Facts did not answer clearly, so this may or may not have been sent. Look at the product's page before you "
               "try again.",
}


# --------------------------------------------------------------------------- #
# The body and the answers
# --------------------------------------------------------------------------- #


class LabelFood(BaseModel):
    """The label's facts for one serving. No notes, amounts eaten or ids."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    gtin: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=200)
    brand: str | None = Field(default=None, max_length=200)
    serving_desc: str = Field(min_length=1, max_length=200)
    serving_g: float = Field(gt=0, le=5000)
    liquid: bool = False
    ingredients: str | None = Field(default=None, max_length=5000)
    nutrients: dict[str, float | None] = Field(default_factory=dict, max_length=40)

    @field_validator("nutrients")
    @classmethod
    def _numbers(cls, value: dict[str, float | None]) -> dict[str, float | None]:
        kept = {key: value.get(key) for key, *_ in LINES}
        for number in kept.values():
            if number is not None and not 0 <= number <= 100_000:  # false for NaN too
                raise ValueError("each value must be between 0 and 100000")
        return kept


class SendFood(LabelFood):
    fields: list[Literal[FIELDS]] = Field(min_length=1, max_length=len(FIELDS))  # type: ignore[valid-type]
    seen: str = Field(pattern=r"^[0-9a-f]{64}$", description="`seen` of the preview the person read.")
    from_label: Literal[True] = Field(description="The person said they read these facts from the package.")


class SendStatus(BaseModel):
    on: bool = Field(description="This person can send a food's label to Open Food Facts.")
    account: str | None = Field(description="The server's account there. Its name is public.")


class PreviewLine(BaseModel):
    field: str
    label: str
    now: str | None = Field(description="What Open Food Facts has now. Null when it has nothing.")
    send: str = Field(description="What would be sent.")
    yours: str | None = Field(description="The number for one serving as the person has it, when it was worked out for another amount.")


class Preview(BaseModel):
    exists: bool = Field(description="Open Food Facts knows this product already.")
    page: str
    per: str = Field(description="What the numbers are for: `serving`, `100g` or `100ml`.")
    amount: str = Field(description="That amount in words, such as `1 Shake (345 ml)`.")
    new_serving: bool = Field(description="The product has no serving size yet, so `amount` is sent with the numbers.")
    lines: list[PreviewLine]
    warnings: list[str]
    account: str
    seen: str


class Sent(BaseModel):
    sent: bool
    page: str


# --------------------------------------------------------------------------- #
# Working out what would be sent (pure)
# --------------------------------------------------------------------------- #


def _number(value: float) -> str:
    text = f"{value:.4f}" if value < 1 else f"{value:.2f}"
    return text.rstrip("0").rstrip(".") or "0"


def serving_text(food: LabelFood) -> str:
    """``1 Shake (345 ml)``: Open Food Facts reads the weight from the text."""
    if AMOUNT_RE.search(food.serving_desc):
        return food.serving_desc
    return f"{food.serving_desc} ({_number(food.serving_g)} {'ml' if food.liquid else 'g'})"


def basis(product: Mapping[str, Any] | None) -> str:
    """What the product's own numbers are for. Its numbers and ours must be for the same amount."""
    if not product:
        return "serving"
    per = off._v35_per(product) or str(product.get("nutrition_data_per") or "").lower()
    return per if per in ("100g", "100ml") else "serving"


def plan(product: Mapping[str, Any] | None, food: LabelFood, gtin14: str) -> dict[str, Any]:
    """``{exists, per, serving, lines, warnings}`` for a product as read from Open Food Facts (None = not there)."""
    mapped = off.map_product(product, gtin14, as_listed=True) if product else None
    per = basis(product)
    has_numbers = mapped is not None and mapped.status == "found" and "prepared_values" not in mapped.quality
    if mapped is not None and not has_numbers:
        per = "serving"
    # Their numbers stay for the amount they are for now, and ours are worked out for that amount: changing a product's serving size
    # would change the meaning of every number we do not send.
    sized = has_numbers and per == "serving"
    grams = mapped.serving_g if sized else food.serving_g  # what one of their servings weighs, or one of ours for a new product
    ours = grams / food.serving_g if per == "serving" else 100.0 / food.serving_g
    theirs = 1.0 if per == "serving" or mapped is None else 100.0 / mapped.serving_g
    resized = sized and abs(ours - 1) > SAME
    if per == "serving":
        amount = mapped.serving_desc if sized else serving_text(food)
    else:
        amount = "100 mL" if per == "100ml" else "100 g"
    lines: list[dict[str, Any]] = []

    empty = {
        "name": not product or not any(product.get(k) for k in ("product_name", "product_name_en")),
        "brand": not product or not product.get("brands"),
        "ingredients": not product or not any(product.get(k) for k in ("ingredients_text", "ingredients_text_en")),
    }
    words = {"name": ("Name", food.name), "brand": ("Brand", food.brand), "ingredients": ("Ingredients", food.ingredients)}
    for key in TEXTS:
        label, text = words[key]
        if empty[key] and text:
            lines.append({"field": key, "label": label, "now": None, "send": text, "yours": None})

    foreign = mapped is not None and mapped.country_known and not mapped.us_label
    for key, _, unit, label in LINES:
        mine = food.nutrients.get(key)
        if mine is None or (key == "carbs_g" and foreign):  # outside the US and Canada carbohydrate leaves the fiber out
            continue
        label_says = _number(mine)
        mine *= ours
        now = mapped.nutrients.get(key) if has_numbers else None
        now = None if now is None else now * theirs
        if now is not None and abs(now - mine) <= max(SAME * abs(mine), 0.005):
            continue
        lines.append({"field": key, "label": label, "now": None if now is None else f"{_number(now)} {unit}",
                      "send": f"{_number(mine)} {unit}", "yours": None if label_says == _number(mine) else f"{label_says} {unit}"})
    return {"exists": product is not None, "per": per, "amount": amount, "new_serving": per == "serving" and not sized, "lines": lines,
            "warnings": _warnings(food, resized, mapped)}


def _warnings(food: LabelFood, resized: bool, mapped: off.Mapped | None) -> list[str]:
    out = []
    if resized and mapped is not None:
        out.append(f"Open Food Facts has another serving size, {mapped.serving_desc}. Your numbers were worked out for it. "
                   "Check that you have the same package.")
    kcal, carbs, protein, fat = (food.nutrients.get(k) for k in ("calories_kcal", "carbs_g", "protein_g", "fat_g"))
    if None not in (kcal, carbs, protein, fat):
        gap = abs(kcal - (4 * carbs + 4 * protein + 9 * fat))  # type: ignore[operator]
        if gap > off.ENERGY_MISMATCH_FRACTION * kcal and gap > off.ENERGY_MISMATCH_MIN_KCAL:  # type: ignore[operator]
            out.append("The calories do not match the protein, fat and carbohydrate. Check them against the package.")
    for key, _, _, label in LINES:
        value = food.nutrients.get(key)
        if value is not None and value * 100.0 / food.serving_g > off.MAX_PER_100.get(key, float("inf")):
            out.append(f"{label} is more than a food this size can hold. Check it and the serving weight.")
    return out


def seen_of(gtin14: str, planned: Mapping[str, Any]) -> str:
    raw = json.dumps([gtin14, planned], sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def form(gtin14: str, food: LabelFood, planned: Mapping[str, Any], fields: list[str], account: OffAccountEnv,
         app_version: str) -> dict[str, str]:
    """The request's fields. Only lines that were shown can be in it."""
    shown = {line["field"]: line["send"] for line in planned["lines"]}
    chosen = [f for f in FIELDS if f in fields and f in shown]
    out = {"code": off_code(gtin14), "user_id": account.user or "", "password": account.password or "", "cc": "us", "lc": "en",
           "comment": COMMENT, "app_name": APP_NAME, "app_version": app_version}
    if not planned["exists"]:
        out["lang"] = "en"
    for key, name in (("name", "product_name"), ("brand", "add_brands"), ("ingredients", "ingredients_text")):
        if key in chosen:
            out[name] = shown[key]
    numbers = [(off_name, unit, shown[key]) for key, off_name, unit, _ in LINES if key in chosen]
    if numbers:
        out["nutrition_data_per"] = planned["per"]
        if planned["new_serving"]:
            out["serving_size"] = planned["amount"]
        for off_name, unit, text in numbers:
            out[f"nutriment_{off_name}"] = text.split(" ")[0]
            out[f"nutriment_{off_name}_unit"] = unit
    return out


# --------------------------------------------------------------------------- #
# Sending
# --------------------------------------------------------------------------- #


class SendError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def post(base_url: str, fields: Mapping[str, str], app_version: str) -> None:
    """One write, never repeated: a second try could undo someone else's change. Raises :class:`SendError`."""
    base = base_url.rstrip("/")
    transport = barcode.off_transport() or egress.CheckedTransport(allow_private=base != off.DEFAULT_BASE_URL)
    headers = {"User-Agent": f"FoodLog/{app_version} (Open Food Facts account {fields['user_id']})", "Accept": "application/json"}
    try:
        with httpx2.Client(transport=transport, timeout=TIMEOUT_S, follow_redirects=False, trust_env=False) as client, \
                client.stream("POST", f"{base}{WRITE_PATH}", data=dict(fields), headers=headers) as response:
            status = response.status_code
            raw = egress.read_capped(response, MAX_RESPONSE_BYTES)
    except (egress.BlockedAddress, httpx2.ConnectError, httpx2.ConnectTimeout):
        raise SendError("unreachable") from None
    except (egress.ResponseTooLarge, httpx2.HTTPError):
        raise SendError("unknown") from None
    if status in (401, 403):
        raise SendError("auth")
    if status == 429 or status == 503:
        raise SendError("busy")
    try:
        answer = json.loads(raw)
    except (ValueError, RecursionError):
        answer = None
    if not isinstance(answer, dict):
        # A wrong password is answered with the sign-in page.
        text = raw[:MAX_RESPONSE_BYTES].decode("utf-8", "replace").lower()
        raise SendError("auth" if "incorrect user name or password" in text else "unknown")
    if status != 200 or answer.get("status") not in (1, "1"):
        raise SendError("auth" if "credentials" in str(answer.get("status_verbose") or "") else "rejected")


# --------------------------------------------------------------------------- #
# The routes
# --------------------------------------------------------------------------- #


def enabled(request: Request, conn: sqlite3.Connection, user_id: int) -> bool:
    account = request.app.state.settings.off_account
    return bool(account.user and account.password and request.app.state.settings_store.get(conn, "food.off_enabled")
                and not test_accounts.is_test(conn, user_id))


def _gtin(food: LabelFood) -> str:
    try:
        gtin14 = normalize(food.gtin, "unknown")
    except GtinError as exc:
        raise ApiProblem(400, str(exc), field="gtin") from None
    if classify(gtin14) != "retail":
        raise ApiProblem(400, "Only a packaged food with a store barcode can be sent.", field="gtin")
    if (food.brand or "").casefold() == AI_BRAND.casefold():
        raise ApiProblem(400, "An AI estimate cannot be sent. Correct the numbers from the package first.")
    return gtin14


def _planned(request: Request, conn: sqlite3.Connection, food: LabelFood, gtin14: str) -> dict[str, Any]:
    store = request.app.state.settings_store
    settings = request.app.state.settings
    bucket = barcode.runtime(request, int(store.get(conn, "food.off_rate_per_minute"))).bucket
    wait = bucket.take()
    if wait:
        raise ApiProblem(429, f"Too many barcode lookups on this server just now. Try again in {wait} seconds.",
                         headers={"Retry-After": str(wait)}, retry_after=wait)
    client = off.OffClient(settings.off_base_url, request.app.version, str(store.get(conn, "food.off_contact")),
                           transport=barcode.off_transport(), sleep=barcode.sleep,
                           allow_private=settings.off_base_url.rstrip("/") != off.DEFAULT_BASE_URL)
    try:
        found = client.fetch(off_code(gtin14))
    except off.OffError as exc:
        log.warning("Open Food Facts could not be read before sending: %s", exc.kind)
        if exc.kind == "rate_limited":
            bucket.pause(off.UPSTREAM_PAUSE_S)
            raise ApiProblem(503, MESSAGES["busy"]) from None
        raise ApiProblem(502, MESSAGES["unreachable"]) from None
    return plan(found.product if found.status == "found" else None, food, gtin14)


def _need(request: Request, conn: sqlite3.Connection, user_id: int) -> OffAccountEnv:
    if not enabled(request, conn, user_id):
        raise ApiProblem(503, OFF_MESSAGE)
    return request.app.state.settings.off_account


@router.get("/send", response_model=SendStatus)
def status(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Whether this person can send a food's label to Open Food Facts, and the server's public account name there."""
    on = enabled(request, conn, user.id)
    return {"on": on, "account": request.app.state.settings.off_account.user if on else None}


@router.post("/preview", response_model=Preview)
def preview(body: LabelFood, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """What Open Food Facts has for this barcode now, next to what would be sent. Sends only the barcode."""
    account = _need(request, conn, user.id)
    gtin14 = _gtin(body)
    request.app.state.auth.limits.take("off_preview", user.id)
    planned = _planned(request, conn, body, gtin14)
    return {**planned, "page": off.product_page(gtin14), "account": account.user, "seen": seen_of(gtin14, planned)}


@router.post("/send", response_model=Sent)
def send(body: SendFood, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Send the ticked facts. 409 when the product changed since the preview, so only what the person saw is sent."""
    account = _need(request, conn, user.id)
    gtin14 = _gtin(body)
    request.app.state.auth.limits.take("off_send", user.id)
    planned = _planned(request, conn, body, gtin14)
    shown = {line["field"] for line in planned["lines"]}
    if seen_of(gtin14, planned) != body.seen or not set(body.fields) <= shown:
        raise ApiProblem(409, "The product changed on Open Food Facts since you looked. Nothing was sent. Look at it again.")
    fields = form(gtin14, body, planned, list(body.fields), account, request.app.version)
    try:
        egress.run_with_deadline("off-send", lambda: post(request.app.state.settings.off_base_url, fields, request.app.version), DEADLINE_S)
    except egress.DeadlineExceeded:
        code = "unknown"
    except SendError as exc:
        code = exc.code
    else:
        code = ""
    if code:
        log.warning("Open Food Facts: sending a food failed (%s)", code)
        raise ApiProblem(502 if code in ("unreachable", "unknown", "rejected") else 503, MESSAGES[code], page=off.product_page(gtin14))
    conn.execute("DELETE FROM barcode_cache WHERE gtin = ? AND provider = 'off'", (gtin14,))  # the next scan reads it again
    audit(conn, user.id, "food.off_sent", "food", None, ip=request_ip(request))  # not which food: an admin reads this log
    conn.commit()
    return {"sent": True, "page": off.product_page(gtin14)}
