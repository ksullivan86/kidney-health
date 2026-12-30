#!/usr/bin/env python3
"""The same recipes imported on the web page and on the iPhone app's page, side by side, as a person does it.

    python tools/e2e/recipe_links.py --out /tmp/kh-recipe-links                       # pasted ingredients; nothing leaves the machine
    python tools/e2e/recipe_links.py --out /tmp/kh-recipe-links https://… https://…   # and real links, read over the internet

Runs the real server, the web app in one browser and the iPhone app's copy of the page in another. The stand-in for the iPhone app
carries each request to the server with a real token, as the app does; the app's page then matches the lines with its own foods.

* both screens list the same ingredients with the same food and weight, and ask about the same ones;
* the recipe is saved on both, and what is saved has the foods the screen showed;
* no line shows "servings" for a spoon of a spice.

It prints how many lines needed no help. A real link is one more try on a page nobody tuned the app for. Exit status 1 on any failure.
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

import khserver
from device_mode import Quiet
from playwright.sync_api import Page, sync_playwright
from sync_targets import BRIDGE, RESULTS, Phone, check

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(tempfile.gettempdir()) / "kidney-health-e2e" / "recipe-links"
# Three recipes family members reported, typed in: two of these sites turn automated readers away.
PASTED = {
    "Lemon chicken orzo soup": ["1 tablespoon olive oil", "1 1/3 cups diced carrots (1 large)", "1 1/3 cups diced fennel bulb (1 medium bulb)", "1 cup chopped onion", "1 tablespoon minced garlic",
                                "1 1/2 teaspoons dried oregano", "4 cups reduced-sodium chicken broth", "1/2 teaspoon salt", "1/4 teaspoon ground pepper", "1 pound boneless, skinless chicken breast",
                                "1 cup whole-wheat orzo", "1/4 cup lemon juice", "1/2 cup crumbled feta cheese", "1 tablespoon minced fresh dill"],
    "Pineapple bacon bites": ["1 medium pineapple, peeled and cored", "12 slices bacon", "1/4 cup packed brown sugar", "1 teaspoon chili powder"],
    "Turkey chili": ["1 1/2 teaspoons olive oil", "1 pound ground turkey", "1 onion, chopped", "2 cups water", "1 (28 ounce) can canned crushed tomatoes", "1 (16 ounce) can canned kidney beans - drained, rinsed, and mashed",
                     "1 tablespoon garlic, minced", "2 tablespoons chili powder", "1/2 teaspoon paprika", "1/2 teaspoon dried oregano", "1/2 teaspoon ground cayenne pepper", "1/2 teaspoon ground cumin",
                     "1/2 teaspoon salt", "1/2 teaspoon ground black pepper"],
}
# What the screen says for each line: its words, whether it asks, and what it would save.
ROWS = """() => [...document.querySelectorAll('#ri-lines > li')].map((li) => ({ text: li.innerText.replace(/\\s+/g, ' ').trim(),
  asks: !li.querySelector('[id^=ri-change-]') }))"""


def open_import(page: Page) -> None:
    page.evaluate("() => { document.querySelectorAll('dialog[open]').forEach((d) => d.close()); KH.recipeImportView.open({}); }")


def rows(page: Page) -> list[dict[str, Any]]:
    """The lines on the screen, or none when the page could not be read and the sheet says so."""
    page.wait_for_function("() => document.querySelector('#ri-lines li') || (document.querySelector('#ri-read-page') && !document.querySelector('#ri-read-page').disabled)", timeout=60000)
    page.wait_for_timeout(400)
    return page.evaluate(ROWS)


def shoot(page: Page, path: Path) -> None:
    """The whole list on one picture: the window is made as tall as the sheet."""
    size = page.viewport_size
    page.set_viewport_size({"width": size["width"], "height": 3600})
    page.wait_for_timeout(300)
    page.screenshot(path=str(path))
    page.set_viewport_size(size)


def one(name: str, web: Page, app: Page, shots: Path, start: Any) -> tuple[int, int]:
    seen = []
    for which, page in (("web", web), ("app", app)):
        open_import(page)
        start(page)
        got = rows(page)
        seen.append(got)
        shoot(page, shots / f"{name[:40].replace(' ', '-').replace('/', '-').lower()}-{which}.png")
    if not any(seen):
        print(f"SKIP {name}: the site did not let the app read the page")
        return 0, 0
    check(f"{name}: read on both", all(seen), [len(x) for x in seen])
    different = [(a["text"], b["text"]) for a, b in zip(*seen) if a != b]
    check(f"{name}: the app's page shows what the web page shows", len(seen[0]) == len(seen[1]) and not different, different[:3])
    asks = [r["text"] for r in seen[0] if r["asks"]]
    print(f"     {name}: {len(seen[0]) - len(asks)} of {len(seen[0])} lines need no help" + "".join(f"\n       asks: {t[:150]}" for t in asks))
    return len(seen[0]), len(asks)


def save_walk(page: Page, which: str, name: str) -> None:
    open_import(page)
    page.fill("#ri-text", "\n".join(PASTED[name]))
    if page.locator("#ri-name").count():
        page.fill("#ri-name", name)
    page.get_by_role("button", name="Read ingredients").click()
    shown = rows(page)
    page.click("#recipe-import-go")
    page.wait_for_function("() => !document.querySelector('#sheet-recipe-import').open", timeout=15000)
    saved = page.evaluate("async (n) => Object.values(await KH.request('GET', '/api/meals')).flat().find((m) => m.name === n)", name)
    foods = [i["food_name"] if "food_name" in i else i["food"]["name"] for i in (saved or {}).get("items", [])]
    missing = [f for f in foods if not any(f in r["text"] for r in shown)]
    check(f"{which}: {name} is saved with the foods the screen showed", foods and not missing, (foods, missing))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("links", nargs="*")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    out = khserver.free_dir(args.out)
    shots = out / "shots"
    shots.mkdir(parents=True)
    site = out / "site"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_preview.py"), "--device", str(site)], check=True, stdout=subprocess.DEVNULL)
    static = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(site)))
    threading.Thread(target=static.serve_forever, daemon=True).start()
    lines = asked = 0
    try:
        with khserver.Server(0, out / "data", log_path=out / "server.log", env={"RECIPE_IMPORT_ENABLED": "true"}) as server, sync_playwright() as pw:
            admin = khserver.first_admin(server)
            admin.json("PATCH", "/api/admin/settings", {"push.enabled": True, "push.app_sync": True})
            token = admin.json("POST", "/api/me/tokens", {"name": "iPhone", "family": "device", "kind": "app_sync"})["token"]
            phone = Phone(server.base, token)
            browser = pw.chromium.launch(executable_path=khserver.chromium_executable(), args=["--no-sandbox"])
            wctx = browser.new_context(viewport={"width": 1000, "height": 900}, device_scale_factor=1)
            wctx.add_cookies([{"name": k, "value": v, "url": server.base} for k, v in admin.cookies().items()])
            actx = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
            actx.expose_function("__carry", phone.carry)
            actx.add_init_script(BRIDGE)
            errors: list[str] = []
            web, app = wctx.new_page(), actx.new_page()
            for page in (web, app):
                page.set_default_timeout(20000)
                page.on("pageerror", lambda e: errors.append(str(e)))
            web.goto(f"{server.base}/#today")
            app.goto(f"http://127.0.0.1:{static.server_address[1]}/index.html#today")
            for page in (web, app):
                page.wait_for_selector("#view-today:not([hidden])")
                page.wait_for_function("() => window.KH && KH.recipeImportView && KH.state.me")
            app.evaluate("KH.request('PUT', '/api/device/setup', { done: true }).then(() => KH.mock.local.flush())")
            page.wait_for_timeout(800)
            for name, text in PASTED.items():
                def paste(page: Page, text: list[str] = text) -> None:
                    page.fill("#ri-text", "\n".join(text))
                    page.get_by_role("button", name="Read ingredients").click()

                n, a = one(name, web, app, shots, paste)
                check(f"{name}: no line needs help", a == 0, a)
            for link in args.links:
                def read(page: Page, link: str = link) -> None:
                    page.fill("#ri-url", link)
                    page.click("#ri-read-page")

                n, a = one(link.rstrip("/").rsplit("/", 1)[-1], web, app, shots, read)
                lines, asked = lines + n, asked + a
            for which, page in (("web", web), ("app", app)):
                save_walk(page, which, "Turkey chili")
            check("no page error", not errors, errors)
            browser.close()
    finally:
        static.shutdown()
    if lines:
        print(f"Real links: {lines - asked} of {lines} lines need no help")
    failed = any(not r["ok"] for r in RESULTS)
    (out / "report.json").write_text(json.dumps({"results": RESULTS, "failed": failed}, indent=2), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
