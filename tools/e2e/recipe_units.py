#!/usr/bin/env python3
"""The amounts a person sees when they check an imported recipe, in Chromium against a real server.

    python tools/e2e/recipe_units.py [folder for screenshots]

Spices show the recipe's teaspoons, never "servings". Changing the unit keeps the amount. Prints PASS / FAIL; exit status 1 on any failure.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from fallback import RESULTS, check
from khserver import Server, chromium_executable, first_admin, free_port
from playwright.sync_api import sync_playwright

LINES = {"1 pound ground turkey": (None, "g"), "1 onion, chopped": (None, "g"), "2 tablespoons chili powder": ("2", "recipe"), "1/2 teaspoon paprika": ("0.5", "recipe"),
         "1/2 teaspoon dried oregano": ("0.5", "recipe"), "1/2 teaspoon ground cayenne pepper": ("0.5", "recipe"), "1/2 teaspoon ground cumin": ("0.5", "recipe"),
         "1/2 teaspoon ground black pepper": ("0.5", "recipe"), "1 1/2 teaspoons olive oil": ("1.5", "recipe"), "2 cloves garlic": ("2", "recipe")}


def main() -> int:
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    with tempfile.TemporaryDirectory() as folder, Server(free_port(), Path(folder) / "a") as server, sync_playwright() as pw:
        admin = first_admin(server)
        browser = pw.chromium.launch(executable_path=chromium_executable(), args=["--no-sandbox"])
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, base_url=server.base, service_workers="block")
        ctx.add_cookies([{"name": k, "value": v, "url": server.base} for k, v in admin.cookies().items()])
        page = ctx.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto("/")
        page.wait_for_function("() => window.KH && KH.recipeImportView && KH.state.me")
        page.wait_for_timeout(500)
        page.evaluate("() => { document.querySelectorAll('dialog[open]').forEach((d) => d.close()); KH.recipeImportView.open({}); }")
        page.fill("#ri-text", "\n".join(LINES))
        page.get_by_role("button", name="Read ingredients").click()
        page.wait_for_selector("#ri-lines li")
        for i, (text, (amount, unit)) in enumerate(LINES.items()):
            if page.locator(f"#ri-change-{i}").count():
                page.click(f"#ri-change-{i}")
            got, shown = page.input_value(f"#ri-sv-{i}"), page.input_value(f"#ri-unit-{i}")
            check(f"{text}: {got} {shown}", shown == unit and (amount is None or got == amount), f"want {amount} {unit}")
        i = list(LINES).index("1/2 teaspoon ground cumin")
        page.select_option(f"#ri-unit-{i}", "g")
        check("cumin in grams", 0.9 <= float(page.input_value(f"#ri-sv-{i}")) <= 1.2, page.input_value(f"#ri-sv-{i}"))
        page.select_option(f"#ri-unit-{i}", "recipe")
        page.fill(f"#ri-sv-{i}", "1")
        page.select_option(f"#ri-unit-{i}", "g")
        check("1 teaspoon of cumin in grams", 1.9 <= float(page.input_value(f"#ri-sv-{i}")) <= 2.3, page.input_value(f"#ri-sv-{i}"))
        check("the text about a serving is hidden", not page.get_by_text("One serving is").first.is_visible(), "")
        page.select_option(f"#ri-unit-{i}", "servings")
        check("and shown when servings are chosen", page.locator(f"#ri-sv-hint-{i}").get_by_text("One serving is").is_visible(), "")
        if shots:
            page.locator("#ri-line-2").scroll_into_view_if_needed()
            page.screenshot(path=str(shots / "recipe-units.png"))
        check("no script errors", not errors, "; ".join(errors))
        browser.close()
    return 0 if RESULTS and all(r["ok"] for r in RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
