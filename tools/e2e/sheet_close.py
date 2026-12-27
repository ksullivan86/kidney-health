#!/usr/bin/env python3
"""When a sheet closes, in Chromium against a real server.

    python tools/e2e/sheet_close.py

Selecting text and letting go of the mouse outside the sheet keeps it open, with the text in it. So does a press outside that ends
inside. A click outside, the X and Escape close it. Prints PASS / FAIL lines; exit status 1 on any failure.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from fallback import RESULTS, check
from khserver import Server, chromium_executable, first_admin, free_port
from playwright.sync_api import sync_playwright

SHEET = "#sheet-recipe-import"  # every sheet closes by the same code (js/core.js setupDialog)


def main() -> int:
    with tempfile.TemporaryDirectory() as folder, Server(free_port(), Path(folder) / "a") as server, sync_playwright() as pw:
        admin = first_admin(server)
        browser = pw.chromium.launch(executable_path=chromium_executable(), args=["--no-sandbox"])
        for width, height in ((1280, 900), (390, 844)):
            ctx = browser.new_context(viewport={"width": width, "height": height}, base_url=server.base, service_workers="block")
            ctx.add_cookies([{"name": k, "value": v, "url": server.base} for k, v in admin.cookies().items()])
            page = ctx.new_page()
            page.goto("/")
            page.wait_for_function("() => window.KH && KH.recipeImportView && KH.state.me")
            page.wait_for_timeout(500)
            tag = f"{width} px"

            def is_open() -> bool:
                return page.evaluate("(s) => document.querySelector(s).open", SHEET)

            def reopen() -> None:
                page.evaluate("() => { document.querySelectorAll('dialog[open]').forEach((d) => d.close()); }")
                page.evaluate("() => { KH.recipeImportView.open({}); }")
                page.wait_for_selector("#ri-text")

            reopen()
            page.fill("#ri-text", "2 cups rice")
            box, text = page.locator(SHEET).bounding_box(), page.locator("#ri-text").bounding_box()
            inside, outside = (text["x"] + 60, text["y"] + 20), (box["x"] + box["width"] / 2, max(2, box["y"] / 2))
            for name, start, end in (("a selection that ends outside", inside, outside), ("a press outside that ends inside", outside, inside)):
                page.mouse.move(*start)
                page.mouse.down()
                page.mouse.move(*end, steps=5)
                page.mouse.up()
                check(f"{tag}: {name} keeps it open", is_open() and page.input_value("#ri-text") == "2 cups rice", "")
            page.mouse.move(*outside)
            check(f"{tag}: the mouse moving off it keeps it open", is_open(), "")
            page.mouse.click(*outside)
            check(f"{tag}: a click outside closes it", not is_open(), "")
            reopen()
            page.keyboard.press("Escape")
            check(f"{tag}: Escape closes it", not is_open(), "")
            reopen()
            page.click(f"{SHEET} [data-close]")
            check(f"{tag}: the X closes it", not is_open(), "")
            ctx.close()
        browser.close()
    return 0 if RESULTS and all(r["ok"] for r in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
