"""Profile: changes that are not saved yet are shown and kept (static checks of the page, the view and the styles)."""
from __future__ import annotations

from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"


def test_the_save_row_says_when_changes_are_not_saved():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    row = html[html.index('id="btn-save-profile"'):html.index('id="profile-form-error"')]
    assert 'id="profile-unsaved"' in row and 'role="status"' in row and "hidden" in row
    assert "Your changes are not saved yet." in row
    css = (STATIC / "css" / "profile.css").read_text(encoding="utf-8")
    rule = css[css.index(".profile-form.unsaved > .form-actions"):]
    assert "position: sticky" in rule and "--tabbar-h" in rule  # in view, above the phone's tab bar


def test_unsaved_changes_are_marked_and_kept_when_profile_opens_again():
    js = (STATIC / "js" / "views" / "profile.js").read_text(encoding="utf-8")
    assert "profileForm.addEventListener('input', () => setUnsaved(true))" in js
    assert "profileForm.addEventListener('change', () => setUnsaved(true))" in js
    # a suggestion fills the boxes without saving: it counts as a change
    fill = js.index("They are not saved yet.'")
    assert "setUnsaved(true)" in js[fill:fill + 200]
    # the saved values are filled in again only when nothing waits to be saved; a save or a fresh load clears the mark
    assert "if (!unsaved) renderProfile();" in js
    assert "else { renderTargetsReview(); renderTargetsStale(); }" in js  # a new lab result still offers its review
    render = js[js.index("function renderProfile()"):js.index("let unsaved = false")]
    assert "setUnsaved(false)" in render


def test_the_iphone_app_says_when_the_profile_stays_on_the_phone():
    """Targets saved in the app reach the web app only with a token both ways. Profile says so when that is not the case."""
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert 'id="profile-phone-only"' in html and html.index('id="profile-phone-only"') < html.index('id="profile-form"')
    js = (STATIC / "js" / "views" / "profile.js").read_text(encoding="utf-8")
    block = js[js.index("const PHONE_ONLY"):js.index("router.register('profile'")]
    for state in ("not_paired", "add_only", "old_server", "waiting"):
        assert f"{state}:" in block
    assert "kept on this iPhone only" in block and "The iPhone app, both ways" in block
    assert "!KH.flags.DEVICE" in block  # never in the web app
    assert "_sample === true" in block  # not for the sample data
    assert "renderPhoneOnly()" in js[js.index("router.register('profile'"):]
