"""Fixes from the owner's first look at Feed Me on the lab server and the iPhone (2026-12-18)."""
from pathlib import Path

JS = Path(__file__).resolve().parents[1] / "app" / "static"
WELCOME = (JS / "js" / "views" / "welcome.js").read_text(encoding="utf-8")
ADD = (JS / "js" / "views" / "add.js").read_text(encoding="utf-8")
SCALE = (JS / "js" / "views" / "scale.js").read_text(encoding="utf-8")
CSS = (JS / "css" / "add.css").read_text(encoding="utf-8")


def test_setup_step_3_moves_on_once_the_phone_is_paired() -> None:
    server = WELCOME[WELCOME.index("function stepServer()"):WELCOME.index("function stepDone()")]
    assert "watchPairing();" in server
    assert "S.check({ force: true })" in server
    assert "k.state === 'both' || k.state === 'add_only'" in server
    assert "stepConnected(k)" in server and "welcome-connected-next" in server
    done = WELCOME[WELCOME.index("function stepDone()"):]
    assert "stopWatching();" in done.split("\n")[1]


def test_the_rating_pill_has_no_kidney_words_in_the_general_edition() -> None:
    assert "(KH.brand && KH.brand.edition === 'general') ? 'Nothing to watch' : 'Kidney-friendly'" in ADD


def test_the_or_in_amount_box_keeps_a_usable_width() -> None:
    assert ".amount-row input { flex: 1 1 6em; min-width: 5em; }" in CSS
    assert "max-width: 60%" in CSS


def test_the_scale_says_why_it_keeps_connecting_and_names_the_app() -> None:
    assert "under ${KH.brand ? KH.brand.name : 'Kidney Health'}." in SCALE
    assert "slow: 'Still connecting." in SCALE and "const SLOW_MS = 15000;" in SCALE
    assert "st.waitSince = null;" in SCALE


def test_feed_me_shows_no_kidney_words_on_fixed_screen_text() -> None:
    index = (JS / "index.html").read_text(encoding="utf-8")
    main = (JS / "js" / "main.js").read_text(encoding="utf-8")
    assert 'data-general-text="Not medical advice. Check targets and limits with your doctor or dietitian."' in index
    assert '<span data-general-text="doctor or dietitian">nephrologist or renal dietitian</span>' in index
    assert 'data-general-text="The app does not suggest targets then: your care team sets them."' in index
    assert "for (const el of document.querySelectorAll('[data-general-text]')) el.textContent = el.dataset.generalText;" in main
    for name in ("ai.js", "ask.js", "ask-voice.js", "reminders.js", "settings.js"):
        view = (JS / "js" / "views" / name).read_text(encoding="utf-8")
        assert "tap Kidney Health" not in view and "your Kidney Health server" not in view, name
