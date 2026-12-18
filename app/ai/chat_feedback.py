"""Ask offers to send a problem or an idea: ``file_feedback`` (design note 51 step 2).

When the person says something is wrong with the app ("the scale keeps disconnecting") or wishes it did something ("I wish I
could plan by aisle"), the model may offer to send it to the person who runs the server. Like a taste, it is **always a card**,
whatever the person's trust setting:

* :func:`propose` is the only thing that runs for this tool. It checks the call and returns the card. It writes **nothing**.
  :func:`app.ai.chat_save.save_now` refuses it.
* The card shows the kind, a title and the text the model drafted, in boxes the person can change. Nothing is sent until they
  press **Send**; then the page (not the model) calls ``POST /api/feedback`` with the screen "Ask AI" and what the boxes hold.
* The text is the person's own words as the model summed them up. The prompt tells the model to leave out health details and
  numbers; the person sees and can edit every word before anything is sent.

A message about a low or an emergency gets the app's own cards first, as any Ask message does, so this tool never follows one.
"""
from __future__ import annotations

from typing import Any, Literal, Mapping

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from .. import feedback
from ..mcp import tools as T
from . import chat as CH

TOOL_NAME = CH.FEEDBACK_TOOL  # "file_feedback"
SCREEN = "Ask AI"  # the screen name the card sends (js/views/feedback.js SCREEN.ask)
PATH = "/api/feedback"  # the page's POST on Send

INPUT_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["kind", "title", "details"],
    "properties": {
        "kind": {"type": "string", "enum": ["bug", "idea"],
                 "description": "bug when something in the app is wrong or broken; idea when they wish it did something."},
        "title": {"type": "string", "minLength": 1, "maxLength": feedback.MAX_TITLE,
                  "description": "A few plain words, for example \"Scale loses its link\"."},
        "details": {"type": "string", "minLength": 1, "maxLength": feedback.MAX_TEXT,
                    "description": "What they said, in one to three short sentences, without health details or numbers."}}}


class FeedbackArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    kind: Literal["bug", "idea"]
    title: str = Field(min_length=1, max_length=feedback.MAX_TITLE)
    details: str = Field(min_length=1, max_length=feedback.MAX_TEXT)

    @field_validator("title")
    @classmethod
    def _one_line(cls, v: str) -> str:
        return feedback.clean_line(v)

    @field_validator("details")
    @classmethod
    def _no_controls(cls, v: str) -> str:
        return feedback.clean_text(v).strip()

    @model_validator(mode="after")
    def _not_empty(self) -> "FeedbackArgs":
        if not self.title or not self.details:
            raise ValueError("title and details need words")
        return self


def propose(call: T.Call, arguments: Mapping[str, Any]) -> CH.SaveStep:
    """Check the call and build the card. Writes nothing. Raises :class:`app.mcp.tools.ToolError` for a call that cannot be a
    card."""
    try:
        args = FeedbackArgs.model_validate(dict(arguments))
    except ValidationError as exc:
        raise T.ToolError(T.describe(exc)) from None
    pending = {"tool": TOOL_NAME, "kind": args.kind, "title": args.title, "details": args.details, "screen": SCREEN}
    return CH.SaveStep(pending=pending, questions=[])
