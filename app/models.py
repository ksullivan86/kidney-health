"""Pydantic v2 request/response models (shapes from ARCHITECTURE.md)."""
from __future__ import annotations

import math
import re
from datetime import date as _date
from datetime import datetime as _datetime
from datetime import timedelta as _timedelta
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from fastapi import Path
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_serializer, model_validator

from .nutrients import ABOUT_TOLERANCE_MAX_PCT, FLAGS, NUTRIENT_KEYS, TARGET_KEYS
from .periods import normalise_dialysis_days

# Ceilings for numeric request fields. Pydantic floats accept the JSON literals Infinity/NaN
# and 1e308 unless told otherwise; an infinite snapshot made every day/range/summary read 500.
MAX_SERVINGS = 1000.0  # servings of one food in one entry (or one saved-meal item)
MIN_SERVING_G = 0.1  # a serving lighter than this makes grams / serving_g explode
MAX_SERVING_G = 100_000.0  # 100 kg
MAX_GRAMS = 100_000.0  # weight entered for one entry
MAX_SCALE = 100.0  # saved-meal apply scale
MAX_NUTRIENT_VALUE = 1_000_000.0  # per serving (1 kg of a mineral, 1e6 kcal) or per target
MAX_SQLITE_INT = 2**63 - 1  # larger ids make the sqlite3 binding raise OverflowError
# A row id in a URL path: a larger number is a 422, never a 500 from the sqlite3 binding.
RowId = Annotated[int, Path(ge=1, le=MAX_SQLITE_INT)]

Meal = Literal["breakfast", "lunch", "dinner", "snack"]
CkdStage = Literal["1", "2", "3a", "3b", "4", "5"]
# The profile can also say "none": no kidney disease (note 46).
ProfileStage = Literal["none", "1", "2", "3a", "3b", "4", "5"]
Dialysis = Literal["none", "hemodialysis", "peritoneal"]
Diabetes = Literal["none", "type1", "type2"]
Level = Literal["medium", "high"]
Rating = Literal["green", "yellow", "red"]
StatusLevel = Literal["ok", "caution", "over"]
EntryStatus = Literal["eaten", "planned"]  # v0.2
WeekStart = Literal["monday", "sunday"]  # v0.2
CopyInclude = Literal["all", "eaten", "planned"]  # v0.2
Assessment = Literal["daily", "weekly_average"]  # v0.2
# v0.3 personalised targets (note 05 §4.2, §4.6); the pure modules keep the same tuples.
Sex = Literal["female", "male", "unspecified"]
Activity = Literal["inactive", "low_active", "active", "very_active"]
Analyte = Literal["potassium", "phosphate", "albumin", "bicarbonate", "uacr", "creatinine", "cystatin_c", "egfr", "a1c"]

# v0.3 guidance and offline outbox (note 06 §4.11, note 02 R5). ``purpose`` in a request: "hypo" (the
# entry treats a low) or "none" (it does not); left out, a food flagged ``hypo_treatment`` defaults to
# "hypo". ``Entry.purpose`` is "hypo" or null.
PurposeIn = Literal["hypo", "none"]
EntryPurpose = Literal["hypo"]
GROUP_NAME_MAX = 80  # log_entries.group_name (schema step 50, design note 49)
MAX_LOG_BATCH = 40  # POST /api/log/batch items (note 06 §4.10)
_CLIENT_ID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

# int | float keeps integers (mg, mL) as integers in JSON instead of coercing to 422.0.
Number = int | float

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FLAG_RE = re.compile(r"^[a-z0-9_]{1,40}$")


def validate_client_id(value: str | None) -> str | None:
    """An offline-outbox id: a UUID in its 36-character text form (note 02 R5), stored lower-case."""
    if value is None:
        return None
    if not isinstance(value, str) or not _CLIENT_ID_RE.match(value):
        raise ValueError("must be a UUID such as 0f8fad5b-d9cb-469f-a165-70867728950e")
    return value.lower()


def validate_date(value: str) -> str:
    """Accept only ``YYYY-MM-DD`` that is a real calendar date."""
    if not isinstance(value, str) or not _DATE_RE.match(value):
        raise ValueError("date must be formatted YYYY-MM-DD")
    try:
        _date.fromisoformat(value)
    except ValueError as exc:  # e.g. 2026-02-30
        raise ValueError("date is not a valid calendar date") from exc
    return value


# A date or month "today" may be one day ahead of the server's date (the client's time zone).
FUTURE_TOLERANCE = _timedelta(days=1)
MAX_AGE_YEARS = 120  # note 05 §4.2: birth year within the last 120 years
_BIRTH_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _latest_allowed_date() -> _date:
    return _datetime.now().date() + FUTURE_TOLERANCE


def validate_past_date(value: str) -> str:
    """``YYYY-MM-DD``, a real date, not in the future (one day of time-zone slack) and not before 1900.

    Messages leave out the field name: the validation handler prefixes it (``taken_on: …``).
    """
    validate_date(value)
    day = _date.fromisoformat(value)
    if day > _latest_allowed_date():
        raise ValueError("must not be in the future")
    if day.year < 1900:
        raise ValueError("must be 1900 or later")
    return value


def validate_birth_month(value: str) -> str:
    """``YYYY-MM`` (note 05 §4.2): month 01–12, not in the future, at most 120 years ago."""
    if not isinstance(value, str) or not _BIRTH_MONTH_RE.match(value):
        raise ValueError("must be a year and month formatted YYYY-MM (for example 1971-03)")
    latest = _latest_allowed_date()
    if value > latest.isoformat()[:7]:
        raise ValueError("must not be in the future")
    if int(value[:4]) < latest.year - MAX_AGE_YEARS:
        raise ValueError(f"must be within the last {MAX_AGE_YEARS} years")
    return value


def validate_nutrients(values: dict[str, Any] | None) -> dict[str, float | None]:
    """Keys must be registry keys; values non-negative numbers or null."""
    if values is None:
        return {}
    unknown = sorted(set(values) - set(NUTRIENT_KEYS))
    if unknown:
        raise ValueError(f"unknown nutrient key(s): {', '.join(unknown)}")
    out: dict[str, float | None] = {}
    for key, v in values.items():
        if v is None or v == "":
            out[key] = None
            continue
        if isinstance(v, bool):
            raise ValueError(f"{key} must be a number")
        try:
            num = float(v)
        except OverflowError:  # a whole number of hundreds of digits: read as the browser reads it, refused below
            num = math.inf
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{key} must be a number") from exc
        if not math.isfinite(num) or num < 0:  # NaN, +/-Infinity or negative
            raise ValueError(f"{key} must be a non-negative number")
        if num > MAX_NUTRIENT_VALUE:
            raise ValueError(f"{key} must be at most {MAX_NUTRIENT_VALUE:g}")
        out[key] = num
    return out


MAX_INGREDIENTS_CHARS = 4000  # note 03 R3: an ingredient list is capped at 4,000 characters


def validate_gtin(value: str | None) -> str | None:
    """A barcode typed or scanned for a food: 8, 12, 13 or 14 digits (spaces and hyphens ignored) with a
    valid GS1 check digit, stored as a GTIN-14 (note 03 R2). Empty means none."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    from .gtin import GtinError, normalize

    try:
        return normalize(value, "unknown")
    except GtinError as exc:
        raise ValueError(str(exc)) from None


def validate_flags(flags: list[str] | None) -> list[str]:
    """Normalise flags: strip, lower-case, de-duplicate, keep snake_case tokens."""
    if not flags:
        return []
    out: list[str] = []
    for raw in flags:
        if not isinstance(raw, str):
            raise ValueError("flags must be strings")
        flag = raw.strip().lower()
        if not flag:
            continue
        if not _FLAG_RE.match(flag):
            raise ValueError(f"invalid flag {raw!r}; use lowercase letters, digits and underscores")
        if flag not in out:
            out.append(flag)
    return out


class Range(BaseModel):
    """A target with a floor and/or a ceiling (used for protein)."""

    model_config = ConfigDict(extra="forbid")

    min: float | None = Field(default=None, ge=0, le=MAX_NUTRIENT_VALUE, allow_inf_nan=False)
    max: float | None = Field(default=None, ge=0, le=MAX_NUTRIENT_VALUE, allow_inf_nan=False)

    @model_validator(mode="after")
    def _check_order(self) -> "Range":
        if self.min is None and self.max is None:
            raise ValueError("a range needs min and/or max")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("min must not exceed max")
        return self


TargetValue = Number | Range | None


def validate_targets(targets: dict[str, Any] | None) -> dict[str, Any]:
    if targets is None:
        return {}
    unknown = sorted(set(targets) - set(TARGET_KEYS))
    if unknown:
        raise ValueError(f"unknown target key(s): {', '.join(unknown)}")
    out: dict[str, Any] = {}
    for key, v in targets.items():
        if v is None:
            out[key] = None
        elif isinstance(v, Range):
            out[key] = v
        elif isinstance(v, dict):
            out[key] = Range.model_validate(v)
        elif isinstance(v, bool):
            raise ValueError(f"{key} target must be a number, a {{min,max}} object or null")
        else:
            try:
                num = float(v)
            except OverflowError:  # a whole number of hundreds of digits: read as the browser reads it, refused below
                num = math.inf
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{key} target must be a number, a {{min,max}} object or null") from exc
            if not math.isfinite(num):
                raise ValueError(f"{key} target must be a finite number")
            if num < 0:
                raise ValueError(f"{key} target must not be negative")
            if num > MAX_NUTRIENT_VALUE:
                raise ValueError(f"{key} target must be at most {MAX_NUTRIENT_VALUE:g}")
            out[key] = int(num) if num.is_integer() else num
    return out


# --------------------------------------------------------------------------- #
# Shared pieces
# --------------------------------------------------------------------------- #


class Warning(BaseModel):
    nutrient: str | None
    level: Level
    value: Number | None = None
    flag: str | None = None
    message: str


class Counts(BaseModel):
    """How many entries of each status a day holds (v0.2)."""

    eaten: int
    planned: int


# --------------------------------------------------------------------------- #
# Foods
# --------------------------------------------------------------------------- #


class FoodCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)
    brand: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    serving_desc: str = Field(min_length=1, max_length=200)
    serving_g: float = Field(ge=MIN_SERVING_G, le=MAX_SERVING_G, allow_inf_nan=False)
    nutrients: dict[str, Any] = Field(default_factory=dict)
    flags: list[str] = Field(default_factory=list)
    kidney_notes: str | None = Field(default=None, max_length=1000)
    # v0.3 barcodes (note 03 R6, R8): the product's barcode, so the next scan finds this food, and its
    # ingredient list, which the additive scan reads on save.
    gtin: str | None = Field(default=None, max_length=32)
    ingredients_text: str | None = Field(default=None, max_length=MAX_INGREDIENTS_CHARS)

    @field_validator("nutrients")
    @classmethod
    def _nutrients(cls, v: dict[str, Any] | None) -> dict[str, float | None]:
        return validate_nutrients(v)

    @field_validator("flags")
    @classmethod
    def _flags(cls, v: list[str] | None) -> list[str]:
        return validate_flags(v)

    @field_validator("brand", "category", "kidney_notes", "ingredients_text")
    @classmethod
    def _empty_to_none(cls, v: str | None) -> str | None:
        return v or None

    @field_validator("gtin")
    @classmethod
    def _gtin(cls, v: str | None) -> str | None:
        return validate_gtin(v)


class QualityNote(BaseModel):
    """A data-quality note on a food from a provider (note 03 R3): ``code`` and the sentence shown."""

    code: str
    message: str


class Food(BaseModel):
    id: int
    name: str
    brand: str | None
    category: str | None
    source: str
    fdc_id: int | None
    serving_desc: str
    serving_g: Number
    nutrients: dict[str, Number | None]
    flags: list[str]
    kidney_notes: str | None
    hidden: bool
    warnings: list[Warning]
    kidney_rating: Rating
    # v0.3 barcodes (note 03 R6); absent on older clients' expectations, always sent by the server.
    gtin: str | None = None
    source_url: str | None = None
    source_license: str | None = None
    quality: list[QualityNote] = Field(default_factory=list)
    additives: list[str] = Field(default_factory=list)
    ingredients_text: str | None = None


class FoodList(BaseModel):
    foods: list[Food]


class Categories(BaseModel):
    categories: list[str]


class UsdaSearchHit(BaseModel):
    fdc_id: int
    description: str
    data_type: str | None = None
    brand: str | None = None
    category: str | None = None


class UsdaSearchResult(BaseModel):
    foods: list[UsdaSearchHit]


class UsdaImport(BaseModel):
    fdc_id: int = Field(gt=0, le=MAX_SQLITE_INT)


BarcodeFormat = Literal["ean_13", "ean_8", "upc_a", "upc_e", "unknown"]


class BarcodeLookup(BaseModel):
    """``POST /api/foods/barcode`` (note 03 R6): the digits only, as the decoder reported them."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    format: BarcodeFormat = "unknown"
    refresh: bool = False


class Attribution(BaseModel):
    text: str
    url: str
    license: str


class PackSize(BaseModel):
    amount: float
    unit: Literal["g", "ml"]


class BarcodeResult(BaseModel):
    food: Food
    gtin: str
    source: Literal["off", "usda", "local"]
    attribution: Attribution | None = None
    attributions: list[Attribution] = Field(default_factory=list)
    quality: list[QualityNote] = Field(default_factory=list)
    pack: PackSize | None = None  # the printed size of a whole pack, for the pantry; null when the database has none
    warning: str | None = None  # for an Open Food Facts food: less accurate than USDA, and why USDA did not answer


# --------------------------------------------------------------------------- #
# Log
# --------------------------------------------------------------------------- #


class LogCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    date: str
    meal: Meal
    food_id: int = Field(ge=1, le=MAX_SQLITE_INT)
    servings: float | None = Field(default=None, gt=0, le=MAX_SERVINGS, allow_inf_nan=False)
    grams: float | None = Field(default=None, gt=0, le=MAX_GRAMS, allow_inf_nan=False)
    note: str | None = Field(default=None, max_length=500)
    status: EntryStatus = "eaten"
    purpose: PurposeIn | None = None  # v0.3: left out → "hypo" for a hypo_treatment food
    client_id: str | None = None  # v0.3 offline outbox: a repeat answers 200 with the existing entry
    # Design note 49: entries made together as one item (a shake, a burger) share a group id and name. Both or neither.
    group_id: str | None = None
    group_name: str | None = Field(default=None, min_length=1, max_length=GROUP_NAME_MAX)

    @field_validator("date")
    @classmethod
    def _date(cls, v: str) -> str:
        return validate_date(v)

    @field_validator("client_id", "group_id")
    @classmethod
    def _client_id(cls, v: str | None) -> str | None:
        return validate_client_id(v)

    @model_validator(mode="after")
    def _group_both_or_neither(self) -> "LogCreate":
        if (self.group_id is None) != (self.group_name is None):
            raise ValueError("group_id and group_name go together: give both or neither")
        return self


class LogBatch(BaseModel):
    """``POST /api/log/batch`` (note 06 §4.10): 1–40 entries, each validated exactly as ``POST /api/log``."""

    model_config = ConfigDict(extra="forbid")

    entries: list[LogCreate] = Field(min_length=1, max_length=MAX_LOG_BATCH)

    @model_validator(mode="after")
    def _distinct_client_ids(self) -> "LogBatch":
        seen: dict[str, int] = {}
        for index, entry in enumerate(self.entries):
            if entry.client_id is None:
                continue
            if entry.client_id in seen:
                raise ValueError(f"entries[{index}].client_id repeats entries[{seen[entry.client_id]}].client_id")
            seen[entry.client_id] = index
        return self


class LogUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    date: str | None = None
    meal: Meal | None = None
    servings: float | None = Field(default=None, gt=0, le=MAX_SERVINGS, allow_inf_nan=False)
    grams: float | None = Field(default=None, gt=0, le=MAX_GRAMS, allow_inf_nan=False)
    note: str | None = Field(default=None, max_length=500)
    status: EntryStatus | None = None
    purpose: PurposeIn | None = None  # v0.3: left out or null keeps the stored purpose
    # Another food in its place (Ask's "change this entry", and its Undo). Left out keeps the food. With no new amount the
    # entry keeps its weight when both foods have one, otherwise its servings.
    food_id: int | None = Field(default=None, ge=1, le=MAX_SQLITE_INT)

    @field_validator("date")
    @classmethod
    def _date(cls, v: str | None) -> str | None:
        return None if v is None else validate_date(v)


class QuickAdd(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    date: str
    meal: Meal
    name: str = Field(min_length=1, max_length=200)
    serving_desc: str = Field(default="1 serving", min_length=1, max_length=200)
    serving_g: float = Field(default=100, ge=MIN_SERVING_G, le=MAX_SERVING_G, allow_inf_nan=False)
    nutrients: dict[str, Any] = Field(default_factory=dict)
    servings: float = Field(default=1, gt=0, le=MAX_SERVINGS, allow_inf_nan=False)
    flags: list[str] = Field(default_factory=list)
    note: str | None = Field(default=None, max_length=500)
    status: EntryStatus = "eaten"
    purpose: PurposeIn | None = None  # v0.3: left out → "hypo" when ``flags`` has hypo_treatment
    client_id: str | None = None  # v0.3: a repeat answers 200 and creates no second food
    gtin: str | None = Field(default=None, max_length=32)  # v0.3 barcodes: found by this barcode next time
    ingredients_text: str | None = Field(default=None, max_length=MAX_INGREDIENTS_CHARS)  # v0.3: additive scan

    @field_validator("gtin")
    @classmethod
    def _gtin(cls, v: str | None) -> str | None:
        return validate_gtin(v)

    @field_validator("date")
    @classmethod
    def _date(cls, v: str) -> str:
        return validate_date(v)

    @field_validator("client_id")
    @classmethod
    def _client_id(cls, v: str | None) -> str | None:
        return validate_client_id(v)

    @field_validator("nutrients")
    @classmethod
    def _nutrients(cls, v: dict[str, Any] | None) -> dict[str, float | None]:
        return validate_nutrients(v)

    @field_validator("flags")
    @classmethod
    def _flags(cls, v: list[str] | None) -> list[str]:
        return validate_flags(v)


class Entry(BaseModel):
    id: int
    date: str
    meal: Meal
    food_id: int
    food_name: str
    servings: Number
    grams: Number | None
    note: str | None
    status: EntryStatus
    nutrients: dict[str, Number | None]
    warnings: list[Warning]
    kidney_rating: Rating
    purpose: EntryPurpose | None = None  # v0.3: "hypo" = used to treat a low
    client_id: str | None = None  # v0.3: the offline outbox id it was created with
    created_at: str
    updated_at: str
    # v0.4: a hash of the stored content; PUT / DELETE take it back as If-Match, and a mismatch is a 412 (app/log.py).
    version: str
    # Schema step 27 (design note 25): the name of the Care helper who planned it for the person, else null.
    added_by: str | None = None
    # Schema step 50 (design note 49): the item it is part of, such as "Protein shake", else null.
    group_id: str | None = None
    group_name: str | None = None
    # Schema step 51: the person's saved meal the item was logged from (its photo is the item's picture), else null.
    group_meal_id: int | None = None
    # Schema step 53 (design note 52, "Left some"): what was first weighed, what was left, and the food that was left
    # (null: the same food). All null for an entry with nothing left.
    weighed_g: Number | None = None
    left_g: Number | None = None
    left_food_id: int | None = None
    left_food_name: str | None = None


class LeftSome(BaseModel):
    """``POST /api/log/{id}/left``: the weight left of a logged food, and the food it is when it is not the same food."""

    grams: float = Field(gt=0, le=MAX_GRAMS, allow_inf_nan=False)
    food_id: int | None = Field(default=None, ge=1, le=2**63 - 1)


class LogBatchResult(BaseModel):
    """Per-item results of ``POST /api/log/batch`` in request order: ``created`` or ``existing``
    (an earlier request with the same ``client_id`` created it)."""

    entries: list[Entry]
    results: list[dict[str, Any]]


class MarkEaten(BaseModel):
    """``POST /api/log/mark-eaten``: every planned entry of the day (or meal) becomes eaten."""

    model_config = ConfigDict(str_strip_whitespace=True)

    date: str
    meal: Meal | None = None

    @field_validator("date")
    @classmethod
    def _date(cls, v: str) -> str:
        return validate_date(v)


class MarkEatenResult(BaseModel):
    updated: int


CLEAR_PLANNED_MAX_DAYS = 90  # the most PLAN_DAYS_MAX may be (design note 23 §12.1); the route applies the setting itself
CLEAR_PLANNED_MAX_IDS = 2500  # an Undo of the longest plan: 90 days of four meals


class ClearPlanned(BaseModel):
    """``POST /api/log/clear-planned`` (design note 23 §5): take the planned food off ``start``…``end`` (at most the server's
    ``PLAN_DAYS_MAX`` days, default 60).
    With ``ids``, only those entries. Eaten food and planned low treatments always stay."""

    model_config = ConfigDict(extra="forbid")

    start: str
    end: str
    ids: list[Annotated[int, Field(ge=1, le=MAX_SQLITE_INT)]] | None = Field(default=None, min_length=1,
                                                                            max_length=CLEAR_PLANNED_MAX_IDS)

    @field_validator("start", "end")
    @classmethod
    def _date(cls, v: str) -> str:
        return validate_date(v)

    @model_validator(mode="after")
    def _range(self) -> "ClearPlanned":
        span = (_date.fromisoformat(self.end) - _date.fromisoformat(self.start)).days
        if span < 0:
            raise ValueError("end must not be before start")
        if span >= CLEAR_PLANNED_MAX_DAYS:
            raise ValueError(f"at most {CLEAR_PLANNED_MAX_DAYS} days at a time")
        return self


class ClearPlannedResult(BaseModel):
    deleted: int


class CopyDay(BaseModel):
    """``POST /api/log/copy-day``."""

    model_config = ConfigDict(str_strip_whitespace=True)

    from_date: str
    to_date: str
    meals: list[Meal] | None = None
    include: CopyInclude = "all"
    status: EntryStatus = "planned"

    @field_validator("from_date", "to_date")
    @classmethod
    def _date(cls, v: str) -> str:
        return validate_date(v)

    @field_validator("meals")
    @classmethod
    def _meals(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        if not v:
            raise ValueError("meals must not be empty; omit it to copy every meal")
        out: list[str] = []
        for meal in v:
            if meal not in out:
                out.append(meal)
        return out

    @model_validator(mode="after")
    def _distinct_days(self) -> "CopyDay":
        if self.from_date == self.to_date:
            raise ValueError("from_date and to_date must differ")
        return self


class CopyDayResult(BaseModel):
    created: int
    entries: list[Entry]


class NutrientStatus(BaseModel):
    value: Number | None
    target: Number | None
    min: Number | None = None
    fraction: float | None
    level: StatusLevel
    # Entries whose value is unknown (not counted in ``value``; the true total may be higher).
    unknown: int = Field(default=0, ge=0)


class Alert(BaseModel):
    level: Literal["caution", "over"]
    nutrient: str
    meal: Meal | None = None
    message: str


class PatternAlert(BaseModel):
    """v0.3.1 "running high": the last few days joined with what is planned (``periods.pattern_alerts``)."""

    level: Literal["caution", "over"]
    nutrient: str
    kind: Literal["recent_days", "interdialytic", "weekly_average"]
    message: str


class CalorieExtra(BaseModel):
    """What Today shows about the active-day calorie extra (design note 28 §4.2)."""

    base_kcal: Number
    extra_kcal: int
    burned_kcal: int
    quiet_kcal: int | None  # None while fewer than 14 finished Whoop days exist
    share_pct: int
    ceiling_kcal: int | None
    history_days: int
    source: str


class RaisedTarget(BaseModel):
    nutrient: str
    base: TargetValue
    target: TargetValue


class ActiveDay(BaseModel):
    """How the day's targets were raised (design note 28 §4.5). Null when the person has not turned that on."""

    level: int  # what the person said: 0, 1 (a little more active) or 2 (a lot more)
    source: str | None  # what raised the day: "whoop", "you" or null
    percent: int
    raised: list[RaisedTarget]


class DaySummary(BaseModel):
    date: str
    entries: list[Entry]
    totals: dict[str, Number | None]
    planned_totals: dict[str, Number | None]
    projected_totals: dict[str, Number | None]
    targets: dict[str, TargetValue]
    status: dict[str, NutrientStatus]
    projected_status: dict[str, NutrientStatus]
    meals: dict[str, dict[str, Number | None]]
    planned_meals: dict[str, dict[str, Number | None]]
    alerts: list[Alert]
    projected_alerts: list[Alert]
    counts: Counts
    # {nutrient: entries without a value}, only nutrients with a count (the totals skip them).
    unknown: dict[str, int] = Field(default_factory=dict)
    planned_unknown: dict[str, int] = Field(default_factory=dict)
    projected_unknown: dict[str, int] = Field(default_factory=dict)
    meal_unknown: dict[str, dict[str, int]] = Field(default_factory=dict)
    planned_meal_unknown: dict[str, dict[str, int]] = Field(default_factory=dict)
    # v0.3.1: grams above a meal's carbohydrate goal that still count as on target (guidance.carb_tolerance_g);
    # the per-meal alerts use it, and the UI draws the meal lines with it.
    carb_tolerance_g: Number = 0
    # v0.3.1: warnings that join the last few days with the plan; empty before today or with nothing planned.
    pattern_alerts: list[PatternAlert] = Field(default_factory=list)
    # Design note 28: the active-day calorie extra (Whoop) when it is on and the day has a Whoop figure; ``targets`` then holds
    # the raised calorie target.
    calorie_extra: CalorieExtra | None = None
    active_day: ActiveDay | None = None


class DayTotals(BaseModel):
    date: str
    totals: dict[str, Number | None]
    planned_totals: dict[str, Number | None]
    projected_totals: dict[str, Number | None]
    status: dict[str, NutrientStatus]
    projected_status: dict[str, NutrientStatus]
    counts: Counts
    unknown: dict[str, int] = Field(default_factory=dict)
    planned_unknown: dict[str, int] = Field(default_factory=dict)
    projected_unknown: dict[str, int] = Field(default_factory=dict)
    pattern_alerts: list[PatternAlert] = Field(default_factory=list)  # v0.3.1, as in DaySummary


class RangeSummary(BaseModel):
    days: list[DayTotals]
    # The usual targets. A day may have its own (an active day, the weekly planner): its ``status`` is worked out with those.
    targets: dict[str, TargetValue] = Field(default_factory=dict)


# --------------------------------------------------------------------------- #
# Period summary (v0.2)
# --------------------------------------------------------------------------- #


class MaxDay(BaseModel):
    date: str
    value: Number


class PeriodNutrient(BaseModel):
    role: str
    target: Number
    total: Number
    average: Number | None
    fraction: float | None
    level: StatusLevel
    days_over: int
    max_day: MaxDay | None
    previous_average: Number | None
    change_pct: float | None
    assessment: Assessment
    unknown_entries: int = 0  # eaten entries in the period without a value (not in total/average)
    unknown_days: int = 0  # logged days of the period with at least one such entry


class PeriodGoal(BaseModel):
    """A nutrient with only an amount to reach ("at least"): never over."""

    target: Number
    average: Number | None
    fraction: float | None
    days_reached: int
    unknown_days: int = 0


class InterdialyticNutrient(BaseModel):
    total: Number
    limit: Number
    fraction: float
    level: StatusLevel
    unknown_entries: int = 0


class Interdialytic(BaseModel):
    since: str
    days: int
    next: str
    nutrients: dict[str, InterdialyticNutrient]


class PeriodSummary(BaseModel):
    start: str
    end: str
    days: int
    logged_days: int
    nutrients: dict[str, PeriodNutrient]
    goals: dict[str, PeriodGoal]
    interdialytic: Interdialytic | None
    notes: list[str]


# --------------------------------------------------------------------------- #
# Saved meals (v0.2)
# --------------------------------------------------------------------------- #


MAX_RECIPE_SERVINGS = 100  # servings a recipe makes (schema step 21 checks the same)
SOURCE_URL_MAX = 900
MAX_RECIPE_STEPS = 20
MAX_RECIPE_STEP_CHARS = 500


def check_source_url(value: str | None) -> str | None:
    """An http(s) link with a host, no spaces or control characters and no user name or password in it. Stored as
    text; the server never opens it."""
    if value is None:
        return None
    if any(ch.isspace() or not ch.isprintable() for ch in value):
        raise ValueError("source_url must be one http or https link without spaces")
    try:
        parts = urlsplit(value)
        port = parts.port  # a bad port raises ValueError
    except ValueError:
        raise ValueError("source_url must be an http or https link") from None
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname or parts.username or parts.password \
            or port == 0:
        raise ValueError("source_url must be an http or https link with a host and no password in it")
    return value


class MealItemIn(BaseModel):
    food_id: int = Field(ge=1, le=MAX_SQLITE_INT)
    servings: float = Field(gt=0, le=MAX_SERVINGS, allow_inf_nan=False)


class MealTemplateCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=1000)
    items: list[MealItemIn] = Field(min_length=1)
    meal_hint: Meal | None = None  # v0.3 (note 06 §4.11): the slot it is for; left out on PUT keeps it
    # A recipe (note 16 §5.1, schema step 21): the items make servings_made servings. Each, left out on PUT, keeps the stored value.
    servings_made: float | None = Field(default=None, gt=0, le=MAX_RECIPE_SERVINGS, allow_inf_nan=False)
    steps: list[str] | None = Field(default=None, max_length=MAX_RECIPE_STEPS)
    source_url: str | None = Field(default=None, max_length=SOURCE_URL_MAX)

    check_url = field_validator("source_url")(check_source_url)

    @field_validator("note")
    @classmethod
    def _empty_to_none(cls, v: str | None) -> str | None:
        return v or None

    @field_validator("source_url", mode="before")
    @classmethod
    def _empty_url_to_none(cls, v: Any) -> Any:
        return None if v == "" else v

    @field_validator("steps")
    @classmethod
    def _steps(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        steps = [step.strip() for step in v if step.strip()]
        for step in steps:
            if len(step) > MAX_RECIPE_STEP_CHARS:
                raise ValueError(f"a step can have at most {MAX_RECIPE_STEP_CHARS} characters")
            if any(not ch.isprintable() for ch in step):
                raise ValueError("a step cannot contain control characters")
        return steps or None


class MealItem(BaseModel):
    food_id: int
    food_name: str
    servings: Number
    serving_desc: str
    serving_g: Number | None = None  # note 40: grams in one serving, so a page can turn a weight into servings
    nutrients: dict[str, Number | None]
    kidney_rating: Rating
    hidden: bool


class MealTemplate(BaseModel):
    id: int
    name: str
    note: str | None
    meal_hint: Meal | None = None  # v0.3
    items: list[MealItem]
    totals: dict[str, Number | None]
    servings_made: Number | None = None  # v0.7 (note 16): null = a plain saved meal, one serving
    steps: list[str] | None = None
    source_url: str | None = None
    per_serving: dict[str, Number | None] = {}  # totals ÷ servings_made; null when no item lists the nutrient
    unknown: dict[str, int] = {}  # how many items do not list each nutrient (only keys with a count)
    photo: str | None = None  # schema step 40 (note 40): a short hash of the person's photo, or null
    make_order: list[int] | None = None  # the food ids in the order the person makes it, or null
    kidney_rating: Rating
    created_at: str
    updated_at: str


class MealList(BaseModel):
    meals: list[MealTemplate]


class MealFromLog(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    date: str
    meal: Meal
    name: str = Field(min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("date")
    @classmethod
    def _date(cls, v: str) -> str:
        return validate_date(v)

    @field_validator("note")
    @classmethod
    def _empty_to_none(cls, v: str | None) -> str | None:
        return v or None


class MealApply(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    date: str
    meal: Meal
    status: EntryStatus = "planned"
    scale: float = Field(default=1, gt=0, le=MAX_SCALE, allow_inf_nan=False)
    # Make it (note 40 §5): the servings actually put in, one per item in the saved meal's order (0 or null: left out). Replaces
    # the saved amounts and ``scale``.
    amounts: list[Annotated[float, Field(ge=0, le=MAX_SERVINGS, allow_inf_nan=False)] | None] | None = Field(default=None, max_length=200)

    @field_validator("date")
    @classmethod
    def _date(cls, v: str) -> str:
        return validate_date(v)


class MealApplyResult(BaseModel):
    entries: list[Entry]


# --------------------------------------------------------------------------- #
# Shopping list (v0.2)
# --------------------------------------------------------------------------- #


class ShoppingItem(BaseModel):
    food_id: int
    food_name: str
    serving_desc: str
    servings: Number
    grams: Number
    days: int


class ShoppingList(BaseModel):
    items: list[ShoppingItem]


# --------------------------------------------------------------------------- #
# Profile
# --------------------------------------------------------------------------- #


PROFILE_V03_FIELDS: tuple[str, ...] = (
    "birth_month", "sex", "activity", "transplant_date", "frail_or_sarcopenic", "weight_6_months_ago_kg",
    "pregnant_or_breastfeeding", "hyperkalemia_history", "urine_output_ml", "pd_uf_ml", "pd_dialysate_kcal", "gout",
)


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, max_length=100)
    weight_kg: float | None = Field(default=None, gt=0, le=500, allow_inf_nan=False)
    height_cm: float | None = Field(default=None, gt=0, le=300, allow_inf_nan=False)
    ckd_stage: ProfileStage | None = None
    dialysis: Dialysis | None = None
    diabetes: Diabetes | None = None
    warn_fraction: float | None = Field(default=None, gt=0, le=1, allow_inf_nan=False)
    # v0.3.1: how far above an "about" target (minimum = maximum) still counts as on target, 0–10 %; null resets to 0.
    about_tolerance_pct: int | None = Field(default=None, ge=0, le=ABOUT_TOLERANCE_MAX_PCT)
    targets: dict[str, Any] | None = None
    dialysis_days: list[Any] | None = None
    week_start: WeekStart | None = None
    # v0.3 "About you" and treatment fields (note 05 §4.2). Empty or null clears a field: back to NULL,
    # or to the default for sex ("unspecified") and the yes/no fields (false).
    birth_month: str | None = None  # 'YYYY-MM'
    sex: Sex | None = None
    activity: Activity | None = None  # null: not chosen (the instance default applies)
    transplant_date: str | None = None  # 'YYYY-MM-DD'
    frail_or_sarcopenic: bool | None = None
    weight_6_months_ago_kg: float | None = Field(default=None, ge=20, le=400, allow_inf_nan=False)
    pregnant_or_breastfeeding: bool | None = None
    hyperkalemia_history: bool | None = None
    urine_output_ml: float | None = Field(default=None, ge=0, le=5000, allow_inf_nan=False)
    pd_uf_ml: float | None = Field(default=None, ge=0, le=4000, allow_inf_nan=False)
    pd_dialysate_kcal: float | None = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    gout: bool | None = None  # schema step 75

    @field_validator(*PROFILE_V03_FIELDS, mode="before")
    @classmethod
    def _empty_is_null(cls, v: Any) -> Any:
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("birth_month")
    @classmethod
    def _birth_month(cls, v: str | None) -> str | None:
        return None if v is None else validate_birth_month(v)

    @field_validator("transplant_date")
    @classmethod
    def _transplant_date(cls, v: str | None) -> str | None:
        return None if v is None else validate_past_date(v)

    @field_validator("targets")
    @classmethod
    def _targets(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        return None if v is None else validate_targets(v)

    @field_validator("dialysis_days")
    @classmethod
    def _dialysis_days(cls, v: list[Any] | None) -> list[int] | None:
        """Weekdays 0 (Mon) .. 6 (Sun); duplicates dropped, sorted. ``null`` clears the list."""
        return normalise_dialysis_days(v)


class Profile(BaseModel):
    id: int
    name: str
    weight_kg: Number | None
    height_cm: Number | None
    ckd_stage: ProfileStage
    dialysis: Dialysis
    diabetes: Diabetes
    warn_fraction: float
    about_tolerance_pct: int = 0
    dialysis_days: list[int]
    week_start: WeekStart
    targets: dict[str, TargetValue]
    birth_month: str | None = None
    sex: Sex = "unspecified"
    activity: Activity | None = None
    transplant_date: str | None = None
    frail_or_sarcopenic: bool = False
    weight_6_months_ago_kg: Number | None = None
    pregnant_or_breastfeeding: bool = False
    hyperkalemia_history: bool = False
    urine_output_ml: Number | None = None
    pd_uf_ml: Number | None = None
    pd_dialysate_kcal: Number | None = None
    gout: bool = False
    # False until the person picks a value in the Profile form (schema step 8); the stored default
    # (stage 3b, type 1 diabetes) still drives targets and guidance meanwhile.
    ckd_stage_chosen: bool = True
    diabetes_chosen: bool = True
    updated_at: str


# --------------------------------------------------------------------------- #
# Personalised targets and labs (v0.3 M2 targets, note 05 §4.6)
# --------------------------------------------------------------------------- #


class SuggestedRange(BaseModel):
    """A suggested ``{"min", "max"}`` target; a missing bound is left out (fibre is ``{"min": 29}``)."""

    min: int | None = None
    max: int | None = None

    @model_serializer
    def _without_missing_bounds(self) -> dict[str, int]:
        return {k: v for k, v in (("min", self.min), ("max", self.max)) if v is not None}


class AppliedRule(BaseModel):
    """One rule behind the suggestion ("Why this number?"): source, grade and whether part of it is the project's opinion."""

    id: str
    source: str
    grade: str
    opinion: bool
    opinion_note: str | None
    url: str


class SafetyAlert(BaseModel):
    """A lab result that needs action now (potassium of 6.0 mmol/L or more, KDIGO 2024 Table 28)."""

    level: Literal["urgent", "emergency"]
    code: str
    analyte: str
    value: float
    taken_on: str
    message: str


class SuggestedTargets(BaseModel):
    targets: dict[str, int | SuggestedRange | None]
    notes: list[str]
    # v0.3, additive (old clients ignore them): note 05 §4.6.
    rules: list[AppliedRule] = []
    derived: dict[str, Any] = {}
    missing_inputs: list[str] = []
    alerts: list[SafetyAlert] = []


class LabCreate(BaseModel):
    """``POST /api/labs``: one result as typed; converted to the analyte's canonical unit (app/units.py)."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    analyte: Analyte
    value: float = Field(ge=0, le=MAX_NUTRIENT_VALUE, allow_inf_nan=False)
    unit: str = Field(min_length=1, max_length=40)
    taken_on: str
    note: str = Field(default="", max_length=500)

    @field_validator("taken_on")
    @classmethod
    def _taken_on(cls, v: str) -> str:
        return validate_past_date(v)

    @field_validator("note", mode="before")
    @classmethod
    def _note(cls, v: Any) -> Any:
        return "" if v is None else v

    @model_validator(mode="after")
    def _convert(self) -> "LabCreate":
        from .units import UnitError, convert

        try:
            convert(self.analyte, self.value, self.unit)
        except UnitError as exc:
            raise ValueError(str(exc)) from None
        return self


MAX_LAB_IMPORT = 1000


class LabImport(BaseModel):
    """``POST /api/labs/import`` (v0.3.1): results read from a CSV file on the person's device
    (``js/engine/lab_import.js``). Each item is checked like ``POST /api/labs`` (:class:`LabCreate`) by the route,
    so one bad row does not refuse the others."""

    model_config = ConfigDict(extra="forbid")

    results: list[dict[str, Any]] = Field(min_length=1, max_length=MAX_LAB_IMPORT)


class LabImportRefused(BaseModel):
    index: int  # position in ``results``
    reason: str  # as POST /api/labs would word it


class LabImportResult(BaseModel):
    saved: int
    duplicates: int  # skipped: the same test, date and shown value is saved already, or earlier in the request
    refused: list[LabImportRefused]
    alerts: list[SafetyAlert]  # as GET /api/labs: the newest potassium's safety alert while it counts


class LabResult(BaseModel):
    id: int
    analyte: Analyte
    label: str
    value: Number  # canonical unit, rounded to the analyte's shown decimals
    unit: str  # canonical unit
    entered_value: Number
    entered_unit: str
    display: str  # "1.94 mmol/L = 6.0 mg/dL"
    taken_on: str
    note: str
    created_at: str


class LabCreated(LabResult):
    alerts: list[SafetyAlert]


class LabList(BaseModel):
    labs: list[LabResult]
    # The safety alert of the newest potassium while it counts under targets.lab_fresh_days.potassium,
    # the window the suggestions use, so the Labs banner and Suggest targets agree (v0.3.0 review L3).
    alerts: list[SafetyAlert]


# --------------------------------------------------------------------------- #
# Symptoms log (schema step 15; app/symptoms.py)
# --------------------------------------------------------------------------- #

SymptomKey = Literal["swelling", "itching", "tiredness", "cramps", "nausea", "breathlessness", "poor_appetite", "other",
                     "note", "mood", "energy", "sleep"]  # the last four: the Journal's own kinds (owner, 2026-12-19)
MAX_SYMPTOM_LABEL = 60  # the free-text name of an "other" symptom
MAX_SYMPTOM_NOTE = 300
MAX_SYMPTOMS_PER_DAY = 30  # per person and date: a bound on what one person can store, not a clinical number
# Control characters (not tab, newline or carriage return, which a note may hold) are refused in both fields; a label
# is a single line, so it also refuses those three.
_SYMPTOM_TEXT_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SYMPTOM_LABEL_BAD = re.compile(r"[\x00-\x1f\x7f]")


class SymptomCreate(BaseModel):
    """``POST /api/symptoms`` and ``PUT /api/symptoms/{id}``: one symptom on one day (a record, never advice)."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    date: str
    symptom: SymptomKey
    severity: int = Field(ge=1, le=3)  # 1 mild, 2 moderate, 3 severe
    label: str = Field(default="", max_length=MAX_SYMPTOM_LABEL)  # only for "other"
    note: str = Field(default="", max_length=MAX_SYMPTOM_NOTE)

    @field_validator("date")
    @classmethod
    def _date(cls, v: str) -> str:
        return validate_past_date(v)

    @field_validator("label", "note", mode="before")
    @classmethod
    def _null_is_empty(cls, v: Any) -> Any:
        return "" if v is None else v

    @field_validator("label")
    @classmethod
    def _label(cls, v: str) -> str:
        if _SYMPTOM_LABEL_BAD.search(v):
            raise ValueError("must be one line of plain text")
        return v

    @field_validator("note")
    @classmethod
    def _note(cls, v: str) -> str:
        if _SYMPTOM_TEXT_BAD.search(v):
            raise ValueError("must be plain text")
        return v

    @model_validator(mode="after")
    def _label_only_for_other(self) -> "SymptomCreate":
        if self.symptom == "other" and not self.label:
            raise ValueError("label is required when the symptom is other")
        if self.symptom != "other" and self.label:
            raise ValueError("label is only for the symptom other")
        if self.symptom == "note" and not self.note:
            raise ValueError("a note needs some text")
        if self.symptom == "note":
            self.severity = 1  # a note has no level
        return self


class SymptomRedFlag(BaseModel):
    """A symptom the handbook's Get help now page lists as a warning sign: the handbook's own words and the link."""

    level: Literal["emergency", "today"]  # "Call 911 now" / "Call your care team today"
    text: str
    href: str
    link_text: str
    prominent: bool  # severe: the app shows it prominently


class SymptomOut(BaseModel):
    id: int
    date: str
    symptom: SymptomKey
    label: str
    name: str  # "Swelling", or the label of an "other"
    severity: Literal[1, 2, 3]
    severity_label: Literal["Mild", "Moderate", "Severe", "Low", "OK", "Good", "Poor", ""]  # app.symptoms.level_label
    note: str
    created_at: str
    red_flag: SymptomRedFlag | None


class SymptomList(BaseModel):
    symptoms: list[SymptomOut]  # oldest day first, then entry order


# --------------------------------------------------------------------------- #
# Weight and blood pressure log (schema step 18; app/body.py; note 10 §4.1)
# --------------------------------------------------------------------------- #

WeightContext = Literal["morning", "before_dialysis", "after_dialysis", "other"]
BloodPressureContext = Literal["morning", "evening", "before_dialysis", "after_dialysis", "other"]
BodySourceKey = Literal["manual", "apple_health", "import", "shortcut", "withings"]  # where a stored row came from ("shortcut": a phone shortcut's device token, app/push.py; "withings": a connected device, app/devices/)
BodyImportSource = Literal["apple_health", "import"]  # what a batch row may say (a typed row is "manual")
# The plausibility ranges below are the project's own choice, not clinical numbers (note 10 §3): they only keep a typing
# error out of the log. 20 to 400 kg is the profile's ``weight_6_months_ago_kg`` range.
MIN_WEIGHT_KG, MAX_WEIGHT_KG = 20, 400
MIN_SYSTOLIC, MAX_SYSTOLIC = 50, 300
MIN_DIASTOLIC, MAX_DIASTOLIC = 20, 200
MIN_PULSE, MAX_PULSE = 20, 250
MAX_BODY_NOTE = 200
MAX_WEIGHTS_PER_DAY = 20  # per person and date: a bound on what one person can store
MAX_READINGS_PER_DAY = 30
MAX_BODY_BATCH = 1000  # rows in one POST .../batch
MAX_SOURCE_KEY = 64
_TIME_RE = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")  # ASCII digits only, whole string (the browser twin uses the same)


def validate_clock_time(value: str | None) -> str | None:
    """``HH:MM`` on the person's clock, 00:00 to 23:59; blank or ``None`` is "no time". Messages leave out the field name."""
    if value is None or not value.strip():
        return None
    if not _TIME_RE.fullmatch(value):
        raise ValueError("must be a time such as 07:30 (HH:MM, 00:00 to 23:59)")
    return value


class _BodyRow(BaseModel):
    """What a weight and a blood pressure reading share: the day, an optional time and a short plain-text note."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    date: str
    time: str | None = None

    @field_validator("date")
    @classmethod
    def _date(cls, v: str) -> str:
        return validate_past_date(v)

    @field_validator("time", mode="before")
    @classmethod
    def _blank_time_is_none(cls, v: Any) -> Any:
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("time")
    @classmethod
    def _time(cls, v: str | None) -> str | None:
        return validate_clock_time(v)


def _body_note(v: Any) -> Any:
    return "" if v is None else v


def _check_body_note(v: str) -> str:
    if _SYMPTOM_TEXT_BAD.search(v):
        raise ValueError("must be plain text")
    return v


class WeightCreate(_BodyRow):
    """``POST /api/body/weights`` and ``PUT /api/body/weights/{id}``: one weighing, in kilograms (the unit the person sees
    and types is display and entry only)."""

    kg: float = Field(ge=MIN_WEIGHT_KG, le=MAX_WEIGHT_KG, allow_inf_nan=False)
    context: WeightContext
    note: str = Field(default="", max_length=MAX_BODY_NOTE)

    _note_null = field_validator("note", mode="before")(staticmethod(_body_note))
    _note_plain = field_validator("note")(staticmethod(_check_body_note))


class BloodPressureCreate(_BodyRow):
    """``POST /api/body/blood-pressure`` and ``PUT /api/body/blood-pressure/{id}``: one reading (top number, bottom number)."""

    systolic: int = Field(ge=MIN_SYSTOLIC, le=MAX_SYSTOLIC)
    diastolic: int = Field(ge=MIN_DIASTOLIC, le=MAX_DIASTOLIC)
    pulse: int | None = Field(default=None, ge=MIN_PULSE, le=MAX_PULSE)
    context: BloodPressureContext
    note: str = Field(default="", max_length=MAX_BODY_NOTE)

    _note_null = field_validator("note", mode="before")(staticmethod(_body_note))
    _note_plain = field_validator("note")(staticmethod(_check_body_note))

    @model_validator(mode="after")
    def _top_above_bottom(self) -> "BloodPressureCreate":
        if self.systolic <= self.diastolic:
            raise ValueError("systolic must be greater than diastolic")
        return self


def _check_source_key(v: str) -> str:
    if _SYMPTOM_LABEL_BAD.search(v):
        raise ValueError("must be one line of plain text")
    return v


class WeightBatchRow(WeightCreate):
    """A batch row adds where it came from and the key a second import de-duplicates on."""

    source: BodyImportSource = "import"
    source_key: str = Field(min_length=1, max_length=MAX_SOURCE_KEY)

    _source_key_plain = field_validator("source_key")(staticmethod(_check_source_key))


class BloodPressureBatchRow(BloodPressureCreate):
    source: BodyImportSource = "import"
    source_key: str = Field(min_length=1, max_length=MAX_SOURCE_KEY)

    _source_key_plain = field_validator("source_key")(staticmethod(_check_source_key))


class BodyBatch(BaseModel):
    """``POST /api/body/weights/batch`` and ``.../blood-pressure/batch``: rows read from a file on the person's device. The
    rows are checked one by one by the route (the first problem refuses the whole request and names the row)."""

    model_config = ConfigDict(extra="forbid")

    rows: list[dict[str, Any]] = Field(min_length=1, max_length=MAX_BODY_BATCH)


class BodyBatchResult(BaseModel):
    added: int
    skipped: int  # rows whose source_key the person already has, or that repeat an earlier row of the same request


class BodyFlag(BaseModel):
    """The handbook's own words for a warning sign (as :class:`SymptomRedFlag`): the line, the link and whether to show it
    prominently."""

    level: Literal["emergency", "today"]  # "Call 911 now" / "Call your care team today"
    text: str
    href: str
    link_text: str
    prominent: bool


class WeightOut(BaseModel):
    id: int
    date: str
    time: str | None
    kg: float
    context: WeightContext
    note: str
    source: BodySourceKey
    via: str | None  # the name of the device token that sent the row (source "shortcut"); null for any other row or once the token is gone
    created_at: str
    updated_at: str


class WeightList(BaseModel):
    weights: list[WeightOut]  # oldest first, then by time (no time last), then id


class BloodPressureOut(BaseModel):
    id: int
    date: str
    time: str | None
    systolic: int
    diastolic: int
    pulse: int | None
    context: BloodPressureContext
    note: str
    source: BodySourceKey
    via: str | None  # as WeightOut.via
    created_at: str
    updated_at: str
    flag: BodyFlag | None  # a reading at 180 top or 120 bottom or more: the handbook's words for it


class BloodPressureList(BaseModel):
    readings: list[BloodPressureOut]


class WeightChange(BaseModel):
    kg: float
    since: WeightOut  # the weight before the latest one


class WeightAlarmCheck(BaseModel):
    """What the person's weight-gain alarm says about the latest weight (note 10 §4.4)."""

    amount_kg: float
    over: Literal["between_sessions", "days"]
    days: int
    status: Literal["compared", "no_reference"]
    reference_kind: Literal["after_dialysis", "dry_weight", "same_context"] | None
    reference: WeightOut | None  # the weight compared with (none for the dry weight in Profile)
    reference_kg: float | None
    gain_kg: float | None
    over_alarm: bool | None
    message: str  # names what was compared, or why nothing was
    flag: BodyFlag | None  # only while over the alarm


class WeightSummary(BaseModel):
    latest: WeightOut | None
    previous: WeightOut | None
    gain: WeightChange | None  # latest minus previous
    alarm: WeightAlarmCheck | None  # null while the person has set no alarm


class BloodPressureWeek(BaseModel):
    count: int
    systolic: int | None  # mean of the readings dated date-6 to date, half up
    diastolic: int | None
    above_goal: bool | None  # null with fewer than 3 readings or no goal set
    above: dict[str, bool | None]  # per number: {"systolic", "diastolic"}
    few: bool  # fewer than 3 readings: "only n readings", no verdict


class BloodPressureGoal(BaseModel):
    systolic: int | None
    diastolic: int | None


class BloodPressureSummary(BaseModel):
    latest: BloodPressureOut | None
    week: BloodPressureWeek
    goal: BloodPressureGoal
    flagged_today: BloodPressureOut | None  # the latest flagged reading dated the summary's date


class BodySummary(BaseModel):
    date: str
    units: Literal["kg", "lb"]
    weight: WeightSummary
    bp: BloodPressureSummary


class EgfrResult(BaseModel):
    value: int | None
    method: Literal["lab", "ckd_epi_2021_cr_cys", "ckd_epi_2021_cr", "ckd_epi_2012_cys"]
    method_label: str
    category: str | None  # "G3a", "G3aT" after a transplant; null when the two formulas disagree
    suggested_stage: CkdStage | None
    matches_profile: bool | None
    female: int | None  # both formulas when sex is unspecified
    male: int | None
    taken_on: str


class AlbuminuriaResult(BaseModel):
    value_mg_g: float
    category: Literal["A1", "A2", "A3"]
    label: str
    entered_value: Number
    entered_unit: str
    taken_on: str


class KidneyFunction(BaseModel):
    egfr: EgfrResult | None
    albuminuria: AlbuminuriaResult | None
    profile_stage: ProfileStage
    mode: Literal["ckd", "transplant", "hemodialysis", "peritoneal"]
    message: str


# Exported for the routers.
__all__ = [
    "Activity",
    "Alert",
    "AlbuminuriaResult",
    "Analyte",
    "AppliedRule",
    "Attribution",
    "BarcodeLookup",
    "BarcodeResult",
    "Categories",
    "CopyDay",
    "CopyDayResult",
    "Counts",
    "DaySummary",
    "DayTotals",
    "EgfrResult",
    "Entry",
    "FLAGS",
    "Food",
    "FoodCreate",
    "FoodList",
    "Interdialytic",
    "InterdialyticNutrient",
    "KidneyFunction",
    "LabCreate",
    "LabCreated",
    "LabList",
    "LabResult",
    "LogCreate",
    "LogUpdate",
    "MarkEaten",
    "MarkEatenResult",
    "MaxDay",
    "MealApply",
    "MealApplyResult",
    "MealFromLog",
    "MealItem",
    "MealItemIn",
    "MealList",
    "MealTemplate",
    "MealTemplateCreate",
    "NutrientStatus",
    "PeriodNutrient",
    "PeriodSummary",
    "PROFILE_V03_FIELDS",
    "Profile",
    "ProfileUpdate",
    "QualityNote",
    "QuickAdd",
    "Range",
    "RangeSummary",
    "SafetyAlert",
    "Sex",
    "ShoppingItem",
    "ShoppingList",
    "SuggestedRange",
    "SuggestedTargets",
    "UsdaImport",
    "UsdaSearchHit",
    "UsdaSearchResult",
    "Warning",
    "validate_birth_month",
    "validate_date",
    "validate_flags",
    "validate_gtin",
    "validate_nutrients",
    "validate_past_date",
    "validate_targets",
]


# --------------------------------------------------------------------------- #
# Blood sugar log (schema step 54; app/glucose.py; design note 54)
# --------------------------------------------------------------------------- #

GlucoseContext = Literal["fasting", "before_meal", "after_meal", "bedtime", "other"]
GlucoseBand = Literal["very_low", "low", "in_range", "high", "very_high"]
# 20 to 600 mg/dL is what home meters can show (the project's own bound against a typing error, not a clinical number).
MIN_GLUCOSE_MG_DL, MAX_GLUCOSE_MG_DL = 20, 600
MAX_GLUCOSE_PER_DAY = 50  # per person and date: a bound on what one person can store, not a clinical number


class GlucoseCreate(_BodyRow):
    """``POST /api/glucose`` and ``PUT /api/glucose/{id}``: one blood sugar reading, in mg/dL (mmol/L is display and entry
    only). A record, never advice: no dose, no insulin, nothing about what to do."""

    mg_dl: float = Field(ge=MIN_GLUCOSE_MG_DL, le=MAX_GLUCOSE_MG_DL, allow_inf_nan=False)
    context: GlucoseContext
    note: str = Field(default="", max_length=MAX_BODY_NOTE)

    _note_null = field_validator("note", mode="before")(staticmethod(_body_note))
    _note_plain = field_validator("note")(staticmethod(_check_body_note))


class GlucoseOut(BaseModel):
    id: int
    date: str
    time: str | None
    mg_dl: float
    mmol_l: float
    context: GlucoseContext
    note: str
    source: str
    band: GlucoseBand
    band_label: Literal["Very low", "Low", "In range", "High", "Very high"]
    created_at: str


class GlucoseList(BaseModel):
    readings: list[GlucoseOut]  # oldest first: by date, then time (no time last), then entry order
    show: bool  # the Today card and the chart show: diabetes in the profile, or at least one reading ever


# --------------------------------------------------------------------------- #
# Peptide log (schema step 71; app/peptides.py; design note 65)
# --------------------------------------------------------------------------- #

PeptideUnit = Literal["mcg", "mg", "mL", "IU", "units", "sprays", "tablets"]
PeptideSite = Literal["", "abdomen_left", "abdomen_right", "thigh_left", "thigh_right", "arm_left", "arm_right", "hip_left", "hip_right",
                      "nose", "mouth", "skin", "other"]
MAX_PEPTIDE_NAME = 80
MAX_PEPTIDE_AMOUNT = 100_000  # only keeps a typing error out of the log; the app has no opinion on an amount
MAX_PEPTIDES_PER_DAY = 30
MAX_PEPTIDE_NAMES = 100
MAX_PEPTIDE_EVERY_DAYS = 365
NOT_FOR_INSULIN = "this log is not for insulin"
# Insulins by name and by brand, so that no insulin amount gets in through this log.
INSULIN_NAME = re.compile(
    r"insulin|humalog|novolog|novorapid|lantus|tresiba|levemir|toujeo|basaglar|semglee|rezvoglar|apidra|fiasp|lyumjev|admelog|humulin|novolin|"
    r"afrezza|soliqua|suliqua|xultophy|lispro|aspart|glargine|glulisine|degludec|detemir|icodec", re.IGNORECASE)


def _peptide_name(v: str) -> str:
    v = re.sub(r"[ \t]+", " ", v)
    if _SYMPTOM_TEXT_BAD.search(v) or "\n" in v or "\r" in v:
        raise ValueError("must be one line of plain text")
    if INSULIN_NAME.search(v):
        raise ValueError(NOT_FOR_INSULIN)
    return v


class PeptideCreate(_BodyRow):
    """``POST /api/peptides`` and ``PUT /api/peptides/{id}``: what the person took, exactly as they type it. A record, never advice:
    no amount is suggested, worked out or judged. Insulin is refused, because this app keeps no insulin amounts."""

    name: str = Field(min_length=1, max_length=MAX_PEPTIDE_NAME)
    amount: float = Field(gt=0, le=MAX_PEPTIDE_AMOUNT, allow_inf_nan=False)
    unit: PeptideUnit
    site: PeptideSite = ""
    note: str = Field(default="", max_length=MAX_BODY_NOTE)
    client_id: str | None = None  # the iPhone app sends what it kept: a repeat answers 200 with the stored log

    _name = field_validator("name")(staticmethod(_peptide_name))
    _note_null = field_validator("note", mode="before")(staticmethod(_body_note))
    _note_plain = field_validator("note")(staticmethod(_check_body_note))
    _client = field_validator("client_id")(staticmethod(validate_client_id))


class PeptideSchedule(BaseModel):
    """``PUT /api/peptides/schedule``: how often the person says they take it, and when to remind them on that day.
    ``every_days`` ``None`` takes the schedule away, and its reminder with it."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=1, max_length=MAX_PEPTIDE_NAME)
    every_days: int | None = Field(ge=1, le=MAX_PEPTIDE_EVERY_DAYS)
    remind_at: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")  # HH:MM; null: no reminder; left out: as it was
    time_zone: str = Field(default="", max_length=64)


class PeptideLog(BaseModel):
    id: int
    date: str
    time: str | None
    name: str
    amount: float
    unit: PeptideUnit
    site: PeptideSite
    site_label: str
    note: str
    created_at: str


class PeptideSummary(BaseModel):
    """One peptide over all time: when it was first and last logged, and the person's own schedule."""

    name: str
    count: int
    first: str
    last: str
    last_amount: float
    last_unit: PeptideUnit
    last_site: PeptideSite
    every_days: int | None
    next: str | None  # `last` plus `every_days`; None without a schedule
    remind_at: str | None  # HH:MM on that day; None: no reminder


class PeptideList(BaseModel):
    logs: list[PeptideLog]  # oldest first: by date, then time (no time last), then entry order
    peptides: list[PeptideSummary]  # last logged first
    show: bool  # the Today card shows: something was logged once


class PeptideNames(BaseModel):
    peptides: list[PeptideSummary]
