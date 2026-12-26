#!/usr/bin/env python3
"""Generate tests/data/activity_vectors.json: parity vectors for the browser twin of the active-day calorie extra.

    python3 tests/data/gen_activity_vectors.py           # rewrite the file
    python3 tests/data/gen_activity_vectors.py --check   # exit 1 when the committed file is stale

Produced by the server's own code, ``app/activity.py`` (design note 28 §4.2), and replayed by ``node tests/js/run_vectors.mjs``
against ``app/static/js/engine/activity.js``:

* ``constants``: the window, the minimum days, the percentile, the share and ceiling limits;
* ``quiet_cases``: a list of finished days' calories and the usual quiet-day level (or null);
* ``active_cases``: the day's targets and what Today shows, from Whoop or "I was more active today" (note 28 §4.5);
* ``extra_cases``: a setting, a calorie target, the day's Whoop calories and the history, with what Today shows
  (``calorie_extra``) and the raised calorie target.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "activity_vectors.json"
sys.path.insert(0, str(ROOT))

from app import activity as A  # noqa: E402

QUIET = [2100, 2150, 2200, 2250, 2300, 2350, 2400, 2450, 2500, 2550, 2600, 2650, 2700, 2750]  # 14 days, quartile 2250


def quiet_cases() -> list[dict[str, Any]]:
    lists = {
        "none": [],
        "13 days: not enough": QUIET[:13],
        "14 days": QUIET,
        "14 days, unsorted": list(reversed(QUIET)),
        "28 days": QUIET + [v + 25 for v in QUIET],
        "15 days (rank rounds up)": QUIET + [1900],
        "zeros and gaps are not days": QUIET[:13] + [0, None, -5],
        "fractions are not whole kcal": QUIET[:13] + [2222.5],
        "true is not a number": QUIET[:13] + [True],
        "all the same": [2000] * 20,
    }
    return [{"name": k, "history": v, "quiet_kcal": A.quiet_level(v)} for k, v in lists.items()]


def extra_cases() -> list[dict[str, Any]]:
    on = {"enabled": True, "share_pct": 100, "ceiling_kcal": None}
    cases = [
        ("off: nothing", {**on, "enabled": False}, 2000, 3000, QUIET),
        ("on, an active day: all of it", on, 2000, 3000, QUIET),
        ("on, a quiet day: no extra", on, 2000, 2100, QUIET),
        ("on, exactly the quiet level", on, 2000, 2250, QUIET),
        ("half of it", {**on, "share_pct": 50}, 2000, 3000, QUIET),
        ("half, rounding half up to 10", {**on, "share_pct": 50}, 2000, 2260, QUIET),
        ("a third, rounding down", {**on, "share_pct": 33}, 2000, 2264, QUIET),
        ("ceiling", {**on, "ceiling_kcal": 400}, 2000, 3000, QUIET),
        ("ceiling not reached", {**on, "ceiling_kcal": 1000}, 2000, 3000, QUIET),
        ("10 percent and a ceiling", {**on, "share_pct": 10, "ceiling_kcal": 50}, 2000, 4000, QUIET),
        ("waiting for 14 days", on, 2000, 3000, QUIET[:13]),
        ("no Whoop figure", on, 2000, None, QUIET),
        ("a Whoop figure of 0", on, 2000, 0, QUIET),
        ("no calorie target", on, None, 3000, QUIET),
        ("a range target moves both ends", on, {"min": 1800, "max": 2200}, 3000, QUIET),
        ("a range with only a minimum", on, {"min": 1800, "max": None}, 3000, QUIET),
        ("a fractional target", on, 2012.5, 2600, QUIET),
        ("a 28-day history", on, 2000, 3300, QUIET + [v + 25 for v in QUIET]),
    ]
    out = []
    for name, setting, target, burned, history in cases:
        info = A.calorie_extra(setting, target, burned, history)
        out.append({"name": name, "setting": setting, "target": target, "burned": burned, "history": history,
                    "calorie_extra": info, "raised": A.raised(target, info["extra_kcal"]) if info else target})
    return out


def active_cases() -> list[dict[str, Any]]:
    on = {"enabled": True, "share_pct": 100, "ceiling_kcal": None}
    general = {"calories_kcal": 2000, "carbs_g": 250, "carbs_per_meal_g": 60, "protein_g": {"min": 56}, "fat_g": {"min": 45, "max": 75},
               "sat_fat_g": 22, "sugar_g": 50, "fiber_g": {"min": 28}, "sodium_mg": 2300, "potassium_mg": {"min": 2600},
               "calcium_mg": {"min": 1000, "max": 2500}, "fluid_ml": None}
    whoop = A.calorie_extra(on, 2000, 3000, QUIET)
    quiet = A.calorie_extra(on, 2000, 2100, QUIET)
    long_day = A.calorie_extra(on, 2000, 5000, QUIET)
    cases = [
        ("off", {**on, "enabled": False}, general, whoop, 2, False),
        ("on, nothing said and no Whoop", on, general, None, 0, False),
        ("a little more", on, general, None, 1, False),
        ("a lot more", on, general, None, 2, False),
        ("kidney disease: protein stays", on, general, None, 2, True),
        ("Whoop", on, general, whoop, 0, False),
        ("Whoop counts more than what was said", on, general, whoop, 1, False),
        ("what was said counts more than Whoop", on, general, quiet, 1, False),
        ("a very long day: protein by half at most", on, general, long_day, 0, False),
        ("the ceiling holds for what was said", {**on, "ceiling_kcal": 100}, general, None, 2, False),
        ("no calorie target", on, {"protein_g": {"min": 60, "max": 60}, "fat_g": 70}, None, 1, False),
        ("a fractional calorie target", on, {"calories_kcal": 2012.5, "carbs_g": 201.5}, None, 1, False),
        ("a calorie range", on, {"calories_kcal": {"min": 1800, "max": 2200}, "fat_g": 70}, None, 1, False),
        ("no targets at all", on, {}, None, 1, False),
    ]
    out = []
    for name, setting, targets, info, level, kidney in cases:
        day, shown = A.active_day(setting, targets, info, level, kidney)
        out.append({"name": name, "setting": setting, "targets": targets, "whoop": info, "level": level, "kidney": kidney,
                    "day": day, "active_day": shown})
    return out


def build() -> dict[str, Any]:
    return {
        "constants": {"window_days": A.QUIET_WINDOW_DAYS, "min_days": A.QUIET_MIN_DAYS, "percentile": A.QUIET_PERCENTILE,
                      "share_default": A.SHARE_DEFAULT, "share_min": A.SHARE_MIN, "share_max": A.SHARE_MAX,
                      "ceiling_min": A.CEILING_MIN, "ceiling_max": A.CEILING_MAX},
        "quiet_cases": quiet_cases(),
        "extra_cases": extra_cases(),
        "active_cases": active_cases(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if args.check:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print("tests/data/activity_vectors.json is stale: run python3 tests/data/gen_activity_vectors.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
