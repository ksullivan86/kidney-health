"""A shake or a burger is one item in the log (design note 49; schema step 50).

Each ingredient stays its own entry, so totals, warnings and exports work as before; the entries share a ``group_id`` and a
``group_name``. Logging a saved meal groups what it makes when it makes more than one entry."""
from __future__ import annotations

import uuid
from typing import Any

from app import db, migrations
from app.migrations import m050_entry_groups as m050
from conftest import TestClient, insert_users

DAY = "2026-12-18"
NOW = "2026-12-18T10:00:00.000000Z"


def own_food(client: TestClient, name: str, kcal: float) -> int:
    made = client.post("/api/foods", json={"name": name, "category": "other", "serving_desc": "1 serving (100 g)",
                                           "serving_g": 100, "nutrients": {"calories_kcal": kcal}})
    assert made.status_code == 201, made.text
    return int(made.json()["id"])


def shake(client: TestClient) -> dict[str, Any]:
    milk, oats, banana = own_food(client, "Milk", 60), own_food(client, "Oats", 380), own_food(client, "Banana", 90)
    made = client.post("/api/meals", json={"name": "Protein shake", "items": [
        {"food_id": milk, "servings": 2.5}, {"food_id": oats, "servings": 0.4}, {"food_id": banana, "servings": 1}]})
    assert made.status_code == 201, made.text
    return made.json()


def day(client: TestClient) -> list[dict[str, Any]]:
    return client.get("/api/log", params={"date": DAY}).json()["entries"]


def test_logging_a_saved_meal_makes_one_item_with_its_ingredients(client):
    meal = shake(client)
    out = client.post(f"/api/meals/{meal['id']}/apply", json={"date": DAY, "meal": "breakfast"})
    assert out.status_code == 201, out.text
    entries = out.json()["entries"]
    assert [e["food_name"] for e in entries] == ["Milk", "Oats", "Banana"]
    groups = {e["group_id"] for e in entries}
    assert len(groups) == 1 and uuid.UUID(groups.pop())
    assert {e["group_name"] for e in entries} == {"Protein shake"}
    # Totals still count every ingredient.
    assert round(sum(e["nutrients"]["calories_kcal"] for e in day(client))) == 150 + 152 + 90
    # Make it with only one ingredient used: nothing to group.
    one = client.post(f"/api/meals/{meal['id']}/apply", json={"date": DAY, "meal": "snack", "amounts": [2, 0, 0]}).json()["entries"]
    assert one[0]["group_id"] is None and one[0]["group_name"] is None
    # Logging it again makes a second item, not a bigger first one.
    again = client.post(f"/api/meals/{meal['id']}/apply", json={"date": DAY, "meal": "lunch"}).json()["entries"]
    assert again[0]["group_id"] != entries[0]["group_id"]


def test_a_client_can_send_a_group_but_only_whole(client):
    food = own_food(client, "Bun", 150)
    gid = str(uuid.uuid4())
    ok = client.post("/api/log/batch", json={"entries": [
        {"date": DAY, "meal": "lunch", "food_id": food, "group_id": gid, "group_name": "Burger"},
        {"date": DAY, "meal": "lunch", "food_id": food, "servings": 0.5, "group_id": gid, "group_name": "Burger"}]})
    assert ok.status_code == 201, ok.text
    assert {(e["group_id"], e["group_name"]) for e in ok.json()["entries"]} == {(gid, "Burger")}
    for bad in ({"group_id": gid}, {"group_name": "Burger"}, {"group_id": "not-a-uuid", "group_name": "Burger"},
                {"group_id": gid, "group_name": "x" * 81}):
        r = client.post("/api/log", json={"date": DAY, "meal": "lunch", "food_id": food, **bad})
        assert r.status_code == 400, bad


def test_copying_a_day_gives_the_copy_its_own_group(client):
    meal = shake(client)
    first = client.post(f"/api/meals/{meal['id']}/apply", json={"date": DAY, "meal": "breakfast"}).json()["entries"]
    r = client.post("/api/log/copy-day", json={"from_date": DAY, "to_date": "2026-12-19", "status": "planned"})
    assert r.status_code in (200, 201), r.text
    copied = r.json()["entries"]
    assert len({e["group_id"] for e in copied}) == 1
    assert copied[0]["group_id"] != first[0]["group_id"] and copied[0]["group_name"] == "Protein shake"


def test_the_export_carries_the_group(client):
    meal = shake(client)
    client.post(f"/api/meals/{meal['id']}/apply", json={"date": DAY, "meal": "breakfast"})
    from app.account import export_data
    conn = db.connect(client.app.state.settings.db_path)
    try:
        export = export_data(conn, 1, app_version="test")
    finally:
        conn.close()
    rows = [e for e in export["log_entries"] if e["group_name"] == "Protein shake"]
    assert len(rows) == 3 and len({e["group_id"] for e in rows}) == 1


def test_step_50_follows_step_49_and_keeps_old_entries(tmp_path):
    step = migrations.steps()[49]
    assert step.version == 50 and step.name == "m050_entry_groups" and step.atomic
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:49]) == list(range(1, 50))
    insert_users(conn, [(1, "admin")])
    conn.execute("""INSERT INTO foods (id, source, name, serving_desc, serving_g, created_at, updated_at)
                    VALUES (900, 'user', 'Milk', '1 cup', 240, ?, ?)""", (NOW, NOW))
    conn.execute("""INSERT INTO log_entries (user_id, date, meal, food_id, food_name, servings, created_at, updated_at)
                    VALUES (1, ?, 'breakfast', 900, 'Milk', 1, ?, ?)""", (DAY, NOW, NOW))
    conn.commit()
    assert db.migrate(conn) == list(range(50, db.SCHEMA_VERSION + 1))
    m050.migrate(conn)  # again: nothing changes
    assert [tuple(r) for r in conn.execute("SELECT food_name, group_id, group_name FROM log_entries")] == [("Milk", None, None)]


def test_today_shows_a_group_as_one_row_with_its_ingredients_inside():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    today = (root / "app/static/js/views/today.js").read_text(encoding="utf-8")
    assert "function groupItem(parts, one)" in today and "h('details', { class: 'entry-group' }" in today
    assert "parts.length > 1 ? groupItem(parts, one) : one(e)" in today
    for twin in ("log.js", "meals.js", "import.js"):
        assert "group" in (root / "app/static/js/mock" / twin).read_text(encoding="utf-8"), twin
    device = (root / "app/static/js/mock/device.js").read_text(encoding="utf-8")
    assert "group_id: e.group_id || null, group_name: e.group_name || null" in device


def test_the_item_remembers_its_saved_meal_for_the_picture(client):
    """Schema step 51 (owner, 2026-12-18: "show a thumbnail if the saved meal has a photo"): every entry of the item names the
    saved meal, a single entry names none, a copied day keeps it, and an import drops it (saved meals get new ids there)."""
    meal = shake(client)
    entries = client.post(f"/api/meals/{meal['id']}/apply", json={"date": DAY, "meal": "breakfast"}).json()["entries"]
    assert {e["group_meal_id"] for e in entries} == {meal["id"]}
    one = client.post(f"/api/meals/{meal['id']}/apply", json={"date": DAY, "meal": "snack", "amounts": [2, 0, 0]}).json()["entries"]
    assert one[0]["group_meal_id"] is None
    copied = client.post("/api/log/copy-day", json={"from_date": DAY, "to_date": "2026-12-19", "include": "all"})
    assert copied.status_code in (200, 201), copied.text
    breakfast = [e for e in copied.json()["entries"] if e["meal"] == "breakfast"]
    assert {e["group_meal_id"] for e in breakfast} == {meal["id"]}


def test_step_51_follows_step_50_and_keeps_old_entries(tmp_path):
    from app.migrations import m051_entry_group_meal as m051
    step = migrations.steps()[50]
    assert step.version == 51 and step.name == "m051_entry_group_meal" and step.atomic
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:50]) == list(range(1, 51))
    insert_users(conn, [(1, "admin")])
    conn.execute("""INSERT INTO foods (id, source, name, serving_desc, serving_g, created_at, updated_at)
                    VALUES (900, 'user', 'Milk', '1 cup', 240, ?, ?)""", (NOW, NOW))
    conn.execute("""INSERT INTO log_entries (user_id, date, meal, food_id, food_name, servings, created_at, updated_at)
                    VALUES (1, ?, 'breakfast', 900, 'Milk', 1, ?, ?)""", (DAY, NOW, NOW))
    conn.commit()
    assert db.migrate(conn) == list(range(51, db.SCHEMA_VERSION + 1))
    m051.migrate(conn)  # again: nothing changes
    assert [tuple(r) for r in conn.execute("SELECT food_name, group_meal_id FROM log_entries")] == [("Milk", None)]


def test_today_shows_the_saved_meals_photo_beside_the_item():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    today = (root / "app/static/js/views/today.js").read_text(encoding="utf-8")
    assert "KH.views.make.thumb(mealId, name)" in today
    make = (root / "app/static/js/views/make.js").read_text(encoding="utf-8")
    thumb = make[make.index("function thumb(mealId, name)"):]
    assert "hidden: true" in thumb and "meal && meal.photo ? photoUrl(meal) : null" in thumb
    meals = (root / "app/static/js/mock/meals.js").read_text(encoding="utf-8")
    assert "groupMealId: groupId ? t.id : null" in meals


def test_saved_meals_are_called_meals_and_combos_on_screen():
    """Owner, 2026-12-18: "saved meals button might not give enough info, maybe saved meals / combos"."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    index = (root / "app/static/index.html").read_text(encoding="utf-8")
    assert index.count('class="card-title">Meals &amp; combos</h2>') == 2
    assert "Add a meal or combo</h2>" in index and "New meal or combo</h2>" in index
    assert "'Add meal or combo'" in (root / "app/static/js/views/today.js").read_text(encoding="utf-8")
    assert "'Meal or combo'" in (root / "app/static/js/views/plan.js").read_text(encoding="utf-8")
