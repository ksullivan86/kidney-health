"""Open Food Facts client, pacing, payload trimming and mapping to the app's food model (note 03 R3).

This file is also the **ODbL §4.6 method file**: it is the public description of how the app changes
Open Food Facts data (field choice, unit conversion, per-serving scaling, quality checks, the
additive scan in :mod:`app.additives`). Settings → About links to it.

* **Request**: ``GET {OFF_BASE_URL}/api/v3.4/product/{code}?fields=…`` with the identifying
  ``User-Agent: KidneyHealth/<version> (<contact>)`` that Open Food Facts asks for, through the
  SSRF-checked transport (:mod:`app.egress`), 8 s timeout, no redirects, at most 1 MiB of decoded
  body (§9 B6). API 3.4 is pinned: from 3.5 the classic ``nutriments`` object is empty and the values
  move to ``nutrition.aggregated_set``; :func:`parse_nutrition_v35` reads that shape so moving to a
  newer version is a change of :data:`OFF_API_VERSION` (note 03 F1).
* **Pacing**: one server-wide token bucket (:class:`TokenBucket`, ``food.off_rate_per_minute``,
  default 10, at most 15 per minute as OFF allows 15 product reads per minute per IP); an empty
  bucket answers 429 with ``Retry-After``, never a silent queue. One retry after 2 s on 503; never a
  retry on 404.
* **Mapping** (:func:`map_product`): per-serving values from ``<n>_serving`` when the label is per
  serving, else ``<n>_100g`` scaled to the serving; prepared values only when no as-sold value
  exists; an absent value is ``None`` (unknown), never 0; quality notes for everything a person
  should know before trusting the numbers.

Everything except :class:`OffClient` is pure.
"""
from __future__ import annotations

import json
import logging
import math
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Literal, Mapping
from urllib.parse import urlsplit

import httpx2

from .brand import EDITION, LOGGER_NAME, PROJECT_URL, USER_AGENT_OFF  # the names, not the module: ``brand`` is a food's field here
from . import additives, egress
from .gtin import off_code
from .nutrients import as_printed
from .textclean import clean_label, clean_text

log = logging.getLogger(f"{LOGGER_NAME}.off")

OFF_API_VERSION = "3.4"
# API 3.4 answers with one number per 100 g, worked out from whatever the product has. The numbers a person copied from the label for one
# serving are only in the newer nutrition object, so a US or Canadian product is asked about once more (:func:`wants_serving`).
OFF_LABEL_API_VERSION = "3.6"
DEFAULT_BASE_URL = "https://world.openfoodfacts.org"
DEFAULT_CONTACT = PROJECT_URL
# The product page is built from this constant, never copied from a payload (note 03 §9 B4).
PRODUCT_PAGE_PREFIX = "https://world.openfoodfacts.org/product/"
LICENSE = "ODbL-1.0"
ATTRIBUTION_TEXT = "Product data © Open Food Facts contributors, ODbL"
PHOTO_HOSTS = ("images.openfoodfacts.org", "images.openfoodfacts.net")  # live and staging
PHOTO_PATH_RE = re.compile(r"/images/products/[0-9/]+/[a-z0-9_.]+\.jpg")
LICENSE_URL = "https://opendatacommons.org/licenses/odbl/1-0/"
# "Add it to Open Food Facts" (checked 2026-10-06: answers "Add a product"; the older type=add form is 404).
CONTRIBUTE_URL = "https://world.openfoodfacts.org/cgi/product.pl?type=search_or_add&action=display&code="

FIELDS: tuple[str, ...] = (
    "code", "product_name", "product_name_en", "generic_name", "brands", "quantity", "serving_size",
    "serving_quantity", "serving_quantity_unit", "nutrition_data_per", "nutrition_data_prepared_per",
    "no_nutrition_data", "nutriments", "ingredients_text", "ingredients_text_en", "additives_tags",
    "categories_tags", "countries_tags", "nova_group", "lang", "last_modified_t",
)
FIELDS_V35 = ("nutrition",)  # the API 3.5+ nutrition object (requested only from that version on)

TIMEOUT_S = 8.0
MAX_RESPONSE_BYTES = 1024 * 1024  # decoded (note 03 §9 B6)
RETRY_503_AFTER_S = 2.0
UPSTREAM_PAUSE_S = 60  # after OFF answers 429, the bucket stays empty this long
MAX_RATE_PER_MINUTE = 15

MAX_NAME_CHARS = 200
MAX_SERVING_DESC_CHARS = 60
MAX_INGREDIENTS_CHARS = 4000
MAX_TAGS = 200
MAX_SERVING_G = 100_000.0
MAX_NUTRIENT_VALUE = 1_000_000.0  # app/models.py bound for a per-serving value

# App key → (OFF nutrient name, multiplier from OFF's standard unit). OFF stores weights in grams.
NUTRIENT_MAP: dict[str, tuple[str, float]] = {
    "protein_g": ("proteins", 1.0),
    "fat_g": ("fat", 1.0),
    "sat_fat_g": ("saturated-fat", 1.0),
    "fiber_g": ("fiber", 1.0),
    "sugar_g": ("sugars", 1.0),
    "potassium_mg": ("potassium", 1000.0),
    "phosphorus_mg": ("phosphorus", 1000.0),
    "calcium_mg": ("calcium", 1000.0),
}
KJ_PER_KCAL = 4.184
SALT_PER_SODIUM = 2.5  # OFF derives one from the other with this factor
# OFF nutrient names worth keeping in the cache (enough to re-run the mapping without the network).
KEPT_NUTRIENTS: tuple[str, ...] = (
    "energy-kcal", "energy-kj", "energy", "proteins", "fat", "saturated-fat", "carbohydrates",
    "carbohydrates-total", "fiber", "sugars", "sodium", "salt", "potassium", "phosphorus", "calcium",
)

# Ordered: the first entry whose tag the product carries wins (tags checked against the OFF
# categories taxonomy on 2026-10-06; "en:salts" is used only for the salt plausibility exception).
CATEGORY_MAP: tuple[tuple[tuple[str, ...], str], ...] = (
    (("en:beverages",), "Beverages"),
    (("en:dairies",), "Dairy & Alternatives"),
    (("en:meats", "en:eggs"), "Meat, Poultry & Eggs"),
    (("en:seafood", "en:fishes"), "Fish & Seafood"),
    (("en:breads", "en:breakfast-cereals", "en:pastas"), "Grains & Breads"),
    (("en:legumes", "en:nuts", "en:seeds"), "Legumes, Nuts & Seeds"),
    (("en:fruits",), "Fruits"),
    (("en:vegetables",), "Vegetables"),
    (("en:snacks", "en:desserts", "en:confectioneries"), "Sweets & Snacks"),
    (("en:condiments", "en:sauces"), "Condiments & Sauces"),
    (("en:meals", "en:pizzas"), "Prepared & Fast Food"),
)
SWEETENED_BEVERAGE_TAG = "en:sweetened-beverages"
HIGH_GI_MIN_SUGARS_PER_100 = 5.0  # g per 100 mL (note 03 R3)
# Beer, wine, spirits, ciders ...: flagged ``alcohol``, so meal guidance never suggests them (delayed lows with
# insulin; app/guidance/rules.py ALCOHOL_FLAG). Open Food Facts files alcohol-free beers under their own
# category, but a product tagged both ways is flagged anyway: leaving a drink out of suggestions is the safe side.
ALCOHOLIC_BEVERAGES_TAG = "en:alcoholic-beverages"
SALT_TAG = "en:salts"
US_TAG = "en:united-states"
US_CA_TAGS = ("en:united-states", "en:canada")
# Drink powders are tagged en:beverages too (en:dehydrated-beverages sits under both en:beverages and
# en:dried-products-to-be-rehydrated in the OFF categories taxonomy, checked 2026-10-07): they are not a liquid.
DRY_TAGS = ("en:dried-products-to-be-rehydrated", "en:dehydrated-beverages", "en:instant-beverages")

# Plausibility per 100 g / 100 mL (note 03 R3), plus physical limits: no food holds more than 100 g
# of a macronutrient per 100 g, or more energy than pure fat (about 900 kcal per 100 g).
# Potassium and phosphorus are capped at what a food-grade salt can hold, not at what ordinary food holds
# (v0.3.0 review): salt substitutes are potassium chloride (52.4 % K by mass; NoSalt lists 640 mg per 1.4 g,
# 45.7 g/100 g), cream of tartar is potassium bitartrate (20.8 % K; USDA SR: 16.5 g/100 g) and potassium
# carbonate is 56.6 % K, so 60 g/100 g; phosphoric acid is 31.6 % P and phosphate leavening salts 20–28 %,
# so 32 g/100 g. Dropping a true value would turn the most dangerous products into "not listed".
MAX_PER_100: dict[str, float] = {
    "sodium_mg": 40_000.0, "potassium_mg": 60_000.0, "phosphorus_mg": 32_000.0, "calories_kcal": 950.0,
    "protein_g": 100.0, "fat_g": 100.0, "sat_fat_g": 100.0, "carbs_g": 100.0, "fiber_g": 100.0, "sugar_g": 100.0,
    "calcium_mg": 40_000.0,
}
ENERGY_MISMATCH_FRACTION = 0.25
ENERGY_MISMATCH_MIN_KCAL = 40.0

QualityCode = str
QUALITY_MESSAGES: dict[str, str] = {
    "crowd_sourced": "Community data from Open Food Facts. Check it against the package.",
    "potassium_unknown": "Potassium is not listed for this product: treat it as unknown, not zero.",
    "phosphorus_unknown": "Phosphorus is not listed for this product: treat it as unknown, not zero.",
    "sodium_from_salt": "Sodium was worked out from the salt figure (salt ÷ 2.5).",
    "carbs_available": "This label is not a US or Canadian one: its carbohydrate usually excludes fiber.",
    "prepared_values": "Only the values for the prepared product are listed (as made by the package directions), and the "
                       "serving weight is the product as sold, so it is logged in servings, not grams.",
    "ml_as_g": "The serving is in millilitres; it is counted as grams (1 mL ≈ 1 g).",
    "no_serving": "No serving size is listed, so the values are for 100 g (or 100 mL).",
    "serving_weight_unknown": "The label's values are per serving, but no serving weight is listed, so they cannot be "
                              "used. Enter the food from the package label.",
    "energy_mismatch": "The calories do not match the protein, fat and carbohydrate listed. One of them may be wrong.",
    "implausible": "A value was impossible for a food and was left out",
    "whole_serving": "Left out, because Open Food Facts seems to have a whole serving's amount in its per 100 g box. "
                     "Copy it from the package",
    "per_serving": "Open Food Facts has a whole serving's amount in its per 100 g box, so it is shown for one serving. "
                   "Check it against the package",
    "whole_serving_all": "These numbers look like one serving's, typed into the per 100 g boxes. The calories and carbohydrate "
                         "here may be wrong. Check them against the package before you use them.",
    "per_serving_all": "Open Food Facts has one serving's numbers in its per 100 g boxes, so they are shown for one serving. Check the "
                       "calories and carbohydrate against the package before you use them.",
    "two_amounts": "Open Food Facts lists two amounts that do not agree. The one that fits the calories is shown. Check it against the package",
    "sodium_zero": "Open Food Facts says 0 sodium, but the ingredients include salt. It was left out. Copy it from the package.",
    "no_nutrition": "This product has no nutrition facts in Open Food Facts.",
    "filled_from_usda": "Missing values were filled in from USDA FoodData Central",
    "filled_from_off": "Missing values were filled in from Open Food Facts",
}

# Notes that matter with kidney disease. The general edition (Feed Me) does not show them (owner, 2026-12-26).
KIDNEY_QUALITY = ("potassium_unknown", "phosphorus_unknown")

# What the entry sheet says at the top of an Open Food Facts food (owner, 2026-12-25). A note, never a stop.
WARNING = ("From Open Food Facts, a public database anyone can edit. It is less accurate than USDA. "
           "Check the numbers against the package.")
WARNING_WHY: dict[str, str] = {
    "not_found": "USDA does not list this product.",
    "no_nutrition": "USDA lists this product without nutrition facts.",
    "disabled": "USDA lookups are not set up here.",
    "not_configured": "USDA lookups are not set up here.",
    "not_allowed": "USDA lookups are not set up for you.",
    "old_server": "Your server runs an older version, which asks Open Food Facts first. Update the server, then scan it again.",
    "not_connected": "Connect this app to your server, or add your own USDA key, to look foods up in USDA first.",
}
WARNING_NOT_ASKED = "USDA could not be asked just now."


def warning(usda: str | None = None) -> str:
    """The warning on an Open Food Facts food. ``usda``: what the lookup got from USDA, None when there was no lookup."""
    if usda is None:
        return WARNING
    return f"{WARNING} {WARNING_WHY.get(usda, WARNING_NOT_ASKED)}"


Status = Literal["found", "not_found", "no_nutrition"]


# --------------------------------------------------------------------------- #
# Configuration and the request
# --------------------------------------------------------------------------- #


def user_agent(app_version: str, contact: str) -> str:
    """``KidneyHealth/<version> (<contact>)``, the form Open Food Facts asks API users to send."""
    return USER_AGENT_OFF.format(version=app_version, contact=contact)


def fields_for(api_version: str = OFF_API_VERSION) -> tuple[str, ...]:
    major, _, minor = api_version.partition(".")
    newer = (int(major), int(minor or 0)) >= (3, 5)
    return FIELDS + FIELDS_V35 if newer else FIELDS


def product_url(base_url: str, code: str, api_version: str = OFF_API_VERSION) -> str:
    """The product request URL (``code`` from :func:`app.gtin.off_code`: digits only)."""
    if not code.isdigit() or not code.isascii():
        raise ValueError("the product code must be digits")
    return f"{base_url.rstrip('/')}/api/v{api_version}/product/{code}?fields={','.join(fields_for(api_version))}"


def label_url(base_url: str, code: str) -> str:
    """The request for the nutrition object alone (:func:`trim_product` keeps its numbers for one serving)."""
    if not code.isdigit() or not code.isascii():
        raise ValueError("the product code must be digits")
    return f"{base_url.rstrip('/')}/api/v{OFF_LABEL_API_VERSION}/product/{code}?fields=nutrition"


def photo_url(base_url: str, code: str) -> str:
    """The request for the address of the front photo alone (400 px on its long side)."""
    if not code.isdigit() or not code.isascii():
        raise ValueError("the product code must be digits")
    return f"{base_url.rstrip('/')}/api/v{OFF_API_VERSION}/product/{code}?fields=image_front_url"


def is_photo_address(url: Any, base_url: str) -> bool:
    """Is this address in the answer one of Open Food Facts' own product photos? Nothing else is ever fetched."""
    if not isinstance(url, str) or len(url) > 500:
        return False
    try:
        parts, home = urlsplit(url), urlsplit(base_url)
        port = parts.port
    except ValueError:
        return False
    hosts = PHOTO_HOSTS if base_url.rstrip("/") == DEFAULT_BASE_URL else (*PHOTO_HOSTS, home.hostname)
    return (parts.scheme == "https" and parts.hostname in hosts and port in (None, 443) and not parts.username and not parts.password
            and PHOTO_PATH_RE.fullmatch(parts.path) is not None and not parts.query and not parts.fragment)


def wants_serving(product: Mapping[str, Any]) -> bool:
    """Is the label's own column worth asking for? US and Canadian labels are for one serving; others are for 100 g."""
    return (
        any(tag in (product.get("countries_tags") or []) for tag in US_CA_TAGS)
        and _finite_number(product.get("serving_quantity")) is not None
        and str(product.get("nutrition_data_per") or "") != "serving"
        and not isinstance((product.get("nutrition") or {}).get("serving_set"), Mapping)
    )


def product_page(gtin14: str) -> str:
    """The public product page for attribution (built from a constant; digits only)."""
    return PRODUCT_PAGE_PREFIX + off_code(gtin14)


def check_base_url(raw: str) -> str:
    """Validate ``OFF_BASE_URL`` (env only, note 03 §9 B5): ``https://host[:port]``, or ``http://`` only for
    localhost; no credentials, path, query or fragment. Returns it without a trailing slash."""
    parts = urlsplit(raw.strip())
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("https", "http") or not host:
        raise ValueError("must be an https:// address such as https://world.openfoodfacts.org")
    if parts.scheme == "http" and host not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("plain http:// is allowed only for localhost; use https://")
    if parts.username or parts.password or parts.query or parts.fragment or parts.path not in ("", "/"):
        raise ValueError("must be just the scheme and host (and port), such as https://world.openfoodfacts.org")
    try:
        parts.port
    except ValueError:
        raise ValueError("has an invalid port") from None
    return raw.strip().rstrip("/")


# --------------------------------------------------------------------------- #
# Pacing
# --------------------------------------------------------------------------- #


class TokenBucket:
    """``rate_per_minute`` requests per minute for the whole server, refilled continuously.

    ``take()`` returns 0 when a request may go out now, else the seconds to wait (nothing taken).
    The clock is injectable (tests); the default follows :func:`app.auth.clock.seconds`.
    """

    def __init__(self, rate_per_minute: int, clock: Callable[[], float] | None = None) -> None:
        if not 1 <= rate_per_minute <= MAX_RATE_PER_MINUTE:
            raise ValueError(f"rate_per_minute must be 1 to {MAX_RATE_PER_MINUTE}")
        if clock is None:
            from .auth.clock import seconds as clock
        self._clock = clock
        self._lock = threading.Lock()
        self.rate = rate_per_minute
        self._tokens = float(rate_per_minute)
        self._updated = self._clock()
        self._paused_until = 0.0

    def set_rate(self, rate_per_minute: int) -> None:
        """Change the rate (an admin changed the setting); keeps the current tokens, capped."""
        with self._lock:
            self._refill()
            self.rate = max(1, min(MAX_RATE_PER_MINUTE, int(rate_per_minute)))
            self._tokens = min(self._tokens, float(self.rate))

    def _refill(self) -> None:
        now = self._clock()
        elapsed = max(0.0, now - self._updated)
        self._tokens = min(float(self.rate), self._tokens + elapsed * self.rate / 60.0)
        self._updated = now

    def take(self) -> int:
        with self._lock:
            now = self._clock()
            if now < self._paused_until:
                return max(1, math.ceil(self._paused_until - now))
            self._refill()
            if self._tokens >= 1.0:
                self._tokens -= 1.0
                return 0
            return max(1, math.ceil((1.0 - self._tokens) * 60.0 / self.rate))

    def take_spare(self, keep: int) -> bool:
        """Take one only when more than ``keep`` are left, so work nobody waits for never holds up a scan."""
        with self._lock:
            self._refill()
            if self._clock() < self._paused_until or self._tokens < min(keep, self.rate - 1) + 1.0:
                return False
            self._tokens -= 1.0
            return True

    def pause(self, seconds: float) -> None:
        """Hold every request for ``seconds`` (Open Food Facts said 429)."""
        with self._lock:
            self._paused_until = max(self._paused_until, self._clock() + seconds)
            self._tokens = 0.0


# --------------------------------------------------------------------------- #
# The client
# --------------------------------------------------------------------------- #


class OffError(Exception):
    """A failed lookup. ``kind`` is a coarse category; upstream bodies are never echoed."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class FetchResult:
    status: Literal["found", "not_found"]
    product: dict[str, Any] | None = None


class OffClient:
    """Fetches one product. ``transport`` (tests) replaces the SSRF-checked network transport."""

    def __init__(
        self,
        base_url: str,
        app_version: str,
        contact: str,
        *,
        api_version: str = OFF_API_VERSION,
        transport: httpx2.BaseTransport | None = None,
        allow_private: bool = False,
        sleep: Callable[[float], None] = time.sleep,
        timeout_s: float = TIMEOUT_S,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_version = api_version
        self.user_agent = user_agent(app_version, contact)
        self._transport = transport
        self._allow_private = allow_private
        self._sleep = sleep
        self._timeout = timeout_s

    def _client(self) -> httpx2.Client:
        transport = self._transport or egress.CheckedTransport(allow_private=self._allow_private)
        return httpx2.Client(
            transport=transport,
            timeout=self._timeout,
            follow_redirects=False,
            trust_env=False,
            headers={"User-Agent": self.user_agent, "Accept": "application/json", "Accept-Encoding": "gzip"},
        )

    def fetch(self, code: str) -> FetchResult:
        """``found`` with the product object, or ``not_found``; :class:`OffError` for anything else."""
        url = product_url(self.base_url, code, self.api_version)
        status, body = self._get(url)
        if status == 503:
            log.info("Open Food Facts answered 503; retrying once in %.0f s", RETRY_503_AFTER_S)
            self._sleep(RETRY_503_AFTER_S)
            status, body = self._get(url)
        if status == 429:
            raise OffError("rate_limited", "Open Food Facts asked us to slow down")
        if status in (301, 302, 303, 307, 308):
            raise OffError("redirect", f"Open Food Facts answered with a redirect (HTTP {status})")
        if status not in (200, 404):
            raise OffError(f"http_{status}", f"Open Food Facts answered HTTP {status}")
        if body is None:
            raise OffError("invalid_response", "Open Food Facts did not answer with JSON")
        try:
            doc = json.loads(body)
        except (UnicodeDecodeError, ValueError, RecursionError):
            raise OffError("invalid_response", "Open Food Facts answered with invalid JSON") from None
        if not isinstance(doc, dict):
            raise OffError("invalid_response", "Open Food Facts answered with an unexpected document")
        result = doc.get("result") if isinstance(doc.get("result"), dict) else {}
        if status == 404 or doc.get("status") == "failure":
            if result.get("id") == "product_not_found" or status == 404:
                return FetchResult("not_found")
            raise OffError("invalid_response", "Open Food Facts reported a failure")
        product = doc.get("product")
        if not isinstance(product, dict):
            raise OffError("invalid_response", "Open Food Facts answered without a product")
        return FetchResult("found", product)

    def fetch_label(self, code: str) -> Mapping[str, Any] | None:
        """The product's nutrition object ({} when it has none), or None when it could not be had: the first answer stands without it."""
        try:
            status, body = self._get(label_url(self.base_url, code))
            doc = json.loads(body) if status == 200 and body else None
        except (OffError, UnicodeDecodeError, ValueError, RecursionError):
            log.info("Open Food Facts did not give the numbers for one serving")
            return None
        product = doc.get("product") if isinstance(doc, dict) else None
        if not isinstance(product, dict):
            return None
        nutrition = product.get("nutrition")
        return nutrition if isinstance(nutrition, dict) else {}

    def fetch_photo(self, code: str, max_bytes: int) -> bytes | None:
        """The front of the package as Open Food Facts has it (a JPEG, not checked yet), or None when it has none we can use.
        :class:`OffError` when it could not be asked."""
        status, body = self._get(photo_url(self.base_url, code))
        if status == 429:
            raise OffError("rate_limited", "Open Food Facts asked us to slow down")
        if status == 404:
            return None
        if status != 200 or body is None:
            raise OffError(f"http_{status}", f"Open Food Facts answered HTTP {status}")
        try:
            doc = json.loads(body)
        except (UnicodeDecodeError, ValueError, RecursionError):
            raise OffError("invalid_response", "Open Food Facts answered with invalid JSON") from None
        product = doc.get("product") if isinstance(doc, dict) else None
        address = product.get("image_front_url") if isinstance(product, dict) else None
        if not is_photo_address(address, self.base_url):
            return None
        try:
            status, body = self._get(address, accept="image/jpeg", limit=max_bytes)
        except OffError as exc:
            if exc.kind == "too_large":
                return None
            raise
        if status in (429, 500, 502, 503, 504):
            raise OffError(f"http_{status}", f"Open Food Facts answered HTTP {status}")
        return body if status == 200 else None

    def _get(self, url: str, accept: str = "application/json", limit: int = MAX_RESPONSE_BYTES) -> tuple[int, bytes | None]:
        try:
            with self._client() as client, client.stream("GET", url, headers={"Accept": accept}) as response:
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                if response.status_code in (200, 404) and content_type != accept:
                    return response.status_code, None
                if response.status_code not in (200, 404):
                    return response.status_code, b""
                return response.status_code, egress.read_capped(response, limit)
        except egress.ResponseTooLarge:
            raise OffError("too_large", "The Open Food Facts answer was too large") from None
        except egress.BlockedAddress as exc:
            raise OffError("blocked_address", str(exc).split(":", 1)[0]) from None
        except httpx2.TimeoutException:
            raise OffError("timeout", "Open Food Facts did not answer in time") from None
        except httpx2.HTTPError as exc:
            raise OffError("connect_failed", f"Could not reach Open Food Facts ({exc.__class__.__name__})") from None


# --------------------------------------------------------------------------- #
# Payload trimming (what the cache keeps)
# --------------------------------------------------------------------------- #


def _kept_nutriment_key(key: str) -> bool:
    for name in KEPT_NUTRIENTS:
        if key == name or key.startswith(name + "_"):
            rest = key[len(name):]
            return rest in ("", "_100g", "_serving", "_prepared", "_prepared_100g", "_prepared_serving", "_unit")
    return False


def _finite_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            number = float(value)
        except OverflowError:  # a whole number of hundreds of digits (the browser twin reads it as Infinity)
            return None
    elif isinstance(value, str):
        try:
            number = float(value.strip().replace(",", "."))
        except ValueError:
            return None
    else:
        return None
    return number if math.isfinite(number) else None


def _string_list(value: Any, limit: int = MAX_TAGS) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value[:limit]:
        cleaned = clean_label(item, max_len=100)
        if cleaned:
            out.append(cleaned.casefold())
    return out


# The printed size of a whole pack, for the pantry (owner, 2026-12-22). FoodData Central writes some units as UN/ECE Recommendation 20
# codes ("144.0 OZA" is US fluid ounces, ONZ is ounces). Fixed, exact conversions (NIST Handbook 44, Appendix C).
_PACK_UNITS: dict[str, tuple[str, float]] = {
    **dict.fromkeys(("kg", "kilogram", "kilograms"), ("g", 1000.0)), **dict.fromkeys(("g", "gr", "gram", "grams"), ("g", 1.0)),
    **dict.fromkeys(("l", "liter", "liters", "litre", "litres"), ("ml", 1000.0)), "dl": ("ml", 100.0), "cl": ("ml", 10.0), "ml": ("ml", 1.0),
    "floz": ("ml", 29.5735295625), **dict.fromkeys(("oz", "ounce", "ounces"), ("g", 28.349523125)),
    **dict.fromkeys(("lb", "lbs", "pound", "pounds"), ("g", 453.59237)),
    "kgm": ("g", 1000.0), "grm": ("g", 1.0), "ltr": ("ml", 1000.0), "mlt": ("ml", 1.0), "oza": ("ml", 29.5735295625),
    "onz": ("g", 28.349523125), "lbr": ("g", 453.59237),
}
_IMPERIAL = {"oza", "onz", "lbr", "floz", "oz", "ounce", "ounces", "lb", "lbs", "pound", "pounds"}
_PACK_RE = re.compile(r"(?:(?<![0-9.,])([0-9]{1,3}) ?[x*\u00d7] ?)?(?<![0-9.,])([0-9]{1,9}(?:[.,][0-9]{1,4})?) ?"
                      r"(kgm|grm|ltr|mlt|oza|onz|lbr|kilograms?|kg|grams?|gr|g|lit(?:er|re)s?|l|dl|cl|ml|fl\.? ?oz|ounces?|oz|pounds?|lbs?)(?![a-z])")
MAX_PACK = 100_000.0  # grams or millilitres in one pack


def pack_size(text: Any) -> dict[str, Any] | None:
    """The whole pack's size in grams or millilitres from its printed size ("7.25 oz (205 g)", "6 x 330 ml", "1,5 L"), or None.
    A metric size is taken before ounces or pounds. "330 ml x 6" is left for the person to type. Twin: ``KH.off.packSize``."""
    if not isinstance(text, str):
        return None
    clean = text[:200].replace("\u00a0", " ").lower()
    if re.search(r"[a-z)] ?[x*\u00d7] ?[0-9]", clean):
        return None
    found = []
    for m in _PACK_RE.finditer(clean):
        number, unit = m[2], re.sub(r"[ .]", "", m[3])
        if unit in ("g", "ml") and re.fullmatch(r"[1-9][0-9]{0,2}[.,][0-9]{3}", number):
            number = re.sub(r"[.,]", "", number)  # 1,000 g is a thousand grams
        base, factor = _PACK_UNITS[unit]
        found.append((unit, base, int(m[1] or 1) * float(number.replace(",", ".")) * factor))
    if not found:
        return None
    pick = next((f for f in found if f[0] not in _IMPERIAL), found[0])
    amount = pick[2]
    if pick[0] in ("lb", "lbs", "pound", "pounds") and len(found) > 1 and found[1][0] in ("oz", "ounce", "ounces"):
        amount += found[1][2]  # 1 lb 4 oz
    amount = math.floor(amount * 10 + 0.5) / 10
    return {"amount": amount, "unit": pick[1]} if 0 < amount <= MAX_PACK else None


def trim_product(product: Mapping[str, Any]) -> dict[str, Any]:
    """The cached copy of a product: the requested fields only, text cleaned and capped, numbers
    coerced, nutriments reduced to the nutrients the mapping reads. Enough to re-run
    :func:`map_product` later without the network (``python -m app.admin remap-barcodes``)."""
    out: dict[str, Any] = {}
    for key in ("code", "lang"):
        cleaned = clean_label(product.get(key), max_len=40)
        if cleaned:
            out[key] = cleaned
    for key in ("product_name", "product_name_en", "generic_name", "brands", "quantity"):
        cleaned = clean_label(product.get(key), max_len=MAX_NAME_CHARS)
        if cleaned:
            out[key] = cleaned
    serving_size = clean_label(product.get("serving_size"), max_len=MAX_NAME_CHARS)
    if serving_size:
        out["serving_size"] = serving_size
    for key in ("ingredients_text", "ingredients_text_en"):
        cleaned = clean_text(product.get(key), max_len=MAX_INGREDIENTS_CHARS, keep_newlines=True)
        if cleaned:
            out[key] = cleaned
    for key in ("serving_quantity", "nova_group", "last_modified_t"):
        number = _finite_number(product.get(key))
        if number is not None:
            out[key] = number
    for key in ("serving_quantity_unit", "nutrition_data_per", "nutrition_data_prepared_per", "no_nutrition_data"):
        cleaned = clean_label(product.get(key), max_len=20)
        if cleaned:
            out[key] = cleaned.casefold()
    for key in ("additives_tags", "categories_tags", "countries_tags"):
        tags = _string_list(product.get(key))
        if tags:
            out[key] = tags
    nutriments = product.get("nutriments")
    kept: dict[str, Any] = {}
    if isinstance(nutriments, Mapping):
        for key, value in nutriments.items():
            if not isinstance(key, str) or not _kept_nutriment_key(key):
                continue
            if key.endswith("_unit"):
                unit = clean_label(value, max_len=10)
                if unit:
                    kept[key] = unit
                continue
            number = _finite_number(value)
            if number is not None:
                kept[key] = number
    out["nutriments"] = kept
    nutrition = product.get("nutrition")
    if isinstance(nutrition, Mapping):
        aggregated = _trim_aggregated(nutrition.get("aggregated_set"))
        serving = _trim_aggregated(nutrition.get("serving_set")) or _serving_set(nutrition.get("input_sets"))
        kept_sets = {name: value for name, value in (("aggregated_set", aggregated), ("serving_set", serving)) if value}
        if kept_sets:
            out["nutrition"] = kept_sets
    if product.get("label_asked") is True:
        out["label_asked"] = True
    return out


LABEL_SOURCES = ("packaging", "manufacturer")  # typed from the package; the later one wins


def _serving_set(sets: Any) -> dict[str, Any] | None:
    """What the package lists for one serving as sold, from the nutrition object's ``input_sets``."""
    nutrients: dict[str, Any] = {}
    quantity: float | None = None
    for source in LABEL_SOURCES:
        for item in (sets if isinstance(sets, list) else [])[:20]:
            if not isinstance(item, Mapping) or (item.get("source"), item.get("per"), item.get("preparation")) != (source, "serving", "as_sold"):
                continue
            trimmed = _trim_aggregated(item)
            if trimmed and trimmed["nutrients"]:
                nutrients.update(trimmed["nutrients"])
                quantity = trimmed.get("per_quantity", quantity)
    if not nutrients:
        return None
    return {"nutrients": nutrients, "per": "serving", "preparation": "as_sold", **({} if quantity is None else {"per_quantity": quantity})}


def _trim_aggregated(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, Mapping):
        return None
    nutrients = value.get("nutrients")
    if not isinstance(nutrients, Mapping):
        return None
    kept: dict[str, Any] = {}
    for name in KEPT_NUTRIENTS:
        item = nutrients.get(name)
        if not isinstance(item, Mapping):
            continue
        number = _finite_number(item.get("value"))
        unit = clean_label(item.get("unit"), max_len=10)
        if number is not None and unit:
            kept[name] = {"value": number, "unit": unit}
    out: dict[str, Any] = {"nutrients": kept}
    for key in ("per", "preparation"):
        cleaned = clean_label(value.get(key), max_len=20)
        if cleaned:
            out[key] = cleaned.casefold()
    quantity = _finite_number(value.get("per_quantity"))
    if quantity is not None and out.get("per") == "serving":
        out["per_quantity"] = quantity
    return out


# --------------------------------------------------------------------------- #
# API 3.5+ nutrition object
# --------------------------------------------------------------------------- #

# (multiply, divide) to grams; dividing by 1000 keeps 350 mg → 0.35 g exact in binary floating point.
_UNIT_TO_GRAMS: dict[str, tuple[float, float]] = {
    "g": (1.0, 1.0), "mg": (1.0, 1000.0), "µg": (1.0, 1e6), "μg": (1.0, 1e6), "mcg": (1.0, 1e6), "ug": (1.0, 1e6),
    "kg": (1000.0, 1.0),
}


def parse_nutrition_v35(product: Mapping[str, Any], which: str = "aggregated_set") -> dict[str, float]:
    """Flat ``nutriments`` (``<name>_100g`` / ``<name>_serving``, OFF standard units) from the API 3.5+
    ``nutrition.aggregated_set`` (``per``: ``100g``, ``100ml`` or ``serving``; ``preparation``:
    ``as_sold`` or ``prepared``; each nutrient ``{value, unit}``). Unknown units are skipped. ``which``: ``serving_set`` for the
    label's own column (:func:`_serving_set`)."""
    nutrition = product.get("nutrition")
    aggregated = nutrition.get(which) if isinstance(nutrition, Mapping) else None
    if not isinstance(aggregated, Mapping) or not isinstance(aggregated.get("nutrients"), Mapping):
        return {}
    per = str(aggregated.get("per") or "100g").lower()
    suffix = "_serving" if per == "serving" else "_100g"
    infix = "_prepared" if str(aggregated.get("preparation") or "as_sold").lower() == "prepared" else ""
    out: dict[str, float] = {}
    for name, item in aggregated["nutrients"].items():
        if name not in KEPT_NUTRIENTS or not isinstance(item, Mapping):
            continue
        value = _finite_number(item.get("value"))
        unit = str(item.get("unit") or "").strip()
        if value is None:
            continue
        if name.startswith("energy"):
            if unit.lower() == "kcal":
                key = "energy-kcal"
            elif unit.lower() == "kj":
                key = "energy-kj" if name != "energy" else "energy"
            else:
                continue
            out[f"{key}{infix}{suffix}"] = value
            continue
        factor = _UNIT_TO_GRAMS.get(unit) or _UNIT_TO_GRAMS.get(unit.lower())
        if factor is None:
            continue
        out[f"{name}{infix}{suffix}"] = value * factor[0] / factor[1]
    return out


# --------------------------------------------------------------------------- #
# Mapping
# --------------------------------------------------------------------------- #


@dataclass
class Mapped:
    """A product mapped to ``insert_food`` arguments plus the barcode fields."""

    status: Status
    name: str
    brand: str | None = None
    category: str | None = None
    serving_desc: str = "100 g"
    serving_g: float = 100.0
    nutrients: dict[str, float | None] = field(default_factory=dict)
    flags: list[str] = field(default_factory=list)
    kidney_notes: str | None = None
    ingredients_text: str | None = None
    additives: list[str] = field(default_factory=list)
    # Quality codes in a stable order; "implausible:<key>" and "filled_from_<src>:<key>" name a nutrient.
    quality: list[str] = field(default_factory=list)
    us_label: bool = False  # the product is sold in the US or Canada (countries_tags)
    country_known: bool = False  # countries_tags was present at all

    def food_kwargs(self) -> dict[str, Any]:
        return {
            "name": self.name, "brand": self.brand, "category": self.category, "serving_desc": self.serving_desc,
            "serving_g": self.serving_g, "nutrients": self.nutrients, "flags": self.flags, "kidney_notes": self.kidney_notes,
        }


def _per_value(nutriments: Mapping[str, Any], name: str, infix: str, per_serving_label: bool, serving_g: float) -> float | None:
    """A per-serving value in OFF's standard unit, or ``None``."""
    if per_serving_label:
        direct = _finite_number(nutriments.get(f"{name}{infix}_serving"))
        if direct is not None:
            return direct
    per_100 = _finite_number(nutriments.get(f"{name}{infix}_100g"))
    if per_100 is None:
        return None
    worked_out = per_100 * serving_g / 100.0
    # A record can hold both, and the serving's is what the label says (160 calories, not 48.5 x 3.25 = 158). It is used only when
    # the two agree: some records repeat the 100 g number as the serving's.
    serving = _finite_number(nutriments.get(f"{name}{infix}_serving"))
    return serving if serving is not None and abs(serving - worked_out) <= 0.05 * worked_out else worked_out


def _has_any(nutriments: Mapping[str, Any], infix: str) -> bool:
    for name in KEPT_NUTRIENTS:
        for suffix in ("_100g", "_serving"):
            if _finite_number(nutriments.get(f"{name}{infix}{suffix}")) is not None:
                return True
    return False


def _category(tags: Iterable[str]) -> str | None:
    tag_set = set(tags)
    for keys, category in CATEGORY_MAP:
        if tag_set.intersection(keys):
            return category
    return None


def _v35_per(product: Mapping[str, Any]) -> str | None:
    """``per`` of the API 3.5+ ``nutrition.aggregated_set`` (``100g``, ``100ml``, ``serving``), or None."""
    nutrition = product.get("nutrition")
    aggregated = nutrition.get("aggregated_set") if isinstance(nutrition, Mapping) else None
    if not isinstance(aggregated, Mapping):
        return None
    return str(aggregated.get("per") or "100g").lower()


FIRST_WATER_RE = re.compile(r"\s*(?:[a-z]+ ){0,2}water\b", re.IGNORECASE)


def _ready_to_drink(product: Mapping[str, Any]) -> bool:
    """A drink filed under powders (a 325 mL shake under "milk powders"): its serving is in mL, and water is its first ingredient."""
    return (str(product.get("serving_quantity_unit") or "").casefold() == "ml"
            and bool(FIRST_WATER_RE.match(str(product.get("ingredients_text_en") or product.get("ingredients_text") or ""))))


def is_liquid(product: Mapping[str, Any], categories: Iterable[str]) -> bool:
    """A drink or other liquid: a serving in mL, a label per 100 mL, or a beverage that is not a powder.
    The serving text ("100 mL") and the fluid count use this one test (review: a per-100 mL juice without a
    serving quantity read "100 mL" but counted no fluid)."""
    tags = set(categories)
    if tags.intersection(DRY_TAGS) and not _ready_to_drink(product):
        return False
    unit = str(product.get("serving_quantity_unit") or "").casefold()
    per = str(product.get("nutrition_data_per") or _v35_per(product) or "").casefold()
    return unit == "ml" or per == "100ml" or "en:beverages" in tags


def _serving(product: Mapping[str, Any], liquid: bool) -> tuple[float, str, list[str]]:
    quality: list[str] = []
    quantity = _finite_number(product.get("serving_quantity"))
    unit = str(product.get("serving_quantity_unit") or "").strip().casefold()
    if quantity is not None and 0 < quantity <= MAX_SERVING_G and unit in ("g", "ml"):
        if unit == "ml":
            quality.append("ml_as_g")
        text = clean_label(product.get("serving_size"), max_len=MAX_SERVING_DESC_CHARS)
        return quantity, text or f"{quantity:g} {'mL' if unit == 'ml' else 'g'}", quality
    quality.append("no_serving")
    return 100.0, ("100 mL" if liquid else "100 g"), quality


# US labels print these in steps of 10 mg (:data:`app.nutrients.LABEL_STEPS`; sodium above 140 mg).
LABEL_MINERALS = ("sodium_mg", "potassium_mg", "phosphorus_mg", "calcium_mg")
SALT_WORD_RE = re.compile(r"(?<![a-z])(?:salt|sodium chloride)(?![a-z])")
NOT_SALT_RE = re.compile(r"(?<![a-z])(?:(?:no|without|zero|low|potassium|substitute)[ -](?:added[ -])?salt|salt[ -](?:free|substitute))(?![a-z])")


def doubtful(nutrients: Mapping[str, float | None], serving_g: float, ingredients: str | None, us_label: bool) -> list[str]:
    """Quality codes for numbers that were probably typed wrong into Open Food Facts (owner, 2026-12-26: a 325 mL shake whose
    label says 320 mg of potassium was listed with 320 mg in 100 g, so the app showed 1,041 mg). Pure.

    ``whole_serving:<key>``: on a US label, two or more minerals are a multiple of 10 mg per 100 g, as labels print them, and
    do not come out as one for the serving. Numbers worked out from the label do the opposite.
    ``whole_serving_all``: the calories and macros show the same sign.
    ``sodium_zero``: no sodium, or a stray 0.00000007 g, in a food with salt in its ingredients."""
    codes: list[str] = []
    ratio = serving_g / 100.0
    if us_label and abs(ratio - 1.0) > 0.05:
        typed: list[str] = []
        off_step = False
        for key in LABEL_MINERALS:
            value = nutrients.get(key)
            if value is None or value / ratio < 50:
                continue
            per_100 = value / ratio
            if abs(per_100 - 10 * round(per_100 / 10)) <= max(0.2, per_100 / 1000):
                typed.append(key)
                off_step = off_step or abs(value - 10 * round(value / 10)) > 0.6
        if len(typed) >= 2 and off_step:
            codes.extend(f"whole_serving:{key}" for key in typed)
            macros = [nutrients.get(key) for key in ("calories_kcal", "carbs_g", "protein_g", "fat_g")]
            if all(v is not None for v in macros):
                kcal, *grams = [v / ratio for v in macros]  # type: ignore[operator]
                if kcal >= 50 and abs(kcal - 10 * round(kcal / 10)) <= 0.2 and all(abs(g - round(g)) <= 0.04 for g in grams):
                    codes.append("whole_serving_all")
    sodium = nutrients.get("sodium_mg")
    if sodium is not None and sodium < 0.5 and ingredients and SALT_WORD_RE.search(NOT_SALT_RE.sub(" ", ingredients.lower())):
        codes.append("sodium_zero")
    return codes


def settle(nutrients: dict[str, float | None], codes: Iterable[str], serving_g: float) -> list[str]:
    """Put right the numbers named by :func:`doubtful`, and return the codes to keep. A mineral with a whole serving's amount in the per
    100 g box is shown as the serving's (``per_serving:<key>``, with a note to check it; owner, 2026-12-26: "its not getting all the
    data"). A sodium of 0 that cannot be right becomes unknown."""
    kept: list[str] = []
    for code in codes:
        name, _, key = code.partition(":")
        if name == "whole_serving":
            nutrients[key] = 10.0 * round(nutrients[key] * 100.0 / serving_g / 10)  # type: ignore[operator]
            code = f"per_serving:{key}"
        elif name == "whole_serving_all":
            for other, amount in nutrients.items():
                if amount is not None and other not in LABEL_MINERALS and other != "fluid_ml":
                    nutrients[other] = amount * 100.0 / serving_g
            code = "per_serving_all"
        elif name == "sodium_zero":
            nutrients["sodium_mg"] = None
        kept.append(code)
    return kept


SAME_LABEL = 0.15


MACROS = (("fat", 9, "fat_g"), ("carbohydrates", 4, "carbs_g"), ("proteins", 4, "protein_g"))


def _misfit(values: dict[str, float], nutriments: Mapping[str, Any], serving_g: float) -> str | None:
    """One macro typed wrong in the serving's column: it disagrees with the 100 g one, and only the 100 g one fits the calories. That
    number is taken out of ``values``, so the 100 g one is used, and its key is returned. The real shake of 2026-12-26: 1 g of fat for
    the serving, 0.9 g in 100 g (2.9 g in the 325 mL), and a label that says 3 g."""
    grams = {name: values.get(f"{name}_serving") for name, _, _ in MACROS}
    if any(v is None for v in grams.values()):
        return None

    def gap(changed: Mapping[str, float]) -> float:
        return abs(values["energy-kcal_serving"] - sum(factor * changed.get(name, grams[name]) for name, factor, _ in MACROS))  # type: ignore[operator]

    best: tuple[float, str, str] | None = None
    for name, _, key in MACROS:
        per_100 = _finite_number(nutriments.get(f"{name}_100g"))
        if per_100 is None:
            continue
        other = per_100 * serving_g / 100.0
        if abs(other - grams[name]) <= max(1.0, SAME_LABEL * max(other, grams[name])):  # type: ignore[operator, type-var]
            continue
        left = gap({name: other})
        if gap({}) > 10 and left <= gap({}) / 2 and (best is None or left < best[0]):
            best = (left, name, key)
    if best is None:
        return None
    del values[f"{best[1]}_serving"]
    if best[1] == "carbohydrates":
        values.pop("carbohydrates-total_serving", None)
    return best[2]


def _label_values(product: Mapping[str, Any], nutriments: Mapping[str, Any], serving_g: float) -> dict[str, float]:
    """The label's own numbers for one serving (``<name>_serving``), or nothing when they do not fit the rest of the record: another
    serving size, or calories that are not the serving's (the 100 g numbers typed into both columns)."""
    nutrition = product.get("nutrition")
    chosen = nutrition.get("serving_set") if isinstance(nutrition, Mapping) else None
    if not isinstance(chosen, Mapping):
        return {}
    values = parse_nutrition_v35(product, "serving_set")
    size = chosen.get("per_quantity")
    if size is not None and abs(size - serving_g) > 0.05 * serving_g:
        return {}
    kcal = values.get("energy-kcal_serving")
    per_100 = _finite_number(nutriments.get("energy-kcal_100g"))
    if kcal is None or (per_100 is not None and abs(kcal - per_100 * serving_g / 100.0) > max(SAME_LABEL * kcal, 10.0)):
        return {}
    if "sodium_serving" not in values and "salt_serving" in values:
        values["sodium_serving"] = values["salt_serving"] / SALT_PER_SODIUM
    return values


def map_product(product: Mapping[str, Any], gtin14: str, *, as_listed: bool = False) -> Mapped:
    """Map an Open Food Facts product (fresh or trimmed) to the app's food model (note 03 R3). ``as_listed``: keep its numbers as
    they are there, wrong or not, for a person who is about to correct them (:func:`app.off_send.plan`)."""
    product = trim_product(product)
    code = off_code(gtin14)
    name = (
        clean_label(product.get("product_name"), max_len=MAX_NAME_CHARS)
        or clean_label(product.get("product_name_en"), max_len=MAX_NAME_CHARS)
        or clean_label(product.get("generic_name"), max_len=MAX_NAME_CHARS)
        or f"Product {code}"
    )
    brands = product.get("brands") or ""
    brand = clean_label(brands.split(",")[0], max_len=MAX_NAME_CHARS) if isinstance(brands, str) else None
    categories = product.get("categories_tags") or []
    countries = product.get("countries_tags") or []
    us_label = any(tag in countries for tag in US_CA_TAGS)
    ingredients = product.get("ingredients_text_en") or product.get("ingredients_text")

    nutriments: dict[str, Any] = dict(product.get("nutriments") or {})
    v35 = False
    if not _has_any(nutriments, "") and not _has_any(nutriments, "_prepared"):
        nutriments = parse_nutrition_v35(product)  # API 3.5+ shape (empty `nutriments`)
        v35 = True

    liquid = is_liquid(product, categories)
    serving_g, serving_desc, quality = _serving(product, liquid)

    infix = ""
    if not _has_any(nutriments, "") and _has_any(nutriments, "_prepared"):
        infix = "_prepared"
        quality.append("prepared_values")
        # The nutrients are per serving *as prepared*, but the weight is the product as sold (a 70.9 g serving of
        # dry macaroni makes a 198 g cup): say so, and the log refuses grams for it (foods.weight_known).
        suffix = " as sold, prepared"
        serving_desc = f"{serving_desc[: MAX_SERVING_DESC_CHARS - len(suffix)]}{suffix}"
    per_key = "nutrition_data_prepared_per" if infix else "nutrition_data_per"
    per_serving_label = str(product.get(per_key) or "") == "serving" or (v35 and _v35_per(product) == "serving")
    # Per-serving values without a serving weight cannot be stored as "per 100 g" (review L6): the product is
    # treated as having no usable nutrition facts, and the person enters it from the label.
    weight_unknown = per_serving_label and "no_serving" in quality

    label = {} if as_listed or infix or per_serving_label or "no_serving" in quality else _label_values(product, nutriments, serving_g)
    misfit = _misfit(label, nutriments, serving_g) if label else None
    if "carbohydrates_serving" in label and "carbohydrates-total_serving" not in label:
        nutriments = {k: v for k, v in nutriments.items() if not k.startswith("carbohydrates-total")}

    def value(name: str) -> float | None:
        if f"{name}_serving" in label:
            return label[f"{name}_serving"]
        return _per_value(nutriments, name, infix, per_serving_label, serving_g)

    nutrients: dict[str, float | None] = {}
    kcal = value("energy-kcal")
    if kcal is None:
        kj = value("energy-kj")
        if kj is None:
            kj = value("energy")
        kcal = None if kj is None else kj / KJ_PER_KCAL
    nutrients["calories_kcal"] = kcal
    carbs_total = value("carbohydrates-total")
    nutrients["carbs_g"] = carbs_total if carbs_total is not None else value("carbohydrates")
    if carbs_total is None and nutrients["carbs_g"] is not None and not us_label:
        quality.append("carbs_available")
    for key, (off_name, factor) in NUTRIENT_MAP.items():
        raw = value(off_name)
        nutrients[key] = None if raw is None else raw * factor
    sodium = value("sodium")
    salt = value("salt")
    if sodium is not None:
        nutrients["sodium_mg"] = sodium * 1000.0
        # EU labels declare salt, not sodium (Regulation (EU) 1169/2011), and OFF then derives sodium as
        # salt / 2.5: say so when a non-US label carries both and they match that factor.
        if not us_label and salt is not None and abs(sodium * SALT_PER_SODIUM - salt) <= 0.01 * salt + 1e-9:
            quality.append("sodium_from_salt")
    else:
        nutrients["sodium_mg"] = None if salt is None else salt * 1000.0 / SALT_PER_SODIUM
        if salt is not None:
            quality.append("sodium_from_salt")

    # Plausibility (judged per 100 g or 100 mL), then the model bounds.
    implausible: list[str] = []
    is_salt = SALT_TAG in categories
    for key, limit in MAX_PER_100.items():
        v = nutrients.get(key)
        if v is None:
            continue
        per_100 = v * 100.0 / serving_g
        if v < 0 or v > MAX_NUTRIENT_VALUE or (per_100 > limit and not (key == "sodium_mg" and is_salt)):
            nutrients[key] = None
            implausible.append(key)
    quality.extend(f"implausible:{key}" for key in implausible)
    if not as_listed and not per_serving_label and "no_serving" not in quality:
        listed = [key for key in LABEL_MINERALS if f"{key.removesuffix('_mg')}_serving" in label]
        rest = {key: None if key in listed else v for key, v in nutrients.items()}  # the label's own numbers are not doubted
        doubts = settle(rest, doubtful(rest, serving_g, ingredients, us_label), serving_g)
        nutrients.update({key: v for key, v in rest.items() if key not in listed})
        quality.extend(doubts)
        if misfit:
            quality.append(f"two_amounts:{misfit}")
        if US_TAG in countries:
            nutrients = as_printed(nutrients)

    no_nutrition = weight_unknown or str(product.get("no_nutrition_data") or "") == "on" or all(
        nutrients.get(k) is None for k in ("calories_kcal", "protein_g", "fat_g", "carbs_g")
    )
    if weight_unknown:
        quality.append("serving_weight_unknown")

    energy_parts = [nutrients.get(k) for k in ("calories_kcal", "carbs_g", "protein_g", "fat_g")]
    if all(v is not None for v in energy_parts):
        kcal_100 = energy_parts[0] * 100.0 / serving_g  # type: ignore[operator]
        computed_100 = (4 * energy_parts[1] + 4 * energy_parts[2] + 9 * energy_parts[3]) * 100.0 / serving_g  # type: ignore[operator]
        diff = abs(kcal_100 - computed_100)
        if diff > ENERGY_MISMATCH_FRACTION * kcal_100 and diff > ENERGY_MISMATCH_MIN_KCAL:
            quality.append("energy_mismatch")

    scan = additives.scan(product.get("additives_tags"), ingredients, name)
    flags = list(scan.flags)
    if liquid:  # the same test as the "100 mL" serving text (1 mL counted as 1 g)
        flags.append("counts_as_fluid")
        nutrients["fluid_ml"] = serving_g
    else:
        nutrients["fluid_ml"] = 0.0
    if product.get("nova_group") == 4:
        flags.append("processed")
    sugars_100 = None if nutrients.get("sugar_g") is None else nutrients["sugar_g"] * 100.0 / serving_g  # type: ignore[operator]
    if SWEETENED_BEVERAGE_TAG in categories and sugars_100 is not None and sugars_100 >= HIGH_GI_MIN_SUGARS_PER_100:
        flags.append("high_gi")
    if ALCOHOLIC_BEVERAGES_TAG in categories:
        flags.append("alcohol")

    for key in ("potassium_mg", "phosphorus_mg"):
        if nutrients.get(key) is None:
            quality.append(key.split("_")[0] + "_unknown")
    quality.insert(0, "crowd_sourced")
    if no_nutrition:
        quality.append("no_nutrition")

    kidney_notes = scan.kidney_notes or (" ".join(scan.notes)[:1000] or None)
    return Mapped(
        status="no_nutrition" if no_nutrition else "found",
        name=name,
        brand=brand,
        category=_category(categories),
        serving_desc=serving_desc,
        serving_g=serving_g,
        nutrients=nutrients,
        flags=flags,
        kidney_notes=kidney_notes,
        ingredients_text=clean_text(ingredients, max_len=MAX_INGREDIENTS_CHARS, keep_newlines=True),
        additives=scan.additives,
        quality=list(dict.fromkeys(quality)),
        us_label=us_label,
        country_known=bool(countries),
    )


def quality_items(codes: Iterable[str]) -> list[dict[str, str]]:
    """``[{"code", "message"}]`` for the API, in the stored order. A stored code may name a nutrient
    after a colon (``implausible:sodium_mg``, ``filled_from_usda:potassium_mg``)."""
    from .nutrients import NUTRIENT_BY_KEY

    items: list[dict[str, str]] = []
    for stored in codes:
        code, _, key = str(stored).partition(":")
        if code in KIDNEY_QUALITY and EDITION != "kidney":
            continue
        message = QUALITY_MESSAGES.get(code)
        if message is None:
            continue  # a code from a newer version this one does not know
        if key:
            nutrient = NUTRIENT_BY_KEY.get(key)
            label = nutrient.label.lower() if nutrient else key
            if code in ("whole_serving", "per_serving") and items and items[-1]["code"] == code:  # one sentence for all of them
                items[-1]["message"] = f"{items[-1]['message'][:-1]}, {label}."
                continue
            message = f"{message}: {label}."
        elif code in ("whole_serving", "per_serving", "implausible", "filled_from_usda", "filled_from_off"):
            message = f"{message}."
        items.append({"code": code, "message": message})
    return items
