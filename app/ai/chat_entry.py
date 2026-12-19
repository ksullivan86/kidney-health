"""Ask changes a logged food: ``change_entry`` (owner, 2026-12-19: "change yesterday's orange chicken to orange chicken sauce,
keep the weight").

Like a list or a taste, it is **always a card**, whatever the person's trust setting:

* :func:`propose` finds the entry the person named on that day (the app matches the name, not the model), places the new
  food or amount with the MCP tools' own :func:`app.mcp.tools.place_items`, and returns the card: before and after, with the
  app's own numbers. It writes **nothing**. :func:`app.ai.chat_save.save_now` refuses it.
* When the person presses **Change**, the page (not the model) sends ``PUT /api/log/{id}`` with the new food or amount, and
  **Undo** or **Undo AI work** sends the old food and amount back the same way.
* A name that matches no entry, or several, is an error the model reads: it lists that day's entries so the model can call
  again with the right name or meal. Nothing about a low is ever refused or warned about here.
"""
from __future__ import annotations

import re
from typing import Any, Literal, Mapping

from pydantic import Field, ValidationError, field_validator

from .. import foods
from .. import log as food_log
from ..mcp import tools as T
from ..nutrients import MEALS, scale_nutrients
from . import chat as CH

TOOL_NAME = CH.ENTRY_TOOL  # "change_entry"
MAX_LISTED = 12  # entries named back to the model when the name matches none or several

INPUT_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["entry"],
    "properties": {
        "entry": {"type": "string", "minLength": 1, "maxLength": 100,
                  "description": "The logged food to change, by its name as the log shows it, for example \"Orange chicken\"."},
        "date": {"type": "string", "description": "YYYY-MM-DD of the entry. Leave it out for today."},
        "meal": {"type": "string", "enum": list(MEALS), "description": "The entry's meal, when the person said it."},
        "food": {"type": "string", "minLength": 1, "maxLength": 100,
                 "description": "The food to put in its place. Leave it out to keep the food and change only the amount."},
        "food_id": {"type": "integer", "minimum": 1, "description": "The new food's id from search_foods, when it gave one."},
        "fdc_id": {"type": "integer", "minimum": 1, "description": "A USDA food from search_foods (in_app false)."},
        "amount": {"type": "number", "exclusiveMinimum": 0,
                   "description": "A new amount. Leave it out to keep the amount the entry has."},
        "unit": {"type": "string", "minLength": 1, "maxLength": 40, "description": "The unit of amount, such as \"g\" or \"cup\"."},
    },
}


class EntryArgs(T._Args):
    entry: str = Field(min_length=1, max_length=100)
    date: str | None = None
    meal: Literal["breakfast", "lunch", "dinner", "snack"] | None = None
    food: str | None = Field(default=None, min_length=1, max_length=100)
    food_id: int | None = Field(default=None, ge=1, le=T.MAX_ROW_ID)
    fdc_id: int | None = Field(default=None, ge=1, le=T.MAX_ROW_ID)
    amount: float | None = Field(default=None, gt=0, le=T.MAX_GRAMS, allow_inf_nan=False)
    unit: str | None = Field(default=None, min_length=1, max_length=40)

    check_date = field_validator("date")(T._check_date)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _score(asked: list[str], name: str) -> int:
    """3: the same words; 2: every word asked is in the name; 1: some are; 0: none."""
    have = _words(name)
    if asked == have:
        return 3
    if all(w in have for w in asked):
        return 2
    return 1 if any(w in have for w in asked) else 0


def _line(row: Mapping[str, Any]) -> str:
    amount = f"{round(float(row['grams']))} g" if row["grams"] is not None else f"{round(float(row['servings']), 2)} serving(s)"
    return f"{row['food_name']} ({row['meal']}, {amount}, {row['status']})"


def find_entry(call: T.Call, day: str, meal: str | None, asked: str) -> Mapping[str, Any]:
    """The one entry of ``day`` (and ``meal``) whose name fits ``asked`` best. :class:`ToolError` when none or several do."""
    rows = food_log.fetch_entries(call.conn, call.user.id, day, day, meal=meal)
    where = f"{day}{f' ({meal})' if meal else ''}"
    if not rows:
        raise T.ToolError(f"There is nothing in the log on {where}. Ask the person which day it was.")
    words = _words(asked)
    scored = [(_score(words, str(r["food_name"])), r) for r in rows]
    best = max(s for s, _ in scored)
    found = [r for s, r in scored if s == best and s > 0]
    if len(found) == 1:
        return found[0]
    listed = "; ".join(_line(r) for r in (found or rows)[:MAX_LISTED])
    if not found:
        raise T.ToolError(f"No entry on {where} is called \"{asked}\". The entries there are: {listed}. Call again with one "
                          "of these names, or ask the person.")
    raise T.ToolError(f"Several entries on {where} fit \"{asked}\": {listed}. Call again with the meal or the full name, or "
                      "ask the person which one.")


def _view(name: str, brand: Any, servings: float, grams: float | None) -> dict[str, Any]:
    return {"name": name, "brand": brand, "servings": round(float(servings), 3),
            "grams": None if grams is None else round(float(grams), 1)}


def propose(call: T.Call, arguments: Mapping[str, Any]) -> CH.SaveStep:
    """Check the call and build the card. Writes nothing. Raises :class:`ToolError` for a call that cannot be a card."""
    try:
        args = EntryArgs.model_validate(dict(arguments))
    except ValidationError as exc:
        raise T.ToolError(T.describe(exc)) from None
    if args.food is None and args.amount is None:
        raise T.ToolError("Say the new food, the new amount, or both.")
    if args.amount is None and args.unit is not None:
        raise T.ToolError("A unit needs an amount.")
    day = args.date or food_log.today_local()
    row = find_entry(call, day, args.meal, args.entry)
    old_food = foods.fetch_food(call.conn, int(row["food_id"]))
    if old_food is None:
        raise T.ToolError("That entry's food is gone. Ask the person to change it in the app.")
    keep_grams = args.amount is None and row["grams"] is not None
    if args.food is None:  # the same food, a new amount
        item = T.MealItem(food=str(row["food_name"]), food_id=int(row["food_id"]), amount=args.amount, unit=args.unit)
    else:
        item = T.MealItem(food=args.food, food_id=args.food_id, fdc_id=args.fdc_id,
                          amount=float(row["grams"]) if keep_grams else args.amount, unit="g" if keep_grams else args.unit)
    placed, unresolved = T.place_items(call, [item])
    if unresolved:
        if keep_grams and unresolved[0].get("reason") in ("servings_only", "unknown_unit"):  # no usable weight: keep the servings
            placed, unresolved = T.place_items(call, [item.model_copy(update={"amount": None, "unit": None})])
            if placed:
                placed[0].servings = float(row["servings"])
        if unresolved:
            return CH.SaveStep(result=T.unresolved_result(unresolved, TOOL_NAME, date=day, entry=str(row["food_name"])),
                               questions=_questions(unresolved))
    one = placed[0]
    same_food = one.mapped is None and one.food_id == int(row["food_id"])
    if same_food and args.food is not None and args.amount is None:
        raise T.ToolError("That is the food the entry already has. Say what to change.")
    body: dict[str, Any] = {}
    if not same_food:
        body["food_id"] = one.food_id  # a USDA food: the page adds it first (imports) and swaps in its id
    if one.grams is not None and one.by_grams:  # as the log stores it: grams when given in grams, else servings
        body["grams"] = round(float(one.grams), 1)
    else:
        body["servings"] = round(float(one.servings), 4)
    undo: dict[str, Any] = {"food_id": int(row["food_id"])}
    if row["grams"] is not None:
        undo["grams"] = float(row["grams"])
    else:
        undo["servings"] = float(row["servings"])
    after_servings = float(one.servings)
    after_grams = None if one.grams is None else float(one.grams)
    before = _view(str(row["food_name"]), old_food["brand"], float(row["servings"]), row["grams"])
    after = {**_view(str(one.row["name"]), one.row["brand"], after_servings, after_grams),
             "food_id": one.food_id, "fdc_id": int(one.row["fdc_id"]) if one.mapped is not None else None,
             "new_food": one.mapped is not None}
    was = food_log.raw_nutrients(row)
    now = scale_nutrients(foods.raw_nutrients(one.row), after_servings)
    pending = {
        "tool": TOOL_NAME, "entry_id": int(row["id"]), "date": str(row["date"]), "meal": str(row["meal"]),
        "status": str(row["status"]), "before": before, "after": after,
        "imports": [int(one.row["fdc_id"])] if one.mapped is not None else [],
        "numbers": [{"title": "Before", "rows": CH.totals_rows(T.saved_totals([was]))},
                    {"title": "After", "rows": CH.totals_rows(T.saved_totals([now]))}],
        "payload": body, "undo_payload": undo,
    }
    return CH.SaveStep(pending=pending, questions=[])


def _questions(unresolved: list[dict[str, Any]]) -> list[dict[str, str]]:
    from . import chat_save  # the same wording as a food that cannot be logged (imported here: chat_save imports this module)
    return chat_save.person_questions(unresolved)
