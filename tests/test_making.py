"""Make it (design note 40): a saved meal's photo, the order it is made in, and logging what was actually put in."""
from __future__ import annotations

import base64
from pathlib import Path

from fastapi.testclient import TestClient

IMAGES = Path(__file__).resolve().parent / "fixtures" / "ai" / "images"


def food(client: TestClient, name: str, grams: float = 100) -> int:
    made = client.post("/api/foods", json={"name": name, "category": "other", "serving_desc": f"1 serving ({grams:g} g)",
                                           "serving_g": grams, "nutrients": {"calories_kcal": 100, "protein_g": 10}})
    assert made.status_code == 201, made.text
    return int(made.json()["id"])


def oats(client: TestClient) -> tuple[int, list[int]]:
    ids = [food(client, "Rolled oats", 40), food(client, "Protein shake", 325), food(client, "Blueberries", 50)]
    made = client.post("/api/meals", json={"name": "Berry protein oats", "items": [{"food_id": i, "servings": 1} for i in ids]})
    assert made.status_code == 201, made.text
    meal = made.json()
    assert meal["photo"] is None and meal["make_order"] is None
    assert [it["serving_g"] for it in meal["items"]] == [40, 325, 50]
    return meal["id"], ids


def jpeg64(name: str = "label.jpg") -> str:
    return base64.b64encode((IMAGES / name).read_bytes()).decode()


def test_a_photo_is_checked_kept_and_removed(client: TestClient) -> None:
    meal_id, _ = oats(client)
    assert client.get(f"/api/meals/{meal_id}/photo").status_code == 404
    put = client.put(f"/api/meals/{meal_id}/photo", json={"jpeg": jpeg64()})
    assert put.status_code == 200, put.text
    short = put.json()["photo"]
    assert isinstance(short, str) and len(short) == 16
    got = client.get(f"/api/meals/{meal_id}/photo").json()
    assert got["sha"] == short
    data = base64.b64decode(got["jpeg"])
    assert data.startswith(b"\xff\xd8\xff") and b"Exif" not in data  # rewritten: no metadata kept
    assert client.get("/api/meals").json()["meals"][0]["photo"] == short
    assert client.delete(f"/api/meals/{meal_id}/photo").status_code == 204
    assert client.get(f"/api/meals/{meal_id}").json()["photo"] is None
    assert client.get(f"/api/meals/{meal_id}/photo").status_code == 404


def test_only_a_real_jpeg_is_kept(client: TestClient) -> None:
    meal_id, _ = oats(client)
    png = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0" * 64).decode()
    assert client.put(f"/api/meals/{meal_id}/photo", json={"jpeg": png}).status_code == 415
    assert client.put(f"/api/meals/{meal_id}/photo", json={"jpeg": "not base64!"}).status_code == 422
    assert client.put(f"/api/meals/{meal_id}/photo", json={"jpeg": jpeg64(), "extra": 1}).status_code in (400, 422)
    too_big = base64.b64encode(b"\xff\xd8\xff" + b"\0" * 400_001).decode()
    assert client.put(f"/api/meals/{meal_id}/photo", json={"jpeg": too_big}).status_code in (413, 422)


def test_the_making_order_is_kept_and_checked(client: TestClient) -> None:
    meal_id, ids = oats(client)
    order = [ids[1], ids[0], ids[2]]
    put = client.put(f"/api/meals/{meal_id}/make-order", json={"food_ids": order})
    assert put.status_code == 200, put.text
    assert put.json()["make_order"] == order
    assert client.put(f"/api/meals/{meal_id}/make-order", json={"food_ids": [999999]}).status_code == 422
    assert client.put(f"/api/meals/{meal_id}/make-order", json={"food_ids": None}).json()["make_order"] is None


def test_a_photo_or_order_does_not_change_the_saved_meal_itself(client: TestClient) -> None:
    meal_id, ids = oats(client)
    before = client.get(f"/api/meals/{meal_id}")
    client.put(f"/api/meals/{meal_id}/photo", json={"jpeg": jpeg64()})
    client.put(f"/api/meals/{meal_id}/make-order", json={"food_ids": ids[::-1]})
    after = client.get(f"/api/meals/{meal_id}")
    assert after.json()["updated_at"] == before.json()["updated_at"]
    assert after.headers.get("etag") == before.headers.get("etag")


def test_logging_what_was_actually_put_in(client: TestClient) -> None:
    meal_id, ids = oats(client)
    made = client.post(f"/api/meals/{meal_id}/apply",
                       json={"date": "2026-12-10", "meal": "breakfast", "status": "planned", "amounts": [1.1, 1, 0]})
    assert made.status_code == 201, made.text
    entries = made.json()["entries"]
    assert [(e["food_id"], e["servings"]) for e in entries] == [(ids[0], 1.1), (ids[1], 1)]  # the berries were left out
    bad = client.post(f"/api/meals/{meal_id}/apply", json={"date": "2026-12-10", "meal": "breakfast", "amounts": [1, 1]})
    assert bad.status_code == 422
    none = client.post(f"/api/meals/{meal_id}/apply", json={"date": "2026-12-10", "meal": "breakfast", "amounts": [0, None, 0]})
    assert none.status_code == 422
    negative = client.post(f"/api/meals/{meal_id}/apply", json={"date": "2026-12-10", "meal": "breakfast", "amounts": [-1, 1, 1]})
    assert negative.status_code in (400, 422)


def test_someone_elses_meal_is_not_found(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, other = two_clients
    meal_id, ids = oats(owner)
    owner.put(f"/api/meals/{meal_id}/photo", json={"jpeg": jpeg64()})
    assert other.get(f"/api/meals/{meal_id}/photo").status_code == 404
    assert other.put(f"/api/meals/{meal_id}/photo", json={"jpeg": jpeg64()}).status_code == 404
    assert other.delete(f"/api/meals/{meal_id}/photo").status_code == 404
    assert other.put(f"/api/meals/{meal_id}/make-order", json={"food_ids": ids}).status_code == 404


def test_deleting_the_meal_deletes_its_photo(client: TestClient) -> None:
    meal_id, _ = oats(client)
    client.put(f"/api/meals/{meal_id}/photo", json={"jpeg": jpeg64()})
    assert client.delete(f"/api/meals/{meal_id}").status_code == 204
    assert client.get(f"/api/meals/{meal_id}/photo").status_code == 404
    app = client.app
    with app.state.db_factory() if hasattr(app.state, "db_factory") else _connect(client) as conn:
        assert conn.execute("SELECT COUNT(*) FROM meal_making").fetchone()[0] == 0


def _connect(client: TestClient):
    import sqlite3
    return sqlite3.connect(client.app.state.settings.db_path)


ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"


def test_the_page_side_runs_in_node() -> None:
    import shutil
    import subprocess
    assert shutil.which("node"), "Node.js is required for the Make it tests"
    result = subprocess.run(["node", "--test", "--test-timeout=30000", str(ROOT / "tests" / "js" / "make.test.mjs")],
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr


def test_the_screen_is_wired_in() -> None:
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    sw = (STATIC / "sw.js").read_text(encoding="utf-8")
    assert 'id="btn-make"' in index and 'id="sheet-make"' in index
    assert index.index('src="js/engine/make.js"') < index.index('src="js/views/make.js"')
    for name in sorted(p.name for p in (STATIC / "img" / "make").glob("*.svg")):
        assert f"'/img/make/{name}'" in sw, f"{name} is not kept for offline use"
    view = (STATIC / "js" / "views" / "make.js").read_text(encoding="utf-8")
    assert "innerHTML" not in view  # text only, built with h()
    assert "amounts: st.amounts" in view  # what was actually put in is what is logged


def test_the_drawings_load_nothing_from_outside() -> None:
    for path in (STATIC / "img" / "make").glob("*.svg"):
        text = path.read_text(encoding="utf-8")
        assert "<script" not in text and "href" not in text and "http://www.w3.org/2000/svg" in text, path.name
        assert "://" not in text.replace("http://www.w3.org/2000/svg", ""), path.name
