"""``POST /api/vision/pantry``: setting up the pantry from a photo of a shelf (design note 41 §8).

A shelf can show a prescription label with a name on it, so the photo goes to the local AI only: never the cloud AI, never a
person's own provider, never as a fallback, whatever the photos route says. It follows the photos switch and the photos consent
(given to the local AI). The answer is a list to walk through; nothing is saved, and the activity row keeps no content.

No network: fake providers answer (``ai_support.FakeProvider``); the "local" fake is reached at a private address."""
from __future__ import annotations

import dataclasses
import json
from typing import Any, Iterator

import pytest

from ai_support import FakeProvider, attach_routed, chat, make_cfg
from conftest import HTTPS_URL, TestClient, sign_in
from test_ai_routes import OWN_KEY
from test_ai_routing import Rig, add_local, cloud_id, db, fakes, ready, route, routed_settings, turn_on
from test_vision_api import LABEL_JPG, photo
from app.ai import features as F
from app.ai import prompts, schemas
from app.imagecheck import check_jpeg
from app.main import create_app

PATH = "/api/vision/pantry"


def item(name: str, search: str, count: int = 1, opened: bool = False, confidence: str = "high") -> dict[str, Any]:
    return {"name": name, "search": search, "count": count, "opened": opened, "confidence": confidence}


GOOD = {"status": "ok", "items": [item("Rolled oats", "oats", 2, True), item("Whole milk", "milk", 1, False, "low")]}


@pytest.fixture
def shelf(tmp_path, foods_json) -> Iterator[Rig]:
    """AI on, the environment's cloud provider and an Ollama on a private host holding the role local."""
    with TestClient(create_app(routed_settings(tmp_path, foods_json)), base_url=HTTPS_URL) as c:
        sign_in(c)
        turn_on(c)
        rig = Rig(c, add_local(c), cloud_id(c))
        assert route(c, local_provider=rig.local, cloud_provider=rig.cloud).status_code == 200
        yield rig


def run(rig: Rig, *answers: Any, **params: Any):
    local, cloud = fakes(*[chat(a) for a in answers], cloud_answers=tuple(chat(a) for a in answers))
    with attach_routed(rig.client.app, local=local, cloud=cloud):
        r = photo(rig.client, PATH, LABEL_JPG, **params)
    return r, local, cloud


def test_a_shelf_photo_gives_a_list_with_the_persons_own_foods_and_saves_nothing(shelf):
    ready(shelf.client, {shelf.local: ("photos",)})
    before = db(shelf.client, "SELECT COUNT(*) AS n FROM pantry_items")[0]["n"]
    r, local, cloud = run(shelf, GOOD)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "ok" and body["provider"]["id"] == shelf.local and local.calls == 1 and cloud.requests == []
    oats, milk = body["items"]
    assert oats["name"] == "Rolled oats" and oats["count"] == 2 and oats["opened"] is True and oats["ticked"] is True
    assert milk["ticked"] is False  # a low-confidence item starts unticked
    assert all(set(c) == {"id", "name", "brand", "serving_g"} for c in oats["candidates"]) and len(oats["candidates"]) <= 3
    assert body["notice"] == F.PANTRY_PHOTO_NOTICE
    assert db(shelf.client, "SELECT COUNT(*) AS n FROM pantry_items")[0]["n"] == before
    assert shelf.client.get("/api/ai/status").json()["features"]["pantry_photo"] is True


def test_a_printed_net_weight_comes_back_in_grams_or_millilitres(shelf):
    """Owner, 2026-12-22: adding to the pantry from a photo should also add the weight."""
    ready(shelf.client, {shelf.local: ("photos",)})
    answer = {"status": "ok", "items": [item("Mac and cheese", "mac") | {"net_amount": 7.25, "net_unit": "oz"},
                                        item("Milk", "milk") | {"net_amount": 1.5, "net_unit": "l"},
                                        item("Rice", "rice") | {"net_amount": 0, "net_unit": "g"},
                                        item("Beans", "beans") | {"net_amount": None, "net_unit": "none"}]}
    r, _, _ = run(shelf, answer)
    assert r.status_code == 200, r.text
    assert [i["pack"] for i in r.json()["items"]] == [{"amount": 205.5, "unit": "g"}, {"amount": 1500.0, "unit": "ml"}, None, None]


def test_the_cloud_route_for_photos_still_sends_a_shelf_only_to_the_local_ai(shelf):
    assert route(shelf.client, photos="cloud").status_code == 200
    ready(shelf.client, {shelf.local: ("photos",), shelf.cloud: ("photos",)})
    r, local, cloud = run(shelf, GOOD)
    assert r.status_code == 200, r.text
    assert local.calls == 1 and cloud.requests == [] and r.json()["provider"]["id"] == shelf.local


def test_consent_given_to_the_cloud_ai_does_not_stand_in_for_the_local_ai(shelf):
    assert route(shelf.client, photos="cloud").status_code == 200
    ready(shelf.client, {shelf.cloud: ("photos",)})
    r, local, cloud = run(shelf, GOOD)
    assert r.status_code == 409, r.text
    assert local.requests == [] and cloud.requests == []


def test_without_a_local_ai_it_is_off_and_nothing_is_sent(shelf):
    assert route(shelf.client, local_provider=0, photos="cloud").status_code == 200
    ready(shelf.client, {shelf.cloud: ("photos",)})
    r, local, cloud = run(shelf, GOOD)
    assert r.status_code == 503 and r.json()["reason"] == "no_local_provider", r.text
    assert local.requests == [] and cloud.requests == []
    assert shelf.client.get("/api/ai/status").json()["features"]["pantry_photo"] is False


def test_it_follows_the_photos_switch(shelf):
    ready(shelf.client, {shelf.local: ("photos",)})
    assert route(shelf.client, photos="off").status_code == 200
    r, local, _ = run(shelf, GOOD)
    assert r.status_code == 503 and r.json()["reason"] == "feature_off" and local.requests == []
    assert shelf.client.get("/api/ai/status").json()["features"]["pantry_photo"] is False


def test_a_persons_own_provider_is_never_used(shelf):
    r = shelf.client.put("/api/me/ai/provider", json={"preset": "openai", "model": "gpt-6-luna", "vision_model": "gpt-6-luna", "api_key": OWN_KEY})
    assert r.status_code == 200, r.text
    assert shelf.client.patch("/api/me/ai", json={"provider": "own"}).status_code == 200
    ready(shelf.client, {shelf.local: ("photos",)})
    local, cloud = fakes(chat(GOOD))
    own = FakeProvider([chat(GOOD)])
    with attach_routed(shelf.client.app, local=local, cloud=cloud, own=own):
        r = photo(shelf.client, PATH, LABEL_JPG)
    assert r.status_code == 200, r.text
    assert local.calls == 1 and own.requests == [] and cloud.requests == []


def test_a_name_that_comes_to_resolve_publicly_is_refused_by_the_transport(shelf):
    ready(shelf.client, {shelf.local: ("photos",)})
    public = FakeProvider([chat(GOOD)], address="93.184.216.34")
    with attach_routed(shelf.client.app, local=public, cloud=FakeProvider([])):
        r = photo(shelf.client, PATH, LABEL_JPG)
    assert r.status_code == 502 and r.json()["reason"] == "blocked_address", r.text
    assert public.chat_requests == []


def test_the_activity_row_keeps_no_content(shelf):
    assert shelf.client.patch("/api/admin/settings", json={"ai.audit_retention_days": 30}).status_code == 200
    ready(shelf.client, {shelf.local: ("photos",)})
    r, _, _ = run(shelf, GOOD)
    assert r.status_code == 200
    audit = db(shelf.client, "SELECT * FROM ai_audit")[0]
    assert audit["feature"] == "pantry_photo" and audit["provider_id"] == shelf.local and audit["response_text"] is None
    everything = json.dumps({k: audit[k] for k in audit.keys()}, default=str)
    for needle in ("Rolled oats", "Whole milk", "base64,", "/9j/"):
        assert needle not in everything, needle
    assert json.loads(audit["verdict_json"])["shown"] == 2


def test_the_dry_run_sends_nothing_and_needs_no_consent(shelf):
    ready(shelf.client, {})
    r, local, cloud = run(shelf, GOOD, dry_run="true")
    assert r.status_code == 200, r.text
    assert "/9j/" not in r.text and local.requests == [] and cloud.requests == []


def test_nothing_found_and_unsure_say_so_with_no_items(shelf):
    ready(shelf.client, {shelf.local: ("photos",)})
    r, _, _ = run(shelf, {"status": "no_food", "items": []})
    assert r.json()["status"] == "no_food" and r.json()["items"] == []
    r, _, _ = run(shelf, {"status": "unsure", "items": []})
    assert r.json()["status"] == "unsure" and "yourself" in r.json()["message"]


def test_the_same_item_twice_is_listed_once(shelf):
    ready(shelf.client, {shelf.local: ("photos",)})
    r, _, _ = run(shelf, {"status": "ok", "items": [item("Rice", "rice"), item("rice", "rice")]})
    assert [i["name"] for i in r.json()["items"]] == ["Rice"]
    assert r.json()["dropped"] == [{"index": 1, "reason": "repeated"}]


def test_prepare_refuses_a_provider_that_is_not_pinned_to_the_private_network():
    image = check_jpeg(LABEL_JPG, max_bytes=4 * 1024 * 1024)
    with pytest.raises(F.LocalOnlyRequired):
        F.prepare_pantry_photo(make_cfg("openai"), image, search=lambda q: [])
    cfg = dataclasses.replace(make_cfg("ollama", base_url="http://ollama.lan:11434/v1", api_key=None), local_only=True)
    prep = F.prepare_pantry_photo(cfg, image, search=lambda q: [])
    assert prep.purpose == "photos" and prep.keep_response is False and prep.local_only and prep.feature == "pantry_photo"


def test_the_prompt_leaves_out_medicines_and_copies_a_printed_weight_only():
    line = prompts.TASK_LINES["pantry_photo"]
    assert "Leave out medicines" in line and "prescription label" in line and "Never estimate a weight" in line
    assert "copied as printed" in line
    assert "dose" not in line.lower() and "insulin" not in line.lower()
    schema = schemas.pantry_photo_schema()
    assert set(schema["properties"]["items"]["items"]["properties"]) == {"name", "search", "count", "opened", "confidence",
                                                                                "net_amount", "net_unit"}
