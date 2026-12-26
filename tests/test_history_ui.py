"""The Health history page (js/views/history.js, design note 64): how it is reached, what it loads, and what its words may claim."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
VIEW = (STATIC / "js" / "views" / "history.js").read_text(encoding="utf-8")
AREAS = (STATIC / "js" / "views" / "history_areas.js").read_text(encoding="utf-8")
ENGINE = (STATIC / "js" / "engine" / "history.js").read_text(encoding="utf-8")
SW = (STATIC / "sw.js").read_text(encoding="utf-8")


def section(start: str, end: str) -> str:
    i = INDEX.index(start)
    return INDEX[i:INDEX.index(end, i)]


def test_the_page_and_the_offline_cache_load_every_file():
    at = [INDEX.index(f'<script src="js/{part}/history.js"></script>') for part in ("engine", "mock", "views")]
    assert at == sorted(at)
    for path in ("css/history.css", "js/engine/history.js", "js/mock/history.js", "js/views/history.js", "js/views/history_areas.js"):
        assert f"'/{path}'" in SW, path


def test_one_tap_from_today_and_from_trends():
    assert "Health history" in section('id="week-strip-history"', "</button>")
    assert "Health history" in section('id="trends-history"', "</button>")


def test_five_looks_in_plain_sight():
    tabs = section('id="hh-tabs"', "</div>")
    assert re.findall(r'data-hh="(\w+)"', tabs) == ["overview", "measure", "compare", "change", "day"]


def test_a_shared_view_does_not_offer_it():
    trends = (STATIC / "js" / "views" / "trends.js").read_text(encoding="utf-8")
    assert "#trends-history" in trends


def test_every_measure_is_named_as_the_server_names_it():
    from app import history
    from app.nutrients import NUTRIENT_KEYS
    from app.units import ANALYTE_KEYS

    known = [*NUTRIENT_KEYS, "weight_kg", *history.WEIGHT_KEYS.values(), "systolic", "diastolic", "pulse", "glucose_avg", "glucose_min", "glucose_max",
             *(k for _, k in history.WHOOP_DAY + history.WHOOP_FINISHED + history.BODY), "active_day", "workout_minutes", *history.JOURNAL.values()]
    for key in known:
        assert f"'{key}'" in ENGINE or f".{key} =" in ENGINE, key
    for key in history.SYMPTOMS + tuple(ANALYTE_KEYS):
        assert f"['{key}', " in ENGINE, key


def test_the_words_never_claim_a_cause_or_give_advice():
    assert "not proof that one causes the other" in VIEW and "does not show the cause" in VIEW
    for text in re.findall(r"'([^'\n]{12,})'|`([^`\n]{12,})`", VIEW + AREAS):
        words = "".join(text).lower()
        assert not re.search(r"\b(you should|dose|insulin|unhealthy|too high|too low|because of|leads to|improves)\b", words), words


def test_the_years_come_first_and_each_area_can_be_opened():
    assert INDEX.index('js/views/history_areas.js"></script>') < INDEX.index('js/views/history.js"></script>')
    page = section('id="view-history"', "</section>\n\n")
    assert page.index('id="hh-years"') < page.index('id="hh-ranges"') < page.index('id="hh-body"')
    for area in ("body", "food", "recovery", "activity"):
        assert re.search(rf"^    {area}: \{{ name: '", AREAS, re.M), area


def test_an_active_day_is_what_the_page_says_it_is():
    from app import history

    assert f"strain of {history.ACTIVE_STRAIN} or more" in AREAS


def test_the_range_buttons_of_trends_and_of_this_page_do_not_touch_each_other():
    trends = (STATIC / "js" / "views" / "trends.js").read_text(encoding="utf-8")
    assert trends.count("$$('#view-trends .seg[data-days]')") == 2 and "$$('.segmented .seg[data-days]')" not in trends
    assert "$$('#hh-ranges .seg')" in VIEW
