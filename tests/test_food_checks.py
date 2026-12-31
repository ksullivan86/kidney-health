"""Open Food Facts foods checked against the label (``app/food_checks.py``, schema step 79) and what the screens say about each source."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from app import food_checks
from conftest import find_food

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "app" / "static" / "js"
CHECKS = "/api/foods/checks"
GTIN = "00049000028911"


@pytest.fixture
def shared(two_clients):
    """Both people have the same Open Food Facts food, as after each scanned it."""
    admin, sam = two_clients
    settings = admin.app.state.settings
    from app import db, foods

    conn = db.connect(settings.db_path)
    food_id = foods.insert_food(conn, source="off", name="Cola", serving_desc="1 can", serving_g=355,
                                nutrients={"calories_kcal": 0, "sodium_mg": 40}, provenance=foods.Provenance(gtin=GTIN, source_license="ODbL-1.0"))
    for c in (admin, sam):
        foods.link_food(conn, c.get("/api/me").json()["id"], food_id)
    conn.commit()
    yield admin, sam, food_id, conn
    conn.close()


def test_a_check_is_the_persons_own_and_ends_when_the_numbers_change(shared):
    admin, sam, food_id, conn = shared
    assert admin.get(CHECKS).json() == {"checks": [], "double_check": [food_id]}
    mark = food_checks.mark_of(admin.get(f"/api/foods/{food_id}").json())
    done = admin.put(f"{CHECKS}/049000028911", json={"mark": mark})
    assert done.status_code == 200, done.text
    assert done.json()["double_check"] == [] and [c["gtin"] for c in done.json()["checks"]] == [GTIN]
    assert sam.get(CHECKS).json() == {"checks": [], "double_check": [food_id]}  # one person's check says nothing to another
    # A number that was not listed and now is: the old check does not vouch for it.
    conn.execute("UPDATE foods SET potassium_mg = 60 WHERE id = ?", (food_id,))
    conn.commit()
    assert admin.get(CHECKS).json()["double_check"] == [food_id]


def test_it_can_be_taken_back_and_the_newest_wins(shared):
    admin, _, food_id, _ = shared
    mark = food_checks.mark_of(admin.get(f"/api/foods/{food_id}").json())
    admin.put(f"{CHECKS}/{GTIN}", json={"mark": mark})
    assert admin.put(f"{CHECKS}/{GTIN}", json={"mark": None}).json()["double_check"] == [food_id]
    late = admin.put(f"{CHECKS}/{GTIN}", json={"mark": mark, "at": "2020-01-01T00:00:00Z"}).json()  # an older check from a phone
    assert late["double_check"] == [food_id]
    ahead = admin.put(f"{CHECKS}/{GTIN}", json={"mark": mark, "at": "2999-01-01T00:00:00Z"}).json()
    assert ahead["double_check"] == [] and ahead["checks"][0]["checked_at"] < "2999"


@pytest.mark.parametrize("path,body", [("123", {"mark": "1.2"}), (GTIN, {"mark": "<b>"}), (GTIN, {}), (GTIN, {"mark": "1.2", "user_id": 2}),
                                       (GTIN, {"mark": "1.2", "at": "2026-01-01T00:00:00"})])
def test_bad_requests_are_refused(client, path, body):
    assert client.put(f"{CHECKS}/{path}", json=body).status_code == 400


def test_a_food_for_treating_a_low_never_asks_for_a_check(shared):
    admin, _, food_id, conn = shared
    conn.execute("UPDATE foods SET flags_json = '[\"hypo_treatment\"]' WHERE id = ?", (food_id,))
    conn.commit()
    assert admin.get(CHECKS).json()["double_check"] == []
    assert "forLow(food) ? false" in (JS / "views" / "food_sources.js").read_text(encoding="utf-8")


def test_only_open_food_facts_foods_need_a_check(client):
    banana = find_food(client, "banana")
    own = client.post("/api/foods", json={"name": "Mine", "serving_desc": "1", "serving_g": 50, "nutrients": {}}).json()
    assert not {banana["id"], own["id"]} & set(client.get(CHECKS).json()["double_check"])


def test_the_page_makes_the_same_mark():
    foods = [{"serving_g": 355.0, "nutrients": {"calories_kcal": 0, "sodium_mg": 40, "fat_g": 0.3, "carbs_g": 41.1, "potassium_mg": None}},
             {"serving_g": 28.4, "nutrients": {"protein_g": 2.7, "sat_fat_g": 1.1, "phosphorus_mg": 1234, "fluid_ml": 0.7}}]
    script = f"""
      import {{ loadDemo }} from {json.dumps(str(ROOT / 'tests/js/demo_loader.mjs'))};
      const KH = loadDemo({{}});
      console.log(JSON.stringify({json.dumps(foods)}.map(KH.foodChecks.markOf)));"""
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [food_checks.mark_of(f) for f in foods]
    assert "0" in food_checks.mark_of(foods[0]).split(".") and "-" in food_checks.mark_of(foods[0]).split(".")  # zero is not "not listed"


def test_the_tag_has_words_and_the_setup_names_each_source():
    page = (JS / "views" / "food_sources.js").read_text(encoding="utf-8")
    assert "'Open Food Facts: double check'" in page and "They match my label" in page
    for name in ("USDA FoodData Central", "Open Food Facts", "Your own foods", "AI estimates", '"Not listed" does not mean zero.'):
        assert name in page
    welcome = (JS / "views" / "welcome.js").read_text(encoding="utf-8")
    assert "stepSources, 'welcome-ai-next'" in welcome and "step(5, KH.foodSource.TITLE" in welcome and "step ${n} of 6" in welcome
    css = (ROOT / "app/static/css/add.css").read_text(encoding="utf-8")
    assert re.search(r"\.food-source\.needs-check \{[^}]*--over-text", css)


def test_every_food_search_shows_the_tag():
    for view in ("add", "preps", "cook", "pantry", "recipe_edit", "plan", "recipe_import", "left", "careplan", "ai", "foodfacts"):
        assert "KH.foodSource." in (JS / "views" / f"{view}.js").read_text(encoding="utf-8"), view
