"""Which AIs to use: This device, Local and Cloud, each a tick of its own (owner, 2026-12-18 and 2026-12-21: any mix, not one of
three). The server side is in tests/test_ai_route_choice.py (an admin may always choose). These checks read the page's
files: where the switch is, what it sends, and that lab report photos are never part of it."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AI = (ROOT / "app/static/js/views/ai.js").read_text(encoding="utf-8")
ASK = (ROOT / "app/static/js/views/ask.js").read_text(encoding="utf-8")
INDEX = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
MOCK_AI = (ROOT / "app/static/js/mock/ai.js").read_text(encoding="utf-8")


def _switch_code() -> str:
    return AI[AI.index("// Which AIs to use: tick any mix of This device, Local and Cloud"):AI.index("function aiSwitch(")]


def test_each_ai_is_a_tick_of_its_own_and_any_mix_can_be_picked():
    """Owner, 2026-12-21: "why can I only selsect auto, local or cloud and not local and cloud or on device, local, and cloud".
    Each AI is a checkbox; at least one stays ticked; Local and Cloud together is local first, then the cloud."""
    code = _switch_code()
    for label in ("device: ['This device',", "local: ['Local',", "cloud: ['Cloud',"):
        assert label in code
    assert "h('input', { type: 'checkbox', id, value: key, checked: ticked.has(key) })" in code
    assert "type: 'radio'" not in code and "'Auto'" not in code
    assert "if (!next.size) { input.checked = true; toast('Keep at least one AI ticked.', 'info'); return; }" in code
    assert "body[f.feature] = may.length === 2 ? 'local_then_cloud' : may.length ? may[0] : 'default';" in code
    assert "return rc && rc.local && rc.cloud ? ['local', 'cloud'] : [];" in code  # the web app
    assert "api.routeChoice(body)" in code
    assert "labs" not in code  # never part of the ticks


def test_the_ticks_show_only_when_there_is_a_choice_and_never_in_the_demo():
    code = _switch_code()
    assert "box.hidden = !keys.length || (rc && !open.length);" in code
    assert "if (!box || (MOCK && !DEVICE))" in code


def test_the_iphone_app_adds_this_device_as_a_tick():
    """Owner, 2026-12-19 and 2026-12-21: This device, Local and Cloud, any mix. This device alone is "Use only this iPhone's AI";
    unticked, the phone's own AI is never asked (js/mock/ai.js no_device). Ask has no This device."""
    code = _switch_code()
    assert "if (!p || !p.both_ways) return [];" in code
    assert "if (me.device && me.device.available && (!feature || DEVICE_FEATURES.includes(feature))) keys.push('device');" in code
    assert "const DEVICE_FEATURES = ['photos', 'describe', 'meal_ideas', 'recipes'];" in code
    assert "await KH.mock.aiDevice.setChoice({ device_only: true, no_device: false })" in code
    assert "await KH.mock.aiDevice.setChoice({ device_only: false, no_device: !ticked.has('device') })" in code
    assert "if (st.available && api && choiceOf(api).no_device && !choiceOf(api).device_only) return { available: false, reason: 'device_off', photos: false };" in MOCK_AI
    phone = AI[AI.index("function phonePart(me)"):AI.index("function devicePart(me)")]
    assert "[mountSwitch(h('div', { id: 'set-ai-switch' })), routeChoicePart(me)]" in phone
    assert "check('Use only this iPhone\\'s AI', only," in phone  # kept for a phone with no choice to make


def test_every_ai_feature_has_its_own_ticks():
    """Owner, 2026-12-21: "AI meal ideas has no AI toggle" and "why not AI assistant?". Every AI screen has the ticks for its own
    feature, Ask in the iPhone app too, and Settings lists each feature with its own ticks under the ones that set them all."""
    for feature in ("describe", "photos", "meal_ideas", "recipes"):
        assert f"aiSwitch('{feature}')" in AI, feature
    assert "wrap.append(mountSwitch(box));" in AI  # Settings → AI features, at the top
    assert '<div id="ask-ai-switch" hidden></div>' in INDEX
    assert "if (available && KH.ai.mountSwitch) KH.ai.mountSwitch($('#ask-ai-switch'), 'chat');" in ASK
    choice = AI[AI.index("function routeChoicePart(me)"):AI.index("async function preferencesField()")]
    assert "row.append(mountSwitch(h('div', {}), f.feature));" in choice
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


def test_scan_opens_the_camera_first():
    """Owner, 2026-12-20: "if i click a scanner/photo button it needs to open to the cam first and give a secondary option to use a
    saved photo ... dont make it easy to mix up adding a meal and adding something to the pantry". Scan opens the camera at once;
    the same camera takes a meal or a label photo; saved photos sit below it; the pantry, receipts and recipes are not here."""
    html = (ROOT / "app/static/index.html").read_text()
    assert 'id="scan-menu' not in html
    for slot in ("scan-shoot", "scan-shoot-meal", "scan-shoot-label", "scan-saved-meal", "scan-saved-label", "scan-saved-barcode"):
        assert f'id="{slot}"' in html, slot
    sheet = html[html.index('id="sheet-scan"'):]
    sheet = sheet[: sheet.index("</dialog>")]
    for words in ("Meal photo", "Label photo", "Use a saved photo", "Closing the camera (✕) brings you here."):
        assert words in sheet, words
    for words in ("Receipt", "Recipe", "Pantry", "receipt", "pantry"):
        assert words not in sheet, words
    scan = (ROOT / "app/static/js/scan.js").read_text()
    assert "scanBtn.addEventListener('click', (e) => open({ trigger: e.currentTarget }));" in scan
    for gone in ("KH.views.receipt", "KH.recipeImportView", "KH.views.pantry"):
        assert gone not in scan, gone
    assert "KH.ai.photoOptions" in scan and "KH.ai.openLabel" in scan and "KH.ai.openPlate" in scan
    assert "opener({ trigger: back, photo: blob });" in scan  # a taken photo goes straight to its reading
    assert "'Camera closed. Use a saved photo below, or type the digits.'" in scan
    # the Scan button is a camera (owner, 2026-12-19: "make that a photo icon")
    button = html[html.index('id="btn-scan"'):]
    assert '<circle cx="12" cy="13.2" r="3.4"' in button[: button.index("</button>")]
    ai = (ROOT / "app/static/js/views/ai.js").read_text()
    assert "'Plate photo (AI)'" not in ai and "'Read a label (AI)'" not in ai
    assert "async function photoOptions()" in ai and "photoOptions," in ai
    # the photo is read at once, and a meal photo has the "Tell the AI more" box (owner, 2026-12-20: "describe plate")
    assert "go.click(); // read at once" in ai and "'Tell the AI more (optional)'" in ai and "noteBox: true" in ai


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
    assert "const warn = ticked.has('cloud') && rc ? cloudWarning(rc, only) : null;" in code
    assert "const only = feature ? [feature] : open.map((f) => f.feature);" in code


def test_try_another_ai_reads_the_same_photo_and_keeps_each_answer():
    # Owner, 2026-12-19: "i could try the on device then local and if i didnt like those then i could try the cloud model".
    assert "const params = [tryAi ? `ai=${encodeURIComponent(tryAi)}` : ''," in AI
    flow = AI[AI.index("function photoFlow("):AI.index("const LABEL_FIELDS")]
    assert "offered = switchKeys(me).filter((k) => k !== 'default' && !(rc[k] && rc[k].photos === false));" in flow  # only the AIs this person may pick that read photos
    assert "uploadPhoto(kind, blob, false, null, key, note)" in flow and "withConsent('photos'" in flow  # the cloud asks first
    assert "answers.set(key, answer)" in flow and "render(out, answers.get(key))" in flow  # each answer kept; nothing saved here
    assert "answers = new Map(); clear(tryBox)" in flow  # a new photo starts again
    assert "if (tryAi === 'device')" in MOCK_AI and "`ai=${qp('ai')}`" in MOCK_AI


def test_the_ticks_say_the_order_and_which_features_the_admin_keeps_off_an_ai():
    """Owner, 2026-12-20: "not sure what auto is doing there". The ticks say in words which AI is asked first, and a feature the
    admin keeps off a ticked AI is named. Per feature, an AI the admin does not allow is not ticked."""
    code = _switch_code()
    assert "return `${order[0]} first, then ${order.slice(1).join(', then ')} when it can't answer.`;" in code
    assert "Your admin keeps ${kept.map((f) => f.label).join(', ')} off some of these." in code
    assert "mayUse(by.get(f), 'cloud')" in code  # no cloud warning for a blocked feature
    assert "return (SERVER_SETS[used] || []).filter((role) => mayUse(f, role));" in code
