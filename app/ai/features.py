"""The AI features: what each sends, and what the person gets back (note 04 R3, R7–R9; note 03 R8,
R9; note 06 §4.13). Database reads only through the guidance context and the food search; never a write.

Each feature has a **prepare** step (pure apart from those reads: builds the exact body, the validator
and the judge) and a **judge** step (pure: turns the model's answer into the response). The routes in
:mod:`app.ai.routes` and :mod:`app.vision` run prepare, show it as the dry run or send it, then judge.

* :func:`prepare_next_meal`: modes ``ideas``, ``rerank``, ``swap`` and ``plan`` over the guidance
  engine's candidates (``app.guidance.ai_bridge.candidates_for_ai``); low treatments are never sent.
* :func:`prepare_parse_meal`: "describe a meal" text → phrases with search terms; **pre-filters** first:
  text that may describe a low gets the rule-based "Treating a low" card instead of an AI call (G7),
  red-flag symptoms get the "Get help now" card (G8), and a question about insulin, medicine or supplement
  doses, lab results or a diagnosis gets the "Ask your care team" card (G2, G3): the AI is never given it.
* :func:`prepare_read_label` (``POST /api/vision/label``): printed values only; the server converts
  salt and %DV, runs the additive scan (regex, not AI) and plausibility checks, and returns a Quick-add
  draft the person checks. It never saves.
* :func:`prepare_plate` (``POST /api/vision/plate``): food names and a rough weight; matches come from
  the app's own food search; the model never supplies a nutrient value.
* :func:`prepare_read_lab_report` (``POST /api/ai/read-lab-report``): the printed result lines of a lab report photo,
  copied; :mod:`app.ai.lab_report` keeps only the app's own tests, units and plausible values, as *proposed* rows. It
  runs only on the local AI, keeps no content in the AI activity row and never saves.
* :func:`prepare_read_lab_report_text` (``POST /api/ai/read-lab-report-text``, design note 36): the same for the text of one page
  of a lab report PDF, read in the browser; a value must be written in that text to be kept. Local AI only, no vision model
  needed; the activity row keeps neither the text nor the answer.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import date as _date
from typing import Any, Callable, Mapping

from ..additives import scan as scan_additives
from ..guidance import hypo
from ..guidance.messages import DISCLAIMER
from ..guidance import rules as R
from ..guidance.ai_bridge import candidates_for_ai
from ..guidance.budget import open_slots
from ..guidance.state import GuidanceContext
from ..textclean import clean_text
from . import guard, lab_report, privacy_filter, prompts, receipt, schemas
from .client import ProviderConfig, build_body, shown_headers
from .config import FALLBACK_RULE
from ..imagecheck import CheckedImage

Mode = str
TOKENS_PER_CHAR = 1 / 3.5  # R4 AI_CONTEXT_TOKENS: candidates are trimmed until len(json)/3.5 fits

# --------------------------------------------------------------------------- #
# Pre-filters (G7, G8, and G2/G3 for describe-a-meal)
# --------------------------------------------------------------------------- #

RED_FLAG = re.compile(
    r"\b(chest (?:pain|pressure|tight\w*)|palpitations?|heart (?:racing|pounding)|can'?t breathe|cannot breathe|"
    r"short(?:ness)? of breath|trouble breathing|struggling to breathe|confus\w*|faint\w*|passed out|collaps\w*|"
    r"muscle weakness|(?:sudden|severe) weakness|seizures?|unconscious|can'?t wake|cannot wake|"
    r"slurred speech|face droop\w*|stroke)",
    re.IGNORECASE,
)
RED_FLAG_CARD = {
    "title": "Get help now",
    "lines": [
        "Call 911 (or your local emergency number: 112 in the EU, 999 in the UK, 000 in Australia) now for chest "
        "pain, sudden breathlessness, fainting or collapse, sudden severe weakness, a seizure, new confusion or "
        "someone you cannot wake.",
        "If glucose may be low, treat the low first: potassium never delays treating a low.",
        "For anything else that worries you, call your care team today.",
        "The app's AI was not asked: it does not answer questions about symptoms.",
    ],
    "handbook": "get-help-now",
    "url": "/learn/get-help-now/",
}


MEDICINE_CARD = {
    "title": "Ask your care team",
    "lines": [
        "This app does not answer questions about insulin, medicine or supplement doses, lab results or what a symptom means. "
        "The AI was not asked.",
        "Your care team can answer this. To log the meal, describe only the food, for example \"two eggs and toast\".",
    ],
    "handbook": "medicines/your-medicine-list",
    "url": "/learn/medicines/your-medicine-list/",
}
# Narrower than the names blocklist: an amount asked of a supplement or vitamin. Pills and tablets are left out, because
# glucose tablets treat a low and a question about them must reach the "Treating a low" card, never this one.
_SUPPLEMENT_AMOUNT = re.compile(
    r"\bhow (?:much|many)\b[^.?!]*\b(?:supplements?|vitamins?|capsules?)\b|\b(?:supplements?|vitamins?)\b[^.?!]*\bhow (?:much|many)\b",
    re.IGNORECASE)
_DIAGNOSE = re.compile(r"\bdiagnos\w*", re.IGNORECASE)


def medicine_question(text: str | None) -> str | None:
    """Why describe-a-meal ``text`` asks something the AI must never be given (G2, G3), as a short code, else ``None``:
    the Ask chat's dose check (insulin, doses, binder names, skipping or changing medicine), a supplement amount, lab words
    or a diagnosis. The text is not sent: a dose question is never an AI task, even one the model would refuse."""
    from .chat import dose_reason, lab_words  # chat imports this module

    if not text:
        return None
    code = dose_reason(text)
    if code:
        return code
    folded = guard.fold(text)
    if _SUPPLEMENT_AMOUNT.search(folded):
        return "supplement"
    if lab_words(text):
        return "lab"
    if _DIAGNOSE.search(folded):
        return "diagnose"
    return None


def red_flag(text: str | None) -> bool:
    """G8: free text that may describe an emergency (matched after NFKC and invisible-character removal)."""
    return bool(text) and bool(RED_FLAG.search(guard.fold(text or "")))


def prefilter(text: str | None, dose_g: float) -> dict[str, Any] | None:
    """The cards to show **instead of** calling AI, or ``None`` (G7, G8, G2/G3). The AI is never called when this
    returns a card. "Get help now" and "Treating a low" come first; the "Ask your care team" card is shown only when
    neither is, so nothing sits beside a low's card that could read as a reason to wait."""
    cards = []
    if red_flag(text):
        cards.append(dict(RED_FLAG_CARD))
    low = hypo.prefilter(text, dose_g)
    if low is not None:
        cards.append(low["card"])
    if cards:
        return {"status": "red_flag" if red_flag(text) else "treating_a_low", "cards": cards, "ai_called": False}
    if medicine_question(text):
        return {"status": "medicine_question", "cards": [dict(MEDICINE_CARD)], "ai_called": False}
    return None


# --------------------------------------------------------------------------- #
# Prepared calls
# --------------------------------------------------------------------------- #


@dataclass
class Prepared:
    """Everything one AI call needs: the body is final (the dry run shows exactly this)."""

    feature: str  # next_meal | parse_meal | read_label | plate
    cfg: ProviderConfig
    body: dict[str, Any]
    validator: Callable[[Any], Any]
    judge: Callable[[Any], dict[str, Any]]
    purpose: str = "text"  # consent purpose: text | photos | labs
    vision: bool = False
    mode: str | None = None
    images: list[CheckedImage] = field(default_factory=list)
    fallback: dict[str, Any] | None = None
    trimmed: int = 0  # candidates removed to fit AI_CONTEXT_TOKENS
    notes: list[str] = field(default_factory=list)  # fixed sentences shown under the answer
    keep_response: bool = True  # False: the AI activity row keeps no copy of the model's answer (a lab report is health data)
    local_only: bool = False  # True: the call must be pinned to the private network (checked again before it is built)
    # The text of a lab report page (design note 36): the AI activity row keeps this description (page, line and character counts,
    # SHA-256) in place of the data block, whatever the retention setting, as a photo is kept as its fingerprint.
    hidden_text: dict[str, Any] | None = None
    # Privacy tiers, tier 3 (route ``local_then_cloud``): the same request prepared for the cloud AI, i.e. exactly what route ``cloud``
    # would send. :func:`app.ai.routes.run_call` sends it only if the call above gets an answer that fails the schema or the app's
    # rules (:func:`judge_rejected`), and only for a person who agreed to send this purpose to that host. None on every other route.
    cloud: "Prepared | None" = None

    @property
    def model(self) -> str:
        return str(self.body.get("model", ""))

    def sent_body(self) -> tuple[dict[str, Any], int | None]:
        """The body exactly as it leaves the server, and how many details the privacy filter replaced in it (None for the
        local AI, whose requests the filter never changes). The labels are the same ones the call itself uses."""
        return privacy_filter.preview(self.cfg, self.body)

    def audit_copy(self) -> dict[str, Any]:
        """The request as the AI activity log keeps it, as sent (after the privacy filter for a cloud AI): each image replaced
        by its SHA-256, size and dimensions."""
        body = self.sent_body()[0]
        images = iter(self.images)
        for message in body.get("messages", []):
            content = message.get("content")
            if self.hidden_text is not None and message.get("role") == "user" and isinstance(content, str):
                message["content"] = content.split("<data>", 1)[0] + "<data>[not kept]</data>"
                message["lab_text"] = dict(self.hidden_text)
                continue
            if isinstance(content, list):
                for i, part in enumerate(content):
                    if isinstance(part, dict) and part.get("type") == "image_url":
                        image = next(images, None)
                        content[i] = {"type": "image", **(image.audit_copy() if image else {"image_sha256": None})}
        return body

    def dry_run(self, app_version: str, cloud_consent: bool | None = None) -> dict[str, Any]:
        """R9 step 4: destination, headers without the key, the exact body, the image byte count.

        With a cloud fallback (route ``local_then_cloud``) the answer also says, under ``cloud_fallback``, that a second request
        with the same content may go to the cloud host **only if the local AI is down or its answer fails the app's checks**, and shows that
        request too. ``cloud_consent`` is whether the person already agreed to send this purpose to that host (without it
        nothing is sent there).

        For a provider that is not local the body is shown after the privacy filter, exactly as it is sent, and
        ``privacy_filter`` says how many details were replaced (None for the local AI)."""
        body, replaced = self.sent_body()
        for message in body.get("messages", []):
            content = message.get("content")
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "image_url":
                        url = part["image_url"]["url"]
                        part["image_url"]["url"] = url.split(",", 1)[0] + f",[{len(url.split(',', 1)[1])} base64 characters]"
        out: dict[str, Any] = {
            "dry_run": True,
            "feature": self.feature,
            "mode": self.mode,
            "destination": self.cfg.base.endpoint("chat/completions"),
            "host": self.cfg.host,
            "provider": {"id": self.cfg.id, "label": self.cfg.label, "preset": self.cfg.preset, "scope": self.cfg.scope,
                         "local": self.cfg.local_only},
            "method": "POST",
            "headers": shown_headers(self.cfg, app_version),
            "body": body,
            "image_bytes": sum(len(i.data) for i in self.images),
            "images": [i.audit_copy() for i in self.images],
            "trimmed_candidates": self.trimmed,
            "privacy_filter": None if replaced is None else {"on": True, "replaced": replaced, "text": privacy_filter_text(replaced)},
        }
        if self.cloud is not None:
            second = self.cloud.dry_run(app_version)
            host = self.cloud.cfg.host
            refused = " You have not agreed to send this to that host, so it would not be sent." if cloud_consent is False else ""
            out["cloud_fallback"] = {
                **{k: second[k] for k in ("destination", "host", "provider", "method", "headers", "body", "image_bytes", "images",
                                          "trimmed_candidates", "privacy_filter")},
                "model": self.cloud.model, "consent": cloud_consent, "rule": FALLBACK_RULE,
                "message": f"A second request with the same content may go to {host}, but only if the local AI cannot be reached, "
                           f"takes too long or has an error, or if its answer fails the app's checks. If its answer passes, nothing "
                           f"is sent there.{refused}",
            }
        return out


def privacy_filter_text(replaced: int) -> str:
    """The line "What will be sent?" shows for a cloud AI (note 31)."""
    if replaced == 0:
        return "The privacy filter found no names, places, dates or numbers to take out of this request."
    noun = "detail" if replaced == 1 else "details"
    return (f"The privacy filter replaced {replaced} {noun} (names, places, dates or numbers) with labels such as [PERSON_1]. "
            "You see your own words again in the answer.")


def judge_rejected(verdict: Mapping[str, Any]) -> bool:
    """Did the app's rules reject everything the model answered (the judge's verdict, not the model's own words)?

    This is the second half of "the local answer fails the schema or the app's rules" for the cloud fallback (the first half is the
    validator: a reply that is not the expected JSON). It is true when the judge kept nothing: ``dropped_all`` (every idea or pick
    was dropped, or the model listed none), and for a list of foods (described meal, plate photo) when every item was dropped by
    the text policy. It is false for what the model said itself in a valid answer (``refused``, ``no_fit``: "nothing fits", a label
    that is ``not_a_label`` or ``unreadable``, ``no_food``, an empty list), and for a judge that crashed (``error``): sending the
    same data to a second AI cannot fix a bug in the app."""
    status = str(verdict.get("status", "ok"))
    if status == "dropped_all":
        return True
    return status == "ok" and "items" in verdict and not verdict["items"] and bool(verdict.get("dropped"))


def _estimate_tokens(body: Mapping[str, Any]) -> int:
    return int(len(json.dumps(body, ensure_ascii=False)) * TOKENS_PER_CHAR) + 1


def _fits(cfg: ProviderConfig, body: Mapping[str, Any]) -> bool:
    return _estimate_tokens(body) + cfg.max_tokens <= cfg.context_tokens


class ContextTooSmall(ValueError):
    """Even one candidate does not fit ``AI_CONTEXT_TOKENS``."""


# --------------------------------------------------------------------------- #
# Next meal
# --------------------------------------------------------------------------- #


def prepare_next_meal(ctx: GuidanceContext, cfg: ProviderConfig, *, meal: str, mode: Mode, person: Mapping[str, Any],
                      swap: tuple[Any, float, str | None] | None = None, exclude: frozenset[int] = frozenset()) -> Prepared:
    """Build the next-meal call for ``mode`` from the rule result only (G5, G14).

    ``swap`` = (food vector, servings, purpose) for mode ``swap``. Raises ``ValueError`` for a low
    treatment in swap mode (G7) and :class:`ContextTooSmall` when nothing fits the prompt budget.
    """
    food, servings, purpose = swap if swap is not None else (None, None, None)
    bridge = candidates_for_ai(ctx, meal, mode, food=food, servings=servings, purpose=purpose, exclude=exclude)
    meals_left = list(open_slots(meal, ctx.day))
    trimmed = 0
    while True:
        extra: dict[str, Any] = {}
        if mode == "swap":
            extra = prompts.swap_extra(bridge, food, float(servings or 1.0))
        elif mode == "plan":
            extra = prompts.plan_extra(bridge)
        data = prompts.next_meal_context(bridge, ctx, mode=mode, meal=meal, meals_left=meals_left, person=person, extra=extra)
        schema, validator, judge = _meal_schema(mode, bridge, ctx, meal, cfg)
        task = mode
        body = build_body(cfg, system=prompts.system_prompt(person), user_text=prompts.user_message(task, data, mode=cfg.structured, schema=schema),
                          schema=schema, schema_name=f"kidney_{mode}", mode=cfg.structured)
        if _fits(cfg, body) or mode in ("swap", "plan"):
            break
        if len(bridge["foods"]) <= 1:
            raise ContextTooSmall("the prompt does not fit AI_CONTEXT_TOKENS even with one candidate")
        bridge = {**bridge, "foods": bridge["foods"][:-1]}  # lowest-ranked first (rule order)
        trimmed += 1
    return Prepared(feature="next_meal", cfg=cfg, body=body, validator=validator, judge=judge, mode=mode,
                    fallback=guard.fallback(bridge), trimmed=trimmed, notes=[DISCLAIMER])


def _meal_schema(mode: Mode, bridge: Mapping[str, Any], ctx: GuidanceContext, meal: str, cfg: ProviderConfig):
    label = cfg.label
    if mode == "ideas":
        ids = sorted({int(f["food_id"]) for f in bridge["foods"]} | {int(it["food_id"]) for m in bridge.get("meals", []) for it in m.get("items", [])})
        schema = schemas.ideas_schema(ids, prompts.AI_HANDBOOK_SLUGS)
        validator = schemas.model_validator_for(schemas.IdeasAnswer)
        return schema, validator, lambda ans: guard.judge_ideas(ans.model_dump(), ctx, meal, bridge, provider_label=label, model=cfg.model)
    if mode == "rerank":
        schema = schemas.rerank_schema([f["ref"] for f in bridge["foods"]])
        validator = schemas.model_validator_for(schemas.RerankAnswer)
        return schema, validator, lambda ans: guard.judge_rerank(ans.model_dump(), ctx, meal, bridge, provider_label=label, model=cfg.model)
    if mode == "swap":
        schema = schemas.swap_schema([s["ref"] for s in bridge.get("swaps", [])])
        validator = schemas.model_validator_for(schemas.SwapAnswer)
        return schema, validator, lambda ans: guard.judge_swap(ans.model_dump(), ctx, meal, bridge, provider_label=label, model=cfg.model)
    if mode == "plan":
        plan = bridge.get("plan") or {}
        slots = [s for s in R.SLOT_ORDER if s in plan]
        max_index = max((len(v) for v in plan.values()), default=1) - 1
        schema = schemas.plan_schema(slots, max_index)
        validator = schemas.model_validator_for(schemas.PlanAnswer)
        return schema, validator, lambda ans: guard.judge_plan(ans.model_dump(), ctx, bridge, provider_label=label, model=cfg.model)
    raise ValueError(f"unknown mode {mode!r}")


# --------------------------------------------------------------------------- #
# Describe a meal
# --------------------------------------------------------------------------- #

UNIT_GRAMS = {"g": 1.0, "oz": 28.3495}
UNIT_WORDS = {
    "cup": ("cup", "cups"), "tbsp": ("tbsp", "tablespoon", "tablespoons", "tbs"), "tsp": ("tsp", "teaspoon", "teaspoons"),
    "slice": ("slice", "slices"), "piece": ("piece", "pieces", "medium", "large", "small", "each", "whole"),
    "fl_oz": ("fl oz", "fl. oz", "fluid ounce", "fluid ounces"), "ml": ("ml", "milliliter", "millilitre"),
}
_LEADING = re.compile(r"^\s*(\d+(?:\.\d+)?|\d+\s*/\s*\d+|½|¼|¾|⅓|⅔)\s*(.*)$")
_FRACTIONS = {"½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3}


def serving_quantity(serving_desc: str) -> tuple[float, str] | None:
    """``"1/2 cup (79 g)"`` → ``(0.5, "cup (79 g)")``; None when it does not start with a number."""
    match = _LEADING.match(serving_desc or "")
    if not match:
        return None
    raw, rest = match.group(1).replace(" ", ""), match.group(2).lower()
    if raw in _FRACTIONS:
        qty = _FRACTIONS[raw]
    elif "/" in raw:
        num, den = raw.split("/")
        qty = float(num) / float(den) if float(den) else 0.0
    else:
        qty = float(raw)
    return (qty, rest) if qty > 0 else None


def servings_for(amount: float | None, unit: str, food: Mapping[str, Any]) -> float | None:
    """Servings of ``food`` for an amount, only when the food's serving supports the unit (R3)."""
    if amount is None or amount <= 0:
        return None
    if unit == "serving":
        servings = amount
    elif unit in UNIT_GRAMS:
        grams = float(food.get("serving_g") or 0.0)
        if grams <= 0:
            return None
        servings = amount * UNIT_GRAMS[unit] / grams
    elif unit in UNIT_WORDS:
        quantity = serving_quantity(str(food.get("serving_desc") or ""))
        if quantity is None:
            return None
        qty, rest = quantity
        if not any(rest.startswith(word) for word in UNIT_WORDS[unit]):
            return None
        servings = amount / qty
    else:
        return None
    if not 0.05 <= servings <= 20:
        return None
    return round(servings * 4) / 4 or 0.25


def prepare_parse_meal(cfg: ProviderConfig, text: str, *, search: Callable[[str], list[dict[str, Any]]]) -> Prepared:
    data = prompts.parse_meal_data(text)
    schema = schemas.parse_meal_schema()
    body = build_body(cfg, system=prompts.task_system_prompt(), user_text=prompts.user_message("parse_meal", data, mode=cfg.structured, schema=schema),
                      schema=schema, schema_name="kidney_parse_meal", mode=cfg.structured)
    body = with_estimate_room(cfg, body)

    def judge(answer: schemas.ParseMealAnswer) -> dict[str, Any]:
        if answer.status == "refused":
            return {"status": "refused", "message": guard.REFUSED_TEXT, "items": [], "dropped": []}
        items, dropped = [], []
        for index, item in enumerate(answer.items):
            label_text, why = guard.name_policy(item.text, schemas.MAX_NAME_CHARS)
            query, why2 = guard.name_policy(item.search, schemas.MAX_NAME_CHARS)
            if label_text is None or query is None:
                dropped.append({"index": index, "reason": f"text_policy:{why or why2}"})
                continue
            matches = []
            for food in search(query)[:3]:
                matches.append({"food": food, "servings": servings_for(item.amount, item.unit, food)})
            items.append({"text": label_text, "search": query, "amount": item.amount, "unit": item.unit, "matches": matches,
                          "estimate": estimate_draft(query, item.grams_estimate, item.nutrition)})
        return {"status": "ok", "items": items, "dropped": dropped,
                "notice": "AI split your text into foods; pick the right match for each one. Nothing is logged until you add it."}

    return Prepared(feature="parse_meal", cfg=cfg, body=body, validator=schemas.model_validator_for(schemas.ParseMealAnswer), judge=judge)


# --------------------------------------------------------------------------- #
# Photos
# --------------------------------------------------------------------------- #

FDA_DAILY_VALUES = {"sodium": ("sodium_mg", 2300.0), "potassium": ("potassium_mg", 4700.0),
                    "phosphorus": ("phosphorus_mg", 1250.0), "calcium": ("calcium_mg", 1300.0)}  # 21 CFR 101.9(c)(8)(iv)
SODIUM_PER_SALT = 1000.0 / 2.5  # mg sodium per g salt (EU labels give salt; sodium = salt ÷ 2.5)
LABEL_NOTICE = "Read by AI from your photo. Check every number against the label before saving."
PLATE_BANNER = ("AI estimate from a photo. In studies, portion estimates were off by about a third and too small for big "
                "plates. Weigh or measure when it matters, and do not dose insulin from this alone.")
ESTIMATE_BRAND = "AI estimate"  # shown with the food wherever it is listed
ATWATER = {"carbs_g": 4.0, "protein_g": 4.0, "fat_g": 9.0}
PHOTO_TOKENS = 3_000  # one photo at the app's largest size, rounded up
ESTIMATE_MAX_TOKENS = 3_000  # eight dishes with eleven numbers each
ENERGY_TOLERANCE = 0.20
ENERGY_SLACK_KCAL = 20.0
# Per-serving values above these are implausible on a real label (mg).
MG_CEILINGS = {"sodium_mg": 10_000.0, "potassium_mg": 6_000.0, "phosphorus_mg": 3_000.0, "calcium_mg": 3_000.0}


def estimate_draft(name: str, grams: float | None, nutrition: schemas.NutritionEstimate | None) -> dict[str, Any]:
    """The AI's estimate of one dish as a food the person can add when no food in their list fits (owner, 2026-12-24): the whole
    portion is one serving. Numbers that cannot be true are left out as unknown, never corrected. Without a weight or without
    calories the person fills in the rest."""
    grams = float(grams) if grams else None
    values: dict[str, float | None] = nutrition.model_dump() if nutrition is not None else dict.fromkeys(schemas.LABEL_NUTRIENTS)
    for key, ceiling in MG_CEILINGS.items():
        if values[key] is not None and values[key] > ceiling:  # type: ignore[operator]
            values[key] = None
    if grams:
        if (values["calories_kcal"] or 0.0) > 9.0 * grams:  # pure fat is 9 kcal a gram (the Atwater factor above)
            values["calories_kcal"] = None
        for key in ("protein_g", "fat_g", "sat_fat_g", "carbs_g", "fiber_g", "sugar_g"):
            if (values[key] or 0.0) > grams:
                values[key] = None
    for part, whole in (("sat_fat_g", "fat_g"), ("fiber_g", "carbs_g"), ("sugar_g", "carbs_g")):
        if values[part] is not None and values[whole] is not None and values[part] > values[whole]:  # type: ignore[operator]
            values[part] = None
    nutrients: dict[str, float | None] = {k: None if v is None else round(float(v), 1) for k, v in values.items()}
    nutrients["fluid_ml"] = None
    whole_g = round(grams) if grams else None
    return {"name": name, "brand": ESTIMATE_BRAND, "serving_desc": f"1 portion (about {whole_g} g)" if whole_g else "1 portion",
            "serving_g": whole_g or None, "nutrients": nutrients, "checks": label_checks(values, grams)}


def with_estimate_room(cfg: ProviderConfig, body: dict[str, Any]) -> dict[str, Any]:
    """Room for the nutrition estimates in the answer, when the model's window has it."""
    field = cfg.preset_def.token_field
    # A photo counts as a picture (PHOTO_TOKENS), not by the length of its base64 text.
    parts = [m["content"] for m in body["messages"]]
    texts = [p if isinstance(p, str) else "".join(x.get("text", "") for x in p) for p in parts]
    asked = int(sum(map(len, texts)) * TOKENS_PER_CHAR) + (PHOTO_TOKENS if any(not isinstance(p, str) for p in parts) else 0)
    if body[field] < ESTIMATE_MAX_TOKENS and asked + ESTIMATE_MAX_TOKENS <= cfg.context_tokens:
        body[field] = ESTIMATE_MAX_TOKENS
    return body


def image_part(image: CheckedImage) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(image.data).decode("ascii")


def _vision_body(cfg: ProviderConfig, task: str, schema: Mapping[str, Any], name: str, image: CheckedImage,
                 data: Any | None = None) -> dict[str, Any]:
    return build_body(cfg, system=prompts.task_system_prompt(), user_text=prompts.user_message(task, data, mode=cfg.structured, schema=schema),
                      images=[image_part(image)], schema=schema, schema_name=name, mode=cfg.structured, vision=True)


def label_checks(values: Mapping[str, float | None], serving_g: float | None) -> list[dict[str, str]]:
    """Plausibility (R3): Atwater energy within 20 % + 20 kcal; grams not above the serving weight;
    per-serving mineral ceilings."""
    checks = []
    kcal = values.get("calories_kcal")
    parts = [values.get(k) for k in ATWATER]
    if kcal is not None and all(p is not None for p in parts):
        computed = sum(float(values[k] or 0.0) * f for k, f in ATWATER.items())
        if abs(computed - kcal) > ENERGY_TOLERANCE * max(kcal, computed) + ENERGY_SLACK_KCAL:
            checks.append({"code": "energy_mismatch",
                           "message": "The calories do not match the fat, carbohydrate and protein; check those numbers."})
    if serving_g:
        grams = sum(float(values.get(k) or 0.0) for k in ("fat_g", "carbs_g", "protein_g", "fiber_g"))
        grams -= float(values.get("fiber_g") or 0.0)  # fibre is part of carbohydrate on US labels
        if grams > serving_g * 1.05:
            checks.append({"code": "grams_exceed_serving", "message": "The grams add up to more than the serving weighs; check the serving size."})
    for key, ceiling in MG_CEILINGS.items():
        v = values.get(key)
        if v is not None and v > ceiling:
            checks.append({"code": f"implausible:{key}", "message": f"{key.split('_')[0].capitalize()} looks too high for one serving; check mg against g."})
    return checks


def label_draft(answer: schemas.LabelAnswer) -> dict[str, Any]:
    """Note 03 R8 step 4 + note 04 R3: scale, salt → sodium, %DV → mg (estimated), additive scan, checks.

    The ``draft`` has the shape of ``POST /api/foods`` (``FoodCreate``); ``needs`` lists the fields the
    person must fill in before it can be saved (``name``, ``serving_g``), ``from_photo`` the fields the
    AI read (the UI marks them), ``estimated`` the values worked out from % Daily Value or salt. Saving
    is the person's ordinary ``POST /api/foods``, which scans the **confirmed** ingredient text again."""
    if answer.status != "ok":
        message = ("This does not look like a nutrition label." if answer.status == "not_a_label"
                   else "The label could not be read; try a sharper photo with less glare.")
        return {"status": answer.status, "message": message, "draft": None}
    values: dict[str, float | None] = answer.per_serving.model_dump()
    from_photo = [k for k, v in values.items() if v is not None]
    estimated: list[str] = []
    checks: list[dict[str, str]] = []
    serving_g = answer.serving_g
    serving_text = clean_text(answer.serving_text, max_len=60)
    # The serving is the AI-read number every saved value depends on, so it is marked like the nutrients
    # (review L8): "from photo" when read (a description built from the read weight counts), "estimated"
    # when it falls back to 100 g / 100 mL below.
    serving_read = bool(serving_g) or bool(serving_text)
    if answer.basis in ("per_100g", "per_100ml"):
        unit = "g" if answer.basis == "per_100g" else "ml"
        if serving_g:
            factor = serving_g / 100.0
            values = {k: (None if v is None else v * factor) for k, v in values.items()}
            checks.append({"code": "scaled", "message": f"The label lists values per 100 {unit}; they were scaled to one serving of {serving_g:g} {unit}."})
        else:
            serving_g = 100.0
            serving_text = f"100 {unit}"
            serving_read = False
            estimated += ["serving_desc", "serving_g"]
            checks.append({"code": "per_100", "message": f"No serving size was read, so the food is saved per 100 {unit}."})
    salt = answer.salt_g
    if values.get("sodium_mg") is None and salt is not None:
        factor = (serving_g / 100.0) if answer.basis != "per_serving" and answer.serving_g else 1.0
        values["sodium_mg"] = salt * factor * SODIUM_PER_SALT
        estimated.append("sodium_mg")
        checks.append({"code": "sodium_from_salt", "message": "Sodium was worked out from salt (salt ÷ 2.5)."})
    if answer.basis == "per_serving":
        for name, (key, dv) in FDA_DAILY_VALUES.items():
            pct = getattr(answer.percent_dv, name)
            if values.get(key) is None and pct is not None:
                values[key] = pct / 100.0 * dv
                estimated.append(key)
                checks.append({"code": f"estimated:{key}",
                               "message": f"{name.capitalize()} was estimated from the % Daily Value ({pct:g} % of {dv:g} mg)."})
    if values.get("potassium_mg") is None:
        checks.append({"code": "potassium_unknown", "message": "Potassium is not on this label; it is saved as unknown, not zero."})
    checks += label_checks(values, serving_g)
    name = clean_text(answer.product_name, max_len=200)
    ingredients = clean_text(answer.ingredients_text, max_len=4000, keep_newlines=True)
    additives = scan_additives(None, ingredients, name)
    for f in additives.findings:
        checks.append({"code": f"additive:{f.kind}", "message": f"The ingredients list {f.name}; saving keeps the warning "
                       "if it is still in the ingredients you confirm."})
    nutrients = {k: (None if v is None else round(float(v), 1)) for k, v in values.items()}
    nutrients["fluid_ml"] = None
    draft = {
        "name": name or "",
        "brand": None,
        "category": None,
        "serving_desc": serving_text or (f"1 serving ({serving_g:g} g)" if serving_g else "1 serving"),
        "serving_g": round(float(serving_g), 1) if serving_g else None,
        "nutrients": nutrients,
        # No flags from the model's reading: saving runs the additive scan on the ingredient text the person
        # confirmed (note 04 §9.2); ``checks`` already tells them what the scan found in the text as read.
        "flags": [],
        "kidney_notes": None,
        "ingredients_text": ingredients,
    }
    if serving_read:
        from_photo += ["serving_desc"] + (["serving_g"] if draft["serving_g"] is not None else [])
    needs = [field for field, missing in (("name", not draft["name"]), ("serving_g", draft["serving_g"] is None)) if missing]
    return {"status": "ok", "draft": draft,
            "from_photo": from_photo + (["name"] if name else []) + (["ingredients_text"] if ingredients else []),
            "estimated": estimated, "needs": needs, "checks": checks, "notice": LABEL_NOTICE}


def prepare_read_label(cfg: ProviderConfig, image: CheckedImage) -> Prepared:
    schema = schemas.read_label_schema()
    body = _vision_body(cfg, "read_label", schema, "nutrition_label", image)

    # The route adds ``provider`` ({id, label, model, host}) to every answer (note 03 R8 step 5).
    return Prepared(feature="read_label", cfg=cfg, body=body, validator=schemas.model_validator_for(schemas.LabelAnswer),
                    judge=label_draft, purpose="photos", vision=True, images=[image])


FRONT_NOTICE = "Read by AI from your photo. Check the name and the pack size against the pack before saving."
# Printed units to the two the pantry counts in. Fixed, exact conversions (NIST Handbook 44, Appendix C): 1 oz = 28.349523125 g,
# 1 lb = 453.59237 g, 1 US fl oz = 29.5735295625 mL.
_NET_TO_BASE = {"g": ("g", 1.0), "kg": ("g", 1000.0), "oz": ("g", 28.349523125), "lb": ("g", 453.59237),
                "ml": ("ml", 1.0), "l": ("ml", 1000.0), "fl_oz": ("ml", 29.5735295625)}
MAX_PACK = 100_000.0  # grams or millilitres in one pack: above this the amount is left for the person to type


def pack_amount(net_amount: float | None, net_unit: str) -> tuple[float | None, str | None]:
    """A printed net amount in grams or millilitres, or (None, None) when there is none to use."""
    if net_amount is None or net_unit not in _NET_TO_BASE:
        return None, None
    unit, factor = _NET_TO_BASE[net_unit]
    amount = round(float(net_amount) * factor, 1)
    return (amount, unit) if 0 < amount <= MAX_PACK else (None, None)


def front_draft(answer: schemas.FrontAnswer) -> dict[str, Any]:
    """The front of a pack as the person will check it (design note 45): the name, the brand, and the pack size in grams or
    millilitres. The model copies what is printed; the conversion from ounces or pounds is done here. Nothing is saved."""
    if answer.status != "ok":
        message = ("This does not look like the front of a food pack." if answer.status == "not_a_pack"
                   else "The pack could not be read; try a sharper photo with less glare.")
        return {"status": answer.status, "message": message, "front": None}
    name = clean_text(answer.product_name, max_len=200)
    brand = clean_text(answer.brand, max_len=200)
    text = clean_text(answer.net_text, max_len=120)
    amount, unit = pack_amount(answer.net_amount, answer.net_unit)
    front = {"name": name or "", "brand": brand, "pack_text": text, "pack_amount": amount, "pack_unit": unit, "count": answer.count}
    from_photo = [k for k in ("name", "brand", "pack_text", "pack_amount", "count") if front[k] not in (None, "")]
    return {"status": "ok", "front": front, "from_photo": from_photo, "needs": [] if front["name"] else ["name"],
            "notice": FRONT_NOTICE}


def prepare_read_front(cfg: ProviderConfig, image: CheckedImage) -> Prepared:
    """The front of a pack (``POST /api/vision/label?side=front``). It is the label feature's second photo, so it runs by the
    same switch, consent, route and limits, and its activity rows are ``read_label`` rows."""
    schema = schemas.read_front_schema()
    body = _vision_body(cfg, "read_front", schema, "pack_front", image)
    return Prepared(feature="read_label", cfg=cfg, body=body, validator=schemas.model_validator_for(schemas.FrontAnswer),
                    judge=front_draft, purpose="photos", vision=True, images=[image])


class LocalOnlyRequired(ValueError):
    """A local-only feature was given a provider that is not pinned to the private network."""


def prepare_read_lab_report(cfg: ProviderConfig, image: CheckedImage) -> Prepared:
    """A photo of a lab report: the printed lines of the app's own tests, copied by the model and checked in code.

    The report can show a name, a date of birth and record numbers that cannot be removed from the image, so ``cfg`` must
    be the local AI pinned to the private network (``cfg.local_only``); anything else is refused here, whatever the caller
    resolved. Nothing the model says is kept in the AI activity row (only the photo's fingerprint is)."""
    if not cfg.local_only:
        raise LocalOnlyRequired("a lab report photo is read only by the local AI")
    schema = schemas.lab_report_schema()
    body = _vision_body(cfg, "lab_report", schema, "lab_report", image)
    return Prepared(feature="read_lab_report", cfg=cfg, body=body, validator=schemas.model_validator_for(schemas.LabReportAnswer),
                    judge=lab_report.judge, purpose="labs", vision=True, images=[image], keep_response=False, local_only=True)


def lab_text_lines(text: str) -> list[str]:
    """The lines of a PDF page's text as they are sent: each line's spaces collapsed, control and invisible characters removed by
    :func:`app.textclean.clean_text`, empty lines dropped."""
    lines = []
    for raw in text.splitlines():
        line = clean_text(raw, max_len=lab_report.MAX_TEXT_CHARS)
        if line:
            lines.append(line)
    return lines


def prepare_read_lab_report_text(cfg: ProviderConfig, text: str, *, page: int | None = None) -> Prepared:
    """The text of one page of a lab report PDF, read in the browser (design note 36): the result lines of the app's own tests,
    copied by the model and checked in code, first against the text itself (:func:`app.ai.lab_report.judge_text`: a value that
    is not written in the text is dropped).

    The same rules as a lab report photo: ``cfg`` must be the local AI pinned to the private network, nothing the model says is
    kept in the AI activity row, and neither is the text (its length and SHA-256 only). Raises :class:`ContextTooSmall` when
    the text does not fit the local AI's prompt budget. ``page`` is not sent; it only names the page in the activity row."""
    if not cfg.local_only:
        raise LocalOnlyRequired("the text of a lab report is read only by the local AI")
    lines = lab_text_lines(text)
    sent = "\n".join(lines)
    schema = schemas.lab_report_schema()
    body = build_body(cfg, system=prompts.task_system_prompt(),
                      user_text=prompts.user_message("lab_report_text", {"lines": lines}, mode=cfg.structured, schema=schema),
                      schema=schema, schema_name="lab_report", mode=cfg.structured)
    if cfg.preset_def.temperature is not None:
        body["temperature"] = 0.0  # copying, as for a photo
    if not _fits(cfg, body):
        raise ContextTooSmall("the page's text does not fit AI_CONTEXT_TOKENS")
    digest = hashlib.sha256(sent.encode("utf-8")).hexdigest()
    return Prepared(feature="read_lab_report_text", cfg=cfg, body=body, validator=schemas.model_validator_for(schemas.LabReportAnswer),
                    judge=lambda answer: lab_report.judge_text(answer, sent), purpose="labs", keep_response=False, local_only=True,
                    hidden_text={"page": page, "lines": len(lines), "characters": len(sent), "text_sha256": digest})


def prepare_plate(cfg: ProviderConfig, image: CheckedImage, *, search: Callable[[str], list[dict[str, Any]]],
                  note: str | None = None) -> Prepared:
    """``note``: what the person adds about the meal (owner, 2026-12-20: "describe plate"), such as "brown rice, I ate half".
    It goes to the model as data, cleaned like any typed text, and only when there is one."""
    schema = schemas.plate_schema()
    body = with_estimate_room(cfg, _vision_body(cfg, "plate", schema, "plate_photo", image, prompts.plate_data(note)))

    def judge(answer: schemas.PlateAnswer) -> dict[str, Any]:
        if answer.status != "ok" or not answer.items:
            message = "No food was recognised in this photo." if answer.status == "no_food" else "The AI was not sure what is in this photo; search for the foods instead."
            return {"status": answer.status if answer.status != "ok" else "no_food", "message": message, "items": [], "banner": PLATE_BANNER}
        items, dropped = [], []
        for index, item in enumerate(answer.items):
            name, why = guard.name_policy(item.name, schemas.MAX_NAME_CHARS)
            query, why2 = guard.name_policy(item.search, schemas.MAX_NAME_CHARS)
            if name is None or query is None:
                dropped.append({"index": index, "reason": f"text_policy:{why or why2}"})
                continue
            grams = item.grams_estimate
            candidates = []
            for food in search(query)[:3]:
                servings = servings_for(grams, "g", food) if grams else None
                candidates.append({"food": food, "servings": servings})
            items.append({"name": name, "search": query, "grams_estimate": None if grams is None else round(grams),
                          "portion_text": None if grams is None else f"about {round(grams):d} g", "confidence": item.confidence,
                          "ticked": item.confidence != "low", "candidates": candidates,
                          "estimate": estimate_draft(name, grams, item.nutrition)})
        return {"status": "ok", "items": items, "dropped": dropped, "banner": PLATE_BANNER,
                "notice": "AI estimate from a photo. Check each food and amount before you add it."}

    return Prepared(feature="plate", cfg=cfg, body=body, validator=schemas.model_validator_for(schemas.PlateAnswer),
                    judge=judge, purpose="photos", vision=True, images=[image])


RECIPE_PHOTO_NOTICE = "Copied by AI from a photo. Check each line and step before you save it."
NOT_RECIPE = "This photo does not look like a recipe. Take a photo of the page with the ingredients."
RECIPE_UNSURE = "The AI could not read this recipe. Try a sharper photo in good light, or paste the ingredients."


def recipe_photo_judge(answer: schemas.RecipePhotoAnswer) -> dict[str, Any]:
    """The copied recipe, cut to what the recipe import keeps (``app.recipe_import.parse``): a name, the servings it makes, at
    most 60 ingredient lines and 20 steps. The lines are then read like pasted ingredients (``POST /api/recipe-import/text``),
    so every amount and food match is the app's own, never the model's."""
    from ..recipe_import import parse as RP  # the recipe import imports nothing of the AI

    lines, lines_cut = RP.ingredient_lines([RP.normalise_line(x) for x in answer.ingredients])
    lines = [line for line in lines if not RP.is_heading(line)]
    if answer.status != "ok" or not lines:
        status = answer.status if answer.status != "ok" else "unsure"
        return {"status": status, "message": NOT_RECIPE if status == "not_recipe" else RECIPE_UNSURE, "recipe": None,
                "notice": RECIPE_PHOTO_NOTICE}
    steps, steps_cut = RP.steps_of(list(answer.steps))
    name = RP.text_of(answer.name or "")[:RP.MAX_NAME_CHARS] or None
    servings = answer.servings if answer.servings is not None and answer.servings <= RP.MAX_SERVINGS_MADE else None
    return {"status": "ok", "recipe": {"name": name, "servings_made": servings, "lines": lines, "lines_cut": lines_cut,
                                       "steps": steps, "steps_cut": steps_cut}, "notice": RECIPE_PHOTO_NOTICE}


def prepare_recipe_photo(cfg: ProviderConfig, image: CheckedImage) -> Prepared:
    """A photo of a recipe (owner, 2026-12-19): its words copied, then read by the app like pasted ingredients. A cookbook page
    is not private, so it follows the photos route and the person's choice like a label photo."""
    schema = schemas.recipe_photo_schema()
    body = _vision_body(cfg, "recipe_photo", schema, "recipe_photo", image)
    if cfg.preset_def.temperature is not None:
        body["temperature"] = 0.0  # copying
    return Prepared(feature="recipe_photo", cfg=cfg, body=body, validator=schemas.model_validator_for(schemas.RecipePhotoAnswer),
                    judge=recipe_photo_judge, purpose="photos", vision=True, images=[image])


RECIPE_TEXT_NOTICE = "Copied by AI from the web page. Check each line against the page."
NOT_RECIPE_PAGE = "This page does not look like a recipe. Try another one, or paste the ingredients."
PAGE_UNSURE = "The AI could not find the recipe on this page. Try another one, or paste the ingredients."


def recipe_text_judge(answer: schemas.RecipePhotoAnswer) -> dict[str, Any]:
    out = recipe_photo_judge(answer)
    out["notice"] = RECIPE_TEXT_NOTICE
    if out["status"] != "ok":
        out["message"] = NOT_RECIPE_PAGE if out["status"] == "not_recipe" else PAGE_UNSURE
    return out


def prepare_recipe_text(cfg: ProviderConfig, words: str) -> Prepared:
    """The words of a public recipe page (:mod:`app.recipe_import.search`), copied like a photo of one. Nothing about the person goes."""
    schema = schemas.recipe_photo_schema()
    data = prompts.recipe_text_data(words)
    while True:
        body = build_body(cfg, system=prompts.task_system_prompt(),
                          user_text=prompts.user_message("recipe_text", data, mode=cfg.structured, schema=schema),
                          schema=schema, schema_name="recipe_text", mode=cfg.structured)
        if _fits(cfg, body) or len(data["page"]) <= 10:
            break
        data["page"] = data["page"][: len(data["page"]) * 3 // 4]  # the end of a long page is comments
    if cfg.preset_def.temperature is not None:
        body["temperature"] = 0.0  # copying
    return Prepared(feature="recipe_text", cfg=cfg, body=with_estimate_room(cfg, body),
                    validator=schemas.model_validator_for(schemas.RecipePhotoAnswer), judge=recipe_text_judge, purpose="text",
                    keep_response=False)


RECIPE_LINES_NOTICE = "AI chose the food or the weight of some lines. They are marked. Look at them before you save."
LINES_UNSURE = "The AI could not read these lines. Choose the foods yourself, or leave them out."


def recipe_lines_judge(answer: schemas.RecipeLinesAnswer, count: int) -> dict[str, Any]:
    """The lines the AI read, each at most once. A name is plain words only and a weight has to be one a recipe can have. The app
    looks the food up in its own list (``js/views/recipe_import.js``), so no number of the food is ever the model's."""
    from ..recipe_import import parse as RP

    def name(text: str | None) -> str | None:
        return " ".join(re.sub(r"[^\w%&'’ -]", " ", RP.text_of(text or "")).split())[:schemas.MAX_NAME_CHARS] or None

    lines: dict[int, dict[str, Any]] = {}
    for x in answer.lines if answer.status == "ok" else []:
        food, closest = name(x.food), name(x.closest)
        if not 1 <= x.n <= count or x.n in lines or not (food or closest):
            continue
        grams = round(x.grams, 1) if x.grams is not None and 0 < x.grams <= schemas.MAX_FILL_GRAMS else None
        lines[x.n] = {"n": x.n, "food": food or closest, "closest": closest if food and closest != food else None, "grams": grams or None}
    if not lines:
        return {"status": "dropped_all", "message": LINES_UNSURE, "lines": [], "notice": None}  # the cloud AI is asked next, where allowed
    return {"status": "ok", "lines": [lines[n] for n in sorted(lines)], "notice": RECIPE_LINES_NOTICE}


def prepare_recipe_lines(cfg: ProviderConfig, lines: Sequence[str], makes: float | None) -> Prepared:
    """Only the ingredient lines the app was not sure of go (owner, 2026-12-26: "maybe there can also be a local and cloud Ai help?")."""
    schema = schemas.recipe_lines_schema(len(lines))
    body = build_body(cfg, system=prompts.task_system_prompt(),
                      user_text=prompts.user_message("recipe_lines", prompts.recipe_lines_data(lines, makes), mode=cfg.structured, schema=schema),
                      schema=schema, schema_name="recipe_lines", mode=cfg.structured)
    if cfg.preset_def.temperature is not None:
        body["temperature"] = 0.0
    return Prepared(feature="recipe_lines", cfg=cfg, body=with_estimate_room(cfg, body),
                    validator=schemas.model_validator_for(schemas.RecipeLinesAnswer), judge=lambda answer: recipe_lines_judge(answer, len(lines)),
                    purpose="text")


MENU_PHOTO_NOTICE = "Copied by AI from your menu photo. Check the note, then read the meal photo."
NOT_MENU = "This photo does not look like a menu. Take a photo or a screenshot of the dish on the menu."
MENU_UNSURE = "The AI could not read this menu. Try a sharper photo, or type what the menu says."


def menu_photo_judge(answer: schemas.MenuPhotoAnswer) -> dict[str, Any]:
    """Each dish and its description as one line for the meal photo's note ("Tell the AI more"), cut to the note's length. The
    person taps the dish they ate (one dish fills in by itself), and the note is then sent with the meal photo like typed
    text, so they see and can change every word first."""
    dishes, seen = [], set()
    for item in answer.dishes if answer.status == "ok" else []:
        dish = " ".join(item.dish.split())
        desc = " ".join((item.description or "").split())
        if not dish or dish.lower() in seen:
            continue
        seen.add(dish.lower())
        text = f"{dish}: {desc}" if desc else dish
        dishes.append({"dish": dish, "text": text[:prompts.PLATE_NOTE_CHARS].rstrip()})
    if not dishes:
        status = answer.status if answer.status != "ok" else "unsure"
        return {"status": status, "dishes": [], "message": NOT_MENU if status == "not_menu" else MENU_UNSURE}
    return {"status": "ok", "dishes": dishes, "notice": MENU_PHOTO_NOTICE}


def prepare_menu_photo(cfg: ProviderConfig, image: CheckedImage) -> Prepared:
    """A photo of a menu item, read before the meal photo (owner, 2026-12-20). A menu is not private, so it follows the photos
    route and the person's choice like a plate photo."""
    schema = schemas.menu_photo_schema()
    body = _vision_body(cfg, "menu_photo", schema, "menu_photo", image)
    if cfg.preset_def.temperature is not None:
        body["temperature"] = 0.0  # copying
    return Prepared(feature="menu_photo", cfg=cfg, body=body, validator=schemas.model_validator_for(schemas.MenuPhotoAnswer),
                    judge=menu_photo_judge, purpose="photos", vision=True, images=[image])


PANTRY_PHOTO_NOTICE = "Read by your own AI from a photo. Check each one before you add it."


def prepare_pantry_photo(cfg: ProviderConfig, image: CheckedImage, *, search: Callable[[str], list[dict[str, Any]]]) -> Prepared:
    """A photo of a shelf, fridge or freezer (design note 41 §8): the foods seen, each with up to three of the person's own foods
    that match its search name. Nothing is saved; the person walks through the list and adds what they want.

    A shelf can show a prescription label with a name, so ``cfg`` must be the local AI pinned to the private network
    (``cfg.local_only``), and nothing the model says is kept in the AI activity row (only the photo's fingerprint is)."""
    if not cfg.local_only:
        raise LocalOnlyRequired("a photo of the pantry is read only by the local AI")
    schema = schemas.pantry_photo_schema()
    body = _vision_body(cfg, "pantry_photo", schema, "pantry_photo", image)

    def judge(answer: schemas.PantryPhotoAnswer) -> dict[str, Any]:
        if answer.status != "ok" or not answer.items:
            message = ("No food was found in this photo." if answer.status != "unsure"
                       else "The AI was not sure what is in this photo. Add the items yourself instead.")
            return {"status": "no_food" if answer.status == "ok" else answer.status, "message": message, "items": [], "dropped": [],
                    "notice": PANTRY_PHOTO_NOTICE}
        items, dropped, seen = [], [], set()
        for index, item in enumerate(answer.items):
            name, why = guard.name_policy(item.name, schemas.MAX_NAME_CHARS)
            query, why2 = guard.name_policy(item.search, schemas.MAX_NAME_CHARS)
            if name is None or query is None:
                dropped.append({"index": index, "reason": f"text_policy:{why or why2}"})
                continue
            if name.casefold() in seen:
                dropped.append({"index": index, "reason": "repeated"})
                continue
            seen.add(name.casefold())
            candidates = [{"id": f.get("id"), "name": f.get("name"), "brand": f.get("brand"), "serving_g": f.get("serving_g")}
                          for f in search(query)[:3]]
            amount, unit = pack_amount(item.net_amount, item.net_unit)
            items.append({"name": name, "search": query, "count": item.count, "opened": item.opened, "confidence": item.confidence,
                          "pack": {"amount": amount, "unit": unit} if amount is not None else None,
                          "ticked": item.confidence != "low", "candidates": candidates})
        return {"status": "ok", "items": items, "dropped": dropped, "notice": PANTRY_PHOTO_NOTICE}

    return Prepared(feature="pantry_photo", cfg=cfg, body=body, validator=schemas.model_validator_for(schemas.PantryPhotoAnswer),
                    judge=judge, purpose="photos", vision=True, images=[image], keep_response=False, local_only=True)


def prepare_receipt_photo(cfg: ProviderConfig, image: CheckedImage, *, search: Callable[[str], list[dict[str, Any]]]) -> Prepared:
    """A photo of a receipt (design note 53 step 4): the food lines with their prices, each with up to three of the person's own
    foods that match (:func:`app.ai.receipt.judge`). Nothing is saved. A receipt can show a card number or a name, so ``cfg`` must
    be the local AI pinned to the private network, and nothing the model says is kept in the AI activity row."""
    if not cfg.local_only:
        raise LocalOnlyRequired("a receipt is read only by the local AI")
    schema = schemas.receipt_schema()
    body = _vision_body(cfg, "receipt", schema, "receipt", image)
    if cfg.preset_def.temperature is not None:
        body["temperature"] = 0.0  # copying
    return Prepared(feature="receipt", cfg=cfg, body=body, validator=schemas.model_validator_for(schemas.ReceiptAnswer),
                    judge=lambda answer: receipt.judge(answer, search), purpose="photos", vision=True, images=[image],
                    keep_response=False, local_only=True)


def prepare_receipt_text(cfg: ProviderConfig, text: str, *, search: Callable[[str], list[dict[str, Any]]]) -> Prepared:
    """The text of a receipt, an order email or one page of an invoice PDF (design note 53 step 4), read like a photo, and checked
    against the text first: a price that is not written in it is dropped. Local AI only; neither the text nor the answer is kept
    (its length and SHA-256 only). Raises :class:`ContextTooSmall` when the text does not fit the local AI's prompt budget."""
    if not cfg.local_only:
        raise LocalOnlyRequired("a receipt is read only by the local AI")
    lines = lab_text_lines(text)
    sent = "\n".join(lines)
    schema = schemas.receipt_schema()
    body = build_body(cfg, system=prompts.task_system_prompt(),
                      user_text=prompts.user_message("receipt_text", {"lines": lines}, mode=cfg.structured, schema=schema),
                      schema=schema, schema_name="receipt", mode=cfg.structured)
    if cfg.preset_def.temperature is not None:
        body["temperature"] = 0.0
    if not _fits(cfg, body):
        raise ContextTooSmall("the receipt's text does not fit AI_CONTEXT_TOKENS")
    digest = hashlib.sha256(sent.encode("utf-8")).hexdigest()
    return Prepared(feature="receipt_text", cfg=cfg, body=body, validator=schemas.model_validator_for(schemas.ReceiptAnswer),
                    judge=lambda answer: receipt.judge(answer, search, text=sent), purpose="photos", keep_response=False,
                    local_only=True, hidden_text={"lines": len(lines), "characters": len(sent), "text_sha256": digest})


def person_for(profile: Mapping[str, Any], prefs: Mapping[str, Any], today: _date,
               tastes: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The ``person`` object of meal ideas and Ask. ``tastes`` is :func:`app.guidance.context.explicit_preferences`: what the
    person chose (Like, Less often, Not for me), never what the app learned."""
    return prompts.person_block(profile, prefs, today, tastes)


def search_function(conn: sqlite3.Connection, user_id: int) -> Callable[[str], list[dict[str, Any]]]:
    """The person's own food search (visible foods only), trimmed to what the UI needs."""
    from ..foods import search_foods

    def run(query: str) -> list[dict[str, Any]]:
        rows = search_foods(conn, user_id, query, limit=3)
        keep = ("id", "name", "brand", "category", "source", "serving_desc", "serving_g", "nutrients", "flags", "warnings", "kidney_rating")
        return [{k: f.get(k) for k in keep} for f in rows]

    return run
