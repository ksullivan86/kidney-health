"""Ask offers to change a logged food: ``change_entry`` (``app/ai/chat_entry.py``), and ``PUT /api/log/{id}`` with ``food_id``.

It is always a card and changes nothing: the page sends ``PUT /api/log/{id}`` on Change, and the old food and amount on Undo."""
from __future__ import annotations

from typing import Any, Iterator

import pytest

from ai_support import FakeProvider, attach
from conftest import HTTPS_URL, TestClient, sign_in
from test_ai_chat import become_ready, step_call
from test_ai_routes import ai_settings, enable
from app.ai import chat as CH
from app.ai import chat_entry as ENTRY
from app.ai import chat_save as CS
from app.main import create_app
from app.mcp import tools as T

RID = "req-entry-00001"
DAY = "2026-12-18"


@pytest.fixture
def client(tmp_path, foods_json) -> Iterator[TestClient]:
    with TestClient(create_app(ai_settings(tmp_path, foods_json)), base_url=HTTPS_URL) as c:
        sign_in(c)
        enable(c, **{"ai.chat_enabled": True, "ai.allow_trusted_saves": True})
        become_ready(c)
        yield c


def _food(c: TestClient, name: str, kcal: float) -> dict[str, Any]:
    r = c.post("/api/foods", json={"name": name, "serving_desc": "100 g", "serving_g": 100,
                                   "nutrients": {"calories_kcal": kcal, "protein_g": 10}})
    assert r.status_code == 201, r.text
    return r.json()


def _log(c: TestClient, food_id: int, grams: float, meal: str = "dinner") -> dict[str, Any]:
    r = c.post("/api/log", json={"date": DAY, "meal": meal, "food_id": food_id, "grams": grams})
    assert r.status_code == 201, r.text
    return r.json()


def say(c: TestClient, call: dict[str, Any], *more: dict[str, Any]):
    with attach(c.app, FakeProvider([call, *more])) as provider:
        r = c.post("/api/ai/chat", json={"messages": [{"role": "user", "text": "change yesterday's orange chicken"}],
                                         "request_id": RID})
    assert r.status_code == 200, r.text
    return r.json(), provider


def test_the_tool_is_offered_as_a_card_only_tool():
    assert CH.ENTRY_TOOL == ENTRY.TOOL_NAME == "change_entry"
    assert "change_entry" in CH.SAVE_TOOLS and "change_entry" in CH.CARD_ONLY_TOOLS and "change_entry" not in CH.CHAT_TOOLS
    assert CS.tool_schemas()["change_entry"] is ENTRY.INPUT_SCHEMA and ENTRY.INPUT_SCHEMA["additionalProperties"] is False
    with pytest.raises(T.ToolError):
        CS.save_now(None, "change_entry", {"entry": "x", "food": "y"}, "k")  # type: ignore[arg-type]


def test_another_food_keeps_the_weight_and_nothing_changes_until_the_page_sends_it(client):
    old = _food(client, "Orange chicken lighter", 200)
    new = _food(client, "Orange chicken sauce", 150)
    e = _log(client, old["id"], 250)
    got, _ = say(client, step_call("change_entry", entry="lighter orange chicken", date=DAY, food="Orange chicken sauce",
                                   food_id=new["id"]))
    card = got["pending_save"]
    assert card["tool"] == "change_entry" and card["entry_id"] == e["id"] and card["meal"] == "dinner"
    assert card["before"]["name"] == "Orange chicken lighter" and card["before"]["grams"] == 250
    assert card["after"]["name"] == "Orange chicken sauce" and card["after"]["grams"] == 250
    assert card["payload"] == {"food_id": new["id"], "grams": 250}
    assert card["undo_payload"] == {"food_id": old["id"], "grams": 250}
    assert [g["title"] for g in card["numbers"]] == ["Before", "After"]
    assert got["text"] == CH.CONFIRM_ENTRY_TEXT
    day = client.get("/api/log", params={"date": DAY}).json()["entries"]
    assert [x["food_id"] for x in day] == [old["id"]]  # the card wrote nothing
    # Change, then Undo, through the normal route
    changed = client.put(f"/api/log/{e['id']}", json=card["payload"]).json()
    assert changed["food_id"] == new["id"] and changed["food_name"] == "Orange chicken sauce" and changed["grams"] == 250
    assert changed["nutrients"]["calories_kcal"] == 375
    back = client.put(f"/api/log/{e['id']}", json=card["undo_payload"]).json()
    assert back["food_id"] == old["id"] and back["grams"] == 250 and back["nutrients"]["calories_kcal"] == 500


def test_a_new_amount_keeps_the_food(client):
    old = _food(client, "Test rice", 130)
    e = _log(client, old["id"], 200, meal="lunch")
    card = say(client, step_call("change_entry", entry="rice", date=DAY, amount=150, unit="g"))[0]["pending_save"]
    assert card["entry_id"] == e["id"] and card["payload"] == {"grams": 150}
    assert card["after"]["name"] == "Test rice" and card["after"]["grams"] == 150


def test_no_entry_or_several_are_told_to_the_model(client):
    a = _food(client, "Test soup", 50)
    _log(client, a["id"], 100, meal="lunch")
    _log(client, a["id"], 200, meal="dinner")
    got, provider = say(client, step_call("change_entry", entry="pizza", date=DAY, amount=1),
                        {"type": "answer", "text": "Which one?"})
    assert got.get("pending_save") is None and provider.calls == 2
    got, provider = say(client, step_call("change_entry", entry="soup", date=DAY, amount=1),
                        {"type": "answer", "text": "Which one?"})
    assert got.get("pending_save") is None and provider.calls == 2
    card = say(client, step_call("change_entry", entry="soup", date=DAY, meal="dinner", amount=300, unit="g"))[0]["pending_save"]
    assert card["meal"] == "dinner" and card["before"]["grams"] == 200


def test_put_refuses_a_food_that_is_not_yours(client):
    mine = _food(client, "Test bread", 250)
    e = _log(client, mine["id"], 50)
    assert client.put(f"/api/log/{e['id']}", json={"food_id": 999999}).status_code == 404
    assert client.put(f"/api/log/{e['id']}", json={"food_id": 0}).status_code == 400


def test_matching():
    assert ENTRY._score(ENTRY._words("orange chicken"), "Orange chicken") == 3
    assert ENTRY._score(ENTRY._words("lighter orange chicken"), "Orange chicken, lighter") == 2
    assert ENTRY._score(ENTRY._words("orange"), "Test rice") == 0
