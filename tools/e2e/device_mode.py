#!/usr/bin/env python3
"""The web app as the iPhone app packs it (design note 38, step 1: device mode) in Chromium.

    python tools/e2e/device_mode.py                    # no server: the copy is built and served statically
    python tools/e2e/device_mode.py --out /tmp/kh-device

Builds the iPhone app's copy (``scripts/build_preview.py --device``), serves it from a throw-away static server on localhost, and
stands in for the iPhone app's message handlers. At 375x812 light and 1280x800 dark, each in a fresh browser profile:

* there is no demo pill, no demo banner and no "Keep my data in this browser" button; the log starts empty with no sample person;
* the one person is not an admin, and Settings has no sign-out button and no signed-in devices list; Account has no Delete my
  account (one line points to Start over), no password, email, two-step, passkeys or sign-in activity; This device says the data is
  kept on this iPhone, names the paired server before anything was sent, and offers "Apple Health and server", which asks the app
  to open its settings;
* after the setup's Start the focus is on the Today tab; the Add food shortcut puts it in the search box, Labs → Back to Profile on
  the Profile tab;
* an entry is added, the page reloaded: the entry is still on Today; after the save the app was handed the safety copy, which holds it;
* This device → Your server: Sync now hands the new entry to the stand-in app once, and the section names the server and says
  that changes are sent too with a token both ways;
* the iPhone's own AI (step 5), with a stand-in for the app's model: Settings → AI features has one switch; once it is on, Add offers
  Describe a meal, which sends the server's cleaned data to the app and shows the matches and the server's notice; a low gets the
  Treating a low card and the model is not asked;
* no request to any other host, no console or page error (CSP violations included), no sideways scroll.
* paired with a token both ways (design note 39, steps 3 and 4; 375x812 light), with a stand-in for the server's gateway: This
  device says the token works both ways, Food data says the server's food services are used, Settings → AI features lists Describe
  a meal on the server's AI and offers "Use only this iPhone's AI"; Describe a meal goes to the server and its answer is shown with
  its food named by the phone's own id; with "Use only this iPhone's AI" on, the iPhone's model answers and the server is not asked.
* sync both ways (design note 39, steps 6 and 7; 375x812 light), with a stand-in for the change feed: Sync now brings an entry made
  on the server to Today; the phone's edit of an entry also changed on the server shows the conflict card with "Keep the saved one"
  and "Use mine"; "Use mine" sends the edit again on the server's version; Settings says it syncs both ways.
* without a server both ways, the Ask tab is there and says why Ask cannot run, never the web demo's text; Add says a photo of a
  meal needs the server's AI.
* Ask on the phone (design note 39; 375x812 light), with a stand-in for the change feed and the server's chat: an open Ask screen
  turns on by itself once the first both-ways sync is done; the Ask tab offers the
  conversation and says it always asks before saving; the question goes to the server with trust "ask"; the server's card names
  the phone's own food; Save as eaten adds the entry on the phone with the card's ID; Scan offers a plate photo.
* the Care team on the phone (owner, 2026-11-26; 375x812 light), with a stand-in for the server's gateway: Today shows the new note,
  the note is plain text and marked read with the version shown, Delete reaches the server and no note text is kept; Settings →
  Care team lists who is on it, read-only, and says to change it in the server's web app; No thanks on Plan; offline says so; with
  no server there is no Care team section.
* a recipe page read on the iPhone with no server (owner, 2026-11-26; 375x812 light): the sheet says this iPhone reads the page
  and only the link goes out; the app is asked for the link only; the review says where it was read; the page's scripts never run;
  the recipe saves with its link.

Nothing leaves the machine. Prints PASS / FAIL lines and writes ``<out>/report.json``; exit status 1 on any failure.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import khserver
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(tempfile.gettempdir()) / "kidney-health-e2e" / "device-mode"
RESULTS: list[dict] = []
# The app's side of sending to a server (step 4): a paired server whose POST /push/v1/sync takes every row it is sent.
STUB = ("window.__kh = { copies: [], phone: [], sync: [], ai: [] };"
        "window.__kh.answer = (text) => { const b = JSON.parse(text); window.__kh.sync.push(b);"
        " const n = (k) => (b[k] || []).length; const kinds = ['foods', 'entries', 'labs', 'symptoms', 'weights', 'readings'];"
        " const added = Object.fromEntries(kinds.map((k) => [k, n(k)])); const none = Object.fromEntries(kinds.map((k) => [k, 0]));"
        " return { ok: true, status: 200, json: JSON.stringify({ added, already_there: none, skipped: { food_not_found: 0, day_full: 0 } }) }; };"
        "window.webkit = { messageHandlers: { safetyCopy: { postMessage: (t) => window.__kh.copies.push(String(t)) },"
        " phone: { postMessage: (m) => window.__kh.phone.push(String(m)) },"
        " bridge: { postMessage: async (r) => r.kind === 'services' ? { ok: true, off: false, usda: false, scan: true }"
        " : r.kind === 'scanBarcode' ? { ok: true, code: '3017624010701', format: 'ean_13' }"
        " : r.kind === 'serverInfo' ? { ok: true, paired: true, server: 'food.example.org' }"
        " : r.kind === 'serverSyncCheck' ? { ok: true, status: 200, json: '{\"ok\": true}' }"
        " : r.kind === 'serverSync' ? window.__kh.answer(r.body)"
        " : r.kind === 'aiStatus' ? { ok: true, available: true, reason: null }"
        " : r.kind === 'ai' ? (window.__kh.ai.push(r), { ok: true, answer: { status: 'ok', items: ["
        "   { text: '2 eggs', search: 'egg', amount: 2, unit: 'serving' }] } })"
        " : { error: 'off_off', message: 'off' } } } };")


# Design note 39: the same app paired with a token both ways. The stand-in gateway answers GET /push/v1/about, the server's AI status
# (describe a meal available) and its parse-meal, whose match is a built-in food under the server's own id.
BOTH_WAYS = ("window.__kh = { copies: [], phone: [], api: [], ai: [] };"
             "window.__kh.status = { enabled: true, opted_in: true, available: true, reason: null, message: null, provider: { label: 'Home AI', host: 'ai.home.lan' },"
             " consent: { text: { host: 'ai.home.lan', skip_preview: true }, photos: null, chat: null, labs: null, voice: null }, routing: { mode: 'routed' },"
             " routes: { describe: { feature: 'describe', label: 'Describe a meal', available: true, consent: { host: 'ai.home.lan', skip_preview: true } } },"
             " features: { parse_meal: true }, daily_limit: null, remaining_today: null };"
             "window.__kh.parse = () => { const api = KH.mock.instance; const f = api._foods.find((x) => x.source === 'builtin' && /egg/i.test(x.name));"
             " const food = { ...api._foodView(f), id: 999999 }; return { status: 'ok', feature: 'parse_meal', provider: { label: 'Home AI' },"
             " items: [{ text: '2 eggs', search: 'egg', amount: 2, unit: 'serving', matches: [{ food, servings: 2 }] }], dropped: [],"
             " notice: 'Checked by your server. Nothing is logged until you add it.' }; };"
             "window.__kh.gateway = (r) => { window.__kh.api.push({ method: r.method, path: r.path });"
             " const reply = (json) => ({ ok: true, status: 200, json: JSON.stringify(json) });"
             " if (r.path === '/push/v1/about') return reply({ account: 'acct-1', api_version: 1 });"
             " if (r.path === '/push/v1/api/ai/status') return reply(window.__kh.status);"
             " if (r.path.startsWith('/push/v1/api/ai/parse-meal')) return reply(window.__kh.parse());"
             " return { ok: true, status: 404, json: '{\"detail\": \"Not Found\"}' }; };"
             "window.webkit = { messageHandlers: { safetyCopy: { postMessage: (t) => window.__kh.copies.push(String(t)) },"
             " phone: { postMessage: (m) => window.__kh.phone.push(String(m)) },"
             " bridge: { postMessage: async (r) => r.kind === 'services' ? { ok: true, off: false, usda: false, scan: false }"
             " : r.kind === 'serverInfo' ? { ok: true, paired: true, server: 'food.example.org' }"
             " : r.kind === 'serverSyncCheck' ? { ok: true, status: 200, json: '{\"ok\": true}' }"
             " : r.kind === 'serverApi' ? window.__kh.gateway(r)"
             " : r.kind === 'aiStatus' ? { ok: true, available: true, reason: null }"
             " : r.kind === 'ai' ? (window.__kh.ai.push(r), { ok: true, answer: { status: 'ok', items: ["
             "   { text: '2 eggs', search: 'egg', amount: 2, unit: 'serving' }] } })"
             " : { error: 'off_off', message: 'off' } } } };")


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" ({detail})" if detail and not ok else ""))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args: object) -> None:  # the walk prints its own lines
        pass


def walk(browser, base: str, width: int, height: int, scheme: str) -> None:
    tag = f"{width}-{scheme}"
    ctx = browser.new_context(viewport={"width": width, "height": height}, color_scheme=scheme)
    ctx.add_init_script(STUB)
    page = ctx.new_page()
    errors: list[str] = []
    others: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: others.append(r.url) if not r.url.startswith(base) else None)
    page.goto(f"{base}/index.html#today")
    page.wait_for_selector("#view-today:not([hidden])", timeout=30000)
    page.wait_for_timeout(800)
    check(f"[{tag}] no demo pill or banner", page.locator("#brand-pill").is_hidden() and page.locator("#preview-banner").is_hidden())
    check(f"[{tag}] no Keep my data button", page.locator("#preview-banner-keep").is_hidden())
    # The first-start setup (js/views/welcome.js): an empty log of one's own, the profile basics, the optional server, done.
    page.wait_for_selector("#sheet-welcome[open]", timeout=10000)
    check(f"[{tag}] the setup opens at the first start", page.locator("#welcome-title").inner_text() == "Welcome to Kidney Health")
    check(f"[{tag}] the first start has no Close button (it is finished or skipped)", page.locator("#welcome-close").count() == 0)
    # Owner, 2026-12-20: the server first, then about you, backups and AI.
    page.click("#welcome-connect")
    page.wait_for_selector("#welcome-server-next")
    page.click("#welcome-server")
    check(f"[{tag}] the server step opens the phone settings", page.evaluate("window.__kh.phone") == ["settings"])
    page.click("#welcome-server-next")
    page.fill("#welcome-name", "Kim")
    page.select_option("#welcome-stage", "4")
    page.select_option("#welcome-diabetes", "type1")
    page.click("#welcome-about-next")
    page.click("#welcome-backup-next")
    page.click("#welcome-ai-next")
    page.wait_for_selector("#welcome-body #source-off")  # step 5: the food sources (owner, 2026-12-31)
    page.click("#welcome-sources-next")
    page.click("#welcome-done")
    page.wait_for_timeout(300)
    focus = page.evaluate("document.activeElement && document.activeElement.id")
    check(f"[{tag}] after Start the focus is on the Today tab, not the page", focus == "tab-today", str(focus))
    profile = page.evaluate("KH.request('GET', '/api/profile')")
    check(f"[{tag}] the setup saved the profile", profile.get("name") == "Kim" and profile.get("ckd_stage") == "4" and profile.get("diabetes_chosen") is True)
    check(f"[{tag}] the setup is closed", not page.locator("#sheet-welcome[open]").count())
    page.evaluate("window.__kh.phone.length = 0")
    start = page.evaluate("KH.request('GET', '/api/log?date=' + KH.state.date)")
    check(f"[{tag}] the log starts empty", len(start.get("entries", [])) == 0)
    me = page.evaluate("KH.request('GET', '/api/auth/status')")
    user = me.get("user") or {}
    check(f"[{tag}] one person, not an admin", user.get("username") == "me" and user.get("role") == "user", json.dumps(user)[:120])
    # Profile's weight in the person's unit (user.units.weight, pounds by default) answered by the phone's own settings; kept in kg.
    put = page.evaluate("KH.request('PUT', '/api/profile', { weight_kg: 70.23 }).then(() => KH.loadProfile(true)).then((p) => p.weight_kg, (e) => String(e && (e.detail || e.message)))")
    page.goto(f"{base}/index.html#profile")
    page.wait_for_selector("#view-profile:not([hidden])", timeout=30000)
    for _ in range(100):
        if page.input_value("#pf-weight"):
            break
        page.wait_for_timeout(100)
    unit = page.evaluate("KH.request('GET', '/api/me/settings')")["settings"]["user.units.weight"]
    check(f"[{tag}] Profile shows the weight in pounds, the phone's default unit",
          unit["value"] == "lb" and page.input_value("#pf-weight") == "154.8" and page.locator("#pf-weight-label").inner_text() == "Weight (lb)",
          f"{put} {page.input_value('#pf-weight')!r}")
    page.evaluate("window.__kh.copies.length = 0")  # the profile's own safety copy is not the one the entry check below reads
    page.goto(f"{base}/index.html#settings")
    page.wait_for_selector("#view-settings:not([hidden])", timeout=30000)
    page.wait_for_timeout(800)
    check(f"[{tag}] no sign-out and no device list", page.locator("#set-signout").count() == 0 and page.locator("#set-devices").count() == 0)
    # Account has only what the phone can use: no Delete my account (it left a sign-in page with no way back), no sign-in parts.
    gone = ["#set-delete", "#set-password", "#set-email", "#set-two-step", "#set-passkeys", "#set-activity"]
    left = [sel for sel in gone if page.locator(sel).count()]
    check(f"[{tag}] Account has no delete and no sign-in parts", not left, ", ".join(left))
    account = page.locator("#set-account-body").inner_text()
    check(f"[{tag}] Account points to Start over and names no admin or address",
          "Start over with an empty log" in account and "admin" not in account.lower() and "192.168" not in account, account[:200])
    # The stand-in app is paired: This device says so before anything was sent (it used to say "with no server" and "Not paired").
    body = page.locator("#set-device-body").inner_text()
    for _ in range(50):
        if "paired with food.example.org" in body and "Not paired" not in body:
            break
        page.wait_for_timeout(100)
        body = page.locator("#set-device-body").inner_text()
    check(f"[{tag}] This device shows the pairing before the first send",
          "On this iPhone, paired with food.example.org" in body and "Not paired" not in body, body[:200])
    check(f"[{tag}] This device says the data is on this iPhone", "kept on this iPhone" in body, body[:120])
    page.click("#set-phone-settings")
    check(f"[{tag}] Apple Health and server asks the app", page.evaluate("window.__kh.phone") == ["settings"])
    page.click("#settings-nav-keys")
    check(f"[{tag}] the Keys and services chip opens it in the app", page.evaluate("window.__kh.phone") == ["settings", "keys"])
    food = page.evaluate("KH.request('GET', '/api/foods?q=banana&limit=1')")["foods"][0]
    page.evaluate(f"KH.request('POST', '/api/log', {{ date: KH.state.date, meal: 'lunch', food_id: {food['id']}, servings: 1 }})")
    for _ in range(100):  # the page's CSP forbids the string evaluation wait_for_function uses
        if page.evaluate("window.__kh.copies.length"):
            break
        page.wait_for_timeout(100)
    copy = json.loads(page.evaluate("window.__kh.copies[window.__kh.copies.length - 1]"))
    check(f"[{tag}] the safety copy holds the entry", len(copy.get("log_entries", [])) == 1 and copy.get("format") == "kidney-health-export")
    # Your server (step 4): Sync now hands the new entry to the app for the paired server, and the section says so.
    page.click("#set-server-sync-now")
    for _ in range(100):
        if page.evaluate("window.__kh.sync.length") and "Nothing" in page.locator("#set-server-sync").inner_text():
            break
        page.wait_for_timeout(100)
    sent = page.evaluate("window.__kh.sync")
    entries = [e for b in sent for e in b.get("entries", [])]
    check(f"[{tag}] Sync now sends the new entry once", len(entries) == 1 and "builtin" in entries[0]["food"], json.dumps(sent)[:160])
    text = page.locator("#set-device-body").inner_text()
    shows_host = any(word == "food.example.org" for word in re.split(r"[\s,;:()]+", text))  # a whole word on screen, not a URL check
    check(f"[{tag}] the section says what was sent and what is not", shows_host and "Waiting to be sent" in text
          and "your changes and deletions are sent too" in text, text[:200])
    page.click("#set-server-sync-now")
    page.wait_for_timeout(600)
    check(f"[{tag}] a row is sent once", len([e for b in page.evaluate("window.__kh.sync") for e in b.get("entries", [])]) == 1)
    # Sync now says one short line once, not the long blocks again on every redraw (WCAG 4.1.3).
    said = page.locator("#set-server-sync-live").inner_text()
    live = page.evaluate("[...document.querySelectorAll('#set-device-body [aria-live]')].map((e) => e.id)")
    check(f"[{tag}] Sync now says one short line; the long blocks are not live regions",
          0 < len(said) < 120 and "set-server-sync" not in live and "set-server-changes" not in live, f"{said!r} {live}")
    # Run the setup again from Settings can be closed without finishing it.
    page.click("#set-run-setup")
    page.wait_for_selector("#sheet-welcome[open]", timeout=10000)
    page.click("#welcome-close")
    page.wait_for_timeout(300)
    focus = page.evaluate("document.activeElement && document.activeElement.id")
    check(f"[{tag}] Run the setup again has a Close button that puts the focus back",
          not page.locator("#sheet-welcome[open]").count() and focus == "set-run-setup", str(focus))
    # The native barcode scanner (owner, 2026-11-21): the Scan sheet offers Apple's scanner, and its code goes to the usual look-up.
    page.goto(f"{base}/index.html#add")
    page.wait_for_selector("#view-add:not([hidden])", timeout=30000)
    page.evaluate("KH.scan.open()")
    page.wait_for_selector("#scan-camera:not([hidden])", timeout=10000)
    check(f"[{tag}] Scan offers the iPhone's own scanner", page.locator("#scan-camera").inner_text() == "Scan with the camera")
    page.wait_for_timeout(1500)
    check(f"[{tag}] the scanned code goes to the usual look-up", page.locator("#scan-code").input_value() == "3017624010701",
          page.locator("#scan-status").inner_text()[:120])
    page.keyboard.press("Escape")
    page.goto(f"{base}/index.html#today")
    page.reload()
    page.wait_for_selector("#view-today:not([hidden])", timeout=30000)
    page.wait_for_timeout(800)
    check(f"[{tag}] the entry survives a reload", food["name"].split(",")[0].lower() in page.locator("#view-today").inner_text().lower())
    check(f"[{tag}] the setup does not come back once finished", not page.locator("#sheet-welcome[open]").count())
    # The focus goes to a control, not to the page: the Add food shortcut and Labs → Back to Profile.
    page.evaluate("KH.quickAction('add')")
    page.wait_for_timeout(300)
    focus = page.evaluate("document.activeElement && document.activeElement.id")
    check(f"[{tag}] the Add food shortcut puts the focus in the search field", focus == "food-search", str(focus))
    page.evaluate("KH.router.show('labs')")
    page.wait_for_selector("#view-labs:not([hidden])", timeout=10000)
    page.click("#labs-back")
    page.wait_for_timeout(300)
    focus = page.evaluate("document.activeElement && document.activeElement.id")
    check(f"[{tag}] Back to Profile puts the focus on the Profile tab", focus == "tab-profile", str(focus))
    page.goto(f"{base}/index.html#today")
    page.wait_for_selector("#view-today:not([hidden])", timeout=30000)
    ai_walk(page, base, tag)
    no_server_ask(page, base, tag)
    over = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    check(f"[{tag}] no sideways scroll", not over)
    check(f"[{tag}] no request to another host", not others, "; ".join(others[:3]))
    check(f"[{tag}] no console or page error", not errors, "; ".join(errors[:3]))
    ctx.close()


def ai_walk(page, base: str, tag: str) -> None:
    """Design note 38 §5.6: describe a meal on the iPhone's own model (a stand-in answers for it)."""
    page.goto(f"{base}/index.html#settings")
    page.wait_for_selector("#view-settings:not([hidden])", timeout=30000)
    page.wait_for_selector("#set-ai-slot input[type=checkbox]", timeout=30000)
    text = page.locator("#set-ai-slot").inner_text()
    check(f"[{tag}] AI settings say it runs on this iPhone", "runs on this iPhone" in text, text[:160])
    page.locator("#set-ai-slot input[type=checkbox]").check()
    page.wait_for_timeout(500)
    page.goto(f"{base}/index.html#add")
    page.wait_for_selector("#view-add:not([hidden])", timeout=30000)
    button = page.get_by_role("button", name="Describe a meal (AI)")
    button.wait_for(timeout=30000)
    button.click()
    page.wait_for_selector("#sheet-ai[open] textarea", timeout=10000)
    page.fill("#sheet-ai textarea", "2 eggs, scrambled")
    page.get_by_role("button", name="Find foods").click()
    page.wait_for_selector("#sheet-ai .ai-parse-item", timeout=10000)
    results = page.locator("#sheet-ai .ai-results").inner_text()
    sent = page.evaluate("window.__kh.ai")
    check(f"[{tag}] describe a meal asks the app with the server's data",
          sent[-1:] == [{"kind": "ai", "task": "parse_meal", "text": '{"text":"2 eggs, scrambled"}'}], json.dumps(sent)[:160])
    check(f"[{tag}] the matches and the server's notice are shown",
          "egg" in results.lower() and "Nothing is logged until you add it" in results, results[:160])
    page.fill("#sheet-ai textarea", "my sugar is 55")
    page.get_by_role("button", name="Find foods").click()
    page.wait_for_selector("#sheet-ai .ai-card-alert", timeout=10000)
    check(f"[{tag}] a low gets the Treating a low card, and the model is not asked",
          "Treating a low" in page.locator("#sheet-ai .ai-results").inner_text() and len(page.evaluate("window.__kh.ai")) == len(sent))
    page.keyboard.press("Escape")


def no_server_ask(page, base: str, tag: str) -> None:
    """No server both ways: the Ask tab says why it cannot run (never the demo's text); Add says where a meal photo comes from."""
    page.goto(f"{base}/index.html#ask")
    page.wait_for_selector("#view-ask:not([hidden])", timeout=30000)
    page.wait_for_selector("#ask-demo:not([hidden])", timeout=10000)
    text = page.locator("#ask-demo").inner_text()
    check(f"[{tag}] the Ask tab is there on the phone", page.locator("#tab-ask").is_visible())
    check(f"[{tag}] Ask says it uses the server's AI, not the demo's text",
          "Ask uses your Kidney Health server's AI." in text and "installed app" not in text and "preview" not in text, text[:200])
    check(f"[{tag}] and there is nothing to type into", page.locator("#ask-composer").is_hidden())
    check(f"[{tag}] and no microphone", page.locator("#ask-mic").count() == 0 or page.locator("#ask-mic").is_hidden())
    page.goto(f"{base}/index.html#add")
    page.wait_for_selector("#view-add:not([hidden])", timeout=30000)
    page.wait_for_selector("#ai-photo-where", timeout=10000)
    line = page.locator("#ai-photo-where").inner_text()
    check(f"[{tag}] Add says a photo of a meal needs the server's AI or an own key",
          "A photo of your meal or of a label needs your Kidney Health server's AI, your own AI key with photos turned on, or Apple's on-device AI on iOS 27." in line, line)


# Design note 39: Ask on the phone. The change feed as in SYNC (empty), the server's AI status with Ask and photos, and its chat,
# which answers with a card naming a built-in food by the server's own id.
ASK = ("window.__kh = { copies: [], phone: [], api: [], chats: [] };"
       "window.__kh.status = { enabled: true, opted_in: true, available: true, reason: null, message: null, provider: { label: 'Home AI', host: 'ai.home.lan' },"
       " consent: { text: null, photos: { host: 'ai.home.lan', skip_preview: true }, chat: { host: 'ai.home.lan', skip_preview: true }, labs: null, voice: null },"
       " routing: { mode: 'routed' }, routes: { chat: { feature: 'chat', available: true, text: 'Runs on your local AI (ai.home.lan).', consent: { host: 'ai.home.lan', skip_preview: true } },"
       " photos: { feature: 'photos', available: true, consent: { host: 'ai.home.lan', skip_preview: true } } },"
       " features: { chat: true, voice: true, plate: true, label: true }, trust: { setting: 'always', allowed: true, effective: 'always' }, daily_limit: null, remaining_today: null };"
       "window.__kh.card = () => { const f = KH.mock.instance._foods.find((x) => x.source === 'builtin' && /^banana/i.test(x.name));"
       " return { kind: 'confirm_save', text: 'Nothing has been saved yet. Check this, then press Save, or Cancel.', cards: [], numbers: [], notes: [], trust: 'ask', saved: [], questions: [],"
       " pending_save: { tool: 'log_food', date: KH.state.date, meal: 'breakfast', status: 'eaten', purpose: null, imports: [],"
       " items: [{ name: f.name, brand: null, as_asked: '1', servings: 1, grams: null, food_id: 4242, fdc_id: null, new_food: false, counted_as_treating_a_low: false }],"
       " numbers: [], payload: { entries: [{ date: KH.state.date, meal: 'breakfast', food_id: 4242, status: 'eaten', servings: 1,"
       " client_id: '3f2504e0-4f89-41d3-9a0c-0305e82c3301' }] } } }; };"
       "window.__kh.gateway = (r) => { window.__kh.api.push({ method: r.method, path: r.path });"
       " const reply = (json) => ({ ok: true, status: 200, json: JSON.stringify(json) });"
       " if (r.path === '/push/v1/about') return reply({ account: 'acct-1', api_version: 1, sync: { gateway: true, changes: true } });"
       " if (r.path.startsWith('/push/v1/changes') && r.method === 'GET') return reply({ changes: [], foods: [], next: '0', more: false });"
       " if (r.path === '/push/v1/changes') return reply({ results: JSON.parse(r.body).changes.map((c) => ({ kind: c.kind, id: c.id, status: 'done', version: c.version })) });"
       " if (r.path === '/push/v1/match') return reply({ known: {}, unknown: {} });"
       " if (r.path === '/push/v1/api/ai/status') return reply(window.__kh.status);"
       " if (r.path.startsWith('/push/v1/api/ai/chat')) { window.__kh.chats.push(JSON.parse(r.body)); return reply(window.__kh.card()); }"
       " return { ok: true, status: 404, json: '{\"detail\": \"Not Found\"}' }; };"
       "window.webkit = { messageHandlers: { safetyCopy: { postMessage: (t) => window.__kh.copies.push(String(t)) },"
       " phone: { postMessage: (m) => window.__kh.phone.push(String(m)) },"
       " bridge: { postMessage: async (r) => r.kind === 'services' ? { ok: true, off: false, usda: false, scan: false }"
       " : r.kind === 'serverInfo' ? { ok: true, paired: true, server: 'food.example.org' }"
       " : r.kind === 'serverSyncCheck' ? { ok: true, status: 200, json: '{\"ok\": true}' }"
       " : r.kind === 'serverSync' ? { ok: true, status: 200, json: JSON.stringify({ added: {}, already_there: {}, skipped: { food_not_found: 0, day_full: 0 } }) }"
       " : r.kind === 'serverApi' ? window.__kh.gateway(r)"
       " : r.kind === 'aiStatus' ? { ok: true, available: false, reason: 'not_eligible' }"
       " : r.kind === 'speechStatus' ? { ok: true, available: true, reason: null }"
       " : r.kind === 'dictate' ? (window.__kh.dictated = (window.__kh.dictated || 0) + 1, { ok: true, text: 'Can I have a banana now?' })"
       " : { error: 'off_off', message: 'off' } } } };")


def ask_walk(browser, base: str) -> None:
    """Design note 39: Ask on the phone through the server, a card saved on the phone, and a plate photo under Scan on Add."""
    tag = "ask"
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, color_scheme="light")
    ctx.add_init_script(ASK)
    page = ctx.new_page()
    errors: list[str] = []
    others: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: others.append(r.url) if not r.url.startswith(base) else None)
    page.goto(f"{base}/index.html#today")
    page.wait_for_selector("#view-today:not([hidden])", timeout=30000)
    page.wait_for_timeout(800)
    page.evaluate("KH.request('PUT', '/api/device/setup', { done: true }).then(() => KH.mock.local.flush())")  # past the first-start setup
    page.evaluate("KH.request('PATCH', '/api/me/ai', { opt_in: true })")
    # The Ask screen is open while the first both-ways sync runs: it turns on by itself, with no reload or leaving the screen.
    page.evaluate("KH.router.show('ask')")
    page.wait_for_selector("#view-ask:not([hidden])", timeout=30000)
    for _ in range(50):  # the screen asks for the AI status when it is shown
        if page.locator("#ask-demo").is_visible():
            break
        page.wait_for_timeout(100)
    before = page.evaluate("({ synced: !!(KH.mock.instance._serverChanges || {}).first, notice: !document.querySelector('#ask-demo').hidden })")
    page.evaluate("KH.mock.serverApi.forget(); KH.mock.serverSync.sendNow()")
    for _ in range(50):
        if page.evaluate("KH.mock.serverChanges.active()"):
            break
        page.wait_for_timeout(100)
    for _ in range(50):
        if page.locator("#ask-composer").is_visible():
            break
        page.wait_for_timeout(100)
    check(f"[{tag}] an open Ask screen turns on once the first sync is done", not before["synced"] and before["notice"]
          and page.locator("#ask-composer").is_visible() and page.locator("#ask-demo").is_hidden(), json.dumps(before))
    page.evaluate("KH.mock.local.flush()")
    page.goto(f"{base}/index.html#ask")
    page.reload()
    page.wait_for_selector("#view-ask:not([hidden])", timeout=30000)
    page.wait_for_selector("#ask-composer:not([hidden])", timeout=10000)
    page.wait_for_selector("#ask-trust:not([hidden])", timeout=10000)
    check(f"[{tag}] Ask offers the conversation", page.locator("#ask-demo").is_hidden() and page.locator("#ask-input").is_visible())
    line = page.locator("#ask-trust-line").inner_text()
    check(f"[{tag}] and says it always asks before saving", "always asks before it saves" in line, line)
    # Speaking the question (owner, 2026-11-26): the app works the words out on the iPhone; they go into the box, nothing is sent.
    page.wait_for_selector("#ask-mic:not([hidden])", timeout=10000)
    page.click("#ask-mic")
    page.wait_for_function("() => document.querySelector('#ask-input').value.length > 0", timeout=10000)
    check(f"[{tag}] the microphone asks the app to listen and puts the words in the box",
          page.evaluate("window.__kh.dictated") == 1 and page.input_value("#ask-input") == "Can I have a banana now?", page.input_value("#ask-input"))
    check(f"[{tag}] and nothing is sent until Send", page.evaluate("window.__kh.chats.length") == 0
          and "Nothing has been sent to the AI." in page.inner_text("#ask-voice-line"), page.inner_text("#ask-voice-line"))
    page.fill("#ask-input", "I had a banana for breakfast")
    page.click("#ask-send")
    page.wait_for_selector("#ask-thread .ask-pending", timeout=10000)
    sent = page.evaluate("window.__kh.chats")
    check(f"[{tag}] the question goes to the server with trust ask", len(sent) == 1 and sent[0].get("trust") == "ask", json.dumps(sent)[:200])
    page.get_by_role("button", name="Save as eaten").click()
    page.wait_for_selector("#ask-thread .ask-saved", timeout=10000)
    got = page.evaluate("KH.mock.instance._entries.filter((e) => e.client_id === '3f2504e0-4f89-41d3-9a0c-0305e82c3301')"
                        ".map((e) => [KH.mock.instance._food(e.food_id).source, e.food_name])")
    check(f"[{tag}] Save adds the entry on the phone once, with the phone's own food", len(got) == 1 and got[0][0] == "builtin"
          and "banana" in got[0][1].lower(), json.dumps(got))
    saved_at = [r["path"] for r in page.evaluate("window.__kh.api")]
    check(f"[{tag}] and not through the server's log route", not any("/api/log" in x for x in saved_at), json.dumps(saved_at)[:200])
    page.goto(f"{base}/index.html#add")
    page.wait_for_selector("#view-add:not([hidden])", timeout=30000)
    page.click("#btn-scan")
    button = page.locator("#scan-menu-plate")
    button.wait_for(state="visible", timeout=30000)
    check(f"[{tag}] Scan offers a plate photo from the server", button.is_visible() and page.locator("#ai-photo-where").count() == 0)
    over = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    check(f"[{tag}] no sideways scroll", not over)
    check(f"[{tag}] no request to another host", not others, "; ".join(others[:3]))
    check(f"[{tag}] no console or page error", not errors, "; ".join(errors[:3]))
    ctx.close()


# The person's own AI key with no server ever set up (the owner, 2026-11-25; design note 39 §6.5): no pairing, no Apple model on this
# iPhone, an OpenAI key in the app, and a stand-in provider behind it.
OWN_KEY = ("window.__kh = { copies: [], phone: [], own: [] };"
           "window.webkit = { messageHandlers: { safetyCopy: { postMessage: (t) => window.__kh.copies.push(String(t)) },"
           " phone: { postMessage: (m) => window.__kh.phone.push(String(m)) },"
           " bridge: { postMessage: async (r) => r.kind === 'services' ? { ok: true, off: false, usda: false, scan: false }"
           " : r.kind === 'serverInfo' ? { ok: true, paired: false }"
           " : r.kind === 'aiStatus' ? { ok: true, available: false, reason: 'not_eligible' }"
           " : r.kind === 'ownAIStatus' ? { ok: true, set: true, provider: 'openai', label: 'OpenAI', host: 'api.openai.com', model: 'gpt-6-luna', photos: false }"
           " : r.kind === 'ownAI' ? (window.__kh.own.push(r), { ok: true, refusal: null, finish: 'stop',"
           "   content: JSON.stringify({ items: [{ text: '2 eggs', search: 'egg', amount: 2, unit: 'serving' }], status: 'ok' }) })"
           " : { error: 'not_paired' } } } };")


def own_key_walk(browser, base: str) -> None:
    """No server at all: Settings says where each feature runs, describe a meal goes to the person's own key after the consent sheet,
    Ask says it needs a server, and Add says how photos can work."""
    tag = "own-key"
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, color_scheme="light")
    ctx.add_init_script(OWN_KEY)
    page = ctx.new_page()
    errors: list[str] = []
    others: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: others.append(r.url) if not r.url.startswith(base) else None)
    page.goto(f"{base}/index.html#today")
    page.wait_for_selector("#view-today:not([hidden])", timeout=30000)
    page.wait_for_timeout(800)
    page.evaluate("KH.request('PUT', '/api/device/setup', { done: true }).then(() => KH.mock.local.flush())")
    page.wait_for_timeout(300)
    page.goto(f"{base}/index.html#settings")
    page.reload()
    page.wait_for_selector("#view-settings:not([hidden])", timeout=30000)
    page.wait_for_selector("#set-ai-slot input[type=checkbox]", timeout=30000)
    page.locator("#set-ai-slot input[type=checkbox]").first.check()
    page.wait_for_selector("#set-ai-where", timeout=10000)
    text = page.locator("#set-ai-slot").inner_text()
    check(f"[{tag}] Settings says describe a meal uses the own key", "Describe a meal: your own key with OpenAI" in text, text[:300])
    check(f"[{tag}] and that lab reports never go to it", "Lab reports, and anything with your name or date of birth, are never sent to it." in text)
    page.goto(f"{base}/index.html#add")
    page.wait_for_selector("#view-add:not([hidden])", timeout=30000)
    button = page.get_by_role("button", name="Describe a meal (AI)")
    button.wait_for(timeout=30000)
    line = page.locator("#ai-photo-where").inner_text()
    check(f"[{tag}] Add says photos can go to the own key once turned on", "turn on \"Also send meal and label photos to this AI\"" in line, line)
    button.click()
    page.wait_for_selector("#sheet-ai[open] textarea", timeout=10000)
    page.fill("#sheet-ai textarea", "2 eggs, scrambled")
    page.get_by_role("button", name="Find foods").click()
    page.wait_for_selector("#sheet-ai-consent[open]", timeout=10000)
    sheet = page.locator("#sheet-ai-consent").inner_text()
    check(f"[{tag}] the consent sheet names the provider and its host first", "this iPhone sends" in sheet and any(word == "api.openai.com" for word in re.split(r"[\s,;:()]+", sheet))
          and "privacy filter" not in sheet, sheet[:300])
    check(f"[{tag}] nothing was sent before agreeing", page.evaluate("window.__kh.own.length") == 0)
    page.locator("#sheet-ai-consent").get_by_role("button", name="Agree and send").click()
    page.wait_for_selector("#sheet-ai .ai-parse-item", timeout=10000)
    sent = page.evaluate("window.__kh.own")
    check(f"[{tag}] describe a meal goes to the own key with the server's data only",
          sent[-1:] == [{"kind": "ownAI", "task": "parse_meal", "text": '{"text":"2 eggs, scrambled"}'}], json.dumps(sent)[:200])
    page.keyboard.press("Escape")
    page.goto(f"{base}/index.html#ask")
    page.wait_for_selector("#ask-demo:not([hidden])", timeout=10000)
    ask = page.locator("#ask-demo").inner_text()
    check(f"[{tag}] Ask says it needs a server, and what the own key does", "Ask needs the server" in ask and "Your own AI key" in ask, ask[:300])
    over = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    check(f"[{tag}] no sideways scroll", not over)
    check(f"[{tag}] no request to another host", not others, "; ".join(others[:3]))
    check(f"[{tag}] no console or page error", not errors, "; ".join(errors[:3]))
    ctx.close()


# More on the iPhone's own AI (the owner, 2026-11-25; design note 39 §6.6): no server, no own key, Apple's model on iOS 27 (photos
# too). The stand-in model answers meal ideas with the first two candidates it was given.
PHONE_AI = ("window.__kh = { copies: [], phone: [], ai: [] };"
            "window.webkit = { messageHandlers: { safetyCopy: { postMessage: (t) => window.__kh.copies.push(String(t)) },"
            " phone: { postMessage: (m) => window.__kh.phone.push(String(m)) },"
            " bridge: { postMessage: async (r) => r.kind === 'services' ? { ok: true, off: false, usda: false, scan: false }"
            " : r.kind === 'serverInfo' ? { ok: true, paired: false }"
            " : r.kind === 'aiStatus' ? { ok: true, available: true, reason: null, photos: true }"
            " : r.kind === 'ownAIStatus' ? { ok: true, set: false }"
            " : r.kind === 'ai' ? (window.__kh.ai.push(r), r.task === 'next_meal' ? (() => { const c = JSON.parse(r.text).candidates;"
            "   return { ok: true, answer: { ideas: [{ theme: 'light', items: [{ food_id: c[0].id, quarters: 2 }, { food_id: c[1].id, quarters: 2 }],"
            "   reason_codes: ['low_sodium'], handbook: [] }], status: 'ok', refusal: 'none' } }; })()"
            "   : { ok: true, answer: { status: 'ok', items: [] } })"
            " : { error: 'not_paired' } } } };")


def phone_ai_walk(browser, base: str) -> None:
    """No server and no own key: Settings says meal ideas, recipes and photos run on this iPhone; Add offers AI meal ideas and a
    plate photo; meal ideas come back checked, from a data block small enough for the iPhone's model."""
    tag = "phone-ai"
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, color_scheme="light")
    ctx.add_init_script(PHONE_AI)
    page = ctx.new_page()
    errors: list[str] = []
    others: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: others.append(r.url) if not r.url.startswith(base) else None)
    page.goto(f"{base}/index.html#today")
    page.wait_for_selector("#view-today:not([hidden])", timeout=30000)
    page.wait_for_timeout(800)
    page.evaluate("KH.request('PUT', '/api/device/setup', { done: true }).then(() => {"
                  " Object.assign(KH.mock.instance._profile, { targets: { potassium_mg: { max: 3000 }, phosphorus_mg: { max: 1000 },"
                  " sodium_mg: { max: 2000 }, carbs_per_meal_g: 60 } }); return KH.mock.local.flush(); })")
    page.wait_for_timeout(300)
    page.goto(f"{base}/index.html#settings")
    page.reload()
    page.wait_for_selector("#view-settings:not([hidden])", timeout=30000)
    page.wait_for_selector("#set-ai-slot input[type=checkbox]", timeout=30000)
    page.locator("#set-ai-slot input[type=checkbox]").first.check()
    page.wait_for_selector("#set-ai-where", timeout=10000)
    text = page.locator("#set-ai-slot").inner_text()
    for feature in ("Meal ideas", "Recipes", "Photos (labels and plates)"):
        check(f"[{tag}] Settings says {feature} runs on this iPhone", f"{feature}: this iPhone's AI" in text, text[:400])
    page.goto(f"{base}/index.html#add")
    page.wait_for_selector("#view-add:not([hidden])", timeout=30000)
    page.click("#btn-scan")
    page.locator("#scan-menu-plate").wait_for(state="visible", timeout=30000)
    page.keyboard.press("Escape")
    check(f"[{tag}] Add offers a plate photo with no line about where photos go", page.locator("#ai-photo-where").count() == 0)
    page.get_by_role("button", name="AI meal ideas").click()
    page.get_by_role("button", name="Ask AI for ideas").click()
    page.wait_for_selector("#sheet-ai .ai-results h3, #sheet-ai .ai-results .card", timeout=10000)
    sent = page.evaluate("window.__kh.ai")
    last = sent[-1] if sent else {}
    check(f"[{tag}] meal ideas went to this iPhone's model", last.get("task") == "next_meal" and len(last.get("text", "")) <= 5000,
          json.dumps(last)[:200])
    check(f"[{tag}] with the condition worded as the server does", str(last.get("condition", "")).startswith("chronic kidney disease"))
    results = page.locator("#sheet-ai .ai-results").inner_text()
    check(f"[{tag}] the idea is shown, checked by the app", "A light" in results and "Apple" in results, results[:300])
    over = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    check(f"[{tag}] no sideways scroll", not over)
    check(f"[{tag}] no request to another host", not others, "; ".join(others[:3]))
    check(f"[{tag}] no console or page error", not errors, "; ".join(errors[:3]))
    ctx.close()


# AI order on the iPhone's own model (the owner, 2026-11-26; phone-ai-more2): the stand-in model puts the second candidate first.
PHONE_AI_ORDER = ("window.__kh = { copies: [], phone: [], ai: [] };"
                  "window.webkit = { messageHandlers: { safetyCopy: { postMessage: (t) => window.__kh.copies.push(String(t)) },"
                  " phone: { postMessage: (m) => window.__kh.phone.push(String(m)) },"
                  " bridge: { postMessage: async (r) => r.kind === 'services' ? { ok: true, off: false, usda: false, scan: false }"
                  " : r.kind === 'serverInfo' ? { ok: true, paired: false }"
                  " : r.kind === 'aiStatus' ? { ok: true, available: true, reason: null, photos: false }"
                  " : r.kind === 'ownAIStatus' ? { ok: true, set: false }"
                  " : r.kind === 'ai' ? (window.__kh.ai.push(r), r.task === 'rerank'"
                  "   ? { ok: true, answer: { order: [{ ref: 'f2', reason_codes: ['low_sodium'] }, { ref: 'f1', reason_codes: ['low_potassium'] }],"
                  "     status: 'ok', refusal: 'none' } } : { error: 'ai_failed', message: 'x' })"
                  " : { error: 'not_paired' } } } };")


def phone_ai_order_walk(browser, base: str) -> None:
    """No server and no own key: What fits on Add shows "AI order" with Apple's model, and the list comes back in its order."""
    tag = "phone-ai-order"
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, color_scheme="light")
    ctx.add_init_script(PHONE_AI_ORDER)
    page = ctx.new_page()
    errors: list[str] = []
    others: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: others.append(r.url) if not r.url.startswith(base) else None)
    page.goto(f"{base}/index.html#today")
    page.wait_for_selector("#view-today:not([hidden])", timeout=30000)
    page.wait_for_timeout(800)
    page.evaluate("KH.request('PUT', '/api/device/setup', { done: true })"
                  ".then(() => KH.request('PATCH', '/api/me/ai', { opt_in: true }))"
                  ".then(() => KH.request('GET', '/api/me/settings'))"
                  ".then((s) => KH.request('PATCH', '/api/me/settings', { guidance: { ...((s.settings.guidance || {}).value || {}), ai_enrich: true } }))"
                  ".then(() => { Object.assign(KH.mock.instance._profile, { targets: { potassium_mg: { max: 3000 }, phosphorus_mg: { max: 1000 },"
                  " sodium_mg: { max: 2000 }, carbs_per_meal_g: 60 } }); return KH.mock.local.flush(); })")
    page.wait_for_timeout(300)
    page.goto(f"{base}/index.html#add")
    page.reload()
    page.wait_for_selector("#view-add:not([hidden])", timeout=30000)
    page.wait_for_selector("#guidance-fits:not([hidden])", timeout=30000)
    page.locator("label[for=gfm-dinner]").click()
    toggle = page.locator(".g-ai-toggle")
    toggle.wait_for(timeout=15000)
    check(f"[{tag}] What fits offers AI order on this iPhone's model", "Apple" in toggle.inner_text(), toggle.inner_text())
    toggle.click()
    _until(page, "(document.querySelector('#guidance-fits-status') || {}).textContent.includes(\"AI's order\")", 15)
    sent = page.evaluate("window.__kh.ai")
    last = sent[-1] if sent else {}
    check(f"[{tag}] AI order went to this iPhone's model with no ids", last.get("task") == "rerank" and "ids" not in last
          and len(last.get("text", "")) <= 5000, json.dumps(last)[:200])
    status = page.locator("#guidance-fits-status").text_content() or ""
    check(f"[{tag}] the list is in the AI's order, the numbers the app's own", "numbers and fit checks are the app's own" in status, status)
    over = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    check(f"[{tag}] no sideways scroll", not over)
    check(f"[{tag}] no request to another host", not others, "; ".join(others[:3]))
    check(f"[{tag}] no console or page error", not errors, "; ".join(errors[:3]))
    ctx.close()


def both_ways_walk(browser, base: str) -> None:
    """Design note 39, steps 3 and 4: the server's food services and AI from the phone, and the choice of AI."""
    tag = "both-ways"
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, color_scheme="light")
    ctx.add_init_script(BOTH_WAYS)
    page = ctx.new_page()
    errors: list[str] = []
    others: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: others.append(r.url) if not r.url.startswith(base) else None)
    page.goto(f"{base}/index.html#today")
    page.wait_for_selector("#view-today:not([hidden])", timeout=30000)
    page.wait_for_timeout(800)
    page.evaluate("KH.request('PUT', '/api/device/setup', { done: true }).then(() => KH.mock.local.flush())")  # past the first-start setup
    page.goto(f"{base}/index.html#settings")
    page.reload()
    page.wait_for_selector("#view-settings:not([hidden])", timeout=30000)
    page.wait_for_selector("#set-ai-where", timeout=30000)
    device = page.locator("#set-device-body").inner_text()
    for _ in range(50):
        if "Both ways" in device:
            break
        page.wait_for_timeout(100)
        device = page.locator("#set-device-body").inner_text()
    check(f"[{tag}] This device says the token works both ways", "Both ways" in device, device[:200])
    food = page.locator("#set-food-using").inner_text() if page.locator("#set-food-using").count() else ""
    check(f"[{tag}] Food data says the server's food services are used", "server's food services" in food, food[:120])
    ai = page.locator("#set-ai-slot").inner_text()
    check(f"[{tag}] AI settings list Describe a meal on the server's AI", "Describe a meal: your server's AI" in ai, ai[:240])
    check(f"[{tag}] and offer Use only this iPhone's AI", "Use only this iPhone's AI" in ai)
    page.goto(f"{base}/index.html#add")
    page.wait_for_selector("#view-add:not([hidden])", timeout=30000)
    button = page.get_by_role("button", name="Describe a meal (AI)")
    button.wait_for(timeout=30000)
    button.click()
    page.wait_for_selector("#sheet-ai[open] textarea", timeout=10000)
    page.fill("#sheet-ai textarea", "2 eggs")
    page.get_by_role("button", name="Find foods").click()
    page.wait_for_selector("#sheet-ai .ai-parse-item", timeout=10000)
    results = page.locator("#sheet-ai .ai-results").inner_text()
    asked = [r["path"] for r in page.evaluate("window.__kh.api")]
    check(f"[{tag}] describe a meal goes to the server", "/push/v1/api/ai/parse-meal" in asked and not page.evaluate("window.__kh.ai"),
          json.dumps(asked)[:200])
    check(f"[{tag}] the server's answer is shown", "Checked by your server" in results and "egg" in results.lower(), results[:160])
    page.keyboard.press("Escape")
    got = page.evaluate("KH.request('POST', '/api/ai/parse-meal', { text: '2 eggs', meal: 'lunch' })"
                        ".then((a) => [a.items[0].matches[0].food.id, KH.mock.instance._food(a.items[0].matches[0].food.id).source])")
    check(f"[{tag}] its food is named by the phone's own id", got[0] != 999999 and got[1] == "builtin", json.dumps(got))
    page.evaluate("KH.mock.aiDevice.setOnly(true)")
    page.evaluate("KH.request('PATCH', '/api/me/ai', { opt_in: true })")
    before = len(page.evaluate("window.__kh.api"))
    answer = page.evaluate("KH.request('POST', '/api/ai/parse-meal', { text: '2 eggs', meal: 'lunch' })")
    check(f"[{tag}] with Use only this iPhone's AI, the iPhone answers",
          answer.get("provider", {}).get("label") == "Apple's on-device model" and len(page.evaluate("window.__kh.ai")) == 1)
    paths = [r["path"] for r in page.evaluate("window.__kh.api")[before:]]
    check(f"[{tag}] and the server's AI is not asked", not any("/api/ai/" in x for x in paths), json.dumps(paths)[:160])
    check(f"[{tag}] no request to another host", not others, "; ".join(others[:3]))
    check(f"[{tag}] no console or page error", not errors, "; ".join(errors[:3]))
    ctx.close()


# Design note 39, steps 6 and 7: a stand-in for the change feed. The first read brings one entry made on the server (a built-in food,
# with the version the page's own twin works out); POST /push/v1/changes answers what `window.__kh.next` says, else "done".
SYNC = ("window.__kh = { copies: [], phone: [], api: [], sent: [], feed: [], next: null, seq: 0 };"
        "window.__kh.entry = (extra) => { const api = KH.mock.instance; const f = api._foods.find((x) => x.source === 'builtin' && /banana/i.test(x.name));"
        " const row = { id: 7, date: KH.state.date, meal: 'lunch', food_id: 7, food_name: f.name, servings: 1, grams: null, note: null, status: 'eaten',"
        " nutrients: api._foodView(f).nutrients, purpose: null, client_id: '0f8fad5b-d9cb-469f-a165-70867728950e', created_at: '2026-11-20T08:00:00Z',"
        " updated_at: '2026-11-20T08:00:00Z', food: { builtin: { fdc_id: f.fdc_id, name: f.name } }, ...(extra || {}) };"
        " return { kind: 'entry', id: row.client_id, op: 'put', version: KH.rowVersions.version('entry', row), row }; };"
        "window.__kh.gateway = (r) => { window.__kh.api.push({ method: r.method, path: r.path });"
        " const reply = (json) => ({ ok: true, status: 200, json: JSON.stringify(json) });"
        " if (r.path === '/push/v1/about') return reply({ account: 'acct-1', api_version: 1, sync: { gateway: true, changes: true } });"
        " if (r.path.startsWith('/push/v1/changes') && r.method === 'GET') { const changes = window.__kh.feed.splice(0);"
        "   window.__kh.seq += changes.length; return reply({ changes, foods: [], next: String(window.__kh.seq), more: false }); }"
        " if (r.path === '/push/v1/changes') { const body = JSON.parse(r.body); window.__kh.sent.push(body); const next = window.__kh.next; window.__kh.next = null;"
        "   return reply({ results: body.changes.map((c) => next ? { kind: c.kind, id: c.id, ...next } : { kind: c.kind, id: c.id, status: 'done', version: c.version }) }); }"
        " if (r.path === '/push/v1/match') return reply({ known: {}, unknown: {} });"
        " if (r.path === '/push/v1/api/profile' && r.method === 'GET') return reply({ ...KH.mock.instance._profileView(), ckd_stage: '5', ckd_stage_chosen: true,"
        "   targets: { potassium_mg: { min: null, max: 2100 } } });"
        " if (r.path === '/push/v1/api/me/settings' && r.method === 'GET') return reply({ settings: { 'user.units.weight': { value: 'lb', source: 'user', editable: true } } });"
        " if (r.path === '/push/v1/api/guidance/preferences') return reply({ foods: [], groups: { like: [], less: [], never: [] }, learn_from_log: true });"
        " return { ok: true, status: 404, json: '{\"detail\": \"Not Found\"}' }; };"
        "window.webkit = { messageHandlers: { safetyCopy: { postMessage: (t) => window.__kh.copies.push(String(t)) },"
        " phone: { postMessage: (m) => window.__kh.phone.push(String(m)) },"
        " bridge: { postMessage: async (r) => r.kind === 'services' ? { ok: true, off: false, usda: false, scan: false }"
        " : r.kind === 'serverInfo' ? { ok: true, paired: true, server: 'food.example.org' }"
        " : r.kind === 'serverSyncCheck' ? { ok: true, status: 200, json: '{\"ok\": true}' }"
        " : r.kind === 'serverApi' ? window.__kh.gateway(r)"
        " : { error: 'off_off', message: 'off' } } } };")


def sync_walk(browser, base: str) -> None:
    """Design note 39, steps 6 and 7: an entry made on the server reaches Today; a conflict shows note 02's card; "Use mine"."""
    tag = "sync"
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, color_scheme="light")
    ctx.add_init_script(SYNC)
    page = ctx.new_page()
    errors: list[str] = []
    others: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: others.append(r.url) if not r.url.startswith(base) else None)
    page.goto(f"{base}/index.html#today")
    page.wait_for_selector("#view-today:not([hidden])", timeout=30000)
    page.wait_for_timeout(800)
    page.evaluate("KH.request('PUT', '/api/device/setup', { done: true }).then(() => KH.mock.local.flush())")  # past the first-start setup
    page.reload()
    page.wait_for_selector("#view-today:not([hidden])", timeout=30000)
    page.wait_for_timeout(800)
    page.evaluate("window.__kh.feed.push(window.__kh.entry())")
    page.evaluate("KH.mock.serverApi.forget(); KH.mock.serverSync.sendNow()")
    for _ in range(100):
        if page.evaluate("KH.mock.instance._entries.length"):
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(500)
    today = page.locator("#view-today").inner_text().lower()
    check(f"[{tag}] an entry made on the server shows on Today", "banana" in today, today[:200])
    # step 8: the profile, targets and settings come from the server; a saved meal made there arrives
    got = page.evaluate("[KH.mock.instance._profileView().ckd_stage, KH.mock.instance._profileView().targets.potassium_mg.max,"
                        " KH.mock.instance._effectiveSetting('user.units.weight', KH.mock.instance._currentUser().id).value]")
    check(f"[{tag}] the profile, a target and a setting come from the server", got == ["5", 2100, "lb"], json.dumps(got))
    page.evaluate("(() => { const api = KH.mock.instance; const f = api._foods.find((x) => x.source === 'builtin' && /banana/i.test(x.name));"
                  " const row = { name: 'Banana snack', note: null, meal_hint: 'snack', servings_made: null, steps: null, source_url: null,"
                  " items: [{ food_id: 7, food_name: f.name, servings: 1, nutrients: api._foodView(f).nutrients, food: { builtin: { fdc_id: f.fdc_id, name: f.name } } }],"
                  " client_id: '1b9d6bcd-bbfd-4b2d-9b5d-ab8dfbbd4bed', created_at: '2026-11-20T08:00:00Z', updated_at: '2026-11-20T08:00:00Z' };"
                  " window.__kh.feed.push({ kind: 'meal', id: row.client_id, op: 'put', version: KH.rowVersions.version('meal', row), row }); })()")
    page.evaluate("KH.mock.serverApi.forget(); KH.mock.serverSync.sendNow()")
    for _ in range(50):
        if page.evaluate("KH.mock.instance._templates.length"):
            break
        page.wait_for_timeout(100)
    check(f"[{tag}] a saved meal made on the server arrives", page.evaluate("KH.mock.instance._templates.map((t) => t.name)") == ["Banana snack"])
    # the phone changes it, and so did the server: the conflict card, and nothing overwritten
    entry_id = page.evaluate("KH.mock.instance._entries[0].id")
    page.evaluate(f"KH.request('PUT', '/api/log/{entry_id}', {{ servings: 2 }})")
    page.evaluate("window.__kh.next = { status: 'conflict', version: window.__kh.entry({ note: 'from the web' }).version,"
                  " row: window.__kh.entry({ note: 'from the web' }).row }")
    page.goto(f"{base}/index.html#settings")
    page.wait_for_selector("#set-server-sync-now", timeout=30000)
    page.click("#set-server-sync-now")
    page.wait_for_selector("#set-server-review .conflict", timeout=10000)
    card = page.locator("#set-server-review").inner_text()
    check(f"[{tag}] the conflict card shows both copies", "changed on another device" in card and "from the web" in card
          and "2 servings" in card, card[:240])
    check(f"[{tag}] with note 02's two answers", page.get_by_role("button", name=re.compile("^Keep the saved one")).count() == 1
          and page.get_by_role("button", name=re.compile("^Use mine")).count() == 1)
    # step 8 (§8.6): the badge says "1 to review", Today marks the entry "needs review", and the badge opens the cards
    badge = page.locator("#sync-badge")
    label = badge.get_attribute("aria-label") or ""
    check(f"[{tag}] the badge says 1 to review", badge.is_visible() and badge.inner_text().strip() == "1" and label.startswith("One change needs your choice"), label)
    page.goto(f"{base}/index.html#today")
    page.wait_for_selector("#view-today:not([hidden])", timeout=30000)
    page.wait_for_timeout(500)
    rows = page.locator("#view-today .row-btn").all_inner_texts()
    check(f"[{tag}] Today marks the entry needs review", any("needs review" in r.lower() for r in rows), json.dumps(rows + [page.evaluate("JSON.stringify([KH.mock.instance._serverChanges.items.map((x) => x.key), KH.mock.instance._entries.map((e) => e.client_id)])")])[:400])
    badge.click()
    page.wait_for_selector("#set-server-review .conflict", timeout=10000)
    focused = page.evaluate("document.activeElement && document.activeElement.id")
    check(f"[{tag}] the badge opens the cards", focused == "set-server-review-h", str(focused))
    first = page.evaluate("window.__kh.sent[window.__kh.sent.length - 1].changes[0]")
    page.get_by_role("button", name=re.compile("^Use mine")).click()
    page.wait_for_timeout(300)
    page.click("#set-server-sync-now")
    for _ in range(50):
        if len(page.evaluate("window.__kh.sent")) >= 2:
            break
        page.wait_for_timeout(100)
    again = page.evaluate("window.__kh.sent[window.__kh.sent.length - 1].changes[0]")
    server_version = page.evaluate("window.__kh.entry({ note: 'from the web' }).version")
    check(f"[{tag}] Use mine sends the edit again on the server's version", again["base"] == server_version and again["fields"]["servings"] == 2
          and first["base"] != server_version, json.dumps([first, again])[:240])
    page.wait_for_timeout(500)
    text = page.locator("#set-device-body").inner_text()
    check(f"[{tag}] Settings says it syncs both ways, with nothing left to review", "Both ways" in text and page.locator("#set-server-review").count() == 0,
          text[:240])
    check(f"[{tag}] and the badge is gone", not page.locator("#sync-badge").is_visible())
    # Left alone on Today, nothing changes on either side: no safety copy, no export.created row, and the feed is not read in a
    # loop (note 39 §8.5: after a change, at the front, on Sync now, and every 15 minutes).
    page.goto(f"{base}/index.html#today")
    page.wait_for_selector("#view-today:not([hidden])", timeout=30000)
    page.wait_for_timeout(12000)  # the run a last change started (10 seconds after its save) has finished
    page.evaluate("window.__kh.copies.length = 0; window.__kh.api.length = 0;"
                  " window.__kh.audit0 = KH.mock.instance._authState().events.filter((e) => e.action === 'export.created').length")
    page.wait_for_timeout(30000)
    idle = page.evaluate("({ copies: window.__kh.copies.length, reads: window.__kh.api.filter((r) => r.path.startsWith('/push/v1/changes')).length,"
                         " audit: KH.mock.instance._authState().events.filter((e) => e.action === 'export.created').length - window.__kh.audit0 })")
    check(f"[{tag}] idle for 30 seconds: no safety copy, no export.created row, the feed not read again",
          idle["copies"] == 0 and idle["audit"] == 0 and idle["reads"] == 0, json.dumps(idle))
    over = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    check(f"[{tag}] no sideways scroll", not over)
    check(f"[{tag}] no request to another host", not others, "; ".join(others[:3]))
    check(f"[{tag}] no console or page error", not errors, "; ".join(errors[:3]))
    ctx.close()


# Reminders as the iPhone's own notifications (design note 35 §7): a stand-in for the app's notifications, which iOS first asks about.
REMINDERS = ("window.__kh = { copies: [], phone: [], rem: [], permission: sessionStorage.getItem('khPermission') || 'not_asked' };"
             "window.webkit = { messageHandlers: { safetyCopy: { postMessage: (t) => window.__kh.copies.push(String(t)) },"
             " phone: { postMessage: (m) => window.__kh.phone.push(String(m)) },"
             " bridge: { postMessage: async (r) => r.kind === 'services' ? { ok: true, off: false, usda: false, scan: false }"
             " : r.kind === 'serverInfo' ? { ok: true, paired: false }"
             " : r.kind === 'aiStatus' ? { ok: true, available: false, reason: 'not_eligible' }"
             " : r.kind === 'ownAIStatus' ? { ok: true, set: false }"
             " : r.kind === 'reminders' ? (window.__kh.rem.push(JSON.parse(JSON.stringify(r))),"
             "   r.action === 'allow' && window.__kh.permission === 'not_asked' ? (window.__kh.permission = 'allowed') : null,"
             "   r.action === 'schedule' ? { ok: true, scheduled: r.items.length, permission: window.__kh.permission }"
             "   : r.action === 'test' ? { ok: true } : { ok: true, permission: window.__kh.permission, pending: 0 })"
             " : { error: 'not_paired' } } } };")


def _until(page, js: str, seconds: float = 10) -> bool:
    """Polls ``js`` in the page (wait_for_function evaluates a string, which the app's CSP refuses)."""
    for _ in range(int(seconds * 10)):
        if page.evaluate(js):
            return True
        page.wait_for_timeout(100)
    return False


def reminders_walk(browser, base: str) -> None:
    """Settings → Reminders in the iPhone app: the safety line, "stay on this iPhone", the permission asked from the tap, a reminder
    added and planned with only its kind and time, a test, and with notifications refused the way to iOS Settings."""
    tag = "reminders"
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, color_scheme="light")
    ctx.add_init_script(REMINDERS)
    page = ctx.new_page()
    errors: list[str] = []
    others: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: others.append(r.url) if not r.url.startswith(base) else None)
    page.goto(f"{base}/index.html#today")
    page.wait_for_selector("#view-today:not([hidden])", timeout=30000)
    page.wait_for_timeout(800)
    page.evaluate("KH.request('PUT', '/api/device/setup', { done: true }).then(() => KH.mock.local.flush())")
    page.wait_for_timeout(300)
    page.goto(f"{base}/index.html#settings")
    page.reload()
    page.wait_for_selector("#set-reminders-on", state="visible", timeout=30000)
    check(f"[{tag}] Settings lists Reminders", page.locator("#settings-nav").get_by_role("button", name="Reminders").count() == 1)
    text = page.locator("#set-reminders-body").inner_text()
    check(f"[{tag}] the safety line is shown", "Do not rely on them for low blood sugar; use your CGM's alerts." in text, text[:300])
    check(f"[{tag}] it says reminders stay on this iPhone", "Reminders set here stay on this iPhone." in text)
    check(f"[{tag}] no list of devices and no demo line", "Devices with notifications on" not in text and "demo" not in text.lower())
    check(f"[{tag}] iOS is not asked before the tap", not any(m["action"] == "allow" for m in page.evaluate("window.__kh.rem")))
    page.click("#set-reminders-on")
    page.wait_for_selector("#set-reminders-test", timeout=10000)
    check(f"[{tag}] on after allowing", "Notifications are on for this iPhone." in page.locator("#set-reminders-device").inner_text())
    page.click("#set-reminders-add")
    page.select_option("#set-reminder-what", "log_meal:dinner")
    page.fill("#set-reminder-time", "23:59")
    page.click("#set-reminder-save")
    page.wait_for_selector("#set-reminders-list .reminder-row", timeout=10000)
    _until(page, "window.__kh.rem.some((m) => m.action === 'schedule' && m.items.length > 0)")
    plan = [m for m in page.evaluate("window.__kh.rem") if m["action"] == "schedule"][-1]["items"]
    check(f"[{tag}] the plan covers the next 7 days", 6 <= len(plan) <= 7, json.dumps(plan)[:200])
    check(f"[{tag}] the plan holds only ids, times, kinds and meals",
          all(sorted(x) == ["at", "id", "kind", "meal"] and x["kind"] == "log_meal" and x["meal"] == "dinner" and x["at"].endswith("T23:59")
              for x in plan), json.dumps(plan)[:200])
    page.click("#set-reminders-test")
    check(f"[{tag}] the test says it comes in a few seconds",
          _until(page, "document.querySelector('#set-reminders-device-msg').textContent.includes('few seconds')"))
    check(f"[{tag}] a test is asked of the app", any(m["action"] == "test" for m in page.evaluate("window.__kh.rem")))
    opened = page.evaluate("KH.openScreen('add').then((ok) => ok && !document.querySelector('#view-add').hidden)")
    check(f"[{tag}] a tapped reminder opens Add", opened is True)
    check(f"[{tag}] only its screens can be opened", page.evaluate("KH.openScreen('admin')") is False)
    page.evaluate("sessionStorage.setItem('khPermission', 'denied')")
    page.goto(f"{base}/index.html#settings")
    page.reload()
    page.wait_for_selector("#set-reminders-open-settings", state="visible", timeout=30000)
    blocked = page.locator("#set-reminders-blocked").inner_text()
    check(f"[{tag}] refused: it says how to allow it in iOS Settings", "tap Notifications, then Kidney Health" in blocked, blocked)
    page.click("#set-reminders-open-settings")
    check(f"[{tag}] Open iPhone Settings asks the app", _until(page, "window.__kh.rem.some((m) => m.action === 'openSettings')"))
    over = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    check(f"[{tag}] no sideways scroll", not over)
    check(f"[{tag}] no request to another host", not others, "; ".join(others[:3]))
    check(f"[{tag}] no console or page error", not errors, "; ".join(errors[:3]))
    ctx.close()


# The owner, 2026-11-26: notes and suggestions from the Care team on the phone. A stand-in for the paired server's gateway: about
# names the Care team (Dee, a Clinician), one unread note from Dee and one suggestion from Jo; `window.__kh.net` "down" is a server
# that cannot be reached, `window.__kh.paired` false an iPhone with no server.
CARE = ("window.__kh = { copies: [], phone: [], api: [], net: 'up', paired: sessionStorage.getItem('khPaired') !== 'no' };"
        "window.__kh.notes = [{ id: 41, from: { name: 'Dee', removed: false }, area: 'labs', date: null,"
        " body: 'Bring your lab results to the visit. <b>not bold</b>', version: 2, created_at: new Date().toISOString(), edited_at: null, read_at: null }];"
        "window.__kh.sgs = [{ id: 7, share_id: 1, from_name: 'Jo', date: '2026-12-01', meal: 'dinner', note: 'Rice, like last week.',"
        " items: [{ food_id: 900, name: 'Rice, white, cooked', servings: 1, serving_desc: '1 cup', available: true }], fit: null,"
        " created_at: 'x', expires_at: 'y', answer: 'open' }];"
        "window.__kh.gateway = (r) => { window.__kh.api.push({ method: r.method, path: r.path, ifMatch: r.ifMatch || null });"
        " if (window.__kh.net === 'down') return { error: 'offline' };"
        " const reply = (json, status = 200) => ({ ok: true, status, json: json == null ? '' : JSON.stringify(json) });"
        " const k = window.__kh; const p = r.path.split('?')[0];"
        " if (p === '/push/v1/about') return reply({ account: 'acct-1', api_version: 1, sync: { gateway: true, changes: false },"
        "   care_team: { enabled: true, notes: true, team: [{ name: 'Dee', role: 'clinician', areas: ['labs'] }], on: [{ name: 'Ana', role: 'care_helper' }] } });"
        " if (p === '/push/v1/api/me/notes') return reply({ enabled: true, unread: k.notes.filter((n) => !n.read_at).length, notes: k.notes });"
        r" let m = p.match(/^\/push\/v1\/api\/me\/notes\/(\d+)\/read$/);"
        " if (m) { const n = k.notes.find((x) => x.id === Number(m[1])); if (r.ifMatch !== '\"' + n.version + '\"') return reply({ detail: 'changed', current: n }, 412);"
        "   n.read_at = new Date().toISOString(); return reply(null, 204); }"
        r" m = p.match(/^\/push\/v1\/api\/me\/notes\/(\d+)$/);"
        " if (m && r.method === 'DELETE') { k.notes = k.notes.filter((x) => x.id !== Number(m[1])); return reply(null, 204); }"
        " if (p === '/push/v1/api/me/suggestions') return reply({ enabled: true, suggestions: k.sgs });"
        r" m = p.match(/^\/push\/v1\/api\/me\/suggestions\/(\d+)\/decline$/);"
        " if (m) { k.sgs = k.sgs.filter((x) => x.id !== Number(m[1])); return reply(null, 204); }"
        " return reply({ detail: 'Not Found' }, 404); };"
        "window.webkit = { messageHandlers: { safetyCopy: { postMessage: (t) => window.__kh.copies.push(String(t)) },"
        " phone: { postMessage: (m) => window.__kh.phone.push(String(m)) },"
        " bridge: { postMessage: async (r) => r.kind === 'services' ? { ok: true, off: false, usda: false, scan: false }"
        " : r.kind === 'serverInfo' ? (window.__kh.paired ? { ok: true, paired: true, server: 'food.example.org' } : { ok: true, paired: false })"
        " : r.kind === 'serverSyncCheck' ? { ok: true, status: 200, json: '{\"ok\": true}' }"
        " : r.kind === 'serverApi' ? (window.__kh.paired ? window.__kh.gateway(r) : { error: 'not_paired' })"
        " : r.kind === 'aiStatus' ? { ok: true, available: false, reason: 'not_eligible' }"
        " : { error: 'off_off', message: 'off' } } } };")


def care_walk(browser, base: str) -> None:
    """The owner, 2026-11-26: the Care team's notes and suggestions on the phone paired with a server; the Today card, the notes
    (plain text, marked read with the version shown, deleted), Settings → Care team read-only, No thanks, offline said plainly, and
    no Care team at all with no server."""
    tag = "care"
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, color_scheme="light")
    ctx.add_init_script(CARE)
    page = ctx.new_page()
    errors: list[str] = []
    others: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: others.append(r.url) if not r.url.startswith(base) else None)
    page.goto(f"{base}/index.html#today")
    page.wait_for_selector("#view-today:not([hidden])", timeout=30000)
    page.wait_for_timeout(800)
    page.evaluate("KH.request('PUT', '/api/device/setup', { done: true }).then(() => KH.mock.local.flush())")
    page.wait_for_timeout(300)
    page.reload()
    page.wait_for_selector("#today-notes:not([hidden])", timeout=30000)
    card = page.locator("#today-notes").inner_text()
    check(f"[{tag}] Today shows the new note from Dee", "1 new note from Dee" in card, card)
    page.click("#today-notes-read")
    page.wait_for_selector("#notes-list .note-card", timeout=10000)
    body = page.locator("#notes-list .note-body").first
    check(f"[{tag}] the note is plain text", body.inner_text() == "Bring your lab results to the visit. <b>not bold</b>"
          and body.locator("b").count() == 0)
    _until(page, "window.__kh.api.some((r) => r.path === '/push/v1/api/me/notes/41/read')")
    read = [r for r in page.evaluate("window.__kh.api") if r["path"] == "/push/v1/api/me/notes/41/read"]
    check(f"[{tag}] showing it marks it read with the version shown", read and read[0]["ifMatch"] == '"2"', json.dumps(read))
    page.get_by_role("button", name="Delete the note from Dee").click()
    page.get_by_role("button", name="Delete", exact=True).last.click()
    _until(page, "document.querySelector('#notes-list').textContent.includes('No notes from your Care team.')")
    check(f"[{tag}] Delete removes it on the server", page.evaluate("window.__kh.notes.length") == 0)
    stored = page.evaluate("KH.mock.local.flush().then(() => JSON.stringify(KH.mock.instance._care()) + window.__kh.copies.join(''))")
    check(f"[{tag}] no note text kept on the phone", "lab results to the visit" not in stored)
    page.goto(f"{base}/index.html#settings")
    page.wait_for_selector("#set-care:not([hidden]) #set-care-device-change", timeout=30000)
    care = page.locator("#set-care").inner_text()
    check(f"[{tag}] Settings → Care team lists who is on it", "Dee, Clinician: lab results" in care and "Ana, Care helper" in care, care[:300])
    check(f"[{tag}] and says where to change it", "in your server's web app" in care)
    check(f"[{tag}] read-only: no invite, role or remove", page.locator("#set-care button").all_inner_texts() == ["Notes from your Care team"],
          json.dumps(page.locator("#set-care button").all_inner_texts()))
    check(f"[{tag}] Settings lists Care team", page.locator("#settings-nav").get_by_role("button", name="Care team").count() == 1)
    page.goto(f"{base}/index.html#plan")
    page.wait_for_selector("#plan-suggestions:not([hidden]) .care-suggestion", timeout=30000)
    plan = page.locator("#plan-suggestions").inner_text()
    check(f"[{tag}] Plan shows Jo's suggestion", "jo suggests dinner" in plan.lower(), plan[:200])
    page.get_by_role("button", name="No thanks").click()
    _until(page, "window.__kh.sgs.length === 0")
    check(f"[{tag}] No thanks goes to the server", page.evaluate("window.__kh.sgs.length") == 0)
    page.evaluate("window.__kh.net = 'down'")
    page.evaluate("KH.notes.openOwn('today')")
    page.wait_for_selector("#notes-list .form-error", timeout=10000)
    offline = page.locator("#notes-list").inner_text()
    check(f"[{tag}] offline: the notes say the server cannot be reached", "cannot be reached right now" in offline, offline)
    over = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    check(f"[{tag}] no sideways scroll", not over)
    page.evaluate("sessionStorage.setItem('khPaired', 'no')")
    page.goto(f"{base}/index.html#settings")
    page.reload()
    page.wait_for_selector("#view-settings:not([hidden])", timeout=30000)
    page.wait_for_timeout(800)
    check(f"[{tag}] no server: no Care team in Settings", page.locator("#set-care").is_hidden()
          and page.locator("#settings-nav").get_by_role("button", name="Care team").count() == 0)
    check(f"[{tag}] no request to another host", not others, "; ".join(others[:3]))
    check(f"[{tag}] no console or page error", not errors, "; ".join(errors[:3]))
    ctx.close()


# A recipe page read on this iPhone with no server (owner, 2026-11-26; design note 30 §3). The stand-in app says it reads pages
# (services.recipePage) and answers fetchRecipePage with a page whose JSON-LD holds the recipe, beside a script and an onerror that
# must never run.
RECIPE_PAGE = ("<!DOCTYPE html><html><head><title>Banana rice</title><script>window.pageScriptRan = true;</script>"
               "<script type=\"application/ld+json\">{\"@context\": \"https://schema.org\", \"@type\": \"Recipe\", \"name\": \"Banana rice\","
               " \"recipeYield\": \"2\", \"recipeIngredient\": [\"1 medium banana\", \"2 cups cooked white rice\"],"
               " \"recipeInstructions\": [{\"@type\": \"HowToStep\", \"text\": \"Cook the rice.\"}]}</script></head>"
               "<body><img src=\"x\" onerror=\"window.pageScriptRan = true\"><h1>Banana rice</h1></body></html>")
RECIPE_STUB = ("window.__kh = { copies: [], phone: [], asked: [] };"
               f"window.__kh.page = {json.dumps(RECIPE_PAGE)};"
               "window.webkit = { messageHandlers: { safetyCopy: { postMessage: (t) => window.__kh.copies.push(String(t)) },"
               " phone: { postMessage: (m) => window.__kh.phone.push(String(m)) },"
               " bridge: { postMessage: async (r) => { window.__kh.asked.push(JSON.parse(JSON.stringify(r)));"
               " return r.kind === 'services' ? { ok: true, off: false, usda: false, scan: false, recipePage: true }"
               " : r.kind === 'serverInfo' ? { ok: true, paired: false }"
               " : r.kind === 'fetchRecipePage' ? { ok: true, html: window.__kh.page }"
               " : r.kind === 'aiStatus' ? { ok: true, available: false, reason: 'not_eligible' }"
               " : { error: 'off_off', message: 'off' }; } } } };")


def recipe_walk(browser, base: str) -> None:
    """Import a recipe from a web page on the iPhone with no server: the sheet says the phone reads the page and only the link goes
    out; the app is asked for that link only; the lines are matched with the phone's foods; the review says where it was read; the
    page's own scripts never run and nothing of it enters the document; the recipe saves."""
    tag = "recipe page"
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, color_scheme="light")
    ctx.add_init_script(RECIPE_STUB)
    page = ctx.new_page()
    errors: list[str] = []
    others: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: others.append(r.url) if not r.url.startswith(base) else None)
    page.goto(f"{base}/index.html#plan")
    page.wait_for_selector("#view-plan:not([hidden])", timeout=30000)
    page.wait_for_timeout(800)
    page.evaluate("KH.request('PUT', '/api/device/setup', { done: true }).then(() => KH.mock.local.flush())")
    page.reload()
    page.wait_for_selector("#view-plan:not([hidden])", timeout=30000)
    page.evaluate("KH.recipeImportView.open({})")
    page.wait_for_selector("#ri-url", state="visible", timeout=10000)
    hint = page.locator("#ri-url-hint").inner_text()
    check(f"[{tag}] the sheet says this iPhone reads the page and only the link goes out",
          "This iPhone opens the page" in hint and "Only the link goes to that site." in hint, hint)
    check(f"[{tag}] pasting says nothing leaves this iPhone", "Nothing leaves this iPhone." in page.locator("#ri-text-hint").inner_text())
    page.fill("#ri-url", "https://recipes.example.com/banana-rice")
    page.click("#ri-read-page")
    page.wait_for_selector("#ri-lines .ri-line", timeout=15000)
    asked = [r for r in page.evaluate("window.__kh.asked") if r["kind"] == "fetchRecipePage"]
    check(f"[{tag}] the app is asked for the link only", asked == [{"kind": "fetchRecipePage", "url": "https://recipes.example.com/banana-rice"}],
          json.dumps(asked))
    check(f"[{tag}] no server is asked", not any(r["kind"] == "serverApi" for r in page.evaluate("window.__kh.asked")))
    check(f"[{tag}] two ingredient lines", page.locator("#ri-lines .ri-line").count() == 2)
    check(f"[{tag}] the name is the page's", page.input_value("#ri-review-name") == "Banana rice")
    read_on = page.locator("#ri-read-on").inner_text() if page.locator("#ri-read-on").count() else ""
    check(f"[{tag}] the review says it was read on this iPhone", "Read on this iPhone." in read_on, read_on)
    check(f"[{tag}] the page's scripts never ran", page.evaluate("window.pageScriptRan") is None)
    check(f"[{tag}] nothing of the page entered the document",
          page.evaluate("document.querySelectorAll('script[type=\"application/ld+json\"], img[onerror]').length") == 0)
    for i in range(2):
        page.check(f"#ri-ok-{i}")
    page.wait_for_function("!document.querySelector('#recipe-import-go').disabled", timeout=5000)
    page.click("#recipe-import-go")
    page.wait_for_selector("#sheet-recipe-import", state="hidden", timeout=10000)
    meals = page.evaluate("KH.request('GET', '/api/meals')")
    saved = [m for m in (meals if isinstance(meals, list) else meals.get("meals", meals.get("items", []))) if m.get("name") == "Banana rice"]
    check(f"[{tag}] the recipe is saved with the page's link",
          len(saved) == 1 and saved[0].get("source_url") == "https://recipes.example.com/banana-rice", json.dumps(saved)[:200])
    over = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    check(f"[{tag}] no sideways scroll", not over)
    check(f"[{tag}] no request to another host", not others, "; ".join(others[:3]))
    check(f"[{tag}] no console or page error", not errors, "; ".join(errors[:3]))
    ctx.close()


# The owner, 2026-11-26: Withings on the iPhone with no server. A stand-in for the app: the person's own Withings developer app is
# saved; Connect signs in (deviceConnect) and the fetch answers one weight and one blood pressure reading from yesterday morning.
DEVICES_STUB = ("window.__kh = { asked: [], copies: [], phone: [] };"
                "const t = new Date(); t.setDate(t.getDate() - 1); t.setHours(7, 15, 0, 0); const at = Math.floor(t.getTime() / 1000);"
                "window.__kh.answer = { ok: true, now: Math.floor(Date.now() / 1000), json: JSON.stringify({ pages: [{ updatetime: at, more: false,"
                " timezone: Intl.DateTimeFormat().resolvedOptions().timeZone, measuregrps: ["
                " { grpid: 11, attrib: 0, category: 1, date: at, measures: [{ type: 1, value: 7512, unit: -2 }] },"
                " { grpid: 12, attrib: 0, category: 1, date: at + 300, measures: [{ type: 10, value: 128, unit: 0 }, { type: 9, value: 79, unit: 0 },"
                " { type: 11, value: 64, unit: 0 }] }] }] }) };"
                "window.webkit = { messageHandlers: { safetyCopy: { postMessage: (x) => window.__kh.copies.push(String(x)) },"
                " phone: { postMessage: (m) => window.__kh.phone.push(String(m)) },"
                " bridge: { postMessage: async (r) => { window.__kh.asked.push(r);"
                " if (r.kind === 'services') return { ok: true, off: false, usda: false, scan: false };"
                " if (r.kind === 'serverInfo') return { ok: true, paired: false };"
                " if (r.kind === 'deviceStatus') return { ok: true, relay: 'https://example.github.io/kidney-health/oauth/',"
                "   providers: { withings: { app: true, connected: false }, whoop: { app: false, connected: false } } };"
                " if (r.kind === 'deviceConnect') return { ok: true };"
                " if (r.kind === 'deviceFetch') return window.__kh.answer;"
                " if (r.kind === 'aiStatus') return { ok: true, available: false, reason: 'not_eligible' };"
                " return { error: 'off_off', message: 'off' }; } } } };")


def devices_walk(browser, base: str) -> None:
    """Settings → Connected devices on the iPhone with no server: shown in the menu; Whoop says where to add the developer app; Connect
    Withings asks first, signs in through the app, and adds the weight and the reading marked "from Withings", on this iPhone; the
    page never asks for a secret or a token."""
    tag = "devices"
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, color_scheme="light")
    ctx.add_init_script(DEVICES_STUB)
    page = ctx.new_page()
    errors: list[str] = []
    others: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: others.append(r.url) if not r.url.startswith(base) else None)
    page.goto(f"{base}/index.html#today")
    page.wait_for_selector("#view-today:not([hidden])", timeout=30000)
    page.wait_for_timeout(800)
    page.evaluate("KH.request('PUT', '/api/device/setup', { done: true }).then(() => KH.mock.local.flush())")
    page.goto(f"{base}/index.html#settings")
    page.reload()
    page.wait_for_selector("#set-devices-withings-connect", state="visible", timeout=30000)
    check(f"[{tag}] Settings lists Connected devices", page.locator("#settings-nav").get_by_role("button", name="Connected devices").count() == 1)
    whoop = page.locator("#set-devices-whoop-off").inner_text()
    check(f"[{tag}] Whoop says where to add the developer app", "Keys and services" in whoop, whoop)
    page.click("#set-devices-withings-connect")
    consent = page.locator("#set-devices-withings .device-consent").inner_text()
    check(f"[{tag}] the box says this iPhone fetches with your own developer app",
          "This iPhone then fetches" in consent and "with your own developer app" in consent, consent[:300])
    page.click("#set-devices-withings-go")
    page.wait_for_selector("#set-devices-withings-status", timeout=15000)
    status = page.locator("#set-devices-withings-status").inner_text()
    check(f"[{tag}] connected on this iPhone, one weight and one reading", "On this iPhone." in status and "1 weight and 1 blood pressure reading" in status,
          status)
    rows = page.evaluate("KH.request('GET', '/api/body/weights?start=' + KH.util.addDays(KH.util.todayStr(), -3) + '&end=' + KH.util.todayStr())")
    weights = rows.get("weights", []) if isinstance(rows, dict) else []
    check(f"[{tag}] the weight is from Withings", [(w["kg"], w["source"]) for w in weights] == [(75.12, "withings")], json.dumps(weights)[:200])
    kinds = [r["kind"] for r in page.evaluate("window.__kh.asked")]
    check(f"[{tag}] the app was asked to sign in and fetch", "deviceConnect" in kinds and "deviceFetch" in kinds, ",".join(kinds))
    asked = json.dumps(page.evaluate("window.__kh.asked"))
    check(f"[{tag}] no secret or token is asked for", "secret" not in asked and "token" not in asked, asked[:200])
    over = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    check(f"[{tag}] no sideways scroll", not over)
    check(f"[{tag}] no request to another host", not others, "; ".join(others[:3]))
    check(f"[{tag}] no console or page error", not errors, "; ".join(errors[:3]))
    ctx.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    out = khserver.free_dir(args.out)
    site = out / "site"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_preview.py"), "--device", str(site)], check=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=khserver.chromium_executable(), args=["--no-sandbox"])
            try:
                for width, height, scheme in ((375, 812, "light"), (1280, 800, "dark")):
                    walk(browser, base, width, height, scheme)
                both_ways_walk(browser, base)
                sync_walk(browser, base)
                ask_walk(browser, base)
                own_key_walk(browser, base)
                phone_ai_walk(browser, base)
                phone_ai_order_walk(browser, base)
                reminders_walk(browser, base)
                care_walk(browser, base)
                recipe_walk(browser, base)
                devices_walk(browser, base)
            finally:
                browser.close()
    finally:
        server.shutdown()
    failed = any(not r["ok"] for r in RESULTS)
    (out / "report.json").write_text(json.dumps({"results": RESULTS, "failed": failed}, indent=2), encoding="utf-8")
    print(f"{sum(r['ok'] for r in RESULTS)} passed, {sum(not r['ok'] for r in RESULTS)} failed; report {out / 'report.json'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
