"""Reading a receipt (design note 53 step 4): ``POST /api/vision/receipt`` (a photo) and ``POST /api/ai/read-receipt-text``
(a pasted order email or a PDF page).

A receipt can show a card number or a name, so it goes to the local AI only, like a photo of the pantry: never the cloud AI,
never a person's own provider, never as a fallback. Nothing is saved, and the activity row keeps no content. From text, a price
that is not written in the text is dropped.

No network: fake providers answer (``ai_support.FakeProvider``)."""
from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from ai_support import attach_routed, chat, make_cfg
from test_ai_routing import Rig, db, fakes, ready, route
from test_pantry_photo import shelf  # noqa: F401 - the fixture
from test_vision_api import LABEL_JPG, photo
from app.ai import features as F
from app.ai import prompts, receipt, schemas
from app.imagecheck import check_jpeg

PHOTO = "/api/vision/receipt"
TEXT = "/api/ai/read-receipt-text"


def line(name: str, search: str, price: float, amount: float | None = None, unit: str | None = None) -> dict[str, Any]:
    return {"name": name, "search": search, "amount": amount, "unit": unit, "price": price}


GOOD = {"status": "ok", "store": "Whole Foods Market", "date": "2026-12-18", "lines": [
    line("ORG BANANAS", "banana", 1.99, 2.1, "lb"), line("365 OAT MILK", "oat milk", 4.49), line("MEMBER DEAL", "discount", -0.5),
    line("ORG BANANAS", "banana", 1.99, 2.1, "lb")]}

EMAIL = """Your Whole Foods Market order
Order date: 12/18/2026
Organic Bananas 2.1 lb  $1.99
365 Oat Milk  $4.49
Prime member deal  -$0.50
Subtotal $5.98"""


def run(rig: Rig, path: str, *answers: Any, body: Any = None, **params: Any):
    local, cloud = fakes(*[chat(a) for a in answers], cloud_answers=tuple(chat(a) for a in answers))
    with attach_routed(rig.client.app, local=local, cloud=cloud):
        if body is None:
            r = photo(rig.client, path, LABEL_JPG, **params)
        else:
            r = rig.client.post(path, json=body, params=params)
    return r, local, cloud


def test_a_receipt_photo_gives_lines_with_prices_and_saves_nothing(shelf):  # noqa: F811
    ready(shelf.client, {shelf.local: ("photos",)})
    r, local, cloud = run(shelf, PHOTO, GOOD)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["provider"]["id"] == shelf.local and local.calls == 1 and cloud.requests == []
    assert body["store"] == "Whole Foods Market" and body["date"] == "2026-12-18"
    bananas, milk = body["lines"]
    assert (bananas["name"], bananas["price"], bananas["amount"], bananas["unit"]) == ("ORG BANANAS", 1.99, 952.54, "g")
    assert milk["price"] == 3.99 and milk["discounted"] is True  # the member deal came off the line above it
    assert body["dropped"] == [{"index": 3, "reason": "repeated"}]
    assert all(set(c) == {"id", "name", "brand", "serving_g"} for c in bananas["candidates"])
    assert db(shelf.client, "SELECT COUNT(*) AS n FROM food_prices")[0]["n"] == 0
    status = shelf.client.get("/api/ai/status").json()["features"]
    assert status["receipt_photo"] is True and status["receipt_text"] is True


def test_text_keeps_only_prices_written_in_it(shelf):  # noqa: F811
    ready(shelf.client, {shelf.local: ("photos",)})
    made_up = {**GOOD, "lines": [line("Organic Bananas", "banana", 1.99, 2.1, "lb"), line("365 Oat Milk", "oat milk", 4.49),
                                 line("Prime member deal", "discount", -0.5), line("Eggs", "eggs", 5.49)]}
    r, local, cloud = run(shelf, TEXT, made_up, body={"text": EMAIL})
    assert r.status_code == 200, r.text
    body = r.json()
    assert [(x["name"], x["price"]) for x in body["lines"]] == [("Organic Bananas", 1.99), ("365 Oat Milk", 3.99)]
    assert body["dropped"] == [{"index": 3, "reason": "not_in_text"}] and body["dropped_notes"]
    assert local.calls == 1 and cloud.requests == []
    sent = json.dumps(local.bodies()[0])
    assert "Organic Bananas" in sent  # the text went to the local AI


def test_the_cloud_route_for_photos_still_sends_a_receipt_only_to_the_local_ai(shelf):  # noqa: F811
    assert route(shelf.client, photos="cloud").status_code == 200
    ready(shelf.client, {shelf.local: ("photos",), shelf.cloud: ("photos",)})
    for path, body in ((PHOTO, None), (TEXT, {"text": EMAIL})):
        r, local, cloud = run(shelf, path, GOOD, body=body)
        assert r.status_code == 200, r.text
        assert local.calls == 1 and cloud.requests == []


def test_without_consent_or_a_local_ai_nothing_is_sent(shelf):  # noqa: F811
    ready(shelf.client, {})
    r, local, cloud = run(shelf, TEXT, GOOD, body={"text": EMAIL})
    assert r.status_code == 409 and local.requests == [] and cloud.requests == []
    assert route(shelf.client, local_provider=0).status_code == 200
    r, local, cloud = run(shelf, PHOTO, GOOD)
    assert r.status_code == 503 and r.json()["reason"] == "no_local_provider"
    assert shelf.client.get("/api/ai/status").json()["features"]["receipt_text"] is False


def test_the_activity_row_keeps_no_content(shelf):  # noqa: F811
    assert shelf.client.patch("/api/admin/settings", json={"ai.audit_retention_days": 30}).status_code == 200
    ready(shelf.client, {shelf.local: ("photos",)})
    run(shelf, TEXT, GOOD, body={"text": EMAIL})
    run(shelf, PHOTO, GOOD)
    rows = db(shelf.client, "SELECT * FROM ai_audit ORDER BY id")
    assert [a["feature"] for a in rows] == ["receipt_text", "receipt"]
    for audit in rows:
        everything = json.dumps({k: audit[k] for k in audit.keys()}, default=str)
        for needle in ("BANANAS", "Bananas", "Oat", "/9j/", "Whole Foods"):
            assert needle not in everything, needle


def test_not_a_receipt_and_unsure_say_so(shelf):  # noqa: F811
    ready(shelf.client, {shelf.local: ("photos",)})
    r, _, _ = run(shelf, PHOTO, {"status": "not_receipt", "store": None, "date": None, "lines": []})
    assert r.json()["status"] == "not_receipt" and r.json()["lines"] == [] and r.json()["message"] == receipt.NOT_RECEIPT
    r, _, _ = run(shelf, PHOTO, {"status": "unsure", "store": None, "date": None, "lines": []})
    assert r.json()["status"] == "unsure" and r.json()["message"] == receipt.UNSURE


def test_judge_rules():
    def judge(lines, **kw):
        return receipt.judge(schemas.ReceiptAnswer.model_validate({"status": "ok", "store": kw.pop("store", None),
                                                                   "date": kw.pop("date", None), "lines": lines}), lambda q: [], **kw)
    got = judge([line("Deal", "x", -1), line("Free sample", "x", 0), line("Tea", "tea", 3), line("https://x.example", "x", 1)])
    assert [x["name"] for x in got["lines"]] == ["Tea"]
    assert [d["reason"] for d in got["dropped"]] == ["discount_alone", "price", "text_policy:url"]
    assert judge([line("Tea", "tea", 3)], date="2999-01-01")["date"] is None
    assert judge([line("Tea", "tea", 3)], date="2026-12-01", store="  Safeway  ")["store"] == "Safeway"
    assert judge([line("Tea", "tea", 3)], text="Tea 3.50")["lines"] == []  # 3 is not written; 3.50 is


def test_prepare_refuses_a_provider_that_is_not_pinned_to_the_private_network():
    image = check_jpeg(LABEL_JPG, max_bytes=4 * 1024 * 1024)
    with pytest.raises(F.LocalOnlyRequired):
        F.prepare_receipt_photo(make_cfg("openai"), image, search=lambda q: [])
    with pytest.raises(F.LocalOnlyRequired):
        F.prepare_receipt_text(make_cfg("openai"), "Tea 3.00", search=lambda q: [])
    cfg = dataclasses.replace(make_cfg("ollama", base_url="http://ollama.lan:11434/v1", api_key=None), local_only=True)
    prep = F.prepare_receipt_photo(cfg, image, search=lambda q: [])
    assert prep.purpose == "photos" and prep.keep_response is False and prep.local_only and prep.feature == "receipt"


def test_the_prompts_never_ask_for_card_numbers_names_or_medicines():
    for task in ("receipt", "receipt_text"):
        text = prompts.TASK_LINES[task]
        assert "Never copy a card number" in text and "medicines" in text
        assert "dose" not in text.lower() and "insulin" not in text.lower()
    assert set(schemas.receipt_schema()["properties"]["lines"]["items"]["properties"]) == {"name", "search", "amount", "unit", "price"}
