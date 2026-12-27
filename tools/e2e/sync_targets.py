#!/usr/bin/env python3
"""Daily targets saved in the web app and in the iPhone app, both left open (owner, 2026-12-26: "my daily targets isnt syncing").

    python tools/e2e/sync_targets.py --out /tmp/kh-sync-targets

Runs the real server, the web app in one browser and the iPhone app's copy of the page in another. The stand-in for the iPhone app
carries each request to the server's phone routes with a real token both ways, as the app does. Neither page is ever reloaded,
because an app and a tab stay open for days:

* targets saved on the web show in the app after a sync, on Profile and on Today;
* targets saved in the app show on the web when the tab is looked at again;
* what the person typed and has not saved is never written over, on either side, and saving it keeps the other side's changes;
* the app's "Last synced" is only said when the profile and targets came too; when they could not, it says what did not sync;
* pulling down on a main screen of the app syncs and says how it went; it does nothing inside a sheet.

Nothing leaves the machine. Prints PASS / FAIL lines and writes ``<out>/report.json``; exit status 1 on any failure.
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
from device_mode import Quiet
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(tempfile.gettempdir()) / "kidney-health-e2e" / "sync-targets"
RESULTS: list[dict[str, Any]] = []
SHOTS = OUT / "shots"
BRIDGE = ("window.webkit = { messageHandlers: { safetyCopy: { postMessage: async () => ({ ok: true }) }, phone: { postMessage: () => {} },"
          " bridge: { postMessage: async (r) => JSON.parse(await window.__carry(JSON.stringify(r))) } } };")


def check(name: str, ok: Any, detail: Any = "") -> None:
    RESULTS.append({"name": name, "ok": bool(ok), "detail": str(detail)})
    print(("PASS " if ok else "FAIL ") + name + (f" ({detail})" if detail != "" and not ok else ""), flush=True)


class Phone:
    """The iPhone app's side of the bridge, with a real token. ``broken`` answers 500 for one path; ``offline`` answers nothing."""

    def __init__(self, base: str, token: str) -> None:
        self.http = httpx2.Client(base_url=base, headers={"Authorization": f"Bearer {token}"}, trust_env=False, timeout=60)
        self.broken: str | None = None
        self.offline = False
        self.paired = True

    def answer(self, r: Any) -> dict[str, Any]:
        out = {"ok": True, "status": r.status_code, "json": r.text}
        return out | ({"retryAfter": int(r.headers["retry-after"])} if r.headers.get("retry-after") else {})

    def carry(self, text: str) -> str:
        req = json.loads(text)
        kind = req.get("kind")
        if kind == "services":
            return json.dumps({"ok": True, "off": False, "usda": False, "scan": False, "device": "iPhone"})
        if kind == "serverInfo":
            return json.dumps({"ok": True, "paired": True, "server": "food.example.org"} if self.paired else {"ok": True, "paired": False})
        if kind not in ("serverSyncCheck", "serverSync", "serverApi"):
            return json.dumps({"error": "off"})
        if not self.paired:
            return json.dumps({"error": "not_paired"})
        if self.offline:
            return json.dumps({"error": "offline"})
        if kind == "serverSyncCheck":
            return json.dumps(self.answer(self.http.get("/push/v1/sync")))
        if kind == "serverSync":
            return json.dumps(self.answer(self.http.post("/push/v1/sync", content=req["body"], headers={"Content-Type": "application/json"})))
        if self.broken and req["path"].split("?")[0] == self.broken:
            return json.dumps({"ok": True, "status": 500, "json": "{}"})
        headers = {"Content-Type": "application/json"} if req.get("body") is not None else {}
        return json.dumps(self.answer(self.http.request(req["method"], req["path"], content=req.get("body"), headers=headers)))


def potassium(page: Page) -> str:
    return page.evaluate("document.querySelector('#tg-potassium_mg').value")


def go(page: Page, view: str) -> None:
    page.evaluate("(v) => KH.router.show(v)", view)
    page.wait_for_selector(f"#view-{view}:not([hidden])")
    page.wait_for_timeout(900)


def look_again(page: Page) -> None:
    """The tab, or the app, comes back to the front."""
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(1500)


def sync_now(page: Page) -> None:
    page.evaluate("KH.mock.serverSync.sendNow()")
    page.wait_for_timeout(1200)


def save_potassium(page: Page, value: str) -> None:
    go(page, "profile")
    page.fill("#tg-potassium_mg", value)
    page.click("#btn-save-profile")
    page.wait_for_timeout(1000)


def pill(page: Page) -> dict[str, Any]:
    return page.evaluate("(() => { const p = document.querySelector('#pull-sync'); return { shown: !p.hidden, state: p.dataset.state || '', text: p.innerText }; })()")


def pull_down(page: Page, dy: int = 220, *, at: tuple[int, int] = (190, 300), dx: int = 0, let_go: bool = True) -> Any:
    """One finger down, moved and lifted, as real touch input (CDP), so the browser decides about scrolling as it does for a person."""
    cdp = page.context.new_cdp_session(page)
    x, y = at
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    for step in range(1, 11):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x + dx * step / 10, "y": y + dy * step / 10}]})
        page.wait_for_timeout(16)
    if let_go:
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    return cdp


def settled(page: Page) -> dict[str, Any]:
    for _ in range(150):  # no wait_for_function: the page's CSP refuses to evaluate text
        now = pill(page)
        if now["shown"] and now["state"] in ("ok", "bad"):
            return now
        page.wait_for_timeout(100)
    return pill(page)


def targets_walk(web: Page, app: Page, admin: khserver.Api, phone: Phone) -> None:
    def server(key: str = "potassium_mg") -> str:
        return json.dumps((admin.json("GET", "/api/profile")["targets"] or {}).get(key))

    sync_now(app)
    sync_now(app)
    save_potassium(web, "2100")
    check("the web's target is on the server", "2100" in server(), server())
    sync_now(app)
    go(app, "profile")
    check("the app shows it after a sync, without a restart", potassium(app) == "2100", potassium(app))
    save_potassium(web, "2200")
    sync_now(app)
    check("and again while Profile is open in the app", potassium(app) == "2200", potassium(app))
    go(app, "today")
    save_potassium(web, "2250")
    sync_now(app)
    check("Today in the app counts against the new target", "2,250" in app.inner_text("#view-today"))
    save_potassium(web, "2260")
    app.evaluate("(ms) => { const now = Date.now; Date.now = () => now() + ms; }", 20000)  # a little later
    go(app, "profile")
    check("opening Profile in the app reads the server, with no sync first", potassium(app) == "2260", potassium(app))
    check("and says the targets are the server's", "Same as on your server" in app.inner_text("#profile-phone-only"), app.inner_text("#profile-phone-only"))
    save_potassium(app, "2300")
    check("the app's target is on the server", "2300" in server(), server())
    look_again(web)
    check("the web shows it when the tab is looked at again", potassium(web) == "2300", potassium(web))


def typed_walk(web: Page, app: Page, admin: khserver.Api) -> None:
    """Both sides change something: nothing is written over without saying so."""
    def server(key: str) -> str:
        return json.dumps((admin.json("GET", "/api/profile")["targets"] or {}).get(key))

    go(web, "profile")
    web.fill("#tg-sodium_mg", "1900")
    save_potassium(app, "2400")
    look_again(web)
    note = web.inner_text("#profile-elsewhere")
    check("what was typed stays on the web", web.evaluate("document.querySelector('#tg-sodium_mg').value") == "1900")
    check("and a note says what changed on the phone", "changed on another device" in note and "2,400" in note, note)
    web.click("#btn-save-profile")
    web.wait_for_timeout(1000)
    check("saving keeps both changes", "2400" in server("potassium_mg") and "1900" in server("sodium_mg"), server("potassium_mg") + server("sodium_mg"))
    check("and the note goes", web.is_hidden("#profile-elsewhere") and potassium(web) == "2400", potassium(web))

    go(app, "profile")
    app.wait_for_timeout(500)
    save_potassium(web, "2500")
    app.fill("#tg-potassium_mg", "2600")
    app.click("#btn-save-profile")
    app.wait_for_timeout(1000)
    note = app.inner_text("#profile-elsewhere")
    check("the same target changed on both: the app asks before it writes over it", "2500" in server("potassium_mg") and "2,500" in note and "2,600" in note, note)
    app.screenshot(path=str(SHOTS / "app-both-changed.png"))
    app.click("#btn-save-profile")
    app.wait_for_timeout(1000)
    check("a second Save keeps what was typed", "2600" in server("potassium_mg"), server("potassium_mg"))
    save_potassium(web, "2700") if web.is_hidden("#profile-elsewhere") else None
    look_again(web)
    web.fill("#tg-potassium_mg", "2710")
    save_potassium(app, "2720")
    web.click("#btn-save-profile")
    web.wait_for_timeout(1000)
    check("the web asks too", "2720" in server("potassium_mg") and web.is_visible("#profile-elsewhere"), server("potassium_mg"))
    web.screenshot(path=str(SHOTS / "web-both-changed.png"))
    web.click("#profile-elsewhere-use")
    check("Use the saved ones takes them", potassium(web) == "2720" and web.is_hidden("#profile-unsaved"), potassium(web))


def truth_walk(app: Page, web: Page, phone: Phone) -> None:
    """Pull down to sync, and what the app says when something did not come."""
    go(app, "today")
    pull_down(app, 60)
    check("a short pull does nothing", not pill(app)["shown"], pill(app))
    finger = pull_down(app, let_go=False)
    app.wait_for_timeout(100)
    check("a long pull says when to let go", pill(app)["state"] == "ready", pill(app))
    app.screenshot(path=str(SHOTS / "app-pull-ready.png"))
    finger.send("Input.dispatchTouchEvent", {"type": "touchCancel", "touchPoints": []})
    app.wait_for_timeout(200)
    save_potassium(web, "2800")
    for view in ("today", "add", "plan", "kitchen", "trends", "profile", "settings"):
        go(app, view)
        app.evaluate("window.scrollTo(0, 0)")
        spot = app.evaluate("(() => { const b = document.querySelector('.topbar').getBoundingClientRect(); return Math.round(b.bottom + 14); })()")
        pull_down(app, at=(190, spot))
        got = settled(app)
        check(f"pulling down on {view} syncs", got["state"] == "ok" and "Synced: your log, profile and targets." in got["text"], got)
        if view == "today":
            app.screenshot(path=str(SHOTS / "app-pull-done.png"))
            check("and brings the new target", "2,800" in app.inner_text("#view-today"))
        app.evaluate("document.querySelector('#pull-sync').hidden = true; delete document.querySelector('#pull-sync').dataset.state")
    go(app, "today")
    app.evaluate("window.scrollTo(0, 400)")
    pull_down(app, 150)
    check("in the middle of the page a pull only scrolls", not pill(app)["shown"] and app.evaluate("window.scrollY") < 400, app.evaluate("window.scrollY"))
    app.evaluate("window.scrollTo(0, 0)")
    pull_down(app, 40, dx=200)
    check("a sideways slide does nothing", not pill(app)["shown"])
    app.evaluate("(() => { const d = document.createElement('dialog'); d.id = 'e2e-sheet'; d.textContent = 'A sheet'; document.body.append(d); d.showModal(); })()")
    pull_down(app)
    check("under an open sheet a pull does nothing", not pill(app)["shown"])
    app.evaluate("document.querySelector('#e2e-sheet').remove()")

    phone.broken = "/push/v1/api/profile"
    save_potassium(web, "2900")
    pull_down(app)
    got = settled(app)
    check("when the targets did not come, the pull says so", got["state"] == "bad" and "your profile and targets did not" in got["text"], got)
    app.screenshot(path=str(SHOTS / "app-pull-no-targets.png"))
    go(app, "profile")
    note = app.inner_text("#profile-phone-only")
    check("Profile says so too, with Sync now", "did not sync" in note and app.is_visible("#profile-sync-now"), note)
    app.screenshot(path=str(SHOTS / "app-profile-not-synced.png"))
    go(app, "settings")
    app.wait_for_timeout(1500)
    lines = app.evaluate("(document.querySelector('#set-server-changes') || { innerText: '' }).innerText || document.querySelector('#set-server-changes').textContent")
    check("Settings does not say everything synced", "Last synced, without the profile" in lines and "Not synced" in lines, lines)
    phone.broken = None
    go(app, "profile")
    if app.is_visible("#profile-sync-now"):
        app.click("#profile-sync-now")
        settled(app)
    app.wait_for_timeout(500)
    check("Sync now brings them", potassium(app) == "2900" and "Same as on your server" in app.inner_text("#profile-phone-only"), potassium(app))
    phone.offline = True
    go(app, "today")
    pull_down(app)
    got = settled(app)
    check("offline is said", got["state"] == "bad" and "could not be reached" in got["text"], got)
    phone.offline = False


def apart_walk(app: Page, web: Page, admin: khserver.Api, phone: Phone) -> None:
    """The app loses its pairing, the person changes a target on both sides, then pairs again: the card asks."""
    phone.paired = False
    pull_down(app)
    got = settled(app)
    check("not paired: the pull says so and offers to connect", "Not connected to a server" in got["text"] and "Connect" in got["text"], got)
    app.screenshot(path=str(SHOTS / "app-pull-not-paired.png"))
    save_potassium(app, "3100")
    save_potassium(web, "3200")
    phone.paired = True
    go(app, "today")
    pull_down(app)
    got = settled(app)
    check("paired again: both sides differ, so it asks", "differ" in got["text"] and "Choose" in got["text"], got)
    go(app, "profile")
    check("Profile offers the choice", app.is_visible("#profile-choose"), app.inner_text("#profile-phone-only"))
    app.screenshot(path=str(SHOTS / "app-profile-differ.png"))
    app.click("#profile-choose")
    app.wait_for_selector("#set-server-profile-use", state="visible")
    app.screenshot(path=str(SHOTS / "app-choose.png"))
    app.click("#set-server-profile-use")
    app.wait_for_timeout(1500)
    kept = json.dumps(admin.json("GET", "/api/profile")["targets"].get("potassium_mg"))
    check("Keep this iPhone's sends them", "3100" in kept, kept)
    go(app, "profile")
    check("and nothing is left to choose", not app.is_visible("#profile-choose"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    global SHOTS
    out = khserver.free_dir(args.out)
    SHOTS = out / "shots"
    SHOTS.mkdir(parents=True)
    site = out / "site"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_preview.py"), "--device", str(site)], check=True)
    static = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(site)))
    threading.Thread(target=static.serve_forever, daemon=True).start()
    try:
        with khserver.Server(0, out / "data", log_path=out / "server.log") as server, sync_playwright() as pw:
            admin = khserver.first_admin(server)
            admin.json("PATCH", "/api/admin/settings", {"push.enabled": True, "push.app_sync": True})
            token = admin.json("POST", "/api/me/tokens", {"name": "iPhone", "family": "device", "kind": "app_sync"})["token"]
            admin.json("PUT", "/api/profile", {"name": "Mum", "ckd_stage": "3b", "dialysis": "none", "diabetes": "none", "targets": {"potassium_mg": 2000}})
            phone = Phone(server.base, token)
            browser = pw.chromium.launch(executable_path=khserver.chromium_executable(), args=["--no-sandbox"])
            try:
                wctx = browser.new_context(viewport={"width": 1280, "height": 900})
                wctx.add_cookies([{"name": k, "value": v, "url": server.base} for k, v in admin.cookies().items()])
                actx = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
                actx.expose_function("__carry", phone.carry)
                actx.add_init_script(BRIDGE)
                errors: list[str] = []
                web, app = wctx.new_page(), actx.new_page()
                for page in (web, app):
                    page.set_default_timeout(15000)
                    page.on("pageerror", lambda e: errors.append(str(e)))
                web.goto(f"{server.base}/#today")
                app.goto(f"http://127.0.0.1:{static.server_address[1]}/index.html#today")
                for page in (web, app):
                    page.wait_for_selector("#view-today:not([hidden])")
                app.evaluate("KH.request('PUT', '/api/device/setup', { done: true }).then(() => KH.mock.local.flush())")
                app.evaluate("document.querySelectorAll('dialog[open]').forEach((d) => d.close())")
                targets_walk(web, app, admin, phone)
                typed_walk(web, app, admin)
                truth_walk(app, web, phone)
                apart_walk(app, web, admin, phone)
                check("no page error", not errors, errors)
            finally:
                browser.close()
    finally:
        static.shutdown()
    failed = any(not r["ok"] for r in RESULTS)
    (out / "report.json").write_text(json.dumps({"results": RESULTS, "failed": failed}, indent=2), encoding="utf-8")
    print(f"{sum(r['ok'] for r in RESULTS)} passed, {sum(not r['ok'] for r in RESULTS)} failed; report {out / 'report.json'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
