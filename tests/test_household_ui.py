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


def test_the_section_is_hidden_only_in_the_demo_and_without_accounts() -> None:
    assert ('<section class="card settings-section" id="set-household" data-title="Household: join or invite" aria-labelledby="set-household-h" '
            "hidden>") in INDEX
    assert "const show = await KH.household.render($('#set-household-body'));" in SETTINGS
    assert "renderHousehold().catch(" in SETTINGS
    assert "if (demo()) { clear(body); return false; }" in VIEW  # the iPhone app shows it when its server has households
    assert "if (err && err.status === 404 && !isDevice()) { clear(body); return false; }" in VIEW  # AUTH_MODE=none
    assert INDEX.index('id="set-household"') < INDEX.index('id="set-account"')  # near the top
    assert "if (!house.hidden) nav.prepend(jump(house));" in SETTINGS  # and the first button of the menu


def test_the_words_say_what_is_shared_and_what_is_not() -> None:
    assert "Each person keeps their own food log, profile and lab results." in VIEW
    assert "Your food log, profile and lab results stay your own." in VIEW
    assert "They choose yes or no in the app. Nothing is shared before that." in VIEW
    assert "Nobody can take anyone else out. The household ends when the last person leaves." in VIEW
    assert "It works once, for 2 days." in VIEW
    for action in ("household.created", "household.joined", "household.left", "household.member_removed", "household.role_changed",
                   "household.invite_created", "household.invite_cancelled", "household.asked", "household.ask_cancelled",
                   "household.ask_declined"):
        assert f"'{action}':" in SETTINGS


def test_the_kitchen_wall_block() -> None:
    """Anyone in the household makes and removes the household's Kitchen Wall tokens; the token is shown once; the words say what the wall never sees."""
    assert "request('GET', '/api/household/kitchen-tokens'" in VIEW
    assert "It never sees anyone\\'s food log, profile or lab results." in VIEW
    assert "It is not shown again." in VIEW and "if (res.enabled) {" in VIEW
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
    """Locations (design note 68): everyone adds, renames, reorders and removes them; the pantry shows one at a time when there are
    two or more, and a new item goes in the one shown."""
    assert "request('GET', '/api/household/homes'" in VIEW
    assert "A location is a place with its own pantry, such as Home, Lake or an address. Your household is the people" in VIEW
    assert "if (res.homes.length > 1) {" in VIEW and "if (res.homes.length < 10) {" in VIEW
    assert "request('GET', '/api/household/homes', undefined, { noQueue: true })" in PANTRY
    assert "if (manyHomes()) items = items.filter((it) => it.home_id === st.home);" in PANTRY
    assert "else if (isNew && st.home != null) payload.home_id = st.home;" in PANTRY


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_pantry_view_parses() -> None:
    subprocess.run(["node", "--check", str(STATIC / "js" / "views" / "pantry.js")], check=True)


def test_no_schedule_and_no_home_as_a_word_for_a_place() -> None:
    """Only the iPhone's location says where someone is, and "Home" is a name a person gives a location (owner, 2026-12-27)."""
    for path in STATIC.glob("js/**/*.js"):
        code = path.read_text(encoding="utf-8")
        assert "household/days" not in code and "Where you are'" not in code, path.name
    for name in ("household", "pantry", "pantry_page", "house_plan"):
        code = (STATIC / "js" / "views" / f"{name}.js").read_text(encoding="utf-8")
        said = re.findall(r"'[^'\n]*\b(?:[Aa]|the|main|new|second|another) homes?\b[^'\n]*'", re.sub(r"^\s*//.*$|/\*.*?\*/", "", code, flags=re.M | re.S))
        assert not said, (name, said)


def test_an_invite_shows_where_the_app_opens() -> None:
    """Design note 68: the card on Today, and a line on Add that leads to it. Joining from another household asks first."""
    assert INDEX.index('id="today-house-invites"') and INDEX.index('id="add-house-invites"')
    assert "'/js/engine/home_place.js'," in SW and 'src="js/engine/home_place.js"' in INDEX
    for view in ("today.js", "add.js"):
        assert "KH.household.loadInvites(" in (STATIC / "js" / "views" / view).read_text(encoding="utf-8"), view
    assert "confirmText: 'Leave and join'" in VIEW


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_which_home_the_phone_is_at() -> None:
    subprocess.run(["node", "--test", str(ROOT / "tests" / "js" / "home_place.test.mjs")], check=True)


def test_the_iphone_app_says_what_is_missing() -> None:
    """It used to hide the section with no server, or an older one, and nothing said how to join (owner, 2026-12-26)."""
    assert "if (missing) { clear(body).append(...notReady(body, missing)); watchFor(body); return true; }" in VIEW
    for words in ("This app is not connected to one yet.", "It needs version ${SINCE} or newer.", "'Connect to your server'", "'Try again'"):
        assert words in VIEW, words


def test_how_to_join_is_there_before_an_invite() -> None:
    assert VIEW.index("'Join a household')") < VIEW.index("'Join with a code')") < VIEW.index("h('h4', { class: 'settings-minor' }, 'Start a household')")
    assert "'Look for an invite'" in VIEW and "'Join another household, or leave'" in VIEW
    assert "'Join or start a household'" in (STATIC / "js" / "views" / "pantry_page.js").read_text(encoding="utf-8")


def test_nothing_is_left_of_the_old_roles() -> None:
    assert "role" not in re.sub(r"role: '|'role'|role=", "", VIEW) and "owner &&" not in VIEW
