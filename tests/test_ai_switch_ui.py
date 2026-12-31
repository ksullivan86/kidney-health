"""Which AIs to use: This device, Local and Cloud, each a tick of its own (owner, 2026-12-18 and 2026-12-21: any mix, not one of
three). The server side is in tests/test_ai_route_choice.py (an admin may always choose). These checks read the page's
files: where the switch is, what it sends, and that lab report photos are never part of it."""
from __future__ import annotations

import subprocess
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
    assert "if (!next.size) { input.checked = true; toast('Keep at least one AI checked.', 'info'); return; }" in code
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
    unticked, the phone's own AI is never asked (js/mock/ai.js no_device)."""
    code = _switch_code()
    assert "if (!p || !p.both_ways) return [];" in code
    assert "if (me.device && me.device.available && (!feature || DEVICE_FEATURES.includes(feature))) keys.push('device');" in code
    assert "const DEVICE_FEATURES = ['photos', 'describe', 'meal_ideas', 'recipes', 'chat'];" in code
    assert "await KH.mock.aiDevice.setChoice({ device_only: true, no_device: false })" in code
    assert "await KH.mock.aiDevice.setChoice({ device_only: false, no_device: !ticked.has('device') })" in code
    assert "if (st.available && api && choiceOf(api).no_device && !choiceOf(api).device_only) return { available: false, reason: 'device_off', photos: false };" in MOCK_AI
    phone = AI[AI.index("function phonePart(me)"):AI.index("function devicePart(me)")]
    assert "[mountSwitch(h('div', { id: 'set-ai-switch' })), routeChoicePart(me)]" in phone
    assert "check('Use only this iPhone\\'s AI', only," in phone  # kept for a phone with no choice to make


def test_every_ai_feature_has_its_own_ticks():
    """Owner, 2026-12-21: "AI meal ideas has no AI toggle" and "why not AI assistant?". Every AI screen has the checks for its own
    feature, Ask in the iPhone app too, and Settings lists each feature with its own checks under the ones that set them all."""
    for feature in ("describe", "photos", "meal_ideas", "recipes"):
        assert f"aiSwitch('{feature}')" in AI, feature
    assert "wrap.append(mountSwitch(box));" in AI  # Settings → AI features, at the top
    assert '<div id="ask-ai-switch" hidden></div>' in INDEX
    assert "if (available && KH.ai.mountSwitch) KH.ai.mountSwitch($('#ask-ai-switch'), 'chat');" in ASK
    choice = AI[AI.index("function routeChoicePart(me)"):AI.index("async function preferencesField()")]
    assert "row.append(mountSwitch(h('div', {}), f.feature, { saves: true }));" in choice  # Settings rows save
    assert "refreshDayCaches, mountSwitch, aiSwitch," in AI


def test_a_food_not_in_the_list_can_be_added_with_the_ai_estimate():
    """Owner, 2026-12-24: "why ... does it need to already be added ... if I am eating out its not going to be there. also it needs
    to give nutrition values". Every food can be ticked; the AI estimate is one of the choices and its numbers can be changed."""
    plate = AI[AI.index("function renderPlate("):AI.index("// The Add view's AI buttons")]
    assert "disabled: !item.candidates.length" not in plate and "in your list yet" not in plate
    assert "`AI estimate: ${item.name}`" in plate and "r.picked() || await r.estimate.save()" in plate
    assert "util.defaultStatusFor(state.date)" in plate  # a photo of a meal is of a meal eaten, unless the day is ahead
    parsed = AI[AI.index("function renderParsed("):AI.index("function renderPlate(")]
    assert "value: 'estimate', checked: !item.matches.length" in parsed
    box = AI[AI.index("function estimateBox("):AI.index("function searchButton(name)")]
    assert "api.createFood(body)" in box and "brand: d.brand || 'AI estimate'" in box
    assert "saved.key !== key" in box  # trying again does not make the food twice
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
    assert "const ticked = () => [...(picks.get('photos') || [])];" in flow
    assert "const offered = KH.aiJudge.stillToTry(ticked()," in flow  # only the AIs ticked for this photo
    assert "uploadPhoto(kind, blob, false, null, key, note)" in flow and "withConsent('photos'" in flow  # the cloud asks first
    assert "answers.set(key, answer)" in flow and "render(out, answers.get(key))" in flow  # each answer kept; nothing saved here
    assert "answers = new Map(); clear(tryBox)" in flow  # a new photo starts again
    assert "if (tryAi === 'device')" in MOCK_AI and "['local', 'cloud'].includes(ai) ? `ai=${ai}`" in MOCK_AI


def test_the_ticks_say_the_order_and_which_features_the_admin_keeps_off_an_ai():
    """Owner, 2026-12-20: "not sure what auto is doing there". The ticks say in words which AI is asked first, and a feature the
    admin keeps off a ticked AI is named. Per feature, an AI the admin does not allow is not checked."""
    code = _switch_code()
    assert "return `${order[0]} first, then ${order.slice(1).join(', then ')} when it can't answer.`;" in code
    assert "Your admin keeps ${kept.map((f) => f.label).join(', ')} off some of these." in code
    assert "mayUse(by.get(f), 'cloud')" in code  # no cloud warning for a blocked feature
    assert "return (SERVER_SETS[used] || []).filter((role) => mayUse(f, role));" in code


def test_settings_turns_each_ai_on_and_a_screen_picks_among_them_for_here_only():
    """Owner, 2026-12-22: "it should just be enabling them in settings and selecting the option to use in the scanner", and
    "making sure only the ones checked may pass". A screen shows only the AIs on in Settings; its ticks are not saved; one ticked
    AI sends that request to it; an AI that can't read photos is named, not offered."""
    code = AI[AI.index("// ---- A screen's pick (owner, 2026-12-22)"):AI.index("function aiSwitch(")]
    assert "if (feature && box.dataset.saves !== 'true') { drawPick(box, me, feature); return; }" in AI
    assert "api.routeChoice" not in code  # a screen's ticks are never saved
    assert "Settings → AI features turns each AI on or off." in code
    assert "rc[k].photos === false" in code and "can't read photos" in code
    assert "if (server.length === 1) return server[0];" in code
    for call in ("pickQuery('meal_ideas', dry)", "pickQuery('recipes', dry)", "pickQuery('describe', dry)", "pickQuery('chat', dry)"):
        assert call in AI
    flow = AI[AI.index("function photoFlow("):AI.index("const LABEL_FIELDS")]
    assert "const ai = pickFor('photos');" in flow and "uploadPhoto(kind, blob, false, null, ai, note)" in flow
    assert "uploadPhoto('menu', blob, false, null, ai)" in flow
    assert "'Answer from ', h('b', {}, TRY_TEXT[shown])" in flow  # which AI answered


def test_a_photo_answer_is_filed_under_the_ai_that_gave_it():
    """Owner, 2026-12-25: "i am not seeing separate local and cloud options". The four mixes of checks, on the phone and the web."""
    out = subprocess.run(["node", str(ROOT / "tests/js/photo_ai_names.mjs")], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    flow = AI[AI.index("function photoFlow("):AI.index("const LABEL_FIELDS")]
    assert "KH.aiJudge.answeredBy(answer, ai, ticked())" in flow
    assert "Local, then cloud" not in flow  # each AI by its own name
    assert "'Cloud is off for photos. Turn it on in '" in AI


def test_the_meal_photo_offers_the_scale_and_a_menu_screenshot():
    """Owner, 2026-12-22: "there is no use scale option for the scan" and a menu photo should use only the dish you want."""
    flow = AI[AI.index("function photoFlow("):AI.index("const LABEL_FIELDS")]
    assert "noteScale(noteInput)" in flow
    assert "'Add a menu photo or screenshot'" in flow and "tap the one you\\'re having" in flow
    scale = AI[AI.index("function noteScale(noteInput)"):AI.index("// What the Scan button offers")]
    assert "KH.scale.bind({" in scale and "is in the note. Tap Read again." in scale


def test_the_ai_tick_is_one_switch_and_matches_the_server():
    """Owner, 2026-12-22: the tick looked like on-device only and said the AI features were off while the server's AI worked."""
    assert "This device can\\'t run Apple\\'s on-device AI. Your server\\'s AI still works." in AI
    assert "Turns AI on or off for you everywhere" in AI
    assert "if (ss && ss.opted_in === true && !prefs(api).opt_in) api._aiPrefs = { ...prefs(api), opt_in: true };" in MOCK_AI
