"""Performance budget (note 06 §4.12): hardware-independent evaluation counts plus generous bounds
on CPU time (not the clock on the wall: other jobs on the same machine must not fail it), on the real food list and on the 2,000-food synthetic list (5 perturbed copies of
``data/foods.json``), each with 60 days of history and 100 saved meals in SQLite. The scenario is
``scripts/bench_guidance.py``'s (one source); run that script for p50/p95 tables on real hardware."""
from __future__ import annotations

import gc
import importlib.util
import statistics
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _bench():
    spec = importlib.util.spec_from_file_location("bench_guidance", ROOT / "scripts" / "bench_guidance.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


BENCH = _bench()

# Generous bounds (ms, median of 5): about 4× the x86 budget, so a real regression fails and a busy CI
# runner does not. The budget itself (what-fits ≤ 25, swaps ≤ 5, plan-day ≤ 40, insights ≤ 15 ms
# engine time at 2,000 foods) is printed by the bench script.
CPU_MS = {"next-meal": 100.0, "swaps": 50.0, "plan-day": 150.0, "insights/day": 60.0, "insights/period": 60.0,
                 "hypo-options": 50.0}


# GitHub's machines differ, and four test files run at once on each: the slowest took five times as long as a laptop and failed a
# release with no server change (2026-12-27). So a fixed piece of work is timed beside every sample, and a machine that needs longer
# for it than REFERENCE_MS gets that much more room. A fast machine never gets a tighter or a wider bound.
REFERENCE_MS = 32.0


def _reference_ms() -> float:
    start = time.process_time()
    sums: dict[int, float] = {}
    for i in range(200_000):
        sums[i % 997] = sums.get(i % 997, 0.0) + i * 0.5
    return (time.process_time() - start) * 1000.0


def _slowness(reference_samples: list[float]) -> float:
    return max(1.0, statistics.median(reference_samples) / REFERENCE_MS)


def test_only_a_slow_machine_gets_more_time():
    assert _slowness([8.0, 9.0, 10.0]) == 1.0
    assert _slowness([32.0]) == 1.0
    assert _slowness([90.0, 96.0, 500.0]) == 3.0


@pytest.fixture(scope="module", params=[1, 5], ids=["real-827", "synthetic-4135"])
def scenario(request, tmp_path_factory):
    path = tmp_path_factory.mktemp(f"bench{request.param}") / "kidney.db"
    user_id = BENCH.build_database(path, request.param)
    return request.param, path, user_id


def test_evaluation_counts_stay_within_the_budget(scenario):
    copies, path, user_id = scenario
    counts = BENCH.counts(path, user_id)
    assert counts["foods"] == 827 * copies
    assert counts["what_fits_food_evaluations"] <= 4 * counts["eligible"]
    assert counts["plan_food_evaluations"] <= 8000
    assert counts["plan_meal_evaluations"] <= 1500


@pytest.fixture
def only_our_own_garbage():
    """Python's garbage collector looks through every object in the process. After thousands of other tests that is a lot, and the
    time went on the request being measured. This sets those objects aside; what the request itself leaves behind still counts."""
    gc.collect()
    gc.freeze()
    yield
    gc.unfreeze()


def test_requests_stay_well_inside_generous_cpu_time_bounds(scenario, only_our_own_garbage):
    _, path, user_id = scenario
    calls = BENCH.scenario(path, user_id)
    for name, bound in CPU_MS.items():
        calls[name]()  # warm
        samples, reference = [], []
        for _ in range(5):
            reference.append(_reference_ms())
            start = time.process_time()
            calls[name]()
            samples.append((time.process_time() - start) * 1000.0)
        assert statistics.median(samples) < bound * _slowness(reference), (name, samples, reference)


# Planning 60 days at once (design note 23 §12.1): about 2 s for 395 foods and 3 s for 2,000 on a laptop. One run, bounded
# generously so a busy runner passes and a plan that grows faster than one day at a time fails.
PLAN_DAYS_60_MS = {1: 20_000.0, 5: 40_000.0}


def test_sixty_days_plan_within_a_generous_bound(scenario):
    copies, path, user_id = scenario
    calls = BENCH.scenario(path, user_id)
    start = time.process_time()
    plan = calls["plan-days (60 days)"]()
    took = (time.process_time() - start) * 1000.0
    assert len(plan["days"]) == 60 and took < PLAN_DAYS_60_MS[copies], took
    assert len(plan["shopping"]["items"]) < 100  # one line a food: a 60-day list stays readable


def test_synthetic_copies_are_distinct_deterministic_foods():
    a = BENCH.synthetic_foods(3)
    b = BENCH.synthetic_foods(3)
    assert a == b and len(a["foods"]) == 3 * 827
    names = [f["name"] for f in a["foods"]]
    fdc = [f["fdc_id"] for f in a["foods"]]
    assert len(set(names)) == len(names) and len(set(fdc)) == len(fdc)


def test_bench_script_runs_and_reports(tmp_path, capsys):
    out = tmp_path / "bench.json"
    assert BENCH.main(["--runs", "2", "--copies", "1", "--json", str(out), "--max-p95", "10000"]) == 0
    printed = capsys.readouterr().out
    assert "next-meal" in printed and "engine only: plan-day" in printed and "plan-days (60 days)" in printed
    import json

    report = json.loads(out.read_text())
    timings = report["sizes"]["827"]["timings_ms"]
    assert set(CPU_MS) <= set(timings)
    assert BENCH.main(["--runs", "1", "--copies", "1", "--max-p95", "0.0001"]) == 1  # the gate fails loudly
