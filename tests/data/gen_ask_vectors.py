#!/usr/bin/env python3
"""Generate tests/data/ask_vectors.json: parity vectors for Ask without a server (design note 59).

    python3 tests/data/gen_ask_vectors.py           # rewrite the file
    python3 tests/data/gen_ask_vectors.py --check   # exit 1 when the committed file is stale

When no server answers, the iPhone app's page runs the Ask loop itself: ``js/engine/askjudge.js`` (the twin of ``app/ai/chat.py``)
and ``js/engine/askfood.js`` (``app/mcp/measures.py`` and ``app/guidance/taste.py``). This file is made by the server's own code and
replayed by ``node tests/js/run_vectors.mjs``:

* ``policy_cases``: ``text_policy``; ``quantity_cases``: ``quantities``; ``answer_cases``: ``check_answer`` with tool results and the
  person's words; ``fmt_cases``; ``history_cases``: ``history_messages``; ``numbers_cases``: ``numbers_view``;
* ``step_cases``: which replies ``schemas.ChatStep`` takes; ``safety_cases``: the rule that answers instead of an AI;
* ``loop_cases``: ``converse`` with scripted replies: every message sent to the AI, and the outcome;
* ``split_cases``, ``quantity_text_cases``, ``measure_cases`` and ``taste_cases``: amounts and tastes, for every built-in food.

Deterministic (seeded); no network.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
from pathlib import Path
from typing import Any

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "ask_vectors.json"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.ai import chat as CH  # noqa: E402
from app.ai import features as F  # noqa: E402
from app.ai import prompts, schemas  # noqa: E402
from app.ai.client import REPAIR_TEXT, CallResult  # noqa: E402
from app.guidance import hypo, taste  # noqa: E402
from app.mcp import measures as M  # noqa: E402
from gen_ai_device_vectors import dump  # noqa: E402

SEED = 20261224
# The server's tools a phone without a server cannot run (js/engine/askjudge.js leaves them out).
SERVER_ONLY = ("find_recipes", "find_web_recipes", CH.FEEDBACK_TOOL)
CONSTANTS = ("MAX_MESSAGES", "MAX_MESSAGE_CHARS", "MAX_TOOL_CALLS", "MAX_ANSWER_CHARS", "MAX_SAVES", "MAX_NUMBER_GROUPS", "MAX_FOODS_SHOWN")
TEXTS = ("TREAT_LOW_TEXT", "GET_HELP_TEXT", "WITHHELD_DOSE_TEXT", "WITHHELD_NUMBER_TEXT", "UNFINISHED_TEXT", "CONFIRM_TEXT",
         "CONFIRM_PREFERENCE_TEXT", "CONFIRM_LIST_TEXT", "CONFIRM_ENTRY_TEXT", "SAVE_LIMIT_ERROR", "EMPTY_TEXT", "LAB_NOTE", "NOTICE")
PROMPT_TEXTS = ("CHAT_TOOL_RESULT", "CHAT_TOOL_ERROR", "CHAT_NO_CALLS_LEFT", "CHAT_UNKNOWN_TOOL", "CHAT_TOOL_FAILED")

ANSWERS = [
    "You have 1,234.5 mg of potassium left today.", "Rice has 55 mg potassium per serving.", "About 1235 mg is left.", "It is 1234 mg.",
    "Between 1,500-2,000 mg of sodium.", "A cup has 0.5 g of fat and .5 g of sugar.", "That is 12 percent, or 12%.", "Per 100 g it has 30 g.",
    "per 100 mg", "It holds 250 ml.", "Take 5 units of insulin.", "Raise your insulin.", "Skip the binder tonight.",
    "If you are low, do not wait: eat now.", "If you are low, take glucose tablets.", "Your eGFR is for your care team.",
    "Read /learn/potassium/ or https://evil.example.com/x?y=1 .", "See www.evil.com , or mail me@evil.co.uk !", "Go to food.com/now today.",
    "/learn/a/../b and x/learn/no", "Line one.\n\n\nLine two .\tEnd", "٣٠ mg of salt", "Ｓｏｄｉｕｍ　１２ ｍｇ", "ins​ulin", "", "   ", "​",
    "It costs 3 dollars and 4 cups.", "1.250 mg", "12,34 mg", "1,2345 mg", "2–3 g", "2 to 3 g and 4 or 5 kcal", "7mg/8mg", "3.7.2 mg", "v2 g",
    "µ 5 µg, 6 μg, 7 mcg", "10 grams", "10 gramsx", "0 mg", "000 mg", "00.50 g", "no numbers here", "0 and 7", "5e3 mg",
    "Dinner is on 2026-12-24 with 24 g", "Lab results look fine.", "100 g of rice", "per 100.0 g it has 5 g", "a" * 1300, "Word. " * 260,
    "\ue0000\ue001 and \ue0007\ue001 /learn/sodium/", "x " * 700 + "end", "One, two; " * 200,
]
RESULTS: list[dict[str, Any]] = [
    {"id": 5, "food_id": 12, "limit": 24, "value": 1234.5, "not_listed_by": 3, "text": "55 mg on 2026-12-24, 2.5 g"},
    {"nutrients": {"potassium_mg": {"value": 1500, "left": 2000}, "fat_g": 0.5}, "list": [30, 12, None, True, 1e-07, 250.25]},
    {"small": 0.125, "half": 2.5, "neg": -4.5, "big": 123456789012, "names": ["Cola 12 fl oz", "Bar (40 g)"]},
    {},
]
PEOPLE = [["what about 7 mg?"], [], ["I had 3 cups", "and 1,000 g"]]


def policy_texts(rng: random.Random) -> list[str]:
    bits = ["https://a.b/c ", "www.x.y ", "x@y.zz", "/learn/sodium/", " .", "  ", "\n", "\u200b", "\ue000", "0", "\ue001", "\u0663", "a.com", "é",
            "12 mg", "! ", "1,000 g", "-", "–", " to ", " per 100 g", "5", ".", ",", "kcal", "%", " "]
    return ANSWERS + ["".join(rng.choice(bits) for _ in range(rng.randint(2, 9))) for _ in range(150)]


def quantity_view(text: str) -> list[list[Any]]:
    return [[token, format(value.normalize(), "f"), decimals] for token, value, decimals in CH.quantities(text)]


def answer_cases(rng: random.Random) -> list[dict[str, Any]]:
    cases = [(a, RESULTS[:2], PEOPLE[0], "how am I doing") for a in ANSWERS]
    cases += [("It is 1,235 mg.", RESULTS[:1], [], "is my a1c fine"), ("It is 3 mg.", RESULTS[:1], [], "x"), ("It is 5 mg.", RESULTS[:1], [], "x")]
    for _ in range(200):
        number = rng.choice(["1234.5", "1234.4", "1235", "1234", "0.1", "0.12", "0.13", "0.125", "2", "3", "2.5", "4.5", "4", "5", "12", "40",
                             "250.3", "250.2", "250.250", "0", "0.0", "0.0000001", "123,456,789,012", "1,000", "7", "55.0", "24", "2026"])
        unit = rng.choice(["mg", " g", " kcal", "%", " ml", " cups"])
        cases.append((f"It is {number}{unit}.", rng.sample(RESULTS, 2), rng.choice(PEOPLE), "how much"))
    out = []
    for raw, results, person, newest in cases:
        verdict = CH.check_answer(raw, results, person, newest)
        out.append({"raw": raw, "results": results, "person": person, "newest": newest,
                    "output": {"kind": verdict.kind, "text": verdict.text, "notes": verdict.notes, "reason": verdict.reason}})
    return out


def message(role: str, text: str) -> dict[str, str]:
    return {"role": role, "text": text}


HISTORIES = [
    [message("user", "hello")],
    [message("user", "my sugar is 55"), message("assistant", "Treat the low."), message("user", "ok, dinner?")],
    [message("assistant", "Hi"), message("user", "rice"), message("user", "and  beans​"), message("assistant", "Yes."), message("user", "thanks")],
    [message("user", "chest pain"), message("user", "never mind, lunch"), message("assistant", "Soup."), message("user", "I feel low")],
    [message("user", "​"), message("assistant", "What?"), message("user", "x" * 2500)],
]

TODAY = {"date": "2026-12-24", "is_today": True, "nutrients": {
    "potassium_mg": {"name": "Potassium", "unit": "mg", "eaten": {"value": 1500, "not_listed_by": 1}, "planned": {"value": 200, "not_listed_by": 0},
                     "target": {"max": 2000, "min": None, "about": False, "kind": "limit"}, "eaten_vs_target": {"left": None, "over_by": None}},
    "protein_g": {"name": "Protein", "unit": "g", "eaten": {"value": 71.5, "not_listed_by": 0}, "planned": {"value": 0, "not_listed_by": 0},
                  "target": {"max": 70, "min": 60, "about": False, "kind": "goal"}, "eaten_vs_target": {"left": None, "over_by": 1.5}},
    "carbs_g": {"name": "Carbohydrate", "unit": "g", "eaten": {"value": 0, "not_listed_by": 0}, "planned": {"value": 0, "not_listed_by": 0}},
    "fluid_ml": {"name": "Fluid", "unit": "ml", "eaten": {"value": None, "not_listed_by": 2}, "planned": {"value": None, "not_listed_by": 1},
                 "target": {"max": None, "min": 1000, "about": False, "kind": "goal"}, "eaten_vs_target": {"left": 400, "over_by": None}},
}}
MEAL = {"date": "2026-12-24", "totals": {"calories_kcal": {"value": 1234, "not_listed_by": 0}, "sodium_mg": {"value": None, "not_listed_by": 1},
                                         "fat_g": {"value": 3, "not_listed_by": 0}, "fluid_ml": {"value": None, "not_listed_by": 0}},
        "day_with_these_items": {"sodium_mg": {"name": "Sodium", "unit": "mg", "total": {"value": 2100, "not_listed_by": 1}, "left": None, "over_by": 100,
                                               "target": {"max": 2000, "min": None, "kind": "limit"}},
                                 "fat_g": {"name": "Fat", "unit": "g", "total": {"value": 3, "not_listed_by": 0}}}}
FOODS = {"query": "rice", "results": [
    {"name": f"Rice {n}", "brand": "Acme" if n == 1 else None, "serving": {"description": "1 cup (158 g)", "grams": 158},
     "nutrients_per_serving": {"potassium_mg": 55, "phosphorus_mg": None, "sodium_mg": 1200.5}} for n in range(7)]}
RUNS: list[list[tuple[str, dict[str, Any] | None]]] = [
    [("get_today", TODAY)], [("check_meal", MEAL)], [("search_foods", FOODS)],
    [("get_today", TODAY), ("search_foods", FOODS), ("check_meal", MEAL), ("get_today", {**TODAY, "date": "2026-12-23", "is_today": False}),
     ("search_foods", {"query": "none", "results": []}), ("check_meal", None)],
    [("get_today", TODAY), ("get_today", {**TODAY, "is_today": False})], [("check_meal", {**MEAL, "totals": None})], [("get_pantry", {"items": []})],
]


def step(data: Any) -> dict[str, Any] | None:
    try:
        got = schemas.ChatStep.model_validate(data)
    except ValidationError:
        return None
    return {"answer": got.answer} if got.call is None else {"call": {"tool": got.call.tool, "arguments": got.call.arguments}}


STEPS: list[Any] = [
    {"answer": "hi"}, {"answer": " "}, {"answer": None}, {}, [], "x", None, {"call": {"tool": "get_today"}}, {"call": {"tool": "get_today", "arguments": {}}},
    {"call": {"tool": "", "arguments": {}}}, {"call": {"tool": "t" * 65}}, {"call": {"tool": "x", "arguments": []}}, {"call": {"tool": "x", "arguments": None}},
    {"call": {"tool": "x", "more": 1}}, {"call": {"tool": 5}}, {"call": {"tool": "x"}, "answer": "y"}, {"call": None, "answer": "y"},
    {"call": {"tool": "x", "arguments": {"a": [1]}}, "answer": None}, {"answer": 5}, {"answer": "y", "extra": 1}, {"answer": "z" * 6000}, {"answer": "z" * 6001},
]


def call(tool: str, **arguments: Any) -> dict[str, Any]:
    return {"call": {"tool": tool, "arguments": arguments}}


PENDING = {"tool": "log_food"}
# newest message, the model's replies in order, what the tools answer in order (result, error or a card)
LOOPS: list[dict[str, Any]] = [
    {"newest": "what is left today", "replies": [call("get_today"), {"answer": "You have had 71.5 g of protein."}], "tools": [{"result": TODAY}]},
    {"newest": "what is left today", "replies": [call("get_today"), {"answer": "You have had 72.6 g of protein."}], "tools": [{"result": TODAY}]},
    {"newest": "my labs?", "replies": [{"answer": "Your care team can tell you."}], "tools": []},
    {"newest": "hi", "replies": [call("get_today")] * 7, "tools": [{"result": {"date": "2026-12-24", "source": "x", "reminder": "y"}}] * 6},
    {"newest": "hi", "replies": [call("delete_everything", id=5), call("find_recipes", query="x"), {"answer": "Sorry."}], "tools": []},
    {"newest": "add rice", "replies": [call("search_foods", query="rice"), call("log_food", items=[{"food": "rice"}], meal="lunch")],
     "tools": [{"result": FOODS}, {"pending": PENDING, "questions": []}]},
    {"newest": "add it", "replies": [call("log_food"), call("log_food", meal="lunch"), call("save_recipe"), {"answer": "Which rice?"}],
     "tools": [{"error": "Invalid <arguments>: items & more."}, {"result": {"saved": False, "unresolved": []}, "questions": [{"food": "rice", "question": "?"}]}]},
    {"newest": "salmon", "replies": [call(CH.PREFERENCE_TOOL, preference="like")], "tools": [{"pending": PENDING}]},
    {"newest": "milk", "replies": [call(CH.LIST_TOOL)], "tools": [{"pending": PENDING}]},
    {"newest": "less rice", "replies": [call(CH.ENTRY_TOOL)], "tools": [{"pending": PENDING}]},
    {"newest": "hi", "replies": [{"answer": "​"}], "tools": []},
    {"newest": "hi", "replies": [{"error": "timeout"}], "tools": []},
    {"newest": "hi", "replies": [call("get_today"), {"answer": "x"}], "tools": [{"error": "Off."}], "max_messages": 2},
]


def loop_case(case: dict[str, Any]) -> dict[str, Any]:
    replies, answers, sent = iter(case["replies"]), iter(case["tools"]), []

    async def complete(body: dict[str, Any], index: int) -> CallResult:
        sent.append(body["messages"])
        reply = next(replies)
        if "error" in reply:
            return CallResult(status="error", error=reply["error"])
        return CallResult(status="ok", parsed=schemas.ChatStep.model_validate(reply))

    async def run_tool(name: str, arguments: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
        got = next(answers)
        return got.get("result"), got.get("error")

    async def run_save(name: str, arguments: dict[str, Any], n: int) -> CH.SaveStep:
        return CH.SaveStep(**next(answers))

    async def record(result: CallResult, info: dict[str, Any]) -> int:
        return 1

    out = asyncio.run(CH.converse({"messages": CH.history_messages([message("user", case["newest"])])}, person_texts=[case["newest"]],
                                  newest=case["newest"], complete=complete, run_tool=run_tool, record=record,
                                  fits=lambda body: len(body["messages"]) <= case.get("max_messages", 99), run_save=run_save))
    return {**case, "sent": sent, "output": {
        "kind": out.kind, "text": out.text, "notes": out.notes, "reason": out.reason, "error": out.error, "pending": out.pending,
        "questions": out.questions, "model_calls": out.model_calls, "tool_calls": out.tool_calls, "save_calls": out.save_calls,
        "runs": [{"tool": r.tool, "arguments": r.arguments, "result": r.result, "error": r.error} for r in out.runs]}}


SPLITS = [
    "white rice 1 cup", "2 slices of toast", "2 eggs", "rice", "", "  ", "a banana", "an egg", "one apple", "two tbsp of oil", "2% milk", "1/2 cup oats",
    "1 1/2 cups milk", "1-1/4 cup flour", "½ avocado", "1½ cups rice", "rice, 200 g", "200g chicken", "chicken 200g", "3 oz. salmon", "12 fl oz cola",
    "cola 12 fl. oz", "3", "1/0 cup rice", "7 up", "large egg", "2 large eggs", "bread 2 slices", "1,5 cups rice", "a", "coke zero 330", "2 x 4 rice",
    "0 g rice", "THREE Cans of tuna", "glass of milk", "1 glass milk", "٣ eggs",
]
QUANTITY_TEXTS = ["1", "1.5", "1,5", "1/2", "1-1/4", "1 1/4", "½", "1½", "1 ½", "two", "A", "", " ", "0", "1/0", "x", "1/2/3", "1 - 1/2", "1 2", "٢", "1.", ".5"]
UNITS = [None, "", "cup", "cups", "Cups.", "tablespoons", "tbsp", "oz", "ounces", "fl oz", "g", "grams", "serving", "slice", "slices", "piece", "medium",
         "large", "whole", "cookie", "banana", "egg", "eggs", "can", "container", "ml", "Fluid  Ounces"]
EXTRA_DESCS = ["1/2 cup, 4 fl oz (124 g)", "1 can, 12 fl oz", "2 large cookies (30 g)", "1 tortilla, 8 in", "1 1/2 cup", "½ cup", "0 cup", "cup", "1 serving",
               "100 g", "1 piece, 1/8 of 18 oz cake", ""]


def build() -> dict[str, Any]:
    rng = random.Random(SEED)
    foods = json.loads((ROOT / "data" / "foods.json").read_text(encoding="utf-8"))
    foods = foods["foods"] if isinstance(foods, dict) else foods
    descs = sorted({str(f["serving_desc"]) for f in foods} | set(EXTRA_DESCS))
    policy = policy_texts(rng)
    kept = {name: getattr(CH, name) for name in ("CHAT_TOOLS", "OFFERED_TOOLS", "SAVE_TOOLS")}
    try:
        for name, value in kept.items():  # the phone's shorter list, only while the loop cases are made
            setattr(CH, name, tuple(t for t in value if t not in SERVER_ONLY))
        loops = [loop_case(c) for c in LOOPS]
        tools = {"chat": list(CH.CHAT_TOOLS), "save": list(CH.SAVE_TOOLS)}
    finally:
        for name, value in kept.items():
            setattr(CH, name, value)
    tastes = []
    for food in foods:
        nutrients = food.get("nutrients", food)
        got = taste.food_tastes(food["name"], food.get("category"), nutrients)
        tastes.append({"name": food["name"], "category": food.get("category"),
                       "nutrients": {k: nutrients.get(k) for k in ("calories_kcal", "sugar_g")}, "output": sorted(got)})
    return {
        "constants": {**{k: getattr(CH, k) for k in CONSTANTS}, "MAX_CHAT_ANSWER": schemas.MAX_CHAT_ANSWER, "SHOWN_NUTRIENTS": list(CH.SHOWN_NUTRIENTS)},
        "tools": tools,
        "texts": {k: getattr(CH, k) for k in TEXTS},
        "prompts": {**{k: getattr(prompts, k) for k in PROMPT_TEXTS}, "REPAIR_TEXT": REPAIR_TEXT},
        "sources": {"NUM": CH._NUM, "DATE": CH._DATE_RE.pattern, "QUANTITY": CH._QUANTITY.pattern, "PER_BASIS": CH._PER_BASIS.pattern,
                    "LEARN_PATH": CH._LEARN_PATH.pattern, "LINK": CH._LINK.pattern, "EMAIL_ADDRESS": CH._EMAIL_ADDRESS.pattern,
                    "SPACE_BEFORE_PUNCT": CH._SPACE_BEFORE_PUNCT.pattern},
        "not_figures": sorted(CH._NOT_FIGURES),
        "policy_cases": [{"text": t, "output": CH.text_policy(t)} for t in policy],
        "quantity_cases": [{"text": t, "output": quantity_view(t)} for t in policy],
        "answer_cases": answer_cases(rng),
        "fmt_cases": [{"value": v, "output": CH.fmt(v)} for v in (0, 5, 1234, 1234.5, 1234567.25, 0.1, -1500, None, True, "x", 999, 1000, 100000)],
        "history_cases": [{"messages": h, "output": CH.history_messages(h)} for h in HISTORIES],
        "numbers_cases": [{"runs": [{"tool": t, "result": r} for t, r in runs],
                           "output": CH.numbers_view([CH.ToolRun(t, {}, r) for t, r in runs])} for runs in RUNS],
        "step_cases": [{"data": d, "output": step(d)} for d in STEPS],
        "safety_cases": [{"text": t, "low": hypo.mentions_low(t), "emergency": F.red_flag(t), "output": CH.is_safety_text(t)}
                         for t in ("I feel low", "chest pain", "chest pain and my sugar is 50", "low sodium soup", "how much insulin", "what is left")],
        "loop_cases": loops,
        "split_cases": [{"text": t, "output": list(M.split_amount(t))} for t in SPLITS],
        "quantity_text_cases": [{"text": t, "output": M.parse_quantity(t)} for t in QUANTITY_TEXTS],
        "measure_cases": [{"desc": d, "output": {k: [m.servings, m.label] for k, m in M.food_measures(d).items()}} for d in descs],
        "unit_cases": [{"desc": d, "name": n, "unit": u, "output": M.servings_per_unit(u or "", M.food_measures(d), n)}
                       for d, n in (("1 medium (118 g)", "Banana, raw"), ("2 large cookies (30 g)", "Oat cookies"), ("1/2 cup, 4 fl oz (124 g)", "Juice, apple"),
                                    ("3 oz (85 g)", "Salmon"), ("1 large (50 g)", "Egg, whole, boiled"), ("1 slice (28 g)", "Bread, white")) for u in UNITS],
        "word_cases": [{"word": w, "output": [M.singular(w), M.word_key(w)], "search": M.search_words(w)}
                       for w in ("bananas", "tomatoes", "boxes", "cookies", "cherries", "glass", "asparagus", "gas", "Slices", "egg", "the rice of my", "half-and-half")],
        "taste_cases": tastes,
        "meal_taste_cases": [{"items": i, "output": sorted(taste.meal_tastes((frozenset(t), k) for t, k in i))}
                             for i in ([[["sweet"], 40], [["savory"], 60]], [[["sweet", "fruity"], 39], [["savory"], 61]], [], [[["sweet"], 0]], [[["sweet"], None]])],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if the committed file is stale")
    args = parser.parse_args(argv)
    text = dump(build())
    if args.check:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print(f"{OUT.relative_to(ROOT)} is stale: run python3 tests/data/gen_ask_vectors.py", file=sys.stderr)
            return 1
        print(f"{OUT.relative_to(ROOT)} is current")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
