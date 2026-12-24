"""Feed Me plans a day for people without kidney disease (bug audit, 2026-12-24)."""
from __future__ import annotations

import fixtures as fx

from app import brand
from app.guidance import planner
from app.guidance import rules as R


def test_a_day_plan_in_the_general_edition_reaches_the_calorie_goal(monkeypatch):
    monkeypatch.setattr(brand, "EDITION", "general")
    foods = fx.real_foods()
    goals = {"calories_kcal": 2400, "protein_g": {"min": 56}, "sodium_mg": 2300, "potassium_mg": {"min": 3400}, "fiber_g": {"min": 34}}
    plan = planner.plan_day(fx.context(food_map=foods, targets=goals, dialysis="none", diabetes="none", day=(), history=(), saved=()))
    by_id = {f.id: f for f in foods.values()}
    items = [(by_id[i["food_id"]], i["servings"]) for m in plan["meals"] for i in m["items"]]
    assert 0.9 * 2400 <= sum(f.kcal * q for f, q in items) <= 1.1 * 2400
    assert all(q <= R.GENERAL_PORTION_MAX for _, q in items)
    assert sum(f.na * q for f, q in items) <= 2300
