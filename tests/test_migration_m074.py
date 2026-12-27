"""Schema step 74 (``app/migrations/m074_shared_households.py``): existing households move over with nobody and nothing lost."""
from __future__ import annotations

from app import db, migrations
from app.migrations import m074_shared_households as m074
from conftest import insert_users


def test_step_74_makes_everyone_the_same_and_shows_no_new_recipes(tmp_path):
    step = migrations.steps()[73]
    assert step.version == 74 and step.name == "m074_shared_households" and step.atomic
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:73]) == list(range(1, 74))
    insert_users(conn, [(1, "admin"), (2, "sam"), (3, "kim"), (4, "lee")])
    conn.execute("INSERT INTO households (id, name, created_at, updated_at) VALUES (1, 'Home', 'x', 'x')")
    conn.executemany("INSERT INTO household_members (household_id, user_id, role, joined_at, menu) VALUES (1, ?, ?, 'x', ?)",
                     [(1, "owner", None), (2, "member", None), (3, "member", 1), (4, "owner", 0)])
    conn.execute("INSERT INTO homes (household_id, name, position, created_at, updated_at) VALUES (1, 'Lake', 0, 'x', 'x')")
    conn.commit()
    assert db.migrate(conn) == list(range(74, db.SCHEMA_VERSION + 1))
    m074.migrate(conn)  # again: nothing changes
    rows = conn.execute("SELECT user_id, role, menu FROM household_members ORDER BY user_id").fetchall()
    # Everyone is still in it. An owner who never chose keeps showing their recipes; a member who never chose still does not.
    assert [tuple(r) for r in rows] == [(1, "owner", 1), (2, "owner", 0), (3, "owner", 1), (4, "owner", 0)]
    assert tuple(conn.execute("SELECT name, lat, lon FROM homes").fetchone()) == ("Lake", None, None)
