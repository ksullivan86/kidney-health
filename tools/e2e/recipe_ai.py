#!/usr/bin/env python3
"""AI fills in the recipe lines the app is not sure of, in Chromium against a real server and a fake local AI.

    python tools/e2e/recipe_ai.py [--out /tmp/kh-recipe-ai]

Pastes a recipe with lines the food table does not know. The first time a button and the consent sheet stand before anything is
sent. Once the person agreed without "Show me each request", the next recipe is filled in by itself. Checks that only the open lines
go to the AI, that the recipe's own weight wins over the AI's, that a food in no list stays open, and that a line the person
changed is left alone. Prints PASS / FAIL lines; exit status 1 on any failure. Nothing leaves the machine.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from fallback import RESULTS, FakeAi, check, overflow
from khserver import Server, chromium_executable, first_admin, free_port
from playwright.sync_api import sync_playwright

RECIPE = "2 cups diced carrots\n200 g gochujang\n1 knob dragon root\n1 cup moon dust\n1 tablespoon olive oil\n1 jar honey"
FILLS = {"gochujang": {"food": "gochujang", "closest": "miso paste", "grams": 999}, "dragon root": {"food": "fresh ginger", "closest": None, "grams": 15},
         "moon dust": {"food": "moon dust", "closest": None, "grams": 100}, "honey": {"food": "honey", "closest": None, "grams": 340}}


class RecipeAi(FakeAi):
    def reply(self, text: str) -> dict[str, Any]:
        if not text.startswith("TASK: read_ingredients"):
            return super().reply(text)
        data = json.loads(text.split("<data>\n", 1)[1].split("\n</data>", 1)[0])
        lines = [{"n": x["n"], **next(v for k, v in FILLS.items() if k in x["text"])} for x in data["lines"]]
        return {"status": "ok", "lines": lines}


def paste(page: Any) -> None:
    page.goto("/#add")
    page.wait_for_function("() => window.KH && KH.recipeImportView && KH.state.me")
    page.wait_for_timeout(500)
    page.evaluate("() => { document.querySelectorAll('dialog[open]').forEach((d) => d.close()); KH.recipeImportView.open({}); }")
    page.wait_for_selector("#ri-text")
    page.fill("#ri-text", RECIPE)
    page.fill("#ri-makes", "4")
    page.click("#recipe-import-go")
    page.wait_for_selector("#ri-lines")


def row(page: Any, words: str) -> str:
    return page.locator(".ri-line", has_text=words).inner_text()


def walk(browser: Any, admin: Any, ai: RecipeAi, pid: int, base: str, out: Path, width: int, height: int, scheme: str) -> None:
    tag = f"{width}-{scheme}"
    ctx = browser.new_context(viewport={"width": width, "height": height}, color_scheme=scheme, base_url=base, service_workers="block")
    ctx.add_cookies([{"name": k, "value": v, "url": base} for k, v in admin.cookies().items()])
    page = ctx.new_page()
    page.set_default_timeout(10_000)
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    admin.call("DELETE", f"/api/ai/consent/{pid}", params={"purpose": "text"})
    ai.requests.clear()

    paste(page)
    page.wait_for_selector("#ri-fill-go")
    check(f"[{tag}] a button offers AI for the open lines, and nothing was sent", "4 lines" in page.inner_text("#ri-fill-go") and not ai.task_requests, page.inner_text("#ri-fill"))
    check(f"[{tag}] no sideways scroll", not overflow(page))
    page.screenshot(path=str(out / f"offer-{tag}.png"))
    page.click("#ri-fill-go")
    page.wait_for_selector("#sheet-ai-consent[open]")
    check(f"[{tag}] the consent sheet comes first", not ai.task_requests)
    page.screenshot(path=str(out / f"consent-{tag}.png"))
    for box in page.locator("#sheet-ai-consent input[type=checkbox]").all():
        box.uncheck()  # "Show me the request before each call"
    page.click("#sheet-ai-consent >> text=Agree and send")
    page.wait_for_selector("#ri-fill-note")
    sent = str(ai.task_requests[-1]["messages"][-1]["content"])
    check(f"[{tag}] only the open lines were sent", all(w in sent for w in FILLS) and "carrots" not in sent and "olive oil" not in sent, sent[-600:])
    check(f"[{tag}] the note says how many", "3 of 4 lines" in page.inner_text("#ri-fill-note"), page.inner_text("#ri-fill-note"))
    check(f"[{tag}] the recipe's own weight wins", "200 g" in row(page, "gochujang") and "AI" in row(page, "gochujang") and "closest" in row(page, "gochujang"), row(page, "gochujang"))
    check(f"[{tag}] the AI's food and weight", "Ginger" in row(page, "dragon root") and "15 g" in row(page, "dragon root"), row(page, "dragon root"))
    check(f"[{tag}] the app's food with the AI's weight", "340 g" in row(page, "honey"), row(page, "honey"))
    check(f"[{tag}] a food in no list is still asked about", "does not know this food" in row(page, "moon dust"), row(page, "moon dust"))
    check(f"[{tag}] no sideways scroll after", not overflow(page))
    page.locator("#ri-fill").scroll_into_view_if_needed()
    page.screenshot(path=str(out / f"filled-{tag}.png"))

    before = len(ai.task_requests)
    paste(page)
    page.wait_for_selector("#ri-fill-note")
    check(f"[{tag}] the next recipe is filled in by itself", len(ai.task_requests) >= before and "3 of 4 lines" in page.inner_text("#ri-fill-note"))
    page.fill("#ri-review-name", f"Test {tag}")
    page.locator(".ri-line", has_text="moon dust").locator("select").first.select_option("skip")
    page.click("#recipe-import-go")
    page.wait_for_timeout(1200)
    meals = [m for m in admin.json("GET", "/api/meals")["meals"] if m["name"] == f"Test {tag}"]
    check(f"[{tag}] the recipe is saved with five foods", len(meals) == 1 and len(meals[0]["items"]) == 5, str(meals)[:300])
    check(f"[{tag}] no page errors", not errors, str(errors))
    ctx.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "kidney-health-e2e" / "recipe-ai"))
    out = Path(parser.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    port = free_port()
    ai = RecipeAi(port, "local")
    try:
        env = {"AI_ENABLED": "true", "AI_PROVIDER": "openai_compatible", "AI_PROVIDER_ROLE": "local", "AI_BASE_URL": f"http://127.0.0.1:{port}/v1",
               "AI_MODEL": "fake-text", "AI_PRIVATE_HOSTS": f"127.0.0.1:{port}", "AI_SHARED_DAILY_LIMIT": "0", "HTTPS_PROXY": "http://127.0.0.1:9",
               "HTTP_PROXY": "http://127.0.0.1:9", "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}
        with tempfile.TemporaryDirectory() as d, Server(free_port(), Path(d) / "a", env=env) as s, sync_playwright() as p:
            admin = first_admin(s)
            admin.json("PATCH", "/api/me/ai", {"opt_in": True})
            pid = next(p["id"] for p in admin.json("GET", "/api/admin/ai-providers")["providers"] if p["locked"])
            browser = p.chromium.launch(executable_path=chromium_executable(), args=["--no-sandbox"])
            for size in ((390, 844, "light"), (1280, 800, "dark")):
                walk(browser, admin, ai, pid, s.base, out, *size)
            browser.close()
    finally:
        ai.stop()
    return 0 if RESULTS and all(r["ok"] for r in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
