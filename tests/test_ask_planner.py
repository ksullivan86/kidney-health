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


# --------------------------------------------------------------------------- #
# Step 2: a plan for several days
# --------------------------------------------------------------------------- #

DAY2 = "2026-10-06"


def test_plan_days_plans_up_to_seven_days_and_saves_nothing(admin, reader):
    got = call(admin.app, reader, "plan_days", start=DAY, days=2)
    assert got["plan"] == f"plan:{DAY}:2:0:all" and (got["start"], got["end"]) == (DAY, DAY2)
    assert [d["date"] for d in got["days"]] == [DAY, DAY2]
    meal = got["days"][0]["meals"][0]
    assert meal["meal"] in ("breakfast", "lunch", "dinner", "snack") and meal["foods"] and set(meal["tastes"]) <= set(PLAN.TASTE.TASTES)
    assert entries(admin) == []
    assert tool_error(admin.app, reader, "plan_days", {"days": 8})
    other = call(admin.app, reader, "plan_days", start=DAY, days=1, variant=2, meals=["dinner", "lunch"])
    assert other["plan"] == f"plan:{DAY}:1:2:lunch,dinner"


def test_add_plan_saves_the_plan_as_planned_once(admin, saver, reader):
    plan = call(admin.app, saver, "plan_days", start=DAY, days=2)["plan"]
    got = call(admin.app, saver, "add_plan", plan=plan, request_key="plan-key-0001")
    assert got["saved"] is True and {e["status"] for e in got["entries"]} == {"planned"}
    stored = entries(admin) + admin.get("/api/log", params={"date": DAY2}).json()["entries"]
    assert len(stored) == len(got["entries"]) and {e["status"] for e in stored} == {"planned"}
    again = call(admin.app, saver, "add_plan", plan=plan, request_key="plan-key-0001")
    assert again.get("duplicate") is True and len(entries(admin)) == len([e for e in stored if e["date"] == DAY])
    assert tool_error(admin.app, saver, "add_plan", {"plan": "plan:2026-10-05:9:0:all"})
    assert "only read" in tool_error(admin.app, reader, "add_plan", {"plan": plan})


def test_a_saved_meal_in_a_plan_is_one_item(admin, saver):
    saved_meal(admin, "Apple and egg", "apple", "egg white")
    plan = call(admin.app, saver, "plan_days", start=DAY, days=1, meals=["snack"])
    names = [m["name"] for d in plan["days"] for m in d["meals"]]
    call(admin.app, saver, "add_plan", plan=plan["plan"])
    groups = {e["group_name"] for e in entries(admin) if e["group_id"]}
    assert groups <= set(names)


def test_ask_mode_a_plan_is_one_card_the_log_accepts_in_pieces(plain_client):  # noqa: F811
    c = plain_client
    c.put("/api/profile", json={"targets": {"potassium_mg": 2500}})
    plan = f"plan:{DAY}:2:0:all"
    with attach(c.app, FakeProvider([step_call("add_plan", plan=plan)])):
        body = send(c, "yes, add that plan", request_id=RID).json()
    assert body["kind"] == "confirm_save" and entries(c) == []
    card = body["pending_save"]
    assert card["tool"] == "add_plan" and (card["start"], card["end"]) == (DAY, DAY2)
    assert [d["date"] for d in card["days"]] == [DAY, DAY2] and card["numbers"][0]["rows"]
    payload = card["payload"]["entries"]
    assert payload and {e["status"] for e in payload} == {"planned"} and len({e["client_id"] for e in payload}) == len(payload)
    for i in range(0, len(payload), 40):
        assert c.post("/api/log/batch", json={"entries": payload[i:i + 40]}).status_code == 201
    again = c.post("/api/log/batch", json={"entries": payload[:40]})
    assert again.status_code == 200  # a second press adds nothing
    assert len(entries(c)) == len([e for e in payload if e["date"] == DAY])


def test_the_ask_page_shows_a_plan_card_and_posts_it_in_pieces():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "app/static/js/views/ask.js").read_text(encoding="utf-8")
    assert "planPendingCard" in text and "i += 40" in text and "const PLAN_TOOL = 'add_plan'" in text


# --------------------------------------------------------------------------- #
# Step 3: recipes from the pantry and from recipe apps
# --------------------------------------------------------------------------- #


def test_get_pantry_gives_food_ids_for_check_meal_and_save_recipe(admin, reader):
    make_household(admin)
    chicken = food_id(admin, "chicken")
    stock(admin, "Chicken", chicken, 500)
    [item] = call(admin.app, reader, "get_pantry")["items"]
    assert item["food_id"] == chicken


def test_find_recipes_names_recipes_from_the_linked_apps_and_saves_nothing(tmp_path, foods_json):
    from conftest import HTTPS_URL, make_settings, signed_in_client
    from test_recipe_apps import FakeApps, attach as attach_apps, list_link

    with signed_in_client(make_settings(tmp_path, foods_json), base_url=HTTPS_URL) as c:
        switch(c, True)
        token = make(c, "reader")["token"]
        off = call(c.app, token, "find_recipes")
        assert off["recipes"] == [] and "off" in off["notes"][0]
        assert c.patch("/api/admin/settings", json={"lists.sync_enabled": True}).status_code == 200
        none = call(c.app, token, "find_recipes")
        assert none["recipes"] == [] and "not linked" in none["notes"][0]
        attach_apps(c.app, FakeApps())
        list_link(c, "mealie")
        got = call(c.app, token, "find_recipes", query="chicken")
        assert got["recipes"] == [{"app": "Mealie", "name": "Chicken and rice", "servings": 4.0}]
        assert "Make it" in got["notes"][-1]
        assert c.get("/api/meals").json()["meals"] == []
