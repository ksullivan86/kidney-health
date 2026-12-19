"""Fixes from the accessibility audit of the web app and the iPhone app (both use these files).

Source checks, one per fix, so the bug does not come back. The measuring is done in a browser by
``tools/e2e/a11y.py`` (the tab bar at a 195 px window and with 200 % text, field errors tied to their field, one h1 per
screen) and ``tools/e2e/device_mode.py`` (Run the setup again has Close; the first start has none).
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"


def read(*parts: str) -> str:
    return STATIC.joinpath(*parts).read_text(encoding="utf-8")


INDEX = read("index.html")
BASE = read("css", "base.css")


def test_tab_bar_shows_only_icons_where_the_words_do_not_fit() -> None:
    # WCAG 1.4.10 and 1.4.4: at 200 % zoom (195 px) or 200 % text the six words pushed Profile off the screen.
    assert re.search(r"@media \(max-width: 719\.98px\) \{\s*\.tablist \{ container: tabbar / inline-size; \}", BASE)
    rule = BASE[BASE.index("@container tabbar (max-width: 18.5rem)"):]
    rule = rule[:rule.index("\n}\n")]
    assert "min-width: 24px" in rule  # WCAG 2.5.8
    assert ".tab > span { position: absolute; width: 1px;" in rule  # still the tab's name for screen readers
    for tab in ("today", "add", "plan", "kitchen", "ask", "profile"):
        button = INDEX[INDEX.index(f'id="tab-{tab}"'):]
        button = button[:button.index("</button>")]
        assert 'class="tab-icon"' in button and re.search(r"<span>[A-Z][\w ]+</span>", button)


def test_tabs_come_after_the_header_buttons() -> None:
    # WCAG 2.4.3: Tab went from the skip link to the bottom bar, then back up to the header buttons.
    header = INDEX[INDEX.index('<header class="topbar">'):INDEX.index("</header>")]
    assert header.index('id="settings-open"') < header.index('<nav class="tabs"')
    desktop = BASE[BASE.index("@media (min-width: 720px) {"):]
    assert "order: -1" in desktop[:desktop.index("\n}\n")] and ".brand { order: -2; }" in desktop[:desktop.index("\n}\n")]


def test_labs_filter_shrinks_with_the_window() -> None:
    css = read("css", "labs.css")
    assert ".labs-filter { flex-direction: row; flex-wrap: wrap;" in css
    assert ".labs-filter select { width: auto; min-width: min(180px, 100%); max-width: 100%; }" in css


def test_weight_and_blood_pressure_errors_point_to_their_field() -> None:
    # WCAG 3.3.1, as Profile does it.
    body = read("js", "views", "body.js")
    show = body[body.index("const showError = (box, text, field = null) =>"):]
    show = show[:show.index("\n  };\n")]
    assert "field.setAttribute('aria-invalid', 'true')" in show and "old.removeAttribute('aria-invalid')" in show
    assert "[...ids, box.id].join(' ')" in show
    for call in ("showError(wError, res.error, wValue)", "'Choose when it was taken.', wCtx)", "'Choose the date.', wDate)",
                 "showError(bError, res.errors[bad[0]], bad[1])", "'Choose when it was taken.', bCtx)", "'Choose the date.', bDate)"):
        assert call in body


def test_entry_servings_error_is_under_the_field() -> None:
    add = read("js", "views", "add.js")
    assert "toast('Servings must be" not in add
    assert "KH.forms.fieldError(entryServings, message, entryServings.closest('.stepper'))" in add
    assert "KH.forms.clearFieldErrors(entryForm)" in add


def test_sync_now_says_one_line() -> None:
    settings = read("js", "views", "settings.js")
    assert "h('div', { id: 'set-server-changes' })" in settings and "h('div', { id: 'set-server-sync' })" in settings
    assert "h('p', { class: 'sr-only', id: 'set-server-sync-live', role: 'status' })" in settings


def test_fewer_repeated_announcements() -> None:
    assert "els.live.textContent = 'Answer received.'" not in read("js", "views", "ask.js")
    assert 'id="ask-thread" role="log"' in INDEX
    today = read("js", "views", "today.js")
    assert "if (dateLabel.textContent !== label) dateLabel.textContent = label;" in today
    assert today.count("dateLabel.textContent =") == 1
    assert "if (weekLabel.textContent !== weekText) weekLabel.textContent = weekText;" in read("js", "views", "plan.js")


def test_settings_sections_have_one_region_each() -> None:
    for body in ("set-devices-body", "set-lists-body", "set-reminders-body"):
        assert f'<div id="{body}" class="settings-body"></div>' in INDEX


def test_every_screen_has_an_h1() -> None:
    for name in ("today", "add", "plan", "trends", "ask", "profile", "labs", "visit", "notes", "settings", "admin"):
        section = INDEX[INDEX.index(f'<section id="view-{name}"'):]
        assert "<h1" in section[:section.index("<h2") if "<h2" in section else len(section)], name


def test_setup_from_settings_can_be_closed() -> None:
    welcome = read("js", "views", "welcome.js")
    assert "function open({ fromSettings = false } = {})" in welcome and "closable ? closeButton() : null" in welcome
    assert "KH.welcome.open({ fromSettings: true })" in read("js", "views", "settings.js")
    assert "KH.welcome.open()" not in read("js", "views", "settings.js")


def test_plan_days_are_list_items() -> None:
    plan = read("js", "views", "plan.js")
    assert "h('article', { class: `plan-day" not in plan
    assert "const card = h('div', { class: `plan-day" in plan and "role: 'listitem' });" in plan
    assert '<div id="plan-grid" class="plan-grid" role="list"' in INDEX
