"""Several days at once build the candidate pools once (``planner.PoolOrder``): every day's pools are exactly
:func:`planner.build_pools`'s, whatever the 2 days before and the day hold, and a whole plan is the same with and without it."""
from __future__ import annotations

import random
from dataclasses import replace

import fixtures as fx
import pytest

from app.guidance import planner
from app.guidance.score import habit_stats, today_stats
from app.guidance.state import Prefs


@pytest.fixture(scope="module")
def real_foods():
    return fx.real_foods()


def _ctx(real_foods, prefs=None):
    liked = sorted(real_foods)[::37]
    prefs = prefs or Prefs(food_pref={fid: ("like" if i % 2 else "less") for i, fid in enumerate(liked)},
                           like_categories=frozenset({"Fruits"}), less_categories=frozenset({"Snacks"}),
                           exclude_food_ids=frozenset(sorted(real_foods)[5:9]))
    history = tuple(fx.hist(real_foods[fid], f"2026-10-0{1 + i % 4}", "lunch") for i, fid in enumerate(sorted(real_foods)[::11]))
    return fx.context(food_map=real_foods, targets=fx.STAGE4_TARGETS, day=(), history=history, saved=(fx.SAVED_MEAL,), prefs=prefs)


@pytest.mark.parametrize("prefs", [None, Prefs()])
def test_every_day_has_the_pools_build_pools_gives(real_foods, prefs):
    ctx = _ctx(real_foods, prefs)
    habit0 = habit_stats(ctx)
    order = planner.PoolOrder(ctx, habit0)
    size = planner.pool_size_of(ctx)
    ids = sorted(real_foods)
    rnd = random.Random(39)
    for _ in range(60):
        prev2 = {fid: rnd.randint(1, 2) for fid in rnd.sample(ids, rnd.randint(0, 40))}
        habit = replace(habit0, prev2=prev2) if prev2 or rnd.random() < 0.5 else habit0
        day = [fx.entry(real_foods[fid], rnd.choice(("breakfast", "lunch", "dinner", "snack"))) for fid in rnd.sample(ids, rnd.randint(0, 8))]
        today = today_stats(day)
        assert order.same_terms(habit)
        assert order.pools(habit, today) == planner.build_pools(ctx, habit, today, size)
    assert not order.same_terms(replace(habit0, days_14={}))  # anything else differs: build_pools is used


def test_a_plan_of_many_days_is_the_same_without_it(real_foods, monkeypatch):
    ctx = _ctx(real_foods)
    logged = [(), (fx.entry(real_foods[3], "breakfast"), fx.entry(real_foods[40], "lunch", status="planned")), (), ()] + [()] * 6
    fast = planner.plan_days(ctx, logged, repeat_meals=("breakfast",), snack=True)
    monkeypatch.setattr(planner.PoolOrder, "same_terms", lambda self, habit: False)
    assert planner.plan_days(ctx, logged, repeat_meals=("breakfast",), snack=True) == fast
