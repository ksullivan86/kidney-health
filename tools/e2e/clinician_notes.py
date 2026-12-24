#!/usr/bin/env python3
"""Notes from the Care team and replies (design note 37), note alerts and a food swap, with a real server and Chromium, two people.

    python3 tools/e2e/clinician_notes.py --out /tmp/kh-clinician-notes

Ana (375 px, light) adds Dee to her Care team as a Clinician in Settings (the role says what a note is and that the app does not
check who someone is). Dee (1280 px, dark) accepts, opens Ana's summary, is refused a note about insulin, writes one about the
day she is looking at, sees Write a note in Trends too, and sees "Not read yet" in her Notes. Ana gets the Today card, reads the
note (it is marked read), is refused a reply about a low, answers, and sees "Not read yet". Dee gets the Today card and reads the
answer. Ana ticks email and notifications for new notes. Dee suggests a swap for a food Ana planned; Ana taps Swap it. Ana sees the
screen-only line in Visit prep that is not printed, and deletes the note. Dee's list is then empty.
No console error, page error or sideways scroll. No external service is called.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import khserver
from khserver import Server, first_admin, invite_user
from playwright.sync_api import sync_playwright
from reminders import STUB  # the page's push subscription, a fixed one

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from fake_smtp import FakeSmtp  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'} {name}{'' if ok or not detail else f': {detail[:300]}'}", flush=True)


def context(browser: Any, server: Server, who: Any, width: int, theme: str) -> tuple[Any, Any, list[str]]:
    ctx = browser.new_context(base_url=server.base, viewport={"width": width, "height": 850}, color_scheme=theme, service_workers="block")
    ctx.add_cookies([{"name": k, "value": v, "url": server.base} for k, v in who.cookies().items()])
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    page.on("dialog", lambda d: (errors.append(f"dialog: {d.message}"), d.dismiss()))
    return ctx, page, errors


def text(page: Any, sel: str) -> str:
    return page.eval_on_selector(sel, "el => el.innerText") if page.query_selector(sel) else ""


def no_overflow(page: Any, tag: str) -> None:
    check(f"[{tag}] no sideways scroll", page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))


def open_care(page: Any) -> None:
    page.goto("/#settings")
    page.wait_for_selector("#set-sharing p:not(.muted.small), #set-sharing-off", timeout=30000)
    page.locator("#set-sharing").scroll_into_view_if_needed()


def ana_invites(page: Any, out: Path) -> None:
    open_care(page)
    page.wait_for_selector("#set-care-role-clinician", timeout=20000)
    hint = text(page, "#set-care-clinician-hint")
    check("[ana] the Clinician role says notes are not a medical record and the app does not check who someone is",
          "not a medical record" in hint and "does not check who someone is" in hint, hint)
    page.fill("#set-care-invite-name", "dee")
    page.check("#set-care-role-clinician")
    for area in ("body", "symptoms", "activity"):
        page.uncheck(f"#set-care-{area}")
    page.click("#set-care-invite")
    page.wait_for_selector("#set-care-sent:has-text('Invite sent')", timeout=20000)
    check("[ana] the invite waits with the Clinician role", "Clinician" in text(page, "#set-care-invites"), text(page, "#set-care-invites"))
    page.screenshot(path=str(out / "ana-invite.png"), full_page=True)
    no_overflow(page, "ana invite")


def dee_writes(page: Any, out: Path) -> None:
    open_care(page)
    page.wait_for_selector("#set-care-for-me", timeout=20000)
    question = text(page, "#set-care-for-me")
    check("[dee] the invite says it is Ana's personal app, not a clinic's record", "as a Clinician" in question
          and "not part of a clinic's record" in question, question)
    page.get_by_role("button", name="Accept the invite from ana").click()
    page.wait_for_selector("#set-shared-list", timeout=20000)
    page.get_by_role("button", name="Open what ana shares with you").click()
    page.wait_for_selector("#view-visit:not([hidden])", timeout=20000)
    page.wait_for_selector("#visit-note-actions:not([hidden])", timeout=20000)
    check("[dee] Ana's summary has Write a note", page.is_visible("#visit-write-note"))
    page.click("#visit-write-note")
    page.wait_for_selector("#sheet-note[open]", timeout=10000)
    check("[dee] the sheet fills in the day and the food log", page.input_value("#note-area") == "food"
          and page.input_value("#note-date") == date.today().isoformat(), f"{page.input_value('#note-area')} {page.input_value('#note-date')}")
    check("[dee] the sheet says what a note is not", "not a medical record" in text(page, "#note-what")
          and "nothing about treating a low" in text(page, "#note-what"))
    page.fill("#note-body", "Take 2 units of insulin before lunch")
    page.click("#note-send")
    page.wait_for_selector("#note-error:not([hidden])", timeout=10000)
    check("[dee] a note about insulin is refused with one sentence", "cannot be about lows, insulin or doses" in text(page, "#note-error"),
          text(page, "#note-error"))
    page.fill("#note-body", "Your potassium was lower on the days you swapped the potato for rice. Keep that up.")
    check("[dee] the counter counts characters", "of 1,000 characters" in text(page, "#note-count"), text(page, "#note-count"))
    with page.expect_response(lambda r: r.url.endswith("/notes") and r.request.method == "POST") as sent:
        page.click("#note-send")
    check("[dee] the note is sent", sent.value.status == 201, str(sent.value.status))
    page.wait_for_selector("#sheet-note[open]", state="hidden", timeout=10000)
    page.screenshot(path=str(out / "dee-summary.png"), full_page=True)
    no_overflow(page, "dee summary")
    open_care(page)
    page.get_by_role("button", name="Open ana's trends").click()
    page.wait_for_selector("#view-trends:not([hidden])", timeout=20000)
    check("[dee] Ana's Trends has Write a note", page.is_visible("#trends-write-note"))
    open_care(page)
    page.get_by_role("button", name="Your notes for ana").click()
    page.wait_for_selector("#view-notes:not([hidden]) .note-card", timeout=20000)
    cards = text(page, "#notes-list")
    check("[dee] her Notes for Ana say Not read yet, with Edit and Withdraw", "Not read yet" in cards
          and page.is_visible("#notes-list button:has-text('Edit')") and page.is_visible("#notes-list button:has-text('Withdraw')"), cards)


def ana_reads(page: Any, out: Path) -> None:
    page.goto("/#today")
    page.wait_for_selector("#today-notes:not([hidden])", timeout=30000)
    card = text(page, "#today-notes")
    check("[ana] Today shows 1 new note from dee", "1 new note from dee" in card, card)
    check("[ana] the card sits under the day's alerts", page.evaluate(
        "() => { const a = document.querySelector('#projected-alerts'), c = document.querySelector('#today-notes');"
        " return !!(a.compareDocumentPosition(c) & Node.DOCUMENT_POSITION_FOLLOWING); }"))
    page.screenshot(path=str(out / "ana-today.png"))
    with page.expect_response(lambda r: r.url.endswith("/read") and r.request.method == "POST") as read:
        page.click("#today-notes-read")
    check("[ana] showing the note marks it read", read.value.status == 204, str(read.value.status))
    body = text(page, "#notes-list")
    check("[ana] the note shows who wrote it, what it is about and the text", "dee" in body and "your food log" in body
          and "swapped the potato for rice" in body, body)
    page.screenshot(path=str(out / "ana-notes.png"), full_page=True)
    no_overflow(page, "ana notes")


def ana_replies(page: Any, out: Path) -> None:
    page.get_by_role("button", name="Reply to dee").click()
    page.wait_for_selector("#sheet-note[open]", timeout=10000)
    check("[ana] the reply sheet has only the text", not page.is_visible("#note-area") and "Reply to dee" in text(page, "#sheet-note-title"))
    page.fill("#note-body", "I feel shaky")
    page.click("#note-send")
    page.wait_for_selector("#note-error:not([hidden])", timeout=10000)
    check("[ana] a reply about a low is refused and says to treat it first", "treat it first" in text(page, "#note-error"), text(page, "#note-error"))
    page.screenshot(path=str(out / "ana-reply-sheet.png"))
    page.fill("#note-body", "Thank you. Rice works for me at dinner.")
    page.click("#note-send")
    page.wait_for_selector(".note-reply", timeout=10000)
    check("[ana] her reply shows under the note, not read yet", "You replied" in text(page, ".note-reply") and "Not read yet" in text(page, ".note-reply"),
          text(page, ".note-reply"))
    page.screenshot(path=str(out / "ana-replied.png"), full_page=True)
    no_overflow(page, "ana reply")


def dee_reads_the_reply(page: Any, out: Path) -> None:
    page.goto("/#today")
    page.wait_for_selector("#today-notes:not([hidden])", timeout=30000)
    check("[dee] Today shows 1 new reply from ana", "1 new reply from ana" in text(page, "#today-notes"), text(page, "#today-notes"))
    page.screenshot(path=str(out / "dee-today.png"))
    with page.expect_response(lambda r: r.url.endswith("/read") and r.request.method == "POST") as read:
        page.get_by_role("button", name="Read the reply from ana").click()
    check("[dee] showing the reply marks it read", read.value.status == 204, str(read.value.status))
    check("[dee] the reply shows under the note", "ana replied" in text(page, ".note-reply") and "Rice works for me" in text(page, ".note-reply"),
          text(page, ".note-reply"))
    page.screenshot(path=str(out / "dee-notes.png"), full_page=True)
    no_overflow(page, "dee notes")


def ana_alerts(browser: Any, server: Server, ana: Any, out: Path) -> None:
    """In a window of its own: turning notifications on needs the service worker."""
    ctx = browser.new_context(base_url=server.base, viewport={"width": 375, "height": 850}, permissions=["notifications"])
    ctx.add_cookies([{"name": k, "value": v, "url": server.base} for k, v in ana.cookies().items()])
    ctx.add_init_script(STUB)
    page = ctx.new_page()
    page.goto("/")
    page.wait_for_function("() => navigator.serviceWorker && navigator.serviceWorker.getRegistration().then((r) => !!r)", timeout=30000)
    page.evaluate("() => navigator.serviceWorker.ready.then(() => true)")
    open_care(page)
    page.wait_for_selector("#set-note-alerts", timeout=20000)
    check("[ana] both ways start off, and email waits for an address", not page.is_checked("#set-note-alert-email")
          and not page.is_checked("#set-note-alert-push") and page.is_disabled("#set-note-alert-email")
          and page.is_visible("#set-note-alert-email-hint"))
    page.check("#set-note-alert-push")
    page.wait_for_selector("#set-note-alerts-msg:has-text('Saved')", timeout=15000)
    got = ana.json("GET", "/api/me/notes/alerts")
    check("[ana] one tick turned this device and the alerts on", got["push"] == {"on": True, "available": True, "devices": 1}, json.dumps(got))
    page.locator("#set-note-alerts").scroll_into_view_if_needed()
    page.screenshot(path=str(out / "ana-alerts.png"))
    no_overflow(page, "ana alerts")
    ctx.close()


def swap(ana: Any, dee_page: Any, ana_page: Any, out: Path) -> None:
    day = (date.today() + timedelta(days=1)).isoformat()
    potato = next(f for f in ana.json("GET", "/api/foods?q=potato")["foods"] if "hypo_treatment" not in f["flags"])
    entry = ana.json("POST", "/api/log", {"date": day, "meal": "dinner", "food_id": potato["id"], "servings": 1, "status": "planned"})
    sid = next(s["id"] for s in ana.json("GET", "/api/me/shares")["sharing"])
    ana.json("PUT", f"/api/me/shares/{sid}/switches", {"may_suggest": True})
    page = dee_page
    page.goto("/#plan")
    page.reload()
    page.wait_for_selector("#care-for-select", timeout=20000)
    page.wait_for_function("() => document.querySelectorAll('#care-for-select option').length > 1", timeout=20000)
    page.select_option("#care-for-select", index=1)
    page.wait_for_selector("#care-plan:not([hidden])", timeout=20000)
    if not page.is_visible("#care-plan button:has-text('Suggest a swap')"):
        page.wait_for_selector("#care-plan .care-day-btn", timeout=20000)
        if not page.locator("#care-plan .care-day-btn[aria-label*=' 1 planned']").count():
            page.get_by_role("button", name="Next week").click()  # tomorrow starts a new week
        page.locator("#care-plan .care-day-btn[aria-label*=' 1 planned']").first.click()
    page.wait_for_selector("#care-plan button:has-text('Suggest a swap')", timeout=20000)
    page.get_by_role("button", name=f"Suggest a swap for {potato['name']}").click()
    page.fill("#care-swap-q", "white rice")
    page.wait_for_selector("#care-swap button:has-text('ice, white')", timeout=20000)
    page.locator("#care-swap button:has-text('ice, white')").first.click()
    page.locator("#care-swap").scroll_into_view_if_needed()
    page.screenshot(path=str(out / "dee-swap.png"), full_page=True)
    page.click("#care-swap-send")
    page.wait_for_selector("#care-swap:has-text('day looks with')", timeout=20000)
    page.wait_for_selector("#care-sent:has-text('instead of')", timeout=20000)
    check("[dee] what was sent says what the swap replaces", "instead of" in text(page, "#care-sent"), text(page, "#care-sent"))
    no_overflow(page, "dee swap")
    page = ana_page
    page.goto("/#plan")
    page.reload()
    page.wait_for_selector("button:has-text('Swap it')", timeout=20000)
    page.locator("button:has-text('Swap it')").scroll_into_view_if_needed()
    page.screenshot(path=str(out / "ana-swap.png"))
    no_overflow(page, "ana swap")
    check("[ana] the card says what it would replace", "Instead of: " + potato["name"] in text(page, "#view-plan"), text(page, "#view-plan")[:300])
    page.click("button:has-text('Swap it')")
    page.wait_for_selector("button:has-text('Swap it')", state="detached", timeout=20000)
    plan = ana.json("GET", f"/api/log?date={day}")["entries"]
    check("[ana] the planned food was replaced", len(plan) == 1 and plan[0]["id"] != entry.get("id") and "ice" in plan[0]["food_name"], json.dumps(plan)[:200])


def ana_deletes(page: Any) -> None:
    page.goto("/#visit")
    page.wait_for_selector("#visit-notes-line:not([hidden])", timeout=20000)
    line = text(page, "#visit-notes-line")
    check("[ana] Visit prep says 1 note from your Care team in this period", "1 note from your Care team in this period" in line, line)
    page.emulate_media(media="print")
    check("[ana] the line is not printed", not page.is_visible("#visit-notes-line"))
    page.emulate_media(media="screen")
    page.click("#visit-notes-open")
    page.wait_for_selector("#view-notes:not([hidden]) .note-card", timeout=20000)
    page.get_by_role("button", name="Delete the note from dee").click()
    page.get_by_role("button", name="Delete", exact=True).click()
    page.wait_for_selector("#notes-list:has-text('No notes from your Care team')", timeout=20000)
    check("[ana] Delete removes the note", True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--port", type=int, default=8118)
    parser.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()) / "kh-clinician-notes")
    args = parser.parse_args()
    out = khserver.free_dir(args.out)
    env = {"SHARING_ENABLED": "true", "CARE_NOTES_ENABLED": "true", "HANDBOOK_DIR": str(out / "no-handbook"),
           "PUBLIC_URL": f"http://127.0.0.1:{args.port}", "REMINDERS_ENABLED": "true", "VAPID_SUBJECT": "mailto:admin@example.org",
           "EMAIL_ENABLED": "true", "SMTP_HOST": "127.0.0.1", "SMTP_SECURITY": "none", "SMTP_FROM": "Kidney Health <kidney@example.org>"}
    with FakeSmtp() as smtp, Server(args.port, out / "data", env={**env, "SMTP_PORT": str(smtp.port)}) as server:
        ana = first_admin(server, "ana")
        dee = invite_user(server, ana, "dee")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=khserver.chromium_executable(), args=["--no-sandbox"])
            try:
                a_ctx, a_page, a_errors = context(browser, server, ana, 375, "light")
                d_ctx, d_page, d_errors = context(browser, server, dee, 1280, "dark")
                ana_invites(a_page, out)
                dee_writes(d_page, out)
                notes = ana.json("GET", "/api/me/notes")
                check("[api] Ana has one unread note before she opens the app", notes["unread"] == 1, json.dumps(notes)[:200])
                ana_reads(a_page, out)
                ana_replies(a_page, out)
                dee_reads_the_reply(d_page, out)
                ana_alerts(browser, server, ana, out)
                swap(ana, d_page, a_page, out)
                ana_deletes(a_page)
                sid = dee.json("GET", "/api/shared")["people"][0]["id"]
                check("[api] the note is gone for Dee too", dee.json("GET", f"/api/shared/{sid}/notes")["notes"] == [])
                events = {e["action"] for e in ana.json("GET", "/api/me/activity")["events"]}
                check("[api] Ana's activity has the note written, deleted and Dee's looks",
                      {"care_note.written", "care_note.deleted", "share.viewed", "note_alerts.changed", "suggestion.accepted"} <= events, str(sorted(events)))
                # Ana's refused reply is her one expected 400
                a_errors = [e for e in a_errors if "status of 400" not in e] if sum("status of 400" in e for e in a_errors) == 1 else a_errors
                check("[ana] no console error, page error or dialog", not a_errors, "; ".join(a_errors[:5]))
                # the refused note about insulin is the one expected 400 (the browser logs it as a failed resource)
                d_errors = [e for e in d_errors if "status of 400" not in e] if sum("status of 400" in e for e in d_errors) == 1 else d_errors
                check("[dee] no console error, page error or dialog", not d_errors, "; ".join(d_errors[:5]))
                a_ctx.close()
                d_ctx.close()
            finally:
                browser.close()
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = [n for n, ok, _ in RESULTS if not ok]
    (out / "report.json").write_text(json.dumps({"passed": passed, "failed": failed}, indent=1), encoding="utf-8")
    print(f"{passed} passed, {len(failed)} failed")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
