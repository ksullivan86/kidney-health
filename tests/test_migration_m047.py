"""Schema step 47 (``app/migrations/m047_kitchen_server_token.py``): ``kitchen_tokens.from_server``.

A database at step 46 keeps its tokens, each with ``from_server = 0``; the step is safe to run twice."""
from __future__ import annotations

from app import db, migrations
from app.migrations import m047_kitchen_server_token as m047
from conftest import insert_users

NOW = "2026-12-15T10:00:00.000000Z"


def test_step_47_follows_step_46():
    step = migrations.steps()[46]
    assert step.version == 47 and step.name == "m047_kitchen_server_token" and step.atomic


def test_a_step_46_database_keeps_its_tokens(tmp_path):
    conn = db.connect(tmp_path / "kidney.db")
    assert db.migrate(conn, migrations.steps()[:46]) == list(range(1, 47))
    insert_users(conn, [(1, "admin")])
    conn.execute("INSERT INTO households (id, name, created_at, updated_at) VALUES (5, 'Home', ?, ?)", (NOW, NOW))
    conn.execute("""INSERT INTO kitchen_tokens (household_id, created_by, name, prefix, token_hash, can_change, created_at)
                    VALUES (5, 1, 'Wall', 'khk_abcdefgh', ?, 1, ?)""", ("0" * 64, NOW))
    conn.commit()
    assert db.migrate(conn) == list(range(47, db.SCHEMA_VERSION + 1))
    m047.migrate(conn)  # again: nothing changes
    assert [tuple(r) for r in conn.execute("SELECT name, can_change, from_server FROM kitchen_tokens")] == [("Wall", 1, 0)]
