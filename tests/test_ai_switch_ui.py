"""One switch for the AI: Auto | Local | Cloud (owner, 2026-12-18: "a similar option as Kitchen Wall to toggle between the cloud and
local model"). The server side is in tests/test_ai_route_choice.py (an admin may always choose). These checks read the page's
files: where the switch is, what it sends, and that lab report photos are never part of it."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AI = (ROOT / "app/static/js/views/ai.js").read_text(encoding="utf-8")
ASK = (ROOT / "app/static/js/views/ask.js").read_text(encoding="utf-8")
INDEX = (ROOT / "app/static/index.html").read_text(encoding="utf-8")


def _switch_code() -> str:
    return AI[AI.index("// One switch for the AI: Auto | Local | Cloud"):AI.index("function aiSwitch(")]


def test_the_switch_has_three_choices_and_sets_every_open_feature_at_once():
    code = _switch_code()
    for label in ("['Auto',", "['Local',", "['Cloud',"):
        assert label in code
    assert "for (const key of ['default', 'local', 'cloud'])" in code
    assert "for (const f of rc.features) if (!f.admin_off) body[f.feature] = key;" in code
    assert "api.routeChoice(body)" in code
    assert "labs" not in code  # never part of the switch


def test_the_switch_shows_only_when_both_ais_exist_and_never_in_the_demo():
    code = _switch_code()
    assert "box.hidden = !(rc && rc.local && rc.cloud);" in code
    assert "if (!box || MOCK)" in code


def test_the_switch_is_on_settings_the_photo_and_describe_sheets_and_ask():
    assert "aiSwitch('describe')," in AI and "aiSwitch('photos')," in AI  # Describe a meal and the photo sheets (label, plate)
    assert "wrap.append(mountSwitch(box));" in AI  # Settings → AI features, at the top
    assert '<div id="ask-ai-switch" hidden></div>' in INDEX
    assert "KH.ai.mountSwitch($('#ask-ai-switch'), 'chat')" in ASK
    assert "refreshDayCaches, mountSwitch, aiSwitch," in AI


def test_a_food_not_in_the_list_offers_a_search_instead_of_a_tick():
    """Owner's screenshot, 2026-12-18: the plate photo ticked "shredded chicken" with no match, then said "Tick at least one
    food". A food with no match cannot be ticked; a button searches for it in Add, and the message says why nothing was added."""
    plate = AI[AI.index("function renderPlate("):AI.index("// The Add view's AI buttons")]
    assert "disabled: !item.candidates.length" in plate and "searchButton(item.name)" in plate
    assert "None of these foods is in your list yet. Tap Search for each one to add it." in plate
    parsed = AI[AI.index("function renderParsed("):AI.index("function renderPlate(")]
    assert "searchButton(item.text)" in parsed
    helper = AI[AI.index("function searchButton(name)"):AI.index("function renderPlate(")]
    assert "q.value = name;" in helper and "new Event('input'" in helper and "KH.router.show('add')" in helper


def test_scan_is_the_one_button_for_the_camera():
    """Owner, 2026-12-18: barcode, label and plate photos all start from Scan; the AI row no longer repeats them."""
    html = (ROOT / "app/static/index.html").read_text()
    for slot in ("scan-menu", "scan-menu-barcode", "scan-menu-label", "scan-menu-plate"):
        assert f'id="{slot}"' in html
    menu = html[html.index('id="scan-menu"'):]
    menu = menu[: menu.index('id="category-chips"')]
    assert "Barcode" in menu and "Nutrition label" in menu and "Plate photo" in menu
    scan = (ROOT / "app/static/js/scan.js").read_text()
    assert "KH.ai.photoOptions" in scan and "KH.ai.openLabel" in scan and "KH.ai.openPlate" in scan
    # With no AI photo on offer, Scan opens the barcode sheet straight away.
    assert "if (!menu || (!opts.label && !opts.plate)) { open({ trigger }); return; }" in scan
    ai = (ROOT / "app/static/js/views/ai.js").read_text()
    assert "'Plate photo (AI)'" not in ai and "'Read a label (AI)'" not in ai
    assert "async function photoOptions()" in ai and "photoOptions," in ai


def test_cloud_says_what_each_feature_sends():
    """Owner, 2026-12-18: "for things that give away more privacy give a warning", and "different warnings for the different
    things that would be sent". Each screen warns about its own feature; Settings, where the switch sets them all, lists each."""
    code = _switch_code()
    sends = code[code.index("const CLOUD_SENDS = {"):code.index("function cloudWarning(")]
    for feature in ("photos:", "describe:", "meal_ideas:", "chat:", "recipes:"):
        assert feature in sends
    assert "The whole photo goes as it is." in sends  # the privacy filter works on text only
    assert "Names, places and dates are taken out first." in sends
    assert "This sends the most about you." in sends
    assert "const warn = value === 'cloud' ? cloudWarning(rc, only) : null;" in code
    assert "box.dataset.feature ? [box.dataset.feature]" in code
    choice = AI[AI.index("function routeChoicePart(me)"):AI.index("async function preferencesField()")]
    assert "if (f.choice === 'cloud')" in choice and "CLOUD_SENDS[f.feature]" in choice
