"""``/api/recipe-apps``: saved recipes from the person's own Mealie, Tandoor, KitchenOwl or Grocy (design note 42).

No new link and no new key: Mealie and KitchenOwl are read with the shopping list link (``list_sync``), Tandoor with the pantry
link (``pantry_links``), and Grocy with the pantry link when there is one, else the shopping list link. Both need the admin's
switch ``lists.sync_enabled``; while it is off ``GET`` answers ``enabled: false`` and every other route is ``404``. Every route
needs a signed-in person and reads only that person's own links.

* ``GET``: the recipe apps the person can read, and where to link one.
* ``GET /{app}/recipes?q=``: at most 50 recipes, by name. A failure of the app is a short code in a ``200``.
* ``GET /{app}/recipes/{recipe_id}``: one recipe as the same draft as recipe import (``app/recipe_import/api.py``): each ingredient
  matched with the person's own food search. Nothing is saved here; the person checks every line, then saves with
  ``POST /api/meals``.

Requests go through the shopping list link's checked connection (``app/list_sync/apps.py``). What is sent: the key in the app's
header and a search word. Recipe pictures are not fetched. Request shapes were read from each project's source on 2026-12-10
(note 42 §4) and are pinned by the fakes in ``tests/test_recipe_apps.py``.
"""
from __future__ import annotations

import math
import re
import sqlite3
from dataclasses import dataclass
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from pydantic import BaseModel

from . import egress
from .auth.context import auth_context
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .auth.ratelimit import register_limit
from .db import get_db
from .list_sync import api as lists
from .list_sync.apps import DEADLINE_S, Grocy, KitchenOwl, ListAppError, Mealie, MAX_HOUSEHOLDS
from .pantry_apps import Tandoor, unit_factor
from . import pantry_links
from .recipe_import import parse as P
from .recipe_import.api import Draft, draft_of_lines

router = APIRouter(prefix="/api/recipe-apps", tags=["recipes"], dependencies=[Depends(current_user)])

APP_NAMES = {"mealie": "Mealie", "tandoor": "Tandoor", "kitchenowl": "KitchenOwl", "grocy": "Grocy"}
MAX_RECIPES = 50
MAX_SEARCH = 100
MAX_GROCY_PRODUCTS = P.MAX_LINES
READS_PER_HOUR = 120
register_limit("recipe_app", READS_PER_HOUR, 3600, "You have read your recipe app many times this hour. Try again later.")

HELP_TEXT = ("To bring in recipes, link your Mealie, KitchenOwl or Grocy in Settings → Shopping list app, "
             "or your Tandoor or Grocy with Link Grocy or Tandoor in the Pantry.")
ERROR_TEXT = {k: v.replace("The list app", "Your recipe app").replace("the list app", "your recipe app")
              for k, v in lists.ERROR_TEXT.items()}
NO_RECIPE_TEXT = "That recipe has no ingredients the app can read."

AppId = Literal["mealie", "tandoor", "kitchenowl", "grocy"]
RECIPE_ID = r"^[A-Za-z0-9_-]{1,100}$"
_DIGITS = re.compile(r"^[0-9]{1,18}$")
_BLOCK_END = re.compile(r"<\s*(?:br\s*/?|/p|/li|/h[1-6]|/div)\s*>", re.IGNORECASE)


# --------------------------------------------------------------------------- #
# What the clients answer
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class RecipeRef:
    id: str
    name: str
    servings: float | None


@dataclass(frozen=True)
class Ingredient:
    """One ingredient as the app keeps it. ``units`` are the unit's names to try (name, then abbreviation). ``text`` is the whole
    line, used when the app has no food for it."""

    amount: float | None = None
    units: tuple[str, ...] = ()
    food: str = ""
    note: str = ""
    text: str = ""


@dataclass(frozen=True)
class AppRecipe:
    name: str | None
    servings: float | None
    steps: Any  # handed to parse.steps_of
    ingredients: list[Ingredient]


def _num(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) and n > 0 else None


def _servings(*values: Any) -> float | None:
    for value in values:
        n = _num(value)
        if n is not None and n <= P.MAX_SERVINGS_MADE:
            return math.floor(n * 100 + 0.5) / 100
    return None


def _text(value: Any) -> str:
    return P.text_of(value)[:P.MAX_LINE_CHARS]


def _name_of(value: Any) -> str:
    return _text(value.get("name")) if isinstance(value, dict) else ""


def _ref(rid: Any, name: Any, servings: Any) -> RecipeRef | None:
    text = P.text_of(name)[:P.MAX_NAME_CHARS]
    rid = str(rid) if isinstance(rid, (str, int)) and not isinstance(rid, bool) else ""
    if not text or not re.match(RECIPE_ID, rid):
        return None
    return RecipeRef(rid, text, _servings(servings))


def _sorted(refs: list[RecipeRef | None], q: str) -> list[RecipeRef]:
    want = q.strip().casefold()
    seen: set[str] = set()
    out: list[RecipeRef] = []
    for ref in refs:
        if ref is None or ref.id in seen or (want and want not in ref.name.casefold()):
            continue
        seen.add(ref.id)
        out.append(ref)
    return sorted(out, key=lambda r: (r.name.casefold(), r.id))


# --------------------------------------------------------------------------- #
# The clients (the headers and checks of the link they use)
# --------------------------------------------------------------------------- #


class MealieRecipes(Mealie):
    def recipes(self, q: str) -> list[RecipeRef | None]:
        params: dict[str, Any] = {"page": 1, "perPage": MAX_RECIPES + 1, "orderBy": "name", "orderDirection": "asc"}
        if q:
            params["search"] = q
        data = self.request("GET", "api/recipes", params=params)
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise ListAppError("app_error")
        return [_ref(x.get("slug"), x.get("name"), x.get("recipeServings")) for x in items if isinstance(x, dict)]

    def recipe(self, rid: str) -> AppRecipe:
        data = self.request("GET", f"api/recipes/{rid}")
        if not isinstance(data, dict):
            raise ListAppError("app_error")
        out: list[Ingredient] = []
        for x in data.get("recipeIngredient") or []:
            if not isinstance(x, dict):
                continue
            unit: dict[str, Any] = x["unit"] if isinstance(x.get("unit"), dict) else {}
            out.append(Ingredient(amount=_num(x.get("quantity")), units=(_text(unit.get("name")), _text(unit.get("abbreviation"))),
                                  food=_name_of(x.get("food")), note=_text(x.get("note")),
                                  text=_text(x.get("display")) or _text(x.get("note")) or _text(x.get("originalText"))))
        return AppRecipe(_text(data.get("name")) or None, _servings(data.get("recipeServings"), data.get("recipeYieldQuantity")),
                         data.get("recipeInstructions"), out)


class TandoorRecipes(Tandoor):
    def recipes(self, q: str) -> list[RecipeRef | None]:
        params: dict[str, Any] = {"page_size": MAX_RECIPES + 1}
        if q:
            params["query"] = q
        data = self.request("GET", "api/recipe/", params=params)
        results = data.get("results") if isinstance(data, dict) else None
        if not isinstance(results, list):
            raise ListAppError("app_error")
        return [_ref(x.get("id"), x.get("name"), x.get("servings")) for x in results if isinstance(x, dict)]

    def recipe(self, rid: str) -> AppRecipe:
        data = self.request("GET", f"api/recipe/{int(rid)}/")
        if not isinstance(data, dict):
            raise ListAppError("app_error")
        out: list[Ingredient] = []
        steps: list[str] = []
        for step in data.get("steps") or []:
            if not isinstance(step, dict):
                continue
            if isinstance(step.get("instruction"), str):
                steps.append(step["instruction"])
            for x in step.get("ingredients") or []:
                if not isinstance(x, dict) or x.get("is_header"):
                    continue
                out.append(Ingredient(amount=None if x.get("no_amount") else _num(x.get("amount")), units=(_name_of(x.get("unit")),),
                                      food=_name_of(x.get("food")), note=_text(x.get("note")),
                                      text=_text(x.get("original_text")) or _text(x.get("note"))))
        return AppRecipe(_text(data.get("name")) or None, _servings(data.get("servings")), steps, out)


class KitchenOwlRecipes(KitchenOwl):
    def recipes(self, q: str) -> list[RecipeRef | None]:
        households = self.request("GET", "api/household")
        if not isinstance(households, list):
            raise ListAppError("app_error")
        out: list[RecipeRef | None] = []
        for house in households[:MAX_HOUSEHOLDS]:
            if not isinstance(house, dict) or not isinstance(house.get("id"), int):
                continue
            found = self.request("GET", f"api/household/{house['id']}/recipe")
            if isinstance(found, list):
                out.extend(_ref(x.get("id"), x.get("name"), x.get("yields")) for x in found if isinstance(x, dict))
        return out

    def recipe(self, rid: str) -> AppRecipe:
        data = self.request("GET", f"api/recipe/{int(rid)}")
        if not isinstance(data, dict):
            raise ListAppError("app_error")
        out: list[Ingredient] = []
        for x in data.get("items") or []:
            if not isinstance(x, dict):
                continue
            name, said = _text(x.get("name")), _text(x.get("description"))
            amount, rest = P.take_quantity(said)
            if amount is None:  # "chopped", or nothing: no amount
                out.append(Ingredient(food=name, note=said))
            else:
                out.append(Ingredient(amount=_num(amount), units=(rest.strip(),), food=name))
        return AppRecipe(_text(data.get("name")) or None, _servings(data.get("yields")), data.get("description"), out)


class GrocyRecipes(Grocy):
    def recipes(self, q: str) -> list[RecipeRef | None]:
        data = self.request("GET", "api/objects/recipes")
        if not isinstance(data, list):
            raise ListAppError("app_error")
        return [_ref(x.get("id"), x.get("name"), x.get("base_servings")) for x in data
                if isinstance(x, dict) and str(x.get("type") or "normal") == "normal"]

    def recipe(self, rid: str) -> AppRecipe:
        data = self.request("GET", f"api/objects/recipes/{int(rid)}")
        if not isinstance(data, dict) or str(data.get("type") or "normal") != "normal":
            raise ListAppError("not_found")
        positions = self.request("GET", "api/objects/recipes_pos", params={"query[]": f"recipe_id={int(rid)}"})
        units = self.request("GET", "api/objects/quantity_units")
        if not isinstance(positions, list) or not isinstance(units, list):
            raise ListAppError("app_error")
        unit_names = {str(u.get("id")): _text(u.get("name")) for u in units if isinstance(u, dict)}
        products: dict[str, dict[str, Any]] = {}
        out: list[Ingredient] = []
        for x in positions:
            if not isinstance(x, dict) or str(x.get("recipe_id")) != str(int(rid)):
                continue
            pid = str(x.get("product_id") or "")
            if not _DIGITS.match(pid):
                continue
            if pid not in products:
                if len(products) >= MAX_GROCY_PRODUCTS:
                    break
                product = self.request("GET", f"api/objects/products/{int(pid)}")
                products[pid] = product if isinstance(product, dict) else {}
            product = products[pid]
            # The amount is kept in the product's stock unit; qu_id is only the unit Grocy shows it in, unless the ingredient
            # is counted in single units (public/viewjs/components/productamountpicker.js).
            single = str(x.get("only_check_single_unit_in_stock") or "0") == "1"
            unit = unit_names.get(str(x.get("qu_id") if single else product.get("qu_id_stock")), "")
            out.append(Ingredient(amount=_num(x.get("amount")), units=(unit,), food=_name_of(product) or f"Grocy product {pid}",
                                  note=_text(x.get("note"))))
        description = data.get("description")
        steps = _BLOCK_END.sub("\n", description) if isinstance(description, str) else None
        return AppRecipe(_text(data.get("name")) or None, _servings(data.get("base_servings")), steps, out)


CLIENTS: dict[str, type] = {"mealie": MealieRecipes, "tandoor": TandoorRecipes, "kitchenowl": KitchenOwlRecipes, "grocy": GrocyRecipes}


# --------------------------------------------------------------------------- #
# An ingredient as a line to check
# --------------------------------------------------------------------------- #


def _amount_words(n: float) -> str:
    return f"{math.floor(n * 10000 + 0.5) / 10000:g}"


def line_of(ing: Ingredient) -> dict[str, Any] | None:
    """One ingredient → :func:`parse.parse_line`'s shape. A weight is turned into grams; a volume or count unit the recipe parser
    knows is kept; any other unit leaves ``amount`` empty, so the person types it (never a guess)."""
    food = ing.food.strip()
    if not food:
        raw = ing.text.strip()
        return P.parse_line(raw) if raw else None
    unit_word = next((u.strip() for u in ing.units if u and u.strip()), "")
    note = ing.note.strip() or None
    shown = " ".join(x for x in ((_amount_words(ing.amount), unit_word) if ing.amount is not None else ()) + (food,) if x)
    text = P.normalise_line(f"{shown}, {note}" if note else shown)[:P.MAX_LINE_CHARS]
    amount, unit = ing.amount, None
    if amount is not None and unit_word:
        known = None
        for word in (u.strip() for u in ing.units if u and u.strip()):
            factor = unit_factor(word)
            if factor is not None:
                known = (amount * factor, "g")
                break
            canonical, rest = P.take_unit(word)
            if canonical is not None and not rest.strip():
                known = (amount * P.MASS_G[canonical], "g") if canonical in P.MASS_G else (amount, canonical)
                break
        amount, unit = known if known is not None else (None, None)
    return {"text": text, "amount": amount, "unit": unit, "food_text": food[:P.MAX_LINE_CHARS], "note": note}


# --------------------------------------------------------------------------- #
# The person's links
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Source:
    app: str
    link: str  # "list" or "pantry"
    row: sqlite3.Row


def sources(conn: sqlite3.Connection, user_id: int) -> dict[str, Source]:
    """The recipe apps this person has a link for, with the link used for each (note 42 §2)."""
    out: dict[str, Source] = {}
    for row in conn.execute("SELECT * FROM pantry_links WHERE user_id = ? AND key_enc IS NOT NULL ORDER BY app", (int(user_id),)):
        if row["app"] in ("tandoor", "grocy"):
            out[row["app"]] = Source(row["app"], "pantry", row)
    row = lists.row_of(conn, user_id)
    if row is not None and row["key_enc"] is not None and row["app"] in ("mealie", "kitchenowl", "grocy") and row["app"] not in out:
        out[row["app"]] = Source(row["app"], "list", row)
    return out


def _source(request: Request, conn: sqlite3.Connection, user_id: int, app: str) -> Source:
    if not lists.enabled(request, conn):
        raise HTTPException(status_code=404, detail="Not Found")
    found = sources(conn, user_id).get(app)
    if found is None:
        raise HTTPException(status_code=404, detail="Not Found")
    return found


def _run(request: Request, user_id: int, src: Source, work: Any) -> tuple[Any, str | None]:
    auth_context(request).limits.take("recipe_app", user_id)
    keyring = auth_context(request).require_keyring()
    key = (pantry_links.load_key if src.link == "pantry" else lists.load_key)(keyring, src.row)
    if key is None:
        return None, "no_key"
    client = CLIENTS[src.app](lists.net_of(request), src.row["base_url"], key)
    try:
        return egress.run_with_deadline("recipe-apps", lambda: work(client), DEADLINE_S), None
    except ListAppError as exc:
        return None, exc.code
    except egress.DeadlineExceeded:
        return None, "timeout"


# --------------------------------------------------------------------------- #
# Models
# --------------------------------------------------------------------------- #


class RecipeAppOut(BaseModel):
    id: str
    name: str
    link: str  # "list": the shopping list link; "pantry": the pantry link


class RecipeAppsOut(BaseModel):
    enabled: bool
    apps: list[RecipeAppOut]
    help: str | None


class AppRecipeOut(BaseModel):
    id: str
    name: str
    servings: float | None


class AppRecipesOut(BaseModel):
    app: str
    app_name: str
    recipes: list[AppRecipeOut]
    more: bool  # there are other recipes: search to find them
    error: str | None
    message: str | None


class AppDraft(Draft):
    app: str
    app_name: str


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #


@router.get("", response_model=RecipeAppsOut)
def get_apps(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    if not lists.enabled(request, conn):  # answer, not 404: Make it asks on every open
        return {"enabled": False, "apps": [], "help": None}
    found = sources(conn, user.id)
    apps = [{"id": k, "name": APP_NAMES[k], "link": found[k].link} for k in APP_NAMES if k in found]
    return {"enabled": True, "apps": apps, "help": None if apps else HELP_TEXT}


@router.get("/{app}/recipes", response_model=AppRecipesOut)
def list_recipes(app: AppId, request: Request, user: CurrentUser, q: str = Query(default="", max_length=MAX_SEARCH),
                 conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    src = _source(request, conn, user.id, app)
    if conn.in_transaction:
        conn.commit()  # nothing is held open while the app answers
    query = " ".join(q.split())
    refs, code = _run(request, user.id, src, lambda client: client.recipes(query))
    found = _sorted(refs or [], query)
    return {"app": app, "app_name": APP_NAMES[app], "recipes": [vars(r) for r in found[:MAX_RECIPES]],
            "more": len(found) > MAX_RECIPES or len(refs or []) > MAX_RECIPES, "error": code,
            "message": ERROR_TEXT.get(code) if code else None}


@router.get("/{app}/recipes/{recipe_id}", response_model=AppDraft)
def recipe_draft(app: AppId, request: Request, user: CurrentUser, recipe_id: str = Path(pattern=RECIPE_ID),
                 conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    src = _source(request, conn, user.id, app)
    if app != "mealie" and not _DIGITS.match(recipe_id):
        raise HTTPException(status_code=404, detail="Not Found")
    if conn.in_transaction:
        conn.commit()
    recipe, code = _run(request, user.id, src, lambda client: client.recipe(recipe_id))
    if code is not None:
        raise ApiProblem(404 if code == "not_found" else 422, ERROR_TEXT.get(code, ERROR_TEXT["app_error"]), code=code)
    lines = [line for line in (line_of(i) for i in recipe.ingredients) if line is not None and line["text"]]
    if not lines:
        raise ApiProblem(422, NO_RECIPE_TEXT, code="no_lines")
    steps, steps_cut = P.steps_of(recipe.steps)
    body = {"name": recipe.name, "servings_made": recipe.servings, "steps": steps, "steps_cut": steps_cut,
            "lines_cut": len(lines) > P.MAX_LINES}
    return {**draft_of_lines(conn, user.id, body, lines[:P.MAX_LINES], None), "app": app, "app_name": APP_NAMES[app]}
