"""The sign-in screens and the Settings view (note 07 §4.5, §4.17; note 02 R10): static checks of the
markup and scripts, the settings twin's parity vectors, and the two Open Food Facts keys the setup
screen and Settings use (ARCHITECTURE v0.3 item 8).

The browser behaviour itself is walked with Playwright against the real server (``tools/e2e/regress.py``
first-run setup, ``tools/e2e/journey.py`` and ``tools/e2e/device.py``) and in the preview
(``tools/e2e/sandbox.py``: gear, invite link, own key, demo sign-out and sign-in)."""
from __future__ import annotations

import importlib.util
import json
import logging
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from app import settings_registry
from app.config import Settings
from app.main import APP_VERSION, create_app

from conftest import ADMIN_PASSWORD, TestClient, setup_code_from_logs, signed_in_client

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
SETTINGS_JS = (STATIC / "js" / "views" / "settings.js").read_text(encoding="utf-8")
AUTH_JS = (STATIC / "js" / "views" / "auth.js").read_text(encoding="utf-8")
ENGINE_JS = (STATIC / "js" / "engine" / "settings.js").read_text(encoding="utf-8")
VECTORS = ROOT / "tests" / "data" / "settings_vectors.json"


class _Inputs(HTMLParser):
    """Every <input>, <label for>, and element id inside the #view-auth section and the re-auth sheet."""

    def __init__(self) -> None:
        super().__init__()
        self.inputs: list[dict[str, str | None]] = []
        self.labels: set[str] = set()
        self.toggles: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(str(a["id"]))
        if tag == "input":
            self.inputs.append(a)
        elif tag == "label" and a.get("for"):
            self.labels.add(str(a["for"]))
        elif tag == "button" and "pw-toggle" in (a.get("class") or ""):
            self.toggles.append(str(a.get("aria-controls")))


def _section(start: str, end: str) -> str:
    i = INDEX.index(start)
    return INDEX[i:INDEX.index(end, i)]


def _parse(html: str) -> _Inputs:
    p = _Inputs()
    p.feed(html)
    return p


# --------------------------------------------------------------------------- markup
def test_auth_forms_are_password_manager_friendly() -> None:
    auth = _parse(_section('<section id="view-auth"', "</section>\n"))
    by_id = {i["id"]: i for i in auth.inputs if i.get("id")}
    # "webauthn" lets the browser offer this server's passkeys in the same autofill (design note 18 §10)
    assert by_id["login-username"]["autocomplete"] == "username webauthn"
    assert by_id["login-password"]["autocomplete"] == "current-password"
    for new in ("setup-password", "reg-password", "reset-password", "chg-new"):
        assert by_id[new]["autocomplete"] == "new-password" and by_id[new]["type"] == "password", new
        assert by_id[new]["maxlength"] == "128" and by_id[new]["minlength"] == "15", new
    assert by_id["chg-current"]["autocomplete"] == "current-password"
    # the forced new-password form carries the username for the password manager
    assert by_id["chg-username"]["autocomplete"] == "username" and "readonly" in by_id["chg-username"]
    assert by_id["setup-code"]["autocomplete"] == "one-time-code"
    # every visible input has a label; every password field has a Show toggle pointing at it
    for i in auth.inputs:
        if "hidden" in i:
            continue
        assert i["id"] in auth.labels, f"input #{i['id']} has no <label for>"
    passwords = {i["id"] for i in auth.inputs if i.get("type") == "password"}
    assert set(auth.toggles) == passwords
    # the Open Food Facts first-run box is off unless ticked (ARCHITECTURE v0.3 item 8)
    assert by_id["setup-off"]["type"] == "checkbox" and "checked" not in by_id["setup-off"]


def test_auth_messages_use_live_regions_and_the_reauth_sheet_is_complete() -> None:
    assert '<div class="auth-error" id="auth-error" role="alert" aria-live="assertive"></div>' in INDEX
    assert '<div class="auth-error" id="reauth-error" role="alert" aria-live="assertive"></div>' in INDEX
    sheet = _parse(_section('<dialog id="sheet-reauth"', "</dialog>"))
    by_id = {i["id"]: i for i in sheet.inputs}
    assert by_id["reauth-password"]["autocomplete"] == "current-password"
    assert by_id["reauth-username"]["autocomplete"] == "username" and "hidden" in by_id["reauth-username"]
    assert sheet.toggles == ["reauth-password"]
    # the plain-HTTP, HTTPS-required and no-login notes exist and start hidden
    for note in ('id="auth-https" role="note" hidden', 'id="auth-insecure" role="note" hidden', 'id="nologin-banner" role="note" hidden'):
        assert note in INDEX, note
    assert "Anyone who can open this page can see and change this data." in INDEX


def test_settings_view_sections_and_entry_points() -> None:
    view = _section('<section id="view-settings"', "</main>")
    settings = _section('<section id="view-settings"', '<section id="view-admin"')
    for sec in ("set-account", "set-prefs", "set-food", "set-ai", "set-device", "set-admin-link", "set-about"):
        assert f'id="{sec}"' in settings, sec
    # v0.3.1: Settings keeps only a link for admins; Server administration is its own view (tests/test_admin_page.py)
    assert 'id="set-admin-link" data-title="Admin" aria-labelledby="set-admin-link-h" hidden' in settings
    assert 'id="set-admin-body"' not in settings and 'id="set-admin-body"' in view
    # This device holds the install panel (note 02 R10), hidden until js/pwa.js fills it
    assert '<div class="install-panel" id="install-panel" aria-labelledby="install-heading" hidden>' in view
    # reachable from the header gear and from Profile; the gear and the tabs wait for sign-in
    assert '<button id="settings-open" class="icon-btn" type="button" aria-label="Settings" title="Settings" data-signed-in hidden>' in INDEX
    assert '<nav class="tabs" aria-label="Views" data-signed-in hidden>' in INDEX
    assert 'id="profile-open-settings"' in INDEX
    assert "router.show('settings')" in (STATIC / "js" / "views" / "profile.js").read_text(encoding="utf-8")
    # Settings is a view without a tab (later views without a tab, such as Labs, follow it)
    assert re.search(r"const VIEWS = \[\.\.\.TAB_VIEWS, 'settings'(?:, '[a-z]+')*\];", (STATIC / "js" / "core.js").read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- scripts
def test_keys_are_write_only_in_the_page() -> None:
    """The key field is an empty password box that is never filled from a response (note 07 §4.17)."""
    widget = SETTINGS_JS[SETTINGS_JS.index("function keyStateText("):SETTINGS_JS.index("// Section: Account")]
    assert "type: 'password', autocomplete: 'off'" in widget and "spellcheck: 'false'" in widget
    assert re.findall(r"input\.value = ([^;]+);", widget) == ["''", "''"], "the key input is only ever cleared"
    # responses are read for set / last4 / updated_at / status only
    assert "st.last4" in widget and not re.search(r"\b(?:st|res|item|own|shared)\.(?:api_key|key)\b", widget)
    # what goes to the server: { api_key: key, test } bodies only
    assert len(re.findall(r"\{ api_key: key, test \}", SETTINGS_JS)) == 2


def test_link_tokens_leave_the_address_bar() -> None:
    assert "try { history.replaceState(null, '', HASH[route.screen]); }" in AUTH_JS
    assert "sessionStorage.setItem(TOKEN_KEY" in AUTH_JS and "sessionStorage.removeItem(TOKEN_KEY)" in AUTH_JS
    # tokens are never logged or put in a request URL
    assert "console" not in AUTH_JS.replace("console.error(e)", "")
    assert not re.search(r"request\(\s*'[A-Z]+',\s*`[^`]*\$\{linkToken", AUTH_JS)


def test_settings_page_never_touches_service_workers_itself() -> None:
    """The preview build leaves js/pwa.js out and must not mention service workers at all."""
    for js in (SETTINGS_JS, AUTH_JS):
        assert "serviceWorker" not in js and "/sw.js" not in js and "kh-sw" not in js


def test_app_version_shown_in_settings_matches_the_server() -> None:
    m = re.search(r"const APP_VERSION = '([^']+)';", SETTINGS_JS)
    assert m and m.group(1) == APP_VERSION


def test_server_name_help_says_only_where_the_name_is_shown() -> None:
    """Review L9: the help promised the name "in the app's title", but the signed-in title and header are fixed.
    It now names the places that show it: sign-in, invite and password pages, and Settings > About & privacy."""
    help_text = settings_registry.REGISTRY["instance.name"].help
    assert "title" not in help_text and "About & privacy" in help_text
    assert "$('#auth-instance').textContent = instanceName();" in AUTH_JS  # sign-in, setup and password pages
    assert "You have been invited to ${instanceName()}" in AUTH_JS
    assert "['Server', (state.authStatus || {}).instance_name" in SETTINGS_JS and "Section: About & privacy" in SETTINGS_JS


# --------------------------------------------------------------------------- settings twin parity
def _generator():
    spec = importlib.util.spec_from_file_location("gen_settings_vectors", ROOT / "tests" / "data" / "gen_settings_vectors.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_settings_vectors_are_current() -> None:
    committed = json.loads(VECTORS.read_text(encoding="utf-8"))
    assert committed == _generator().build(), (
        "tests/data/settings_vectors.json is stale: app/settings_registry.py or app/settings_store.py changed. "
        "Run `python3 tests/data/gen_settings_vectors.py`, then `node tests/js/run_vectors.mjs`, and update "
        "app/static/js/engine/settings.js until both agree."
    )


def test_engine_registry_lists_every_server_key() -> None:
    """A Python-only check of what node tests/js/run_vectors.mjs verifies in full."""
    js_keys = re.findall(r"\{ key: '([a-z0-9_.]+)'", ENGINE_JS)
    assert js_keys == [d.key for d in settings_registry.all_settings()]
    doc = json.loads(VECTORS.read_text(encoding="utf-8"))
    sources = {item["source"] for case in doc["precedence_cases"] for view in ("user_view", "admin_view") for item in case[view].values()}
    assert sources == {"env", "user", "instance", "default"}  # every level of the precedence is exercised


# --------------------------------------------------------------------------- the Open Food Facts keys
def test_open_food_facts_keys_are_registered() -> None:
    on = settings_registry.get("food.off_enabled")
    consent = settings_registry.get("food.off_consent")
    assert (on.scope, on.default, on.env) == ("instance", False, "OFF_ENABLED")
    assert (consent.scope, consent.default, consent.env) == ("user", False, None)


def test_first_run_checkbox_turns_open_food_facts_on(tmp_path, foods_json, caplog) -> None:
    settings = Settings(data_dir=tmp_path / "data", foods_json=foods_json)
    with caplog.at_level(logging.WARNING, logger="kidney_health.auth"), TestClient(create_app(settings)) as c:
        body = {"code": setup_code_from_logs(caplog), "username": "mum", "password": ADMIN_PASSWORD, "off_enabled": True}
        assert c.post("/api/auth/setup", json=body).status_code == 200
        item = c.get("/api/admin/settings").json()["settings"]["food.off_enabled"]
        assert item == {"value": True, "source": "instance", "locked_by_env": None, "scope": "instance"}
        mine = c.get("/api/me/settings").json()["settings"]
        assert mine["food.off_consent"] == {"value": False, "source": "default", "editable": True}
        assert "food.off_enabled" not in mine  # an instance key: not in a person's view


def test_off_enabled_env_lock_wins_and_is_shown_as_locked(settings, monkeypatch) -> None:
    monkeypatch.setenv("OFF_ENABLED", "false")
    with signed_in_client(settings) as c:
        item = c.get("/api/admin/settings").json()["settings"]["food.off_enabled"]
        assert item == {"value": False, "source": "env", "locked_by_env": "OFF_ENABLED", "scope": "instance"}
        r = c.patch("/api/admin/settings", json={"food.off_enabled": True}, headers={"X-Requested-With": "kidney-health"})
        assert r.status_code == 409 and r.json()["locked_by_env"] == "OFF_ENABLED"


@pytest.mark.parametrize("value", ["yes", "maybe"])
def test_off_consent_is_a_personal_boolean(settings, value) -> None:
    with signed_in_client(settings) as c:
        r = c.patch("/api/me/settings", json={"food.off_consent": value}, headers={"X-Requested-With": "kidney-health"})
        if value == "yes":
            assert r.status_code == 200 and r.json()["settings"]["food.off_consent"]["value"] is True
        else:
            assert r.status_code == 400 and "food.off_consent" in r.json()["detail"]
        r = c.patch("/api/me/settings", json={"food.off_enabled": True}, headers={"X-Requested-With": "kidney-health"})
        assert r.status_code == 403  # the server switch is the admin's


# --------------------------------------------------------------------------- M1 review fixes

MOCK_AUTH_JS = (STATIC / "js" / "mock" / "auth.js").read_text(encoding="utf-8")


def test_reset_screen_shows_whose_account_the_link_is_for() -> None:
    """An admin-created account's owner never saw its username: the link page shows it (read-only,
    autocomplete=username, so password managers save both) and uses welcome wording."""
    form = _section('<form id="form-reset"', "</form>")
    m = re.search(r'<input id="reset-username"[^>]*>', form)
    assert m and 'autocomplete="username"' in m.group(0) and "readonly" in m.group(0)
    assert 'id="reset-intro"' in form
    assert "'/api/auth/reset/info'" in AUTH_JS and "new_account" in AUTH_JS
    assert "sign in as ${res.user.username}" in AUTH_JS
    # the demo answers the new public route like an expired link, as the server would
    assert "'POST /api/auth/reset/info'" in MOCK_AUTH_JS and "route('POST', '/api/auth/reset/info'" in MOCK_AUTH_JS


def test_field_errors_sit_next_to_the_field() -> None:
    assert "function fieldError(" in AUTH_JS and "aria-describedby" in AUTH_JS
    assert "function withoutFieldPrefix(" in AUTH_JS
    assert ".field-error" in (STATIC / "css" / "auth.css").read_text(encoding="utf-8")


def test_connection_row_asks_the_address_not_is_secure_context() -> None:
    """isSecureContext is true on http://localhost, which is not encrypted."""
    assert "window.location.protocol === 'https:'" in SETTINGS_JS
    assert re.search(r"\['Connection', https \?", SETTINGS_JS)


def test_admin_people_list_shows_and_revokes_open_links() -> None:
    assert "u.reset_link" in SETTINGS_JS and "revokeResetLink" in SETTINGS_JS
    assert "`/api/admin/users/${id}/reset-link`" in SETTINGS_JS
    assert "Someone created a password reset link for your account" in SETTINGS_JS
    assert "route('DELETE', userIdRoute('/reset-link')" in MOCK_AUTH_JS and "reset_link:" in MOCK_AUTH_JS
    assert "_voidIssuedBy" in MOCK_AUTH_JS


def test_activity_logs_name_the_target_account() -> None:
    assert "function targetOf(" in SETTINGS_JS and "deleted user #" in SETTINGS_JS
    assert "'user.reset_link_revoked'" in SETTINGS_JS and "'user.reset_link_revoked'" in MOCK_AUTH_JS


def test_no_delete_form_without_sign_in() -> None:
    assert "set-delete-none" in SETTINGS_JS


def test_api_has_the_reset_link_routes(two_clients) -> None:
    admin, sam = two_clients
    sam_id = sam.get("/api/me").json()["id"]
    assert admin.post(f"/api/admin/users/{sam_id}/reset-link").status_code == 200
    users = {u["id"]: u for u in admin.get("/api/admin/users").json()["users"]}
    assert set(users[sam_id]["reset_link"]) == {"id", "created_by", "created_at", "expires_at", "via"}
    assert users[sam_id]["reset_link"]["via"] == "link" and users[sam_id]["email_confirmed"] is False
    assert users[1]["reset_link"] is None
    assert admin.request("DELETE", f"/api/admin/users/{sam_id}/reset-link").status_code == 204
    assert sam.request("DELETE", f"/api/admin/users/{sam_id}/reset-link").status_code == 403  # admins only


# --------------------------------------------------------------------------- Admin → Server settings groups
def _server_setting_groups() -> dict[str, list[str]]:
    block = re.search(r"const GROUPS = \[(.*?)\n  \];", SETTINGS_JS, re.S)
    assert block, "GROUPS not found in js/views/settings.js"
    groups: dict[str, list[str]] = {}
    for title, keys in re.findall(r"\['([^']+)', \[(.*?)\]\]", block.group(1), re.S):
        groups[title] = re.findall(r"'([a-z0-9_.]+)'", keys)
    return groups


def test_every_server_setting_has_a_named_group() -> None:
    """CONTRIBUTING ("Add a setting"): every admin-editable key belongs to a group in Admin → Server settings, so
    nothing lands under "Other" in registry order (v0.3.0 review: the eight ai.* switches did)."""
    grouped = [k for keys in _server_setting_groups().values() for k in keys]
    assert len(grouped) == len(set(grouped)), "a key is listed in two groups"
    editable = {k for k, d in settings_registry.REGISTRY.items() if d.admin_editable}
    assert editable - set(grouped) == set(), f"not in any group (would show under 'Other'): {sorted(editable - set(grouped))}"
    assert set(grouped) - set(settings_registry.REGISTRY) == set(), "GROUPS names a key the registry does not have"
    ai = _server_setting_groups()["Optional AI"]
    assert ai[0] == "ai.enabled", "the AI master switch comes first (Settings → AI features sends admins to it)"


def test_an_ai_switch_change_refreshes_the_ai_panel_and_buttons() -> None:
    """v0.3.0 review: after an admin switched "Optional AI features", Settings → AI features kept the old text until the
    view was opened again. The save handler now asks js/views/ai.js to draw again (status cache dropped), and that
    render keeps only its newest copy when two overlap."""
    assert "if (key.startsWith('ai.') && KH.ai) {" in SETTINGS_JS
    for call in ("KH.ai.forget()", "KH.ai.renderSettings()", "KH.ai.renderAddSlot()"):
        assert call in SETTINGS_JS, call
    ai_js = (STATIC / "js" / "views" / "ai.js").read_text(encoding="utf-8")
    body = ai_js[ai_js.index("async function renderSettings()"):ai_js.index("function personalPart(me)")]
    assert "const ticket = ++settingsRender;" in body and "if (current()) slot.replaceChildren(...parts);" in body
    assert "slot.append(personalPart" not in body and "slot.append(await adminPart" not in body


def test_the_ui_promises_no_unbuilt_feature() -> None:
    """Quality bar (v0.3.0): no disabled placeholder control that promises "a later version" (the "Units: other units
    (lb, oz) are planned" select had no spec behind it). Deferred work belongs in docs/ROADMAP.md, not in the UI."""
    for path in [STATIC / "index.html", *(STATIC / "js").rglob("*.js")]:
        text = path.read_text(encoding="utf-8").lower()
        for phrase in ("later version", "coming soon", "coming in v0.", "not yet available", "planned for a later"):
            assert phrase not in text, f"{path.relative_to(ROOT)} says {phrase!r}"
    assert 'id="set-units"' not in INDEX


def test_only_the_reminders_block_talks_about_reminders() -> None:
    """Reminders (design note 35) live in Settings → Reminders only. This device once said "Offline use, camera scanning and
    reminders need HTTPS" before they existed; no other view may promise them."""
    help_js = STATIC / "js" / "views" / "help.js"
    help_lines = [ln for ln in help_js.read_text(encoding="utf-8").splitlines() if re.search(r"\breminders?\b", ln, re.I)]
    assert help_lines and all("needs: '#set-reminders'" in ln or "[[Remind me when it is due]]" in ln for ln in help_lines)  # left out while the block is hidden
    allowed = {help_js, STATIC / "index.html", STATIC / "js" / "views" / "reminders.js", STATIC / "js" / "mock" / "reminders.js", STATIC / "js" / "mock" / "phone_reminders.js",
               STATIC / "js" / "views" / "settings.js", STATIC / "js" / "mock" / "auth.js", STATIC / "js" / "mock" / "export.js",
               STATIC / "js" / "mock" / "import.js",
               STATIC / "js" / "views" / "household.js",  # the app's notifications, asked for by name (note 68)
               STATIC / "js" / "views" / "peptides.js", STATIC / "js" / "mock" / "peptides.js",  # a tick per peptide (note 65), disabled while notifications are off
               STATIC / "js" / "engine" / "askjudge.js"}  # the twin of app/ai/chat.py names a tool result's "reminder" part
    for path in [STATIC / "index.html", *(STATIC / "js").rglob("*.js")]:
        if path in allowed:
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("//"):
                continue
            assert not re.search(r"(?<!KH\.)\b(reminders?|push notifications?)\b", line, re.I), f"{path.relative_to(ROOT)}: {line.strip()}"


def test_this_device_says_once_whether_the_app_is_installed_and_works_offline() -> None:
    """Settings → This device lists "This app" and "Works offline" (js/views/settings.js); the install panel below it
    only says how to install (M1 review: it repeated both rows as a status line, and its HTTPS note repeated the
    caution above it)."""
    pwa = (STATIC / "js" / "pwa.js").read_text(encoding="utf-8")
    settings = (STATIC / "js" / "views" / "settings.js").read_text(encoding="utf-8")
    assert 'id="install-state"' not in INDEX and "#install-state" not in pwa
    panel = pwa[pwa.index("function renderInstallPanel("):pwa.index("async function deviceStatus(")]
    for repeated in ("Open in the browser", "Offline ready", "Offline use needs HTTPS", "need HTTPS"):
        assert repeated not in panel, repeated
    assert "['This app', st.installed ? 'Installed: it opens from your home screen' : 'Not installed: it runs in the browser']" in settings
    assert "'Offline use and the live camera need HTTPS." in settings


def test_the_assistant_card_waits_for_the_server_and_never_keeps_a_token() -> None:
    """Settings → Outside AI apps (app/auth/api_tokens.py): hidden until GET /api/me/tokens says the switch is on
    (or the person still has tokens, or is an admin); the demo makes no request; a new token lives only in the
    one box that shows it."""
    settings = _section('<section id="view-settings"', '<section id="view-admin"')
    assert ('<section class="card settings-section" id="set-assistant" data-title="Outside AI apps" '
            'aria-labelledby="set-assistant-h" hidden>') in settings
    block = SETTINGS_JS[SETTINGS_JS.index("// Section: Assistant access"):SETTINGS_JS.index("// Section: This device")]
    assert block.index("if (MOCK) {") < block.index("await A.tokens()")  # the demo never asks the server
    assert "if (!res.enabled && !isAdmin() && !active) { takeUnshownToken(); body.replaceChildren(); show(false); return; }" in block
    assert "It is not shown again. Revoke it here if it is lost." in block
    for word in ("localStorage", "sessionStorage", "console", "indexedDB"):
        assert word not in block, word
    assert block.count("made.token") == 2  # the check and the one box; nothing else reads it
    assert "unshownToken = null; return made" in block  # shown by one render, then forgotten
    assert "confirm.inline(actions, btn" in block and "confirmText: 'Revoke'" in block
    for call in ("request('GET', '/api/me/tokens')", "request('POST', '/api/me/tokens', b)", "request('DELETE', `/api/me/tokens/"):
        assert call in SETTINGS_JS, call


def test_the_people_list_offers_to_revoke_a_persons_tokens_only_while_a_token_switch_is_on() -> None:
    """Server administration → People → Manage: "Revoke tokens (n)" with an inline confirm, n = assistant_tokens + device_tokens
    (the server ends both families), shown only while assistant.enabled or push.enabled is on and the person has active tokens;
    the demo makes no tokens."""
    block = SETTINGS_JS[SETTINGS_JS.index("function adminSwitchOn(key)"):SETTINGS_JS.index("function inviteBlock(")]
    assert "all[key].value === true" in block
    assert "adminSwitchOn('assistant.enabled')" in block and "adminSwitchOn('push.enabled')" in block
    assert "(Number(u.assistant_tokens) || 0) + (Number(u.device_tokens) || 0)" in block
    assert "(assistantSwitchOn() || pushSwitchOn()) && tokenCount > 0" in block
    assert "`Revoke tokens (${tokenCount})`" in block and "Revoke assistant tokens" not in block
    assert "confirm.inline(actions, rev" in block and "confirmText: 'Revoke'" in block
    assert "A.revokeUserTokens(u.id)" in block
    assert "revokeUserTokens: (id) => request('POST', `/api/admin/users/${id}/revoke-tokens`)" in SETTINGS_JS
    assert "admin: 'revoked by an admin'" in SETTINGS_JS  # the person's activity says who ended the tokens
    assert "loadPeople(); // \"Revoke tokens\" shows only while a token switch is on" in SETTINGS_JS
    assert "if (pushHost) renderPush(pushHost)" in SETTINGS_JS  # the Phone shortcuts block follows the admin's switch
    assert "onclick" not in block and "javascript:" not in block  # no inline handlers: the CSP forbids inline scripts
    assert "route('POST', userIdRoute('/revoke-tokens')" in MOCK_AUTH_JS and "assistant_tokens: 0, device_tokens: 0" in MOCK_AUTH_JS


def test_the_assistant_card_offers_saving_as_a_separate_choice_and_says_what_each_token_can_do() -> None:
    """Part C: a token is read-only unless "Can also save food and recipes" is ticked (off by default); the list says
    "Read only" or "Read and save" from the token's scopes; the activity list names the two save events."""
    block = SETTINGS_JS[SETTINGS_JS.index("// Section: Assistant access"):SETTINGS_JS.index("// Section: This device")]
    assert "id: 'set-token-can-log'" in block and "'Can also save food and recipes'" in block
    assert "checked" not in block[block.index("id: 'set-token-can-log'"):block.index("id: 'set-token-can-log'") + 120]  # unticked
    assert "can_log: canLog.checked" in block  # sent as a boolean; the server's answer decides the scopes
    assert "(t.scopes || []).includes('assistant:log')" in block
    assert "'Read and save' : 'Read only'" in block
    assert "'assistant.food_logged': 'Assistant saved food'" in SETTINGS_JS
    assert "'assistant.recipe_saved': 'Assistant saved a recipe'" in SETTINGS_JS


def test_the_assistant_card_offers_remembering_tastes_as_a_second_separate_choice() -> None:
    """Note 09 §4.8b: "Also let it remember tastes (likes and dislikes)" is its own tick, off by default, sent as its own boolean
    (``can_prefs``); the list says what each token can do; the activity list names the change. Its behaviour in Node is
    ``tests/test_assistant_ui.py``."""
    block = SETTINGS_JS[SETTINGS_JS.index("// Section: Assistant access"):SETTINGS_JS.index("// Section: This device")]
    start = block.index("id: 'set-token-can-prefs'")
    assert "'Also let it remember tastes (likes and dislikes)'" in block
    assert "checked" not in block[start:start + 120]  # unticked
    assert "can_log: canLog.checked, can_prefs: canPrefs.checked" in block  # two booleans; the server's answer decides the scopes
    assert "(t.scopes || []).includes('assistant:prefs')" in block
    assert "'Read, save and tastes'" in block and "'Read and tastes'" in block
    assert block.index("id: 'set-token-can-log'") < start  # the tick for saving food stays as it was, first
    assert "'assistant.preference_set': 'Assistant remembered a taste'" in SETTINGS_JS


def test_the_activity_list_names_a_change_of_the_assistant_trust_choice() -> None:
    """Assistant step 2, part C: every change of "How much do you trust the assistant?" is an ``ai.trust_changed`` row;
    the activity list shows it in the choice's own words, and Ask's saves read "with “Ask”"."""
    assert "'ai.trust_changed': 'Trust in the assistant changed'" in SETTINGS_JS
    assert "const TRUST_NAME = { ask: 'Ask me before every save', conversation: 'Trust it for this conversation', always: 'Trust it always' };" in SETTINGS_JS
    assert "if (ev.action === 'ai.trust_changed') return `${TRUST_NAME[d.old] || d.old} → ${TRUST_NAME[d.new] || d.new}`;" in SETTINGS_JS


def test_the_iphone_app_is_the_first_settings_card_and_connects_in_one_press():
    """Owner, 2026-12-17: "to connect the phone to the server I shouldn't need to scroll", and "Connected devices" was unclear."""
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    assert index.index('id="set-iphone"') < index.index('id="set-account"')
    assert 'data-title="iPhone app"' in index and 'data-title="Withings and Whoop"' in index and "Connected devices" not in index
    js = (STATIC / "js" / "views" / "settings.js").read_text(encoding="utf-8")
    fn = js[js.index("async function renderIphone"):js.index("// Section: Assistant access")]
    assert "action('Connect the iPhone app', 'primary'" in fn and "kind: res.app_sync_enabled ? 'app_sync' : 'app'" in fn
    assert "out.replaceChildren(...pushTokenBox(made));" in fn  # the QR code shows in the same card
    assert "const show = !!(res && res.enabled);" in fn  # hidden while the server has phone tokens off, and in the demo
    nav = js[js.index("function renderNav()"):js.index("function syncAdminEntry()")]
    assert "nav.append(h('li', {}, server), h('li', {}, keys), h('li', {}, health));" in nav  # in the iPhone app, Your server comes first
