"""The offline audit's fixes (ARCHITECTURE.md "M2: the offline outbox"; design note 02 R5).

* One person per page: a request with ``X-Expected-User`` whose session is someone else's is refused with 409
  ``user_changed`` and changes nothing; the page (js/core.js) sends it and reloads on that answer; the outbox checks the
  session before every run and tells the other tabs on sign-in and sign-out.
* The queue logic in Node (tests/js/offline_fixes.test.mjs): the session check, offline Today equal to the server's, a lost
  answer to the person's own change, the batch timeout, what "Clear offline data" counts.
* Signing out without a connection says so.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from conftest import DAY, find_food, log_food

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "app" / "static" / "js"


def test_the_queue_logic_in_node():
    assert shutil.which("node"), "Node.js is required for the outbox checks"
    result = subprocess.run(["node", str(Path(__file__).parent / "js" / "offline_fixes.test.mjs")], capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "checks passed" in result.stdout


# --------------------------------------------------------------------------- the server: X-Expected-User


def test_a_page_of_another_person_is_refused_and_changes_nothing(https_client):
    from conftest import add_user

    me = https_client.get("/api/me").json()
    other = add_user(https_client, "robin")
    other_id = other.get("/api/me").json()["id"]
    assert other_id != me["id"]
    log_food(other, "banana", note="robin's own note")
    # A page opened for the admin, whose browser is now signed in as robin: nothing of robin's is read or written.
    stale = {"X-Expected-User": str(me["id"])}
    day = other.get("/api/log", params={"date": DAY}, headers=stale)
    assert day.status_code == 409
    assert day.json()["user_changed"] is True
    assert "robin's own note" not in day.text
    food = find_food(other, "apple")
    write = other.post("/api/log", json={"date": DAY, "meal": "snack", "food_id": food["id"]}, headers=stale)
    assert write.status_code == 409
    assert len(other.get("/api/log", params={"date": DAY}).json()["entries"]) == 1
    # Its own id, or no header at all: as before.
    assert other.get("/api/log", params={"date": DAY}, headers={"X-Expected-User": str(other_id)}).status_code == 200
    assert other.get("/api/log", params={"date": DAY}).status_code == 200
    # The sign-in routes never look at it: they are how a page learns who is signed in.
    status = other.get("/api/auth/status", headers=stale)
    assert status.status_code == 200 and status.json()["user"]["id"] == other_id


def test_signed_out_is_still_a_401(anon_client):
    assert anon_client.get("/api/log", params={"date": DAY}, headers={"X-Expected-User": "1"}).status_code == 401


# --------------------------------------------------------------------------- the page


def test_the_page_sends_its_person_and_reloads_on_a_change():
    core = (STATIC / "core.js").read_text(encoding="utf-8")
    assert "'X-Expected-User': String(state.me.id)" in core
    assert "!String(path).startsWith('/api/auth/')" in core
    assert "err.status === 409 && data.user_changed" in core
    assert "KH.auth.onUserChanged(err)" in core


def test_the_outbox_checks_the_session_and_tells_the_other_tabs():
    offline = (STATIC / "offline.js").read_text(encoding="utf-8")
    assert "const who = await sessionCheck();" in offline
    assert "new BroadcastChannel('kdl-session')" in offline
    assert "row.user_id === uid ? Object.assign(row, { sent: true })" in offline  # never another person's row
    auth = (STATIC / "views" / "auth.js").read_text(encoding="utf-8")
    assert "KH.offline.signedIn(user)" in auth
    assert "KH.offline.signedOut(who)" in auth


def test_signing_out_without_a_connection_says_so():
    auth = (STATIC / "views" / "auth.js").read_text(encoding="utf-8")
    assert "'Signing out needs a connection to your server.'" in auth
    assert "if (err.status === 0) { toast(SIGN_OUT_OFFLINE, 'error'); return false; }" in auth


def test_clear_offline_data_names_everything_it_would_lose():
    settings = (STATIC / "views" / "settings.js").read_text(encoding="utf-8")
    assert "await KH.offline.lossText()" in settings
    offline = (STATIC / "offline.js").read_text(encoding="utf-8")
    assert "return c.pending + c.failed + c.conflict;" in offline
    assert "for you to choose which version to keep" in offline
