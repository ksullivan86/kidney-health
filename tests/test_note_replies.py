"""The person answers a note (design note 37 phase 2a; ``app/care_notes.py``) and schema step 64.

Covered: a reply to a note that was read, what each side sees, marking it read, changing it only while unread, deleting it, the
text check and its words for a low, the limits, who a reply reaches (never someone else, never after the share ends), deleting the
note or either account, the export, the activity rows without the text, and the rebuilt table keeping every note.
"""
from __future__ import annotations

import sqlite3
from typing import Any

import pytest

from app import care_notes, db, migrations, sharing
from app.migrations import m064_note_replies as m064
from conftest import USER_PASSWORD, TestClient, insert_users
from test_care_notes import NOW, clinician, mine, tag, write
from test_care_notes import team as team  # noqa: F401 - a fixture
from test_care_team import uid
from test_sharing import audit_rows
from test_sharing import db as open_db

SAFE = "Rice worked well. I will bring the lab results."


def read_note(owner: TestClient, member: TestClient, sid: int, body: str = "How did the rice go?") -> dict[str, Any]:
    note = write(member, sid, body)
    assert owner.post(f"/api/me/notes/{note['id']}/read", headers=tag(note)).status_code == 204
    return note


def reply(owner: TestClient, note: dict[str, Any], body: str = SAFE) -> dict[str, Any]:
    r = owner.post(f"/api/me/notes/{note['id']}/replies", json={"body": body})
    assert r.status_code == 201, r.text
    return r.json()


def test_a_reply_reaches_the_writer_and_is_fixed_once_read(team):
    ana, sam, _ = team
    sid = clinician(ana, sam)
    note = write(sam, sid)
    url = f"/api/me/notes/{note['id']}/replies"
    r = ana.post(url, json={"body": SAFE})
    assert r.status_code == 409 and r.json()["detail"] == "Read the note first."
    ana.post(f"/api/me/notes/{note['id']}/read", headers=tag(note))
    assert mine(ana)["notes"][0]["can_reply"] is True and mine(ana)["notes"][0]["replies"] == []
    got = reply(ana, note, f"  {SAFE}\r\n")
    assert got["body"] == SAFE and got["version"] == 1 and got["read_at"] is None
    # each side sees it under the note, and it is never a note of its own
    hers = mine(ana)
    assert hers["unread"] == 0 and [n["id"] for n in hers["notes"]] == [note["id"]] and hers["notes"][0]["replies"] == [got]
    his = sam.get(f"/api/shared/{sid}/notes").json()["notes"]
    assert [n["id"] for n in his] == [note["id"]] and his[0]["replies"] == [got]
    assert mine(sam)["new_replies"] == [{"share_id": sid, "name": "admin", "count": 1}] and mine(sam)["notes"] == []
    # changed while unread: the version counts for both sides
    assert ana.put(f"{url}/{got['id']}", json={"body": "Rice again."}).status_code == 428
    new = ana.put(f"{url}/{got['id']}", json={"body": "Rice again."}, headers=tag(got)).json()
    assert new["version"] == 2 and new["edited_at"]
    assert ana.put(f"{url}/{got['id']}", json={"body": "Old"}, headers=tag(got)).status_code == 412
    seen = f"/api/shared/{sid}/notes/{note['id']}/replies/{got['id']}/read"
    assert sam.post(seen).status_code == 428
    stale = sam.post(seen, headers=tag(got))
    assert stale.status_code == 412 and stale.json()["current"]["body"] == "Rice again."
    assert sam.post(seen, headers=tag(new)).status_code == 204
    assert sam.post(seen, headers=tag(new)).status_code == 204  # already read
    assert mine(sam)["new_replies"] == [] and mine(ana)["notes"][0]["replies"][0]["read_at"]
    late = ana.put(f"{url}/{got['id']}", json={"body": "Too late"}, headers=tag(new))
    assert late.status_code == 409 and late.json()["detail"] == "sam has read this reply. Write a new one instead."
    # a second reply, and deleting works read or not
    second = reply(ana, note, "One more thing.")
    assert [x["id"] for x in mine(ana)["notes"][0]["replies"]] == [got["id"], second["id"]]
    for x in (got, second):
        assert ana.delete(f"{url}/{x['id']}").status_code == 204
    assert ana.delete(f"{url}/{got['id']}").status_code == 404
    assert sam.get(f"/api/shared/{sid}/notes").json()["notes"][0]["replies"] == []


@pytest.mark.parametrize("text, why", [
    ("", care_notes.REPLY_EMPTY), ("  \n ", care_notes.REPLY_EMPTY), ("x" * 1001, care_notes.REPLY_TOO_LONG),
    ("Should I take 2 units?", care_notes.REPLY_REFUSED.format("sam")),
    ("I had a low last night", care_notes.REPLY_LOW.format("sam")),
    (SAFE, None), ("x" * 1000, None),
])
def test_the_text_check(team, text, why):
    ana, sam, _ = team
    note = read_note(ana, sam, clinician(ana, sam))
    r = ana.post(f"/api/me/notes/{note['id']}/replies", json={"body": text})
    assert (r.status_code, r.json().get("detail")) == ((201, None) if why is None else (400, why))
    assert care_notes.REPLY_LOW.endswith("If you are low now, treat it first.")


def test_the_limits(team, fake_clock):
    ana, sam, _ = team
    note = read_note(ana, sam, clinician(ana, sam))
    url = f"/api/me/notes/{note['id']}/replies"
    first = reply(ana, note)
    assert ana.delete(f"{url}/{first['id']}").status_code == 204  # still counts
    for i in range(care_notes.MAX_PER_DAY - 1):
        reply(ana, note, f"Reply {i}")
    r = ana.post(url, json={"body": SAFE})
    assert r.status_code == 429 and r.json()["detail"] == care_notes.REPLIES_TODAY.format("sam")
    fake_clock.advance(hours=25)
    reply(ana, note)
    with open_db(ana) as conn:
        kept = conn.execute("SELECT COUNT(*) FROM care_notes").fetchone()[0]
        conn.executemany("INSERT INTO care_notes (owner_user_id, author_user_id, author_name, body, created_at) VALUES (?, ?, 'sam', 'x', ?)",
                         [(uid(ana), uid(sam), NOW)] * (care_notes.MAX_KEPT - kept))
        conn.commit()
    r = ana.post(url, json={"body": SAFE})
    assert r.status_code == 409 and r.json()["detail"] == care_notes.REPLIES_KEPT


def test_a_reply_is_only_for_the_notes_writer(team):
    ana, sam, kim = team
    sid = clinician(ana, sam)
    kims = clinician(ana, kim, username="kim")
    note = read_note(ana, sam, sid)
    other = read_note(ana, kim, kims, "A note from Kim")
    got = reply(ana, note)
    url = f"/api/me/notes/{note['id']}/replies"
    assert kim.get(f"/api/shared/{kims}/notes").json()["notes"][0]["replies"] == [] and mine(kim)["new_replies"] == []
    for r in (kim.post(url, json={"body": "x"}), sam.post(url, json={"body": "x"}), sam.put(f"{url}/{got['id']}", json={"body": "x"}, headers=tag(got)),
              sam.delete(f"{url}/{got['id']}"), kim.delete(f"{url}/{got['id']}"), ana.delete(f"/api/me/notes/{other['id']}/replies/{got['id']}"),
              kim.post(f"/api/shared/{kims}/notes/{note['id']}/replies/{got['id']}/read", headers=tag(got)),
              kim.post(f"/api/shared/{kims}/notes/{other['id']}/replies/{got['id']}/read", headers=tag(got)),
              kim.post(f"/api/shared/{sid}/notes/{note['id']}/replies/{got['id']}/read", headers=tag(got)),
              # a reply is not a note: no note route finds it, for either side
              ana.delete(f"/api/me/notes/{got['id']}"), ana.post(f"/api/me/notes/{got['id']}/read", headers=tag(got)),
              ana.post(f"/api/me/notes/{got['id']}/replies", json={"body": "x"}), sam.delete(f"/api/shared/{sid}/notes/{got['id']}"),
              sam.put(f"/api/shared/{sid}/notes/{got['id']}", json={"body": "x"}, headers=tag(got))):
        assert r.status_code == 404, r.text
    assert mine(ana)["notes"][1]["replies"] == [got]


@pytest.mark.parametrize("how", ["ends", "switch"])
def test_no_reply_once_the_writer_cannot_read_it(team, how):
    ana, sam, _ = team
    sid = clinician(ana, sam)
    note = read_note(ana, sam, sid)
    got = reply(ana, note)
    if how == "ends":
        assert ana.delete(f"/api/me/shares/{sid}").status_code == 204
    else:
        assert ana.put(f"/api/me/shares/{sid}/switches", json={"may_note": False}).status_code == 200
    assert mine(ana)["notes"][0]["can_reply"] is False and mine(sam)["new_replies"] == []
    url = f"/api/me/notes/{note['id']}/replies"
    for r in (ana.post(url, json={"body": SAFE}), ana.put(f"{url}/{got['id']}", json={"body": "Changed"}, headers=tag(got))):
        assert r.status_code == 409 and r.json()["detail"] == care_notes.NOT_REACHED.format("sam")
    r = sam.post(f"/api/shared/{sid}/notes/{note['id']}/replies/{got['id']}/read", headers=tag(got))
    assert r.status_code == 404 and r.json()["detail"] == sharing.NOT_SHARED
    assert ana.delete(f"{url}/{got['id']}").status_code == 204  # her own words, hers to delete


def test_deleting_the_note_or_an_account(team):
    ana, sam, _ = team
    sid = clinician(ana, sam)
    gone, kept = read_note(ana, sam, sid), read_note(ana, sam, sid)
    reply(ana, gone)
    reply(ana, kept)
    assert ana.delete(f"/api/me/notes/{gone['id']}").status_code == 204
    with open_db(ana) as conn:
        assert conn.execute("SELECT COUNT(*) FROM care_notes").fetchone()[0] == 2
    assert sam.request("DELETE", "/api/me", json={"password": USER_PASSWORD, "confirm": "DELETE"}).status_code == 204
    left = mine(ana)["notes"]
    assert left[0]["from"]["removed"] is True and left[0]["can_reply"] is False and left[0]["replies"][0]["body"] == SAFE


def test_the_persons_account_takes_notes_and_replies_with_it(team):
    ana, _, kim = team
    sid = clinician(kim, ana, username="admin")
    reply(kim, read_note(kim, ana, sid))
    assert kim.request("DELETE", "/api/me", json={"password": USER_PASSWORD, "confirm": "DELETE"}).status_code == 204
    with open_db(ana) as conn:
        assert conn.execute("SELECT COUNT(*) FROM care_notes").fetchone()[0] == 0


def test_activity_and_export(team):
    ana, sam, _ = team
    note = read_note(ana, sam, clinician(ana, sam))
    got = reply(ana, note)
    row = audit_rows(ana, "care_note.replied")[-1]
    assert (row["target_type"], row["target_id"], row["ip_prefix"]) == ("user", str(uid(sam)), None)
    assert ana.delete(f"/api/me/notes/{note['id']}/replies/{got['id']}").status_code == 204
    for action in ("care_note.replied", "care_note.reply_deleted"):
        assert "Rice" not in audit_rows(ana, action)[-1]["details_json"]
    reply(ana, note)
    from app.account import export_data

    with open_db(ana) as conn:
        hers = export_data(conn, uid(ana), app_version="test")["care_notes"]
        assert export_data(conn, uid(sam), app_version="test")["care_notes"] == []
    assert len(hers) == 1 and [x["body"] for x in hers[0]["replies"]] == [SAFE]
    assert set(hers[0]["replies"][0]) == {"body", "created_at", "edited_at", "read_at"}


def test_step_64_keeps_every_note(tmp_path):
    steps = migrations.steps()
    assert steps[63].version == 64 and steps[63].atomic and steps[63].foreign_key_check
    conn = db.connect(tmp_path / "kidney.db")
    db.migrate(conn, steps[:63])
    insert_users(conn, [(1, "ana"), (2, "sam")])
    add = "INSERT INTO care_notes (id, owner_user_id, author_user_id, author_name, area, about_date, body, version, created_at, edited_at, read_at) " \
          "VALUES (?, 1, ?, 'sam', 'food', '2026-11-10', 'Hello', 3, ?, ?, ?)"
    conn.execute(add, (5, 2, NOW, NOW, NOW))
    conn.execute(add, (9, None, NOW, None, None))
    conn.commit()
    before = [tuple(r) for r in conn.execute("SELECT * FROM care_notes ORDER BY id")]
    assert db.migrate(conn) == list(range(64, db.SCHEMA_VERSION + 1))
    m064.migrate(conn)  # again: nothing changes
    assert [tuple(r) for r in conn.execute("SELECT * FROM care_notes ORDER BY id")] == [(*r, None) for r in before]
    assert {r["name"] for r in conn.execute("PRAGMA index_list(care_notes)")} >= {"care_notes_owner", "care_notes_share", "care_notes_author",
                                                                                "care_notes_reply"}
    put = "INSERT INTO care_notes (owner_user_id, author_user_id, author_name, body, created_at, reply_to) VALUES (1, ?, 'x', 'x', 'now', ?)"
    for author, to in ((1, None), (2, 5), (1, 77)):  # a note by its own person, a reply by someone else, a reply to nothing
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(put, (author, to))
    conn.execute(put, (1, 5))
    conn.execute("INSERT INTO note_alerts (user_id, email) VALUES (1, 1)")
    conn.execute("DELETE FROM users WHERE id = 1")
    assert [conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("care_notes", "note_alerts")] == [0, 0]
    conn.close()
