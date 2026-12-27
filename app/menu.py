"""The household's menu: the dishes people can pick from, by what the pantry holds (design note 44 §7; schema step 62).

It is the menu of Make it (``js/views/make.js``), for a whole household: the saved meals and recipes of each person who shows theirs.
A Kitchen Wall reads it (:mod:`app.kitchen`, ``GET /push/v1/kitchen/menu``) and any of these dishes may go on the household's plan.

* ``GET /api/household/menu`` → the same menu in the app, with the person's own dishes too when they do not show them.
* ``PUT /api/household/menu`` ``{"show"}`` → 204: the person's own choice to show their recipes. It starts on for the
  person who made the household and off for everyone who joins (:func:`shows`).

:func:`stock` and :func:`group` are the twins of ``KH.make.stock`` and ``stockGroup`` (``js/engine/make.js``), and :func:`picture` of
``KH.make.mealPicture``; ``tests/test_menu.py`` runs both sides on the same meals. The menu has names, amounts, steps and links. It
never has nutrition, a rating or a note: those are the person's own.
"""
from __future__ import annotations

import re
import sqlite3
from typing import Any, Mapping, Sequence

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from . import homes
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import get_db
from .household import NOT_IN_ONE, _available, household_of
from .meals import templates_of
from .pantry import items_of as pantry_items

router = APIRouter(prefix="/api/household/menu", tags=["household"], dependencies=[Depends(current_user)])

MAX_MEALS = 500
GROUPS = ("ready", "few", "shop")
_SHOWN = "m.menu = 1"


class ShowIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    show: StrictBool


class Ingredient(BaseModel):
    name: str
    servings: float
    serving_desc: str
    grams: float | None


class MenuMeal(BaseModel):
    meal_id: int = Field(description="Plan it with `POST plan`.")
    name: str
    by: str = Field(description="Whose recipe it is.")
    meal_hint: str | None = Field(description="The meal it is for, when its owner said so.")
    group: str | None = Field(description="`ready`, `few` (one or two things missing) or `shop`. Null when the pantry is empty.")
    missing: list[str]
    ingredients: list[Ingredient]
    servings_made: float | None
    steps: list[str] | None
    source_url: str | None
    picture: str = Field(description="A drawing for a dish with no photo: `plate`, `bowl`, `smoothie` or `oats-jar`.")
    photo: str | None = Field(description="Changes when the photo does. Read it with `GET menu/{meal_id}/photo`.")


class Menu(BaseModel):
    menu: list[MenuMeal]
    home_id: int | None = Field(description="The location whose pantry was looked in: the one asked for, or the main one.")
    has_pantry: bool


# --------------------------------------------------------------------------- #
# What the pantry has for a dish (twins of js/engine/make.js)
# --------------------------------------------------------------------------- #


def _counted(meal: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return [i for i in meal["items"] if not i["hidden"]]


def stock(meal: Mapping[str, Any], pantry: Sequence[Mapping[str, Any]]) -> list[str]:
    """The names of the ingredients the pantry does not have enough of."""
    have: dict[int, tuple[float, bool]] = {}
    for item in pantry:
        if item["food_id"] is None:
            continue
        known = float(item["on_hand_g"]) if item["unit"] == "g" and item["on_hand_g"] is not None else None
        grams, some = have.get(item["food_id"], (0.0, False))
        has = known > 0 if known is not None else item["packs"] > 0 or (item["open_g"] or 0) > 0
        have[item["food_id"]] = (grams + (known or 0.0), some or has)
    missing = []
    for item in _counted(meal):
        need = float(item["servings"]) * float(item["serving_g"]) if item.get("serving_g") else None
        grams, some = have.get(item["food_id"], (0.0, False))
        known_food = item["food_id"] in have
        if not (known_food and (need is None or grams >= need - 0.05 or (grams == 0 and some))):
            missing.append(item["food_name"])
    return missing


def group(meal: Mapping[str, Any], missing: Sequence[str]) -> str:
    if not missing:
        return "ready"
    return "few" if len(missing) <= 2 and len(missing) * 2 <= len(_counted(meal)) else "shop"


_BLEND = re.compile(r"smoothie|shake|blend|frapp|slushie")
_JAR = re.compile(r"\boats?\b|overnight|\bjar\b|parfait|chia pudding", re.ASCII)
_BOWL = re.compile(r"\bbowl\b|porridge|cereal|salad", re.ASCII)


def picture(name: str) -> str:
    text = name.lower()
    return "smoothie" if _BLEND.search(text) else "oats-jar" if _JAR.search(text) else "bowl" if _BOWL.search(text) else "plate"


# --------------------------------------------------------------------------- #
# The household's menu
# --------------------------------------------------------------------------- #


def shows(conn: sqlite3.Connection, user_id: int) -> bool:
    row = conn.execute(f"SELECT {_SHOWN} FROM household_members m WHERE m.user_id = ?", (int(user_id),)).fetchone()
    return bool(row and row[0])


def meal_on_menu(conn: sqlite3.Connection, household_id: int, meal_id: int) -> sqlite3.Row | None:
    """The saved meal's row when a member of the household shows it on the menu."""
    try:
        return conn.execute(f"""SELECT t.* FROM meal_templates t JOIN household_members m ON m.user_id = t.user_id
                                WHERE t.id = ? AND m.household_id = ? AND {_SHOWN}""", (meal_id, household_id)).fetchone()
    except OverflowError:  # an id beyond SQLite's 64-bit INTEGER: no such row
        return None


def menu_of(conn: sqlite3.Connection, user_id: int, household_id: int, home_id: int | None = None, *, own: bool = False) -> dict[str, Any]:
    """The menu, as ``user_id`` (a member) reads the pantry: ready dishes first, then the fewest missing, then by name. With ``own``,
    their dishes are in it whatever they chose to show."""
    rows = conn.execute(
        f"""SELECT t.*, COALESCE(NULLIF(u.display_name, ''), u.username) AS by_name FROM meal_templates t
            JOIN household_members m ON m.user_id = t.user_id JOIN users u ON u.id = t.user_id
            WHERE m.household_id = ? AND ({_SHOWN} OR (? AND t.user_id = ?)) ORDER BY t.updated_at DESC, t.id DESC LIMIT ?""",
        (household_id, own, user_id, MAX_MEALS)).fetchall()
    home = homes.home_to_use(conn, household_id, home_id)
    pantry = pantry_items(conn, user_id, home)
    by = {int(r["id"]): r["by_name"] for r in rows}
    owners = dict.fromkeys(int(r["user_id"]) for r in rows)
    meals = [m for owner in owners for m in templates_of(conn, [r for r in rows if r["user_id"] == owner])]  # photos are read by owner
    out = []
    for meal in meals:
        items = _counted(meal)
        if not items:
            continue
        missing = stock(meal, pantry) if pantry else []
        out.append({
            "meal_id": meal["id"], "name": meal["name"], "by": by[meal["id"]], "meal_hint": meal["meal_hint"],
            "group": group(meal, missing) if pantry else None, "missing": missing,
            "ingredients": [{"name": i["food_name"], "servings": i["servings"], "serving_desc": i["serving_desc"],
                             "grams": round(i["servings"] * i["serving_g"], 1) if i.get("serving_g") else None} for i in items],
            "servings_made": meal["servings_made"], "steps": meal["steps"], "source_url": meal["source_url"],
            "picture": picture(meal["name"]), "photo": meal["photo"],
        })
    out.sort(key=lambda m: (GROUPS.index(m["group"]) if m["group"] else 0, len(m["missing"]), m["name"].casefold(), m["meal_id"]))
    return {"menu": out, "home_id": home, "has_pantry": bool(pantry)}


@router.get("", response_model=Menu)
def read_menu(request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db),
              home_id: int | None = Query(default=None, ge=1, le=2**63 - 1, description="The location whose pantry to look in")) -> dict[str, Any]:
    _available(request)
    hid = household_of(conn, user.id)
    if hid is None:
        raise ApiProblem(404, NOT_IN_ONE)
    out = menu_of(conn, user.id, hid, home_id, own=True)
    conn.commit()  # homes.main_home may have made "Home"
    return out


@router.put("", status_code=204, response_class=Response)
def show_mine(body: ShowIn, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    _available(request)
    if household_of(conn, user.id) is None:
        raise ApiProblem(404, NOT_IN_ONE)
    conn.execute("UPDATE household_members SET menu = ? WHERE user_id = ?", (int(body.show), user.id))
    conn.commit()
    return Response(status_code=204)
