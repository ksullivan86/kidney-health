"""The pantry's links: the person's Grocy stock and Tandoor's "on hand" mark (design note 41 §5).

Both clients are :class:`app.list_sync.apps.ListApp`, so every request goes through the same checked connection as the shopping
list link: the admin's home addresses in ``LIST_SYNC_ALLOWED_HOSTS``, plain ``http`` only to those, no redirects, at most 1 MiB of
answer, 15 seconds per request. What is sent: the key in the app's header, item names and amounts. Nothing about the person.

Request shapes were read from each project's source on 2026-12-10 (``grocy.openapi.json``; Tandoor's ``cookbook/serializer.py``
and ``cookbook/views/api.py``) and are pinned by fakes in ``tests/test_pantry_links.py``.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

from .list_sync.apps import Grocy, ListApp, ListAppError

PANTRY_APPS: dict[str, dict[str, str]] = {
    "grocy": {"name": "Grocy", "key_name": "API key",
              "key_help": "In Grocy, open Settings (the wrench), then Manage API keys, then Add."},
    "tandoor": {"name": "Tandoor", "key_name": "API token",
                "key_help": "In Tandoor, open Settings, then API, and make a token with read and write access."},
}

GRAM_UNITS = {"g": 1.0, "gr": 1.0, "gram": 1.0, "grams": 1.0, "gramm": 1.0, "gramme": 1.0, "grammes": 1.0,
              "kg": 1000.0, "kilo": 1000.0, "kilos": 1000.0, "kilogram": 1000.0, "kilograms": 1000.0, "kilogramm": 1000.0}
FRIDGE_WORDS = re.compile(r"fridge|refrigerator|kühlschrank|kuehlschrank|chiller", re.IGNORECASE)
FREEZER_WORDS = re.compile(r"freezer|frozen|gefrier|tiefkühl|tiefkuehl", re.IGNORECASE)
NEVER = "2999-12-31"  # Grocy's "never goes bad"
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
BARCODE = re.compile(r"^\d{8,14}$")
MAX_STOCK = 1000
TANDOOR_PAGE = 50


@dataclass(frozen=True)
class StockLine:
    """One Grocy product in stock, as the pantry keeps it."""

    product_id: str
    name: str
    unit: str | None  # "g" or "kg" when Grocy counts it by weight, else None
    packs: int
    open_g: float | None  # grams in stock for a product counted by weight
    opened: bool  # a product counted in pieces has an open one
    best_before: str | None
    barcode: str | None
    place: str


def unit_factor(name: Any) -> float | None:
    return GRAM_UNITS.get(str(name).strip().lower()) if isinstance(name, str) else None


def _num(value: Any) -> float | None:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) and n >= 0 else None


def _int_id(value: Any) -> int | None:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


class GrocyStock(Grocy):
    """Grocy's stock: what is in stock, its units, places and barcodes; taking an amount out."""

    def test(self) -> list[Any]:
        self.request("GET", self.test_path)  # api/system/info; the pantry needs no shopping list
        return []

    def stock(self) -> list[StockLine]:
        entries = self.request("GET", "api/stock")
        units = self.request("GET", "api/objects/quantity_units")
        places = self.request("GET", "api/objects/locations")
        codes = self.request("GET", "api/objects/product_barcodes")
        if not all(isinstance(x, list) for x in (entries, units, places, codes)):
            raise ListAppError("app_error")
        unit_names = {_int_id(u.get("id")): u.get("name") for u in units if isinstance(u, dict)}
        place_of: dict[int | None, str] = {}
        for loc in places:
            if not isinstance(loc, dict):
                continue
            # is_freezer is a column of Grocy's locations table (not in its OpenAPI file); the name is the fallback.
            name = str(loc.get("name") or "")
            frozen = str(loc.get("is_freezer", "0")) in ("1", "true", "True") or bool(FREEZER_WORDS.search(name))
            place_of[_int_id(loc.get("id"))] = "freezer" if frozen else "fridge" if FRIDGE_WORDS.search(name) else "cupboard"
        barcode_of: dict[int, str] = {}
        for code in codes:
            if isinstance(code, dict):
                pid, text = _int_id(code.get("product_id")), str(code.get("barcode") or "").strip()
                if pid and BARCODE.match(text) and pid not in barcode_of:
                    barcode_of[pid] = text
        out: list[StockLine] = []
        for entry in entries[:MAX_STOCK]:
            product = entry.get("product") if isinstance(entry, dict) else None
            pid = _int_id(entry.get("product_id")) if isinstance(entry, dict) else None
            amount = _num(entry.get("amount")) if isinstance(entry, dict) else None
            if not isinstance(product, dict) or pid is None or amount is None:
                continue
            name = str(product.get("name") or "").strip()[:120] or f"Grocy product {pid}"
            unit_name = unit_names.get(_int_id(product.get("qu_id_stock")))
            factor = unit_factor(unit_name)
            best = str(entry.get("best_before_date") or "")
            best_before = best if DATE.match(best) and best != NEVER else None
            if factor is not None:
                grams = min(amount * factor, 100_000.0)
                line = StockLine(str(pid), name, "kg" if factor == 1000.0 else "g", 0, math.floor(grams * 10 + 0.5) / 10, False,
                                 best_before, barcode_of.get(pid), place_of.get(_int_id(product.get("location_id")), "cupboard"))
            else:
                opened = min(_num(entry.get("amount_opened")) or 0.0, amount)
                line = StockLine(str(pid), name, None, min(int(math.floor(amount - opened)), 999), None, opened > 0, best_before,
                                 barcode_of.get(pid), place_of.get(_int_id(product.get("location_id")), "cupboard"))
            out.append(line)
        return out

    def consume(self, product_id: str, amount: float) -> None:
        """Take ``amount`` (in the product's stock unit) out. ``exact_amount``: the food itself, even for a product Grocy weighs
        with its container."""
        self.request("POST", f"api/stock/products/{int(product_id)}/consume",
                     body={"amount": amount, "transaction_type": "consume", "spoiled": False, "exact_amount": True})


class Tandoor(ListApp):
    """Tandoor's foods: find one by its exact name and set whether it is on hand."""

    app = "tandoor"
    test_path = "api/food/"

    def test(self) -> list[Any]:
        self.request("GET", self.test_path, params={"page_size": 1})
        return []

    def find_food(self, name: str) -> dict[str, Any] | None:
        data = self.request("GET", "api/food/", params={"query": name, "page_size": TANDOOR_PAGE})
        results = data.get("results") if isinstance(data, dict) else None
        if not isinstance(results, list):
            raise ListAppError("app_error")
        want = name.strip().casefold()
        for food in results:
            if isinstance(food, dict) and _int_id(food.get("id")) and str(food.get("name") or "").strip().casefold() == want:
                return food
        return None

    def set_on_hand(self, food_id: int, on_hand: bool) -> None:
        self.request("PATCH", f"api/food/{int(food_id)}/", body={"food_onhand": bool(on_hand)})


CLIENTS: dict[str, type[ListApp]] = {"grocy": GrocyStock, "tandoor": Tandoor}
