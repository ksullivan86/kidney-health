"""Ask offers to put things on a shopping list: ``add_to_list`` (design note 53 §10, "Ask can do all of it").

When the person asks to add things to a list ("put milk and eggs on the Costco list", "add what this recipe needs"), the model
may call this tool. Like a taste and a problem report, it is **always a card**, whatever the person's trust setting:

* :func:`propose` checks the call, finds the list the person named among the lists they can see, and returns the card. It
  writes **nothing**. :func:`app.ai.chat_save.save_now` refuses it.
* The card shows the list (one of theirs, or a new one by that name) and each item in boxes the person can change or untick.
  Nothing is added until they press **Add**; then the page (not the model) uses the normal ``/api/shopping-lists`` routes, and
  **Undo** or **Undo AI work** takes exactly those rows off again.
"""
from __future__ import annotations

from typing import Any, Mapping

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .. import shopping_lists as S
from ..mcp import tools as T
from . import chat as CH

TOOL_NAME = CH.LIST_TOOL  # "add_to_list"
MAX_ITEMS = 30

INPUT_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["items"],
    "properties": {
        "list": {"type": "string", "minLength": 1, "maxLength": S.NAME_MAX,
                 "description": "The list's name as the person said it, for example \"Costco run\". Leave it out for their first list."},
        "items": {"type": "array", "minItems": 1, "maxItems": MAX_ITEMS,
                  "items": {"type": "object", "additionalProperties": False, "required": ["name"],
                            "properties": {"name": {"type": "string", "minLength": 1, "maxLength": S.ITEM_MAX},
                                           "amount": {"type": "string", "maxLength": S.AMOUNT_MAX}}}}}}


class ItemArg(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=S.ITEM_MAX)
    amount: str = Field(default="", max_length=S.AMOUNT_MAX)

    @field_validator("name", "amount")
    @classmethod
    def _clean(cls, v: str) -> str:
        return S.clean_name("".join(ch for ch in v if ch.isprintable()))


class ListArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    list_name: str | None = Field(default=None, alias="list", min_length=1, max_length=S.NAME_MAX)
    items: list[ItemArg] = Field(min_length=1, max_length=MAX_ITEMS)


def propose(call: T.Call, arguments: Mapping[str, Any]) -> CH.SaveStep:
    """Check the call and build the card. Writes nothing (the person's starting lists may be made by reading them, as on the
    Kitchen screen). Raises :class:`app.mcp.tools.ToolError` for a call that cannot be a card."""
    try:
        args = ListArgs.model_validate(dict(arguments))
    except ValidationError as exc:
        raise T.ToolError(T.describe(exc)) from None
    items = [{"name": i.name, "amount": i.amount} for i in args.items if i.name]
    if not items:
        raise T.ToolError("Give each item a name.")
    lists = S.lists_of(call.conn, call.user.id)
    choices = [{"id": x["id"], "name": x["name"], "shared": x["shared"]} for x in lists]
    wanted = S.name_key(args.list_name) if args.list_name else None
    found = next((x for x in choices if S.name_key(x["name"]) == wanted), None) if wanted else (choices[0] if choices else None)
    pending = {"tool": TOOL_NAME, "list_id": found["id"] if found else None,
               "new_list": None if found else S.clean_name(args.list_name or "My list")[:S.NAME_MAX],
               "lists": choices, "items": items}
    return CH.SaveStep(pending=pending, questions=[])
