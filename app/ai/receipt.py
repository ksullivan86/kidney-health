"""Reading a receipt (design note 53 step 4): the checks the app makes on what the local AI copied.

A receipt can show a card number, a name or an address, so only the local AI on the private network reads it, and nothing the
model says is kept in the AI activity row. The model copies lines; the app decides what is kept:

* a line whose name fails the text policy (:func:`app.ai.guard.name_policy`) is dropped, and so is a repeat of the same line;
* a discount (a negative price) is taken off the line above it, never kept on its own; a line of 0 or less is dropped;
* from text (a PDF page, a pasted order email), a price that is not written in the text is dropped: the model may copy, never
  add up or invent;
* the store and the day are kept only when they look right (a day from 2000 to tomorrow); the person sees both and can change
  them before saving.

Each line comes back with up to three of the person's own foods that match its search name, and nothing is saved: the person
ticks the lines, links each to a food, and then saves the prices (``POST /api/prices``) and adds to the pantry.
"""
from __future__ import annotations

import math
from typing import Any, Callable

from .. import prices
from ..log import today_local
from . import guard, schemas
from .lab_report import numbers_in

NOTICE = "Read by your own AI. Check each line before you save it."
NOT_RECEIPT = "This does not look like a receipt."
UNSURE = "The AI could not read this receipt. Try a sharper photo, or paste the text instead."
NOT_IN_TEXT = "had a price that is not written in the text, so it was left out."


def _price_written(price: float, written: set[float]) -> bool:
    value = abs(price)
    return any(abs(value - n) <= 1e-9 * max(1.0, n) for n in written)


def judge(answer: schemas.ReceiptAnswer, search: Callable[[str], list[dict[str, Any]]], *, text: str | None = None) -> dict[str, Any]:
    """The lines to show, checked as the module says. ``text`` is the text that was read, when it was text."""
    if answer.status != "ok" or not answer.lines:
        status = answer.status if answer.status != "ok" else "not_receipt"
        return {"status": status, "message": NOT_RECEIPT if status == "not_receipt" else UNSURE, "store": None, "date": None,
                "lines": [], "dropped": [], "notice": NOTICE}
    written = numbers_in(text) if text is not None else None
    lines: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    for index, line in enumerate(answer.lines):
        if written is not None and not _price_written(line.price, written):
            dropped.append({"index": index, "reason": "not_in_text"})
            continue
        if line.price < 0:  # a discount: off the line above it
            if lines:
                lines[-1]["price"] = max(0.0, round(lines[-1]["price"] + line.price, 2))
                lines[-1]["discounted"] = True
            else:
                dropped.append({"index": index, "reason": "discount_alone"})
            continue
        name, why = guard.name_policy(line.name, schemas.MAX_NAME_CHARS)
        query, why2 = guard.name_policy(line.search, schemas.MAX_NAME_CHARS)
        if name is None or query is None:
            dropped.append({"index": index, "reason": f"text_policy:{why or why2}"})
            continue
        cents = prices.to_cents(line.price)
        if cents is None or cents == 0:
            dropped.append({"index": index, "reason": "price"})
            continue
        key = (name.casefold(), cents)
        if key in seen and written is None:  # the same line twice in a photo is often the model reading it twice
            dropped.append({"index": index, "reason": "repeated"})
            continue
        seen.add(key)
        amount, unit = prices.to_amount(line.amount, line.unit)
        candidates = [{"id": f.get("id"), "name": f.get("name"), "brand": f.get("brand"), "serving_g": f.get("serving_g")}
                      for f in search(query)[:3]]
        lines.append({"name": name, "search": query, "price": cents / 100, "amount": amount, "unit": unit, "discounted": False,
                      "candidates": candidates, "ticked": True})
    for line in lines:
        if line["price"] <= 0 or not math.isfinite(line["price"]):
            line["ticked"] = False
    store = prices.clean_text(answer.store, prices.STORE_MAX) if answer.store else None
    if store is not None:
        store, _ = guard.name_policy(store, prices.STORE_MAX)
    day = prices.clean_day(answer.date, today_local()) if answer.date else None
    verdict: dict[str, Any] = {"status": "ok" if lines else "unsure", "store": store, "date": day, "lines": lines, "dropped": dropped,
                               "notice": NOTICE}
    if not lines:
        verdict["message"] = UNSURE
    not_in_text = sum(1 for d in dropped if d["reason"] == "not_in_text")
    if not_in_text:
        verdict["dropped_notes"] = [f"{not_in_text} line{'' if not_in_text == 1 else 's'} {NOT_IN_TEXT}"]
    return verdict

