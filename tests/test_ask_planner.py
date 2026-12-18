"""Ask as a meal planner, step 1 (design note 50): ideas by taste, the pantry, and adding an idea as one item.

The MCP tools are tested through ``/mcp`` with a token; Ask's own save path (a card in ask mode) through ``/api/ai/chat``
with a fake provider. No network."""
from __future__ import annotations

from typing import Any

import pytest

from ai_support import FakeProvider, attach
from conftest import DAY, TestClient
from test_ai_chat import step_call
from test_ai_chat_save import RID, plain_client, send  # noqa: F401  (fixture)
from test_api_tokens import make, switch
from test_homes import stock
from test_household import make as make_household
from test_mcp import call, food_id, set_targets, tool_error
from app.ai import chat as CH
from app.mcp import planner_tools as PLAN


@pytest.fixture
def admin(client: TestClient) -> TestClient:
    switch(client, True)
    set_targets(client)
    return client


@pytest.fixture
def saver(admin: TestClient) -> str:
    return make(admin, "Open WebUI", can_log=True)["token"]


@pytest.fixture
def reader(admin: TestClient) -> str:
    return make(admin, "reader")["token"]


def ideas(client: TestClient, token: str, **args: Any) -> list[dict[str, Any]]:
    got = call(client.app, token, "find_meals", meal=args.pop("meal", "snack"), date=DAY, **args)
    return got["ideas"]


def saved_meal(client: TestClient, name: str, *foods: str) -> int:
    items = [{"food_id": food_id(client, f), "servings": 1} for f in foods]
    made = client.post("/api/meals", json={"name": name, "meal_hint": "snack", "items": items})
    assert made.status_code == 201, made.text
    return int(made.json()["id"])


def entries(client: TestClient) -> list[dict[str, Any]]:
    return client.get("/api/log", params={"date": DAY}).json()["entries"]


def test_ideas_carry_an_id_the_tastes_and_the_apps_numbers(admin, reader):
    got = ideas(admin, reader)
    assert got and len(got) <= PLAN.MAX_IDEAS
    for idea in got:
        assert PLAN._IDEA.match(idea["idea"]) and idea["name"] and idea["foods"]
        assert set(idea["tastes"]) <= set(PLAN.TASTE.TASTES)
        assert idea["totals"]["calories_kcal"]  # never water as a meal
    apple = next(i for i in got if i["name"].startswith("Apple"))
    assert apple["tastes"] == ["fruity", "sweet"] and apple["in_pantry"] is False


def test_a_taste_narrows_the_ideas(admin, reader):
    fruity = ideas(admin, reader, taste=["fruity"])
    assert fruity and all("fruity" in i["tastes"] for i in fruity)
    savory = ideas(admin, reader, taste=["savory"])
    assert savory and all("savory" in i["tastes"] for i in savory)
    assert not {i["idea"] for i in fruity} & {i["idea"] for i in savory}


def test_what_is_in_the_pantry_comes_first_and_get_pantry_lists_it(admin, reader):
    make_household(admin)
    chicken = food_id(admin, "chicken")
    stock(admin, "Chicken", chicken, 500)
    first = ideas(admin, reader)[0]
    assert first["in_pantry"] is True and first["name"].startswith("Chicken")
    listed = call(admin.app, reader, "get_pantry")
    assert listed["count"] == 1 and listed["items"][0]["name"] == "Chicken" and listed["items"][0]["on_hand_g"] == 500


def test_ideas_need_daily_targets(client):
    switch(client, True)
    token = make(client, "reader")["token"]
    assert "daily targets" in tool_error(client.app, token, "find_meals", {"meal": "lunch"})


def test_add_idea_saves_a_saved_meal_as_one_item_named_after_it(admin, saver):
    meal_id = saved_meal(admin, "Apple and egg", "apple", "egg white")
    got = call(admin.app, saver, "add_idea", idea=f"meal:{meal_id}:1", meal="snack", date=DAY)
    assert got["saved"] is True and got["status"] == "planned"
    saved = entries(admin)
    assert len(saved) == 2 and {e["status"] for e in saved} == {"planned"}
    assert len({e["group_id"] for e in saved}) == 1 and {e["group_name"] for e in saved} == {"Apple and egg"}


def test_add_idea_of_one_food_is_a_plain_entry_and_bad_ids_are_refused(admin, saver, reader):
    apple = food_id(admin, "apple")
    got = call(admin.app, saver, "add_idea", idea=f"foods:{apple}x0.5", meal="snack", date=DAY, status="eaten")
    assert got["saved"] is True
    [entry] = entries(admin)
    assert (entry["servings"], entry["status"], entry["group_id"]) == (0.5, "eaten", None)
    assert "find_meals" in tool_error(admin.app, saver, "add_idea", {"idea": "meal:999999:1", "meal": "snack"})
    assert tool_error(admin.app, saver, "add_idea", {"idea": "drop table", "meal": "snack"})
    assert "only read" in tool_error(admin.app, reader, "add_idea", {"idea": f"foods:{apple}x1", "meal": "snack"})
    assert len(entries(admin)) == 1


def test_ask_mode_an_idea_becomes_a_card_with_one_named_item(plain_client):  # noqa: F811
    c = plain_client
    c.put("/api/profile", json={"targets": {"potassium_mg": 2500}})
    meal_id = saved_meal(c, "Apple and egg", "apple", "egg white")
    script = [step_call("add_idea", idea=f"meal:{meal_id}:1", meal="snack", date=DAY, name="Apple and egg")]
    with attach(c.app, FakeProvider(script)):
        body = send(c, "that one please", request_id=RID).json()
    assert body["kind"] == "confirm_save" and body["text"] == CH.CONFIRM_TEXT and entries(c) == []
    card = body["pending_save"]
    assert card["tool"] == "log_food" and card["group_name"] == "Apple and egg" and card["status"] == "planned"
    payload = card["payload"]["entries"]
    assert len(payload) == 2 and len({e["group_id"] for e in payload}) == 1
    assert {e["group_name"] for e in payload} == {"Apple and egg"}
    assert c.post("/api/log/batch", json=card["payload"]).status_code == 201
    assert {e["group_name"] for e in entries(c)} == {"Apple and egg"}


def test_the_ask_card_names_the_one_item():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "app/static/js/views/ask.js").read_text(encoding="utf-8")
    assert "card.group_name" in text and "One item: ${card.group_name}" in text
