"""A food's label sent to Open Food Facts (design note 62; app/off_send.py). Open Food Facts here is always a stand-in: the real site
keeps every change in public, so nothing in this repository may write to it."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from typing import Any
from urllib.parse import parse_qs

import httpx2
import pytest

from app import barcode, off_send
from app.config import ConfigError, OffAccountEnv, load_off_account_env

from barcode_support import product
from conftest import HTTPS_URL, make_settings, signed_in_client

ACCOUNT = OffAccountEnv(user="food-log-home", password="Stand-in Pass 1")
COKE = "049000028911"
FOOD = {"gtin": COKE, "name": "Diet Coke, my numbers", "brand": "Coke", "serving_desc": "1 can (355 mL)", "serving_g": 355, "liquid": True,
        "ingredients": "Carbonated water", "nutrients": {"calories_kcal": 0, "sodium_mg": 40, "potassium_mg": 18, "phosphorus_mg": 40}}
URL = "/api/foods/off"


class Site(httpx2.MockTransport):
    """Reads answer a recorded product (or "not found"), writes are kept."""

    def __init__(self) -> None:
        self.product: dict[str, Any] | None = product("diet_coke_v3.4")
        self.answer = httpx2.Response(200, json={"status": 1, "status_verbose": "fields saved"})
        self.fail: Exception | None = None
        self.writes: list[tuple[httpx2.Request, dict[str, str]]] = []
        super().__init__(self._handle)

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        if request.method == "POST":
            self.writes.append((request, {k: v[0] for k, v in parse_qs(request.content.decode(), keep_blank_values=True).items()}))
            if self.fail:
                raise self.fail
            return self.answer
        if self.product is None:
            return httpx2.Response(404, json={"status": "failure", "result": {"id": "product_not_found"}, "errors": []})
        return httpx2.Response(200, json={"status": "success", "result": {"id": "product_found"}, "errors": [], "product": self.product})


@pytest.fixture
def site(monkeypatch) -> Site:
    fake = Site()
    monkeypatch.setattr(barcode, "off_transport", lambda: fake)
    monkeypatch.setattr(barcode, "sleep", lambda seconds: None)
    return fake


@pytest.fixture
def client(tmp_path, foods_json, site):
    with signed_in_client(make_settings(tmp_path, foods_json, off_account=ACCOUNT), base_url=HTTPS_URL) as c:
        assert c.patch("/api/admin/settings", json={"food.off_enabled": True}).status_code == 200
        yield c


def preview(client, **change) -> dict[str, Any]:
    r = client.post(f"{URL}/preview", json={**FOOD, **change})
    assert r.status_code == 200, r.text
    return r.json()


def send(client, fields, seen, **change) -> httpx2.Response:
    return client.post(f"{URL}/send", json={**FOOD, "fields": fields, "seen": seen, "from_label": True, **change})


def test_off_without_an_account_or_with_open_food_facts_off(tmp_path, foods_json, site) -> None:
    with signed_in_client(make_settings(tmp_path, foods_json), base_url=HTTPS_URL) as c:
        assert c.get(f"{URL}/send").json() == {"on": False, "account": None}
        assert c.post(f"{URL}/preview", json=FOOD).status_code == 503
        assert send(c, ["sodium_mg"], "0" * 64).status_code == 503
    assert site.writes == []


def test_a_password_without_a_user_name_is_off_and_quiet(tmp_path, foods_json, site, caplog) -> None:
    with signed_in_client(make_settings(tmp_path, foods_json, off_account=OffAccountEnv(password="x" * 64)), base_url=HTTPS_URL) as c:
        c.patch("/api/admin/settings", json={"food.off_enabled": True})
        assert c.get(f"{URL}/send").json() == {"on": False, "account": None}
    assert not [r for r in caplog.records if "off_send" in r.name or "OFF_ACCOUNT" in r.getMessage()]


def test_the_admin_switch_turns_it_off_and_no_answer_has_the_password(client, site) -> None:
    got = client.get(f"{URL}/send")
    assert got.json() == {"on": True, "account": ACCOUNT.user}
    assert ACCOUNT.password not in got.text + client.post(f"{URL}/preview", json=FOOD).text + client.get("/api/admin/settings").text
    assert ACCOUNT.password not in repr(client.app.state.settings)
    client.patch("/api/admin/settings", json={"food.off_enabled": False})
    assert client.get(f"{URL}/send").json()["on"] is False


def test_the_preview_shows_what_would_change_and_sends_nothing(client, site) -> None:
    got = preview(client)
    lines = {line["field"]: line for line in got["lines"]}
    assert got["exists"] and got["account"] == ACCOUNT.user
    assert got["page"] == "https://world.openfoodfacts.org/product/0049000028911"
    assert "name" not in lines and "brand" not in lines  # text that is there is never replaced
    assert "phosphorus_mg" not in json.dumps(got)  # not on a US label
    assert lines["potassium_mg"]["send"].endswith(" mg")
    assert site.writes == []


def test_only_the_ticked_facts_leave_with_nothing_about_the_person(client, site) -> None:
    site.product = None
    got = preview(client)
    assert not got["exists"] and got["new_serving"] and got["amount"] == "1 can (355 mL)"
    done = send(client, ["name", "sodium_mg"], got["seen"])
    assert done.status_code == 200 and done.json()["sent"]
    (request, form), = site.writes
    assert request.url.path == "/cgi/product_jqm2.pl"
    assert form == {"code": "0" + COKE, "user_id": ACCOUNT.user, "password": ACCOUNT.password, "cc": "us", "lc": "en",
                    "lang": "en", "comment": "Label facts read from the package", "app_name": "Food log", "app_version": client.app.version,
                    "product_name": FOOD["name"], "nutrition_data_per": "serving", "serving_size": "1 can (355 mL)",
                    "nutriment_sodium": "40", "nutriment_sodium_unit": "mg"}
    me = client.get("/api/me").json()
    said = (request.headers["user-agent"] + json.dumps(form)).lower()
    assert me["username"].lower() not in said and "kidney" not in said and "@" not in said


def test_the_numbers_are_for_the_amount_the_product_uses(client, site) -> None:
    got = preview(client, nutrients={"sodium_mg": 71}, serving_g=709.8, serving_desc="1 big bottle")
    assert (got["per"], got["amount"], got["new_serving"]) == ("100ml", "100 mL", False)
    assert got["lines"] == [{"field": "sodium_mg", "label": "Sodium", "now": "11.3 mg", "send": "10 mg", "yours": "71 mg"}]


def test_a_product_that_changed_since_the_preview_is_not_written(client, site) -> None:
    site.product = None
    seen = preview(client)["seen"]
    assert send(client, ["sodium_mg"], seen, nutrients={"sodium_mg": 41}).status_code == 409
    assert send(client, ["calcium_mg"], seen).status_code == 409  # a line that was not shown
    site.product = {"code": COKE, "product_name": "Somebody was first"}
    assert send(client, ["sodium_mg"], seen).status_code == 409
    assert site.writes == []


@pytest.mark.parametrize("change, status", [
    ({"gtin": "200000000004"}, 400),  # a store's own code
    ({"gtin": "123"}, 400),
    ({"brand": "AI estimate"}, 400),
    ({"nutrients": {"sodium_mg": -1}}, 400),
    ({"notes": "mine"}, 400),
])
def test_what_is_never_sent(client, site, change, status) -> None:
    assert client.post(f"{URL}/preview", json={**FOOD, **change}).status_code == status


def test_the_person_must_say_it_is_from_the_label(client, site) -> None:
    site.product = None
    seen = preview(client)["seen"]
    assert send(client, ["sodium_mg"], seen, from_label=False).status_code == 400
    assert site.writes == []


@pytest.mark.parametrize("answer, status, words", [
    (httpx2.Response(403, text="no"), 503, "refused this server's account"),
    (httpx2.Response(200, text="<html>Incorrect user name or password.</html>"), 503, "refused this server's account"),
    (httpx2.Response(503, text="busy"), 503, "busy"),
    (httpx2.Response(500, text="oops"), 502, "may or may not"),
    (httpx2.Response(200, json={"status": 0, "status_verbose": "no code"}), 502, "did not accept"),
])
def test_a_refusal_is_said_plainly_and_never_repeated(client, site, answer, status, words) -> None:
    site.product = None
    seen = preview(client)["seen"]
    site.answer = answer
    r = send(client, ["sodium_mg"], seen)
    assert r.status_code == status and words in r.json()["detail"] and ACCOUNT.password not in r.text
    assert len(site.writes) == 1


def test_a_lost_answer_is_not_called_sent_and_not_repeated(client, site) -> None:
    site.product = None
    seen = preview(client)["seen"]
    site.fail = httpx2.ReadTimeout("slow")
    r = send(client, ["sodium_mg"], seen)
    assert r.status_code == 502 and "may or may not" in r.json()["detail"] and len(site.writes) == 1


def test_the_admin_log_does_not_say_which_food(client, site) -> None:
    site.product = None
    assert send(client, ["sodium_mg"], preview(client)["seen"]).status_code == 200
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        rows = [list(r) for r in conn.execute("SELECT * FROM audit_log WHERE action = 'food.off_sent'")]
    assert len(rows) == 1 and COKE not in json.dumps(rows)


def test_the_account_settings(tmp_path) -> None:
    secret = tmp_path / "pw"
    secret.write_text("abc def\n")
    got = load_off_account_env({"OFF_ACCOUNT_USER": "food-log", "OFF_ACCOUNT_PASSWORD_FILE": str(secret)})
    assert got.user == "food-log" and got.password == "abc def" and "abc" not in repr(got)
    assert load_off_account_env({}) == OffAccountEnv()
    with pytest.raises(ConfigError):
        load_off_account_env({"OFF_ACCOUNT_USER": "me@example.net"})
    assert off_send.APP_NAME == "Food log"
