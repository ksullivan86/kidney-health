"""Wire schemas (sent to the model as a hint) and the Pydantic models that judge the answers
(note 04 R8 and §9 A2; note 03 R8, R9). Pure.

The wire schemas use only keywords in OpenAI's strict subset (F5): ``type``, ``enum``, ``required``,
``additionalProperties: false``, ``minItems``/``maxItems`` and integer ``minimum``/``maximum``; the
root is an object and every property is required. They are a hint: backends differ in what they
enforce, so every answer is checked again here with ``extra="forbid"`` models and bounds, and then
by the rules (:mod:`app.ai.guard`).

**No free text reaches a patient from the meal features (§9 A2).** An idea carries a ``theme`` and
``reason_codes`` from fixed enums; the server writes the sentence a person reads. Candidate food ids,
refs, handbook slugs and meal slots are enums built per request, so a constrained backend cannot
name anything outside the server's list (F5). The photo and describe-a-meal features must return
food names and copied label text; those strings are cleaned, capped and filtered by the guard.
"""
from __future__ import annotations

from typing import Annotated, Any, Literal, Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from ..nutrients import NUTRIENT_KEYS
from ..units import ANALYTE_KEYS as LAB_ANALYTES  # the app's own lab test codes (the only ones a lab report row may name)

THEMES: tuple[str, ...] = ("light", "hearty", "familiar", "new_idea")
REASON_CODES: tuple[str, ...] = (
    "low_potassium", "low_phosphorus", "low_sodium", "fits_carb_goal", "adds_protein", "adds_missing_group", "you_eat_often",
    "you_like",  # note 09 §4.7: true only for a candidate with the "liked" bit (a food the person marked Like)
)
MEAL_SLOTS: tuple[str, ...] = ("breakfast", "lunch", "dinner", "snack")
UNITS: tuple[str, ...] = ("serving", "g", "ml", "cup", "tbsp", "tsp", "slice", "piece", "oz", "fl_oz", "none")
LABEL_NUTRIENTS: tuple[str, ...] = tuple(k for k in NUTRIENT_KEYS if k != "fluid_ml")  # the 11 printed on a label
PERCENT_DV_KEYS: tuple[str, ...] = ("sodium", "potassium", "phosphorus", "calcium")

MAX_IDEAS = 3
MAX_ITEMS = 5
MAX_RERANK = 12
MAX_SWAP_PICKS = 3
MAX_PARSE_ITEMS = 8
MAX_PLATE_ITEMS = 8
MAX_PANTRY_ITEMS = 20  # a photo of one shelf (design note 41 §8)
MAX_RECEIPT_LINES = 60  # the food lines of one receipt or order (design note 53 step 4)
MAX_PHOTO_RECIPE_LINES = 60  # the ingredient lines copied from one recipe photo (app/recipe_import/parse.py MAX_LINES)
MAX_FILL_LINES = 40  # ingredient lines of one recipe the app was not sure of (POST /api/ai/recipe-lines)
MAX_FILL_GRAMS = 10_000  # the most one line of a recipe may weigh
MAX_PHOTO_RECIPE_STEPS = 30  # its steps, before the app splits and cuts them to the saved-meal limit
MAX_PHOTO_RECIPE_STEP_CHARS = 1500
MAX_LAB_ROWS = 60  # result lines read from one report photo
LAB_OTHER = "other"  # a result line that is not one of the app's lab tests (counted and dropped by the app)
MAX_LAB_TEXT = 120  # a copied test name, unit or date (longer text fails the answer; a longer-but-wrong name is dropped by the app)
MAX_NAME_CHARS = 80
MAX_TEXT_CHARS = 300
MAX_HANDBOOK = 2
MAX_CHAT_ANSWER = 6000  # the Ask chat's model text before the app cuts it to its own limit (app/ai/chat.py)
MAX_TOOL_NAME = 64

Status = Literal["ok", "refused"]
Refusal = Literal["none", "outside_scope", "no_fit"]


def _str() -> dict[str, Any]:
    return {"type": "string"}


def _nullable(kind: str) -> dict[str, Any]:
    return {"type": [kind, "null"]}


def _enum_or_empty(values: Sequence[Any], kind: str) -> dict[str, Any]:
    return {"type": kind, "enum": list(values)} if values else {"type": kind}


def _array(items: Mapping[str, Any], *, lo: int = 0, hi: int) -> dict[str, Any]:
    return {"type": "array", "minItems": lo, "maxItems": hi, "items": dict(items)}


def _object(properties: Mapping[str, Any]) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "required": list(properties), "properties": dict(properties)}


def _handbook(slugs: Sequence[str]) -> dict[str, Any]:
    if not slugs:
        return {"type": "array", "maxItems": 0, "items": {"type": "string"}}
    return _array({"type": "string", "enum": list(slugs)}, hi=MAX_HANDBOOK)


def _reasons() -> dict[str, Any]:
    return _array({"type": "string", "enum": list(REASON_CODES)}, lo=1, hi=3)


def _head(extra: Mapping[str, Any]) -> dict[str, Any]:
    # The answer (ideas, order, picks) comes first and the status and refusal last. A model that writes the keys in schema order, as
    # constrained decoding does, then works out its ideas before it decides whether "nothing fits"; with the refusal first, small
    # models often took that exit at once (an empty answer in about 24 tokens).
    return _object({
        **extra,
        "status": {"type": "string", "enum": ["ok", "refused"]},
        "refusal": {"type": "string", "enum": ["none", "outside_scope", "no_fit"]},
    })


# --------------------------------------------------------------------------- #
# Wire schemas (dict builders)
# --------------------------------------------------------------------------- #


def ideas_schema(candidate_ids: Sequence[int], slugs: Sequence[str]) -> dict[str, Any]:
    """``next_meal`` mode ``ideas`` (R8 with §9 A2: ``theme`` and ``reason_codes`` instead of title and why)."""
    item = _object({
        "food_id": {"type": "integer", "enum": list(candidate_ids)} if candidate_ids else {"type": "integer"},
        "quarters": {"type": "integer", "minimum": 1, "maximum": 12},
    })
    idea = _object({
        "theme": {"type": "string", "enum": list(THEMES)},
        "items": _array(item, lo=1, hi=MAX_ITEMS),
        "reason_codes": _reasons(),
        "handbook": _handbook(slugs),
    })
    return _head({"ideas": _array(idea, hi=MAX_IDEAS)})


def rerank_schema(refs: Sequence[str]) -> dict[str, Any]:
    entry = _object({"ref": _enum_or_empty(refs, "string"), "reason_codes": _reasons()})
    return _head({"order": _array(entry, hi=MAX_RERANK)})


def swap_schema(refs: Sequence[str]) -> dict[str, Any]:
    entry = _object({"ref": _enum_or_empty(refs, "string"), "reason_codes": _reasons()})
    return _head({"pick": _array(entry, hi=MAX_SWAP_PICKS)})


def plan_schema(slots: Sequence[str], max_index: int) -> dict[str, Any]:
    entry = _object({
        "meal": _enum_or_empty(slots, "string"),
        "index": {"type": "integer", "minimum": 0, "maximum": max(0, max_index)},
        "reason_codes": _reasons(),
    })
    return _head({"picks": _array(entry, hi=len(MEAL_SLOTS))})


def nutrition_schema() -> dict[str, Any]:
    """The AI's own estimate for the whole portion (owner, 2026-12-24): used only for a dish that is in no food list, such as a
    restaurant meal, and always marked "AI estimate"."""
    return _object({k: _nullable("number") for k in LABEL_NUTRIENTS})


def parse_meal_schema() -> dict[str, Any]:
    item = _object({
        "text": _str(),
        "search": _str(),
        "amount": _nullable("number"),
        "unit": {"type": "string", "enum": list(UNITS)},
        "grams_estimate": _nullable("number"),
        "nutrition": nutrition_schema(),
    })
    return _object({"items": _array(item, hi=MAX_PARSE_ITEMS), "status": {"type": "string", "enum": ["ok", "refused"]}})


def read_label_schema() -> dict[str, Any]:
    """Note 03 R8 merged with note 04 R8: printed values only, ``null`` when not printed."""
    return _object({
        "status": {"type": "string", "enum": ["ok", "not_a_label", "unreadable"]},
        "product_name": _nullable("string"),
        "serving_text": _nullable("string"),
        "serving_g": _nullable("number"),
        "basis": {"type": "string", "enum": ["per_serving", "per_100g", "per_100ml"]},
        "per_serving": _object({k: _nullable("number") for k in LABEL_NUTRIENTS}),
        "salt_g": _nullable("number"),
        "percent_dv": _object({k: _nullable("number") for k in PERCENT_DV_KEYS}),
        "ingredients_text": _nullable("string"),
        "label_style": {"type": "string", "enum": ["us_nutrition_facts", "eu_nutrition_declaration", "other"]},
    })


def read_front_schema() -> dict[str, Any]:
    """The front of a pack (design note 45): what the product is called and how much is in the pack, as printed. No nutrients:
    those come from the nutrition label, read by :func:`read_label_schema`."""
    return _object({
        "status": {"type": "string", "enum": ["ok", "not_a_pack", "unreadable"]},
        "product_name": _nullable("string"),
        "brand": _nullable("string"),
        "net_text": _nullable("string"),
        "net_amount": _nullable("number"),
        "net_unit": {"type": "string", "enum": ["g", "kg", "oz", "lb", "ml", "l", "fl_oz", "none"]},
        "count": _nullable("integer"),
    })


def plate_schema() -> dict[str, Any]:
    """Note 03 R9 (names and a gram estimate) with note 04's ``search`` term, and the nutrition estimate of :func:`nutrition_schema`."""
    item = _object({
        "name": _str(),
        "search": _str(),
        "grams_estimate": _nullable("number"),
        "nutrition": nutrition_schema(),
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
    })
    return _object({"status": {"type": "string", "enum": ["ok", "no_food", "unsure"]}, "items": _array(item, hi=MAX_PLATE_ITEMS)})


def pantry_photo_schema() -> dict[str, Any]:
    """A photo of a shelf, fridge or freezer (design note 41 §8): the foods and drinks seen, with a short search name, how many
    packs are seen, whether one is open, and the net weight or volume printed on one pack. Never nutrients or anything about
    medicines."""
    item = _object({
        "name": _str(),
        "search": _str(),
        "count": {"type": "integer"},
        "opened": {"type": "boolean"},
        "net_amount": _nullable("number"),
        "net_unit": {"type": "string", "enum": ["g", "kg", "oz", "lb", "ml", "l", "fl_oz", "none"]},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
    })
    return _object({"status": {"type": "string", "enum": ["ok", "no_food", "unsure"]}, "items": _array(item, hi=MAX_PANTRY_ITEMS)})


def recipe_photo_schema() -> dict[str, Any]:
    """A photo of a recipe: its name, how many servings it makes, and each ingredient line and step as printed."""
    return _object({"status": {"type": "string", "enum": ["ok", "not_recipe", "unsure"]}, "name": _nullable("string"),
                    "servings": _nullable("number"), "ingredients": _array(_str(), hi=MAX_PHOTO_RECIPE_LINES),
                    "steps": _array(_str(), hi=MAX_PHOTO_RECIPE_STEPS)})


def recipe_lines_schema(count: int) -> dict[str, Any]:
    """The ingredient lines the app was not sure of: for each one the food's plain name, the closest common food, and the grams
    eaten. Never nutrients: the numbers come from the app's own food list."""
    line = _object({"n": {"type": "integer", "minimum": 1, "maximum": count}, "food": _nullable("string"), "closest": _nullable("string"),
                    "grams": _nullable("number")})
    return _object({"status": {"type": "string", "enum": ["ok", "unsure"]}, "lines": _array(line, hi=count)})


MAX_MENU_DISHES = 12  # the dishes copied from one menu photo, for the person to pick the one they ate


def menu_photo_schema() -> dict[str, Any]:
    """A photo of a menu with a meal photo (owner, 2026-12-20): each dish's name and its description as printed. A menu shows
    many dishes, so the person picks theirs (owner, 2026-12-20: "how will it know what menu item")."""
    dish = _object({"dish": _str(), "description": _nullable("string")})
    return _object({"status": {"type": "string", "enum": ["ok", "not_menu", "unsure"]}, "dishes": _array(dish, hi=MAX_MENU_DISHES)})


def receipt_schema() -> dict[str, Any]:
    """A shop receipt, an order email or an invoice (design note 53 step 4): the store, the day, and each food line as printed,
    with a short search name, the amount when it is printed and the line's price. Never a card number, a name or an address."""
    line = _object({
        "name": _str(),
        "search": _str(),
        "amount": _nullable("number"),
        "unit": {"type": ["string", "null"], "enum": ["g", "kg", "lb", "oz", "ml", "l", "pcs", None]},
        "price": {"type": "number"},
    })
    return _object({"status": {"type": "string", "enum": ["ok", "not_receipt", "unsure"]}, "store": _nullable("string"),
                    "date": _nullable("string"), "lines": _array(line, hi=MAX_RECEIPT_LINES)})


def lab_report_schema() -> dict[str, Any]:
    """A photo of a lab report: the printed result lines, copied (never read as good or bad). ``analyte`` is one of the app's own
    lab test codes (``app/units.py``) or ``other`` for any further line; the app drops everything else. ``value`` is the printed
    number, ``unit`` the printed unit, ``taken_on`` the printed date (null when none is printed)."""
    row = _object({
        "analyte": {"type": "string", "enum": [*LAB_ANALYTES, LAB_OTHER]},
        "value": {"type": "number"},
        "unit": _str(),
        "taken_on": _nullable("string"),
    })
    return _object({
        "status": {"type": "string", "enum": ["ok", "not_a_lab_report", "unreadable"]},
        "rows": _array(row, hi=MAX_LAB_ROWS),
    })


# AI recipes (note 16 §8.4). The model gives foods by id and pot amounts in quarter servings; never a nutrient, a unit, a title or a
# count of servings. The answer models below are one step looser than the wire schema, so the guard can drop the extra with a reason.
RECIPE_DISHES: tuple[str, ...] = ("soup", "stew", "bowl", "stir_fry", "bake", "salad", "sandwich", "pasta", "rice_dish", "egg_dish",
                                  "porridge", "snack", "drink")
RECIPE_MAKES: tuple[int, ...] = (1, 2, 4, 6)
MAX_RECIPES = 2
MIN_RECIPE_ITEMS = 2
MAX_RECIPE_ITEMS = 12
MAX_RECIPE_QUARTERS = 160  # a pot amount: 40 servings of one food
MAX_RECIPE_STEPS = 8


def recipes_schema(candidate_ids: Sequence[int], *, steps: bool, max_recipes: int = MAX_RECIPES) -> dict[str, Any]:
    """``recipes`` (note 16 §8.4). With ``steps`` False (the admin switch ``ai.recipe_steps`` is off) a step list must be empty."""
    item = _object({
        "food_id": {"type": "integer", "enum": list(candidate_ids)} if candidate_ids else {"type": "integer"},
        "quarters": {"type": "integer", "minimum": 1, "maximum": MAX_RECIPE_QUARTERS},
    })
    recipe = _object({
        "dish": {"type": "string", "enum": list(RECIPE_DISHES)},
        "theme": {"type": "string", "enum": list(THEMES)},
        "ingredients": _array(item, lo=MIN_RECIPE_ITEMS, hi=MAX_RECIPE_ITEMS),
        "steps": _array(_str(), hi=MAX_RECIPE_STEPS if steps else 0),
        "reason_codes": _reasons(),
    })
    return _head({"recipes": _array(recipe, hi=max_recipes)})


def chat_step_schema(tool_names: Sequence[str]) -> dict[str, Any]:
    """The Ask chat's step protocol, as the system prompt describes it: exactly one of a tool call or an answer.

    A description for the model, not a strict ``response_format``: free-form tool arguments cannot be written in
    OpenAI's strict subset, so the chat asks providers for plain JSON mode and checks the reply with
    :class:`ChatStep` (an unknown tool name is told to the model, not a schema failure)."""
    call = _object({"tool": {"type": "string", "enum": list(tool_names)}, "arguments": {"type": "object"}})
    return {"oneOf": [_object({"call": call}), _object({"answer": _str()})]}


# --------------------------------------------------------------------------- #
# Answer models (V2: types, enums and counts; text policy is per field, in the guard)
# --------------------------------------------------------------------------- #

_FORBID = ConfigDict(extra="forbid", strict=False)
Quarter = Annotated[int, Field(ge=1, le=12, strict=True)]
FoodId = Annotated[int, Field(ge=1, le=2**63 - 1, strict=True)]
Code = Literal["low_potassium", "low_phosphorus", "low_sodium", "fits_carb_goal", "adds_protein", "adds_missing_group", "you_eat_often",
               "you_like"]
ShortText = Annotated[str, StringConstraints(max_length=MAX_TEXT_CHARS)]
Number = Annotated[float, Field(ge=0, le=1_000_000, allow_inf_nan=False)]


class IdeaItem(BaseModel):
    model_config = _FORBID
    food_id: FoodId
    quarters: Quarter


class Idea(BaseModel):
    model_config = _FORBID
    theme: Literal["light", "hearty", "familiar", "new_idea"]
    items: Annotated[list[IdeaItem], Field(min_length=1, max_length=MAX_ITEMS)]
    reason_codes: Annotated[list[Code], Field(min_length=1, max_length=3)]
    handbook: Annotated[list[str], Field(max_length=MAX_HANDBOOK)] = []


class IdeasAnswer(BaseModel):
    """V2 counts are one more than the schema allows so the guard can drop the extra with a reason (V3)."""

    model_config = _FORBID
    status: Status
    refusal: Refusal
    ideas: Annotated[list[dict[str, Any]], Field(max_length=10)]


class RefPick(BaseModel):
    model_config = _FORBID
    ref: Annotated[str, StringConstraints(max_length=8)]
    reason_codes: Annotated[list[Code], Field(min_length=1, max_length=3)]


class RerankAnswer(BaseModel):
    model_config = _FORBID
    status: Status
    refusal: Refusal
    order: Annotated[list[RefPick], Field(max_length=40)]


class SwapAnswer(BaseModel):
    model_config = _FORBID
    status: Status
    refusal: Refusal
    pick: Annotated[list[RefPick], Field(max_length=15)]


class PlanPick(BaseModel):
    model_config = _FORBID
    meal: Literal["breakfast", "lunch", "dinner", "snack"]
    index: Annotated[int, Field(ge=0, le=20, strict=True)]
    reason_codes: Annotated[list[Code], Field(min_length=1, max_length=3)]


class PlanAnswer(BaseModel):
    model_config = _FORBID
    status: Status
    refusal: Refusal
    picks: Annotated[list[PlanPick], Field(max_length=4)]


class NutritionEstimate(BaseModel):
    """A value the model left out is unknown, never zero."""
    model_config = ConfigDict(extra="ignore", strict=False)  # one extra nutrient must not lose the whole photo
    calories_kcal: Number | None = None
    protein_g: Number | None = None
    fat_g: Number | None = None
    sat_fat_g: Number | None = None
    carbs_g: Number | None = None
    fiber_g: Number | None = None
    sugar_g: Number | None = None
    sodium_mg: Number | None = None
    potassium_mg: Number | None = None
    phosphorus_mg: Number | None = None
    calcium_mg: Number | None = None


class ParsedItem(BaseModel):
    model_config = _FORBID
    text: ShortText
    search: ShortText
    amount: Number | None
    unit: Literal["serving", "g", "ml", "cup", "tbsp", "tsp", "slice", "piece", "oz", "fl_oz", "none"]
    grams_estimate: Annotated[float, Field(ge=0, le=5000, allow_inf_nan=False)] | None = None
    nutrition: NutritionEstimate | None = None


class ParseMealAnswer(BaseModel):
    model_config = _FORBID
    status: Status
    items: Annotated[list[ParsedItem], Field(max_length=MAX_PARSE_ITEMS)]


class LabelPerServing(BaseModel):
    model_config = _FORBID
    calories_kcal: Number | None
    protein_g: Number | None
    fat_g: Number | None
    sat_fat_g: Number | None
    carbs_g: Number | None
    fiber_g: Number | None
    sugar_g: Number | None
    sodium_mg: Number | None
    potassium_mg: Number | None
    phosphorus_mg: Number | None
    calcium_mg: Number | None


class LabelPercentDv(BaseModel):
    model_config = _FORBID
    sodium: Annotated[float, Field(ge=0, le=1000, allow_inf_nan=False)] | None
    potassium: Annotated[float, Field(ge=0, le=1000, allow_inf_nan=False)] | None
    phosphorus: Annotated[float, Field(ge=0, le=1000, allow_inf_nan=False)] | None
    calcium: Annotated[float, Field(ge=0, le=1000, allow_inf_nan=False)] | None


class LabelAnswer(BaseModel):
    model_config = _FORBID
    status: Literal["ok", "not_a_label", "unreadable"]
    product_name: Annotated[str, StringConstraints(max_length=400)] | None
    serving_text: Annotated[str, StringConstraints(max_length=200)] | None
    serving_g: Annotated[float, Field(gt=0, le=100_000, allow_inf_nan=False)] | None
    basis: Literal["per_serving", "per_100g", "per_100ml"]
    per_serving: LabelPerServing
    salt_g: Number | None
    percent_dv: LabelPercentDv
    ingredients_text: Annotated[str, StringConstraints(max_length=8000)] | None
    label_style: Literal["us_nutrition_facts", "eu_nutrition_declaration", "other"]


class FrontAnswer(BaseModel):
    model_config = _FORBID
    status: Literal["ok", "not_a_pack", "unreadable"]
    product_name: Annotated[str, StringConstraints(max_length=400)] | None
    brand: Annotated[str, StringConstraints(max_length=400)] | None
    net_text: Annotated[str, StringConstraints(max_length=200)] | None
    net_amount: Annotated[float, Field(gt=0, le=100_000, allow_inf_nan=False)] | None
    net_unit: Literal["g", "kg", "oz", "lb", "ml", "l", "fl_oz", "none"]
    count: Annotated[int, Field(ge=1, le=1000)] | None


class PlateItem(BaseModel):
    model_config = _FORBID
    name: ShortText
    search: ShortText
    grams_estimate: Annotated[float, Field(ge=0, le=5000, allow_inf_nan=False)] | None
    nutrition: NutritionEstimate | None = None
    confidence: Literal["low", "medium", "high"]


class PlateAnswer(BaseModel):
    model_config = _FORBID
    status: Literal["ok", "no_food", "unsure"]
    items: Annotated[list[PlateItem], Field(max_length=MAX_PLATE_ITEMS)]


class PantryPhotoItem(BaseModel):
    model_config = _FORBID
    name: ShortText
    search: ShortText
    count: Annotated[int, Field(ge=0, le=99)]
    opened: bool
    net_amount: Annotated[float, Field(ge=0, le=100_000, allow_inf_nan=False)] | None = None  # 0 is read as "not printed"
    net_unit: Literal["g", "kg", "oz", "lb", "ml", "l", "fl_oz", "none"] = "none"
    confidence: Literal["low", "medium", "high"]


class PantryPhotoAnswer(BaseModel):
    model_config = _FORBID
    status: Literal["ok", "no_food", "unsure"]
    items: Annotated[list[PantryPhotoItem], Field(max_length=MAX_PANTRY_ITEMS)]


class ReceiptLine(BaseModel):
    model_config = _FORBID
    name: ShortText
    search: ShortText
    amount: Annotated[float, Field(gt=0, le=1_000_000, allow_inf_nan=False)] | None = None
    unit: Literal["g", "kg", "lb", "oz", "ml", "l", "pcs"] | None = None
    price: Annotated[float, Field(ge=-1_000_000, le=1_000_000, allow_inf_nan=False)]


class ReceiptAnswer(BaseModel):
    model_config = _FORBID
    status: Literal["ok", "not_receipt", "unsure"]
    store: ShortText | None = None
    date: ShortText | None = None
    lines: Annotated[list[ReceiptLine], Field(max_length=MAX_RECEIPT_LINES)]


class MenuDish(BaseModel):
    model_config = _FORBID
    dish: ShortText
    description: Annotated[str, StringConstraints(max_length=MAX_PHOTO_RECIPE_STEP_CHARS)] | None = None


class MenuPhotoAnswer(BaseModel):
    """A menu item copied from a photo or a screenshot of a menu (2026-12-20): only the words, which go into the meal photo's
    note for the person to check."""

    model_config = _FORBID
    status: Literal["ok", "not_menu", "unsure"]
    dishes: Annotated[list[MenuDish], Field(max_length=MAX_MENU_DISHES)] = []


class RecipePhotoAnswer(BaseModel):
    """A recipe copied from a photo of a cookbook page or a recipe card (2026-12-19): the words as printed, which the app then
    reads like pasted ingredients (app/recipe_import)."""

    model_config = _FORBID
    status: Literal["ok", "not_recipe", "unsure"]
    name: ShortText | None = None
    servings: Annotated[float, Field(gt=0, le=1000, allow_inf_nan=False)] | None = None
    ingredients: Annotated[list[ShortText], Field(max_length=MAX_PHOTO_RECIPE_LINES)]
    steps: Annotated[list[Annotated[str, StringConstraints(max_length=MAX_PHOTO_RECIPE_STEP_CHARS)]], Field(max_length=MAX_PHOTO_RECIPE_STEPS)]


class RecipeLineFill(BaseModel):
    """One line the AI read. ``n`` and ``grams`` carry no bounds: the judge drops a bad one and keeps the others."""

    model_config = _FORBID
    n: int
    food: ShortText | None = None
    closest: ShortText | None = None
    grams: Annotated[float, Field(allow_inf_nan=False)] | None = None


class RecipeLinesAnswer(BaseModel):
    """The food and the weight of recipe lines the app was not sure of (owner, 2026-12-26)."""

    model_config = _FORBID
    status: Literal["ok", "unsure"]
    lines: Annotated[list[RecipeLineFill], Field(max_length=MAX_FILL_LINES)]


class LabReportRow(BaseModel):
    """One printed result line. ``analyte`` is any short string here (the wire schema hints at the app's codes, but a backend
    that does not enforce it must not fail the whole answer): the app drops a code it does not know and counts it. ``value``
    carries no bound for the same reason: the range check is the one ``POST /api/labs`` makes (``app.models.LabCreate``)."""

    model_config = _FORBID
    analyte: Annotated[str, StringConstraints(max_length=MAX_LAB_TEXT)]
    value: Annotated[float, Field(allow_inf_nan=False)]
    unit: Annotated[str, StringConstraints(max_length=MAX_LAB_TEXT)]
    taken_on: Annotated[str, StringConstraints(max_length=MAX_LAB_TEXT)] | None

    @field_validator("value", mode="before")
    @classmethod
    def _a_number_not_a_flag(cls, v: Any) -> Any:
        if isinstance(v, bool):  # true would otherwise read as 1.0, a plausible albumin
            raise ValueError("value must be a number")
        return v


class LabReportAnswer(BaseModel):
    model_config = _FORBID
    status: Literal["ok", "not_a_lab_report", "unreadable"]
    rows: Annotated[list[LabReportRow], Field(max_length=MAX_LAB_ROWS)]


class RecipesAnswer(BaseModel):
    """V2 for AI recipes: the recipes are checked one by one in the guard (:func:`app.ai.recipes.judge_recipes`), so a bad one is
    dropped with a reason instead of failing the whole answer."""

    model_config = _FORBID
    status: Status
    refusal: Refusal
    recipes: Annotated[list[dict[str, Any]], Field(max_length=10)]


class ChatCall(BaseModel):
    model_config = _FORBID
    tool: Annotated[str, StringConstraints(min_length=1, max_length=MAX_TOOL_NAME)]
    arguments: dict[str, Any] = Field(default_factory=dict)


class ChatStep(BaseModel):
    """One reply of the Ask chat's model: exactly one of ``call`` and ``answer`` (null counts as absent)."""

    model_config = _FORBID
    call: ChatCall | None = None
    answer: Annotated[str, StringConstraints(max_length=MAX_CHAT_ANSWER)] | None = None

    @model_validator(mode="after")
    def exactly_one(self) -> "ChatStep":
        if (self.call is None) == (self.answer is None):
            raise ValueError("reply with exactly one of call and answer")
        if self.answer is not None and not self.answer.strip():
            raise ValueError("answer is empty")
        return self


def model_validator_for(model: type[BaseModel]):
    """A validator for :meth:`app.ai.client.ChatClient.complete_json`."""

    def validate(data: Any) -> BaseModel:
        return model.model_validate(data)

    return validate

