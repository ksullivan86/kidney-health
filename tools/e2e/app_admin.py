#!/usr/bin/env python3
"""Server administration from the iPhone app, and the name its setup fills in, in Chromium against a real server.

    python3 tools/e2e/app_admin.py            # the app on 8141; screenshots in <tmp>/kh-app-admin

An admin's phone shows the shield in the header and "Server administration" at the top of Settings; both ask the app for the
server's own page. A member's phone shows neither. The setup has the person's name from their account. Then the server's page as
Safari's sheet opens it: signed out at ``/#admin``, it asks for the sign-in and lands on Server administration.
Prints PASS / FAIL lines; exit status 1 on any failure.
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
from khserver import DEFAULT_PASSWORD, REPO, Server, first_admin, invite_user
from playwright.sync_api import sync_playwright

RESULTS: list[tuple[str, bool]] = []
BRIDGE = """
window.__pages = [];
window.webkit = { messageHandlers: { safetyCopy: { postMessage: () => {} }, phone: { postMessage: () => {} },
  bridge: { postMessage: async (r) => {
    if (r.kind === 'services') return { ok: true, off: false, usda: false, scan: false, device: 'iPhone' };
    if (r.kind === 'serverInfo') return { ok: true, paired: true, server: 'food.example.org' };
    if (r.kind === 'serverSyncCheck') return { ok: true, status: 200, json: '{"ok": true}' };
    if (r.kind === 'serverApi') return window.khGateway(r);
    if (r.kind === 'serverPage') { window.__pages.push(r.page); return { ok: true }; }
    if (r.kind === 'reminders') return { ok: true, permission: 'not_asked', pending: 0 };
    return { error: 'off_off', message: 'off' }; } } } };
"""


def check(name: str, ok: Any, detail: str = "") -> None:
    RESULTS.append((name, bool(ok)))
    print(f"{'PASS' if ok else 'FAIL'} {name}{'' if ok or not detail else f': {detail[:400]}'}", flush=True)


def phone(browser: Any, server: Server, base: str, token: str, out: Path, who: str, name: str, is_admin: bool) -> None:
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, device_scale_factor=2)
    ctx.set_default_timeout(15000)

    def gateway(r: dict[str, Any]) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {token}", **({"Content-Type": "application/json"} if r.get("body") else {})}
        a = httpx2.request(r["method"], server.base + r["path"], content=r.get("body"), headers=headers, timeout=30)
        return {"ok": True, "status": a.status_code, "json": a.text}

    ctx.expose_function("khGateway", gateway)
    ctx.add_init_script(BRIDGE)
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{base}/index.html#today")
    page.click("#welcome-connect")
    page.wait_for_selector("#welcome-connected-next")
    page.click("#welcome-connected-next")
    check(f"[{who}] the setup has the name", page.input_value("#welcome-name") == name, page.input_value("#welcome-name"))
    page.screenshot(path=str(out / f"{who}-setup.png"))
    page.evaluate("KH.request('PUT', '/api/device/setup', { done: true }).then(() => document.getElementById('sheet-welcome').close())")
    page.wait_for_selector("#sheet-welcome[open]", state="hidden")
    page.wait_for_timeout(1500)  # the phone's log is saved
    page.reload()  # as the app starts on another day
    page.wait_for_selector("#settings-open:visible")
    page.wait_for_timeout(1500)
    check(f"[{who}] the shield in the header is {'there' if is_admin else 'not there'}", page.is_visible("#admin-open") is is_admin)
    page.click("#settings-open")
    page.wait_for_selector("#settings-nav-server")
    page.wait_for_timeout(500)
    check(f"[{who}] and so is the button in Settings", page.is_visible("#settings-nav-admin") is is_admin)
    check(f"[{who}] no sideways scroll", page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
    page.screenshot(path=str(out / f"{who}-settings.png"))
    if is_admin:
        page.click("#admin-open")
        page.click("#settings-nav-admin")
        check(f"[{who}] both open the server's own page", page.evaluate("window.__pages.join()") == "admin,admin")
    check(f"[{who}] no page error", not errors, "; ".join(errors))
    ctx.close()


def sheet(browser: Any, server: Server, out: Path) -> None:
    page = browser.new_context(base_url=server.base, viewport={"width": 375, "height": 740}, device_scale_factor=2).new_page()
    page.goto("/#admin")
    page.fill("#login-username", "ana")
    page.fill("#login-password", DEFAULT_PASSWORD)
    page.click("#login-submit")
    page.wait_for_selector("#view-admin:not([hidden]) #admin-nav button")
    check("[sheet] signing in lands on Server administration", page.evaluate("location.hash") == "#admin")
    page.wait_for_timeout(500)
    page.screenshot(path=str(out / "server-page.png"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--port", type=int, default=8141)
    parser.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()) / "kh-app-admin")
    args = parser.parse_args()
    out = khserver.free_dir(args.out)
    env = {"HANDBOOK_DIR": str(out / "no-handbook"), "PUSH_ENABLED": "true", "PUSH_APP_SYNC": "true"}
    site = out / "device"
    subprocess.run([sys.executable, str(REPO / "scripts" / "build_preview.py"), "--device", str(site)], check=True, capture_output=True)

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a: object) -> None:
            pass

    static = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(site)))
    threading.Thread(target=static.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{static.server_address[1]}"
    with Server(args.port, out / "data", env=env) as server, sync_playwright() as pw:
        ana = first_admin(server, "ana")
        ben = invite_user(server, ana, "ben")
        ana.json("GET", "/api/profile")  # this profile was there, with no name, before the account had one
        browser = pw.chromium.launch(executable_path=khserver.chromium_executable(), args=["--no-sandbox"])
        try:
            for who, api, name, is_admin in (("ana", ana, "Ana Diaz", True), ("ben", ben, "Ben Cole", False)):
                api.json("PATCH", "/api/me", {"display_name": name})
                token = api.json("POST", "/api/me/tokens", {"name": "iPhone", "family": "device", "kind": "app_sync"})["token"]
                phone(browser, server, base, token, out, who, name, is_admin)
            sheet(browser, server, out)
        finally:
            browser.close()
    static.shutdown()
    failed = [n for n, ok in RESULTS if not ok]
    (out / "report.json").write_text(json.dumps({"passed": len(RESULTS) - len(failed), "failed": failed}, indent=1), encoding="utf-8")
    print(f"{len(RESULTS) - len(failed)} passed, {len(failed)} failed")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
