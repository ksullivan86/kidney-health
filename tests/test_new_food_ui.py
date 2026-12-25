"""A food that is in no database, added from its pack in three steps (design note 45): the page's side."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
SCAN = (STATIC / "js" / "scan.js").read_text(encoding="utf-8")
ADD = (STATIC / "js" / "views" / "add.js").read_text(encoding="utf-8")
PANTRY = (STATIC / "js" / "views" / "pantry.js").read_text(encoding="utf-8")
AI = (STATIC / "js" / "views" / "ai.js").read_text(encoding="utf-8")
MOCK_AI = (STATIC / "js" / "mock" / "ai.js").read_text(encoding="utf-8")
DEVICE_CSS = (STATIC / "css" / "device.css").read_text(encoding="utf-8")
QUICK = INDEX[INDEX.index('<dialog id="sheet-quick"'):INDEX.index('<dialog id="sheet-scan"')]


def test_quick_add_holds_the_three_steps_hidden_until_asked_for():
    assert 'id="q-guide" hidden' in QUICK and 'id="q-front-part" hidden' in QUICK and 'id="q-guide-nav" hidden' in QUICK
    assert re.findall(r'<li data-step="(\d)">', QUICK) == ["1", "2", "3"]
    assert '<h3 class="guide-h" id="q-guide-h" tabindex="-1"></h3>' in QUICK  # each step's heading takes the focus
    for field in ('for="q-front"', 'for="q-front-name"', 'for="q-pack-amount"', 'for="q-pack-unit"'):
        assert field in QUICK
    assert 'id="quick-save-only" hidden>Save, do not log</button>' in QUICK
    assert QUICK.index('id="q-front-part"') < QUICK.index('id="q-label-part"') < QUICK.index('id="q-guide-nav"') < QUICK.index('class="quick-fields"')


def test_the_form_and_the_save_buttons_wait_for_step_three():
    assert ".sheet.guide-1 .quick-fields, .sheet.guide-2 .quick-fields," in DEVICE_CSS
    assert ".sheet.guide-1 #quick-save, .sheet.guide-2 #quick-save," in DEVICE_CSS
    assert ".sheet.for-pantry .quick-log-part { display: none; }" in DEVICE_CSS
    assert QUICK.count("quick-log-part") == 2  # the meal, and servings with eaten or planned


def test_it_opens_from_a_barcode_not_found_a_search_with_no_match_and_the_pantry():
    assert "guide: true });\n    } }, 'Add this food');" in SCAN and "'Enter from the label'" not in SCAN
    assert "id: 'results-new-food'" in ADD and "'Add it from its pack'" in ADD
    pick = SCAN[SCAN.index("if (pick) { // the Pantry"):SCAN.index("return [addIt, keep];")]
    assert "onSaved: ({ food, pack }) => done({ food, code: digits || null, name: food.name, pack, added: true })" in pick
    assert "'Use this barcode'" in pick  # the number alone still goes back
    assert "row.pack = pack; row.warning = warning; row.state" in PANTRY


def test_saving_without_logging_keeps_the_food_and_its_flags_and_writes_no_entry():
    only = ADD[ADD.index("if (only) {"):ADD.index("const created = await api.quick(body);")]
    assert "KH.request('POST', '/api/foods', food)" in only and "api.quick" not in only
    assert "nutrients, flags };" in only  # every flag kept, the low-treatment flag too
    assert "if (hand) hand({ food: saved, pack });" in only


def test_the_front_photo_goes_to_the_label_route_with_side_front_and_only_when_asked():
    assert "kind === 'front' ? '/api/vision/label?side=front'" in AI
    assert "dry ? 'dry_run=true' : ''" in AI and "${base.includes('?') ? '&' : '?'}${params}" in AI
    fn = SCAN[SCAN.index("async function renderFrontAi"):SCAN.index("function guidePack")]
    assert "readWithPick('front', blob, btn)" in fn and "KH.ai.aiSwitch('photos')" in fn  # its own AI ticks (owner, 2026-12-21)
    assert "'What will be sent?'" in fn
    change = SCAN[SCAN.index("frontInput.addEventListener('change'"):SCAN.index("$('#q-front-remove')")]
    assert "uploadPhoto" not in change  # choosing a photo sends nothing


def test_the_iphone_app_passes_the_side_on_and_never_asks_its_own_models_for_the_front():
    assert "qp('side') === 'front' ? 'side=front' : ''" in MOCK_AI
    assert "const own = qp('side') === 'front' ? null : OWN_PHOTO[path];" in MOCK_AI
    swift = (ROOT / "ios/KidneyHealthCore/Sources/KidneyHealthCore/ServerAPI.swift").read_text(encoding="utf-8")
    assert 'Route("POST", "/push/v1/api/vision/label", query: ["dry_run", "side", "ai"], photo: true)' in swift


def test_a_label_with_no_name_on_it_does_not_wipe_the_name_from_the_front():
    fill = SCAN[SCAN.index("A name typed, or read from the front of the pack, stays"):]
    assert "if (!$('#q-name').value.trim() || (d.name && " in fill[:300]  # a name that is there already is kept


def test_a_search_puts_its_results_under_the_search_box():
    assert "$('#view-add').classList.toggle('searching', !!q);" in ADD
    css = (STATIC / "css" / "add.css").read_text(encoding="utf-8")
    assert "#view-add.searching #guidance-fits, #view-add.searching #saved-shortcuts, #view-add.searching .add-card { display: none; }" in css


def test_the_photo_buttons_open_the_camera_with_a_saved_photo_as_the_other_way():
    """Owner, 2026-12-17: uploading a photo is friction; it should just be the camera."""
    for side in ("q-front", "q-photo"):
        assert f'id="{side}" class="ai-file" type="file" accept="image/*" capture="environment"' in INDEX
        assert f'<label class="quick-pick" for="{side}-pick">Or choose a saved photo' in INDEX
        assert f'id="{side}-pick" class="ai-file" type="file" accept="image/*">' in INDEX
    assert "photoPick.addEventListener('change', () => { usePhoto(photoPick.files && photoPick.files[0]); photoPick.value = ''; });" in SCAN
    assert "frontPick.addEventListener('change', () => { useFront(frontPick.files && frontPick.files[0]); frontPick.value = ''; });" in SCAN
