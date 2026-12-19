"""Ask offers to put things on a shopping list: ``add_to_list`` (design note 53 §10; ``app/ai/chat_shopping.py``).

It is always a card, in every trust mode, and adds nothing: the page uses ``/api/shopping-lists`` on Add."""
from __future__ import annotations

from typing import Any, Iterator

import pytest

from ai_support import FakeProvider, attach
from conftest import HTTPS_URL, TestClient, sign_in
from test_ai_chat import ask, become_ready, db_rows, step_call
from test_ai_routes import ai_settings, enable
from app.ai import chat as CH
from app.ai import chat_save as CS
from app.ai import chat_shopping as SHOP
from app.main import create_app
from app.mcp import tools as T

RID = "req-shopping-0001"


@pytest.fixture
def client(tmp_path, foods_json) -> Iterator[TestClient]:
    with TestClient(create_app(ai_settings(tmp_path, foods_json)), base_url=HTTPS_URL) as c:
        sign_in(c)
        enable(c, **{"ai.chat_enabled": True, "ai.allow_trusted_saves": True})
        become_ready(c)
        yield c


def say(c: TestClient, call: dict[str, Any], text: str = "put milk and eggs on my Costco list"):
    with attach(c.app, FakeProvider([call])):
        return c.post("/api/ai/chat", json={"messages": [{"role": "user", "text": text}], "request_id": RID})


def test_the_tool_is_card_only_and_not_an_mcp_tool():
    assert CH.LIST_TOOL == SHOP.TOOL_NAME == "add_to_list"
    assert "add_to_list" in CH.SAVE_TOOLS and "add_to_list" in CH.CARD_ONLY_TOOLS and "add_to_list" not in CH.CHAT_TOOLS
    assert "add_to_list" not in T.TOOLS_BY_NAME
    assert CS.tool_schemas()["add_to_list"] is SHOP.INPUT_SCHEMA and SHOP.INPUT_SCHEMA["additionalProperties"] is False


def test_the_prompt_says_when_to_use_it(client):
    system = ask(client, "what is left today", dry_run="true").json()["body"]["messages"][0]["content"]
    assert "- add_to_list: " + CH.prompts.CHAT_TOOL_NOTES["add_to_list"] in system
    rule = CH.prompts.CHAT_SYSTEM_PROMPT.split("15. Lists.", 1)[1].replace("\n   ", " ")
    assert "call add_to_list" in rule and "adds nothing until they press Add" in rule


@pytest.mark.parametrize("trust", ["ask", "conversation", "always"])
def test_a_card_in_every_trust_mode_and_nothing_is_added(client, trust):
    assert client.patch("/api/me/ai", json={"trust": trust}).status_code == 200
    costco = client.post("/api/shopping-lists", json={"name": "Costco run"}).json()["id"]
    r = say(client, step_call("add_to_list", list="costco  RUN", items=[{"name": " Milk\u0007 ", "amount": "2"}, {"name": "Eggs"}]))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["kind"] == "confirm_save" and body["text"] == CH.CONFIRM_LIST_TEXT
    card = body["pending_save"]
    assert card["tool"] == "add_to_list" and card["list_id"] == costco and card["new_list"] is None
    assert card["items"] == [{"name": "Milk", "amount": "2"}, {"name": "Eggs", "amount": ""}]
    assert [x["name"] for x in card["lists"]] == ["Costco run"]
    assert db_rows(client, "shopping_items") == []


def test_an_unknown_list_name_becomes_a_new_list_on_the_card(client):
    card = say(client, step_call("add_to_list", list="Lake", items=[{"name": "Ice"}])).json()["pending_save"]
    assert card["list_id"] is None and card["new_list"] == "Lake"
    assert [x["name"] for x in client.get("/api/shopping-lists").json()["lists"]] == ["My list"]


def test_no_list_name_picks_the_first_list(client):
    card = say(client, step_call("add_to_list", items=[{"name": "Bread"}])).json()["pending_save"]
    assert card["list_id"] == client.get("/api/shopping-lists").json()["lists"][0]["id"] and card["new_list"] is None


def test_a_bad_call_is_told_to_the_model_and_makes_no_card(client):
    with attach(client.app, FakeProvider([step_call("add_to_list", items=[]), {"type": "answer", "text": "Sorry."}])) as provider:
        r = client.post("/api/ai/chat", json={"messages": [{"role": "user", "text": "add stuff"}], "request_id": RID})
    assert r.status_code == 200, r.text
    assert r.json().get("pending_save") is None and provider.calls == 2


def test_trusted_saving_never_adds_it():
    with pytest.raises(T.ToolError):
        CS.save_now(None, "add_to_list", {"items": [{"name": "x"}]}, "k")  # type: ignore[arg-type]
