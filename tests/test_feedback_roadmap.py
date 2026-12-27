"""Report a problem, suggest something, the roadmap and GitHub issues (design note 51; ``app/feedback.py``, schema step 52,
``app/github_issues.py``)."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

import httpx2
import pytest

from app import github_issues
from app.config import ConfigError, GithubIssuesEnv, load_github_issues_env
from app.migrations import m052_feedback_roadmap
from conftest import HTTPS_URL, TestClient, add_user, make_settings, signed_in_client

TOKEN = "github_pat_" + "a" * 40
REPO = "owner/app"
PUBLIC = "140.82.112.6"
ISSUE = "https://github.com/owner/app/issues/7"


def conn_of(client: TestClient) -> sqlite3.Connection:
    conn = sqlite3.connect(client.app.state.settings.db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@dataclass
class FakeGithub:
    status: int = 201
    answer: Any = field(default_factory=lambda: {"html_url": ISSUE, "number": 7})
    calls: list[dict[str, Any]] = field(default_factory=list)

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        self.calls.append({"host": request.headers.get("host"), "path": request.url.path, "headers": dict(request.headers),
                           "body": json.loads(request.content) if request.content else None})
        if request.headers.get("authorization") != f"Bearer {TOKEN}":
            return httpx2.Response(401, json={"message": "Bad credentials"})
        return httpx2.Response(self.status, json=self.answer)


def attach(app: Any, fake: FakeGithub, address: str = PUBLIC) -> FakeGithub:
    client = app.state.github_issues
    client.resolver = lambda host, port: [address]
    client.direct = httpx2.MockTransport(fake.handler)
    client.use_env_proxy = False
    return fake


@pytest.fixture
def admin(tmp_path: Path, foods_json: Path) -> Iterator[TestClient]:
    with signed_in_client(make_settings(tmp_path, foods_json), base_url=HTTPS_URL) as c:
        yield c


@pytest.fixture
def with_issues(tmp_path: Path, foods_json: Path) -> Iterator[TestClient]:
    s = make_settings(tmp_path, foods_json, github_issues=GithubIssuesEnv(token=TOKEN, repo=REPO))
    with signed_in_client(s, base_url=HTTPS_URL) as c:
        yield c


def idea(client: TestClient, title: str = "Weekly shopping list", details: str = "Group by aisle") -> dict[str, Any]:
    r = client.post("/api/feedback", json={"screen": "Plan", "kind": "idea", "title": title, "details": details})
    assert r.status_code == 201, r.text
    return r.json()


def test_anyone_sends_a_problem_or_an_idea_and_sees_only_their_own(admin):
    sam = add_user(admin, "sam")
    ann = add_user(admin, "ann")
    item = idea(sam)
    assert item["kind"] == "idea" and item["title"] == "Weekly shopping list" and item["happened"] == "Group by aisle"
    assert item["status"] == "new" and item["useful"] is None and item["unsafe"] is False
    bug = ann.post("/api/feedback", json={"screen": "Today", "happened": "The scale lost its link", "unsafe": True})
    assert bug.status_code == 201 and bug.json()["kind"] == "bug"
    assert [f["id"] for f in sam.get("/api/feedback").json()["feedback"]] == [item["id"]]
    assert [f["id"] for f in ann.get("/api/feedback").json()["feedback"]] == [bug.json()["id"]]
    assert sam.post("/api/feedback", json={"screen": "Plan", "kind": "idea", "details": "no title"}).status_code == 400
    assert sam.post("/api/feedback", json={"screen": "Plan", "kind": "idea", "title": "x" * 121}).status_code == 400
    assert sam.post("/api/feedback", json={"screen": "Plan", "kind": "wish", "title": "x"}).status_code == 400
    one_line = idea(sam, title="Two\nlines\there")
    assert one_line["title"] == "Two lines here"


def test_admin_accepts_and_the_roadmap_shows_titles_only(admin):
    sam = add_user(admin, "sam")
    ann = add_user(admin, "ann")
    item = idea(sam)
    bug = ann.post("/api/feedback", json={"screen": "Today", "happened": "My potassium was 5.9 and the bar stayed green"}).json()
    assert sam.get("/api/feedback/roadmap").json() == {"items": []}
    # A problem needs a title before it is accepted, because everyone sees the title.
    r = admin.patch(f"/api/admin/feedback/{bug['id']}", json={"status": "accepted"})
    assert r.status_code == 400 and "title" in r.json()["detail"]
    r = admin.patch(f"/api/admin/feedback/{bug['id']}", json={"status": "accepted", "title": "Potassium bar colour is wrong",
                                                              "admin_note": "Thanks, fixing it."})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "accepted" and r.json()["admin_note"] == "Thanks, fixing it."
    assert admin.patch(f"/api/admin/feedback/{item['id']}", json={"status": "accepted"}).status_code == 200
    road = sam.get("/api/feedback/roadmap").json()["items"]
    assert {i["title"] for i in road} == {"Weekly shopping list", "Potassium bar colour is wrong"}
    assert all(set(i) == {"id", "kind", "title", "status", "votes", "voted", "mine"} for i in road)
    assert "5.9" not in json.dumps(road) and "ann" not in json.dumps(road)
    mine = {i["id"]: i["mine"] for i in road}
    assert mine == {item["id"]: True, bug["id"]: False}
    # The person sees the status and the note on their own.
    assert ann.get("/api/feedback").json()["feedback"][0]["admin_note"] == "Thanks, fixing it."
    with conn_of(admin) as conn:
        rows = conn.execute("SELECT details_json FROM audit_log WHERE action = 'feedback.changed'").fetchall()
    assert len(rows) == 2 and "5.9" not in rows[0]["details_json"] and "fixing" not in rows[0]["details_json"]


def test_votes_once_each_not_your_own_and_only_accepted(admin):
    sam = add_user(admin, "sam")
    ann = add_user(admin, "ann")
    item = idea(sam)
    assert ann.post(f"/api/feedback/{item['id']}/vote").status_code == 404  # still new
    admin.patch(f"/api/admin/feedback/{item['id']}", json={"status": "accepted"})
    assert sam.post(f"/api/feedback/{item['id']}/vote").status_code == 409
    assert ann.post(f"/api/feedback/{item['id']}/vote").json() == {"votes": 1, "voted": True}
    assert ann.post(f"/api/feedback/{item['id']}/vote").json() == {"votes": 1, "voted": True}
    assert admin.post(f"/api/feedback/{item['id']}/vote").json()["votes"] == 2
    road = ann.get("/api/feedback/roadmap").json()["items"]
    assert road[0]["votes"] == 2 and road[0]["voted"] is True
    assert sam.get("/api/feedback").json()["feedback"][0]["votes"] == 2
    assert ann.delete(f"/api/feedback/{item['id']}/vote").json() == {"votes": 1, "voted": False}
    admin.patch(f"/api/admin/feedback/{item['id']}", json={"status": "done"})
    assert ann.post(f"/api/feedback/{item['id']}/vote").status_code == 404  # done: no more +1s
    road = ann.get("/api/feedback/roadmap").json()["items"]
    assert road[0]["status"] == "done"
    assert ann.post("/api/feedback/999999/vote").status_code == 404


def test_roadmap_orders_accepted_by_votes_then_done(admin):
    sam = add_user(admin, "sam")
    ann = add_user(admin, "ann")
    a, b, c = idea(sam, "A"), idea(sam, "B"), idea(sam, "C")
    for x, st in ((a, "accepted"), (b, "accepted"), (c, "done")):
        admin.patch(f"/api/admin/feedback/{x['id']}", json={"status": st})
    ann.post(f"/api/feedback/{b['id']}/vote")
    assert [i["title"] for i in sam.get("/api/feedback/roadmap").json()["items"]] == ["B", "A", "C"]


def test_admin_filters_edits_and_deletes_done_and_declined(admin):
    sam = add_user(admin, "sam")
    a, b = idea(sam, "A"), idea(sam, "B")
    bug = sam.post("/api/feedback", json={"screen": "Today", "happened": "x"}).json()
    admin.patch(f"/api/admin/feedback/{a['id']}", json={"status": "declined", "admin_note": "Not now"})
    r = admin.patch(f"/api/admin/feedback/{b['id']}", json={"title": "B, clearer", "details": "Better words"})
    assert r.json()["title"] == "B, clearer" and r.json()["happened"] == "Better words"
    assert admin.patch(f"/api/admin/feedback/{b['id']}", json={"title": ""}).status_code == 400  # an idea keeps a title
    assert admin.patch(f"/api/admin/feedback/{bug['id']}", json={"details": ""}).status_code == 400
    assert admin.patch(f"/api/admin/feedback/{a['id']}", json={"status": "maybe"}).status_code == 400
    ideas = admin.get("/api/admin/feedback", params={"state": "all", "kind": "idea"}).json()["feedback"]
    assert {f["title"] for f in ideas} == {"A", "B, clearer"}
    declined = admin.get("/api/admin/feedback", params={"status": "declined"}).json()
    assert [f["id"] for f in declined["feedback"]] == [a["id"]] and declined["counts"]["declined"] == 1
    assert [f["id"] for f in admin.get("/api/admin/feedback", params={"state": "done"}).json()["feedback"]] == [a["id"]]
    assert admin.request("DELETE", "/api/admin/feedback/done").json() == {"deleted": 1}
    assert sam.patch(f"/api/admin/feedback/{b['id']}", json={"status": "accepted"}).status_code == 403


def test_deleting_an_account_takes_new_items_and_keeps_the_roadmap_without_a_name(admin):
    sam = add_user(admin, "sam")
    ann = add_user(admin, "ann")
    kept, gone = idea(sam, "Kept"), idea(sam, "Gone")
    admin.patch(f"/api/admin/feedback/{kept['id']}", json={"status": "accepted"})
    ann.post(f"/api/feedback/{kept['id']}/vote")
    with conn_of(admin) as conn:
        conn.execute("DELETE FROM users WHERE username = 'ann'")
        assert conn.execute("SELECT COUNT(*) FROM feedback_votes").fetchone()[0] == 0  # ann's +1 goes with her
        conn.execute("DELETE FROM users WHERE username = 'sam'")
        rows = conn.execute("SELECT id, username, user_id FROM feedback").fetchall()
    assert [(r["id"], r["username"], r["user_id"]) for r in rows] == [(kept["id"], "deleted account", None)]
    assert gone["id"] not in [i["id"] for i in admin.get("/api/feedback/roadmap").json()["items"]]


def test_step_52_marks_old_done_rows_done_and_runs_twice(tmp_path: Path):
    conn = sqlite3.connect(tmp_path / "x.db")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, is_test_account INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE feedback (id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
          username TEXT NOT NULL, screen TEXT NOT NULL, trying TEXT NOT NULL, happened TEXT NOT NULL, useful TEXT,
          unsafe INTEGER NOT NULL DEFAULT 0, app_version TEXT NOT NULL, created_at TEXT NOT NULL, done_at TEXT, done_by INTEGER);
        INSERT INTO feedback (username, screen, trying, happened, app_version, created_at, done_at)
          VALUES ('t', 'Today', '', 'a', '1', '2026-01-01', NULL), ('t', 'Today', '', 'b', '1', '2026-01-02', '2026-01-03');
    """)
    m052_feedback_roadmap.migrate(conn)
    m052_feedback_roadmap.migrate(conn)
    rows = conn.execute("SELECT kind, status, updated_at FROM feedback ORDER BY id").fetchall()
    assert [tuple(r) for r in rows] == [("bug", "new", "2026-01-01"), ("bug", "done", "2026-01-03")]


# --------------------------------------------------------------------------- GitHub issues


def test_issue_is_opened_with_only_the_text_the_admin_saw(with_issues):
    fake = attach(with_issues.app, FakeGithub())
    sam = add_user(with_issues, "sam")
    bug = sam.post("/api/feedback", json={"screen": "Today", "trying": "Weigh soup", "happened": "Scale stuck at 0"}).json()
    listed = with_issues.get("/api/admin/feedback").json()
    assert listed["github_issues"] is True
    preview = listed["feedback"][0]["issue_preview"]
    assert preview["title"] == "Scale stuck at 0" and "Trying to: Weigh soup" in preview["text"] and "Screen: Today" in preview["text"]
    r = with_issues.patch(f"/api/admin/feedback/{bug['id']}", json={"status": "accepted", "title": "Scale stays at 0",
                                                                    "open_issue": True})
    assert r.status_code == 200, r.text
    assert r.json()["issue_url"] == ISSUE and "issue_preview" not in r.json()
    call = fake.calls[0]
    assert call["host"] == "api.github.com" and call["path"] == f"/repos/{REPO}/issues"
    assert call["body"]["title"] == "Scale stays at 0" and call["body"]["labels"] == ["from-app"]
    assert "sam" not in json.dumps(call["body"]) and call["body"]["body"].startswith(preview["text"])
    assert sam.get("/api/feedback").json()["feedback"][0]["issue_url"] == ISSUE
    again = with_issues.patch(f"/api/admin/feedback/{bug['id']}", json={"open_issue": True})
    assert again.status_code == 409 and len(fake.calls) == 1


def test_links_go_to_github_without_their_tracking_codes(with_issues):
    """A link from a newsletter names its reader: "?hid=…" is a code made from their email address."""
    said = "Won't find it https://food.example.com/recipe/1/soup/?hid=5437&utm_source=x#top and http://a.example/b?c"
    with_issues.post("/api/feedback", json={"screen": "Add", "happened": said})
    text = with_issues.get("/api/admin/feedback").json()["feedback"][0]
    assert text["happened"] == said
    assert "Won't find it https://food.example.com/recipe/1/soup/ and http://a.example/b\n" in text["issue_preview"]["text"]
    assert "hid=" not in text["issue_preview"]["title"]


def test_issue_failures_keep_the_change_and_say_why(with_issues):
    attach(with_issues.app, FakeGithub(status=403, answer={"message": "nope"}))
    item = idea(add_user(with_issues, "sam"))
    r = with_issues.patch(f"/api/admin/feedback/{item['id']}", json={"status": "accepted", "open_issue": True})
    assert r.status_code == 503 and "Issues read and write" in r.json()["detail"]
    assert with_issues.get("/api/admin/feedback").json()["feedback"][0]["status"] == "accepted"
    attach(with_issues.app, FakeGithub(answer={"html_url": "https://evil.example/x"}))
    r = with_issues.patch(f"/api/admin/feedback/{item['id']}", json={"open_issue": True})
    assert r.status_code == 503
    attach(with_issues.app, FakeGithub(), address="10.0.0.5")  # a private address is refused
    r = with_issues.patch(f"/api/admin/feedback/{item['id']}", json={"open_issue": True})
    assert r.status_code == 503 and "refused the address" in r.json()["detail"]


def test_issue_is_off_without_token_and_repo(admin):
    item = idea(add_user(admin, "sam"))
    r = admin.patch(f"/api/admin/feedback/{item['id']}", json={"open_issue": True})
    assert r.status_code == 503 and r.json()["detail"] == "Sending reports to GitHub is not set up on this server yet."
    listed = admin.get("/api/admin/feedback").json()  # the text is still there to copy
    assert listed["github_issues"] is False and "Group by aisle" in listed["feedback"][0]["issue_preview"]["text"]


def test_github_issues_env(tmp_path: Path):
    assert load_github_issues_env({}) == GithubIssuesEnv()
    assert not load_github_issues_env({"GITHUB_ISSUES_REPO": REPO}).enabled
    path = tmp_path / "t"
    path.write_text(TOKEN + "\n", encoding="utf-8")
    env = load_github_issues_env({"GITHUB_ISSUES_TOKEN_FILE": str(path), "GITHUB_ISSUES_REPO": REPO})
    assert env.enabled and env.token == TOKEN and TOKEN not in repr(env)
    for bad in ("owner", "owner/app/x", "https://github.com/owner/app", "-x/app", "owner/.."):
        with pytest.raises(ConfigError):
            load_github_issues_env({"GITHUB_ISSUES_REPO": bad})
    with pytest.raises(ConfigError):
        load_github_issues_env({"GITHUB_ISSUES_TOKEN": "two words"})


def test_issue_request_body_carries_nothing_about_the_person():
    body = github_issues.request_body("idea", "  A title ", "Some text", "0.29.0")
    assert body == {"title": "A title", "body": "Some text\n\n---\nIdea sent from the app, version 0.29.0.", "labels": ["from-app"]}
