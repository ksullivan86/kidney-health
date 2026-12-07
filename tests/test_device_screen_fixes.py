"""Screen fixes from the browser walk of the iPhone app (device mode, design note 38), pinned without a browser.

``tools/e2e/device_mode.py`` checks the same screens in Chromium (no Delete my account and no sign-in parts in Account, the
pairing in This device before the first send, the focus after Start, the Add food shortcut and Back to Profile);
``tests/js/device_mode.mjs`` checks that the phone's activity rows carry no made-up address."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
JS = STATIC / "js"
SETTINGS = (JS / "views" / "settings.js").read_text(encoding="utf-8")
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
MAIN = (JS / "main.js").read_text(encoding="utf-8")
SCAN = (JS / "scan.js").read_text(encoding="utf-8")
GUIDANCE = (JS / "views" / "guidance.js").read_text(encoding="utf-8")
DEVICES = (JS / "views" / "devices.js").read_text(encoding="utf-8")
WELCOME = (JS / "views" / "welcome.js").read_text(encoding="utf-8")
LABS = (JS / "views" / "labs.js").read_text(encoding="utf-8")
SERVER_API = (JS / "mock" / "server_api.js").read_text(encoding="utf-8")
AUTH = (JS / "mock" / "auth.js").read_text(encoding="utf-8")


def _fn(src: str, name: str) -> str:
    m = re.search(rf"\n  (?:async )?function {name}\(.*?(?=\n  (?:async )?function |\n  // ----)", src, re.S)
    assert m, name
    return m.group(0)


def test_the_iphone_app_offers_no_delete_my_account_and_points_to_start_over() -> None:
    body = _fn(SETTINGS, "dataBlock")
    device = body.index("if (KH.flags.DEVICE) {")
    assert device < body.index("set-delete-save"), "the device branch returns before the delete form is built"
    assert "'To remove everything from this iPhone, use Start over with an empty log under This device.'" in body
    assert "return wrap;" in body[device:body.index("set-delete-save")]


def test_account_in_the_iphone_app_has_no_sign_in_parts() -> None:
    assert "function hasLocalPassword() { return !KH.flags.DEVICE && authMode() === 'local'" in SETTINGS
    account = _fn(SETTINGS, "renderAccount")
    assert "if (!device) body.append(activityBlock());" in account
    assert "device ? 'Shown in the app. Optional.' : 'Shown in the app and to your admin. Optional.'" in account
    assert "kv(device ? [me.created_at ? ['Log started', fmtDate(me.created_at)] : null] : [" in account
    # the activity rows the page writes on the phone have no address (the online demo keeps its sample one)
    assert "const ip = KH.flags && KH.flags.DEVICE ? null : '192.168.1.0/24';" in AUTH


def test_this_device_shows_the_pairing_the_app_reports() -> None:
    assert "function pairedHost() {" in SERVER_API and "pairedHost," in SERVER_API
    assert "if (!known || known.state === 'not_paired' || known.state === 'no_app') return null;" in SERVER_API
    assert "appWhere.textContent = host ? `On this iPhone, paired with ${host}` : 'On this iPhone, with no server';" in SETTINGS
    assert "['This app', 'On this iPhone, with no server']" not in SETTINGS
    assert "['Your server', host || 'Not paired']" in SETTINGS


def test_fixed_text_has_iphone_wording() -> None:
    assert "for (const el of document.querySelectorAll('[data-device-text]')) el.textContent = el.dataset.deviceText;" in MAIN
    texts = re.findall(r'data-device-text="([^"]+)"', INDEX)
    assert len(texts) == 4
    for text in texts:
        assert "this server" not in text and "admin" not in text, text
    lab = next(t for t in texts if "lab" in t.lower() or "printed results" in t)
    assert lab.startswith("This iPhone's own AI copies the printed results") and "never goes to a company's AI" in lab
    # the web keeps its words
    assert "they stay on this server.</span>" in INDEX and "(for admins) people and server settings." in INDEX


def test_settings_and_scan_text_in_the_iphone_app() -> None:
    about = _fn(SETTINGS, "renderAbout")
    assert "are kept in this app on this iPhone." in about and "id: 'set-about-stored'" in about
    assert "Barcodes are read on this iPhone, and only the number is sent" in _fn(SETTINGS, "dataSources")
    food = _fn(SETTINGS, "renderFood")
    assert "const keys = KH.flags && KH.flags.DEVICE ? { providers: [] } : cache.myKeys;" in food
    assert "'Only the barcode number is sent, and only for products the app does not know yet.'" in food
    assert "if (MOCK && !KH.flags.DEVICE) {" in food
    assert "'The app does not know this product yet. It can ask Open Food Facts" in SCAN


def test_plan_several_days_shows_no_null_without_marks() -> None:
    assert "meals, note, ...(forget ? [forget] : []));" in GUIDANCE
    assert "meals, note, forget);" not in GUIDANCE


def test_connected_is_said_once() -> None:
    assert "return `Connected. ${last}" not in DEVICES
    assert "c.status === 'active' ? 'Connected' : 'Connect again'" in DEVICES


def test_the_focus_goes_to_a_control_not_the_page() -> None:
    assert "KH.router.show('today', { focusTab: true });" in WELCOME
    assert "$('#labs-back').addEventListener('click', () => router.show('profile', { focusTab: true }));" in LABS
    assert "add: () => { router.show('add'); const q = $('#food-search'); if (q) q.focus({ preventScroll: true }); }," in MAIN


def test_each_sentence_is_said_once() -> None:
    # What fits: the room left is in the box, not again in the status line
    assert "meals'}` : ''}. ${res.room_text}`" not in GUIDANCE
    # Plan the rest of my day: the sheet says every meal has food; the status line only that there is nothing to plan
    assert "live.textContent = !res.meals.length ? `Plan option ${res.variant + 1}: no meal to plan.`" in GUIDANCE
    # Scan: the status line says the panel's title, not its sentence
    problem = SCAN[SCAN.index("function showProblem("):SCAN.index("// Opening the sheet")]
    assert "say(detail);\n    panel(" not in problem
    assert "say('The food databases did not answer.');" in problem
    assert "say('No connection.');" in problem


def test_an_open_ask_screen_follows_the_first_both_ways_sync() -> None:
    # main.js redraws Ask (and its microphone) when the both-ways state changes; tools/e2e/device_mode.py ask_walk checks it.
    start = MAIN.index("// Ask (and its microphone) turns on once the first both-ways sync is done")
    part = MAIN[start:start + 900]
    assert "C.active()" in part and "_serverChanges.first" in part
    assert "KH.views.ask.refreshTab()" in part
