"""Screenshots sent with feedback (design note 51; ``app/feedback.py``, schema step 67): who can open one, what is kept of it,
when it is deleted, and that it never leaves the server."""
from __future__ import annotations

import base64
import json
import sqlite3
from pathlib import Path

import pytest

from app import feedback
from app.migrations import m067_feedback_screenshots as m067
from conftest import TestClient, add_user
from test_feedback_roadmap import FakeGithub, admin, attach, conn_of, with_issues  # noqa: F401  (two are fixtures)
from test_imagecheck import load, with_size

EXIF = b"\xff\xe1\x00\x10Exif\x00\x00GPS-HERE"
PICTURE = load("gray.jpg")
STATIC = Path(__file__).resolve().parents[1] / "app" / "static"


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def report(client: TestClient, n: int = 1, **extra) -> dict:
    r = client.post("/api/feedback", json={"screen": "Today", "happened": "It froze", "screenshots": [b64(PICTURE)] * n, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def kept(client: TestClient) -> int:
    with conn_of(client) as conn:
        return conn.execute("SELECT COUNT(*) FROM feedback_screenshots").fetchone()[0]


def test_only_the_sender_and_admins_open_a_screenshot(admin):  # noqa: F811
    sam, ann = add_user(admin, "sam"), add_user(admin, "ann")
    item = report(sam, 2)
    assert len(item["screenshots"]) == 2
    n = item["screenshots"][0]["id"]
    path = f"/api/feedback/{item['id']}/screenshots/{n}"
    mine = sam.get(path)
    assert mine.status_code == 200 and base64.b64decode(mine.json()["jpeg"]).startswith(b"\xff\xd8\xff")
    assert mine.headers["cache-control"] == "no-store"
    assert ann.get(path).status_code == 404 and ann.request("DELETE", path).status_code == 404
    assert ann.get(f"/api/admin{path[4:]}").status_code == 403
    assert admin.get(path).status_code == 404  # an admin uses the admin route
    assert admin.get(f"/api/admin{path[4:]}").status_code == 200
    other = report(ann)
    assert sam.get(f"/api/feedback/{other['id']}/screenshots/{n}").status_code == 404  # the picture of another item
    assert admin.get(f"/api/admin/feedback/{other['id']}/screenshots/{n}").status_code == 404
    left = sam.request("DELETE", path)
    assert left.status_code == 200 and [s["id"] for s in left.json()["screenshots"]] == [item["screenshots"][1]["id"]]
    assert sam.get(path).status_code == 404 and sam.get("/api/feedback").json()["feedback"][0]["happened"] == "It froze"


def test_a_screenshot_is_checked_and_loses_its_hidden_data(admin):  # noqa: F811
    sam = add_user(admin, "sam")
    raw = PICTURE[:2] + EXIF + PICTURE[2:]
    item = report(sam, 0, screenshots=[b64(raw)])
    got = base64.b64decode(sam.get(f"/api/feedback/{item['id']}/screenshots/{item['screenshots'][0]['id']}").json()["jpeg"])
    assert b"Exif" in raw and b"Exif" not in got
    for bad in ("not base64!", b64(b"<svg onload=alert(1)>" * 4), b64(b"\x89PNG\r\n\x1a\n" + b"0" * 60)):
        r = sam.post("/api/feedback", json={"screen": "Today", "happened": "x", "screenshots": [bad]})
        assert r.status_code in (415, 422), r.text
    r = sam.post("/api/feedback", json={"screen": "Today", "happened": "x", "screenshots": [b64(raw)] * 4})
    assert r.status_code == 400
    r = sam.post("/api/feedback", json={"screen": "Today", "happened": "x", "screenshots": ["A" * 1_300_000]})
    assert r.status_code == 400
    assert len(sam.get("/api/feedback").json()["feedback"]) == 1  # nothing was kept of the refused ones


def test_three_full_size_screenshots_fit_one_request(admin):  # noqa: F811
    sam = add_user(admin, "sam")
    assert feedback.MAX_SHOTS_WITH_REPORT * (feedback.MAX_SHOT_BYTES * 4 // 3 + 8) + 20_000 < admin.app.state.settings.max_image_bytes
    r = sam.post("/api/feedback", json={"screen": "Today", "happened": "x", "screenshots": [b64(b"\0" * feedback.MAX_SHOT_BYTES)] * 3})
    assert r.status_code == 415, r.text[:200]  # read and refused as no picture, not as too large


def picture(n: int) -> str:
    """The same picture with another width written in it, so each counts as its own."""
    return b64(with_size(PICTURE, 40 + n, 40))


def test_ten_go_one_at_a_time_and_a_repeat_is_kept_once(admin):  # noqa: F811
    sam, ann = add_user(admin, "sam"), add_user(admin, "ann")
    limits = sam.get("/api/feedback").json()
    assert (limits["max_screenshots"], limits["max_screenshots_total"]) == (3, 10)
    item = report(sam, 0)
    path = f"/api/feedback/{item['id']}/screenshots"
    for n in range(10):
        r = sam.post(path, json={"screenshot": picture(n)})
        assert r.status_code == 201 and len(r.json()["screenshots"]) == n + 1, r.text
    again = sam.post(path, json={"screenshot": picture(4)})  # its first answer was lost, so the app sends it again
    assert again.status_code == 201 and len(again.json()["screenshots"]) == 10
    full = sam.post(path, json={"screenshot": picture(10)})
    assert full.status_code == 409 and full.json()["reason"] == "full" and kept(admin) == 10
    assert ann.post(path, json={"screenshot": picture(1)}).status_code == 404
    assert admin.post(path, json={"screenshot": picture(1)}).status_code == 404  # not even an admin adds to someone's report
    assert sam.post(path, json={"screenshot": b64(b"\x89PNG" + b"0" * 60)}).status_code == 415


def test_a_closed_report_takes_no_more_and_a_full_server_says_so(admin, monkeypatch):  # noqa: F811
    sam = add_user(admin, "sam")
    item = report(sam, 0)
    path = f"/api/feedback/{item['id']}/screenshots"
    monkeypatch.setattr(feedback, "MAX_SHOTS_KEPT_BYTES", 10)
    assert sam.post(path, json={"screenshot": b64(PICTURE)}).json()["reason"] == "server_full"
    monkeypatch.undo()
    admin.patch(f"/api/admin/feedback/{item['id']}", json={"done": True})
    closed = sam.post(path, json={"screenshot": b64(PICTURE)})
    assert closed.status_code == 409 and closed.json()["reason"] == "closed" and kept(admin) == 0


def test_done_and_not_planned_delete_the_screenshots(admin):  # noqa: F811
    sam = add_user(admin, "sam")
    a, b, c = report(sam, 2), report(sam), report(sam)
    admin.patch(f"/api/admin/feedback/{a['id']}", json={"status": "accepted", "title": "Freezes"})
    assert kept(admin) == 4
    assert admin.patch(f"/api/admin/feedback/{a['id']}", json={"done": True}).json()["screenshots"] == []
    admin.patch(f"/api/admin/feedback/{b['id']}", json={"status": "declined"})
    assert kept(admin) == 1 and sam.get("/api/feedback").json()["feedback"][0]["screenshots"] == c["screenshots"]


def test_a_screenshot_goes_with_the_account_even_when_the_item_stays(admin):  # noqa: F811
    sam = add_user(admin, "sam")
    item = report(sam)
    admin.patch(f"/api/admin/feedback/{item['id']}", json={"status": "accepted", "title": "Freezes"})
    with conn_of(admin) as conn:
        conn.execute("DELETE FROM users WHERE username = 'sam'")
        assert conn.execute("SELECT username FROM feedback").fetchall()[0][0] == "deleted account"
    assert kept(admin) == 0


def test_it_never_reaches_github_the_roadmap_or_the_csv(with_issues):  # noqa: F811
    client, github = with_issues, attach(with_issues.app, FakeGithub())
    item = report(client, 2)
    shot = client.get(f"/api/feedback/{item['id']}/screenshots/{item['screenshots'][0]['id']}").json()["jpeg"]
    preview = client.get("/api/admin/feedback").json()["feedback"][0]["issue_preview"]["text"]
    assert preview.endswith("2 screenshots are kept in the app.")
    client.patch(f"/api/admin/feedback/{item['id']}", json={"status": "accepted", "title": "Freezes", "open_issue": True})
    sent = json.dumps(github.calls)
    assert "2 screenshots are kept in the app." in sent and shot[:40] not in sent and "/screenshots/" not in sent
    assert "screenshot" not in client.get("/api/feedback/roadmap").text and "screenshot" not in client.get("/api/admin/feedback.csv").text


def test_a_full_server_still_takes_the_text(admin, monkeypatch):  # noqa: F811
    monkeypatch.setattr(feedback, "MAX_SHOTS_KEPT_BYTES", 10)
    r = admin.post("/api/feedback", json={"screen": "Today", "happened": "x", "screenshots": [b64(PICTURE)]})
    assert r.status_code == 409 and "send the text" in r.json()["detail"]
    assert report(admin, 0)["screenshots"] == []


def test_the_step_runs_twice():
    conn = sqlite3.connect(":memory:")
    m067.migrate(conn)
    m067.migrate(conn)
    assert conn.execute("SELECT COUNT(*) FROM feedback_screenshots").fetchone()[0] == 0


@pytest.mark.parametrize("name", ["js/views/recipe_edit.js", "js/views/make.js", "js/views/feedback.js"])
def test_no_picture_is_shown_from_a_data_address(name):
    """The page's rules (img-src 'self' blob:) refuse data: pictures: the recipe editor's photo did not show until 0.35."""
    assert "data:image" not in (STATIC / name).read_text(encoding="utf-8")


def test_the_sheet_offers_saved_pictures_and_says_who_sees_them():
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    pick = index[index.index('id="feedback-shot-pick"') - 30:][:200]
    assert 'accept="image/*"' in pick and "capture" not in pick
    assert "Up to 10. Only you and the admins can see these. Check that nothing private shows." in index


def test_the_page_sends_the_report_first_and_then_each_picture():
    page = (STATIC / "js" / "views" / "feedback.js").read_text(encoding="utf-8")
    send = page[page.index("async function send(e)"):page.index("function setup()")]
    assert send.index("await A.send(body)") < send.index("await A.addShot(")
    assert "Send the rest" in page and "left.shift();" in send  # what failed can be sent again without writing it all again
    assert "max_screenshots_total" in page
