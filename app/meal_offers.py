"""Someone else is eating this too: offer a logged meal to people in the household (design note 61; schema step 68).

* ``GET /api/household/meal-offers`` → ``{people, offers, sent}``: who the person can send to (empty outside a household), the
  meals waiting for them, and what became of the meals they sent.
* ``POST /api/household/meal-offers`` ``{date, meal, to, entries | client_ids}``: offer those log entries to those people.
* ``GET /api/household/meal-offers/{id}/fit?portion=``: the person's own day with that portion, against their own targets.
* ``POST /api/household/meal-offers/{id}/add`` ``{portion}``: put that much of it in the person's own log.
* ``POST /api/household/meal-offers/{id}/decline``.

Nothing goes into anyone's log until they add it themselves. They get the foods, amounts and numbers of that one meal. The sender's
notes, targets and other meals are never sent, and neither is a food that treated a low: that stays with the person who had the low.

``portion`` is a share of what the sender logged: 1 is the same amount. The numbers are the sender's entry times the portion, so a
corrected number and a "Left some" come along. A food the sender made or corrected becomes the person's own copy, so their next
search finds it; a copy they already have is used again.

**The pantry**: when the sender's entry took its food out of the pantry, the person's portion comes out of the same item, for their
own entry. An entry that took nothing (the meal was cooked from the plan, a batch or a recipe that already took it) takes nothing.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import activity
from . import log as log_module
from .auth import clock
from .auth.accounts import begin_immediate
from .auth.deps import CurrentUser, current_user
from .auth.errors import ApiProblem
from .auth.ratelimit import register_limit
from .db import get_db, table_exists
from .foods import Provenance, fetch_food, fetch_user_food, insert_food, link_food, parse_flags, raw_nutrients
from .household import membership
from .models import MAX_SERVINGS, MAX_SQLITE_INT, EntryStatus, Meal, Number, validate_client_id, validate_date
from .nutrients import NUTRIENT_KEYS, add_totals, count_unknown, empty_totals, round_nutrients, scale_nutrients
from .pantry import MAX_GRAMS as PANTRY_MAX_GRAMS
from .pantry import home_of_items, take_for_entry
from .profile import get_profile

router = APIRouter(prefix="/api/household/meal-offers", tags=["household"], dependencies=[Depends(current_user)])

DAYS = 7  # an offer nobody answers goes away
MAX_ITEMS = 40  # as one POST /api/log/batch
MIN_PORTION, MAX_PORTION = 0.05, 10.0
MAX_WAITING = 20  # from one person to another

GONE = "This meal is no longer waiting. You may have answered it already."
NOTHING = "There is nothing in this meal to share."

register_limit("meal_offers", 60, 3600, "That is a lot of shared meals in one hour. Try again later.")

OfferId = Annotated[int, Path(ge=1, le=MAX_SQLITE_INT)]
Portion = Annotated[float, Field(ge=MIN_PORTION, le=MAX_PORTION, allow_inf_nan=False)]


# --------------------------------------------------------------------------- #
# Models
# --------------------------------------------------------------------------- #


class OfferIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: str
    meal: Meal
    to: list[Annotated[int, Field(ge=1, le=MAX_SQLITE_INT)]] = Field(min_length=1, max_length=12)
    entries: list[Annotated[int, Field(ge=1, le=MAX_SQLITE_INT)]] | None = Field(default=None, min_length=1, max_length=MAX_ITEMS)
    client_ids: list[str] | None = Field(default=None, min_length=1, max_length=MAX_ITEMS,
                                         description="The entries by `client_id`, for the iPhone app, whose entries have other ids.")

    @field_validator("date")
    @classmethod
    def _date(cls, value: str) -> str:
        return validate_date(value)

    @field_validator("client_ids")
    @classmethod
    def _client_ids(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else [str(validate_client_id(v)) for v in value]

    @model_validator(mode="after")
    def _one(self) -> "OfferIn":
        if (self.entries is None) == (self.client_ids is None):
            raise ValueError("give either entries or client_ids")
        return self


class AddIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    portion: Portion = 1.0


class OfferPerson(BaseModel):
    user_id: int
    name: str


class OfferItem(BaseModel):
    name: str
    servings: Number
    serving_desc: str
    grams: Number | None
    status: EntryStatus
    group_name: str | None


class Fit(BaseModel):
    totals: dict[str, Number | None]
    unknown: dict[str, int]
    day_status: dict[str, Any] = Field(description="The person's day with this portion, as `projected_status` of `GET /api/log`.")


class Offer(BaseModel):
    id: int
    from_name: str
    date: str
    meal: Meal
    items: list[OfferItem]
    created_at: str


class SentOffer(BaseModel):
    user_id: int
    name: str
    date: str
    meal: Meal
    state: Literal["waiting", "added", "declined"]


class SharedMeals(BaseModel):
    people: list[OfferPerson]
    offers: list[Offer]
    sent: list[SentOffer]


class OfferResult(BaseModel):
    sent: list[str] = Field(description="The names of the people it now waits for.")
    already: list[str] = Field(description="The names of the people who already added all of it.")


class Added(BaseModel):
    date: str
    meal: Meal
    added: int
    skipped: int = Field(description="Foods that no longer exist.")


# --------------------------------------------------------------------------- #
# Rows
# --------------------------------------------------------------------------- #

# Both people must still be in the household the meal was sent in.
_OPEN = """
SELECT o.*, COALESCE(NULLIF(TRIM(f.display_name), ''), f.username) AS from_name
FROM meal_offers o JOIN users f ON f.id = o.from_user_id
JOIN household_members a ON a.household_id = o.household_id AND a.user_id = o.from_user_id
JOIN household_members b ON b.household_id = o.household_id AND b.user_id = o.to_user_id
WHERE o.to_user_id = ? AND o.state = 'waiting' AND o.expires_at > ? AND f.status = 'active'
"""


def forget(conn: sqlite3.Connection, user_id: int) -> None:
    """The person leaves their household: nothing they sent or were sent stays (the caller commits)."""
    if table_exists(conn, "meal_offers"):
        conn.execute("DELETE FROM meal_offers WHERE from_user_id = ? OR to_user_id = ?", (int(user_id), int(user_id)))


def _open_or_404(conn: sqlite3.Connection, user_id: int, offer_id: int) -> sqlite3.Row:
    row = conn.execute(_OPEN + " AND o.id = ?", (user_id, clock.now_iso(), offer_id)).fetchone()
    if row is None:
        raise ApiProblem(404, GONE)
    return row


def _people(conn: sqlite3.Connection, user_id: int) -> tuple[int | None, dict[int, str]]:
    mine = membership(conn, user_id)
    if mine is None:
        return None, {}
    rows = conn.execute("""SELECT u.id, COALESCE(NULLIF(TRIM(u.display_name), ''), u.username) AS name
                           FROM household_members m JOIN users u ON u.id = m.user_id
                           WHERE m.household_id = ? AND u.id != ? AND u.status = 'active' ORDER BY name, u.id""",
                        (mine["household_id"], user_id)).fetchall()
    return int(mine["household_id"]), {int(r["id"]): r["name"] for r in rows}


def _entries(conn: sqlite3.Connection, user_id: int, body: OfferIn) -> list[sqlite3.Row]:
    """The person's own entries of that day and meal, in the order of the log. Never one that treated a low."""
    rows = [r for r in log_module.fetch_entries(conn, user_id, body.date, body.date) if r["meal"] == body.meal]
    if body.entries is not None:
        wanted: set[Any] = set(body.entries)
        found = [r for r in rows if int(r["id"]) in wanted]
    else:
        wanted = set(body.client_ids or [])
        found = [r for r in rows if r["client_id"] in wanted]
    if len(found) != len(wanted):
        raise ApiProblem(404, "A food in this meal was changed or removed. Look at the meal again.")
    return [r for r in found if r["purpose"] != log_module.HYPO_PURPOSE]


def _item(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    food = fetch_food(conn, row["food_id"])
    return {"entry": int(row["id"]), "client_id": row["client_id"], "food_id": int(row["food_id"]), "name": row["food_name"],
            "servings": float(row["servings"]), "grams": None if row["grams"] is None else float(row["grams"]),
            "serving_desc": food["serving_desc"] if food is not None else "1 serving", "status": row["status"],
            "group": row["group_id"], "group_name": row["group_name"], "nutrients": raw_nutrients(row)}


def _view(row: sqlite3.Row) -> dict[str, Any]:
    return {"id": int(row["id"]), "from_name": row["from_name"], "date": row["date"], "meal": row["meal"], "created_at": row["created_at"],
            "items": [{"name": i["name"], "servings": round(i["servings"], 3), "serving_desc": i["serving_desc"],
                       "grams": None if i["grams"] is None else round(i["grams"], 1), "status": i["status"],
                       "group_name": i["group_name"]} for i in json.loads(row["items_json"])]}


def _answer(conn: sqlite3.Connection, row: sqlite3.Row, state: str) -> None:
    kept = [{"entry": i["entry"]} for i in json.loads(row["items_json"])]  # enough to never offer the same food twice
    conn.execute("UPDATE meal_offers SET state = ?, items_json = ? WHERE id = ?", (state, json.dumps(kept), row["id"]))


# --------------------------------------------------------------------------- #
# Adding it to the person's own log
# --------------------------------------------------------------------------- #

_SAME = ("name", "brand", "serving_desc", "serving_g", "flags_json", "gtin", *NUTRIENT_KEYS)


def _own_food(conn: sqlite3.Connection, user_id: int, food_id: int) -> sqlite3.Row | None:
    """The food as the person may use it: a shared one as it is, the sender's own as the person's copy. None when it is gone."""
    row = fetch_user_food(conn, user_id, food_id) or fetch_food(conn, food_id)
    if row is None:
        return None
    if row["source"] != "custom":
        if fetch_user_food(conn, user_id, food_id) is None:
            link_food(conn, user_id, food_id)
        return row
    if row["owner_user_id"] == user_id:
        return row
    mine = conn.execute("SELECT * FROM foods WHERE owner_user_id = ? AND source = 'custom' AND hidden = 0 AND name = ?",
                        (user_id, row["name"])).fetchall()
    for food in mine:
        if all(food[k] == row[k] for k in _SAME if k != "gtin"):
            return food
    kept = Provenance.of_row(row)
    taken = kept.gtin is not None and conn.execute("SELECT 1 FROM foods WHERE owner_user_id = ? AND gtin = ? AND hidden = 0",
                                                   (user_id, kept.gtin)).fetchone() is not None
    new_id = insert_food(  # the kidney note is the sender's own words, so it stays with them
        conn, source="custom", owner_user_id=user_id, fdc_id=row["fdc_id"], name=row["name"], brand=row["brand"], category=row["category"],
        serving_desc=row["serving_desc"], serving_g=row["serving_g"], nutrients=raw_nutrients(row), flags=parse_flags(row["flags_json"]),
        # A scan of this barcode already finds a food the person made: it keeps finding theirs.
        provenance=Provenance(gtin=None if taken else kept.gtin, source_url=kept.source_url, source_license=kept.source_license,
                              retrieved_at=kept.retrieved_at, ingredients_text=kept.ingredients_text, additives=kept.additives))
    return fetch_food(conn, new_id)


def _took(conn: sqlite3.Connection, from_user: int, client_id: str | None) -> list[dict[str, Any]]:
    if client_id is None or not table_exists(conn, "pantry_takes"):
        return []
    row = conn.execute("SELECT changes_json FROM pantry_takes WHERE user_id = ? AND client_id = ?", (from_user, client_id)).fetchone()
    return json.loads(row["changes_json"]) if row is not None else []


def _add(conn: sqlite3.Connection, user_id: int, offer: sqlite3.Row, portion: float) -> tuple[int, int]:
    added = skipped = 0
    groups: dict[str, str] = {}
    for item in json.loads(offer["items_json"]):
        food = _own_food(conn, user_id, item["food_id"])
        if food is None:
            skipped += 1
            continue
        servings = item["servings"] * portion
        if not 0 < servings <= MAX_SERVINGS:
            raise ApiProblem(400, "That portion is too large for one of these foods.", field="portion")
        grams = None if item["grams"] is None else item["grams"] * portion
        # The sender's numbers for what they ate, not the food's numbers now.
        per_serving = {k: None if v is None else v / item["servings"] for k, v in item["nutrients"].items()}
        client_id = str(uuid.uuid4())
        log_module.insert_entry(
            conn, user_id=user_id, date=offer["date"], meal=offer["meal"], food={**dict(food), **per_serving, "name": item["name"]},  # type: ignore[arg-type]
            servings=servings, grams=grams, note=None, status=item["status"], purpose=None, client_id=client_id,
            group_id=groups.setdefault(item["group"], str(uuid.uuid4())) if item["group"] else None, group_name=item["group_name"])
        added += 1
        took = _took(conn, int(offer["from_user_id"]), item["client_id"])
        weight = grams if grams is not None else servings * float(food["serving_g"])
        if took and 0 < weight <= PANTRY_MAX_GRAMS:
            take_for_entry(conn, user_id, client_id, item["food_id"], weight, home_of_items(conn, user_id, [int(t["id"]) for t in took]),
                           int(took[0]["id"]) if len(took) == 1 else None, entry_food=int(food["id"]))
    return added, skipped


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #


@router.get("", response_model=SharedMeals)
def shared_meals(user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Who the person can send a meal to, the meals waiting for them, and what became of theirs."""
    _, people = _people(conn, user.id)
    now = clock.now_iso()
    sent = conn.execute("SELECT * FROM meal_offers WHERE from_user_id = ? AND expires_at > ? ORDER BY id DESC LIMIT 100", (user.id, now)).fetchall()
    return {"people": [{"user_id": i, "name": name} for i, name in people.items()],
            "offers": [_view(r) for r in conn.execute(_OPEN + " ORDER BY o.id", (user.id, now)).fetchall()],
            "sent": [{"user_id": int(r["to_user_id"]), "name": people[int(r["to_user_id"])], "date": r["date"], "meal": r["meal"],
                      "state": r["state"]} for r in sent if int(r["to_user_id"]) in people]}


@router.post("", response_model=OfferResult, status_code=201)
def offer_meal(body: OfferIn, request: Request, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Offer these foods of one meal to people in the household. A meal still waiting is replaced, and a food someone already added
    is not offered to them again."""
    request.app.state.auth.limits.take("meal_offers", user.id)
    begin_immediate(conn)
    household_id, people = _people(conn, user.id)
    if household_id is None or any(i not in people for i in body.to):
        raise ApiProblem(404, "That person is not in your household.")
    items = [_item(conn, r) for r in _entries(conn, user.id, body)]
    if not items:
        raise ApiProblem(400, NOTHING)
    moment = clock.now()
    now, until = clock.iso(moment), clock.iso(moment + timedelta(days=DAYS))
    conn.execute("DELETE FROM meal_offers WHERE expires_at <= ?", (now,))
    sent, already = [], []
    for person in dict.fromkeys(body.to):
        had: set[int] = set()
        for r in conn.execute("""SELECT items_json FROM meal_offers WHERE from_user_id = ? AND to_user_id = ? AND date = ? AND meal = ?
                                 AND state = 'added'""", (user.id, person, body.date, body.meal)):
            had.update(int(i["entry"]) for i in json.loads(r["items_json"]))
        new = [i for i in items if i["entry"] not in had]
        if not new:
            already.append(people[person])
            continue
        conn.execute("DELETE FROM meal_offers WHERE from_user_id = ? AND to_user_id = ? AND date = ? AND meal = ? AND state != 'added'",
                     (user.id, person, body.date, body.meal))
        waiting = conn.execute("SELECT COUNT(*) FROM meal_offers WHERE from_user_id = ? AND to_user_id = ? AND state = 'waiting'",
                               (user.id, person)).fetchone()[0]
        if waiting >= MAX_WAITING:
            raise ApiProblem(409, f"{people[person]} has many meals from you waiting. Ask them to answer those first.")
        conn.execute("""INSERT INTO meal_offers (household_id, from_user_id, to_user_id, date, meal, items_json, created_at, expires_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                     (household_id, user.id, person, body.date, body.meal, json.dumps(new), now, until))
        sent.append(people[person])
    conn.commit()
    return {"sent": sent, "already": already}


@router.get("/{offer_id}/fit", response_model=Fit)
def offer_fit(offer_id: OfferId, request: Request, user: CurrentUser,
              portion: Annotated[float, Query(ge=MIN_PORTION, le=MAX_PORTION, allow_inf_nan=False)] = 1.0,
              conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """The person's own day with this portion, against their own targets. It writes nothing."""
    offer = _open_or_404(conn, user.id, offer_id)
    profile = get_profile(conn, user.id)
    targets = activity.day_targets(conn, user.id, offer["date"], profile)[0]
    rows = log_module.fetch_entries(conn, user.id, offer["date"], offer["date"])
    added = [{"status": "planned", "meal": offer["meal"], "purpose": None, **scale_nutrients(i["nutrients"], portion)}
             for i in json.loads(offer["items_json"])]
    totals: dict[str, float] = empty_totals()
    unknown: dict[str, int] = {}
    for values in added:
        add_totals(totals, values)
        count_unknown(unknown, values)
    figures = log_module.day_figures([*rows, *added], {**profile, "targets": targets}, log_module.carb_tolerance_for(conn, request, user.id))
    return {"totals": round_nutrients(totals), "unknown": unknown, "day_status": figures["projected_status"]}


@router.post("/{offer_id}/add", response_model=Added, status_code=201)
def add_offer(offer_id: OfferId, body: AddIn, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """Put this portion of the meal in the person's own log, once."""
    begin_immediate(conn)
    offer = _open_or_404(conn, user.id, offer_id)
    added, skipped = _add(conn, user.id, offer, body.portion)
    _answer(conn, offer, "added" if added else "declined")
    conn.commit()
    return {"date": offer["date"], "meal": offer["meal"], "added": added, "skipped": skipped}


@router.post("/{offer_id}/decline", status_code=204, response_class=Response)
def decline_offer(offer_id: OfferId, user: CurrentUser, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    begin_immediate(conn)
    _answer(conn, _open_or_404(conn, user.id, offer_id), "declined")
    conn.commit()
    return Response(status_code=204)
