#!/usr/bin/env python3
"""The same target on every screen, on the web and in the iPhone app's copy of the page (audit, 2026-12-31).

    python tools/e2e/numbers_agree.py --out /tmp/kh-numbers

A real server, one person, each target a number that appears nowhere else. For each way a day can get other targets than usual (typed
by hand, a more active day, and in Feed Me the weekly planner) it opens Today, Add, Plan, Trends, Profile and Visit prep on both and reads
what is on screen. In the app nothing is pulled down or reloaded. About two minutes. Exit status 1 on any failure.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import re
import subprocess
import sys
import tempfile
import threading
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import khserver
from device_mode import Quiet
from playwright.sync_api import Page, sync_playwright
from sync_targets import BRIDGE, RESULTS, ROOT, Phone, check, sync_now

GENERAL = 'EDITION = "general"' in (ROOT / "app" / "brand.py").read_text(encoding="utf-8")
FOOD = {"calories_kcal": 600, "protein_g": 40, "carbs_g": 60, "fat_g": 22, "sodium_mg": 700, "potassium_mg": 800, "phosphorus_mg": 400, "fluid_ml": 300}
PROTEIN = {"min": 203} if GENERAL else {"min": 53, "max": 57}
TARGETS = {"calories_kcal": 2310, "protein_g": PROTEIN, "carbs_g": 211, "fat_g": 71, "sodium_mg": 1810, "potassium_mg": 2910, "phosphorus_mg": 910, "fluid_ml": 1710}


OUT: list[Path] = []  # where the pictures go


def day(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


def go(page: Page, view: str, wait: int = 1300) -> str:
    page.evaluate("(v) => { document.querySelectorAll('dialog[open]').forEach((d) => d.close()); KH.router.show(v); }", view)
    page.wait_for_timeout(wait)
    return re.sub(r"\s+", " ", page.inner_text(f"#view-{view}"))


def labels(page: Page, scope: str) -> str:
    return " | ".join(page.evaluate("(s) => [...document.querySelectorAll(s + ' [aria-label]')].map((e) => e.getAttribute('aria-label'))", scope))


def screens(page: Page, who: str, case: str, kcal: int, usual: int, protein: str, tomorrow: int, yesterday_over: bool) -> None:
    """``kcal`` and ``protein`` are today's; ``usual`` is in Profile; ``tomorrow`` is tomorrow's calories."""
    def ok(what: str, good: Any, seen: str = "") -> None:
        check(f"[{case}, {who}] {what}", good, seen[:600])

    n = f"{kcal:,}"
    said = go(page, "today")
    ok("Today has the day's calories", f"/ {n} kcal" in said, said)
    ok("Today has the day's protein", protein in said, said)
    if GENERAL:
        page.wait_for_timeout(300)
        go(page, "add")
        bar = page.inner_text("#add-left")
        left = kcal - 2100
        ok("Add says what is left of calories and protein", f"{left:,}" in bar and "Protein" in bar, bar)
    go(page, "plan", 1600)
    said = labels(page, "#view-plan")
    if GENERAL:  # Kidney Health's Plan names potassium, phosphorus and sodium, which no day changes
        ok("Plan holds today against the same calories", f"Calories 2,100 of {n} kcal" in said, said)
        ok("Plan holds tomorrow against its own", f"of {tomorrow:,} kcal" in said, said)
    else:
        ok("Plan holds today against the potassium in Profile", "Potassium 2,800 of 2,910 mg" in said, said)
    ok("Plan names every target as a number", "of – " not in said and "null" not in said, said)
    go(page, "trends", 2000)
    said = page.inner_text("[aria-labelledby=chart-h-calories_kcal]")
    ok("Trends draws the usual calories", f"target {usual:,}" in said, said)
    ok("Trends counts yesterday as Today does", ("1 day over" in said) == yesterday_over, said)
    summary = go(page, "visit", 1700)
    ok("Visit prep compares averages with the usual target", ("203 g" if GENERAL else "57 g") in summary or "protein" not in summary.lower(), summary)
    go(page, "profile", 1500)
    ok("Profile keeps the usual calories", page.input_value("#tg-calories_kcal") == str(usual), page.input_value("#tg-calories_kcal"))
    fits = page.evaluate("async (d) => (await KH.request('GET', `/api/guidance/next-meal?date=${d}&meal=snack`))", day(0))
    ok("meal ideas aim at the day's targets", fits["status"] == "ok" and fits["targets"]["values"].get("calories_kcal", kcal) == kcal, str(fits)[:300])
    asked = page.evaluate("async (b) => (await KH.request('POST', '/api/guidance/plan-days', b))", {"start": day(0), "days": 2})
    after = [d["day_after"]["projected_status"]["calories_kcal"]["target"] for d in asked["days"]]
    ok("Plan several days plans each day against its own", after == [kcal, tomorrow], str(after))


def sheets(page: Page, who: str, kcal: int, protein: str, tomorrow: int) -> None:
    """The same day in the sheets that open over a screen: a food's own sheet, meal ideas, Plan several days, a menu link."""
    def ok(what: str, good: Any, seen: str = "") -> None:
        check(f"[sheets, {who}] {what}", good, re.sub(r"\s+", " ", seen)[:900])

    n = f"{kcal:,}"
    if GENERAL:
        go(page, "today")
        page.locator("#view-today button", has_text="Probe stew").first.click()
        page.wait_for_selector("#entry-after:not([hidden])")
        said = page.inner_text("#entry-after")
        ok("a food's sheet says what is left of calories and protein", f"{kcal - 1500:,}" in said and "Protein" in said, said)  # 2.5 servings eaten
    go(page, "plan", 1500)
    page.click("#btn-plan-days")
    page.fill("#g-days-start", day(0))
    page.dispatch_event("#g-days-start", "change")
    if not page.is_checked("#g-days-snack"):  # today has breakfast, lunch and dinner already
        page.check("#g-days-snack")
    page.wait_for_selector(f".g-days-day[data-date='{day(0)}'] .day-after, .g-days-day[data-date='{day(0)}'] table, .g-days-day[data-date='{day(0)}'] li", state="attached", timeout=40000)
    for d, want in ((0, n), (1, f"{tomorrow:,}")):
        page.evaluate("(d) => { document.querySelector(`.g-days-day[data-date='${d}']`).open = true; }", day(d))
        page.wait_for_timeout(300)
        said = page.inner_text(f".g-days-day[data-date='{day(d)}']")
        ok(f"Plan several days, day {d + 1}, shows its own calories", f"{want} kcal" in said if "Calories" in said else not GENERAL, said)
        ok(f"Plan several days, day {d + 1}, shows protein", "Protein" in said and (protein in said or d), said)
    page.screenshot(path=str(OUT[0] / f"{who}-plan-days.png"))
    page.evaluate("document.querySelectorAll('dialog[open]').forEach((d) => d.close())")
    page.evaluate("KH.menuPlan.openLink('#plan-menu?items=b173944x1,l171477x1')")
    page.wait_for_selector("#menuplan-lines li")
    page.fill("#menuplan-date", day(0))
    page.dispatch_event("#menuplan-date", "change")
    page.wait_for_timeout(1500)
    said = page.inner_text("#sheet-menuplan")
    ok("a menu link's day names every target as a number", "null" not in said and " of – " not in said and (not GENERAL or n in said), said)
    page.screenshot(path=str(OUT[0] / f"{who}-menu.png"))
    page.evaluate("document.querySelectorAll('dialog[open]').forEach((d) => d.close())")
    go(page, "today")


def coach(browser: Any, server: khserver.Server, api: khserver.Api, kcal: int, protein: str) -> None:
    """The person's day as their Health coach (Care team) sees it, activity shared too."""
    api.json("PATCH", "/api/admin/settings", {"sharing.enabled": True})
    code = api.json("POST", "/api/me/shares", {"areas": ["food", "activity"]})["link"].split("#/share/", 1)[1]
    sam = khserver.invite_user(server, api, "sam")
    share = sam.json("POST", "/api/shared/accept", {"code": code})
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    ctx.add_cookies([{"name": k, "value": v, "url": server.base} for k, v in sam.cookies().items()])
    page = ctx.new_page()
    page.goto(f"{server.base}/#today")
    page.wait_for_selector("#view-today:not([hidden])")
    share_id = share.get("id") or sam.json("GET", "/api/me/shares")["shared_with_me"][0]["id"]
    said = page.evaluate("""async ([id, d]) => { const box = document.createElement('div'); document.body.append(box);
        await KH.sharing.renderDay(box, KH.sharing.reads(id), d); return box.innerText; }""", [share_id, day(0)])
    said = re.sub(r"\s+", " ", said)
    check("[sheets, coach] the shared day has the day's calories", f"of {kcal:,} kcal" in said, said[:900])
    check("[sheets, coach] the shared day has protein", protein in said, said[:900])
    ctx.close()


def reopen(page: Page) -> None:
    go(page, "today", 300)
    page.reload()
    page.wait_for_selector("#view-today:not([hidden])")


def walk(web: Page, app: Page, api: khserver.Api, server: khserver.Server) -> None:
    def both(*args: Any) -> None:
        for who, page in (("web", web), ("app", app)):
            screens(page, who, *args)

    protein = "of 203 g" if GENERAL else "57 g"
    api.json("PUT", "/api/profile", {"targets": TARGETS})
    reopen(web)
    sync_now(app)
    both("typed by hand", 2310, 2310, protein, 2310, True)

    api.json("PUT", "/api/profile", {"targets": {"protein_g": 57.26}})  # a day's status rounds it: that is no other target
    reopen(web)
    go(web, "trends", 1800)
    check("[a target with decimals, web] Trends counts no day with other targets", "with other targets" not in web.inner_text("#view-trends"))
    api.json("PUT", "/api/profile", {"targets": {"protein_g": TARGETS["protein_g"]}})

    api.json("PUT", "/api/activity/extra", {"enabled": True})
    for d in (0, -1):
        api.json("PUT", "/api/activity/more", {"date": day(d), "level": 2})
    web.wait_for_timeout(15500)  # a page reads the profile again at most every 15 seconds; the app has had no pull, only screens opened
    reopen(web)
    app.evaluate("KH.router.show('profile')")
    app.wait_for_timeout(1500)
    both("active day", 2770, 2310, "of 243 g" if GENERAL else "57 g", 2310, False)
    for who, page in (("web", web), ("app", app)):
        sheets(page, who, 2770, "243 g" if GENERAL else "57 g", 2310)
    coach(web.context.browser, server, api, 2770, "243 g" if GENERAL else "57 g")
    if not GENERAL:
        return
    api.json("PUT", "/api/activity/extra", {"enabled": False})
    goal = api.json("POST", "/api/weight-goal/preview", {"type": "lose"})["target"]
    api.json("PUT", "/api/weight-goal", {"type": "lose", "check_in_day": (date.today().weekday() + 6) % 7, "target": goal})
    week = api.json("GET", "/api/weight-goal")["week"]
    api.json("PUT", "/api/weight-goal/week", {"days": {day(0): week["base"] + 200}})
    plan = {d["date"]: d["target"] for d in api.json("GET", "/api/weight-goal")["week"]["days"]}
    tomorrow = api.json("GET", "/api/log", params={"date": day(1)})["targets"]["calories_kcal"]
    app.wait_for_timeout(15500)
    reopen(web)
    app.evaluate("KH.router.show('profile')")
    app.wait_for_timeout(1500)
    both("weekly planner", plan[day(0)], week["base"], "of 203 g", tomorrow, True)

    go(web, "profile", 1500)
    boxes = ["#tg-calories_kcal", "#tg-protein_g", "#tg-carbs_g", "#tg-fat_g"]
    before = [web.input_value(b) for b in boxes]
    web.click("#btn-suggest")
    web.wait_for_selector("#suggest-notes:not([hidden])")
    notes = web.inner_text("#suggest-notes")
    check("[weekly planner, web] a suggestion lists only what it filled in", [web.input_value(b) for b in boxes] == before and "Calories" not in notes.split("Each suggested target")[-1]
          and "Bare minimum" not in notes, notes[:500])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()) / "kidney-health-e2e" / "numbers-agree")
    out = khserver.free_dir(ap.parse_args().out)
    OUT.append(out)
    site = out / "site"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_preview.py"), "--device", str(site)], check=True, stdout=subprocess.DEVNULL)
    static = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(site)))
    threading.Thread(target=static.serve_forever, daemon=True).start()
    try:
        with khserver.Server(0, out / "data", log_path=out / "server.log") as server, sync_playwright() as pw:
            api = khserver.first_admin(server)
            api.json("PATCH", "/api/admin/settings", {"push.enabled": True, "push.app_sync": True})
            token = api.json("POST", "/api/me/tokens", {"name": "iPhone", "family": "device", "kind": "app_sync"})["token"]
            person = {"name": "Mum", "diabetes": "none", "weight_kg": 85, "height_cm": 178, "birth_month": "1985-04", "sex": "male", "activity": "low_active"}
            api.json("PUT", "/api/profile", person if GENERAL else {**person, "ckd_stage": "4", "dialysis": "none", "diabetes": "type1"})
            food = api.json("POST", "/api/log/quick", {"date": day(0), "meal": "lunch", "name": "Probe stew", "nutrients": FOOD})["food_id"]
            for d, meal, servings, status in ((0, "breakfast", 1.5, "eaten"), (0, "dinner", 1, "planned"), (-1, "dinner", 4.2, "eaten"), (1, "lunch", 2, "planned")):
                api.json("POST", "/api/log", {"date": day(d), "meal": meal, "food_id": food, "servings": servings, "status": status})
            browser = pw.chromium.launch(executable_path=khserver.chromium_executable(), args=["--no-sandbox"])
            wctx = browser.new_context(viewport={"width": 1280, "height": 900})
            wctx.add_cookies([{"name": k, "value": v, "url": server.base} for k, v in api.cookies().items()])
            actx = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
            actx.expose_function("__carry", Phone(server.base, token).carry)
            actx.add_init_script(BRIDGE)
            web, app = wctx.new_page(), actx.new_page()
            errors: list[str] = []
            for page in (web, app):
                page.set_default_timeout(10000)
                page.on("pageerror", lambda e: errors.append(str(e)))
            web.goto(f"{server.base}/#today")
            app.goto(f"http://127.0.0.1:{static.server_address[1]}/index.html#today")
            for page in (web, app):
                page.wait_for_selector("#view-today:not([hidden])")
            app.evaluate("KH.request('PUT', '/api/device/setup', { done: true }).then(() => KH.mock.local.flush())")
            app.evaluate("document.querySelectorAll('dialog[open]').forEach((d) => d.close())")
            sync_now(app)
            sync_now(app)
            walk(web, app, api, server)
            check("no page error", not errors, errors)
            for name, page in (("web", web), ("app", app)):
                go(page, "today")
                page.screenshot(path=str(out / f"{name}-today.png"), full_page=True)
                go(page, "trends", 1800)
                page.screenshot(path=str(out / f"{name}-trends.png"), full_page=True)
            browser.close()
    finally:
        static.shutdown()
    failed = [r["name"] for r in RESULTS if not r["ok"]]
    print(f"{len(RESULTS) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
