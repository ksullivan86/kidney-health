"""The recipe book (design note 53 §10, step 8; schema step 56).

A recipe is a saved meal that makes more than one serving, or has steps (schema step 21). The saved meal holds the name, the
foods, the servings it makes, the steps, the link and the photo; ``/api/meals`` still saves and changes those. This router adds
what a recipe book needs on top:

* ``GET /api/recipes?q=&tag=&favourite=&can_make=``: the person's recipes with times, tags, rating, favourite, how often and when
  they were last cooked, and how much of each the pantry holds (have, some, missing).
* ``GET /api/recipes/{id}?servings=``: one recipe scaled to ``servings``: each food with its grams and whether the pantry has it,
  the steps with the timers found in them, and the last times it was cooked.
* ``PATCH /api/recipes/{id}``: prep and cook minutes, tags, rating, favourite.
* ``POST /api/recipes/{id}/cooked`` ``{servings, use_pantry}``: "Cooked it". Keeps the day; with ``use_pantry`` it takes the foods
  out of the pantry by grams (``pantry.use_stock``, the same as Make it).
* ``POST /api/recipes/{id}/to-list`` ``{list_id, servings}``: puts what the pantry lacks on a shopping list.

Everything needs ``current_user`` and is the person's own: another person's recipe is 404, and so is a list they cannot see.
The pure rules (tags, timers, scaling, the pantry check) have a JavaScript twin, ``js/engine/recipes.js``, checked against
``tests/data/recipe_vectors.json``.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
from typing import Any, Iterable

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from . import pantry
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .db import get_db, table_exists, utcnow
from .log import today_local
from .meals import get_template_or_404, parse_items, recipe_fields

router = APIRouter(prefix="/api/recipes", tags=["recipes"], dependencies=[Depends(current_user)])

MAX_TAGS = 12
TAG_MAX = 24
MAX_TIMERS = 6  # per step
MAX_TIMER_S = 48 * 3600
MAX_SERVINGS = 100
HISTORY = 10  # cooked days shown on a recipe

# ---------------------------------------------------------------------------
# Pure rules (twin: js/engine/recipes.js; vectors: tests/data/recipe_vectors.json)
# ---------------------------------------------------------------------------


def is_recipe(servings_made: float | None, steps: list[str] | None) -> bool:
    """A saved meal is a recipe when it makes more (or less) than one serving, or has steps."""
    return (servings_made is not None and servings_made != 1) or bool(steps)


def clean_tags(tags: Iterable[Any]) -> list[str]:
    """Short lowercase tags, spaces squeezed, no repeats, in the order given; at most :data:`MAX_TAGS`."""
    out: list[str] = []
    for raw in tags:
        if not isinstance(raw, str):
            continue
        tag = " ".join("".join(ch for ch in raw if not (ord(ch) < 32 or 127 <= ord(ch) <= 159)).split()).lower()[:TAG_MAX].strip()
        if tag and tag not in out:
            out.append(tag)
        if len(out) >= MAX_TAGS:
            break
    return out


_WORDS = {"a": 1.0, "an": 1.0, "one": 1.0, "two": 2.0, "three": 3.0, "four": 4.0, "five": 5.0, "six": 6.0, "ten": 10.0,
          "fifteen": 15.0, "twenty": 20.0, "thirty": 30.0, "half an": 0.5, "half a": 0.5}
_FRACTIONS = {"½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3}
_NUM = (r"(?:[0-9]+(?:\.[0-9]+)?(?: +[0-9]+/[0-9]+)?|[0-9]+/[0-9]+|[0-9]* ?[½¼¾⅓⅔]|half an|half a|an|a|one|two|three|four|five|six|ten"
        r"|fifteen|twenty|thirty)")
_UNIT = {"h": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600, "m": 60, "min": 60, "mins": 60, "minute": 60,
         "minutes": 60, "sec": 1, "secs": 1, "second": 1, "seconds": 1}
# Letters and digits are ASCII on purpose, so the JavaScript twin reads the same text the same way.
_TIME = re.compile(rf"(?<![A-Za-z0-9])({_NUM})(?: *(?:-|–|to) *({_NUM}))? *(hours|hour|hrs|hr|h|minutes|minute|mins|min|m|seconds|second"
                   rf"|secs|sec)(?![A-Za-z0-9])", re.IGNORECASE)
_JOIN = re.compile(r"^ *(?:and +)?$", re.IGNORECASE)


def number_of(text: str) -> float | None:
    """``"1 1/2"`` → 1.5, ``"½"`` → 0.5, ``"a"`` → 1; ``None`` when it is not a number."""
    t = " ".join(text.lower().split())
    if t in _WORDS:
        return _WORDS[t]
    total = 0.0
    for part in t.replace("½", " ½").replace("¼", " ¼").replace("¾", " ¾").replace("⅓", " ⅓").replace("⅔", " ⅔").split():
        if part in _FRACTIONS:
            total += _FRACTIONS[part]
        elif "/" in part:
            top, _, bottom = part.partition("/")
            if not (top.isdigit() and bottom.isdigit()) or int(bottom) == 0:
                return None
            total += int(top) / int(bottom)
        else:
            try:
                total += float(part)
            except ValueError:
                return None
    return total


def timers_in(step: str) -> list[dict[str, Any]]:
    """The timers a step names: ``"Bake 20 to 25 minutes"`` → one of 25 minutes. "1 hour 30 minutes" is one timer. A range takes
    its larger end. Each is ``{"seconds", "label"}`` with the words as written; at most :data:`MAX_TIMERS`."""
    out: list[dict[str, Any]] = []
    last_end = -1
    for match in _TIME.finditer(step or ""):
        low = number_of(match.group(1))
        high = number_of(match.group(2)) if match.group(2) else None
        value = max(x for x in (low, high) if x is not None) if low is not None or high is not None else None
        unit = _UNIT[match.group(3).lower()]
        if value is None or value <= 0:
            continue
        seconds = int(value * unit + 0.5)
        if out and _JOIN.match(step[last_end:match.start()]) and unit < out[-1]["unit"]:
            prev = out[-1]  # "1 hour 30 minutes": one timer
            prev["seconds"] += seconds
            prev["label"] = step[prev["start"]:match.end()]
            prev["unit"] = unit
        else:
            out.append({"seconds": seconds, "label": match.group(0), "start": match.start(), "unit": unit})
        last_end = match.end()
    return [{"seconds": min(t["seconds"], MAX_TIMER_S), "label": " ".join(t["label"].split())} for t in out[:MAX_TIMERS]]


def scaled(grams: float | None, servings_made: float | None, servings: float) -> float | None:
    """Grams for ``servings`` of a recipe that makes ``servings_made`` (1 when not set), to one decimal."""
    if grams is None:
        return None
    return math.floor(grams * servings / (servings_made or 1.0) * 10 + 0.5) / 10


def pantry_status(need_g: float | None, have_g: float | None, present: bool) -> str:
    """``have`` when the pantry holds at least the grams needed, ``some`` when it holds the food but less (or counts it in pieces),
    else ``missing``."""
    if need_g is not None and have_g is not None and have_g >= need_g - 0.05:
        return "have"
    if present:
        return "some"
    return "missing"


def to_buy(need_g: float | None, have_g: float | None) -> int | None:
    """Whole grams to buy: what is needed less what the pantry holds, or ``None`` when nothing is needed."""
    if need_g is None:
        return None
    left = need_g - (have_g or 0.0)
    return math.floor(left + 0.5) if left > 0.05 else None


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------


def _ready(conn: sqlite3.Connection) -> bool:
    return table_exists(conn, "recipe_details")


def _details(conn: sqlite3.Connection, user_id: int, meal_ids: list[int]) -> dict[int, dict[str, Any]]:
    out: dict[int, dict[str, Any]] = {}
    if not meal_ids or not _ready(conn):
        return out
    marks = ",".join("?" * len(meal_ids))
    for row in conn.execute(f"SELECT * FROM recipe_details WHERE user_id = ? AND meal_id IN ({marks})", (user_id, *meal_ids)):
        try:
            tags = clean_tags(json.loads(row["tags_json"] or "[]"))
        except (json.JSONDecodeError, TypeError):
            tags = []
        out[int(row["meal_id"])] = {"prep_min": row["prep_min"], "cook_min": row["cook_min"], "tags": tags, "rating": row["rating"],
                                    "favourite": bool(row["favourite"])}
    for row in conn.execute(f"""SELECT meal_id, COUNT(*) AS n, MAX(cooked_on) AS last FROM recipe_cooks
                                WHERE user_id = ? AND meal_id IN ({marks}) GROUP BY meal_id""", (user_id, *meal_ids)):
        slot = out.setdefault(int(row["meal_id"]), {})
        slot["cooked_count"], slot["last_cooked"] = int(row["n"]), row["last"]
    return out


def _photos(conn: sqlite3.Connection, user_id: int, meal_ids: list[int]) -> dict[int, str]:
    if not meal_ids or not table_exists(conn, "meal_making"):
        return {}
    marks = ",".join("?" * len(meal_ids))
    return {int(r["meal_id"]): r["photo_sha"] for r in conn.execute(
        f"SELECT meal_id, photo_sha FROM meal_making WHERE user_id = ? AND meal_id IN ({marks}) AND photo_sha IS NOT NULL",
        (user_id, *meal_ids))}


def _foods(conn: sqlite3.Connection, food_ids: Iterable[int]) -> dict[int, sqlite3.Row]:
    ids = sorted(set(food_ids))
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    return {int(r["id"]): r for r in conn.execute(f"SELECT id, name, serving_desc, serving_g FROM foods WHERE id IN ({marks})", ids)}


def _pantry(conn: sqlite3.Connection, user_id: int) -> tuple[dict[int, float], set[int]]:
    """Grams on hand per food, and every food the pantry holds in any unit (the person's, or their household's at today's home)."""
    if not table_exists(conn, "pantry_items"):
        return {}, set()
    grams: dict[int, float] = {}
    present: set[int] = set()
    for item in pantry.items_of(conn, user_id):
        if item.get("food_id") is None:
            continue
        fid = int(item["food_id"])
        on = pantry.on_hand(int(item.get("packs") or 0), item.get("pack_g"), item.get("open_g")) if item.get("unit", "g") == "g" else None
        if item.get("unit", "g") != "g" or (on or 0) > 0 or int(item.get("packs") or 0) > 0:
            present.add(fid)
        if on:
            grams[fid] = grams.get(fid, 0.0) + float(on)
    return grams, present


def _ingredients(conn: sqlite3.Connection, row: sqlite3.Row, servings: float | None,
                 stock: tuple[dict[int, float], set[int]]) -> list[dict[str, Any]]:
    servings_made, _, _ = recipe_fields(row)
    want = servings if servings is not None else (servings_made or 1.0)
    items = parse_items(row["items_json"])
    foods = _foods(conn, (i["food_id"] for i in items))
    have_g, present = stock
    out = []
    for item in items:
        food = foods.get(item["food_id"])
        serving_g = float(food["serving_g"]) if food is not None and food["serving_g"] is not None else None
        whole_g = item["servings"] * serving_g if serving_g is not None else None
        need = scaled(whole_g, servings_made, want)
        out.append({
            "food_id": item["food_id"], "name": food["name"] if food is not None else "Deleted food",
            "servings": round(item["servings"] * want / (servings_made or 1.0), 3),
            "serving_desc": food["serving_desc"] if food is not None else "unknown", "grams": need,
            "status": pantry_status(need, have_g.get(item["food_id"]), item["food_id"] in present),
            "to_buy_g": to_buy(need, have_g.get(item["food_id"])) if food is not None else None,
        })
    return out


def _summary(row: sqlite3.Row, extra: dict[str, Any], photo: str | None, ingredients: list[dict[str, Any]]) -> dict[str, Any]:
    servings_made, steps, _ = recipe_fields(row)
    counts = {k: sum(1 for i in ingredients if i["status"] == k) for k in ("have", "some", "missing")}
    return {
        "id": row["id"], "name": row["name"], "servings_made": servings_made, "photo": photo, "steps": len(steps or []),
        "prep_min": extra.get("prep_min"), "cook_min": extra.get("cook_min"), "tags": extra.get("tags", []),
        "rating": extra.get("rating"), "favourite": bool(extra.get("favourite", False)),
        "cooked_count": int(extra.get("cooked_count", 0)), "last_cooked": extra.get("last_cooked"),
        "items": len(ingredients), **counts,
    }


def recipe_rows(conn: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    rows = conn.execute("SELECT * FROM meal_templates WHERE user_id = ? ORDER BY name COLLATE NOCASE, id", (user_id,)).fetchall()
    return [r for r in rows if is_recipe(*recipe_fields(r)[:2])]


def _recipe_or_404(conn: sqlite3.Connection, user_id: int, meal_id: int) -> sqlite3.Row:
    row = get_template_or_404(conn, user_id, meal_id)
    if not is_recipe(*recipe_fields(row)[:2]):
        raise ApiProblem(404, f"recipe {meal_id} not found")
    return row


def matches(summary: dict[str, Any], names: list[str], q: str) -> bool:
    """Search: every word of ``q`` is in the name, a tag or a food's name (case ignored)."""
    hay = " ".join([summary["name"], *summary["tags"], *names]).lower()
    return all(word in hay for word in q.lower().split())


def export_rows(conn: sqlite3.Connection, user_id: int) -> dict[str, list[dict[str, Any]]]:
    """``recipe_details`` and ``recipe_cooks`` for the export (by saved meal id, which the export also carries)."""
    if not _ready(conn):
        return {"details": [], "cooked": []}
    details = [{"meal_id": r["meal_id"], "prep_min": r["prep_min"], "cook_min": r["cook_min"],
                "tags": clean_tags(json.loads(r["tags_json"] or "[]")), "rating": r["rating"], "favourite": bool(r["favourite"])}
               for r in conn.execute("SELECT * FROM recipe_details WHERE user_id = ? ORDER BY meal_id", (user_id,))]
    cooked = [{"meal_id": r["meal_id"], "cooked_on": r["cooked_on"], "servings": r["servings"]}
              for r in conn.execute("SELECT * FROM recipe_cooks WHERE user_id = ? ORDER BY meal_id, cooked_on, id", (user_id,))]
    return {"details": details, "cooked": cooked}


# ---------------------------------------------------------------------------
# Models and routes
# ---------------------------------------------------------------------------


class RecipeSummary(BaseModel):
    id: int
    name: str
    servings_made: float | None
    photo: str | None
    steps: int
    prep_min: int | None
    cook_min: int | None
    tags: list[str]
    rating: int | None
    favourite: bool
    cooked_count: int
    last_cooked: str | None
    items: int
    have: int
    some: int
    missing: int


class RecipeList(BaseModel):
    recipes: list[RecipeSummary]
    tags: list[str]


class Timer(BaseModel):
    seconds: int
    label: str


class RecipeStep(BaseModel):
    text: str
    timers: list[Timer]


class Ingredient(BaseModel):
    food_id: int
    name: str
    servings: float
    serving_desc: str
    grams: float | None
    status: str
    to_buy_g: int | None


class Cooked(BaseModel):
    id: int
    cooked_on: str
    servings: float


class RecipeDetail(BaseModel):
    recipe: RecipeSummary
    servings: float
    ingredients: list[Ingredient]
    steps: list[RecipeStep]
    source_url: str | None
    note: str | None
    history: list[Cooked]


class RecipeChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prep_min: int | None = Field(default=None, ge=0, le=1440)
    cook_min: int | None = Field(default=None, ge=0, le=4320)
    tags: list[str] | None = Field(default=None, max_length=40)
    rating: int | None = Field(default=None, ge=0, le=5)  # 0 clears it
    favourite: StrictBool | None = None


class CookedIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    servings: float = Field(gt=0, le=MAX_SERVINGS)
    use_pantry: StrictBool = False


class CookedResult(BaseModel):
    recipe: RecipeSummary
    cooked: Cooked
    used: list[dict[str, Any]]
    missing: list[int]


class ToListIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    list_id: int
    servings: float = Field(gt=0, le=MAX_SERVINGS)


class ToListResult(BaseModel):
    added: int
    merged: int
    skipped: int


def _summaries(conn: sqlite3.Connection, user_id: int, rows: list[sqlite3.Row]) -> list[tuple[dict[str, Any], list[str]]]:
    ids = [int(r["id"]) for r in rows]
    extras = _details(conn, user_id, ids)
    photos = _photos(conn, user_id, ids)
    stock = _pantry(conn, user_id)
    out = []
    for row in rows:
        ingredients = _ingredients(conn, row, None, stock)
        out.append((_summary(row, extras.get(int(row["id"]), {}), photos.get(int(row["id"])), ingredients), [i["name"] for i in ingredients]))
    return out


@router.get("", response_model=RecipeList)
def list_recipes(user: CurrentUser, q: str = Query(default="", max_length=80), tag: str = Query(default="", max_length=TAG_MAX),
                 favourite: bool = False, can_make: bool = False, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """The person's recipes, by name. ``can_make`` keeps the ones whose every food the pantry holds enough of."""
    pairs = _summaries(conn, user.id, recipe_rows(conn, user.id))
    tags = sorted({t for s, _ in pairs for t in s["tags"]})
    wanted_tag = (clean_tags([tag]) or [""])[0]
    out = [s for s, names in pairs
           if (not q.strip() or matches(s, names, q)) and (not wanted_tag or wanted_tag in s["tags"]) and (not favourite or s["favourite"])
           and (not can_make or (s["items"] and s["have"] == s["items"]))]
    return {"recipes": out, "tags": tags}


def _detail(conn: sqlite3.Connection, user_id: int, row: sqlite3.Row, servings: float | None) -> dict[str, Any]:
    servings_made, steps, url = recipe_fields(row)
    want = servings if servings is not None else (servings_made or 1.0)
    ingredients = _ingredients(conn, row, want, _pantry(conn, user_id))
    meal_id = int(row["id"])
    summary = _summary(row, _details(conn, user_id, [meal_id]).get(meal_id, {}), _photos(conn, user_id, [meal_id]).get(meal_id),
                       ingredients)
    history = [] if not _ready(conn) else [
        {"id": r["id"], "cooked_on": r["cooked_on"], "servings": r["servings"]} for r in conn.execute(
            "SELECT * FROM recipe_cooks WHERE user_id = ? AND meal_id = ? ORDER BY cooked_on DESC, id DESC LIMIT ?",
            (user_id, meal_id, HISTORY))]
    return {"recipe": summary, "servings": want, "ingredients": ingredients,
            "steps": [{"text": s, "timers": timers_in(s)} for s in steps or []], "source_url": url, "note": row["note"],
            "history": history}


@router.get("/{meal_id}", response_model=RecipeDetail)
def get_recipe(meal_id: int, user: CurrentUser, servings: float | None = Query(default=None, gt=0, le=MAX_SERVINGS),
               conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    return _detail(conn, user.id, _recipe_or_404(conn, user.id, meal_id), servings)


@router.patch("/{meal_id}", response_model=RecipeSummary)
def change_recipe(meal_id: int, body: RecipeChange, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    row = _recipe_or_404(conn, user.id, meal_id)
    now = utcnow()
    conn.execute("INSERT OR IGNORE INTO recipe_details (meal_id, user_id, updated_at) VALUES (?, ?, ?)", (meal_id, user.id, now))
    sent = body.model_fields_set
    sets: list[str] = []
    values: list[Any] = []
    for key in ("prep_min", "cook_min"):
        if key in sent:
            sets.append(f"{key} = ?")
            values.append(getattr(body, key))
    if "tags" in sent:
        sets.append("tags_json = ?")
        values.append(json.dumps(clean_tags(body.tags or [])))
    if "rating" in sent:
        sets.append("rating = ?")
        values.append(body.rating or None)
    if "favourite" in sent and body.favourite is not None:
        sets.append("favourite = ?")
        values.append(int(body.favourite))
    sets.append("updated_at = ?")
    conn.execute(f"UPDATE recipe_details SET {', '.join(sets)} WHERE meal_id = ? AND user_id = ?", (*values, now, meal_id, user.id))
    conn.commit()
    return _detail(conn, user.id, row, None)["recipe"]


@router.post("/{meal_id}/cooked", response_model=CookedResult, status_code=201)
def cooked(meal_id: int, body: CookedIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Cooked it: keep today's date and the servings made; with ``use_pantry`` take the foods out of the pantry by grams."""
    row = _recipe_or_404(conn, user.id, meal_id)
    day = today_local()
    used: dict[str, Any] = {"used": [], "missing": []}
    if body.use_pantry and table_exists(conn, "pantry_items"):
        lines = [(i["food_id"], float(i["grams"])) for i in _ingredients(conn, row, body.servings, ({}, set())) if i["grams"]]
        used = pantry.use_stock(conn, user.id, lines, day)
    cur = conn.execute("INSERT INTO recipe_cooks (meal_id, user_id, cooked_on, servings, created_at) VALUES (?, ?, ?, ?, ?)",
                       (meal_id, user.id, day, body.servings, utcnow()))
    conn.commit()
    return {"recipe": _detail(conn, user.id, row, None)["recipe"],
            "cooked": {"id": cur.lastrowid, "cooked_on": day, "servings": body.servings},
            "used": used["used"], "missing": used["missing"]}


@router.post("/{meal_id}/to-list", response_model=ToListResult)
def to_list(meal_id: int, body: ToListIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Put what the pantry lacks for ``servings`` on a shopping list the person can see, in grams."""
    from . import shopping_lists as S

    row = _recipe_or_404(conn, user.id, meal_id)
    S._list_or_404(conn, user.id, body.list_id)
    added = merged = skipped = 0
    for item in _ingredients(conn, row, body.servings, _pantry(conn, user.id)):
        if item["name"] == "Deleted food" or (item["grams"] is not None and item["to_buy_g"] is None):
            skipped += 1
            continue
        amount = f"{item['to_buy_g']} g" if item["to_buy_g"] is not None else ""
        _, was = S.add_item(conn, user.id, body.list_id, item["name"], amount, "", item["food_id"])
        merged += was
        added += not was
    conn.commit()
    return {"added": added, "merged": merged, "skipped": skipped}
