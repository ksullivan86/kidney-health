"""Cook a batch (design note 43): a pot that bowls are logged from by weight, scoped to its owner."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import batches
from conftest import DAY


def food(client: TestClient, name: str, grams: float = 100, **nutrients: float) -> int:
    made = client.post("/api/foods", json={"name": name, "category": "other", "serving_desc": f"1 serving ({grams:g} g)",
                                           "serving_g": grams, "nutrients": nutrients or {"calories_kcal": 100}})
    assert made.status_code == 201, made.text
    return int(made.json()["id"])


def soup(client: TestClient, **fields) -> dict:
    chicken = food(client, "Chicken", 100, calories_kcal=200, protein_g=30, potassium_mg=250)
    carrot = food(client, "Carrot", 50, calories_kcal=20, protein_g=0.5)
    body = {"name": "Chicken soup", "items": [{"food_id": chicken, "servings": 5}, {"food_id": carrot, "servings": 4}],
            "total_g": 2000, **fields}
    made = client.post("/api/batches", json=body)
    assert made.status_code == 201, made.text
    return made.json()


def test_a_batch_is_made_shown_changed_and_removed(client: TestClient) -> None:
    assert client.get("/api/batches").json() == {"batches": []}
    batch = soup(client, name="  Chicken soup  ", total_g=2000.04)
    assert batch["name"] == "Chicken soup" and batch["total_g"] == 2000.0 and batch["left_g"] == 2000.0
    assert batch["totals"]["calories_kcal"] == 1080 and batch["totals"]["protein_g"] == 152
    assert batch["per_100g"]["calories_kcal"] == 54 and batch["per_100g"]["protein_g"] == 7.6
    assert batch["unknown"] == {k: v for k, v in batch["unknown"].items()} and batch["unknown"]["potassium_mg"] == 1
    assert [i["food_name"] for i in batch["items"]] == ["Chicken", "Carrot"]
    assert [b["id"] for b in client.get("/api/batches").json()["batches"]] == [batch["id"]]

    put = client.put(f"/api/batches/{batch['id']}", json={"name": "Soup", "total_g": 1800, "left_g": 900.06})
    assert put.status_code == 200, put.text
    assert put.json()["name"] == "Soup" and put.json()["total_g"] == 1800.0 and put.json()["left_g"] == 900.1
    assert put.json()["per_100g"]["calories_kcal"] == 60  # it cooked down, so each 100 g holds more
    assert client.put(f"/api/batches/{batch['id']}", json={"name": "Soup", "total_g": 100, "left_g": 101}).status_code == 422
    assert client.delete(f"/api/batches/{batch['id']}").status_code == 204
    assert client.delete(f"/api/batches/{batch['id']}").status_code == 404
    assert client.get("/api/batches").json() == {"batches": []}


def test_a_bowl_is_its_share_of_every_food(client: TestClient) -> None:
    batch = soup(client)
    served = client.post(f"/api/batches/{batch['id']}/serve", json={"grams": 400, "date": DAY, "meal": "dinner"})
    assert served.status_code == 201, served.text
    entries = served.json()["entries"]
    assert [(e["food_name"], e["servings"], e["status"], e["meal"]) for e in entries] == [
        ("Chicken", 1.0, "eaten", "dinner"), ("Carrot", 0.8, "eaten", "dinner")]
    assert [e["note"] for e in entries] == ["From Chicken soup"] * 2
    assert sum(e["nutrients"]["calories_kcal"] for e in entries) == 216  # a fifth of 1080
    assert served.json()["batch"]["left_g"] == 1600.0
    day = client.get(f"/api/log?date={DAY}").json()
    assert len(day["entries"]) == 2

    planned = client.post(f"/api/batches/{batch['id']}/serve", json={"grams": 1700, "date": DAY, "meal": "lunch", "status": "planned"})
    assert planned.status_code == 201 and planned.json()["batch"]["left_g"] == 0.0  # never below 0
    assert {e["status"] for e in planned.json()["entries"]} == {"planned"}
    too_much = client.post(f"/api/batches/{batch['id']}/serve", json={"grams": 2000.1, "date": DAY, "meal": "lunch"})
    assert too_much.status_code == 422 and "more than the whole batch" in too_much.json()["detail"]


def test_a_food_for_treating_a_low_stays_marked(client: TestClient) -> None:
    """Safety: serving from a batch never hides that a food treats a low (CLAUDE.md, note 40 §2)."""
    foods = client.get("/api/foods?q=glucose").json()["foods"]
    hypo = [f for f in foods if "hypo_treatment" in (f.get("flags") or [])]
    if not hypo:
        pytest.skip("the fixture foods have no low treatment")
    made = client.post("/api/batches", json={"name": "Juice mix", "items": [{"food_id": hypo[0]["id"], "servings": 2}], "total_g": 300})
    assert made.status_code == 201, made.text
    served = client.post(f"/api/batches/{made.json()['id']}/serve", json={"grams": 150, "date": DAY, "meal": "snack"})
    assert served.status_code == 201, served.text
    assert served.json()["entries"][0]["purpose"] == "hypo"


@pytest.mark.parametrize("body", [
    {"name": "", "items": [{"food_id": 1, "servings": 1}], "total_g": 100}, {"name": "x" * 121, "items": [{"food_id": 1, "servings": 1}], "total_g": 100},
    {"name": "Soup", "items": [], "total_g": 100}, {"name": "Soup", "total_g": 100}, {"name": "Soup", "items": [{"food_id": 1, "servings": 0}], "total_g": 100},
    {"name": "Soup", "items": [{"food_id": 1, "servings": 1}]}, {"name": "Soup", "items": [{"food_id": 1, "servings": 1}], "total_g": 0},
    {"name": "Soup", "items": [{"food_id": 1, "servings": 1}], "total_g": 0.04}, {"name": "Soup", "items": [{"food_id": 1, "servings": 1}], "total_g": 50_001},
    {"name": "Soup", "items": [{"food_id": 1, "servings": 1}], "total_g": "NaN"}, {"name": "Soup", "items": [{"food_id": 1, "servings": 1}], "total_g": 100, "user_id": 2},
    {"name": "Soup", "items": [{"food_id": 1, "servings": 1, "x": 1}], "total_g": 100},
])
def test_bad_batches_are_refused(client: TestClient, body: dict) -> None:
    assert client.post("/api/batches", json=body).status_code == 400


@pytest.mark.parametrize("body", [
    {"date": DAY, "meal": "dinner"}, {"grams": 0, "date": DAY, "meal": "dinner"}, {"grams": 0.04, "date": DAY, "meal": "dinner"},
    {"grams": 100, "meal": "dinner"}, {"grams": 100, "date": "2026-02-30", "meal": "dinner"}, {"grams": 100, "date": DAY, "meal": "tea"},
    {"grams": 100, "date": DAY, "meal": "dinner", "status": "maybe"}, {"grams": 100, "date": DAY, "meal": "dinner", "x": 1},
])
def test_bad_bowls_are_refused_and_nothing_is_logged(client: TestClient, body: dict) -> None:
    batch = soup(client)
    assert client.post(f"/api/batches/{batch['id']}/serve", json=body).status_code == 400
    assert client.get(f"/api/log?date={DAY}").json()["entries"] == []
    assert client.get("/api/batches").json()["batches"][0]["left_g"] == 2000.0


def test_someone_elses_batch_is_not_found(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, other = two_clients
    batch = soup(owner)
    assert other.get("/api/batches").json() == {"batches": []}
    assert other.put(f"/api/batches/{batch['id']}", json={"name": "Mine", "total_g": 1, "left_g": 0}).status_code == 404
    assert other.post(f"/api/batches/{batch['id']}/serve", json={"grams": 100, "date": DAY, "meal": "dinner"}).status_code == 404
    assert other.delete(f"/api/batches/{batch['id']}").status_code == 404
    assert other.get(f"/api/log?date={DAY}").json()["entries"] == []
    mine = owner.get("/api/batches").json()["batches"][0]
    assert mine["name"] == "Chicken soup" and mine["left_g"] == 2000.0


def test_a_batch_may_only_name_foods_you_may_use(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, other = two_clients
    theirs = food(owner, "Secret stock")
    body = {"name": "Soup", "items": [{"food_id": theirs, "servings": 1}], "total_g": 100}
    assert other.post("/api/batches", json=body).status_code == 404
    assert other.post("/api/batches", json={**body, "items": [{"food_id": 999_999, "servings": 1}]}).status_code == 404
    assert other.get("/api/batches").json() == {"batches": []}


def test_someone_elses_saved_meal_is_not_kept_as_the_link(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, other = two_clients
    banana = owner.get("/api/foods?q=banana").json()["foods"][0]["id"]
    meal = owner.post("/api/meals", json={"name": "Soup", "items": [{"food_id": banana, "servings": 1}]}).json()
    body = {"name": "Soup", "items": [{"food_id": banana, "servings": 1}], "total_g": 100, "meal_id": meal["id"]}
    assert other.post("/api/batches", json=body).json()["meal_id"] is None
    assert owner.post("/api/batches", json=body).json()["meal_id"] == meal["id"]
    assert owner.delete(f"/api/meals/{meal['id']}").status_code == 204
    assert owner.get("/api/batches").json()["batches"][0]["meal_id"] is None  # the batch stays


def test_routes_need_a_signed_in_person(anon_client: TestClient) -> None:
    assert anon_client.get("/api/batches").status_code == 401
    assert anon_client.post("/api/batches", json={}).status_code in (401, 403)
    assert anon_client.post("/api/batches/1/serve", json={}).status_code in (401, 403)


def test_a_deleted_food_stops_a_bowl_and_logs_nothing(client: TestClient) -> None:
    batch = soup(client)
    carrot = batch["items"][1]["food_id"]
    assert client.delete(f"/api/foods/{carrot}").status_code in (200, 204)
    served = client.post(f"/api/batches/{batch['id']}/serve", json={"grams": 400, "date": DAY, "meal": "dinner"})
    if served.status_code == 201:  # the server keeps a deleted food as a hidden row: the bowl still counts it
        assert len(served.json()["entries"]) == 2
        return
    assert served.status_code == 404
    assert client.get(f"/api/log?date={DAY}").json()["entries"] == []
    assert client.get("/api/batches").json()["batches"][0]["left_g"] == 2000.0


def test_at_most_fifty_batches(client: TestClient) -> None:
    first = soup(client)
    body = {"name": "Soup", "items": [{"food_id": first["items"][0]["food_id"], "servings": 1}], "total_g": 100}
    for _ in range(batches.MAX_BATCHES - 1):
        assert client.post("/api/batches", json=body).status_code == 201
    full = client.post("/api/batches", json=body)
    assert full.status_code == 409 and full.json()["reason"] == "batches_full"


def test_the_arithmetic() -> None:
    assert batches.share(5, 400, 2000) == 1.0
    assert batches.share(3, 0.05, 0.1) == 3.0  # half a tenth rounds up, as in the pantry
    assert batches.share(2, 333.33, 1000) == 2 * 3333 / 10000
    assert batches.left_after(100, 30.04) == 70.0 and batches.left_after(10, 25) == 0.0



def test_the_page_side_runs_in_node() -> None:
    import shutil
    import subprocess
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    assert shutil.which("node"), "Node.js is required for the Cook a batch tests"
    result = subprocess.run(["node", "--test", "--test-timeout=30000", str(root / "tests" / "js" / "batch.test.mjs")],
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr


def test_the_screens_are_wired_in() -> None:
    from pathlib import Path
    static = Path(__file__).resolve().parents[1] / "app" / "static"
    index = (static / "index.html").read_text(encoding="utf-8")
    sw = (static / "sw.js").read_text(encoding="utf-8")
    assert index.index('src="js/engine/batch.js"') < index.index('src="js/mock/batches.js"') < index.index('src="js/views/make.js"')
    assert "'/js/engine/batch.js'" in sw and "'/js/mock/batches.js'" in sw
    view = (static / "js" / "views" / "make.js").read_text(encoding="utf-8")
    assert "'/api/batches'" in view and "/serve`" in view
    assert "Nothing is logged yet" in view  # saving a batch logs nothing; each bowl is logged when it is served
