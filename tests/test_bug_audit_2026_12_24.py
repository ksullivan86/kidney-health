"""The bug audit of both food apps (owner, 2026-12-24: "can we run an audit on the meal apps for bugs"): one test per fix."""
from __future__ import annotations

from pathlib import Path

import pytest

from app import brand, periods, shopping_lists, targets
from app.guidance import rules as R
from app.guidance.vectors import good_source_term, is_high, make_food, protein_quality, renal_level

JS = Path(__file__).resolve().parents[1] / "app" / "static" / "js"
INDEX = (JS.parent / "index.html").read_text(encoding="utf-8")


def js(name: str) -> str:
    return (JS / name).read_text(encoding="utf-8")


def food(name: str = "Bean", category: str = "Vegetables", grams: float = 90, flags: tuple[str, ...] = (), **nutrients: float):
    return make_food(id=1, name=name, category=category, serving_desc="1", serving_g=grams, nutrients=nutrients, flags=flags)


# ---- Feed Me ranks food for people without kidney disease


def test_the_general_edition_does_not_mark_food_down_for_potassium_or_phosphorus(monkeypatch):
    monkeypatch.setattr(brand, "EDITION", "general")
    assert renal_level(900, 400, 10, additive=True) == "green"
    assert renal_level(10, 10, 900, False) != "green"  # sodium still counts
    assert not is_high(R.K, 900) and not is_high(R.P, 900) and is_high(R.NA, 900)
    f = food(flags=("avoid_ckd", "phosphate_additive"), potassium_mg=950, fiber_g=6)
    assert not f.avoid and not f.additive
    assert good_source_term([(f, 1.0)]) == 2 * R.GOOD_SOURCE_BONUS[1]
    assert good_source_term([(food(sat_fat_g=5), 1.0)]) == -R.GENERAL_SAT_FAT_PENALTY


def test_the_kidney_edition_keeps_its_rules(monkeypatch):
    monkeypatch.setattr(brand, "EDITION", "kidney")
    assert renal_level(900, 10, 10, False) == "red" and is_high(R.K, 900)
    f = food(flags=("avoid_ckd", "phosphate_additive"))
    assert f.avoid and f.additive
    assert protein_quality(20, 100, 400) != {}


def test_a_garlic_clove_is_not_the_vegetable_of_a_meal():
    assert food("Garlic", grams=3, carbs_g=1).role == "extra"
    assert food("Broccoli", grams=78, carbs_g=6).role == "veg_fruit"
    assert "Number(serving_g) < SEASONING_MAX_G" in js("engine/guidance/rules.js")


# ---- targets


def test_calcium_without_an_age_is_an_amount_to_reach_not_a_limit():
    s = targets.suggest_from_records({"weight_kg": 70, "ckd_stage": "none", "dialysis": "none", "diabetes": "none"}, [], "2026-12-24")
    assert s["targets"]["calcium_mg"] == {"min": 1000}


def test_the_profile_form_keeps_amounts_to_reach_apart_from_limits():
    profile = js("views/profile.js")
    assert "hi == null && (noKidneyDisease() || GOAL_KEYS.has(key))) targets[key] = { min: lo };" in profile
    for key in ("potassium_mg", "phosphorus_mg", "fluid_ml"):
        assert f'data-range-min="{key}"' in INDEX and f'data-range-max="{key}"' in INDEX
        assert f'data-target="{key}"' not in INDEX  # one box turned "at least 2,600" into "at most 2,600"


def test_a_meal_has_no_carbohydrate_warning_without_diabetes():
    assert "if (mealCarbs && perMeal && day.meals && day.meals[meal]) {" in js("core.js")


def test_a_day_plan_in_the_general_edition_reaches_the_calorie_goal(monkeypatch):
    from app.guidance import planner

    from .guidance import fixtures as fx

    monkeypatch.setattr(brand, "EDITION", "general")
    foods = fx.real_foods()
    goals = {"calories_kcal": 2400, "protein_g": {"min": 56}, "sodium_mg": 2300, "potassium_mg": {"min": 3400}, "fiber_g": {"min": 34}}
    plan = planner.plan_day(fx.context(food_map=foods, targets=goals, dialysis="none", diabetes="none", day=(), history=(), saved=()))
    by_id = {f.id: f for f in foods.values()}
    items = [(by_id[i["food_id"]], i["servings"]) for m in plan["meals"] for i in m["items"]]
    assert 0.9 * 2400 <= sum(f.kcal * q for f, q in items) <= 1.1 * 2400
    assert all(q <= R.GENERAL_PORTION_MAX for _, q in items)
    assert sum(f.na * q for f, q in items) <= 2300


# ---- trends


def test_the_period_summary_shows_amounts_to_reach():
    days = {"2026-12-01": {"fiber_g": 30.0}, "2026-12-02": {"fiber_g": 10.0}}
    s = periods.summarize_period("2026-12-01", "2026-12-07", days, {"fiber_g": {"min": 28}, "sodium_mg": 2000})
    assert s["goals"] == {"fiber_g": {"target": 28, "average": 20, "fraction": 0.71, "days_reached": 1, "unknown_days": 0}}
    assert set(s["nutrients"]) == {"sodium_mg"}
    assert "sum.goals" in js("views/trends.js")


def test_the_general_edition_has_no_kidney_words_under_the_summary(monkeypatch):
    monkeypatch.setattr(brand, "EDITION", "general")
    assert periods.summary_notes("none", [], None) == [periods.NOTE_GENERAL]


# ---- smaller ones


@pytest.mark.parametrize("name,aisle", [("Peanut butter", "pantry"), ("Butter", "dairy"), ("Cream of wheat", "pantry"), ("Ice cream", "frozen")])
def test_the_aisle_of_a_name_with_butter_or_cream_in_it(name, aisle):
    assert shopping_lists.aisle_for(name) == aisle


def test_a_new_pantry_item_starts_with_one_pack():
    assert "place: 'cupboard', packs: 1," in js("views/pantry.js")


def test_reading_a_pack_or_label_has_its_own_ai_ticks():
    scan = js("scan.js")
    assert scan.count("KH.ai.aiSwitch('photos')") == 2 and "KH.ai.photoAi()" in scan


def test_a_photo_answer_scrolls_into_view_and_planned_foods_say_so():
    ai = js("views/ai.js")
    assert ai.count("showAnswer();") == 2 and "as planned. Mark them eaten on Today" in ai


def test_a_recipe_page_starts_with_its_name():
    recipes = js("views/recipes.js")
    assert "page.append(back, titleRow, h('div', { class: 'recipe-layout' }, side, main));" in recipes
