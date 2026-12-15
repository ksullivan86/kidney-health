"""Schema step 44 (``app/migrations/m044_kitchen_plan.py``): ``pantry_items.unit`` and ``household_plan``.

A database at step 43 keeps its items, now counted in grams; the step is safe to run twice; a unit outside g, ml and pcs is
refused; the plan goes with its household, and a deleted food or saved meal leaves the row without it."""
from __future__ import annotations

import sqlite3

import pytest

from app import db, migrations
from app.migrations import m044_kitchen_plan as m044
from conftest import insert_users

NOW = "2026-12-14T10:00:00.000000Z"


def test_step_44_follows_step_43():
    step = migrations.steps()[43]
    assert step.version == 44 and step.name == "m044_kitchen_plan" and step.atomic


def test_a_step_43_database_gains_the_unit_and_the_plan(tmp_path):
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:43]) == list(range(1, 44))
    insert_users(conn, [(1, "admin"), (2, "sam")])
    conn.execute("INSERT INTO pantry_items (user_id, name, place, created_at, updated_at) VALUES (2, 'Oats', 'cupboard', ?, ?)", (NOW, NOW))
    conn.commit()
    assert db.migrate(conn) == list(range(44, db.SCHEMA_VERSION + 1))
    m044.migrate(conn)  # again: nothing changes
    assert conn.execute("SELECT unit FROM pantry_items").fetchone()[0] == "g"
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE pantry_items SET unit = 'cups'")

    conn.execute("INSERT INTO households (id, name, created_at, updated_at) VALUES (5, 'Home', ?, ?)", (NOW, NOW))
    conn.execute("""INSERT INTO foods (id, name, source, serving_desc, serving_g, owner_user_id, created_at, updated_at)
                    VALUES (70, 'Soup', 'custom', '1 bowl', 300, 2, ?, ?)""", (NOW, NOW))
    conn.execute("""INSERT INTO meal_templates (id, user_id, name, items_json, created_at, updated_at)
                    VALUES (7, 2, 'Stew', '[]', ?, ?)""", (NOW, NOW))
    for meal_id, food_id in ((7, None), (None, 70)):
        conn.execute("""INSERT INTO household_plan (household_id, date, meal, meal_id, food_id, name, servings, added_by, created_at, updated_at)
                        VALUES (5, '2026-12-15', 'dinner', ?, ?, 'x', 2, 2, ?, ?)""", (meal_id, food_id, NOW, NOW))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("""INSERT INTO household_plan (household_id, date, meal, name, servings, created_at, updated_at)
                        VALUES (5, '2026-12-15', 'brunch', 'x', 1, ?, ?)""", (NOW, NOW))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("""INSERT INTO household_plan (household_id, date, meal, name, servings, created_at, updated_at)
                        VALUES (5, '2026-12-15', 'lunch', 'x', 0, ?, ?)""", (NOW, NOW))
    conn.execute("DELETE FROM meal_templates WHERE id = 7")
    conn.execute("DELETE FROM foods WHERE id = 70")
    assert conn.execute("SELECT COUNT(*) FROM household_plan WHERE meal_id IS NULL AND food_id IS NULL").fetchone()[0] == 2
    conn.execute("DELETE FROM users WHERE id = 2")
    assert conn.execute("SELECT added_by FROM household_plan").fetchone()[0] is None
    conn.execute("DELETE FROM households WHERE id = 5")
    conn.commit()
    assert conn.execute("SELECT COUNT(*) FROM household_plan").fetchone()[0] == 0
