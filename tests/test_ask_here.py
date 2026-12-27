"""Ask on the device's own data (design note 59): the tools and cards of ``js/mock/ask_here.js`` against the server's.

The same person is set up on the server and in the page's own API (``tests/js/ask_here.mjs``): profile, a day's food, a saved meal,
the pantry. Then every call an AI could make is run on both, and the answers must be the same: figures, warnings, alerts, the
question asked when a food is not certain, and the card with what it would save. Making a card writes nothing. No network.

Both sides read the same stopped clock (``NOW``), so a run that passes midnight answers for one day."""
from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
import sys
from contextlib import contextmanager
from datetime import date, datetime, tzinfo
from pathlib import Path
from typing import Any, Iterator

import pytest
from starlette.requests import Request

from app.ai import chat as CH
from app.ai import chat_save as CS
from app.auth.models import load_user
from app.main import create_app
from app.mcp import tools as T
from conftest import HTTPS_URL, TestClient, make_settings, sign_in

pytestmark = pytest.mark.safety

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "tests" / "js" / "ask_here.mjs"
NOW = datetime(2026, 12, 26, 12, 0)  # local time, for the server and the page
TODAY = NOW.date().isoformat()
DAY = "2026-10-05"
TARGETS = {"calories_kcal": 2000, "potassium_mg": 2500, "phosphorus_mg": 1000, "sodium_mg": 2000, "protein_g": {"min": 42, "max": 56},
           "fluid_ml": 1500, "carbs_per_meal_g": 60, "carbs_per_snack_g": 20}
REQUEST = "ask-request-1"


class _AlsoReal(type):
    """An ordinary date still counts as one of the stopped clock's."""

    def __instancecheck__(cls, value: Any) -> bool:
        return isinstance(value, cls.__mro__[1])


class StoppedDatetime(datetime, metaclass=_AlsoReal):
    @classmethod
    def now(cls, tz: tzinfo | None = None) -> datetime:
        return NOW if tz is None else NOW.astimezone(tz)


class StoppedDate(date, metaclass=_AlsoReal):
    @classmethod
    def today(cls) -> date:
        return NOW.date()


@pytest.fixture(scope="module", autouse=True)
def stopped_clock() -> Iterator[None]:
    """Every module of the app reads ``NOW``. The page's own clock is stopped by ``ask_here.mjs``."""
    with pytest.MonkeyPatch.context() as patch:
        for name, module in list(sys.modules.items()):
            if name.partition(".")[0] != "app":
                continue
            for attr, value in list(vars(module).items()):
                if value is datetime:
                    patch.setattr(module, attr, StoppedDatetime)
                elif value is date:
                    patch.setattr(module, attr, StoppedDate)
        yield


def food_ids() -> dict[str, int]:
    return {f["name"]: i + 1 for i, f in enumerate(json.loads((ROOT / "data" / "foods.json").read_text(encoding="utf-8"))["foods"])}


IDS = food_ids()
RICE = next(n for n in IDS if n.startswith("Rice, white"))
APPLE = next(n for n in IDS if n.startswith("Apple, raw"))
CHICKEN = next(n for n in IDS if n.startswith("Chicken breast"))
SUGAR = next(n for n in IDS if "lucose" in n)


def entry(day: str, meal: str, name: str, **more: Any) -> dict[str, Any]:
    return {"method": "POST", "path": "/api/log", "body": {"date": day, "meal": meal, "food_id": IDS[name], **more}}


SETUP: list[dict[str, Any]] = [
    {"method": "PUT", "path": "/api/profile", "body": {"targets": TARGETS, "diabetes": "type1", "dialysis": "hemodialysis", "dialysis_days": [0, 2, 4],
                                                       "ckd_stage": "5"}},
    {"method": "POST", "path": "/api/foods", "body": {"name": "Orange chicken", "brand": "Acme", "serving_desc": "1/2 cup, 4 fl oz (124 g)", "serving_g": 124,
                                                      "nutrients": {"calories_kcal": 301, "sodium_mg": 640, "carbs_g": 33.3}}},
    entry(TODAY, "breakfast", APPLE, servings=1.5), entry(TODAY, "breakfast", RICE, grams=200), entry(TODAY, "lunch", CHICKEN),
    entry(TODAY, "snack", SUGAR, servings=2), entry(TODAY, "dinner", RICE, servings=1, status="planned"), entry(TODAY, "dinner", CHICKEN, status="planned"),
    entry(DAY, "lunch", RICE, servings=2), entry(DAY, "dinner", RICE, servings=1), entry(DAY, "dinner", APPLE, grams=150),
    {"method": "POST", "path": "/api/meals", "body": {"name": "Chicken and rice", "items": [{"food_id": IDS[CHICKEN], "servings": 1}, {"food_id": IDS[RICE], "servings": 1}]}},
    {"method": "POST", "path": "/api/pantry", "body": {"food_id": IDS[RICE], "name": RICE, "place": "cupboard", "packs": 2, "pack_g": 500}},
    {"method": "POST", "path": "/api/pantry", "body": {"name": "Olive oil", "place": "cupboard", "packs": 1}},
]


def item(food: str, **more: Any) -> dict[str, Any]:
    return {"food": food, **more}


def call(tool: str, **args: Any) -> dict[str, Any]:
    return {"tool": tool, "args": args}


CALLS: list[dict[str, Any]] = [
    call("get_today"), call("get_today", date=DAY), call("get_today", date="2026-09-01"), call("get_today", date="2026-13-01"), call("get_today", day=DAY),
    call("search_foods", query="rice"), call("search_foods", query="apple juice", limit=3), call("search_foods", query="zzz"), call("search_foods", query=""),
    call("search_foods", query="orange chicken"), call("search_foods"), call("search_foods", query="rice", limit=11),
    call("check_meal", items=[item("apple"), item("white rice 1 cup"), item("chicken", amount=100, unit="g")], meal="lunch"),
    call("check_meal", items=[item("apple"), item("rice"), item("nothing like this")]), call("check_meal", items=[item("2 apples"), item("orange chicken 2 cups")], date=DAY, meal="snack"),
    call("check_meal", items=[item("orange chicken", amount=4, unit="fl oz")], meal="dinner"), call("check_meal", items=[item("orange chicken", amount=2, unit="slices")]),
    call("check_meal", items=[item("x", food_id=IDS[RICE], amount=1.5)]), call("check_meal", items=[item("x", food_id=999999)]),
    call("check_meal", items=[item("apple", amount=99999, unit="serving")]), call("check_meal", items=[]), call("check_meal", items=[item("apple", amount=0)]),
    call("check_meal", items=[item("apple")], meal="brunch"), call("check_meal", items=[item(SUGAR, amount=1)], meal="snack"),
    call("check_meal", items=[item("grilled chicken breast")]), call("check_meal", items=[item("glass of milk")]), call("check_meal", items=[item("Juice, apple")]),
    call("find_meals", meal="dinner"), call("find_meals", meal="snack", taste=["sweet"]), call("find_meals", meal="lunch", taste=["savory"], limit=2, date=DAY),
    call("find_meals", meal="breakfast", taste=["fruity", "sweet"]), call("find_meals"), call("find_meals", meal="dinner", taste=["salty"]),
    call("get_pantry"), call("get_pantry", x=1), call("plan_days", start=DAY, days=2), call("plan_days", start=DAY, days=1, meals=["dinner", "lunch"], variant=1),
    call("plan_days", days=8), call("plan_days", meals=[]),
    call("log_food", items=[item("apple")], meal="snack"), call("log_food", items=[item("apple"), item("white rice", amount=150, unit="g")], meal="dinner", status="planned",
                                                               date=DAY, group_name="Rice bowl"),
    call("log_food", items=[item(SUGAR)], meal="snack", purpose="hypo"), call("log_food", items=[item("rice"), item("nope"), item("apple", food_id=999999)], meal="lunch"),
    call("log_food", items=[item("apple")]), call("log_food", items=[item("apple")], meal="lunch", request_key="made-by-model"),
    call("save_recipe", name="Rice bowl", ingredients=[item("white rice 2 cups"), item("chicken 200 g")], servings=2),
    call("save_recipe", name="Rice bowl", ingredients=[item("white rice 2 cups")], servings=2, source_url="https://example.com/r?x=1"),
    call("save_recipe", name="​", ingredients=[item("white rice")], servings=2), call("save_recipe", name="R", ingredients=[item("mystery")], servings=1),
    call("save_recipe", name="R", ingredients=[item("rice")], servings=0), call("save_recipe", name="R", ingredients=[item("apple")], servings=1, source_url="ftp://x"),
    call("add_idea", idea="meal:1:1", meal="dinner"), call("add_idea", idea="meal:1:0.5", meal="dinner", status="eaten", date=DAY, name="Half"),
    call("add_idea", idea=f"foods:{IDS[APPLE]}x1.5+{IDS[RICE]}x1", meal="lunch"), call("add_idea", idea="meal:9:1", meal="lunch"), call("add_idea", idea="meal:1:9", meal="lunch"),
    call("add_idea", idea="foods:999999x1", meal="lunch"), call("add_idea", idea="rubbish", meal="lunch"),
    call("add_plan", plan=f"plan:{DAY}:2:0:all"), call("add_plan", plan=f"plan:{DAY}:1:1:lunch,dinner"), call("add_plan", plan="plan:2026-13-01:1:1:all"), call("add_plan", plan="x" * 12),
    call("change_entry", entry="white rice", date=DAY, meal="lunch", amount=1), call("change_entry", entry="rice", date=DAY, amount=1),
    call("change_entry", entry="apple", date=DAY, food="orange chicken"), call("change_entry", entry="chicken", food="rice"), call("change_entry", entry="soup", date=DAY, amount=2),
    call("change_entry", entry="apple", date="2026-09-01", amount=2), call("change_entry", entry="apple"), call("change_entry", entry="apple", date=DAY, unit="g"),
    call("change_entry", entry="apple", date=DAY, food="apple"), call("change_entry", entry="apple", date=DAY, food="white rice", amount=2, unit="cups"),
    call("add_to_list", items=[{"name": "Milk", "amount": "2"}, {"name": " eggs  "}]), call("add_to_list", list="my LIST", items=[{"name": "Milk"}]),
    call("add_to_list", list="Costco", items=[{"name": "Milk"}]), call("add_to_list", items=[]), call("add_to_list", items=[{"name": "​"}]), call("add_to_list", items=[{"name": "x", "y": 1}]),
    call("set_food_preference", food_id=IDS[RICE], preference="like"), call("set_food_preference", food_id=IDS[RICE], preference="clear"),
    call("set_food_preference", food_id=999999, preference="like"), call("set_food_preference", category="fish & seafood", preference="not_for_me"),
    call("set_food_preference", category="Nonsense", preference="less"), call("set_food_preference", preference="less"),
    call("set_food_preference", category="Fruits", food_id=1, preference="less"),
]


def on_the_device(setup: list[dict[str, Any]], calls: list[dict[str, Any]], **more: Any) -> dict[str, Any]:
    assert shutil.which("node"), "Node.js 22 is needed to run the page's own API (CLAUDE.md, Parity)"
    done = subprocess.run(["node", str(RUNNER)], input=json.dumps({"now": NOW.isoformat(), "setup": setup, "calls": calls, **more}), capture_output=True, text=True, timeout=180, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@contextmanager
def a_server(folder: Path, setup: list[dict[str, Any]]) -> Iterator[TestClient]:
    with TestClient(create_app(make_settings(folder, ROOT / "data" / "foods.json")), base_url=HTTPS_URL) as c:
        sign_in(c)
        for step in setup:
            r = c.request(step["method"], step["path"], json=step["body"])
            assert r.status_code < 300, (step, r.text)
        yield c


@pytest.fixture(scope="module")
def server(tmp_path_factory) -> Iterator[TestClient]:
    with a_server(tmp_path_factory.mktemp("ask-here"), SETUP) as c:
        yield c


def on_the_server(client: TestClient, tool: str, args: dict[str, Any]) -> dict[str, Any]:
    """What the server's Ask gets for the same call, with the trust setting "ask"."""
    conn = sqlite3.connect(client.app.state.settings.db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    user = load_user(conn, 1)
    assert user is not None
    request = Request({"type": "http", "app": client.app, "method": "POST", "path": "/api/ai/chat", "headers": [(b"host", b"testserver")], "query_string": b"",
                       "client": ("127.0.0.1", 1), "server": ("testserver", 443), "scheme": "https"})
    try:
        if tool in CH.SAVE_TOOLS:
            step = CS.run_save(request, conn, user, tool, args, 1, mode="ask", request_id=REQUEST, newest="please")
            out = {"result": step.result, "error": step.error, "pending": step.pending, "questions": step.questions}
            return {k: v for k, v in out.items() if v is not None}
        try:
            return {"result": T.run(T.TOOLS_BY_NAME[tool], T.Call(request, conn, user), args)}
        except T.ToolError as exc:
            return {"error": str(exc)}
    finally:
        conn.close()


def tidy(value: Any, key: str = "") -> Any:
    """What must match: not the server's own source line, and not the made-up ids (their pattern is checked below)."""
    if isinstance(value, dict):
        out = {k: tidy(v, k) for k, v in value.items() if k not in ("source", "reminder") or k == "source" and v != T.SOURCE}
        return out
    if isinstance(value, list):
        return [tidy(v) for v in value]
    if key in ("client_id", "group_id") and value:
        return "id"
    if key == "error" and str(value).startswith("Invalid arguments:"):  # the wording is pydantic's; that both refuse is what counts
        return "Invalid arguments"
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def differences(here: Any, there: Any, path: str = "") -> Iterator[str]:
    if isinstance(here, dict) and isinstance(there, dict):
        for key in sorted({*here, *there}):
            if key not in here or key not in there:
                yield f"{path}.{key}: only {'here' if key in here else 'on the server'}"
            else:
                yield from differences(here[key], there[key], f"{path}.{key}")
    elif isinstance(here, list) and isinstance(there, list) and len(here) == len(there):
        for i, (a, b) in enumerate(zip(here, there)):
            yield from differences(a, b, f"{path}[{i}]")
    elif here != there:
        yield f"{path}: {here!r} here, {there!r} on the server"


@pytest.fixture(scope="module")
def device() -> dict[str, Any]:
    return on_the_device(SETUP, CALLS)


def compare(client: TestClient, case: dict[str, Any], answer: dict[str, Any]) -> None:
    here = tidy(answer)
    there = tidy(json.loads(json.dumps(on_the_server(client, case["tool"], case["args"]))))
    if case["tool"] == "search_foods" and "result" in there:
        here["result"].pop("usda"), there["result"].pop("usda")  # each says in its own words why USDA was not asked
    assert list(differences(here, there)) == []


@pytest.mark.parametrize("index", range(len(CALLS)), ids=lambda i: f"{i}-{CALLS[i]['tool']}")
def test_a_call_answers_the_same_here_and_on_the_server(server, device, index):
    compare(server, CALLS[index], device["calls"][index])


def test_both_sides_read_the_stopped_clock(server, device):
    today = CALLS.index(call("get_today"))
    assert device["calls"][today]["result"]["date"] == on_the_server(server, "get_today", {})["result"]["date"] == TODAY


def test_the_calls_reach_each_kind_of_answer(device):
    """The comparison above would also pass if nothing was ever found."""
    results = [a.get("result") or {} for a in device["calls"]]
    assert any(r.get("ideas") for r in results) and any(r.get("items") and r.get("day_with_these_items") for r in results)
    assert any(r.get("days") and r["days"][0]["meals"] for r in results)
    assert {q["reason"] for r in results for q in r.get("unresolved") or []} >= {"no_match", "several_matches", "unknown_food_id", "unknown_unit", "amount_too_large"}
    cards = [a["pending"]["tool"] for a in device["calls"] if a.get("pending")]
    assert set(cards) == {"log_food", "save_recipe", "add_plan", "change_entry", "add_to_list", "set_food_preference"}


# A person with no targets, no diabetes and no kidney disease chosen, and one on peritoneal dialysis with type 2.
OTHERS = [
    [{"method": "PUT", "path": "/api/profile", "body": {"diabetes": "none", "dialysis": "none", "targets": {}}}, entry(TODAY, "lunch", RICE)],
    [{"method": "PUT", "path": "/api/profile", "body": {"diabetes": "type2", "dialysis": "peritoneal", "about_tolerance_pct": 5,
                                                        "targets": {"protein_g": {"min": 60, "max": 60}, "potassium_mg": 60}}}, entry(TODAY, "lunch", RICE, servings=2)],
    [{"method": "PUT", "path": "/api/profile", "body": {"dialysis": "hemodialysis", "dialysis_days": [], "targets": {"potassium_mg": 2000}}}],
]


@pytest.mark.parametrize("setup", OTHERS, ids=["no-targets", "peritoneal", "no-dialysis-days"])
def test_other_people_get_the_same_answers_too(tmp_path, setup):
    calls = [call("get_today"), call("check_meal", items=[item("apple")], meal="lunch"), call("find_meals", meal="dinner"), call("plan_days", days=1), call("get_pantry")]
    answers = on_the_device(setup, calls)["calls"]
    with a_server(tmp_path, setup) as c:
        for case, answer in zip(calls, answers):
            compare(c, case, answer)


USDA = [{"fdcId": 777001, "description": "Dragon fruit, raw", "dataType": "Foundation", "foodCategory": "Fruits and Fruit Juices",
         "foodNutrients": [{"nutrient": {"number": "306"}, "amount": 268}, {"nutrient": {"number": "205"}, "amount": 13}]}]


def test_a_usda_food_is_read_but_only_added_when_the_person_saves():
    out = on_the_device([], [call("search_foods", query="dragon fruit"), call("check_meal", items=[item("dragon fruit", fdc_id=777001, amount=50, unit="g")]),
                             call("log_food", items=[item("dragon fruit", fdc_id=777001, amount=50, unit="g")], meal="snack"),
                             call("check_meal", items=[item("x", fdc_id=5)])], usda=USDA)["calls"]
    found = out[0]["result"]["results"][0]
    assert (found["id"], found["fdc_id"], found["in_app"], out[0]["result"]["usda"]) == (None, 777001, False, {"searched": True, "found": 1})
    assert out[1]["result"]["totals"]["potassium_mg"]["value"] == 134
    card = out[2]["pending"]
    assert card["imports"] == [777001] and card["payload"]["entries"][0] == {**card["payload"]["entries"][0], "food_id": None, "fdc_id": 777001, "grams": 50}
    assert out[3]["result"]["unresolved"][0]["reason"] == "unknown_fdc_id"


def test_pressing_save_twice_adds_the_food_once():
    entries = on_the_device(SETUP, [CALLS[40]])["calls"][0]["pending"]["payload"]["entries"]
    assert len({e["client_id"] for e in entries}) == len(entries) == 2 and len({e["group_id"] for e in entries}) == 1
    save = {"method": "POST", "path": "/api/log/batch", "body": {"entries": entries}}
    first, again = on_the_device([*SETUP, save, save], [])["setup"][-2:]
    assert [r["result"] for r in first["results"]] == ["created", "created"] and [r["result"] for r in again["results"]] == ["existing", "existing"]


def test_taste_and_gout_shape_both_the_same_way(tmp_path):
    """No spicy or acidic food, and gout (design note 69): ideas and plans leave out and move the same foods, here as on the server."""
    setup = [*SETUP, {"method": "PATCH", "path": "/api/me/settings", "body": {"guidance": {"spice": "none", "acid": "none"}}},
             {"method": "PUT", "path": "/api/profile", "body": {"gout": True}}]
    calls = [call("find_meals", meal="dinner"), call("plan_days", start=DAY, days=2)]
    here = on_the_device(setup, calls)["calls"]
    with a_server(tmp_path, setup) as client:
        for case, answer in zip(calls, here):
            compare(client, case, answer)
    assert here[0]["result"]["ideas"]


def test_how_the_person_eats_shapes_both_the_same_way(tmp_path):
    """Vegetarian (design note 06): the ideas, the plan and a dish the AI made up leave out meat and fish, here as on the server."""
    setup = [*SETUP, {"method": "PATCH", "path": "/api/me/settings", "body": {"guidance": {"eating_pattern": "vegetarian", "no_grapefruit": True}}}]
    calls = [call("find_meals", meal="dinner"), call("plan_days", start=DAY, days=2), call("search_foods", query="chicken"), call("get_pantry"),
             call("add_idea", idea=f"foods:{IDS[CHICKEN]}x1", meal="lunch"), call("log_food", items=[item("chicken 200 g")], meal="lunch")]
    here = on_the_device(setup, calls)["calls"]
    with a_server(tmp_path, setup) as client:
        for case, answer in zip(calls, here):
            compare(client, case, answer)
    assert here[0]["result"]["ideas"] and CHICKEN not in json.dumps(here[0]["result"]["ideas"]) and CHICKEN not in json.dumps(here[1])
