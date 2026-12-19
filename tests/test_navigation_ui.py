"""Getting around the long screens: the "On this page" row, the order of Today, and the Settings chips on a phone."""
from __future__ import annotations

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
JUMP = (STATIC / "js" / "views" / "jumpbar.js").read_text(encoding="utf-8")
BODY = (STATIC / "js" / "views" / "body.js").read_text(encoding="utf-8")
BASE_CSS = (STATIC / "css" / "base.css").read_text(encoding="utf-8")
SETTINGS_CSS = (STATIC / "css" / "settings.css").read_text(encoding="utf-8")


def test_the_jump_bar_script_is_loaded_and_cached_for_offline_use():
    assert '<script src="js/views/jumpbar.js"></script>' in INDEX
    assert "'/js/views/jumpbar.js'" in (STATIC / "sw.js").read_text(encoding="utf-8")


def test_every_part_the_jump_bar_names_is_on_the_page():
    ids = re.findall(r"\['[^']+', '#([a-z0-9-]+)'\]", JUMP)
    assert len(ids) >= 19  # the Kitchen has its own menu instead (design note 55)
    for part in ids:
        assert f'id="{part}"' in INDEX, part
    for view in ("today", "plan", "trends", "profile"):
        assert re.search(rf"\b{view}: \[", JUMP) and f'id="view-{view}"' in INDEX


def test_the_jump_bar_is_a_labelled_nav_that_stays_under_the_header_and_hides_when_it_has_little_to_offer():
    assert "'aria-label': 'On this page'" in JUMP and "h('nav'" in JUMP
    assert "prefers-reduced-motion" in JUMP  # no smooth scrolling for people who ask for less motion
    assert re.search(r"\.jumpbar \{\s*position: sticky; top: calc\(var\(--topbar-h, 57px\) \+ env\(safe-area-inset-top, 0px\)\)", BASE_CSS)
    assert "bar.hidden = found.length < MIN_CHIPS" in JUMP and "MIN_CHIPS = 3" in JUMP


def test_today_puts_meal_ideas_and_the_meals_right_after_the_daily_status():
    order = [INDEX.index(f'id="{i}"') for i in ("status-heading", "guidance-today", "meals", "symptoms-today", "body-today", "week-strip")]
    assert order == sorted(order)


def test_a_weight_over_the_alarm_or_a_flagged_reading_is_still_named_at_the_top_of_today():
    assert INDEX.index('id="projected-alerts"') < INDEX.index('id="body-pointer"') < INDEX.index('id="status-heading"')
    assert 'id="body-pointer" class="alerts" role="status" aria-live="polite" hidden' in INDEX
    fn = BODY[BODY.index("function renderPointer"):BODY.index("function renderToday")]
    assert "over_alarm" in fn and "flagged.length" in fn and "See weight and blood pressure" in fn
    assert "box.hidden = !lines.length" in fn
    assert "renderPointer([], null);" in BODY  # cleared while another day loads


def test_settings_chips_are_one_sticky_row_on_a_phone_and_rows_wrap():
    phone = SETTINGS_CSS[SETTINGS_CSS.index("@media (max-width: 719px)"):]
    assert "position: sticky" in phone and "flex-wrap: nowrap" in phone and "overflow-x: auto" in phone
    assert re.search(r"@media \(max-width: 560px\) \{\s*\.device, \.invite \{ flex-wrap: wrap; \}", SETTINGS_CSS)
