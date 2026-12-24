"""Tools that help decide what to eat (design note 50): ideas for one meal by taste, the pantry, and adding an idea.

Every idea comes from the app's own meal engine (:func:`app.guidance.fits.what_fits`, the code behind What fits now), so
each one already fits the person's day; the taste comes from :mod:`app.guidance.taste`, and whether it is in the pantry from
:func:`app.pantry.items_of`. Nothing here asks a model for a number.

``add_idea`` saves nothing itself: Ask and the MCP server turn it into ``log_food`` (:func:`log_args_for`), so it is saved,
confirmed on a card, audited and undone exactly like any other food Ask logs. An idea of two or more foods is saved as one
item named after it (design note 49).
"""
from __future__ import annotations

import re
import sqlite3
import uuid
from collections.abc import Callable, Mapping
from typing import Any, Literal

from pydantic import Field, field_validator

from .. import foods as foods_module
from .. import pantry
from ..guidance import api as guidance_api
from ..guidance import context as guidance_context
from ..guidance import fits
from ..guidance import rules as R
from ..guidance import taste as TASTE
from ..models import GROUP_NAME_MAX, MAX_SERVINGS
from ..nutrients import MEALS
from . import request_keys
from .tools import _DATE, _REQUEST_KEY, ANNOTATIONS, RETRY_ADVICE, WRITE_ANNOTATIONS, Call, Tool, ToolError, _Args, _check_date, finish

IDEA_TOOL = "add_idea"
MAX_IDEAS = 5
MAX_PANTRY = 60
IDEA_PATTERN = r"^(meal:\d{1,18}:\d{1,2}(\.\d{1,3})?|foods:\d{1,18}x\d{1,3}(\.\d{1,3})?(\+\d{1,18}x\d{1,3}(\.\d{1,3})?){0,19})$"
_IDEA = re.compile(IDEA_PATTERN)
SHOWN = ("calories_kcal", "protein_g", "carbs_g", "sodium_mg", "potassium_mg", "phosphorus_mg")


class IdeasArgs(_Args):
    meal: Literal["breakfast", "lunch", "dinner", "snack"]
    date: str | None = None
    taste: list[Literal["savory", "sweet", "fruity"]] = Field(default_factory=list, max_length=3)
    limit: int = Field(default=MAX_IDEAS, ge=1, le=MAX_IDEAS)

    check_date = field_validator("date")(_check_date)


class PantryArgs(_Args):
    pass


class IdeaArgs(_Args):
    idea: str = Field(min_length=6, max_length=400, pattern=IDEA_PATTERN)
    meal: Literal["breakfast", "lunch", "dinner", "snack"]
    date: str | None = None
    status: Literal["planned", "eaten"] = "planned"
    name: str | None = Field(default=None, min_length=1, max_length=GROUP_NAME_MAX)
    request_key: str | None = Field(default=None, min_length=request_keys.KEY_MIN, max_length=request_keys.KEY_MAX,
                                    pattern=request_keys.KEY_PATTERN)

    check_date = field_validator("date")(_check_date)


def _fmt(n: float) -> str:
    text = f"{round(float(n), 3):g}"
    return text


def _pantry_food_ids(conn: sqlite3.Connection, user_id: int) -> set[int]:
    try:
        items = pantry.items_of(conn, user_id)
    except Exception:  # no pantry (an old database, or a household the person left): no pantry flag
        return set()
    return {int(i["food_id"]) for i in items if i.get("food_id") is not None and (i.get("packs") or i.get("open_g") or 0)}


def _food(conn: sqlite3.Connection, user_id: int, food_id: int) -> sqlite3.Row | None:
    return foods_module.fetch_user_food(conn, user_id, food_id)


def _idea_view(conn: sqlite3.Connection, user_id: int, *, idea: str, name: str, kind: str, parts: list[tuple[int, float]],
               note: str | None, in_pantry: set[int]) -> dict[str, Any] | None:
    """One idea: its id, name, kind, tastes, whether all of it is in the pantry, the foods and the app's numbers."""
    rows: list[tuple[sqlite3.Row, float]] = []
    for food_id, servings in parts:
        row = _food(conn, user_id, food_id)
        if row is None:
            return None
        rows.append((row, servings))
    tastes = TASTE.meal_tastes(
        (TASTE.food_tastes(row["name"], row["category"], foods_module.raw_nutrients(dict(row))),
         (row["calories_kcal"] or 0) * servings) for row, servings in rows)
    totals: dict[str, float | None] = {}
    for key in SHOWN:
        values = [row[key] for row, _ in rows]
        listed = [float(v) * s for v, (_, s) in zip(values, rows) if v is not None]
        totals[key] = round(sum(listed), 1) if listed else None
    return {
        "idea": idea, "name": name, "kind": kind, "tastes": sorted(tastes),
        "in_pantry": all(int(row["id"]) in in_pantry for row, _ in rows),
        "foods": [{"name": row["name"], "servings": round(s, 3), "serving": row["serving_desc"]} for row, s in rows],
        "totals": totals, "note": note,
    }


def find_meals(call: Call, args: IdeasArgs) -> dict[str, Any]:
    conn, uid = call.conn, call.user.id
    day = args.date or guidance_api.parse_day(None)
    store = guidance_api.settings_store(call.request)
    off = guidance_api.gate(conn, store, uid)
    if off is not None:
        raise ToolError(f"Meal ideas are off: {off.get('message')}")
    ctx = guidance_api.load_ctx(call.request, conn, uid, day)
    if not guidance_context.has_targets(ctx.profile):
        raise ToolError("Meal ideas need the person's daily targets first (Profile → Daily targets).")
    found = fits.what_fits(ctx, args.meal, limit=R.MAX_LIMIT)
    in_pantry = _pantry_food_ids(conn, uid)
    ideas: list[dict[str, Any]] = []
    order: list[tuple[int, float]] = []  # (taste and pantry rank, engine score) per idea
    for option in found.get("saved_meals") or []:
        items = [(int(i["food_id"]), float(i["servings"])) for i in option.get("items") or []]
        if not items:
            continue
        if option.get("source") == "saved" and option.get("template_id"):
            idea = f"meal:{int(option['template_id'])}:{_fmt(option.get('scale') or 1)}"
        else:
            idea = "foods:" + "+".join(f"{fid}x{_fmt(s)}" for fid, s in items)
        view = _idea_view(conn, uid, idea=idea, name=str(option.get("name") or "Meal"), kind=str(option.get("source")),
                          parts=items, note=option.get("note"), in_pantry=in_pantry)
        if view is not None:
            ideas.append(view)
            order.append((0, float(option.get("score") or 0)))
    for food in found.get("foods") or []:
        fid, servings = int(food["food_id"]), float(food["servings"])
        view = _idea_view(conn, uid, idea=f"foods:{fid}x{_fmt(servings)}", name=str(food["name"]), kind="food",
                          parts=[(fid, servings)], note=food.get("fit_text"), in_pantry=in_pantry)
        if view is not None:
            ideas.append(view)
            order.append((1, float(food.get("score") or 0)))
    ranked = []
    for view, (kind_rank, score) in zip(ideas, order):
        if not view["totals"].get("calories_kcal"):
            continue  # water and other drinks with no energy fill the fluid goal, not a meal
        if args.taste and not TASTE.matches(view["tastes"], args.taste):
            continue
        ranked.append(((0 if view["in_pantry"] else 1, kind_rank, -score), view))
    ranked.sort(key=lambda pair: pair[0])
    chosen = [view for _, view in ranked[:args.limit]]
    notes = ["Every idea already fits the person's day; the numbers are the app's. Add one with add_idea and its idea id."]
    if args.taste and not chosen:
        notes.append("Nothing that fits now has that taste. Say so, and offer ideas without the taste or for another meal.")
    return finish({"date": day, "meal": args.meal, "taste": list(args.taste), "ideas": chosen,
                   "room": found.get("room_text"), "notes": notes})


def get_pantry(call: Call, args: PantryArgs) -> dict[str, Any]:
    items = pantry.items_of(call.conn, call.user.id)
    out = [{"name": i.get("name") or i.get("food_name"), "food_id": i.get("food_id"), "place": i.get("place"), "home": i.get("home"),
            "on_hand_g": i.get("on_hand_g"), "packs": i.get("packs"), "best_before": i.get("best_before")}
           for i in items[:MAX_PANTRY]]
    notes = [] if len(items) <= MAX_PANTRY else [f"Only the first {MAX_PANTRY} of {len(items)} items are listed."]
    return finish({"items": out, "count": len(items), "notes": notes})


def log_args_for(call: Call, args: IdeaArgs) -> dict[str, Any]:
    """The ``log_food`` arguments that save this idea: each food at its servings, and two or more as one item named after the
    saved meal (or ``name``). A saved meal that is gone, or a food the person can no longer use, is an error."""
    if not _IDEA.match(args.idea):
        raise ToolError("Use an idea id exactly as find_meals gave it.")
    kind, _, rest = args.idea.partition(":")
    name = args.name
    items: list[dict[str, Any]] = []
    if kind == "meal":
        meal_id_text, _, scale_text = rest.partition(":")
        scale = float(scale_text)
        if not 0 < scale <= 4:
            raise ToolError("That idea's size is not one the app offers.")
        from .. import meals as meals_module  # meals imports the log, which imports nothing from here

        row = meals_module.fetch_template(call.conn, call.user.id, int(meal_id_text))
        if row is None:
            raise ToolError("That saved meal is not there any more. Call find_meals again.")
        name = name or row["name"]
        items = [{"food_id": int(i["food_id"]), "amount": round(float(i["servings"]) * scale, 3), "unit": "serving"}
                 for i in meals_module.parse_items(row["items_json"])]
    else:
        for part in rest.split("+"):
            food_text, _, servings_text = part.partition("x")
            servings = float(servings_text)
            if not 0 < servings <= MAX_SERVINGS:
                raise ToolError("That idea's amount is not one the app offers.")
            items.append({"food_id": int(food_text), "amount": servings, "unit": "serving"})
    if not items:
        raise ToolError("That idea has no foods. Call find_meals again.")
    for item in items:
        row = _food(call.conn, call.user.id, item["food_id"])
        if row is None:
            raise ToolError("A food in that idea is not in the person's list any more. Call find_meals again.")
        item["food"] = str(row["name"])[:100]
    out: dict[str, Any] = {"items": items, "meal": args.meal, "status": args.status}
    if args.date:
        out["date"] = args.date
    if len(items) > 1 and name:
        out["group_name"] = str(name)[:GROUP_NAME_MAX]
    if args.request_key:
        out["request_key"] = args.request_key
    return out


def add_idea(call: Call, args: IdeaArgs) -> dict[str, Any]:
    """The MCP server's ``add_idea``: ``log_food`` with the idea's foods (Ask routes it through its own save flow instead)."""
    from . import tools as T

    return T.run(T.TOOLS_BY_NAME["log_food"], call, log_args_for(call, args))


# --------------------------------------------------------------------------- #
# A plan for several days (step 2): the Plan screen's planner, at most 7 days through Ask
# --------------------------------------------------------------------------- #

PLAN_TOOL = "add_plan"
PLAN_DAYS_MAX = 7
PLAN_PATTERN = r"^plan:\d{4}-\d{2}-\d{2}:[1-7]:[0-4]:(all|(breakfast|lunch|dinner|snack)(,(breakfast|lunch|dinner|snack)){0,3})$"
_PLAN = re.compile(PLAN_PATTERN)
Meal = Literal["breakfast", "lunch", "dinner", "snack"]


class PlanArgs(_Args):
    start: str | None = None
    days: int = Field(default=PLAN_DAYS_MAX, ge=1, le=PLAN_DAYS_MAX)
    meals: list[Meal] | None = Field(default=None, min_length=1, max_length=4)
    variant: int = Field(default=0, ge=0, le=4)

    check_start = field_validator("start")(_check_date)


class AddPlanArgs(_Args):
    plan: str = Field(min_length=10, max_length=80, pattern=PLAN_PATTERN)
    request_key: str | None = Field(default=None, min_length=request_keys.KEY_MIN, max_length=request_keys.KEY_MAX,
                                    pattern=request_keys.KEY_PATTERN)


def plan_id(start: str, days: int, variant: int, meals: list[str] | None) -> str:
    chosen = [m for m in MEALS if m in set(meals)] if meals else []
    return f"plan:{start}:{days}:{variant}:{','.join(chosen) or 'all'}"


def _parse_plan(text: str) -> tuple[str, int, int, list[str] | None]:
    if not _PLAN.match(text):
        raise ToolError("Use a plan id exactly as plan_days gave it.")
    _, start, days, variant, meals = text.split(":")
    try:
        _check_date(start)
    except ValueError:
        raise ToolError("Use a plan id exactly as plan_days gave it.") from None
    return start, int(days), int(variant), None if meals == "all" else meals.split(",")


def run_planner(call: Call, start: str, days: int, variant: int, meals: list[str] | None) -> dict[str, Any]:
    """The Plan screen's several-days planner (``POST /api/guidance/plan-days``) for these choices; an error when it cannot
    plan (switched off, no targets)."""
    from ..guidance.models import PlanDaysRequest

    body = PlanDaysRequest(start=start, days=days, variant=variant, meals=meals)  # type: ignore[arg-type]
    result = guidance_api.plan_days_for(body, call.request, call.user, call.conn)
    if result.get("status") != "ok":
        raise ToolError(f"The app could not plan: {result.get('message') or 'meal planning is off'}")
    return result


def _meal_view(conn: sqlite3.Connection, user_id: int, meal: Mapping[str, Any]) -> dict[str, Any]:
    items = meal.get("items") or []
    rows = [(_food(conn, user_id, int(i["food_id"])), float(i["servings"])) for i in items]
    tastes = TASTE.meal_tastes(
        (TASTE.food_tastes(row["name"], row["category"], foods_module.raw_nutrients(dict(row))),
         (row["calories_kcal"] or 0) * servings) for row, servings in rows if row is not None)
    return {"meal": meal["meal"], "name": meal.get("name") or ", ".join(str(i["name"]) for i in items[:3]) or None,
            "tastes": sorted(tastes), "foods": [f"{i['name']} ({i['portion_text']})" for i in items],
            "fits": meal.get("status")}


def plan_days(call: Call, args: PlanArgs) -> dict[str, Any]:
    start = args.start or guidance_api.parse_day(None)
    result = run_planner(call, start, args.days, args.variant, args.meals)
    out_days = []
    for day in result["days"]:
        meals = [_meal_view(call.conn, call.user.id, m) for m in day["meals"] if m.get("items")]
        out_days.append({"date": day["date"], "meals": meals})
    notes = ["Every meal fits its day; the numbers are the app's. Show the person the plan in short words; if they want it, "
             "call add_plan with the plan id. variant 1 to 4 gives another plan for the same days."]
    empty = [m["meal"] for d in result["days"] for m in d["meals"] if not m.get("items")]
    if empty:
        notes.append("Some meals had nothing that fits; they are left out.")
    return finish({"plan": plan_id(start, args.days, args.variant, args.meals), "start": result["start"], "end": result["end"],
                   "days": out_days, "shopping_items": len((result.get("shopping") or {}).get("items") or []),
                   "notes": notes})


def plan_entries(call: Call, plan: str, group_ids: Callable[[int], str]) -> list[dict[str, Any]]:
    """The ``/api/log/batch`` entries that put this plan in the log, all planned. A meal of two or more foods is one item
    named after the meal (``group_ids(i)`` gives the i-th meal's group id)."""
    start, days, variant, meals = _parse_plan(plan)
    result = run_planner(call, start, days, variant, meals)
    entries: list[dict[str, Any]] = []
    index = 0
    for day in result["days"]:
        for meal in day["meals"]:
            items = meal.get("items") or []
            if not items:
                continue
            name = str(meal.get("name") or "")[:GROUP_NAME_MAX]
            group = group_ids(index) if len(items) > 1 and name else None  # a meal the app built has no name: its foods
            index += 1
            for item in items:
                entry: dict[str, Any] = {"date": day["date"], "meal": meal["meal"], "food_id": int(item["food_id"]),
                                         "servings": float(item["servings"]), "status": "planned"}
                if group is not None:
                    entry["group_id"], entry["group_name"] = group, name
                entries.append(entry)
    if not entries:
        raise ToolError("Nothing in that plan fits. Call plan_days again with other choices.")
    if len(entries) > MAX_PLAN_ENTRIES:
        raise ToolError(f"That plan has more than {MAX_PLAN_ENTRIES} foods. Plan fewer days or meals.")
    return entries


MAX_PLAN_ENTRIES = 120


def add_plan(call: Call, args: AddPlanArgs) -> dict[str, Any]:
    """Save a plan from ``plan_days`` as planned entries, all or nothing, with the same duplicate guard and audit as
    ``log_food``."""
    from .. import log as food_log
    from ..audit import audit
    from ..models import LogCreate
    from . import tools as T

    key = args.request_key
    seen = T.earlier_save(call, PLAN_TOOL, key)
    if seen is not None:
        return T.logged_again(call, seen)
    entries = plan_entries(call, args.plan, lambda _i: str(uuid.uuid4()))
    token = T.token_info(call)

    def save(added: list[dict[str, Any]]) -> list[sqlite3.Row]:
        again = T.earlier_save(call, PLAN_TOOL, key)
        if again is not None:
            raise T.AlreadySaved(again)
        ids = [food_log.insert_logged(call.conn, call.user.id, LogCreate(**e)) for e in entries]
        target_type, target_id = T.audit_target(token)
        audit(call.conn, call.user.id, "assistant.food_logged", target_type, target_id, ip=T.request_ip(call.request),
              via=token.name, entries=len(ids), status="planned", meal="plan", date=entries[0]["date"], foods_added=0)
        if key is not None:
            request_keys.remember(call.conn, call.user.id, token.id, PLAN_TOOL, key, {"entry_ids": ids, "added_to_foods": []})
        return [food_log.fetch_entry(call.conn, call.user.id, i) for i in ids]

    try:
        rows = T.write_once(call, [], save)
    except T.AlreadySaved as again:
        return T.logged_again(call, again.seen)
    return T.logged_answer(call, rows, [])


# --------------------------------------------------------------------------- #
# Recipes in the person's recipe apps (step 3): names only; the person opens one in Make it to check and save it
# --------------------------------------------------------------------------- #

MAX_APP_RECIPES = 10
MAX_WEB_RECIPES = 5


class RecipesArgs(_Args):
    query: str = Field(default="", max_length=100)


def find_recipes(call: Call, args: RecipesArgs) -> dict[str, Any]:
    """Search the recipe apps the person linked (Mealie, Tandoor, KitchenOwl, Grocy) through the same code as Make it's
    recipe-app list. Names and servings only: nothing is imported or saved."""
    from .. import recipe_apps as RA
    from ..list_sync import api as lists

    if not lists.enabled(call.request, call.conn):
        return finish({"recipes": [], "notes": ["Recipe apps are off on this server."]})
    found = RA.sources(call.conn, call.user.id)
    if not found:
        return finish({"recipes": [], "notes": ["The person has not linked a recipe app. " + RA.HELP_TEXT]})
    if call.conn.in_transaction:
        call.conn.commit()  # nothing is held open while the apps answer
    query = " ".join(args.query.split())
    out: list[dict[str, Any]] = []
    notes: list[str] = []
    for app, src in sorted(found.items()):
        refs, code = RA._run(call.request, call.user.id, src, lambda client: client.recipes(query))
        if code is not None:
            notes.append(f"{RA.APP_NAMES[app]}: {RA.ERROR_TEXT.get(code, RA.ERROR_TEXT['app_error'])}")
            continue
        for ref in RA._sorted(refs or [], query)[:MAX_APP_RECIPES]:
            out.append({"app": RA.APP_NAMES[app], "name": ref.name, "servings": ref.servings})
    notes.append("To use one, the person opens it in Make it, then From a recipe app, checks the foods and saves it. "
                 "You cannot import it for them.")
    return finish({"recipes": out[:MAX_APP_RECIPES * 2], "notes": notes})


class WebRecipesArgs(_Args):
    query: str = Field(min_length=2, max_length=100)


WEB_RECIPES_OFF = "Finding recipes on the web is not set up on this server."
WEB_RECIPES_NOTE = ("The app shows these to the person as buttons. They tap one to read it, check the foods and see the numbers for one "
                    "serving. You have not read the recipes: do not say what is in one or that it fits their day.")


def find_web_recipes(call: Call, args: WebRecipesArgs) -> dict[str, Any]:
    """Recipe pages on the web (owner, 2026-12-24), through the server owner's search service. Titles, sites and links only."""
    from ..auth.errors import ApiProblem
    from ..recipe_import import api as RI

    if not RI.search_enabled(call.request, call.conn):
        return finish({"web_recipes": [], "notes": [WEB_RECIPES_OFF]})
    try:
        found = RI.run_search(call.request, call.conn, call.user.id, args.query)
    except ApiProblem as problem:
        return finish({"web_recipes": [], "notes": [str(problem.detail)]})
    return finish({"web_recipes": found[:MAX_WEB_RECIPES], "notes": [WEB_RECIPES_NOTE] if found else ["Nothing was found. Try other words."]})


PLANNER_TOOLS: tuple[Tool, ...] = (
    Tool(
        "find_meals", "Meal ideas",
        "Ideas for one meal that already fit the person's day: their saved meals, meals they often eat, and single "
        "foods, from the app's own meal engine. taste narrows them to savory, sweet or fruity (the app knows each "
        "food's taste). Ideas with everything in the pantry come first. Each idea has an idea id for add_idea, its "
        "foods and the app's numbers.",
        {"type": "object", "additionalProperties": False, "required": ["meal"],
         "properties": {
             "meal": {"type": "string", "enum": list(MEALS)},
             "date": _DATE,
             "taste": {"type": "array", "maxItems": 3, "uniqueItems": True,
                       "items": {"type": "string", "enum": list(TASTE.TASTES)},
                       "description": "What the person feels like, for example [\"savory\"]. Leave it out for any."},
             "limit": {"type": "integer", "minimum": 1, "maximum": MAX_IDEAS, "default": MAX_IDEAS}}},
        IdeasArgs, find_meals, hints=ANNOTATIONS,
    ),
    Tool(
        "get_pantry", "What is in the pantry",
        "The foods in the person's (or household's) pantry: name, place, home, grams on hand when known, packs and "
        "best-before date.",
        {"type": "object", "additionalProperties": False, "properties": {}},
        PantryArgs, get_pantry, hints=ANNOTATIONS,
    ),
    Tool(
        "add_idea", "Add a meal idea",
        "Add an idea from find_meals to the person's day or plan, only after they chose it. idea is the id find_meals "
        "gave. status \"planned\" (default) puts it in the plan, \"eaten\" logs it as eaten. Two or more foods are "
        "saved as one item named after the idea. " + RETRY_ADVICE + " Say what was added.",
        {"type": "object", "additionalProperties": False, "required": ["idea", "meal"],
         "properties": {
             "idea": {"type": "string", "minLength": 6, "maxLength": 400, "pattern": IDEA_PATTERN},
             "meal": {"type": "string", "enum": list(MEALS)},
             "date": _DATE,
             "status": {"type": "string", "enum": ["planned", "eaten"], "default": "planned"},
             "name": {"type": "string", "minLength": 1, "maxLength": GROUP_NAME_MAX,
                      "description": "The idea's name, as find_meals gave it."},
             "request_key": _REQUEST_KEY}},
        IdeaArgs, add_idea, True, hints=WRITE_ANNOTATIONS,
    ),
    Tool(
        "plan_days", "Plan several days",
        "A meal plan for up to 7 days from the app's own planner (the Plan screen's), each meal fitting its day: saved "
        "meals, meals the person often eats, and meals the app builds. Each meal has its name, foods and tastes. The answer "
        "has a plan id for add_plan. variant 1 to 4 gives another plan for the same days. Nothing is saved.",
        {"type": "object", "additionalProperties": False,
         "properties": {
             "start": _DATE,
             "days": {"type": "integer", "minimum": 1, "maximum": PLAN_DAYS_MAX, "default": PLAN_DAYS_MAX},
             "meals": {"type": "array", "minItems": 1, "maxItems": 4, "uniqueItems": True,
                       "items": {"type": "string", "enum": list(MEALS)}},
             "variant": {"type": "integer", "minimum": 0, "maximum": 4, "default": 0}}},
        PlanArgs, plan_days, hints=ANNOTATIONS,
    ),
    Tool(
        "add_plan", "Add a plan",
        "Put a plan from plan_days in the person's plan, every meal as planned, only after they said they want it. plan is "
        "the id plan_days gave. A meal of two or more foods is saved as one item named after the meal. " + RETRY_ADVICE
        + " Say what was added.",
        {"type": "object", "additionalProperties": False, "required": ["plan"],
         "properties": {
             "plan": {"type": "string", "minLength": 10, "maxLength": 80, "pattern": PLAN_PATTERN},
             "request_key": _REQUEST_KEY}},
        AddPlanArgs, add_plan, True, hints=WRITE_ANNOTATIONS,
    ),
    Tool(
        "find_recipes", "Recipes in the person's recipe apps",
        "Searches the recipe apps the person linked (Mealie, Tandoor, KitchenOwl or Grocy) by name. Names and servings "
        "only; nothing is imported or saved. Leave out query to list some.",
        {"type": "object", "additionalProperties": False,
         "properties": {"query": {"type": "string", "maxLength": 100}}},
        RecipesArgs, find_recipes, hints={"readOnlyHint": True, "openWorldHint": True},  # it asks the recipe apps
    ),
    Tool(
        "find_web_recipes", "Recipes on the web",
        "Searches the web for recipe pages. query is a few plain food words, such as \"lentil soup low sodium\"; never put "
        "anything about the person in it (no name, illness or number). Titles, sites and links only; nothing is "
        "opened, imported or saved.",
        {"type": "object", "additionalProperties": False, "required": ["query"],
         "properties": {"query": {"type": "string", "minLength": 2, "maxLength": 100}}},
        WebRecipesArgs, find_web_recipes, hints={"readOnlyHint": True, "openWorldHint": True},
    ),
)
