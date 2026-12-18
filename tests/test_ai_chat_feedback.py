"""Ask offers to send a problem or an idea: ``file_feedback`` (design note 51 step 2; ``app/ai/chat_feedback.py``).

It is always a card, in every trust mode, and writes nothing: the page posts to ``/api/feedback`` on Send."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator

import pytest

from ai_support import FakeProvider, attach
from conftest import HTTPS_URL, TestClient, sign_in
from test_ai_chat import ask, become_ready, db_rows, step_call
from test_ai_routes import ai_settings, enable
from app.ai import chat as CH
from app.ai import chat_feedback as FB
from app.ai import chat_save as CS
from app.main import create_app
from app.mcp import tools as T

RID = "req-feedback-0001"
STATIC = Path(__file__).resolve().parent.parent / "app" / "static"


@pytest.fixture
def client(tmp_path, foods_json) -> Iterator[TestClient]:
    with TestClient(create_app(ai_settings(tmp_path, foods_json)), base_url=HTTPS_URL) as c:
        sign_in(c)
        enable(c, **{"ai.chat_enabled": True, "ai.allow_trusted_saves": True})
        become_ready(c)
        yield c


def say(c: TestClient, call: dict[str, Any], text: str = "the scale keeps losing its link, can you tell the admin?"):
    with attach(c.app, FakeProvider([call])):
        return c.post("/api/ai/chat", json={"messages": [{"role": "user", "text": text}], "request_id": RID})


def test_the_tool_is_card_only_and_not_an_mcp_tool():
    assert CH.FEEDBACK_TOOL == FB.TOOL_NAME == "file_feedback"
    assert "file_feedback" in CH.SAVE_TOOLS and "file_feedback" in CH.CARD_ONLY_TOOLS and "file_feedback" not in CH.CHAT_TOOLS
    assert "file_feedback" not in T.TOOLS_BY_NAME
    assert CS.tool_schemas()["file_feedback"] is FB.INPUT_SCHEMA
    assert FB.INPUT_SCHEMA["required"] == ["kind", "title", "details"] and FB.INPUT_SCHEMA["additionalProperties"] is False


def test_the_prompt_says_when_to_use_it(client):
    r = ask(client, "what is left today", dry_run="true")
    system = r.json()["body"]["messages"][0]["content"]
    assert "- file_feedback: " + CH.prompts.CHAT_TOOL_NOTES["file_feedback"] in system
    rule = CH.prompts.CHAT_SYSTEM_PROMPT.split("14. Feedback.", 1)[1].replace("\n   ", " ")
    assert "Only when they say yes, call file_feedback" in rule and "nothing is sent until they press Send" in rule
    assert "Leave out health details" in rule and "Never use it for a low, an emergency" in rule


@pytest.mark.parametrize("trust", ["ask", "conversation", "always"])
def test_a_card_in_every_trust_mode_and_nothing_is_written(client, trust):
    assert client.patch("/api/me/ai", json={"trust": trust}).status_code == 200
    r = say(client, step_call("file_feedback", kind="bug", title="Scale\nloses its link", details="It drops after a minute."))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["kind"] == "confirm_save" and body["text"] == CH.CONFIRM_FEEDBACK_TEXT
    assert body["pending_save"] == {"tool": "file_feedback", "kind": "bug", "title": "Scale loses its link",
                                    "details": "It drops after a minute.", "screen": "Ask AI"}
    assert db_rows(client, "feedback") == []


def test_a_bad_call_is_told_to_the_model_and_makes_no_card(client):
    with attach(client.app, FakeProvider([step_call("file_feedback", kind="wish", title="x", details="y"),
                                          {"type": "answer", "text": "Sorry."}])) as provider:
        r = client.post("/api/ai/chat", json={"messages": [{"role": "user", "text": "tell the admin"}], "request_id": RID})
    assert r.status_code == 200, r.text
    assert r.json().get("pending_save") is None and provider.calls == 2
    assert db_rows(client, "feedback") == []


def test_trusted_saving_never_sends_it(client):
    with pytest.raises(T.ToolError):
        CS.save_now(None, "file_feedback", {"kind": "idea", "title": "x", "details": "y"}, "k")  # type: ignore[arg-type]


def test_the_page_shows_a_card_with_boxes_and_posts_only_on_send():
    ask_js = (STATIC / "js" / "views" / "ask.js").read_text(encoding="utf-8")
    assert "ps.tool === FEEDBACK_TOOL ? feedbackPendingCard(ps, entry)" in ask_js
    assert "await KH.api.sendFeedback({ screen: card.screen || 'Ask AI'" in ask_js
    core = (STATIC / "js" / "core.js").read_text(encoding="utf-8")
    assert "sendFeedback: (b) => request('POST', '/api/feedback', b)" in core
    assert "'Send this to the person who runs this server?'" in ask_js and "innerHTML" not in ask_js
    mock = (STATIC / "js" / "mock" / "ai.js").read_text(encoding="utf-8")
    assert "if (card.tool === 'file_feedback') return { card };" in mock
