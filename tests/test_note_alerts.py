"""\"You have a new note\" by email and by notification (design note 37 phases 2b and 2c; ``app/note_alerts.py``).

A fake mail server and a fake push service answer; nothing touches the network. Covered: off until asked, what each way needs, one
a day for each way, a note that was read or taken back first, a later note told the next day, a reply to a note you wrote, a failed
send tried again after an hour, the words (no name, no text, no health word), notes off, and who is never told.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator

import pytest

from app import mail, note_alerts
from app.config import RemindersEnv
from app.db import connect
from app.main import create_app
from conftest import HTTPS_URL, TestClient, add_user, make_settings, sign_in
from fake_smtp import FakeSmtp
from test_care_notes import clinician, notes_switch, tag, write
from test_reminders import FakePush, attach, subscribe
from test_reminders import Browser
from test_reset_email import PUBLIC, body_of, confirm, email_env, header
from test_reset_email import smtp as smtp  # noqa: F401 - a fixture
from test_sharing import audit_rows, switch

URL = "/api/me/notes/alerts"


@pytest.fixture
def pair(tmp_path: Path, foods_json: Path, smtp: FakeSmtp, fake_clock: Any) -> Iterator[tuple[TestClient, TestClient, int]]:  # noqa: F811
    """(dee: the admin, who writes; sam: the person; dee's share), with email, notifications, the Care team and notes on."""
    settings = make_settings(tmp_path, foods_json, public_url=PUBLIC, email=email_env(smtp),
                             reminders=RemindersEnv(enabled=True, subject="mailto:admin@example.org"))
    with TestClient(create_app(settings), base_url=HTTPS_URL) as dee:
        sign_in(dee)
        sam = add_user(dee)
        switch(dee)
        notes_switch(dee)
        yield dee, sam, clinician(sam, dee, username="admin")


def tick(client: TestClient) -> int:
    state = client.app.state
    conn = connect(state.settings.db_path)
    try:
        return note_alerts.run_due(conn, state.webpush, state.mailer, state.settings_store, state.settings)
    finally:
        conn.close()


def with_email(client: TestClient, smtp: FakeSmtp) -> None:
    confirm(client, smtp)
    r = client.put(URL, json={"email": True})
    assert r.status_code == 200 and r.json()["email"] == {"on": True, "available": True, "reason": None}, r.text
    smtp.messages.clear()


def test_off_until_asked_and_what_each_way_needs(pair, smtp):
    dee, sam, sid = pair
    assert sam.get(URL).json() == {"enabled": True, "email": {"on": False, "available": False, "reason": "no_address"},
                                   "push": {"on": False, "available": True, "devices": 0}}
    write(dee, sid)
    assert tick(dee) == 0 and smtp.messages == []
    assert sam.put(URL, json={"email": True}).json()["detail"] == note_alerts.NO_ADDRESS
    assert sam.put(URL, json={"push": True}).status_code == 409
    assert sam.put(URL, json={"sms": True}).status_code in (400, 422)
    assert audit_rows(dee, "note_alerts.changed") == []
    notes_switch(dee, False)
    assert sam.get(URL).json()["enabled"] is False and sam.put(URL, json={"email": False}).status_code == 404


def test_email_at_most_once_a_day_and_the_words(pair, smtp, fake_clock):
    dee, sam, sid = pair
    write(dee, sid, "An old note")
    fake_clock.advance(minutes=1)
    with_email(sam, smtp)
    fake_clock.advance(minutes=5)
    assert tick(dee) == 0  # the old note was there before Sam asked
    write(dee, sid, "Your potassium was lower")
    fake_clock.advance(minutes=5)
    assert tick(dee) == 1 and tick(dee) == 0
    assert len(smtp.messages) == 1
    text = header(smtp.messages[0], "Subject") + "\n" + body_of(smtp.messages[0])
    assert "You have a new note in your food log" in text and f"{PUBLIC}/#notes" in text
    for word in ("sam", "admin", "dee", "kidney", "potassium", "care team member", "health"):
        assert word not in text.lower().replace(PUBLIC, ""), word
    # a second note the same day waits, and is told the next day while it is still unread
    fake_clock.advance(hours=1)
    second = write(dee, sid, "One more")
    fake_clock.advance(hours=22)
    assert tick(dee) == 0
    fake_clock.advance(hours=1)
    assert tick(dee) == 1 and len(smtp.messages) == 2
    fake_clock.advance(hours=30)
    assert tick(dee) == 0  # told once, even while it stays unread
    assert sam.post(f"/api/me/notes/{second['id']}/read", headers=tag(second)).status_code == 204


def test_a_note_read_or_taken_back_first_is_not_told(pair, smtp, fake_clock):
    dee, sam, sid = pair
    with_email(sam, smtp)
    fake_clock.advance(minutes=1)
    first, second = write(dee, sid), write(dee, sid)
    assert sam.post(f"/api/me/notes/{first['id']}/read", headers=tag(first)).status_code == 204
    assert dee.delete(f"/api/shared/{sid}/notes/{second['id']}").status_code == 204
    fake_clock.advance(minutes=5)
    assert tick(dee) == 0
    write(dee, sid)
    fake_clock.advance(minutes=1)
    assert tick(dee) == 1  # and that cost Sam nothing of the day


def test_a_failed_email_is_tried_again_after_an_hour(pair, smtp, fake_clock, monkeypatch):
    dee, sam, sid = pair
    with_email(sam, smtp)
    fake_clock.advance(minutes=1)
    write(dee, sid)
    fake_clock.advance(minutes=1)

    def fail(self: Any, letter: mail.Letter) -> None:
        raise mail.MailFailed("Down", "Down")

    with monkeypatch.context() as m:
        m.setattr(mail.Mailer, "send", fail)
        assert tick(dee) == 0
    assert tick(dee) == 0
    fake_clock.advance(hours=1)
    assert tick(dee) == 1 and len(smtp.messages) == 1


def test_a_notification_and_a_reply_to_a_note_you_wrote(pair, smtp, fake_clock):
    dee, sam, sid = pair
    fake, browser = attach(dee.app, FakePush()), Browser()
    subscribe(dee, browser)
    got = dee.put(URL, json={"push": True}).json()
    assert got["push"] == {"on": True, "available": True, "devices": 1}
    fake_clock.advance(minutes=1)
    note = write(dee, sid)
    sam.post(f"/api/me/notes/{note['id']}/read", headers=tag(note))
    assert sam.post(f"/api/me/notes/{note['id']}/replies", json={"body": "Rice worked well"}).status_code == 201
    fake_clock.advance(minutes=5)
    assert tick(dee) == 1 and tick(dee) == 0
    assert browser.read(fake.calls[0])["notification"] == {"title": "Food log", "body": "You have a new note.", "navigate": f"{PUBLIC}/#today",
                                                           "lang": "en"}
    assert smtp.messages == []  # Dee asked for notifications only
    # once Dee cannot read it any more, nothing is told
    fake_clock.advance(hours=25)
    assert sam.post(f"/api/me/notes/{note['id']}/replies", json={"body": "And carrots"}).status_code == 201
    fake_clock.advance(minutes=5)
    assert sam.put(f"/api/me/shares/{sid}/switches", json={"may_note": False}).status_code == 200
    assert tick(dee) == 0
    assert sam.put(f"/api/me/shares/{sid}/switches", json={"may_note": True}).status_code == 200
    fake.status = 500
    assert tick(dee) == 0
    fake.status = 201
    fake_clock.advance(hours=1)
    assert tick(dee) == 1


def test_turning_it_off_and_on_again_is_not_a_second_one_today(pair, smtp, fake_clock):
    dee, sam, sid = pair
    with_email(sam, smtp)
    fake_clock.advance(minutes=1)
    write(dee, sid)
    fake_clock.advance(minutes=1)
    assert tick(dee) == 1
    for on in (False, True):
        assert sam.put(URL, json={"email": on}).json()["email"]["on"] is on
    fake_clock.advance(minutes=1)
    write(dee, sid)
    fake_clock.advance(minutes=5)
    assert tick(dee) == 0
    rows = audit_rows(dee, "note_alerts.changed")
    assert [r["details_json"] for r in rows] == ['{"email":true}', '{"email":false}', '{"email":true}']


@pytest.mark.parametrize("how", ["notes_off", "address_removed", "disabled", "turned_off"])
def test_who_is_never_told(pair, smtp, fake_clock, how):
    dee, sam, sid = pair
    with_email(sam, smtp)
    fake_clock.advance(minutes=1)
    write(dee, sid)
    fake_clock.advance(minutes=5)
    if how == "notes_off":
        notes_switch(dee, False)
    elif how == "address_removed":
        assert sam.delete("/api/me/email").status_code == 204
    elif how == "turned_off":
        sam.put(URL, json={"email": False})
    else:
        conn = connect(dee.app.state.settings.db_path)
        conn.execute("UPDATE users SET status = 'disabled' WHERE username = 'sam'")
        conn.commit()
        conn.close()
    assert tick(dee) == 0 and smtp.messages == []


def test_a_letter_without_an_address_for_the_server_has_no_link():
    assert "http" not in mail.note_letter("a@example.org", "Our kitchen", None).body
    assert mail.note_letter("a@example.org", "Our\nkitchen", None).subject == "You have a new note in Our kitchen"


def test_the_letter_names_the_section_as_settings_does(monkeypatch):
    for edition, section in (("kidney", "Care team"), ("general", "Health coach")):
        monkeypatch.setattr(mail.brand, "EDITION", edition)
        assert f"open Settings, then {section}," in mail.note_letter("a@example.org", "your food log", None).body
