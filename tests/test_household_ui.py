"""Settings → Household (design note 44 §2.1; ``js/views/household.js``) and the household line on the Pantry sheet."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
SW = (STATIC / "sw.js").read_text(encoding="utf-8")
VIEW = (STATIC / "js" / "views" / "household.js").read_text(encoding="utf-8")
SETTINGS = (STATIC / "js" / "views" / "settings.js").read_text(encoding="utf-8")
PANTRY = (STATIC / "js" / "views" / "pantry.js").read_text(encoding="utf-8")
MOCK_PANTRY = (STATIC / "js" / "mock" / "pantry.js").read_text(encoding="utf-8")


def test_the_script_is_loaded_and_kept_offline() -> None:
    scripts = re.findall(r'<script src="([^"]+)"', INDEX)
    assert scripts.index("js/views/settings.js") < scripts.index("js/views/household.js") < scripts.index("js/main.js")
    assert "'/js/views/household.js'," in SW


def test_the_section_shows_only_on_a_server_with_accounts() -> None:
    assert ('<section class="card settings-section" id="set-household" data-title="Household" aria-labelledby="set-household-h" '
            "hidden>") in INDEX
    assert "const show = await KH.household.render($('#set-household-body'));" in SETTINGS
    assert "renderHousehold().catch(" in SETTINGS
    assert "if (MOCK || isDevice()) { clear(body); return false; }" in VIEW  # not in the demo or the iPhone app
    assert "if (err && err.status === 404) { clear(body); return false; }" in VIEW  # AUTH_MODE=none


def test_the_words_say_what_is_shared_and_what_is_not() -> None:
    assert "Each person keeps their own food log, profile and lab results." in VIEW
    assert "Their own food log is not changed." in VIEW
    assert "It works once, for 2 days." in VIEW
    for action in ("household.created", "household.joined", "household.left", "household.member_removed", "household.role_changed",
                   "household.invite_created", "household.invite_cancelled"):
        assert f"'{action}':" in SETTINGS


def test_the_kitchen_wall_block() -> None:
    """Owners make and remove the household's Kitchen Wall tokens; the token is shown once; the words say what the wall never sees."""
    assert "request('GET', '/api/household/kitchen-tokens'" in VIEW
    assert "It never sees anyone\\'s food log, profile or lab results." in VIEW
    assert "It is not shown again." in VIEW and "if (owner && res.enabled) {" in VIEW
    assert "The wall that uses it stops working at once." in VIEW
    assert "request('PUT', '/api/household/menu', { show }" in VIEW and "'Show my recipes on the menu'" in VIEW  # each person's own choice
    for action in ("kitchen_token.created", "kitchen_token.removed", "kitchen.changed"):
        assert f"'{action}':" in SETTINGS


def test_no_html_is_built_from_text() -> None:
    assert "innerHTML" not in VIEW and "insertAdjacentHTML" not in VIEW


def test_the_pantry_says_when_it_is_shared() -> None:
    assert "Shared with everyone in ${house}." in PANTRY
    assert "household: null, photos_wanted: 0 }; }, // the demo has no household" in MOCK_PANTRY


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_view_parses() -> None:
    subprocess.run(["node", "--check", str(STATIC / "js" / "views" / "household.js")], check=True)


def test_homes_in_settings_and_the_pantry() -> None:
    """Homes (design note 47): owners add, rename, reorder and remove homes; anyone sets where the household is; the pantry shows
    one home at a time when there are two or more, and a new item goes in the home shown."""
    assert "request('GET', '/api/household/homes'" in VIEW and "request('PUT', '/api/household/days', body" in VIEW
    assert "Each home has its own pantry." in VIEW
    assert "Days you have not set are at the main home." in VIEW
    assert "if (res.homes.length > 1) {" in VIEW and "if (owner && res.homes.length < 10) {" in VIEW
    assert "request('GET', '/api/household/homes', undefined, { noQueue: true })" in PANTRY
    assert "if (manyHomes()) items = items.filter((it) => it.home_id === st.home);" in PANTRY
    assert "else if (isNew && st.home != null) payload.home_id = st.home;" in PANTRY


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_pantry_view_parses() -> None:
    subprocess.run(["node", "--check", str(STATIC / "js" / "views" / "pantry.js")], check=True)
