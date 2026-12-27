#!/usr/bin/env python3
"""Shared households (design note 68), with a real server and Chromium: three people, the web app and the iPhone app's copy.

    python3 tools/e2e/households.py --out /tmp/kh-households

Ana (1280 px, dark) makes a household in Settings and invites Ben from the list of names. Ben (375 px) sees the invite on Add, where the
app opens, and on Today, says no, is asked again and joins. Ben renames the household and adds a location at the lake. Cal (820 px, an iPad)
joins with a code. Then the iPhone app's copy, paired as Ben through a stand-in for the app that carries each request to the server's
gateway: Ben says "I am at Lake" once, on the pantry page, and from then on the pantry opens at the location the phone is at. Looking into the other
one's pantry moves nobody: what is cooked still comes out of the pantry where the phone is. On the web the main location opens. Cal, back in a household of their own, gets an invite on the phone and accepts it there. The admin takes
someone out. Every screen is saved at 375, 820 and 1280 px. No console error, page error, dialog or sideways scroll.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

import httpx2
import khserver
from khserver import REPO, Api, Server, first_admin, invite_user
from playwright.sync_api import sync_playwright

RESULTS: list[tuple[str, bool, str]] = []
SIZES = ((375, 812), (820, 1180), (1280, 850))
HOME, LAKE = (45.523, -122.676), (44.425, -121.730)

# The version that started it, for an app with a server that shares no households.
ABOUT_OLD = json.dumps({"account": "a1", "api_version": 1, "sync": {"changes": False}, "services": {"pantry": True}})

# The iPhone app's side of the bridge: the server's gateway through window.khGateway, and where the phone is from window.__at.
BRIDGE = """
window.__at = %s; window.__asked = []; window.__paired = true; window.__opened = [];
window.webkit = { messageHandlers: { safetyCopy: { postMessage: () => {} }, phone: { postMessage: (m) => { window.__opened.push(m); } },
  bridge: { postMessage: async (r) => {
    if (r.kind === 'services') return { ok: true, off: false, usda: false, scan: false, device: 'iPhone' };
    if (r.kind === 'serverInfo') return { ok: true, paired: window.__paired, server: 'food.example.org' };
    if (r.kind === 'serverSyncCheck') return { ok: true, status: 200, json: '{"ok": true}' };
    if (r.kind === 'serverApi') return window.khGateway(r);
    if (r.kind === 'reminders') return { ok: true, permission: r.action === 'allow' ? 'allowed' : 'not_asked', pending: 0 };
    if (r.kind === 'homePlace') { window.__asked.push(r.action);
      return r.action === 'here' ? { ok: true, lat: window.__at[0], lon: window.__at[1], accuracy: 65 } : { ok: true, permission: 'allowed' }; }
    return { error: 'off_off', message: 'off' }; } } } };
"""


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'} {name}{'' if ok or not detail else f': {detail[:400]}'}", flush=True)


def listen(page: Any) -> list[str]:
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    page.on("dialog", lambda d: (errors.append(f"dialog: {d.message}"), d.dismiss()))
    return errors


def context(browser: Any, server: Server, who: Api, size: tuple[int, int], theme: str) -> tuple[Any, list[str]]:
    ctx = browser.new_context(base_url=server.base, viewport={"width": size[0], "height": size[1]}, color_scheme=theme, service_workers="block")
    ctx.add_cookies([{"name": k, "value": v, "url": server.base} for k, v in who.cookies().items()])
    ctx.set_default_timeout(15000)
    page = ctx.new_page()
    return page, listen(page)


def text(page: Any, sel: str) -> str:
    return page.eval_on_selector(sel, "el => el.innerText") if page.query_selector(sel) else ""


def shots(page: Any, out: Path, name: str, sel: str) -> None:
    """The screen at each size, and that nothing scrolls sideways or sticks out of its card."""
    keep = page.viewport_size
    for width, height in SIZES:
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(150)
        page.locator(sel).first.evaluate("el => el.scrollIntoView({ block: 'start' })")
        page.evaluate("window.scrollBy(0, -80)")
        page.wait_for_timeout(100)
        page.screenshot(path=str(out / f"{name}-{width}.png"))
        check(f"[{name} {width}] no sideways scroll", page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
        cut = page.locator(sel).first.evaluate(
            "el => { const b = el.getBoundingClientRect(); return [...el.querySelectorAll('button, input:not([type=checkbox]), select, p, li')]"
            ".filter((x) => x.offsetParent && (x.getBoundingClientRect().right > b.right + 1 || x.getBoundingClientRect().left < b.left - 1))"
            ".map((x) => x.id || x.textContent.slice(0, 40)); }")
        check(f"[{name} {width}] nothing sticks out", not cut, str(cut))
    page.set_viewport_size(keep)


def household(page: Any) -> None:
    page.goto("/#settings")
    page.reload()
    page.wait_for_selector("#set-household-body p", timeout=30000)
    page.wait_for_timeout(300)


def web(browser: Any, server: Server, people: dict[str, Api], out: Path) -> dict[str, list[str]]:
    ana, a_err = context(browser, server, people["ana"], SIZES[2], "dark")
    ben, b_err = context(browser, server, people["ben"], SIZES[0], "light")
    cal, c_err = context(browser, server, people["cal"], SIZES[1], "light")
    household(ana)
    shots(ana, out, "none-yet", "#set-household")
    told = text(ana, "#set-house-how")
    check("[ana] Settings says how to join before any invite, with your own name", "taps Invite next to your name, ana" in told, told)
    ana.click("#set-house-look")
    ana.wait_for_selector("text=No invite yet", timeout=20000)
    ana.get_by_role("button", name="Household: join or invite").click()
    check("[ana] the menu at the top of Settings leads there", True)
    ben.goto("/#settings")
    chip = ben.get_by_role("button", name="Household: join or invite")
    ben.wait_for_selector("#set-house-look", timeout=20000)
    ben.wait_for_timeout(500)  # the menu is drawn again as each part arrives
    box = chip.bounding_box()
    check("[ben] on a phone that button shows without a swipe", bool(box) and box["x"] >= 0 and box["x"] + box["width"] <= 375, str(box))
    ana.fill("#set-house-name", "Home")
    ana.click("#set-house-make")
    ana.wait_for_selector("#set-house-people-list li", timeout=20000)
    names = text(ana, "#set-house-people-list")
    check("[ana] everyone on the server is one tap away", "ben" in names.lower() and "cal" in names.lower(), names)
    ana.get_by_role("button", name="Invite ben", exact=False).first.click()
    ana.wait_for_selector("#set-house-people-list:has-text('Waiting until')", timeout=20000)
    shots(ana, out, "made", "#set-household")

    ben.goto("/#add")
    ben.wait_for_selector("#add-house-invites:not([hidden])", timeout=30000)
    check("[ben] Add says who invited them", "ana invited you to a household" in text(ben, "#add-house-invites").lower(), text(ben, "#add-house-invites"))
    shots(ben, out, "invite-add", "#add-house-invites")
    ben.click("#add-house-invites button")
    ben.wait_for_selector("#today-house-invites .house-invite", timeout=20000)
    shots(ben, out, "invite-today", "#today-house-invites")
    ben.locator("#today-house-invites").get_by_role("button", name="No thanks").click()
    ben.wait_for_selector("#today-house-invites", state="hidden", timeout=20000)
    household(ana)
    check("[ana] sees that Ben said no", "Said no" in text(ana, "#set-house-people-list"), text(ana, "#set-house-people-list"))
    ana.get_by_role("button", name="Invite ben again", exact=False).first.click()
    ana.wait_for_selector("#set-house-people-list:has-text('Waiting until')", timeout=20000)
    household(ben)
    check("[ben] the invite is in Settings too", ben.is_visible("#set-household .house-invite"))
    ben.locator("#set-household .house-invite").get_by_role("button", name="Join").click()
    ben.wait_for_selector("#set-house-people", timeout=20000)
    check("[ben] is in it", "ben (you)" in text(ben, "#set-house-people").lower(), text(ben, "#set-house-people"))
    ben.fill("#set-house-rename", "Our place")
    ben.click("#set-house-rename-save")
    ben.wait_for_selector("#set-house-status:has-text('Our place')", timeout=20000)
    check("[ben] someone who joined can rename it", True)

    household(ana)
    ana.click("#set-house-codes-box summary")
    ana.click("#set-house-code-make")
    ana.wait_for_selector("#set-house-code-value", timeout=20000)
    code = text(ana, "#set-house-code-value")
    household(cal)
    cal.fill("#set-house-code", code)
    cal.click("#set-house-join")
    cal.wait_for_selector("#set-house-people", timeout=20000)
    check("[cal] joined with a code", len(people["ana"].json("GET", "/api/household")["household"]["members"]) == 3)

    people["ben"].json("POST", "/api/household/homes", {"name": "Lake"})
    homes = {h["name"]: h["id"] for h in people["ben"].json("GET", "/api/household/homes")["homes"]}
    for name, home in (("Rice", "Home"), ("Firewood snacks", "Lake")):
        people["ana"].json("POST", "/api/pantry", {"name": name, "home_id": homes[home]})
    household(ben)
    shots(ben, out, "homes", "#set-house-homes")
    shots(ben, out, "leave", "#set-household")
    ben.goto("/#kitchen/pantry")
    ben.wait_for_selector("#view-kitchen:not([hidden])", timeout=20000)
    ben.wait_for_selector("text=Rice", timeout=20000)
    shots(ben, out, "pantry", "#view-kitchen")
    view = ben.locator("#view-kitchen")
    check("[ben] the web opens at the main location", "Firewood" not in text(ben, "#view-kitchen"))
    view.get_by_role("button", name="Lake", exact=True).click()
    ben.wait_for_selector("#view-kitchen >> text=Firewood snacks", timeout=20000)
    check("[ben] and one tap looks into the other one's pantry", "looking into the pantry at Lake" in text(ben, "#kp-homes"), text(ben, "#kp-homes"))
    shots(ben, out, "pantry-looking", "#view-kitchen")
    ben.click("#kp-back")
    ben.wait_for_selector("#view-kitchen >> text=Rice", timeout=20000)
    ben.goto("/#settings")
    ben.wait_for_selector("#set-house-homes button", timeout=20000)
    said = text(ben, "#set-house-homes")
    check("[ben] Settings has locations and no schedule", "locations" in said.lower() and ben.locator("#set-house-homes input[type=date]").count() == 0, said)
    cooking(ben, people, homes, out)
    ben.goto("/#kitchen/pantry")
    ben.wait_for_selector("#view-kitchen >> text=Rice", timeout=20000)
    ben.locator("#view-kitchen").get_by_role("button", name="Invite someone").click()
    ben.wait_for_selector("#set-house-invite-h", timeout=20000)
    ben.wait_for_timeout(800)
    top = ben.eval_on_selector("#set-house-invite-h", "el => el.getBoundingClientRect().top")
    check("[ben] Invite someone in the pantry lands on the list", 0 <= top < 500, str(top))
    return {"ana": a_err, "ben": b_err, "cal": c_err}


def cooking(ben: Any, people: dict[str, Api], homes: dict[str, int], out: Path) -> None:
    """The same food in both pantries: the household's plan takes it from the one that is picked, which starts at the main one."""
    api = people["ben"]
    oats = api.json("POST", "/api/foods", {"name": "Lake oats", "category": "Grains & Breads", "serving_desc": "1 bowl", "serving_g": 100, "nutrients": {"calories_kcal": 380}})["id"]
    for home in homes.values():
        api.json("POST", "/api/pantry", {"name": "Lake oats", "food_id": oats, "open_g": 1000, "home_id": home})
    today = ben.evaluate("KH.util.todayStr()")
    for meal in ("breakfast", "dinner"):
        api.json("POST", "/api/household/plan", {"date": today, "meal": meal, "food_id": oats, "servings": 1})
    left = lambda: {i["home"]: i["on_hand_g"] for i in api.json("GET", "/api/pantry")["items"] if i["name"] == "Lake oats"}  # noqa: E731
    ben.goto("/#plan")
    ben.wait_for_selector("#house-at", timeout=20000)
    shots(ben, out, "plan", "#plan-house")
    ben.get_by_role("button", name="Mark cooked", exact=False).first.click()
    ben.wait_for_selector("text=came out of the pantry at Home", timeout=20000)
    check("[ben] cooked takes it from the main location", left() == {"Home": 900.0, "Lake": 1000.0}, str(left()))
    ben.select_option("#house-at", label="Lake")
    ben.get_by_role("button", name="Mark cooked", exact=False).first.click()
    ben.wait_for_selector("text=came out of the pantry at Lake", timeout=20000)
    check("[ben] or from the one picked", left() == {"Home": 900.0, "Lake": 900.0}, str(left()))
    # A meal for the lake can be planned from home: the menu by either pantry.
    api.json("POST", "/api/meals", {"name": "Oat bowl", "items": [{"food_id": oats, "servings": 1}]})
    gone = next(i for i in api.json("GET", "/api/pantry", params={"home_id": homes["Lake"]})["items"] if i["name"] == "Lake oats")
    api.json("PUT", f"/api/pantry/{gone['id']}", {"name": "Lake oats", "food_id": oats, "open_g": 0})
    ben.reload()
    ben.wait_for_selector("#house-at", timeout=20000)
    ben.click("#house-add")
    ben.wait_for_selector("#house-dishes:has-text('Ready to make')", timeout=20000)
    ben.select_option("#house-menu-at", label="Lake")
    ben.wait_for_selector("#house-dishes:has-text('Need to shop')", timeout=20000)
    check("[ben] the menu can go by the lake's pantry", True)
    ben.screenshot(path=str(out / "plan-menu-375.png"))
    ben.keyboard.press("Escape")
    # Logging a food says whose pantry too.
    ben.evaluate("(id) => KH.request('GET', '/api/foods/' + id).then((f) => KH.views.add.openEntrySheet('add', { food: f, trigger: document.body }))", oats)
    ben.wait_for_selector("#entry-take-row:not([hidden])", timeout=20000)
    check("[ben] logging says which pantry", "pantry at Home" in text(ben, "#entry-take-text"), text(ben, "#entry-take-text"))
    ben.screenshot(path=str(out / "entry-take-375.png"))
    ben.keyboard.press("Escape")


def device_page(browser: Any, server: Server, base: str, token: str, at: tuple[float, float]) -> tuple[Any, list[str], list[str]]:
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, color_scheme="light")
    sent: list[str] = []

    def gateway(r: dict[str, Any]) -> dict[str, Any]:
        sent.append(f"{r['method']} {r['path']} {r.get('body') or ''}")
        headers = {"Authorization": f"Bearer {token}", **({"Content-Type": "application/json"} if r.get("body") else {})}
        a = httpx2.request(r["method"], server.base + r["path"], content=r.get("body"), headers=headers, timeout=30)
        return {"ok": True, "status": a.status_code, "json": a.text}

    ctx.set_default_timeout(15000)
    ctx.expose_function("khGateway", gateway)
    ctx.add_init_script(BRIDGE % json.dumps(at))
    page = ctx.new_page()
    errors = listen(page)
    page.goto(f"{base}/index.html#today")
    page.wait_for_selector("#sheet-welcome[open]", timeout=30000)  # the first-start setup, skipped to its end
    page.evaluate("KH.request('PUT', '/api/device/setup', { done: true }).then(() => document.getElementById('sheet-welcome').close())")
    page.wait_for_selector("#sheet-welcome[open]", state="hidden")
    return page, errors, sent


def not_connected(browser: Any, server: Server, base: str, token: str, out: Path) -> dict[str, list[str]]:
    """The iPhone app with no server, then with a server that is too old, then with this one: Household never just goes missing."""
    page, errors, _ = device_page(browser, server, base, token, HOME)
    old = json.dumps({"ok": True, "status": 200, "json": ABOUT_OLD})
    page.evaluate("""(old) => { const b = window.webkit.messageHandlers.bridge; const real = b.postMessage; window.__old = false;
        b.postMessage = async (r) => (window.__old && r.kind === 'serverApi' ? (r.path === '/push/v1/about' ? JSON.parse(old) : { ok: true, status: 404, json: '{}' }) : real(r));
        window.__paired = false; window.KH.mock.serverApi.forget(); window.KH.router.show('settings'); }""", old)
    page.wait_for_selector("#set-house-connect", timeout=20000)
    shots(page, out, "phone-no-server", "#set-household")
    page.evaluate("() => { window.__old = true; window.__paired = true; }")
    page.click("#set-house-connect")
    check("[phone] Connect to your server opens the app's own screen", page.evaluate("window.__opened.includes('settings')"))
    page.wait_for_selector("#set-house-missing:has-text('version 0.53')", timeout=20000)  # by itself, once the app is connected
    shots(page, out, "phone-old-server", "#set-household")
    page.evaluate("() => { window.__old = false; }")
    page.click("#set-house-again")
    page.wait_for_selector("#set-house-look", timeout=20000)
    shots(page, out, "phone-none-yet", "#set-household")
    check("[phone] a server that has households: how to join and start one", page.is_visible("#set-house-make"))
    pantry(page)
    page.get_by_role("button", name="Join or start a household").click()
    page.wait_for_function("() => { const t = document.getElementById('set-household-h').getBoundingClientRect().top; return t >= 0 && t < 500; }")
    check("[phone] the pantry leads there too", True)
    return {"phone dee": errors}


def pantry(page: Any) -> None:
    page.evaluate("() => { window.KH.router.show('kitchen'); window.KH.views.kitchen.go('pantry'); }")


def phone(browser: Any, server: Server, people: dict[str, Api], base: str, tokens: dict[str, str], out: Path) -> dict[str, list[str]]:
    page, errors, sent = device_page(browser, server, base, tokens["ben"], LAKE)
    page.evaluate("window.KH.router.show('settings')")
    page.wait_for_selector("#set-house-homes button", timeout=30000)
    page.wait_for_timeout(500)
    shots(page, out, "phone-homes", "#set-house-homes")
    before = len(sent)
    pantry(page)
    page.wait_for_selector("#kp-by-place", timeout=20000)
    shots(page, out, "phone-pantry-offer", "#view-kitchen")
    page.click("#kp-by-place")
    page.wait_for_selector("#kp-homes >> text=Are you at one of these now?", timeout=20000)
    shots(page, out, "phone-pantry-which", "#view-kitchen")
    check("[phone] turning it on sends nothing", not [s for s in sent[before:] if "lat" in s])
    page.get_by_role("button", name="I am at Lake", exact=True).click()
    page.wait_for_selector("#view-kitchen >> text=Lake (you are here)", timeout=20000)
    homes = {h["name"]: h for h in people["ana"].json("GET", "/api/household/homes")["homes"]}
    check("[phone] the lake's place is saved for the household", (homes["Lake"]["lat"], homes["Lake"]["lon"]) == LAKE, str(homes["Lake"]))
    people["ben"].json("PUT", f"/api/household/homes/{homes['Home']['id']}/place", {"lat": HOME[0], "lon": HOME[1]})
    before = len(sent)
    pantry(page)
    page.wait_for_selector("#view-kitchen:not([hidden]) >> text=Firewood snacks", timeout=20000)  # saving the place turned it on
    check("[phone] at the lake: the lake's pantry", "Rice" not in text(page, "#view-kitchen"), text(page, "#view-kitchen")[:300])
    shots(page, out, "phone-pantry-lake", "#view-kitchen")
    page.locator("#view-kitchen").get_by_role("button", name="Home", exact=True).first.click()
    page.wait_for_selector("#view-kitchen >> text=Rice", timeout=20000)
    check("[phone] the other location is one tap away, and the page says you are only looking", "looking into the pantry at Home" in text(page, "#kp-homes"), text(page, "#kp-homes"))
    shots(page, out, "phone-pantry-looking", "#view-kitchen")
    mine = page.evaluate("KH.homePlace.mine().then((m) => m.homes.find((x) => x.id === m.home).name)")
    check("[phone] looking moves nobody: food still comes out of the lake's pantry", mine == "Lake", mine)
    page.reload()
    page.evaluate("window.__at = %s" % json.dumps(HOME))
    page.wait_for_selector(".view:not([hidden])", timeout=30000)
    page.wait_for_timeout(1000)
    pantry(page)
    page.wait_for_selector("#view-kitchen:not([hidden]) >> text=Rice", timeout=20000)
    check("[phone] back home: the home's pantry", "Firewood" not in text(page, "#view-kitchen"))
    told = [s for s in sent[before:] if str(HOME[0]) in s or str(LAKE[0]) in s or "lat" in s]
    check("[phone] where the phone is never went to the server while it chose a pantry", not told, str(told))

    # Cal leaves, makes a household alone, and is invited on the phone.
    people["cal"].json("POST", "/api/household/leave")
    people["cal"].json("POST", "/api/household", {"name": "Cal's flat"})
    people["cal"].json("POST", "/api/pantry", {"name": "Oats"})
    people["ana"].json("POST", "/api/household/asks", {"username": "cal"})
    cal, c_err, _ = device_page(browser, server, base, tokens["cal"], HOME)
    cal.evaluate("window.KH.router.show('today')")
    cal.wait_for_selector("#today-house-invites .house-invite", timeout=30000)
    shots(cal, out, "phone-invite", "#today-house-invites")
    cal.locator("#today-house-invites").get_by_role("button", name="Join").click()
    cal.wait_for_timeout(300)
    shots(cal, out, "phone-invite-confirm", "#today-house-invites")
    cal.get_by_role("button", name="Leave and join").click()
    cal.wait_for_selector("#today-house-invites", state="hidden", timeout=20000)
    items = [i["name"] for i in people["ana"].json("GET", "/api/pantry")["items"]]
    check("[phone] Cal accepted on the phone and brought the pantry along", "Oats" in items
          and len(people["ana"].json("GET", "/api/household")["household"]["members"]) == 3, str(items))
    return {"phone ben": errors, "phone cal": c_err}


def admin(browser: Any, server: Server, people: dict[str, Api], out: Path) -> dict[str, list[str]]:
    """Nobody in a household can take another person out. The server's admin can."""
    page, errors = context(browser, server, people["ana"], SIZES[0], "light")
    page.goto("/#admin")
    button = page.locator("button", has_text="Take out of household")
    button.first.wait_for(state="attached")
    check("[admin] Ben and Cal can be taken out, not the admin's own row", button.count() == 2, str(button.count()))
    button.first.evaluate("el => { for (let d = el.closest('details'); d; d = d.parentElement.closest('details')) d.open = true; }")
    button.first.click()
    page.wait_for_timeout(300)
    page.screenshot(path=str(out / "admin-people-375.png"))
    page.get_by_role("button", name="Take out", exact=True).click()
    page.wait_for_selector("text=is out of the household")
    check("[admin] one is out", len(people["ana"].json("GET", "/api/household")["household"]["members"]) == 2)
    return {"admin": errors}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--port", type=int, default=8131)
    parser.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()) / "kh-households")
    args = parser.parse_args()
    out = khserver.free_dir(args.out)
    env = {"HANDBOOK_DIR": str(out / "no-handbook"), "PUBLIC_URL": f"http://127.0.0.1:{args.port}", "PUSH_ENABLED": "true", "PUSH_APP_SYNC": "true"}
    site = out / "device"
    subprocess.run([sys.executable, str(REPO / "scripts" / "build_preview.py"), "--device", str(site)], check=True, capture_output=True)

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a: object) -> None:
            pass

    static = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(site)))
    threading.Thread(target=static.serve_forever, daemon=True).start()
    with Server(args.port, out / "data", env=env) as server, sync_playwright() as pw:
        ana = first_admin(server, "ana")
        people = {"ana": ana, "ben": invite_user(server, ana, "ben"), "cal": invite_user(server, ana, "cal"), "dee": invite_user(server, ana, "dee")}
        browser = pw.chromium.launch(executable_path=khserver.chromium_executable(), args=["--no-sandbox"])
        try:
            errors = web(browser, server, people, out)
            tokens = {who: people[who].json("POST", "/api/me/tokens", {"name": "iPhone", "family": "device", "kind": "app_sync"})["token"]
                      for who in ("ben", "cal", "dee")}
            errors |= phone(browser, server, people, f"http://127.0.0.1:{static.server_address[1]}", tokens, out)
            errors |= not_connected(browser, server, f"http://127.0.0.1:{static.server_address[1]}", tokens["dee"], out)
            errors |= admin(browser, server, people, out)
            for who, found in errors.items():
                check(f"[{who}] no console error, page error or dialog", not found, "; ".join(found[:5]))
        finally:
            browser.close()
    static.shutdown()
    failed = [n for n, ok, _ in RESULTS if not ok]
    (out / "report.json").write_text(json.dumps({"passed": len(RESULTS) - len(failed), "failed": failed}, indent=1), encoding="utf-8")
    print(f"{len(RESULTS) - len(failed)} passed, {len(failed)} failed")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
