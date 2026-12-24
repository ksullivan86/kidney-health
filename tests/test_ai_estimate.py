"""The AI's own estimate of a dish that is in no food list (owner, 2026-12-24): a meal photo and Describe a meal."""
from __future__ import annotations

from types import SimpleNamespace

from app.ai import features, prompts, schemas

STEW = {"calories_kcal": 310, "protein_g": 22, "carbs_g": 24, "sodium_mg": 780}


def test_an_estimate_is_a_food_draft_for_the_whole_portion():
    draft = features.estimate_draft("Meat and vegetable stew", 300, schemas.NutritionEstimate(**STEW))
    assert draft["name"] == "Meat and vegetable stew" and draft["brand"] == "AI estimate"
    assert (draft["serving_desc"], draft["serving_g"]) == ("1 portion (about 300 g)", 300)
    assert draft["nutrients"]["calories_kcal"] == 310 and draft["nutrients"]["sodium_mg"] == 780
    assert draft["nutrients"]["potassium_mg"] is None  # not given is unknown, never zero


def test_a_value_no_food_can_have_is_left_empty():
    draft = features.estimate_draft("Soup", 100, schemas.NutritionEstimate(calories_kcal=310, sodium_mg=500_000))
    assert draft["nutrients"]["sodium_mg"] is None and draft["nutrients"]["calories_kcal"] == 310


def test_no_estimate_still_gives_a_draft_to_fill_in():
    draft = features.estimate_draft("Soup", None, None)
    assert draft["serving_g"] is None and set(draft["nutrients"].values()) == {None}


def test_an_extra_nutrient_does_not_lose_the_photo():
    item = {"name": "Stew", "search": "stew", "grams_estimate": 300, "confidence": "medium", "nutrition": {**STEW, "magnesium_mg": 3}}
    answer = schemas.PlateAnswer.model_validate({"status": "ok", "items": [item]})
    assert answer.items[0].nutrition.calories_kcal == 310


def test_an_answer_without_an_estimate_is_still_read():
    item = {"name": "Stew", "search": "stew", "grams_estimate": 300, "confidence": "medium"}
    assert schemas.PlateAnswer.model_validate({"status": "ok", "items": [item]}).items[0].nutrition is None


def test_only_the_photo_and_the_described_meal_ask_for_an_estimate():
    asking = {task for task, line in prompts.TASK_LINES.items() if prompts.ESTIMATE_LINE in line}
    assert asking == {"parse_meal", "plate"}


def test_the_answer_gets_room_when_the_model_has_it():
    def body(limit: int = 1500) -> dict:
        return {"max_tokens": limit, "messages": [{"role": "user", "content": [{"type": "text", "text": "x"}, {"type": "image_url"}]}]}

    cfg = SimpleNamespace(preset_def=SimpleNamespace(token_field="max_tokens"), context_tokens=32_768)
    assert features.with_estimate_room(cfg, body())["max_tokens"] == features.ESTIMATE_MAX_TOKENS
    assert features.with_estimate_room(cfg, body(8000))["max_tokens"] == 8000
    cfg.context_tokens = 4096
    assert features.with_estimate_room(cfg, body())["max_tokens"] == 1500
